"""Growstar 3.18.18 / SF.BOOT.RECOVERY.1."""

RELEASE = {
    "version": "3.18.18",
    "date": "2026-12-18",
    "phase": "SF.BOOT.RECOVERY.1",
    "title": "Spider Farmer nach Stromausfall wieder verbinden",
    "summary": "Der Netzwerkdienst wiederholt den Start bei verzögertem Netzwerk und holt die aktivierte Bridge dazu.",
    "changes": [
        "Growstar prüft Ethernet, Route und Namensauflösung nach vorübergehenden Startfehlern erneut.",
        "Die Umleitung zur Bridge wird vor dem WLAN-Start eingerichtet und auf den passenden Port geprüft.",
        "Die aktivierte Bridge startet auch nach einem fehlgeschlagenen ersten Netzwerkstart mit.",
        "Für bestehende Installationen einmal den Spider-Farmer-Netzwerkinstaller ausführen.",
    ],
    "tests": [
        "python3 tests/regression/check_spiderfarmer_boot_recovery.py",
        "python3 tests/regression/check_spiderfarmer_network.py",
        "python3 tests/regression/check_spiderfarmer_restart_coupling.py",
        "python3 tests/regression/check_spiderfarmer_restart_sensor_continuity.py",
    ],
}
