"""Growstar 3.17.53 / DST.FIXED.CYCLE.1."""

RELEASE = {
    "version": "3.17.53",
    "date": "2026-10-25",
    "phase": "DST.FIXED.CYCLE.1",
    "title": "Wahl zwischen Ortszeit und festem 24-Stunden-Zyklus",
    "summary": "Die Dauer von Tag und Nacht kann an der Zeitumstellung konstant bleiben.",
    "changes": [
        "Standardmäßig starten beide Phasen weiter zur eingestellten Ortszeit.",
        "Optional laufen Tag und Nacht nach einer beim Einschalten gespeicherten Zeitbasis; beide Startzeiten verschieben sich beim Uhrwechsel gemeinsam.",
        "Profil, ENV-Licht, Sonnenverlauf, Temperatur- und VPD-Rampen verwenden dieselbe stetige Zeitbasis.",
        "Uhrzeit-Modi Zeitgesteuert und Zeitschaltuhr behalten ihre festen Uhrzeiten.",
    ],
    "tests": [
        "python3 tests/regression/check_dst_night_duration.py",
        "python3 tests/regression/check_morning_ramp_profile_sync.py",
        "python3 tests/regression/check_profile_draft_management.py",
        "python3 tests/regression/check_vpd_ramp_control.py",
        "python3 tests/regression/check_light_sunrise_sunset.py",
        "python3 tests/regression/check_release_loader.py",
    ],
}
