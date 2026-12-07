"""Growstar 3.18.1 / UI.DEVICE.NAMES.SPACING.1."""

RELEASE = {
    "version": "3.18.1",
    "date": "2026-12-07",
    "phase": "UI.DEVICE.NAMES.SPACING.1",
    "title": "Zusatzgerätenamen und Profilabstände korrigiert",
    "summary": "Das Dashboard übernimmt eigene Gerätenamen zuverlässig; alle Profilmenüs verwenden denselben Abstand.",
    "changes": [
        "Zusatzgeräte werden auch während des Umsortierens und im ausgeblendeten Zustand korrekt beschriftet.",
        "Geräte · Tag und Nacht liegt wie Sonnenverlauf und die übrigen Menüs im gemeinsamen Profilraster.",
    ],
    "tests": [
        "node tests/regression/check_dashboard_names_profile_spacing.js",
        "python3 tests/regression/check_profile_settings_accordion.py",
        "python3 tests/regression/check_release_loader.py",
    ],
}
