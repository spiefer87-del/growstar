"""Growstar 3.18.17 / SENSOR.PICO.HEALTH.1."""

RELEASE = {
    "version": "3.18.17",
    "date": "2026-12-14",
    "phase": "SENSOR.PICO.HEALTH.1",
    "title": "Pico-Fühler und MQTT getrennt überwachen",
    "summary": "Growstar prüft Temperatur- und Feuchtekanäle einzeln und meldet Sensorfehler für Zelt, Tank und Außenbereich.",
    "changes": [
        "Der Watchdog unterscheidet fehlende MQTT-Messpakete von einem fehlerhaften Fühler.",
        "Ungültige Messwerte verschwinden aus den Live-Anzeigen. Neue Ausfälle erscheinen als Lücken im Verlauf.",
        "Die bestehenden Sensoralarme erfassen auch zugewiesene Wasser- und Außenfühler.",
        "Beide Pico-Firmwares senden auch bei fehlgeschlagenen Temperatur- und Feuchtemessungen ein Statuspaket.",
    ],
    "tests": [
        "python3 tests/regression/check_pico_sensor_health.py",
        "python3 tests/regression/check_water_temperature_station_setup.py",
        "python3 tests/regression/check_sensor_fallback_alerts.py",
        "python3 tests/regression/check_pico_vivosun_bridge.py",
        "node tests/regression/check_environment_single_chart_runtime.js",
    ],
}
