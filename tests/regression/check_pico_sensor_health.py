#!/usr/bin/env python3
"""Exercise Pico packets, assigned values, notifications and stored gaps."""

import ast
import json
import os
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core import context, sensor_sources, watchdog_health
from core.runtime import create_isolated_runtime
from db import init_db
from routes.diagrams import _history_rows
from services import alerts, mqtt
from threads.main import run_control_cycle


def read_packet(payload, *, device="pico_02", topic="state", retain=False):
    mqtt.on_message(None, None, SimpleNamespace(
        topic=f"growstar/sensors/{device}/{topic}",
        payload=json.dumps(payload).encode(),
        retain=retain,
    ))


def check_raspberry():
    pico = {"source_id": "mqtt:pico_02"}
    backup = {"source_id": "mqtt:backup"}
    rt = create_isolated_runtime("tent_2", name="Zelt 2", config_data={"SENSOR_ASSIGNMENTS": {
        "temperature": pico,
        "humidity": pico,
        "water_temperature": pico,
        "outside_temperature": {**pico, "fallback": backup},
        "outside_humidity": pico,
    }})
    settings = {"telegram": {"enabled": True, "bot_token": "test", "chat_id": "test"},
                "rules": {"sensor_stale": True, "sensor_fallback": True}, "send_recovery": True}
    payload = {"name": "Pico Sensor 2", "temperature_sensor": "ds18b20", "temperature": 18.4, "humidity": 56}
    indicator = lambda key: f"station:tent_2:sensor:{key}:stale"
    client = Mock()
    start = int(time.time())
    cwd = os.getcwd()

    def snapshot(*, run_cycle=False):
        if run_cycle:
            run_control_cycle(rt)
        else:
            sensor_sources.apply_sensor_assignments(rt)
        return {"stations": [watchdog_health.station_health(rt)]}

    with TemporaryDirectory() as directory, patch.object(time, "time", return_value=start) as clock, \
         patch.object(alerts, "_ensure_loaded"), patch.object(alerts, "_atomic_save"), \
         patch.object(alerts, "_timeline_alarm"), patch.object(alerts, "_station_alarm_config", return_value={}), \
         patch.object(alerts, "load_notification_settings", return_value=settings), \
         patch.object(alerts, "_ENGINE_STARTED_AT", start - 300), \
         patch.object(alerts, "enqueue_notification", return_value=True) as notify:
        os.chdir(directory)
        try:
            init_db()
            mqtt.on_connect(client, None, None, 0, None)
            read_packet(payload)
            station = snapshot(run_cycle=True)["stations"][0]
            assert station["temperature"]["value"] == station["water_temperature"]["value"] == 18.4
            assert station["humidity"]["value"] == station["outside_humidity"]["value"] == 56
            assert station["outside_temperature"]["value"] == 18.4

            clock.return_value += 35
            read_packet({"temperature": 14.2}, device="backup")
            read_packet({**payload, "temperature_ok": False, "temperature_error": "read_error"})
            fault_snapshot = snapshot(run_cycle=True)
            station = fault_snapshot["stations"][0]
            for key, state_key in (("temperature", "temp"), ("water_temperature", "water_temp")):
                assert station[key]["reason"] == "sensor_fault" and "Lesefehler" in station[key]["detail"]
                assert rt.state.live_state[state_key] is None
            assert not station["humidity"]["stale"] and not station["outside_humidity"]["stale"]
            assert station["outside_temperature"]["value"] == 14.2
            assert station["sensor_fallbacks"]["outside_temperature"]["active"]

            for key in ("temp", "water_temp"):
                rows = _history_rows(rt.tent_id, "1h", key, include_gaps=True)
                assert [row[key] for row in rows] == [18.4, None], rows
                assert [row[key] for row in _history_rows(rt.tent_id, "1h", key)] == [18.4]
            alerts.process_watchdog_snapshot(fault_snapshot)
            messages = {call.kwargs["event_key"]: call.args[0] for call in notify.call_args_list}
            for key in ("temperature", "water_temperature"):
                assert "Pico Sensor 2" in messages[indicator(key)] and "Lesefehler" in messages[indicator(key)]
            assert indicator("humidity") not in messages and indicator("outside_temperature") not in messages
            alerts.process_watchdog_snapshot(snapshot())
            assert notify.call_count == len(messages), "Alarm wiederholt sich ohne Wartezeit"

            clock.return_value += 1
            read_packet({"humidity": 58})
            station = snapshot()["stations"][0]
            assert station["temperature"]["reason"] == "sensor_fault"
            assert station["water_temperature"]["reason"] == "sensor_fault"
            assert station["humidity"]["value"] == 58

            clock.return_value += 1
            read_packet({**payload, "temperature": 0})
            station = snapshot()["stations"][0]
            assert station["temperature"]["reason"] == station["water_temperature"]["reason"] == "sensor_fault"
            assert not station["outside_temperature"]["stale"] and station["outside_temperature"]["value"] == 0

            clock.return_value += 1
            read_packet({**payload, "humidity_ok": False})
            station = snapshot()["stations"][0]
            assert not station["temperature"]["stale"]
            assert station["humidity"]["reason"] == station["outside_humidity"]["reason"] == "sensor_fault"

            clock.return_value += sensor_sources.SENSOR_TIMEOUT + 1
            read_packet(payload, retain=True)
            read_packet({"online": True}, topic="status", retain=True)
            station = snapshot()["stations"][0]
            assert station["temperature"]["reason"] == station["water_temperature"]["reason"] == "no_data"

            read_packet({"online": False}, topic="status")
            assert snapshot()["stations"][0]["temperature"]["reason"] == "mqtt_offline"
            mqtt.on_disconnect(client, None, None, 1, None)
            assert snapshot()["stations"][0]["temperature"]["reason"] == "mqtt_disconnected"

            clock.return_value += 1
            mqtt.on_connect(client, None, None, 0, None)
            read_packet({"online": True}, topic="status")
            assert snapshot()["stations"][0]["water_temperature"]["reason"] == "no_data"
            read_packet(payload)
            alerts.process_watchdog_snapshot(snapshot())
            recovered = {call.kwargs["event_key"] for call in notify.call_args_list if call.kwargs["kind"] == "recovery"}
            assert {indicator("temperature"), indicator("water_temperature")} <= recovered
        finally:
            os.chdir(cwd)
    print("✅ MQTT, unabhängige Pico-Kanäle, Ersatzfühler, Messlücken, Alarm und Entwarnung geprüft")


