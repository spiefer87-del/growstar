"""Portable day/night actuator presets; never stores hardware identities."""

from copy import deepcopy
import math

PROFILE_KEY = "DEVICE_PRESETS"
NIGHT_KEY = "DEVICE_NIGHT_PRESETS"
STATES = (
    "on",
    "time",
    "timer",
    "env",
    "env_standby",
    "interval_a",
    "interval_b",
    "interval_a_night",
    "interval_b_night",
)
FAMILIES = {
    "light": "light",
    "light2": "light",
    "fan": "blower",
    "vent": "fan",
    "vent2": "fan",
}
PARAM_KEYS = {
    "start_min",
    "end_min",
    "timer_windows",
    "interval_on",
    "interval_off",
    "interval_night_enabled",
    "interval_night_on",
    "interval_night_off",
    "predictive_heating",
    "controller",
    "control_states",
}
ENV_KEYS = {"use_temp", "use_hum", "logic", "direction", "standby_enabled"}


def _mapping(value, label):
    if not isinstance(value, dict):
        raise ValueError(f"{label}: JSON-Objekt erwartet")
    return value


def _int(value, minimum, maximum, label):
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or int(value) != value
        or not minimum <= value <= maximum
    ):
        raise ValueError(
            f"{label}: ganze Zahl zwischen {minimum} und {maximum} erwartet"
        )
    return int(value)


def normalize_entry(device, entry):
    from core.devices import DEVICE_MODES
    from core.controller_setpoints import (
        controller_schema_for_family,
        normalize_controller_setpoints,
    )
    from core.timer_schedule import validate_timer_windows

    entry = _mapping(entry, device)
    if set(entry) - {"mode", "params", "env_config"}:
        raise ValueError(f"{device}: unbekannte Gerätefelder")
    mode = entry.get("mode", "OFF")
    if mode not in DEVICE_MODES:
        raise ValueError(f"{device}: ungültige Betriebsart")
    params = deepcopy(_mapping(entry.get("params", {}), device))
    if set(params) - PARAM_KEYS:
        raise ValueError(f"{device}: nicht portable Geräteparameter")
    for key in ("start_min", "end_min"):
        if key in params:
            params[key] = _int(params[key], 0, 1439, key)
    for key in (
        "interval_on",
        "interval_off",
        "interval_night_on",
        "interval_night_off",
    ):
        if key in params:
            params[key] = _int(params[key], 1, 604800, key)
    for key in ("interval_night_enabled", "predictive_heating"):
        if key in params and type(params[key]) is not bool:
            raise ValueError(f"{key}: Ein/Aus erwartet")
    if "timer_windows" in params or mode == "TIMER":
        params["timer_windows"] = validate_timer_windows(
            params.get("timer_windows", []), require_one=mode == "TIMER"
        )
    schema = controller_schema_for_family(FAMILIES.get(device, ""))
    if "controller" in params:
        params["controller"] = normalize_controller_setpoints(
            params["controller"], schema
        )
    if "control_states" in params:
        states = _mapping(params["control_states"], "control_states")
        if set(states) - set(STATES):
            raise ValueError("Unbekannter Gerätezustand")
        for name, state in states.items():
            _mapping(state, name)
            if (
                set(state) - {"power", "controller"}
                or type(state.get("power", True)) is not bool
            ):
                raise ValueError(f"{name}: ungültiger Zustand")
            state["controller"] = normalize_controller_setpoints(
                state.get("controller", {}), schema
            )
    env = deepcopy(_mapping(entry.get("env_config", {}), "ENV"))
    if set(env) - ENV_KEYS:
        raise ValueError("Unbekannte ENV-Einstellung")
    for key in ("use_temp", "use_hum", "standby_enabled"):
        if key in env and type(env[key]) is not bool:
            raise ValueError(f"{key}: Ein/Aus erwartet")
    if env.get("logic", "OR") not in ("OR", "AND") or env.get(
        "direction", "HIGH"
    ) not in ("HIGH", "LOW"):
        raise ValueError("Ungültige ENV-Verknüpfung oder Richtung")
    return {"mode": mode, "params": params, "env_config": env}


