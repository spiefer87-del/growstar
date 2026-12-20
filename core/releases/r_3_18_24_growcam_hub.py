"""Growstar 3.18.24 / GROWCAM.HUB.1."""

RELEASE = {
    "version": "3.18.24",
    "date": "2026-12-20",
    "phase": "GROWCAM.HUB.1",
    "title": "Gemeinsames Livebild und optionale Standbilder",
    "summary": "Growstar bündelt die Kamerazugriffe. Der Zeitraffer läuft unabhängig von automatischen Standbildern.",
    "changes": [
        "Medien → Kamera startet mit dem letzten Bild. Live startet auf Wunsch und endet beim Verlassen der Ansicht.",
        "Mehrere Zuschauer teilen sich je Kamera einen Eingang. Zeitraffer und Fotos übernehmen bei Bedarf ein aktuelles Bild.",
        "Automatische Standbilder lassen sich pro Kamera einschalten. Nach dem Update sind sie zunächst aus.",
        "Eine Videoaufnahme speichert das Original und liefert gleichzeitig die Vorschau.",
        "Kameraverbindungen zeigt Zuschauer, Verbindungsversuche, Fehler und übernommene Bilder seit dem Dienststart.",
        "Eine abgelehnte Anmeldung pausiert weiterhin nur die betroffene Kamera.",
    ],
    "tests": [
        "python3 tests/regression/check_growcam_hub.py",
        "python3 tests/regression/check_growcam_auth.py",
        "python3 tests/regression/check_growcam_station_cameras.py",
        "python3 tests/regression/check_growcam_integration.py",
        "python3 tests/regression/check_growcam_multi_camera.py",
        "python3 tests/regression/check_growcam_recording_and_photo.py",
        "python3 tests/regression/check_camera_health_alerts.py",
    ],
}
