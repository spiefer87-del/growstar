"""Controller-aware device operating states.

CTRL.1 adds a provider-neutral state layer between the existing regulation
modes and the physical/controller actuators.

Safety invariant:
    Shelly power is authoritative.

A state with power=False NEVER sends controller setpoints.  The physical
Shelly actuator is switched off and any cached controller command is forgotten.
Controller values can only be sent for a requested ON state after the existing
Shelly path has accepted that state in the live runtime.

Existing installations remain compatible:
    params["controller"]               -> default ON controller state
    INTERVAL without control_states    -> phase A ON / phase B OFF

Optional future shape:
    params["control_states"] = {
        "on": {
            "power": True,
            "controller": {"level": 7},
        },
        "time": {
            "power": True,
            "controller": {"level": 6},
        },
        "env": {
            "power": True,
            "controller": {"level": 5},
        },
        "interval_a": {
            "power": True,
            "controller": {"level": 7},
        },
        "interval_b": {
            "power": True,
            "controller": {"level": 3},
        },
    }
"""

from __future__ import annotations

from copy import deepcopy

from core.actuators import set_device
from core.capability_routing import (
    controller_assignment_for_config,
    spiderfarmer_control_targets,
)
from core.controller_setpoints import (
    controller_schema,
    controller_schema_for_family,
    is_blower_motor_stop,
    normalize_controller_setpoints,
)
from core.hardware.actuator_health import get_endpoint_health
from core.hardware_assignments import DEVICE_HARDWARE
from core.runtime import resolve_runtime
from services.spiderfarmer_commands import send_controller_setpoints


CONTROL_STATES_KEY = "control_states"


def _mapping(value):
    return deepcopy(value) if isinstance(value, dict) else {}


def _base_controller(params):
    params = params if isinstance(params, dict) else {}
    return _mapping(params.get("controller"))


def _raw_control_state(params, name):
    params = params if isinstance(params, dict) else {}
    states = params.get(CONTROL_STATES_KEY)
    if not isinstance(states, dict):
        return {}
    return _mapping(states.get(name))


def resolve_control_state(params, name):
    """Resolve one logical operating state with backward-compatible defaults."""

    name = str(name or "").strip().lower()
    params = params if isinstance(params, dict) else {}
    base = _base_controller(params)
    raw = _raw_control_state(params, name)

    if name == "off":
        # Hard invariant: controller values never belong to an OFF state.
        return {
            "power": False,
            "controller": {},
        }

    if name in ("on", "time", "timer", "env"):
        return {
            "power": bool(raw.get("power", True)),
            "controller": _mapping(raw.get("controller")) or base,
        }

    if name == "env_standby":
        # FAN.STANDBY.1: bewusst opt-in und ohne Legacy-Fallback.
        #
        # Ein altes params["controller"] darf niemals versehentlich zu einer
        # Grundlüftung werden. Nur ein explizit gespeicherter env_standby-
        # Zustand kann Shelly + Controller für Standby anfordern.
        power = bool(raw.get("power", False))
        return {
            "power": power,
            "controller": (
                _mapping(raw.get("controller"))
                if power
                else {}
            ),
        }

    if name == "interval_a":
        return {
            "power": bool(raw.get("power", True)),
            "controller": _mapping(raw.get("controller")) or base,
        }

    if name == "interval_b":
        # Historical Growstar interval semantics were ON then OFF.
        # Therefore B remains power-off unless explicitly configured otherwise.
        power = bool(raw.get("power", False))
        return {
            "power": power,
            "controller": (
                _mapping(raw.get("controller"))
                if power
                else {}
            ),
        }

    if name in ("interval_a_night", "interval_b_night"):
        # NIGHT.2 permits a complete night phase. Old NIGHT.1 configurations
        # without their own power flag safely inherit the matching day phase.
        day_name = name.removesuffix("_night")
        day_state = resolve_control_state(params, day_name)
        power = bool(raw.get("power", day_state.get("power")))
        controller = _mapping(raw.get("controller"))
        if not controller:
            controller = _mapping(day_state.get("controller"))
        return {
            "power": power,
            "controller": controller if power else {},
        }

    raise ValueError(f"Unbekannter Regelzustand: {name}")


def resolve_fan_zero_idle(runtime, params):
    """Stop a configured GGS blower motor while powering its controller."""
    try:
        assignment = controller_assignment_for_config(runtime.config, "fan") or {}
    except (TypeError, ValueError):
        return None
    target = str(assignment.get("target_id") or "").split(":", 2)
    if (
        assignment.get("provider") != "spiderfarmer"
        or len(target) != 3
        or target[0] != "spiderfarmer"
        or not target[1].strip()
        or target[2] != "blower"
    ):
        return None

    # The next active ENV cycle must be able to start the stopped motor again.
    env = resolve_control_state(params, "env")
    if not env["power"] or "level" not in env["controller"]:
        return None
    try:
        normalize_controller_setpoints(env["controller"], controller_schema_for_family("blower"))
    except (TypeError, ValueError, OverflowError):
        return None
    return {"power": True, "controller": {"level": 0}}



def _controller_cache(runtime):
    state = runtime.state
    with runtime.state_lock:
        cache = state.live_state.get("_controller_applied")
        if not isinstance(cache, dict):
            cache = {}
            state.live_state["_controller_applied"] = cache
        return cache


def _clear_controller_cache(runtime, device):
    with runtime.state_lock:
        cache = runtime.state.live_state.get("_controller_applied")
        if isinstance(cache, dict):
            cache.pop(device, None)


