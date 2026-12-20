"""Growstar 3.18.23 / GROWCAM.STATIONS.1."""

RELEASE = {
    "version": "3.18.23",
    "date": "2026-12-20",
    "phase": "GROWCAM.STATIONS.1",
    "title": "Mehrere Kameras pro Grow-Station",
    "summary": "Unter Verbindungen lassen sich für jede Station weitere Kameras einrichten und einzeln verwalten.",
    "changes": [
        "Kamera hinzufügen bleibt auch bei bereits zugeordneten Kameras verfügbar.",
        "Neue Stationen stehen nach dem Öffnen der Verbindungen direkt zur Auswahl.",
        "Bei mehreren aktiven Kameras öffnet LIVE die Auswahl der jeweiligen Station.",
        "Die zentrale Kameraansicht öffnet die passende Verbindung. Standbild und Livebild behalten die gewählte Kamera bei.",
        "Beim Hinzufügen werden identische Verbindungen innerhalb einer Station erkannt.",
    ],
    "tests": [
        "python3 tests/regression/check_growcam_station_cameras.py",
        "python3 tests/regression/check_growcam_multi_camera.py",
        "python3 tests/regression/check_growcam_auth.py",
        "python3 tests/regression/check_growcam_integration.py",
        "python3 tests/regression/check_connections_accordion.py",
        "python3 tests/regression/check_hardware_module_navigation.py",
        "python3 tests/regression/check_energy_camera_navigation.py",
    ],
}
