"""Growstar 3.18.8 / APP.INDIVIDUAL.COLORS.1."""

RELEASE = {
    "version": "3.18.8",
    "date": "2026-12-07",
    "phase": "APP.INDIVIDUAL.COLORS.1",
    "title": "Eigene Farben für Hintergrund und einzelne Kacheln",
    "summary": "Nutzer können jede Umgebungskachel sowie Ein und Aus jeder Gerätekachel unabhängig gestalten.",
    "changes": [
        "Freier Farbwähler und Hex-Eingabe für den Hintergrund sowie für allgemeine und einzelne Kachelfarben.",
        "Ein und Aus jeder Gerätekachel lassen sich getrennt anpassen, mit Live-Vorschau und Rücksetzen pro Farbe.",
        "Farben werden je Konto gespeichert und die Textfarbe passt sich an. Warnzustände behalten ihre eigene Darstellung.",
        "Die Lüfterkachel zeigt bei bestätigtem Motorstopp 0 Prozent und die normale Moduszeile. Der zusätzliche Stromhinweis entfällt.",
    ],
    "tests": [
        "python3 tests/regression/check_app_preferences_quick_setpoints.py",
        "node tests/regression/check_app_preferences_mobile.js (mit gerenderten Flask-Testdaten)",
        "python3 tests/regression/check_fan_controller_idle.py",
        "python3 tests/regression/check_release_loader.py",
    ],
}