def normalize_presets(raw):
    from core.devices import DEVICE_NAMES

    raw = _mapping(raw, "Geräteprofil")
    if set(raw) - set(DEVICE_NAMES):
        raise ValueError("Unbekanntes Gerät im Profil")
    result = {}
    for device, phases in raw.items():
        _mapping(phases, device)
        if set(phases) - {"day", "night"} or "day" not in phases:
            raise ValueError(f"{device}: Tagwerte fehlen")
        result[device] = {"day": normalize_entry(device, phases["day"]), "night": None}
        if phases.get("night") is not None:
            result[device]["night"] = normalize_entry(device, phases["night"])
    return result


def capture_presets(cfg):
    from core.devices import DEVICE_NAMES

    result = {}
    for device in DEVICE_NAMES:
        mode = (cfg.get("DEVICE_MODES") or {}).get(device, "OFF")
        legacy = mode if isinstance(mode, dict) else {}
        params = (cfg.get("DEVICE_PARAMS") or {}).get(
            device, legacy.get("params", {})
        ) or {}
        entry = {
            "mode": legacy.get("mode", "OFF") if isinstance(mode, dict) else mode,
            "params": {k: deepcopy(v) for k, v in params.items() if k in PARAM_KEYS},
            "env_config": {
                k: deepcopy(v)
                for k, v in (
                    (cfg.get("DEVICE_ENV_CONFIG") or {}).get(device) or {}
                ).items()
                if k in ENV_KEYS
            },
        }
        result[device] = {
            "day": entry,
            "night": deepcopy((cfg.get(NIGHT_KEY) or {}).get(device)),
        }
    return normalize_presets(result)


def apply_presets(candidate, presets):
    """Modify only a private candidate; caller validates before committing it."""
    for device, phases in normalize_presets(presets).items():
        day = phases["day"]
        for key, field in (
            ("DEVICE_MODES", "mode"),
            ("DEVICE_PARAMS", "params"),
            ("DEVICE_ENV_CONFIG", "env_config"),
        ):
            candidate.setdefault(key, {})[device] = deepcopy(day[field])
        nights = candidate.setdefault(NIGHT_KEY, {})
        if phases["night"] is None:
            nights.pop(device, None)
        else:
            nights[device] = deepcopy(phases["night"])


def validate_activation(runtime, presets):
    from core.devices import _assert_hardware_for_active_mode
    from core.capability_routing import (
        controller_assignment_for_config,
        spiderfarmer_control_targets,
    )
    from core.controller_setpoints import (
        controller_schema,
        normalize_controller_setpoints,
    )

    targets = None
    for device, phases in normalize_presets(presets).items():
        for entry in (phases["day"], phases["night"]):
            if entry is None:
                continue
            _assert_hardware_for_active_mode(device, entry["mode"], runtime)
            if entry["mode"] == "OFF":
                continue
            values = [entry["params"].get("controller", {})] + [
                v.get("controller", {})
                for v in entry["params"].get("control_states", {}).values()
            ]
            if not any(values):
                continue
            assignment = controller_assignment_for_config(runtime.config, device)
            if not isinstance(assignment, dict) or not assignment.get("target_id"):
                raise ValueError(
                    f"{device}: Geräteprofil benötigt einen zugewiesenen Controller"
                )
            if targets is None:
                targets = spiderfarmer_control_targets()
            target = next(
                (t for t in targets if t.get("id") == assignment["target_id"]), None
            )
            if target is None:
                raise ValueError(
                    f"{device}: Controller-Fähigkeiten derzeit nicht verfügbar"
                )
            for value in values:
                normalize_controller_setpoints(value, controller_schema(target))
