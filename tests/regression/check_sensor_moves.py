"""Exercise both assignment APIs without changing any station files."""
import sys
from copy import deepcopy
from pathlib import Path
from threading import RLock
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from flask import Flask
from routes import sensors
from services import sensor_moves as moves


def probe(source, field="temperature"):
    return dict(source_id=source, label=source, field=field)


def station(number, fields):
    return SimpleNamespace(tent_id=f"tent_{number}",name=f"Zelt {number}",
        config={moves.KEY:fields}, persist_config=lambda: None,
        state_lock=RLock(), state=SimpleNamespace(live_state={}))


def main():
    app=Flask(__name__)
    sensors.register(app)
    client=app.test_client()
    a=station(1,{"temperature":dict(probe("ggs"),fallback=probe("pico")),
                 "humidity":probe("pico","humidity")})
    b=station(2,{"temperature":probe("other")})
    url="/api/sensors/assignments"
    other="/api/tents/tent_2/sensors/assignments"
    with patch.object(moves,"list_runtimes",return_value=[a,b]), \
         patch.object(moves.manager,"list_tents",return_value=[]), \
         patch.object(sensors,"get_default_runtime",return_value=a), \
         patch.object(sensors,"_find_runtime",return_value=(b,None)), \
         patch.object(sensors,"reset_vpd_control") as reset, \
         patch.object(sensors,"apply_sensor_assignments",return_value=True) as apply:
        old=deepcopy(a.config)
        body={"water_temperature":probe("pico")}
        conflict=client.post(url,json=body)
        assert conflict.status_code==409 and a.config==old and not apply.called and not reset.called
        assert client.post(url,json={**body,"confirmed_moves":conflict.json["moves"]}).status_code==200
        assert "fallback" not in a.config[moves.KEY]["temperature"]
        assert a.config[moves.KEY]["humidity"]["source_id"]=="pico"
        assert a.config[moves.KEY]["water_temperature"]["source_id"]=="pico"
        # Pre-existing conflict, as in the screenshot.
        a.config[moves.KEY]["temperature"]["fallback"]=probe("pico")
        assert len(moves.duplicates(a))==2
        keep={"keep_source":"pico","keep_slot":["water_temperature","primary"]}
        conflict=client.post(url,json=keep)
        assert conflict.status_code==409
        assert client.post(url,json={**keep,"confirmed_moves":conflict.json["moves"]}).status_code==200
        assert not moves.duplicates(a) and not moves.duplicates(b)
        a.config[moves.KEY]["water_temperature"]["fallback"]=probe("spare")
        transfer={"outside_temperature":probe("pico")}
        conflict=client.post(other,json=transfer)
        assert conflict.status_code==409 and "spare" in conflict.json["moves"][0]["effect"]
        confirm={**transfer,"confirmed_moves":conflict.json["moves"]}
        a.config[moves.KEY]["water_temperature"]["fallback"]=probe("different")
        stale=client.post(other,json=confirm)
        assert stale.status_code==409 and "outside_temperature" not in b.config[moves.KEY]
        confirm["confirmed_moves"]=stale.json["moves"]
        previous=(deepcopy(a.config),deepcopy(b.config))
        with patch.object(b,"persist_config",side_effect=OSError):
            assert client.post(other,json=confirm).status_code==400
        assert (a.config,b.config)==previous
        assert client.post(other,json=confirm).status_code==200
        assert a.config[moves.KEY]["water_temperature"]==probe("different")
        assert b.config[moves.KEY]["outside_temperature"]==probe("pico")
        assert client.post(url,json={"offsets":{"TEMP_OFFSET":1}}).status_code==200
        assert client.post(other,json={"humidity":probe("other","humidity")}).status_code==200
        assert client.post(url,json={"temperature":probe("x"),"water_temperature":probe("x")}).status_code==400
    print("OK · Bestätigung, Bestandskonflikte, Fallbacks, mehrere Stationen und Schreibfehler")


if __name__ == "__main__":
    main()
