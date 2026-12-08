"""Growstar 3.18.14 / APP.DESIGN.PRESETS.2."""

RELEASE = {
    "version": "3.18.14",
    "date": "2026-12-08",
    "phase": "APP.DESIGN.PRESETS.2",
    "title": "Vier weitere App-Designvorlagen",
    "summary": "Sandstein, Nordlicht, Kirschholz und Mondstaub ergänzen die Vorlagenauswahl auf insgesamt acht Designs.",
    "changes": [
        "Sandstein kombiniert helle Sandtöne mit warmem Anthrazit.",
        "Nordlicht kombiniert dunkles Petrol mit leuchtendem Mint.",
        "Kirschholz setzt auf Bordeaux und Rosé.",
        "Mondstaub kombiniert Graphit, Silber und Eisblau.",
    ],
    "tests": [
        "python3 tests/regression/check_app_preferences_quick_setpoints.py",
        "node tests/regression/check_app_preferences_mobile.js (mit gerenderten Flask-Testdaten)",
        "python3 tests/regression/check_release_loader.py",
    ],
}
