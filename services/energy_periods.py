"""Small permanent daily totals in the existing energy database."""
from calendar import monthrange
from datetime import date, datetime, time, timedelta
from math import isfinite

DAY = timedelta(days=1)
ALL = "__controller__"


def prepare(db, reset_min):
    db.execute("""CREATE TABLE IF NOT EXISTS energy_days(
        scope TEXT NOT NULL, day TEXT NOT NULL, kwh REAL NOT NULL,
        estimated INTEGER NOT NULL, incomplete INTEGER NOT NULL,
        first_ts INTEGER NOT NULL, last_ts INTEGER NOT NULL,
        PRIMARY KEY(scope, day))""")
    db.execute("""CREATE TABLE IF NOT EXISTS energy_meter_cursor(
        station TEXT NOT NULL, device TEXT NOT NULL, endpoint TEXT NOT NULL,
        raw REAL NOT NULL, ts INTEGER NOT NULL, day TEXT NOT NULL,
        PRIMARY KEY(station, device))""")
    if not db.execute("SELECT 1 FROM energy_days LIMIT 1").fetchone():
        # Old rows contain a running day value. Summing samples would multiply usage.
        db.execute("""INSERT OR IGNORE INTO energy_days
            SELECT tent_id, date(ts,'unixepoch','localtime',?), max(0,max(today_kwh)),
                   1, 0, min(ts), max(ts) FROM energy_history
            GROUP BY tent_id, date(ts,'unixepoch','localtime',?)""",
            (f"-{reset_min} minutes",)*2)


def _add(db, scope, day, value, ts, incomplete, seed=False):
    db.execute("""INSERT INTO energy_days VALUES(?,?,?,0,?,?,?)
        ON CONFLICT(scope, day) DO UPDATE SET
        kwh=CASE WHEN ? AND energy_days.estimated THEN max(energy_days.kwh,excluded.kwh)
                 ELSE energy_days.kwh+excluded.kwh END,
        incomplete=max(energy_days.incomplete, excluded.incomplete),
        last_ts=max(energy_days.last_ts,excluded.last_ts)""",
        (scope, day, value, int(incomplete), ts, ts, int(seed)))


def record(db, snapshots, context, now):
    """Use physical meter deltas so software resets do not erase period usage."""
    day = context["day"]
    boundary = context["started_at"]
    total, any_point, partial, initial = 0.0, False, False, True
    for station, devices in snapshots.items():
        amount, seen, gap, seed = 0.0, False, False, True
        for device, item in devices.items():
            raw = item.get("raw_total")
            if not item.get("available") or raw is None or not isfinite(float(raw)):
                gap = True
                continue
            raw = float(raw)
            endpoint = f"{item.get('host')}:{item.get('relay')}"
            previous = db.execute("""SELECT endpoint,raw,ts,day FROM energy_meter_cursor
                WHERE station=? AND device=?""", (station, device)).fetchone()
            if previous and now <= previous[2]:
                continue
            seen = True
            if previous:
                seed = False
            if not previous or previous[0] != endpoint:
                # A new endpoint has no trustworthy lifetime baseline.
                amount += max(0, float(item.get("today") or 0)) if not previous else 0
                gap |= bool(previous) or now-boundary > 300
            elif raw < previous[1]:
                gap = True
            else:
                delta = raw - previous[1]
                seconds = now-previous[2]
                gap |= seconds > 300
                if previous[3] != day:
                    if seconds > 300 or not previous[2] <= boundary <= now:
                        # Do not charge a multi-day outage entirely to the return day.
                        delta = min(delta, max(0, float(item.get("today") or 0)))
                        db.execute("UPDATE energy_days SET incomplete=1 WHERE day=? AND scope IN (?,?)",
                                   (previous[3], station, ALL))
                    else:
                        earlier = delta * (boundary-previous[2]) / seconds
                        if earlier:
                            for scope in (station, ALL):
                                _add(db, scope, previous[3], earlier, boundary-1, False)
                        delta -= earlier
                amount += delta
            db.execute("INSERT OR REPLACE INTO energy_meter_cursor VALUES(?,?,?,?,?,?)",
                       (station, device, endpoint, raw, now, day))
        partial |= gap
        if seen:
            _add(db, station, day, amount, now, gap, seed)
            total += amount
            any_point = True
            initial &= seed
        elif gap:
            db.execute("UPDATE energy_days SET incomplete=1 WHERE day=? AND scope=?", (day, station))
    if any_point:
        _add(db, ALL, day, total, now, partial, initial)


