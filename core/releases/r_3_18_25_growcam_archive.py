"""Growstar 3.18.25 / GROWCAM.ARCHIVE.1."""

RELEASE = {
    "version": "3.18.25",
    "date": "2026-12-25",
    "phase": "GROWCAM.ARCHIVE.1",
    "title": "Zeitraffer nach Zeitraum und Mehrfachauswahl im Archiv",
    "summary": "Der Export verwendet nur Bilder aus dem gewählten Zeitraum, der Kamera und dem angezeigten Durchgang.",
    "changes": [
        "Die Datumsauswahl umfasst beide Kalendertage in der Ortszeit des Raspberry Pi.",
        "Vor dem Export sind Bildzahl, geschätzte Videolänge und die passenden Vorschaubilder verfügbar.",
        "Im Archiv lassen sich einzelne Bilder oder die sichtbare Seite markieren und nach Bestätigung löschen.",
        "Die Archivwahl lässt den laufenden Aufnahmeplan unverändert. Die Startuhrzeit für den Aufnahmetakt wird wieder gespeichert.",
        "Kamera und Zeitraffer behalten beim Wechsel die Kameraauswahl. Videoaufnahme und Einstellungen sind aufklappbar.",
    ],
    "tests": [
        "python3 tests/regression/check_growcam_archive.py",
        "python3 tests/regression/check_growcam_integration.py",
        "python3 tests/regression/check_growcam_hub.py",
        "python3 tests/regression/check_growcam_station_cameras.py",
        "python3 tests/regression/check_growcam_auth.py",
        "python3 tests/regression/check_growcam_multi_camera.py",
        "python3 tests/regression/check_growcam_recording_and_photo.py",
        "python3 tests/regression/check_camera_health_alerts.py",
    ],
}
