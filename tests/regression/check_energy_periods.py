"""Calendar reports, retained history, raw counters and reset scopes without devices."""
import datetime as dt
import sqlite3
import sys
import tempfile
from pathlib import Path
from threading import RLock
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from flask import Flask
from routes import energy as routes
from core.runtime import TentRuntime
from services import energy as e
from services import energy_periods as periods


def check():
    day = dt.date(2026, 12, 20)
    assert periods.window("week", day)[:2] == (dt.date(2026, 12, 14), day)
    assert periods.window("month", day, "2024-02-01")[1] == dt.date(2024, 2, 29)
    assert periods.window("quarter", day, "2026-05-01")[:2] == (dt.date(2026,4,1), dt.date(2026,6,30))
    assert periods.window("year", day, "2025-01-01")[1] == dt.date(2025,12,31)
    rt = TentRuntime(state=None,state_lock=RLock(),config={"POWER_PRICE":0.43, "ENERGY_DAY_RESET_MIN":330},
                         _save_config_callback=lambda cfg: None, tent_id="tent_1", name="Zelt 1",
                         energy_state={}, energy_lock=RLock())
    ts = int(dt.datetime(2026,12,19,5,30).timestamp())
    app=Flask(__name__)
    routes.register(app)
    with tempfile.TemporaryDirectory() as folder, patch.object(e, "ENERGY_DB_FILE", str(Path(folder)/"test.db")), \
         patch.object(e,"get_default_runtime",return_value=rt), patch.object(e,"_HISTORY_SCHEMA_READY",False), \
         patch.object(e,"_HISTORY_LAST_CLEANUP_DAY",None), patch.object(e,"enqueue_event"):
        with sqlite3.connect(e.ENERGY_DB_FILE) as db:
            db.execute("CREATE TABLE energy_history(id INTEGER PRIMARY KEY, ts INTEGER, bucket_ts INTEGER, tent_id TEXT, power_w REAL, today_kwh REAL, UNIQUE(bucket_ts,tent_id))")
            for i, reading in enumerate([1.2, 3.2, 3.5]):
                db.execute("INSERT INTO energy_history VALUES(NULL,?,?,?,?,?)",
                           (ts-600+i*120,ts-600+i*120,e.ENERGY_CONTROLLER_ID,50,reading))
            db.execute("CREATE TABLE grow_events(occurred_at INTEGER, category TEXT, event_type TEXT, source_id TEXT)")
            db.execute("INSERT INTO grow_events VALUES(?,'energy','energy_total_reset','controller')",(ts-123,))
        assert e.get_energy_settings(now=ts)["controller_reset_at"] == ts-123
        e.record_energy_total_reset(source="manual",scope="controller",now=ts)
        e.record_energy_total_reset(source="manual",scope="tent_1/light",now=ts+1)
        settings=e.get_energy_settings(now=ts+2)
        assert settings["controller_reset_at"]==ts and settings["last_total_reset_at"]==ts+1
        def poll(t,raw,today):
            rt.energy_state["light"]=dict(available=True,power=25,today=today,raw_total=raw,host="fixture",relay=0)
            e.record_energy_history([rt],now=t)
        def report(start,end,station=None):
            return e.get_period_report("custom",start=start,end=end,station=station,now=ts+90000)
        poll(ts,100,0)
        poll(ts+30,100.2,.2)
        poll(ts+60,100.45,.05)  # manual day reset
        poll(ts+60,100.45,.05)
        poll(ts+90,100.45,.05)
        a=report("2026-12-18","2026-12-19")
        assert a["kwh"]==3.95 and a["days"]==2 and a["cost"]==1.7 and a["estimated"]==1, a
        assert report("2026-12-19","2026-12-19","tent_1")["kwh"]==.45
        assert report("2026-01-01","2026-01-03")["kwh"] is None
        poll(ts+86385,101,.6)
        poll(ts+86415,101.2,0)
        assert report("2026-12-19","2026-12-19")["kwh"]==1.1
        assert report("2026-12-20","2026-12-20")["kwh"]==.1
        poll(ts+86445,0,0)
        assert report("2026-12-20","2026-12-20")["incomplete"]==1
        e._cleanup_energy_history(ts+400*86400)
        assert report("2026-12-18","2026-12-19")["kwh"]==4.6
        with patch.object(e.time,"time",return_value=ts+90000):
            client=app.test_client()
            for query in ("period=unknown","period=custom&start=2026-12-19&end=2026-12-18",
                          "period=week&anchor=invalid","period=custom&start=2026-01-01&end=2099-12-31"):
                assert client.get("/api/energy/period?"+query).status_code==400
            for key in ("week","month","quarter","year"):
                result=client.get("/api/energy/period?period="+key)
                assert result.status_code==200 and result.json["kwh"]==4.7
    print("OK · Kalender, Abrechnungstag, Rohzähler, Teilresets, Altbestand und Lücken")


if __name__ == "__main__":
    check()
