"""Growstar 3.18.12 / APP.DESIGN.NAVIGATION.1."""

RELEASE = {
    "version": "3.18.12",
    "date": "2026-12-07",
    "phase": "APP.DESIGN.NAVIGATION.1",
    "title": "Gemeinsamer Menüpunkt für App- und Dashboard-Design",
    "summary": "Unter Design stehen App-Design und Dashboard-Design. Die App-Einstellungen enthalten die persönlichen Kachelaktionen.",
    "changes": [
        "App-Design bündelt Farben und Schrift. Dashboard-Design enthält Sichtbarkeit, Reihenfolge und Zusatzgerätenamen pro Station.",
        "Die App-Einstellungen bestimmen, ob die Temperatur- und Luftfeuchtigkeitskachel ein Diagramm oder das Schnellmenü öffnen.",
        "Persönliches App-Design und Kachelaktionen werden unabhängig gespeichert. Gespeicherte Auswahlen und Stationsrechte werden übernommen.",
    ],
    "tests": [
        "python3 tests/regression/check_app_preferences_quick_setpoints.py",
        "node tests/regression/check_app_preferences_mobile.js (mit gerenderten Flask-Testdaten)",
        "python3 tests/regression/check_app_shell_navigation.py",
        "python3 tests/regression/check_hardware_module_navigation.py",
        "python3 tests/regression/check_release_loader.py",
    ],
}
