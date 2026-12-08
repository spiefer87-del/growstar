"""Growstar 3.18.13 / APP.DESIGN.PRESETS.1."""

RELEASE = {
    "version": "3.18.13",
    "date": "2026-12-08",
    "phase": "APP.DESIGN.PRESETS.1",
    "title": "Designvorlagen, eigene Designs und Standard-Reset",
    "summary": "Das App-Design bietet vier Vorlagen und speichert eigene Designs pro Benutzerkonto.",
    "changes": [
        "Menüleiste und Aufklappmenü sowie Einstellungsblöcke und Tabellen lassen sich jeweils gemeinsam einfärben. Die Einzelregler sind ausklappbar.",
        "Waldlicht, Tiefsee, Kupferabend und Amethyst sind direkt wählbare Designvorlagen.",
        "Farben und Schriften lassen sich als eigenes Design speichern und später wieder übernehmen.",
        "Der Standard-Reset setzt das aktive App-Design zurück. Gespeicherte Designvorlagen und Kachelaktionen bleiben erhalten.",
    ],
    "tests": [
        "python3 tests/regression/check_app_preferences_quick_setpoints.py",
        "node tests/regression/check_app_preferences_mobile.js (mit gerenderten Flask-Testdaten)",
        "python3 tests/regression/check_release_loader.py",
    ],
}
