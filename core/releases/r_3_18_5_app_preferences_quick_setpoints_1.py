"""Growstar 3.18.5 / APP.PREFERENCES.1."""

RELEASE = {
    "version": "3.18.5",
    "date": "2026-12-07",
    "phase": "APP.PREFERENCES.1",
    "title": "Persönliche Farben und Schnellmenü für Sollwerte",
    "summary": "Unter Einstellungen → App & Dashboard lassen sich Hintergrundfarbe und Kachelaktionen je Benutzerkonto auswählen.",
    "changes": [
        "Fünf Hintergrundvarianten mit Vorschau und Speicherung je Benutzerkonto.",
        "Für Temperatur und Luftfeuchtigkeit lässt sich einzeln Diagramm oder Schnellmenü auswählen.",
        "Das Schnellmenü zeigt Tag- und Nacht-Sollwerte der geöffneten Station und bietet einen Diagrammlink.",
        "Beim Speichern übernimmt Growstar nur die geänderten Sollwerte in die laufende Station. Profilvorlagen und andere Stationen bleiben unverändert.",
        "Schreibvorgänge prüfen Rechte, aktuelle Stationsgrenzen und ob das Profil oder die bearbeiteten Werte seit dem Öffnen geändert wurden.",
    ],
    "tests": [
        "python3 tests/regression/check_app_preferences_quick_setpoints.py",
        "node tests/regression/check_app_preferences_mobile.js (mit gerenderten Flask-Testdaten)",
        "python3 tests/regression/check_app_shell_navigation.py",
        "python3 tests/regression/check_release_loader.py",
    ],
}