def check_firmware():
    for device in ("01", "02"):
        program = ast.parse((ROOT / f"pico_sensor_{device}/main.py").read_text())
        function = next(node for node in program.body if isinstance(node, ast.FunctionDef)
                        and node.name == "publish_sensor_state")
        client = Mock()
        env = {
            "mqtt_client": client, "read_dht22": lambda: (None, None),
            "read_ds18b20": lambda: (None, "not_found"), "DEVICE_ID": f"pico_{device}",
            "DEVICE_NAME": "Test", "DEVICE_MODEL": "Pico W", "FIRMWARE_VERSION": "Test",
            "PUBLISH_INTERVAL_SEC": 5, "_uptime_seconds": lambda: 10, "_wifi_rssi": lambda: None,
            "_json_bytes": lambda payload: json.dumps(payload).encode(), "TOPIC_STATE": "test",
        }
        exec(compile(ast.Module(body=[function], type_ignores=[]), "<pico>", "exec"), env)
        assert env["publish_sensor_state"]()
        packet = json.loads(client.publish.call_args.args[1])
        assert packet["temperature_ok"] is packet["humidity_ok"] is False
        assert packet["temperature_error"] == "not_found"
        assert "temperature" not in packet and "humidity" not in packet
        assert client.publish.call_args.kwargs["retain"] is False
    print("✅ Beide Pico-Firmwares melden zwei ausgefallene Fühler weiterhin per MQTT")


if __name__ == "__main__":
    check_raspberry()
    check_firmware()
