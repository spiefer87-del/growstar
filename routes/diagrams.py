from flask import jsonify, request, send_file

import sqlite3
import time

from core.tents import DEFAULT_TENT_ID, manager as tent_manager, validate_tent_id


_RANGE_MAP = {
    "45m": 45 * 60,
    "1h": 1 * 3600,
    "6h": 6 * 3600,
    "24h": 24 * 3600,
    "48h": 48 * 3600,
    "7d": 7 * 24 * 3600,
    "30d": 30 * 24 * 3600,
}


def _validated_tent_id(tent_id):
    try:
        tent_id = validate_tent_id(tent_id)
    except ValueError:
        return None
    if tent_manager.get(tent_id) is None:
        return None
    return tent_id


def _history_rows(tent_id, range_key, data_type, bounds=None, *, include_gaps=False):
    seconds = _RANGE_MAP.get(range_key, 24 * 3600)
    since, until = bounds if bounds is not None else (int(time.time()) - seconds, int(time.time()))

    db = sqlite3.connect("data.db")
    c = db.cursor()

    try:
        if data_type == "temp":
            c.execute(
                """
                SELECT ts, temp, temp_target
                FROM temp_history
                WHERE tent_id = ? AND ts BETWEEN ? AND ?
                ORDER BY ts ASC
                """,
                (tent_id, since, until),
            )
            return [
                {"ts": r[0], "temp": r[1], "target": r[2]}
                for r in c.fetchall()
                if include_gaps or r[1] is not None
            ]

        if data_type == "hum":
            c.execute(
                """
                SELECT ts, hum, hum_target
                FROM temp_history
                WHERE tent_id = ? AND ts BETWEEN ? AND ?
                ORDER BY ts ASC
                """,
                (tent_id, since, until),
            )
            return [
                {"ts": r[0], "hum": r[1], "target": r[2]}
                for r in c.fetchall()
                if include_gaps or r[1] is not None
            ]

        if data_type == "climate":
            c.execute(
                """
                SELECT ts, temp, hum, temp_target, hum_target
                FROM temp_history
                WHERE tent_id = ? AND ts BETWEEN ? AND ?
                ORDER BY ts ASC
                """,
                (tent_id, since, until),
            )
            return [
                {"ts": ts, "temp": temp, "hum": hum,
                 "temp_target": temp_target, "hum_target": hum_target}
                for ts, temp, hum, temp_target, hum_target in c.fetchall()
                if include_gaps or temp is not None or hum is not None
            ]

        if data_type == "vpd":
            c.execute(
                """
                SELECT ts, vpd
                FROM temp_history
                WHERE tent_id = ? AND ts BETWEEN ? AND ?
                ORDER BY ts ASC
                """,
                (tent_id, since, until),
            )
            return [
                {"ts": r[0], "vpd": r[1]}
                for r in c.fetchall()
                if include_gaps or r[1] is not None
            ]

        if data_type == "vpd_chart":
            c.execute(
                """
                SELECT ts, temp, hum, vpd
                FROM temp_history
                WHERE tent_id = ? AND ts BETWEEN ? AND ?
                  AND temp IS NOT NULL AND hum IS NOT NULL
                ORDER BY ts ASC
                """,
                (tent_id, since, until),
            )
            return [
                {"ts": ts, "temp": temp, "hum": hum, "vpd": vpd}
                for ts, temp, hum, vpd in c.fetchall()
                if -30 <= temp <= 60 and 0 <= hum <= 100
            ]

        if data_type == "ppfd":
            c.execute(
                """
                SELECT ts, ppfd
                FROM temp_history
                WHERE tent_id = ? AND ts BETWEEN ? AND ?
                ORDER BY ts ASC
                """,
                (tent_id, since, until),
            )
            return [
                {"ts": r[0], "ppfd": r[1]}
                for r in c.fetchall()
                if r[1] is not None
            ]

        if data_type == "water_temp":
            c.execute(
                """SELECT ts, water_temp FROM temp_history
                   WHERE tent_id = ? AND ts BETWEEN ? AND ?
                   ORDER BY ts ASC""",
                (tent_id, since, until),
            )
            return [
                {"ts": ts, "water_temp": value} for ts, value in c.fetchall()
                if include_gaps or value is not None
            ]

        if data_type == "all":
            c.execute(
                """SELECT ts, temp, hum, vpd, ppfd, water_temp,
                          outside_temp, outside_hum
                   FROM temp_history WHERE tent_id = ? AND ts BETWEEN ? AND ?
                   ORDER BY ts ASC""",
                (tent_id, since, until),
            )
            fields = ("ts", "temp", "hum", "vpd", "ppfd", "water_temp",
                      "outside_temp", "outside_hum")
            return [dict(zip(fields, row)) for row in c.fetchall()]

        return []
    finally:
        db.close()


