"""Growstar 3.18.10 / APP.DESIGN.2."""

RELEASE = {
    "version": "3.18.10",
    "date": "2026-12-07",
    "phase": "APP.DESIGN.2",
    "title": "Eigene Farben für Menü und Einstellungsblöcke",
    "summary": "Menüleiste, Aufklappmenü, Einstellungsblöcke, Eingabefelder, Kachelcontainer und Tabellen sind getrennt einstellbar.",
    "changes": [
        "Die Standardverläufe der Außenkacheln liegen auf einer deckenden Fläche. Eigene Außenkachelfarben greifen weiterhin.",
        "Die Sekundärfarbe gestaltet die Blöcke in den App-Einstellungen. Menüleiste, Aufklappmenü und Eingabefelder erhalten eigene Farbwähler.",
        "Die bisherige gemeinsame Farbe für Kachelcontainer und Tabellen wird für beide übernommen und kann anschließend getrennt geändert werden.",
    ],
    "tests": [
        "python3 tests/regression/check_app_preferences_quick_setpoints.py",
        "node tests/regression/check_app_preferences_mobile.js (mit gerenderten Flask-Testdaten)",
        "python3 tests/regression/check_release_loader.py",
    ],
}
