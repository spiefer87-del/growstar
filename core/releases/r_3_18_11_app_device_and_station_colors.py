"""Growstar 3.18.11 / APP.DESIGN.3."""

RELEASE = {
    "version": "3.18.11",
    "date": "2026-12-07",
    "phase": "APP.DESIGN.3",
    "title": "Farben für deaktivierte Geräte, Buttons und Grow-Stationen",
    "summary": "Gerätekacheln im Zustand Deaktiviert, Buttons und Stationskarten lassen sich pro Konto gestalten.",
    "changes": [
        "Deaktivierte Geräte erhalten eine Gruppenfarbe und eine optionale Farbe je Gerät.",
        "Buttons und Stationsauswahl haben einen eigenen Farbwähler.",
        "Die Karten in der Übersicht Grow-Stationen übernehmen eine eigene Hintergrundfarbe mit automatischem Textkontrast.",
    ],
    "tests": [
        "python3 tests/regression/check_app_preferences_quick_setpoints.py",
        "node tests/regression/check_app_preferences_mobile.js (mit gerenderten Flask-Testdaten)",
        "python3 tests/regression/check_release_loader.py",
    ],
}
