#!/usr/bin/env python3
"""Portable presets, atomic activation and effective per-phase device settings."""

from copy import deepcopy
from pathlib import Path
from threading import RLock
from types import SimpleNamespace
from unittest.mock import patch
import sys
import tempfile
import types

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
if "requests" not in sys.modules:
    r = types.ModuleType("requests")
    r.RequestException = type("RequestException", (Exception,), {})
    r.Timeout = r.ConnectionError = r.RequestException
    r.get = r.post = lambda *a, **k: None
    sys.modules["requests"] = r
from core.config import DEFAULT_CONFIG
from core.runtime import TentRuntime
from core.device_profiles import (
    normalize_presets,
    capture_presets,
    apply_presets,
    validate_activation,
)
from core.devices import (
    get_device_mode,
    get_device_params,
    get_device_env_config,
    update_device_config,
)
from core.safety import _device_dependencies
import core.profile as profile


def entry(level, mode="ON", use_hum=True):
    return {
        "mode": mode,
        "params": {
            "control_states": {
                ("env" if mode == "ENV" else "on"): {
                    "power": True,
                    "controller": {"level": level},
                }
            }
        },
        "env_config": {"use_hum": use_hum, "use_temp": False},
    }


def runtime():
    saved = []
    rt = TentRuntime(
        tent_id="tent_devices_test",
        name="Devices",
        config=deepcopy(DEFAULT_CONFIG),
        state=SimpleNamespace(ramp_active=False, live_state={}),
        state_lock=RLock(),
        _save_config_callback=lambda cfg: saved.append(deepcopy(cfg)),
    )
    rt.config["IP_FAN"] = "device.local"
    rt.config["RELAY_FAN"] = 0
    rt.config["SENSOR_ASSIGNMENTS"] = {"temperature": {"source_id": "private-source"}}
    return rt, saved


def expect_error(fn):
    try:
        fn()
    except (ValueError, TypeError):
        return
    raise AssertionError("Invalid preset was accepted")


