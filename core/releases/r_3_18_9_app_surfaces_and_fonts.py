"""Growstar 3.18.9 / APP.DESIGN.1."""

RELEASE = {
    "version": "3.18.9",
    "date": "2026-12-07",
    "phase": "APP.DESIGN.1",
    "title": "Sekundärfarbe und getrennte Schrifteinstellungen",
    "summary": "Die App-Einstellungen bieten eine eigene Farbe für Container und Tabellen sowie getrennte Schriften für System und Kacheln.",
    "changes": [
        "Die Sekundärfarbe lässt sich unabhängig vom Seitenhintergrund und von den einzelnen Kachelfarben wählen.",
        "Schriftfarbe und Schriftart sind jeweils für System und Kacheln einstellbar. Die Vorschau reagiert sofort.",
        "Eigene Kachelfarben erhalten wieder eine Schattierung. Warnzustände behalten ihre Signalfarben.",
    ],
    "tests": [
        "python3 tests/regression/check_app_preferences_quick_setpoints.py",
        "node tests/regression/check_app_preferences_mobile.js (mit gerenderten Flask-Testdaten)",
        "python3 tests/regression/check_release_loader.py",
    ],
}
