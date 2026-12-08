"""Growstar 3.18.16 / APP.DESIGN.GROW.TOOLS.1."""

RELEASE = {
    "version": "3.18.16",
    "date": "2026-12-08",
    "phase": "APP.DESIGN.GROW.TOOLS.1",
    "title": "App-Design für die Grow-Werkzeuge",
    "summary": "Die Karten unter Grow-Werkzeuge verwenden die Farben der Grow-Control-Übersicht.",
    "changes": [
        "Profile, Design, Grow Intelligence, Diagramme und Energie übernehmen die Kartenfarbe der Grow-Control-Übersicht.",
        "Ohne eigene Kartenfarbe übernehmen die Werkzeuge die Sekundärfarbe der Einstellungsblöcke, sofern sie gewählt ist.",
        "Akzentflächen und Hover-Rahmen werden aus den vorhandenen Buttonfarben abgeleitet.",
    ],
    "tests": [
        "python3 tests/regression/check_app_preferences_quick_setpoints.py",
        "node tests/regression/check_app_preferences_mobile.js (mit gerenderten Flask-Testdaten)",
        "python3 tests/regression/check_grow_control_quick_menu.py",
        "python3 tests/regression/check_release_loader.py",
    ],
}
