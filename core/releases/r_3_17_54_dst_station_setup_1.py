RELEASE = {
    "version": "3.17.54",
    "date": "2026-10-29",
    "phase": "DST.STATION.SETUP.1",
    "title": "Sommer- und Winterzeit im Grow Station Setup",
    "summary": "Zeitumstellung wird je Station im Setup eingestellt und bleibt beim Profilwechsel erhalten.",
    "changes": [
        "Großer Schalter Sommer- und Winterzeit berücksichtigen im Grow Station Setup, mit Erklärung für Ein und Aus.",
        "Einstellung aus Klima- und Profilseiten entfernt; alte Profilvorlagen überschreiben die Stationswahl nicht mehr.",
        "Bestehende Stationswerte und Zeitbasis bleiben erhalten; Änderungen im Setup werden sofort gespeichert.",
    ],
    "tests": ["python3 tests/regression/check_dst_station_setup.py", "python3 tests/regression/check_dst_night_duration.py", "python3 tests/regression/check_profile_draft_management.py"],
}
