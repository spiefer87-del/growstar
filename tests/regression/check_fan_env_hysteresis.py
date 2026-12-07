#!/usr/bin/env python3
"""Exercise the full classic fan loop, with accepted/blocked actuator outputs."""
from pathlib import Path
from threading import RLock
from types import SimpleNamespace
from unittest.mock import patch
import sys
import types

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
if "requests" not in sys.modules:
    requests = types.ModuleType("requests")
    requests.RequestException = type("RequestException", (Exception,), {})
    requests.Timeout = requests.ConnectionError = requests.RequestException
    requests.get = requests.post = lambda *a, **k: None
    sys.modules["requests"] = requests
import core.control as control


def runtime(*, standby=False, shadow=False):
    return SimpleNamespace(
        tent_id="test", state_lock=RLock(), control_enabled=not shadow,
        shadow_outputs={}, blocked=False, reasons=[],
        state=SimpleNamespace(fan_on=False, live_state={
            "temp":23.2, "temp_target":23.5, "temp_tol":1,
            "hum":64.9, "hum_target":62.0, "hum_tol":3.0,
        }),
        config={"DEVICE_MODES":{"fan":"ENV"},
            "DEVICE_ENV_CONFIG":{"fan":{"use_hum":True,"use_temp":False,
                "direction":"HIGH","logic":"OR","standby_enabled":standby}},
            "DEVICE_PARAMS":{"fan":{"control_states":{
                "env":{"power":True,"controller":{"level":80}},
                "env_standby":{"power":True,"controller":{"level":25}},
            }}}},
    )


def output(device, state, *, runtime=None, reason=""):
    rt=runtime
    rt.reasons.append(reason)
    if not rt.blocked:
        if rt.control_enabled:rt.state.fan_on=state["power"]
        else:rt.shadow_outputs["fan"]=state["power"]


def step(rt, hum):
    rt.state.live_state["hum"]=hum
    control.control_device("fan", runtime=rt)
    return rt.state.live_state.get("fan_env_phase")


def main():
    with patch.object(control,"resolve_runtime",side_effect=lambda runtime=None:runtime), \
         patch.object(control,"get_device_env_config",side_effect=lambda d,runtime=None:runtime.config["DEVICE_ENV_CONFIG"].get(d,{})), \
         patch.object(control,"get_device_mode",side_effect=lambda d,runtime=None:runtime.config["DEVICE_MODES"][d]), \
         patch.object(control,"get_device_params",side_effect=lambda d,runtime=None:runtime.config["DEVICE_PARAMS"][d]), \
         patch.object(control,"vpd_manages_device",return_value=False), \
         patch.object(control,"apply_device_state",side_effect=output):
        for shadow in (False,True):
            rt=runtime(shadow=shadow)
            assert step(rt,64.9)=="off"
            assert step(rt,65.0)=="regulation"
            for h in (64.9,64.0,62.1):assert step(rt,h)=="regulation"
            assert step(rt,62.0)=="off"
            assert step(rt,64.9)=="off"
            if shadow:assert not rt.state.fan_on
        rt=runtime(standby=True)
        assert step(rt,64.5)=="standby" and rt.state.fan_on
        assert step(rt,64.5)=="standby"  # Powered standby is not a regulation cycle.
        assert step(rt,65)=="regulation"
        assert step(rt,63)=="regulation"
        assert step(rt,62)=="standby"
        assert "Feuchte 62 % / Soll 62.0 %" in rt.reasons[-1]
        rt=runtime();rt.blocked=True
        step(rt,65)
        assert not rt.state.fan_on
        rt.blocked=False
        assert step(rt,64)=="off"  # Failed start does not create a cycle.
        rt=runtime();step(rt,65)
        for invalid in (None,float("nan"),float("inf")):
            assert step(rt,invalid)=="sensor_unavailable"
            assert not rt.state.fan_on
        assert step(rt,64)=="off"
        step(rt,65);rt.state.hum_stale=True
        assert step(rt,64)=="sensor_unavailable"
        rt.state.hum_stale=False
        assert step(rt,64)=="off"
        # Another station's active cycle cannot activate this one.
        a,b=runtime(),runtime();step(a,65)
        assert step(a,64)=="regulation" and step(b,64)=="off"
        # OR and AND retain their configured meaning, including temperature.
        rt=runtime();rt.config["DEVICE_ENV_CONFIG"]["fan"]["use_temp"]=True
        assert step(rt,65)=="regulation"  # Cold temperature does not veto humidity with OR.
        assert step(rt,63)=="regulation"
        rt.config["DEVICE_ENV_CONFIG"]["fan"]["logic"]="AND"
        assert step(rt,63)=="off"
        # Changing the active target uses the new target, not a stale one.
        rt=runtime();step(rt,65);rt.state.live_state["hum_target"]=60
        assert step(rt,61)=="regulation" and step(rt,60)=="off"
        # Manual output and a return to ENV do not inherit an active latch.
        rt=runtime();step(rt,65);rt.config["DEVICE_MODES"]["fan"]="ON"
        control.control_device("fan",runtime=rt)
        rt.config["DEVICE_MODES"]["fan"]="ENV"
        assert step(rt,64)=="off"
        rt=runtime();rt.state.live_state["hum_tol"]=0
        assert step(rt,62)=="off" and step(rt,62)=="off"
    print("✅ Fan: 65 → 62 %, Standby, SHADOW, blockierter Start, Sensorverlust, Stations-/Moduswechsel und OR/AND geprüft")


if __name__=="__main__":main()
