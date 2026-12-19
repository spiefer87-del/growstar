"""Growstar 3.18.19 / GROWCAM.AUTH.1."""

RELEASE = {
    "version": "3.18.19",
    "date": "2026-12-19",
    "phase": "GROWCAM.AUTH.1",
    "title": "GrowCam-Anmeldung und Verbindungstest",
    "summary": "Lokale RTSP-Zugänge lassen sich pro Kamera speichern und einzeln prüfen.",
    "changes": [
        "Bei abgelehnter Anmeldung pausiert die betroffene Kamera bis zu einem erfolgreichen Test.",
        "Der Verbindungstest liest ein Bild ohne Archivierung und funktioniert auch bei deaktivierten Aufnahmen.",
        "Der Watchdog meldet eine abgelehnte Anmeldung und unterscheidet sie von Netzwerkfehlern.",
    ],
    "tests": [
        "python3 tests/regression/check_growcam_auth.py",
        "python3 tests/regression/check_growcam_integration.py",
        "python3 tests/regression/check_growcam_multi_camera.py",
        "python3 tests/regression/check_camera_health_alerts.py",
    ],
}
