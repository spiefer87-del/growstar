"""Growstar 3.18.6 / QUICK.TOLERANCES.1."""

RELEASE = {
    "version": "3.18.6",
    "date": "2026-12-07",
    "phase": "QUICK.TOLERANCES.1",
    "title": "Plus und Minus sowie Regel-Toleranzen im Schnellmenü",
    "summary": "Temperatur und Luftfeuchtigkeit lassen sich per Tipp justieren; klassische Regelschwellen werden live berechnet.",
    "changes": [
        "Große Minustasten und Plustasten für Sollwerte und Regel-Toleranzen bei Tag und Nacht.",
        "Die Schwellen unten und oben entsprechen Sollwert minus und plus Toleranz.",
        "Temperatur ändert sich pro Tipp um 0,1 °C, Luftfeuchtigkeit um einen Prozentpunkt. Direkte Eingabe bleibt möglich.",
        "Speichern übernimmt nur geänderte Felder der geöffneten Station und prüft Sollwert und Toleranz auf zwischenzeitliche Änderungen.",
    ],
    "tests": [
        "python3 tests/regression/check_app_preferences_quick_setpoints.py",
        "node tests/regression/check_app_preferences_mobile.js (mit gerenderten Flask-Testdaten)",
        "python3 tests/regression/check_release_loader.py",
    ],
}
