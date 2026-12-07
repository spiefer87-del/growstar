"""Growstar 3.18.7 / FAN.CONTROLLER.IDLE.1."""

RELEASE = {
    "version": "3.18.7",
    "date": "2026-12-07",
    "phase": "FAN.CONTROLLER.IDLE.1",
    "title": "Abluftmotor stoppen und GGS-Controller weiter versorgen",
    "summary": "Bei ausgeschalteter Grundlüftung hält Growstar im normalen ENV-Leerlauf das Relais für eine zugewiesene GGS-Abluft eingeschaltet.",
    "changes": [
        "Der GGS-Controller erhält einen Motorstopp, sobald kein Abluftbedarf besteht. Bei neuem Bedarf wird die gespeicherte Regelleistung wieder angefordert.",
        "Die Spider-Farmer-Bridge schaltet nur den internen Motorausgang aus. Die normale Drehzahlskala bleibt bei 25–100 Prozent.",
        "Klassische Umgebung und VPD-Automatik nutzen den Motorstopp bei ausgeschalteter Standby-Grundlüftung.",
        "Ohne passende Controller-Zuordnung bleibt der bisherige Relaisbetrieb erhalten. Explizites AUS und Safety-Abschaltungen behalten Vorrang.",
        "Das Stationsdashboard unterscheidet den angeforderten Motorstopp von einem vom Controller gemeldeten Stillstand.",
    ],
    "tests": [
        "python3 tests/regression/check_fan_controller_idle.py",
        "python3 tests/regression/check_fan_env_standby.py",
        "python3 tests/regression/check_fan_env_hysteresis.py",
        "python3 tests/regression/check_controller_power_gate.py",
        "python3 tests/regression/check_spiderfarmer_production_blower.py",
        "python3 tests/regression/check_vpd_intelligent_control.py",
        "python3 tests/regression/check_release_loader.py",
    ],
}
