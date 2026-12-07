#!/usr/bin/env python3
"""Exercise powered blower idle through the real control, relay and compiler paths."""

from pathlib import Path
import sys
from threading import RLock
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bridge.spiderfarmer.command_model import compile_controller_command
from core.control import control_device
from core.controller_setpoints import controller_schema_for_family, normalize_controller_setpoints
from core.runtime import TentRuntime
from core.vpd_control import _fan_idle_action


TARGET = {
    "id": "spiderfarmer:example:blower", "provider": "spiderfarmer",
    "device_id": "blower", "family": "blower", "capabilities": ["level"],
    "controller_id": "example", "controller_pid": "EXAMPLE",
}


def station(name, *, controller=True, live=True):
    cfg = {
        "IP_FAN": "192.0.2.1", "RELAY_FAN": 0,
        "DEVICE_MODES": {"fan": "ENV"},
        "DEVICE_ENV_CONFIG": {"fan": {"use_hum": True, "direction": "HIGH", "standby_enabled": False}},
        "DEVICE_PARAMS": {"fan": {"control_states": {
            "env": {"power": True, "controller": {"level": 40}},
            "env_standby": {"power": True, "controller": {"level": 25}},
        }}},
        "CONTROLLER_ASSIGNMENTS": {"fan": {"provider": TARGET["provider"], "target_id": TARGET["id"]}} if controller else {},
    }
    state = SimpleNamespace(fan_on=True, hum_stale=False, live_state={"hum": 62, "hum_target": 62, "hum_tol": 3})
    return TentRuntime(name, name, state, cfg, RLock(), control_enabled=live)


def main():
    rt = station("tent_1")
    env = rt.config["DEVICE_ENV_CONFIG"]["fan"]
    motor_commands = []
    transport_ready = True

    def send(**kwargs):
        if not transport_ready:
            return {"success": False, "status": "offline"}
        compiled = compile_controller_command(
            ROOT / "tests/regression/nonexistent-controller-capture.jsonl",
            pid=kwargs["pid"], module=kwargs["module"], setpoints=kwargs["setpoints"],
        )
        motor_commands.append(compiled["payload"]["params"]["blower"])
        return {"success": True, "status": "sent"}

    with (
        patch("core.controller_states.spiderfarmer_control_targets", return_value=[TARGET]),
        patch("core.controller_states.get_endpoint_health", return_value={"state": "ok", "actual_state": True}),
        patch("core.controller_states.send_controller_setpoints", side_effect=send) as controller,
        patch("core.actuators.switch_shelly", return_value=True) as relay,
        patch("core.actuators._enqueue_actuator_transition"),
    ):
        env["standby_enabled"] = True
        control_device("fan", runtime=rt)
        assert motor_commands[-1] == {"modeType": 0, "mOnOff": 1, "mLevel": 25}

        env["standby_enabled"] = False
        transport_ready = False
        control_device("fan", runtime=rt)
        assert controller.call_args.kwargs["setpoints"] == {"level": 0}
        assert motor_commands[-1]["mLevel"] == 25
        relay.assert_not_called()
        transport_ready = True
        control_device("fan", runtime=rt)
        assert rt.state.fan_on and rt.state.live_state["fan_env_phase"] == "controller_idle"
        assert motor_commands[-1] == {"modeType": 0, "mOnOff": 0}
        assert _fan_idle_action(rt)["power"] and _fan_idle_action(rt)["controller"] == {"level": 0}

        rt.state.live_state["hum"] = 65
        control_device("fan", runtime=rt)
        assert motor_commands[-1] == {"modeType": 0, "mOnOff": 1, "mLevel": 40}
        rt.state.live_state["hum"] = 63
        control_device("fan", runtime=rt)
        assert rt.state.live_state["fan_env_phase"] == "regulation"
        rt.state.live_state["hum"] = 62
        control_device("fan", runtime=rt)
        assert rt.state.live_state["fan_env_phase"] == "controller_idle"
        assert motor_commands[-1] == {"modeType": 0, "mOnOff": 0}
        relay.assert_not_called()
        assert len(motor_commands) == 4
        print("✅ Grundlüftung → Motorstopp → Regelbedarf → Motorstopp, ohne Relaiswechsel; Transportfehler wird erneut versucht")

        count = controller.call_count
        for other in (station("no_controller", controller=False), station("manual_off"), station("no_sensor")):
            if other.tent_id == "manual_off":
                other.config["DEVICE_MODES"]["fan"] = "OFF"
            if other.tent_id == "no_sensor":
                other.state.hum_stale = True
            relay.reset_mock()
            control_device("fan", runtime=other)
            relay.assert_called_once_with("192.0.2.1", 0, False)
        assert controller.call_count == count

        relay.reset_mock()
        shadow = station("shadow", live=False)
        control_device("fan", runtime=shadow)
        relay.assert_not_called()
        assert shadow.shadow_outputs["fan"] is True
        assert controller.call_count == count

        relay.reset_mock()
        safe = station("safe")
        safe.safety_overrides["fan"] = {"force_off": True, "can_attempt_off": True}
        control_device("fan", runtime=safe)
        relay.assert_called_once_with("192.0.2.1", 0, False)
        assert controller.call_count == count  # even if the cached relay readback is still ON
        print("✅ OFF, Sensorstörung, Safety, Shadow und Lüfter ohne Controller bleiben getrennt")

    try:
        normalize_controller_setpoints({"level": 0}, controller_schema_for_family("blower"))
    except ValueError:
        pass
    else:
        raise AssertionError("0 darf keine frei einstellbare Gebläsestufe werden")


if __name__ == "__main__":
    main()