def _target_for_device(runtime, device):
    assignment = controller_assignment_for_config(
        runtime.config,
        device,
    )
    if not isinstance(assignment, dict):
        return None

    target_id = str(assignment.get("target_id") or "").strip()
    provider = str(assignment.get("provider") or "").strip()

    if not target_id or provider != "spiderfarmer":
        return None

    for target in spiderfarmer_control_targets():
        if str(target.get("id") or "") == target_id:
            return target

    return None


def _apply_controller(runtime, device, setpoints):
    requested = _mapping(setpoints)
    if not requested:
        return {
            "success": True,
            "status": "no_controller_values",
        }

    cache = _controller_cache(runtime)
    if cache.get(device) == requested:
        return {
            "success": True,
            "status": "unchanged",
        }

    target = _target_for_device(runtime, device)
    if not isinstance(target, dict):
        return {
            "success": False,
            "status": "controller_not_available",
        }

    schema = controller_schema(target)
    try:
        if (
            device == "fan"
            and target.get("device_id") == "blower"
            and target.get("family") == "blower"
            and "level" in schema
            and is_blower_motor_stop(requested)
        ):
            normalized = requested
        else:
            normalized = normalize_controller_setpoints(requested, schema)
    except (TypeError, ValueError) as exc:
        return {
            "success": False,
            "status": "invalid_controller_state",
            "message": str(exc),
        }

    response = send_controller_setpoints(
        controller_id=target.get("controller_id"),
        pid=target.get("controller_pid"),
        module=target.get("device_id"),
        setpoints=normalized,
    )

    if isinstance(response, dict) and response.get("success"):
        with runtime.state_lock:
            cache = runtime.state.live_state.setdefault(
                "_controller_applied",
                {},
            )
            cache[device] = deepcopy(normalized)

    return response


def _shelly_power_confirmed(runtime, device):
    """Return True only when Growstar can confirm Shelly power is ON.

    The live runtime bit is the fast path. After process restarts that bit can
    temporarily be False even though the physical Shelly relay is already ON.
    In that case use the existing read-only actuator-health cache as a second
    source of truth.

    No network request is performed here and OFF can never be converted to ON.
    """

    if bool(getattr(runtime.state, f"{device}_on", False)):
        return True

    # The active TentRuntime already owns the authoritative station config.
    # Do not re-resolve the same tent through hardware_snapshot()/tent_manager:
    # that global registry path can be unavailable in worker/diagnostic
    # contexts even though runtime.config is complete.
    meta = DEVICE_HARDWARE.get(device)
    if not isinstance(meta, dict):
        return False

    cfg = runtime.config if isinstance(runtime.config, dict) else {}
    host = str(cfg.get(meta.get("ip_key")) or "").strip()
    relay = cfg.get(meta.get("relay_key"))

    if not host or relay in (None, ""):
        return False

    try:
        relay = int(relay)
    except (TypeError, ValueError):
        return False

    health = get_endpoint_health(
        host,
        relay,
    )
    if not isinstance(health, dict):
        return False

    return bool(
        health.get("state") == "ok"
        and health.get("actual_state") is True
    )


def apply_device_state(
    device,
    state,
    *,
    runtime=None,
    reason="",
):
    """Apply power + controller state while keeping Shelly authoritative.

    OFF:
        Shelly OFF is requested.
        No controller command is ever sent.

    ON:
        Shelly ON is requested through the existing Safety/Shadow path.
        Controller values are sent only if the live runtime reports that this
        device is actually in its logical ON state afterwards.

    This function intentionally does not bypass any existing Shelly safety
    barrier in core.actuators.
    """

    rt = resolve_runtime(runtime)
    state = state if isinstance(state, dict) else {}

    power = bool(state.get("power"))
    controller_values = _mapping(state.get("controller"))

    if not power:
        # Shelly has absolute authority over physical OFF.
        set_device(
            device,
            False,
            runtime=rt,
            reason=reason,
        )
        _clear_controller_cache(rt, device)
        return {
            "power": False,
            "controller": {
                "success": True,
                "status": "skipped_power_off",
            },
        }

    motor_stop = device == "fan" and is_blower_motor_stop(controller_values)
    if motor_stop and not getattr(rt.state, "fan_on", False):
        # A repowered motor must receive the stop even if it was cached before.
        _clear_controller_cache(rt, device)

    set_device(
        device,
        True,
        runtime=rt,
        reason=reason,
    )

    # Never allow a controller command to bypass Shelly/Safety/Shadow.
    # The runtime bit is normally enough. After a Growstar restart, however,
    # the physical relay can already be ON while the in-memory bit still says
    # False. In that case only a fresh, verified read-only Shelly-health entry
    # may release the controller write.
    override = (getattr(rt, "safety_overrides", {}) or {}).get(device) or {}
    stop_blocked = motor_stop and (
        not rt.control_enabled or getattr(rt, "disarming", False)
        or override.get("force_off") or override.get("block_on")
    )
    if stop_blocked or not _shelly_power_confirmed(rt, device):
        if motor_stop:
            _clear_controller_cache(rt, device)
        return {
            "power": False,
            "controller": {
                "success": False,
                "status": "blocked_by_power_path",
            },
        }

    try:
        controller_result = _apply_controller(
            rt,
            device,
            controller_values,
        )
    except Exception as exc:
        controller_result = {
            "success": False,
            "status": "controller_error",
            "message": str(exc),
        }

    return {
        "power": True,
        "controller": controller_result,
    }
