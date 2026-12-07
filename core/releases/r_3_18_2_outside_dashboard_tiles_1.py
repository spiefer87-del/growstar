"""Growstar 3.18.2 / DASHBOARD.OUTSIDE.TILES.1."""

RELEASE = {
    "version": "3.18.2",
    "date": "2026-12-07",
    "phase": "DASHBOARD.OUTSIDE.TILES.1",
    "title": "Außenwerte als frei anordenbare Dashboard-Kacheln",
    "summary": "Außentemperatur und Außenfeuchtigkeit lassen sich wie andere Umgebungskacheln einblenden und verschieben.",
    "changes": [
        "Die feste Außentemperaturleiste entfällt; zwei normale Außenkacheln stehen im Umgebungsraster.",
        "Dashboard-Design speichert Sichtbarkeit und Reihenfolge je Station über die vorhandenen Schalter und Pfeile.",
        "Beide Kacheln zeigen Messwert und Sensorquelle; fehlende Werte erscheinen als -- statt als Null.",
        "Ein Klick öffnet den Vergleich mit passenden Innen-/Außenkurven; Standardvergleiche ohne Kachellink bleiben erhalten.",
    ],
    "tests": [
        "node tests/regression/check_outside_dashboard_tiles.js",
        "python3 tests/regression/check_environment_compare.py",
        "python3 tests/regression/check_environment_single_chart.py",
        "python3 tests/regression/check_release_loader.py",
    ],
}
