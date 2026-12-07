"""Growstar 3.18.3 / CHART.SENSOR.SOURCES.1."""

RELEASE = {
    "version": "3.18.3",
    "date": "2026-12-07",
    "phase": "CHART.SENSOR.SOURCES.1",
    "title": "Kompakte Außenkacheln und Messquellen im Diagramm",
    "summary": "Außenkacheln zeigen kurze Titel und einheitliche Unterzeilen; Sensorquellen stehen dezent in den Diagrammen.",
    "changes": [
        "Außenkacheln heißen Temperatur und Feuchtigkeit; die Unterzeile kennzeichnet Außentemperatur und Außenfeuchtigkeit.",
        "Sensornamen entfallen in den Dashboard-Kacheln.",
        "Zeitverläufe, Vergleich, Live und VPD-Chart nennen die aktuellen Quellen der ausgewählten Messgrößen.",
        "Aktive Fallback-Sensoren werden gekennzeichnet; VPD nennt die verwendeten Temperatur- und Feuchtequellen.",
        "Quellenhinweise zeigen den Abfragestand und unterscheiden aktuelle Zuordnung von nicht gespeicherter historischer Herkunft.",
    ],
    "tests": [
        "node tests/regression/check_chart_sources.js",
        "node tests/regression/check_outside_dashboard_tiles.js",
        "node tests/regression/check_environment_single_chart_runtime.js",
        "python3 tests/regression/check_environment_single_chart.py",
        "python3 tests/regression/check_vpd_chart.py",
        "python3 tests/regression/check_release_loader.py",
    ],
}
