"""Growstar 3.18.22 / ENERGY.CAMERA.1."""

RELEASE = {
    "version": "3.18.22",
    "date": "2026-12-20",
    "phase": "ENERGY.CAMERA.1",
    "title": "Energie-Details per Kachel und stationsbezogene Kamera-Verbindungen",
    "summary": "Vom Überblick direkt in die Auswertung springen, Kamera-Verbindungen je Station verwalten.",
    "changes": [
        "Die Energie-Kacheln öffnen ihre zugehörige Detailauswertung und springen direkt dorthin.",
        "Gesamtverbrauch je Gerät und Angaben zum letzten Gesamt-Reset sind direkt erreichbar.",
        "Verbindungen zeigt nur Kameras der ausgewählten Station; beim Hinzufügen ist die Station vorbelegt.",
        "Das zentrale Kamera-Menü bleibt stationsübergreifend, Verbindungslinks öffnen die passende Station.",
    ],
    "tests": [
        "python3 tests/regression/check_energy_camera_navigation.py",
        "python3 tests/regression/check_hardware_module_navigation.py",
        "python3 tests/regression/check_growcam_auth.py",
        "python3 tests/regression/check_growcam_multi_camera.py",
        "python3 tests/regression/check_energy_periods.py",
    ],
}
