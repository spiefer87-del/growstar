import json
import math
import re
import time

import paho.mqtt.client as mqtt

import core.context as ctx

from core.mqtt_sensor_devices import (
    update_mqtt_sensor_state,
    update_mqtt_sensor_status,
)
from core.sensor_sources import update_sensor_source
from core.hardware.vivosun import (
    PROTOCOL as VIVOSUN_PROTOCOL,
    is_placeholder_address as is_vivosun_placeholder_address,
    source_id_from_address as vivosun_source_id,
)


MQTT_BROKER = "localhost"
MQTT_PORT = 1883

# Portable Sensorcontroller. Die Geräte-ID beschreibt Hardware, kein Zelt.
TOPIC_SENSOR_STATE = "growstar/sensors/+/state"
TOPIC_SENSOR_STATUS = "growstar/sensors/+/status"
_TOPIC_PREFIX = "growstar/sensors/"

_DEVICE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def _float_or_none(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _device_id_from_topic(topic, suffix):
    topic = str(topic or "")
    suffix = "/" + str(suffix).strip("/")

    if not topic.startswith(_TOPIC_PREFIX) or not topic.endswith(suffix):
        return None

    device_id = topic[len(_TOPIC_PREFIX):-len(suffix)]
    if not device_id or "/" in device_id:
        return None
    if not _DEVICE_ID_RE.fullmatch(device_id):
        return None

    return device_id


def _decode_payload(msg):
    try:
        data = json.loads(msg.payload.decode("utf-8"))
    except Exception as exc:
        print("❌ MQTT JSON Fehler:", exc)
        return None

    if not isinstance(data, dict):
        print("❌ MQTT Payload muss ein JSON-Objekt sein")
        return None

    return data


def _handle_sensor_status(topic, data):
    device_id = _device_id_from_topic(topic, "status")
    if device_id is None:
        return False

    payload_device_id = data.get("device_id")
    if payload_device_id not in (None, "", device_id):
        print(
            f"⚠️ MQTT status device_id passt nicht zum Topic: "
            f"{payload_device_id!r} != {device_id!r}; Topic-ID wird verwendet"
        )

    update_mqtt_sensor_status(
        device_id,
        data,
        topic=topic,
    )
    return True


def _handle_generic_sensor_message(topic, data):
    """Verarbeitet growstar/sensors/<device_id>/state.

    ``device_id`` bezeichnet ausschließlich den physischen Sensorcontroller.
    Eine Zuordnung zu Zelt/Station findet hier absichtlich NICHT statt.
    """
    device_id = _device_id_from_topic(topic, "state")
    if device_id is None:
        return False

    payload_device_id = data.get("device_id")
    if payload_device_id not in (None, "", device_id):
        print(
            f"⚠️ MQTT device_id passt nicht zum Topic: "
            f"{payload_device_id!r} != {device_id!r}; Topic-ID wird verwendet"
        )

    temperature = _float_or_none(data.get("temperature", data.get("temp")))
    humidity = _float_or_none(data.get("humidity", data.get("hum")))
    if data.get("temperature_ok") is False:
        temperature = None
    if data.get("humidity_ok") is False:
        humidity = None
    battery = _float_or_none(data.get("battery"))
    rssi = _float_or_none(data.get("rssi"))

    label = (
        str(data.get("name") or data.get("label") or "").strip()
        or f"MQTT Sensor {device_id}"
    )

    update_mqtt_sensor_state(
        device_id,
        data,
        topic=topic,
    )

    source_id = f"mqtt:{device_id}"
    if data.get("protocol") == VIVOSUN_PROTOCOL:
        address = data.get("ble_address")
        channel = data.get("channel")
        if is_vivosun_placeholder_address(address):
            return True
        try:
            source_id = vivosun_source_id(address, channel)
        except Exception:
            pass

    update_sensor_source(
        source_id,
        label=label,
        source_type="mqtt",
        temperature=temperature,
        humidity=humidity,
        battery=battery,
        rssi=rssi,
        raw=data,
        replace_fields=("temperature", "humidity"),
    )

    return True


def on_connect(client, userdata, flags, reason_code, properties):
    try:
        connected = int(reason_code) == 0
    except (TypeError, ValueError):
        connected = reason_code == 0

    if not connected:
        ctx.MQTT_CONNECTED = False
        print("❌ MQTT Verbindung fehlgeschlagen:", reason_code)
        return

    ctx.MQTT_CONNECTED_AT = time.time()
    ctx.MQTT_CONNECTED = True
    print("✅ MQTT verbunden")

    client.subscribe([
        (TOPIC_SENSOR_STATE, 0),
        (TOPIC_SENSOR_STATUS, 0),
    ])

    print(
        "📡 MQTT Sensor-Topics aktiv: "
        f"{TOPIC_SENSOR_STATE}, {TOPIC_SENSOR_STATUS}"
    )


def on_disconnect(client, userdata, disconnect_flags, reason_code, properties):
    ctx.MQTT_CONNECTED = False


def on_message(client, userdata, msg):
    topic = str(msg.topic or "")
    retained = bool(getattr(msg, "retain", False))
    # An old snapshot replayed on subscribe cannot prove a fresh reading.
    if retained and _device_id_from_topic(topic, "state") is not None:
        return
    if not retained:
        ctx.MQTT_LAST_MSG = time.time()

    data = _decode_payload(msg)
    if data is None:
        return

    try:
        if _handle_sensor_status(topic, data):
            return
        if _handle_generic_sensor_message(topic, data):
            return
    except Exception as exc:
        print(f"❌ MQTT Sensor Fehler ({topic}):", exc)


def create_client():
    client = mqtt.Client(
        client_id="grow-backend",
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
    )
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    return client