def _parse(value):
    try:
        result = date.fromisoformat(value)
        if result.isoformat() == value and 1970 <= result.year <= 9998:
            return result
    except (TypeError, ValueError):
        pass
    raise ValueError("Bitte ein gültiges Datum auswählen.")


def window(period, today, anchor=None, start=None, end=None):
    if period == "custom":
        first, last = _parse(start), _parse(end)
        if last < first or last > today:
            raise ValueError("Das Enddatum muss zwischen Startdatum und aktuellem Energietag liegen.")
        return first, last, None, None
    d = _parse(anchor) if anchor else today
    if d > today:
        raise ValueError("Der Zeitraum liegt in der Zukunft.")
    if period == "week":
        first = d - timedelta(days=d.weekday())
        last = first + 6*DAY
    elif period in ("month", "quarter", "year"):
        months = {"month":1, "quarter":3, "year":12}[period]
        month = ((d.month-1)//months)*months+1
        first = d.replace(month=month, day=1)
        last_month = month+months-1
        last = date(d.year, last_month, monthrange(d.year, last_month)[1])
    else:
        raise ValueError("Unbekannter Auswertungszeitraum.")
    previous = first - DAY if first > date(1970, 1, 1) else None
    following = last + DAY if last < today else None
    return first, min(today, last), previous, following


def report(db, settings, period, *, anchor=None, start=None, end=None, station=None, now):
    today = _parse(settings["current_day"])
    first, last, prev, nxt = window(period, today, anchor, start, end)
    scope = station or ALL
    price = settings["power_price"]
    rows = db.execute("""SELECT day,kwh,estimated,incomplete,first_ts,last_ts
        FROM energy_days WHERE scope=? AND day BETWEEN ? AND ? ORDER BY day""",
        (scope, first.isoformat(), last.isoformat())).fetchall()
    total = sum(row[1] for row in rows) if rows else None
    count = (last-first).days + 1
    grouped = {}
    monthly = count > 62
    for i in range(count):
        key = (first+DAY*i).isoformat()[:7 if monthly else 10]
        grouped.setdefault(key, dict(label=key, kwh=None, days=0, expected=0, partial=False))["expected"] += 1
    partial = estimated = 0
    for day, value, legacy, gap, first_ts, last_ts in rows:
        if day == settings["current_day"]:
            gap |= now-last_ts > 300
        elif not legacy:
            # Even a final outage with no later meter reading must be visible.
            hour, minute = divmod(settings["day_reset_min"], 60)
            stop = datetime.combine(date.fromisoformat(day)+DAY, time(hour, minute))
            gap |= stop.timestamp()-last_ts > 300
        partial += int(bool(gap))
        estimated += int(bool(legacy))
        group = grouped[day[:7 if monthly else 10]]
        group["days"] += 1
        group["kwh"] = (group["kwh"] or 0) + value
        group["partial"] |= bool(gap or legacy)
    for group in grouped.values():
        group["partial"] |= group["days"] != group["expected"]
        if group["kwh"] is not None:
            group["cost"] = round(group["kwh"]*price, 2)
            group["kwh"] = round(group["kwh"], 3)
    return dict(success=True, period=period, start=str(first), end=str(last), today=str(today),
                previous=str(prev) if prev else None, next=str(nxt) if nxt else None,
                days=len(rows), expected=count, estimated=estimated, incomplete=partial,
                kwh=round(total,3) if rows else None, cost=round(total*price,2) if rows else None,
                average=round(total/len(rows),3) if rows else None,
                price=price, monthly=monthly, series=list(grouped.values()))
