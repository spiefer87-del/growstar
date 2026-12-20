"""Growstar 3.18.21 / SENSOR.ENERGY.1."""

RELEASE = {
    "version": "3.18.21",
    "date": "2026-12-20",
    "phase": "SENSOR.ENERGY.1",
    "title": "Eindeutige Sensorzuordnung und Energieauswertung",
    "summary": "Messwerte gezielt verschieben und den Stromverbrauch für frei wählbare Zeiträume auswerten.",
    "changes": [
        "Growstar warnt bei mehrfach verwendeten Messwerten, auch über Stationen und Fallbacks hinweg.",
        "Vorhandene Doppelbelegungen lassen sich mit „Hier behalten“ auflösen.",
        "Die Energieübersicht zeigt den letzten Reset der Gesamtanlage unabhängig von Teilresets.",
        "Das Tagesarchiv ermöglicht Wochen-, Monats-, Quartals-, Jahres- und eigene Auswertungen je Station oder für die Gesamtanlage.",
        "Ältere Schätzungen und fehlende Tage sind gekennzeichnet. Die Detailauswertungen sind aufklappbar.",
    ],
    "tests": [
        "python3 tests/regression/check_sensor_moves.py",
        "python3 tests/regression/check_sensor_fallback.py",
        "python3 tests/regression/check_water_temperature_station_setup.py",
        "python3 tests/regression/check_optional_ppfd_assignment.py",
        "python3 tests/regression/check_energy_periods.py",
        "python3 tests/regression/check_energy_day_reset_schedule.py",
        "python3 tests/regression/check_energy_navigation_category.py",
    ],
}
