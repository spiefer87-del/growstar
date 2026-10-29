#!/usr/bin/env python3
"""Both light and dark phases retain their real duration across DST."""

import datetime as dt
import os
from pathlib import Path
import sys
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import DEFAULT_CONFIG
from core.helpers import (
    in_time_window, local_utc_offset_min, next_schedule_timestamp,
    schedule_day_key, schedule_minute,
)
from core.profile import PROFILE_SETTING_KEYS, get_profile, normalize_profile_settings
from core.runtime import TentRuntime
from core import ramp


def stamp(year, month, day, hour, minute=0, *, fold=0):
    return dt.datetime(year, month, day, hour, minute,
                       tzinfo=ZoneInfo("Europe/Berlin"), fold=fold).timestamp()


def check():
    old_tz = os.environ.get("TZ")
    try:
        os.environ["TZ"] = "Europe/Berlin"
        time.tzset()
        fixed = {
            "DAY_START_MIN": 360, "NIGHT_START_MIN": 1080,
            "DST_KEEP_NIGHT_DURATION": 1,
            "DST_ANCHOR_OFFSET_MIN": 120,  # Enabled while summer time applied.
            "RAMP_DURATION_MIN": 30,
        }
        civil = dict(fixed, DST_KEEP_NIGHT_DURATION=0)

        # From summer to winter: 18:00/06:00 becomes 17:00/05:00.
        fall_night = stamp(2026, 10, 24, 18)
        fall_day = stamp(2026, 10, 25, 5)
        fall_evening = stamp(2026, 10, 25, 17)
        next_day = stamp(2026, 10, 26, 5)
        assert [fall_day - fall_night, fall_evening - fall_day,
                next_day - fall_evening] == [43200] * 3
        assert schedule_minute(fixed, now=fall_day - 1) == 359
        assert schedule_minute(fixed, now=fall_day) == 360
        assert schedule_minute(fixed, now=fall_evening - 1) == 1079
        assert schedule_minute(fixed, now=fall_evening) == 1080
        assert schedule_minute(fixed, now=next_day) == 360
        assert next_schedule_timestamp(fixed, 1080, now=fall_day) == fall_evening
        assert next_schedule_timestamp(fixed, 360, now=fall_evening) == next_day
        assert schedule_day_key(fixed, now=fall_day) == "2026-10-25"
        assert [schedule_minute(fixed, now=stamp(2026, 10, 25, 2, 30, fold=f))
                for f in (0, 1)] == [150, 210]

        # Ordinary wall-time mode remains unchanged.
        assert schedule_minute(civil, now=fall_day) == 300
        assert not in_time_window(schedule_minute(civil, now=fall_day), 360, 1080)
        assert stamp(2026, 10, 25, 6) - fall_night == 13 * 3600

        # Spring does not shorten either phase of the same schedule.
        spring_night = stamp(2027, 3, 27, 17)
        spring_day = stamp(2027, 3, 28, 6)
        spring_evening = stamp(2027, 3, 28, 18)
        assert spring_day - spring_night == 43200
        assert spring_evening - spring_day == 43200
        assert schedule_minute(fixed, now=spring_day) == 360

        # Activating in winter anchors the *current* 06/18 wall times;
        # after spring both boundaries move to 07/19.
        winter_anchor = dict(fixed, DST_ANCHOR_OFFSET_MIN=60)
        assert schedule_minute(winter_anchor, now=stamp(2026, 10, 25, 6)) == 360
        assert schedule_minute(winter_anchor, now=stamp(2027, 3, 28, 7)) == 360
        assert local_utc_offset_min(stamp(2026, 10, 25, 6)) == 60

        profile = {key: DEFAULT_CONFIG[key] for key in PROFILE_SETTING_KEYS}
        assert profile["DST_KEEP_NIGHT_DURATION"] == 0
        assert normalize_profile_settings(profile)["DST_KEEP_NIGHT_DURATION"] == 0
        profile["DST_KEEP_NIGHT_DURATION"] = 1
        assert normalize_profile_settings(profile)["DST_KEEP_NIGHT_DURATION"] == 1
        profile["DST_KEEP_NIGHT_DURATION"] = 2
        try:
            normalize_profile_settings(profile)
        except ValueError:
            pass
        else:
            raise AssertionError("Ungültiger Zeitumstellungsmodus wurde gespeichert")

        runtime = TentRuntime(
            tent_id="tent_dst", name="DST", config=fixed,
            state=SimpleNamespace(current_profile=None, live_state={}),
            state_lock=threading.RLock(),
        )
        with patch("core.helpers.time.time", return_value=fall_day):
            assert get_profile(runtime=runtime) == "TAG"
            assert ramp.get_morning_ramp_start(runtime=runtime) == 360
            assert ramp.get_morning_ramp_end(runtime=runtime) == 390
            assert ramp.get_ramp_end_timestamp(390, runtime=runtime) == fall_day + 1800
        runtime.config = civil
        with patch("core.profile.minutes_now", return_value=300):
            assert get_profile(runtime=runtime) == "NACHT"
        print("✅ Tag und Nacht bleiben an beiden Zeitumstellungen je 12 echte Stunden")
    finally:
        if old_tz is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = old_tz
        time.tzset()


if __name__ == "__main__":
    check()
