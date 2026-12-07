"""Growstar 3.18.4 / SETTINGS.NAVIGATION.1."""

RELEASE = {
    "version": "3.18.4",
    "date": "2026-12-07",
    "phase": "SETTINGS.NAVIGATION.1",
    "title": "Einstellungen mit klaren Bereichen",
    "summary": "Das Hauptmenü führt von Medien über Energie und Einstellungen zu Administrator.",
    "changes": [
        "Hardware & Setup heißt in Navigation, Einstellungsübersicht und Rücklinks jetzt Einstellungen.",
        "App & Dashboard, Netzwerk, Stationen & Hardware und Überwachung & Alarme gliedern die Einstellungsübersicht und das Untermenü.",
        "Das Dashboard-Design ist unter App & Dashboard erreichbar. Die Schnellzugriffe in Grow Control und an der Station bleiben erhalten.",
        "Bestehende Seitenadressen und Berechtigungen bleiben gültig.",
    ],
    "tests": [
        "python3 tests/regression/check_app_shell_navigation.py",
        "python3 tests/regression/check_energy_navigation_category.py",
        "python3 tests/regression/check_hardware_module_navigation.py",
        "python3 tests/regression/check_grow_control_quick_menu.py",
        "python3 tests/regression/check_release_loader.py",
    ],
}
