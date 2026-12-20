"""Growstar 3.18.20 / GROWCAM.RECOVERY.1."""

RELEASE = {
    "version": "3.18.20",
    "date": "2026-12-20",
    "phase": "GROWCAM.RECOVERY.1",
    "title": "GrowCam-Verbindung wiederherstellen",
    "summary": "Neue Zugriffe pro Kamera pausieren und die Verbindung mit einem Testbild prüfen.",
    "changes": [
        "Die Kamera-Verbindungen zeigen den Grund der Pause und die Schritte zur erneuten Einrichtung.",
        "Der Einzeltest übernimmt die eingegebenen Zugangsdaten erst nach einem gültigen Bild.",
        "Alte Bestätigungen nach einer abgelehnten Anmeldung oder erfolgreichen Wiederherstellung verfallen.",
    ],
    "tests": [
        "python3 tests/regression/check_growcam_auth.py",
        "python3 tests/regression/check_growcam_integration.py",
        "python3 tests/regression/check_growcam_multi_camera.py",
        "python3 tests/regression/check_camera_health_alerts.py",
        "python3 tests/regression/check_growcam_recording_and_photo.py",
    ],
}
