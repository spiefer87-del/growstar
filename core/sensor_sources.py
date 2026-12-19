# core/sensor_sources.py

import math
import time

import core.context as ctx
import core.state as controller_state

from core.runtime import resolve_runtime
from core.constants import SENSOR_TIMEOUT
from core.mqtt_sensor_devices import get_mqtt_sensor_device


# ----------------------------------------------------
# Architektur Phase 2
# ----------------------------------------------------
# Sensorquellen gehören zum Controller, nicht zu einem einzelnen Zelt.
# MQTT/Bluetooth/Hardware dürfen daher weiterhin ohne Tent-ID Quellen melden.
# Erst die SENSOR_ASSIGNMENTS einer TentRuntime entscheiden, welche Quelle für
# Temperatur bzw. Feuchte dieses Zeltes verwendet wird.


def update_sensor_source(
    source_id,
    label=None,
    source_type=None,
    temperature=None,
    humidity=None,
    ppfd=None,
    battery=None,
    rssi=None,
    raw=None,
    observed_at=None,
    replace_fields=(),
):
    if not source_id:
        return None

    now = time.time()

    # Normalerweise entspricht der lokale Empfangszeitpunkt ``now``. Quellen
    # mit einem eigenen, vertrauenswürdigen Zeitstempel (aktuell die separate
    # Spider-Farmer-Bridge) dürfen diesen explizit mitgeben. Das ist für einen
    # Prozessneustart entscheidend: Ein persistierter Messwert behält sein
    # echtes Alter und wird niemals allein durch das erneute Einlesen frisch.
    sample_seen = now
    if observed_at is not None:
        try:
            sample_seen = float(observed_at)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(sample_seen) or sample_seen <= 0:
            return None

    with ctx.state_lock:
        sources = controller_state.live_state.setdefault("sensor_sources", {})
        source = sources.get(source_id, {})

        # Ein verzögert eingelesener Persistenzstand darf eine bereits neuere
        # Liveprobe nie zurückdrehen.
        try:
            previous_seen = float(source.get("last_seen") or 0)
        except (TypeError, ValueError):
            previous_seen = 0.0
        if observed_at is not None and previous_seen > sample_seen:
            return dict(source)

        source["id"] = source_id
        source["label"] = label or source.get("label") or source_id
        source["type"] = source_type or source.get("type") or "unknown"
        source["last_seen"] = sample_seen
        source["online"] = 0 <= (now - sample_seen) <= SENSOR_TIMEOUT

        for field, value in (("temperature", temperature), ("humidity", humidity)):
            if value is not None:
                source[field] = float(value)
            elif field in replace_fields:
                source.pop(field, None)

        if ppfd is not None:
            source["ppfd"] = float(ppfd)

        if battery is not None:
            source["battery"] = battery

        if rssi is not None:
            source["rssi"] = rssi

        if raw is not None:
            source["raw"] = raw

        sources[source_id] = source
        return dict(source)


# ----------------------------------------------------
# Quelle lesen
# ----------------------------------------------------

def get_sensor_source(source_id):
    if not source_id:
        return None

    from core.hardware.vivosun import canonical_source_id

    normalized_id = canonical_source_id(source_id)
    with ctx.state_lock:
        source = controller_state.live_state.get("sensor_sources", {}).get(normalized_id)
        if source is None and normalized_id != source_id:
            source = controller_state.live_state.get("sensor_sources", {}).get(source_id)
        return dict(source) if source else None


def list_sensor_sources():
    with ctx.state_lock:
        return [
            dict(source)
            for source in controller_state.live_state.get(
                "sensor_sources",
                {},
            ).values()
        ]


# ----------------------------------------------------
# Rechnen
# ----------------------------------------------------

def _calculate_vpd(temp, hum):
    if temp is None or hum is None:
        return None

    try:
        svp = 0.6108 * math.exp((17.27 * temp) / (temp + 237.3))
        avp = svp * (hum / 100.0)
        return round(svp - avp, 2)
    except Exception:
        return None


SENSOR_FIELDS = {
    "temperature": "temperature",
    "humidity": "humidity",
    "outside_temperature": "temperature",
    "outside_humidity": "humidity",
    "water_temperature": "temperature",
    "ppfd": "ppfd",
}

_MEASUREMENT_NAMES = {"temperature": "Temperatur", "humidity": "Luftfeuchte", "ppfd": "Lichtmessung"}


def _source_last_seen(source):
    try:
        return float((source or {}).get("last_seen") or 0)
    except (TypeError, ValueError):
        return 0.0


def _source_is_fresh(source, now=None):
    last_seen = _source_last_seen(source)
    if last_seen <= 0:
        return False

    current = time.time() if now is None else float(now)
    age = current - last_seen
    return 0 <= age <= SENSOR_TIMEOUT


