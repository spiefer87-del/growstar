"""Growstar 3.18.0 / PROFILE.DEVICES.DAY.NIGHT.1."""

RELEASE = {
    "version": "3.18.0",
    "date": "2026-12-04",
    "phase": "PROFILE.DEVICES.DAY.NIGHT.1",
    "title": "Vollständige Geräteprofile für Tag und Nacht",
    "summary": "Vegetation, Blüte und Trocknung speichern optional auch Gerätemodi, Leistungen und Zeitprogramme.",
    "changes": [
        "Pro Gerät ein Tagesprofil und optional eigene Nachtwerte mit Betriebsart, Controllerwerten, ENV-Bedingungen und Zeit-/Intervallprogrammen.",
        "Geräte werden explizit in die Vorlage aufgenommen; alte Profile und nicht ausgewählte Geräte behalten ihr bisheriges Verhalten.",
        "Aktuelle Stationswerte können inklusive Geräte übernommen werden; Speichern bearbeitet nur die Vorlage, Aktivieren prüft beide Phasen gegen die Stationshardware.",
        "Sensoren, Hardwarezuordnungen, Zugangsdaten, Sommerzeitpolitik und Sicherheitsgrenzen bleiben bei der Station.",
        "Regelung, Safety und LIVE-Preflight verwenden die wirksamen Tag-/Nachtwerte; die Geräteseite kennzeichnet die bearbeitete Phase.",
    ],
    "tests": [
        "python3 tests/regression/check_profile_devices.py",
        "python3 tests/regression/check_profile_draft_management.py",
        "python3 tests/regression/check_profile_current_copy.py",
        "python3 tests/regression/check_fan_env_hysteresis.py",
        "python3 tests/regression/check_vpd_intelligent_control.py",
        "node tests/regression/check_profile_device_editor.js",
    ],
}