def _requested_bounds(range_key):
    if range_key != "custom":
        return None
    try:
        start = int(request.args.get("from", ""))
        end = int(request.args.get("to", ""))
    except (TypeError, ValueError):
        raise ValueError("invalid_custom_range")
    if start < 0 or end < start or end - start > 366 * 24 * 3600 or end > int(time.time()) + 86400:
        raise ValueError("invalid_custom_range")
    return start, end


def register(app):

    @app.route("/api/history")
    def api_history():
        """Legacy-Verlauf für tent_1."""
        range_key = request.args.get("range", "24h")
        try:
            bounds = _requested_bounds(range_key)
        except ValueError:
            return jsonify(error="invalid_custom_range"), 400
        return jsonify(
            _history_rows(
                DEFAULT_TENT_ID,
                range_key,
                request.args.get("type", "temp"),
                bounds,
            )
        )

    @app.route("/api/tents/<tent_id>/history")
    def api_tent_history(tent_id):
        tent_id = _validated_tent_id(tent_id)
        if not tent_id:
            return jsonify(success=False, error="tent_not_found"), 404

        range_key = request.args.get("range", "24h")
        try:
            bounds = _requested_bounds(range_key)
        except ValueError:
            return jsonify(error="invalid_custom_range"), 400
        return jsonify(
            _history_rows(
                tent_id,
                range_key,
                request.args.get("type", "temp"),
                bounds,
                include_gaps=request.args.get("gaps") == "1",
            )
        )

    @app.route("/api/reset_history", methods=["POST"])
    def api_reset_history():
        """Legacy: löscht weiterhin bewusst die komplette Historie."""
        try:
            db = sqlite3.connect("data.db")
            c = db.cursor()
            c.execute("DELETE FROM temp_history")
            db.commit()
            db.close()
            print("🧹 Diagramm-Historie zurückgesetzt")
            return jsonify(status="ok", message="Diagramm-Historie gelöscht")
        except Exception as exc:
            print("❌ Reset Fehler:", exc)
            return jsonify(status="error", message=str(exc)), 500

    @app.route("/api/tents/<tent_id>/history/reset", methods=["POST"])
    def api_tent_reset_history(tent_id):
        tent_id = _validated_tent_id(tent_id)
        if not tent_id:
            return jsonify(success=False, error="tent_not_found"), 404

        try:
            db = sqlite3.connect("data.db")
            c = db.cursor()
            c.execute("DELETE FROM temp_history WHERE tent_id = ?", (tent_id,))
            db.commit()
            db.close()
            print(f"🧹 [{tent_id}] Diagramm-Historie zurückgesetzt")
            return jsonify(status="ok", tent_id=tent_id)
        except Exception as exc:
            return jsonify(status="error", message=str(exc)), 500

    @app.route("/api/diagrams/export")
    def export_diagrams():
        return send_file(
            "data.db",
            as_attachment=True,
            download_name="grow_diagrams.db",
        )

    @app.route("/api/diagrams/import", methods=["POST"])
    def import_diagrams():
        with open("data.db", "wb") as f:
            f.write(request.data)
        return {"status": "ok"}
