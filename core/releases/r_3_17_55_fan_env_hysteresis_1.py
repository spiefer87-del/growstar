"""Growstar 3.17.55 / FAN.ENV.HYSTERESIS.1."""

RELEASE = {
    "version": "3.17.55",
    "date": "2026-12-04",
    "phase": "FAN.ENV.HYSTERESIS.1",
    "title": "Abluft regelt bis zum Sollwert weiter",
    "summary": "Die klassische ENV-Abluft führt begonnene Regelzyklen bis zum Sollwert statt nur zur Toleranzschwelle fort.",
    "changes": [
        "Bei 62 % Soll und 3 % Toleranz startet die Abluft ab 65 % und regelt bis höchstens 62 % weiter.",
        "Standby-Grundlüftung zählt nicht als aktiver Regelzyklus; LIVE und SHADOW bleiben getrennt.",
        "Nicht bestätigte EIN-Befehle, ungültige/veraltete Sensorwerte und Moduswechsel erzeugen keinen fortgesetzten Regelzyklus.",
        "Schaltereignisse nennen ausgewählte Messwerte, Sollwerte und Regel-/Standby-Grund; OR/AND und VPD-AUTO behalten ihre Bedeutung.",
    ],
    "tests": [
        "python3 tests/regression/check_fan_env_hysteresis.py",
        "python3 tests/regression/check_fan_env_standby.py",
        "python3 tests/regression/check_env_humidity_hysteresis.py",
        "python3 tests/regression/check_vpd_intelligent_control.py",
        "python3 tests/regression/check_release_loader.py",
    ],
}