def _probe_reading(assignment, sensor_name, now):
    source_id = str(assignment.get("source_id") or "")
    source = get_sensor_source(source_id) or {}
    seen = _source_last_seen(source)
    is_mqtt = source_id.startswith("mqtt:") or source.get("type") == "mqtt"
    device = get_mqtt_sensor_device(source_id[5:]) if source_id.startswith("mqtt:") else None
    label = assignment.get("label") or source.get("label") or (device or {}).get("name") or source_id
    result = {"source_id": source_id, "label": label, "last_seen": seen or None, "value": None}

    if is_mqtt and ctx.MQTT_CONNECTED is False:
        return {**result, "reason": "mqtt_disconnected", "detail": "MQTT-Verbindung am Raspberry Pi unterbrochen."}
    if device and not device["online"]:
        return {**result, "reason": "mqtt_offline", "detail": "Der Sensorcontroller hat sich bei MQTT offline gemeldet."}
    if not _source_is_fresh(source, now) or (is_mqtt and seen < ctx.MQTT_CONNECTED_AT):
        detail = "Keine frischen MQTT-Messpakete." if is_mqtt else "Keine frischen Sensordaten."
        return {**result, "reason": "no_data", "detail": detail}

    raw = source.get("raw")
    if not isinstance(raw, dict):
        raw = {}
    field = assignment.get("field") or SENSOR_FIELDS[sensor_name]
    value = source.get(field)
    name = _MEASUREMENT_NAMES.get(field, "Messung")
    prefix = "MQTT-Messpakete kommen an. " if is_mqtt else ""
    if raw.get(f"{field}_ok") is False:
        error = str(raw.get(f"{field}_error") or "")
        if field == "temperature":
            message = {
                "not_found": "Der Controller erkennt keinen Temperaturfühler.",
                "read_error": "Der Controller meldet einen Lesefehler am Temperaturfühler.",
                "invalid_value": "Der Controller meldet eine ungültige Temperatur.",
            }.get(error, "Der Temperaturfühler meldet einen Fehler.")
        else:
            message = f"Der Controller meldet einen Fehler bei der Messung ({name})."
        return {**result, "reason": "sensor_fault", "detail": prefix + message}

    if value is None:
        return {**result, "reason": "sensor_fault", "detail": prefix + f"Keine gültige Messung für {name}."}
    try:
        value = float(value) if not isinstance(value, bool) else math.nan
    except (TypeError, ValueError, OverflowError):
        value = math.nan
    invalid = (
        not math.isfinite(value)
        or (field == "humidity" and not 0 <= value <= 100)
        or (field == "temperature" and not -30 <= value <= 100)
        or (field == "ppfd" and value < 0)
    )
    if invalid:
        return {**result, "reason": "sensor_fault", "detail": prefix + f"Ungültiger Messwert für {name}."}

    if (value == 0 and is_mqtt and field == "temperature"
            and raw.get("temperature_sensor") == "ds18b20"
            and sensor_name in ("temperature", "water_temperature")):
        detail = "Der DS18B20 meldet 0 °C. Für diese Zelt- oder Tankmessung gilt der Wert als unplausibel."
        return {**result, "reason": "sensor_fault", "detail": prefix + detail}
    return {**result, "value": value, "reason": None, "detail": None}


def assigned_sensor_health(runtime, sensor_name, *, now=None):
    """Check the selected measurement separately from the source heartbeat."""
    assignments = runtime.config.get("SENSOR_ASSIGNMENTS") or {}
    assignment = assignments.get(sensor_name) if isinstance(assignments, dict) else None
    if not isinstance(assignment, dict) or not assignment.get("source_id"):
        return {"configured": False, "stale": False, "state": "unconfigured", "value": None}

    now = time.time() if now is None else now
    primary = _probe_reading(assignment, sensor_name, now)
    fallback = assignment.get("fallback")
    result = primary
    fallback_active = False
    if primary["value"] is None and isinstance(fallback, dict) and fallback.get("source_id") and fallback["source_id"] != primary["source_id"]:
        backup = _probe_reading(fallback, sensor_name, now)
        if backup["value"] is not None:
            result = backup
            fallback_active = True
        else:
            result = {**primary, "detail": f'{primary["detail"]} Ersatzsensor {backup["label"]}: {backup["detail"]}'}
    stale = result["value"] is None
    return {
        **result,
        "configured": True,
        "stale": stale,
        "state": "error" if stale else "warn" if fallback_active else "ok",
        "active_source_id": None if stale else result["source_id"],
        "fallback_active": fallback_active,
        "primary_detail": primary["detail"],
    }


def _active_source(reading):
    if reading["value"] is None:
        return None
    return {key: reading[key] for key in ("source_id", "label", "last_seen")}


