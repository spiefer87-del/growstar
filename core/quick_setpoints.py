"""Read and validate classic setpoints and tolerances for the dashboard dialog."""

import math


_LIMIT_KEYS = {
    "DAY_TEMP": ("MIN_TEMP", "MAX_TEMP"),
    "NIGHT_TEMP": ("MIN_TEMP", "MAX_TEMP"),
    "DAY_HUM": ("MIN_HUM", "MAX_HUM"),
    "NIGHT_HUM": ("MIN_HUM", "MAX_HUM"),
}

_TOLERANCE_LIMITS = {"temp": (0, 10), "hum": (0, 30)}
_TOLERANCE_FIELDS = {f"{key}_TOL": key.rsplit("_", 1)[1].lower() for key in _LIMIT_KEYS}
_EDITABLE = _LIMIT_KEYS.keys() | _TOLERANCE_FIELDS.keys()


def _paired_key(key):
    return key.removesuffix("_TOL") if key in _TOLERANCE_FIELDS else f"{key}_TOL"


class SetpointsChangedError(ValueError):
    pass


def quick_setpoint_snapshot(config):
    return {
        "values": {key: config.get(key) for key in (*_LIMIT_KEYS, *_TOLERANCE_FIELDS)},
        "tolerance_limits": _TOLERANCE_LIMITS,
        "limits": {key: config.get(key) for pair in _LIMIT_KEYS.values() for key in pair},
        "profile": config.get("ACTIVE_PROFILE"),
        "vpd_auto": str(config.get("VPD_CONTROL_MODE", "")).upper() == "AUTO",
    }


def quick_setpoint_patch(config, payload):
    if not isinstance(payload, dict) or set(payload) != {"values", "before", "profile"}:
        raise ValueError("Ungültiger Sollwertauftrag.")
    values, before = payload["values"], payload["before"]
    if (
        not isinstance(values, dict)
        or not values
        or values.keys() - _EDITABLE
        or not isinstance(before, dict)
        or not values.keys() <= before.keys() <= (values.keys() | {_paired_key(key) for key in values})
    ):
        raise ValueError("Bitte ändere nur die angezeigten Sollwerte und Regel-Toleranzen.")
    if payload["profile"] != config.get("ACTIVE_PROFILE") or any(
        before[key] != config.get(key) for key in before
    ):
        raise SetpointsChangedError(
            "Profil, Sollwerte oder Toleranzen wurden inzwischen geändert. Bitte öffne das Schnellmenü erneut."
        )
    for key, value in values.items():
        tolerance_type = _TOLERANCE_FIELDS.get(key)
        if tolerance_type:
            low, high = _TOLERANCE_LIMITS[tolerance_type]
        else:
            low, high = (float(config.get(k)) for k in _LIMIT_KEYS[key])
        if type(value) not in (int, float) or not low <= value <= high or not math.isfinite(value):
            if tolerance_type:
                unit = "°C" if tolerance_type == "temp" else "Prozentpunkten"
                raise ValueError(f"Die Regel-Toleranz muss zwischen {low:g} und {high:g} {unit} liegen.")
            unit = "°C" if key.endswith("_TEMP") else "%"
            raise ValueError(f"Der Sollwert muss zwischen {low:g} und {high:g} {unit} liegen.")
    return values
