# core/helpers.py

import datetime
import math
import time

# =========================================
# 🌱 HILFSFUNKTIONEN
# =========================================

def calculate_vpd(temp_c, humidity):
    svp = 0.6108 * math.exp((17.27 * temp_c) / (temp_c + 237.3))
    avp = svp * (humidity / 100.0)
    return round(svp - avp, 3)


def calculate_target_vpd(temp_target, humidity_target):
    """Berechnet einen sicheren VPD-Sollwert aus zwei Klima-Sollwerten.

    Die Live-State-API darf während des Starts kurz unvollständige Werte sehen.
    Statt daraus einen HTTP-Fehler oder ``NaN`` zu erzeugen, liefert diese
    Anzeigehilfe in diesem Fall ``None``. Die eigentliche VPD-Messwertformel
    bleibt unverändert zentral in :func:`calculate_vpd`.
    """

    try:
        temperature = float(temp_target)
        humidity = float(humidity_target)
    except (TypeError, ValueError):
        return None

    if (
        not math.isfinite(temperature)
        or not math.isfinite(humidity)
        or temperature <= -237.3
        or humidity < 0.0
        or humidity > 100.0
    ):
        return None

    try:
        return calculate_vpd(temperature, humidity)
    except (OverflowError, ZeroDivisionError, ValueError):
        return None

def minutes_now():
    now = datetime.datetime.now()
    return now.hour * 60 + now.minute


def local_utc_offset_min(now=None):
    """UTC offset of the host's local civil timezone at one real instant."""
    instant = time.time() if now is None else float(now)
    clock = time.localtime(instant)
    if hasattr(clock, "tm_gmtoff"):
        return int(clock.tm_gmtoff // 60)
    offset = datetime.datetime.fromtimestamp(instant).astimezone().utcoffset()
    return int(offset.total_seconds() // 60)


def schedule_second(cfg, *, now=None):
    """A station's continuous 24-hour clock, or the original wall clock.

    Capturing the UTC offset when the option is enabled makes this virtual
    clock advance normally through both DST changes. Consequently both the
    daylight and dark intervals retain their configured real duration.
    """
    instant = time.time() if now is None else float(now)
    clock = time.localtime(instant)
    wall_second = clock.tm_hour * 3600 + clock.tm_min * 60 + clock.tm_sec
    if not cfg.get("DST_KEEP_NIGHT_DURATION", 0):
        return wall_second
    current_offset = local_utc_offset_min(instant)
    anchor = cfg.get("DST_ANCHOR_OFFSET_MIN")
    try:
        anchor = int(anchor) if anchor is not None else current_offset
    except (TypeError, ValueError):
        anchor = current_offset
    return (wall_second + (anchor - current_offset) * 60) % 86400


def schedule_minute(cfg, *, now=None):
    return schedule_second(cfg, now=now) // 60


def schedule_day_key(cfg, *, now=None):
    """A stable date for once-per-day triggers in fixed-cycle mode."""
    instant = time.time() if now is None else float(now)
    if not cfg.get("DST_KEEP_NIGHT_DURATION", 0):
        return datetime.date.fromtimestamp(instant).isoformat()
    anchor = cfg.get("DST_ANCHOR_OFFSET_MIN")
    offset = local_utc_offset_min(instant) if anchor is None else int(anchor)
    return (
        datetime.datetime.fromtimestamp(instant, datetime.timezone.utc)
        + datetime.timedelta(minutes=offset)
    ).date().isoformat()


def next_schedule_timestamp(cfg, target_min, *, now=None):
    """Next real timestamp matching a virtual clock minute."""
    instant = time.time() if now is None else float(now)
    remaining = (int(target_min) % 1440 * 60 - schedule_second(cfg, now=instant)) % 86400
    return instant + (remaining if remaining else 86400)

def is_night(now_min, night_start, day_start):
    # NACHT ist IMMER das Intervall zwischen night_start und day_start
    if night_start < day_start:
        return night_start <= now_min < day_start
    else:
        return now_min >= night_start or now_min < day_start

def in_ramp_window(now_min, target_start, ramp_duration):
    ramp_start = target_start - ramp_duration

    if ramp_start >= 0:
        return ramp_start <= now_min < target_start
    else:
        ramp_start += 1440
        return now_min >= ramp_start or now_min < target_start

def minute_distance(a, b):
    return min(
        (a - b) % 1440,
        (b - a) % 1440
    )

def in_time_window(now_min, start, end):
    if start < end:
        return start <= now_min < end
    else:
        return now_min >= start or now_min < end