def apply_sensor_assignments(runtime=None):
    """Überträgt frische Controller-Sensorquellen in den State eines Zeltes.

    Der Zeitstempel der Quelle ist die einzige Wahrheit für Sensor-Frische.
    Ein Main-Loop darf eine alte Quelle deshalb weder erneut als frisch
    markieren noch den letzten Empfangszeitpunkt künstlich nach vorne setzen.
    """

    rt = resolve_runtime(runtime)
    st = rt.state
    cfg = rt.config

    now = time.time()
    health = {name: assigned_sensor_health(rt, name, now=now) for name in SENSOR_FIELDS}
    temperature = health["temperature"]
    humidity = health["humidity"]
    ppfd = health["ppfd"]
    outside_temperature = health["outside_temperature"]
    outside_humidity = health["outside_humidity"]
    water = health["water_temperature"]

    if ppfd["value"] is None:
        assignments = cfg.get("SENSOR_ASSIGNMENTS", {})
        for sensor_name in ("temperature", "humidity"):
            assignment = (assignments or {}).get(sensor_name) or {}
            source_id = str(assignment.get("source_id") or "").strip()
            if not source_id.startswith("spiderfarmer:"):
                continue
            candidate = _probe_reading({"source_id": source_id}, "ppfd", now)
            if candidate["value"] is not None:
                ppfd = {**candidate, "active_source_id": source_id}
                break

    with rt.state_lock:
        fallback_states = {name: item.get("fallback_active", False) for name, item in health.items()}
        previous_fallbacks = st.live_state.get("sensor_fallbacks") or {}
        previous_since = st.live_state.get("sensor_fallback_since") or {}
        previous_sources = st.live_state.get("sensor_active_sources") or {}
        selected_sources = {name: item.get("active_source_id") for name, item in health.items()}
        selected_sources["ppfd"] = ppfd.get("active_source_id")
        st.live_state["sensor_fallbacks"] = fallback_states
        st.live_state["sensor_fallback_since"] = {
            name: previous_since.get(name)
            if previous_fallbacks.get(name) and previous_since.get(name)
            and previous_sources.get(name) == selected_sources.get(name) else now
            for name, active in fallback_states.items() if active
        }
        st.live_state["sensor_active_sources"] = selected_sources
        st.live_state["sensor_health"] = health
        st.live_state["water_temp"] = water["value"]
        st.live_state["water_temp_source"] = _active_source(water)
        changed = water["value"] is not None

        temp_raw = temperature["value"]
        st.live_state["temp_raw"] = temp_raw
        st.last_ds_time = temperature["last_seen"] if temp_raw is not None else 0
        st.temp_stale = temp_raw is None
        if temp_raw is not None:
            temp = temp_raw + float(cfg.get("TEMP_OFFSET", 0.0))
            st.last_temp_raw = temp_raw
            st.last_ds_temp = temp
            st.live_state["temp"] = temp
            st.live_state["temp_source"] = temperature["label"]
            changed = True
        else:
            st.live_state["temp"] = None
            st.live_state["temp_source"] = None

        hum_raw = humidity["value"]
        st.live_state["hum_raw"] = hum_raw
        st.last_dht_time = humidity["last_seen"] if hum_raw is not None else 0
        st.hum_stale = hum_raw is None
        if hum_raw is not None:
            hum = hum_raw + float(cfg.get("HUM_OFFSET", 0.0))
            st.last_hum_raw = hum_raw
            st.last_hum = hum
            st.live_state["hum"] = hum
            st.live_state["hum_source"] = humidity["label"]
            changed = True
        else:
            st.live_state["hum"] = None
            st.live_state["hum_source"] = None

        if ppfd["value"] is not None:
            st.live_state["light_ppfd"] = ppfd["value"]
            st.live_state["light_ppfd_source"] = _active_source(ppfd)
            changed = True
        else:
            st.live_state.pop("light_ppfd", None)
            st.live_state.pop("light_ppfd_source", None)

        # Außenwerte behalten ihre eigenen Kalibrierwerte.
        for key, offset_key, reading in (
            ("outside_temp", "OUTSIDE_TEMP_OFFSET", outside_temperature),
            ("outside_hum", "OUTSIDE_HUM_OFFSET", outside_humidity),
        ):
            raw = reading["value"]
            st.live_state[f"{key}_raw"] = raw
            st.live_state[f"{key}_source"] = _active_source(reading)
            st.live_state[key] = None
            if raw is not None:
                st.live_state[key] = raw + float(cfg.get(offset_key, 0.0))
                changed = True

        st.live_state["vpd"] = _calculate_vpd(
            st.live_state.get("temp"),
            st.live_state.get("hum"),
        )

        st.live_state["sensor_assignments"] = cfg.get(
            "SENSOR_ASSIGNMENTS",
            {},
        )

    return changed