def main():
    presets = {"fan": {"day": entry(60, "ENV"), "night": entry(35, "ENV", False)}}
    assert normalize_presets(presets) == presets
    bad = deepcopy(presets)
    bad["fan"]["night"]["params"]["ip"] = "1.2.3.4"
    expect_error(lambda: normalize_presets(bad))
    bad = deepcopy(presets)
    bad["fan"]["day"]["params"]["control_states"]["env"]["controller"]["level"] = 101
    expect_error(lambda: normalize_presets(bad))
    bad = deepcopy(presets)
    bad["fan"]["night"]["mode"] = "TIMER"
    expect_error(lambda: normalize_presets(bad))
    rt, saved = runtime()
    original = deepcopy(rt.config)
    apply_presets(rt.config, presets)
    with patch("core.profile.get_profile", return_value="TAG"):
        assert get_device_mode("fan", runtime=rt) == "ENV"
        assert (
            get_device_params("fan", runtime=rt)["control_states"]["env"]["controller"][
                "level"
            ]
            == 60
        )
        assert _device_dependencies(rt, "fan", "ENV") == {"humidity"}
    with patch("core.profile.get_profile", return_value="NACHT"):
        assert (
            get_device_params("fan", runtime=rt)["control_states"]["env"]["controller"][
                "level"
            ]
            == 35
        )
        assert get_device_env_config("fan", runtime=rt)["use_hum"] is False
        assert _device_dependencies(rt, "fan", "ENV") == set()
        with patch("core.devices._assert_hardware_for_active_mode"):
            update_device_config("fan", {"params": {"interval_on": 123}}, runtime=rt)
        assert rt.config["DEVICE_NIGHT_PRESETS"]["fan"]["params"]["interval_on"] == 123
        assert "interval_on" not in rt.config["DEVICE_PARAMS"]["fan"]
        before_edit = deepcopy(rt.config)
        expect_error(
            lambda: update_device_config(
                "fan",
                {"settings_phase": "day", "params": {"interval_on": 999}},
                runtime=rt,
            )
        )
        assert rt.config == before_edit
    import core.control as control

    rt.state.fan_on = False
    rt.state.live_state.update(
        hum=70, hum_target=62, hum_tol=3, temp=24, temp_target=24, temp_tol=1
    )
    rt.config["DEVICE_NIGHT_PRESETS"]["fan"]["env_config"]["use_hum"] = True
    for phase, level in [("TAG", 60), ("NACHT", 35)]:
        with patch("core.profile.get_profile", return_value=phase), patch.object(
            control, "vpd_manages_device", return_value=False
        ), patch.object(control, "apply_device_state") as output:
            control.control_device("fan", runtime=rt)
            assert output.call_args.args[1]["controller"]["level"] == level
    assert capture_presets(rt.config)["fan"]["night"]["params"]["interval_on"] == 123
    rt.config["DEVICE_NIGHT_PRESETS"]["fan"]["mode"] = "OFF"
    with patch("core.profile.get_profile", return_value="NACHT"), patch.object(
        control, "apply_device_state"
    ) as output:
        control.control_device("fan", runtime=rt)
        assert output.call_args.args[1]["power"] is False
    assert rt.config["SENSOR_ASSIGNMENTS"] == original["SENSOR_ASSIGNMENTS"]
    assert rt.config["IP_FAN"] == original["IP_FAN"]
    # Controller capability and both day/night modes are checked before commit.
    checked = []
    with patch(
        "core.devices._assert_hardware_for_active_mode",
        side_effect=lambda d, m, r: checked.append(m),
    ), patch(
        "core.capability_routing.controller_assignment_for_config",
        return_value={"target_id": "blower"},
    ), patch(
        "core.capability_routing.spiderfarmer_control_targets",
        return_value=[{"id": "blower", "family": "blower", "capabilities": ["level"]}],
    ):
        validate_activation(rt, presets)
    assert checked == ["ENV", "ENV"]
    template = {
        key: deepcopy(DEFAULT_CONFIG[key]) for key in profile.PROFILE_SETTING_KEYS
    }
    template["DEVICE_PRESETS"] = presets
    rt, saved = runtime()
    before = deepcopy(rt.config)
    with tempfile.TemporaryDirectory() as temp, patch.object(
        profile, "PROFILE_FILE", str(Path(temp) / "profiles.json")
    ), patch.object(
        profile, "PROFILES", {"active": "old", "profiles": {"test": deepcopy(template)}}
    ):
        profile.update_profile("test", template)
        assert rt.config == before and not saved  # Draft save never applies devices.
        with patch.object(
            profile,
            "validate_activation",
            side_effect=ValueError("night hardware missing"),
        ):
            expect_error(lambda: profile.apply_profile("test", runtime=rt))
        assert rt.config == before and not saved
        with patch.object(profile, "validate_activation"):
            assert profile.apply_profile("test", runtime=rt)
        assert (
            rt.config["DEVICE_PARAMS"]["fan"]["control_states"]["env"]["controller"][
                "level"
            ]
            == 60
        )
        assert (
            saved[-1]["DEVICE_NIGHT_PRESETS"]["fan"]["params"]["control_states"]["env"][
                "controller"
            ]["level"]
            == 35
        )
        assert rt.config["IP_FAN"] == before["IP_FAN"]
        # An older browser saving climate fields cannot erase device presets.
        old_client = deepcopy(template)
        old_client.pop("DEVICE_PRESETS")
        assert profile.update_profile("test", old_client)["DEVICE_PRESETS"] == presets
        # A legacy preset does not silently reset any current device settings.
        profile.PROFILES["profiles"]["legacy"] = old_client
        devices_before = deepcopy(rt.config["DEVICE_PARAMS"])
        profile.apply_profile("legacy", runtime=rt)
        assert rt.config["DEVICE_PARAMS"] == devices_before
    other, _ = runtime()
    assert not other.config.get("DEVICE_NIGHT_PRESETS")
    print(
        "✅ Geräteprofile: Tag/Nacht, Hardwareprüfung, getrennte Stationen, Entwurf/Aktivierung, Persistenz und Altprofile geprüft"
    )


if __name__ == "__main__":
    main()
