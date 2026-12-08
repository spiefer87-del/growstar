"""Growstar 3.18.15 / APP.DESIGN.SECTIONS.1."""

RELEASE = {
    "version": "3.18.15",
    "date": "2026-12-08",
    "phase": "APP.DESIGN.SECTIONS.1",
    "title": "App-Design für Diagramme, Profile und Menümarkierungen",
    "summary": "Diagramme und Profile folgen den vorhandenen Farben für Flächen, Eingaben und Buttons.",
    "changes": [
        "Aktive Einträge und Symbole im Aufklappmenü verwenden die gewählte Menüfarbe.",
        "Umgebungsverlauf, Vergleich, Live-Ansicht und VPD-Karte übernehmen passende Flächen und Bedienelemente. Die Energie-Diagramme übernehmen auch Achsen- und Flächenfarben.",
        "Im App-Design gibt es optionale Farben für Messkurve, Zusatzkurve und Sollwert. Linienstile unterscheiden die Kurven zusätzlich.",
        "Profilverwaltung und Klima-Einstellungen verwenden die gewählten Flächen-, Eingabe- und Buttonfarben.",
    ],
    "tests": [
        "python3 tests/regression/check_app_preferences_quick_setpoints.py",
        "node tests/regression/check_app_preferences_mobile.js (mit gerenderten Flask-Testdaten)",
        "node tests/regression/check_environment_single_chart_runtime.js",
        "node tests/regression/check_chart_sources.js",
        "python3 tests/regression/check_release_loader.py",
    ],
}
