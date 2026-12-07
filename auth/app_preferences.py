"""Allowlisted presentation preferences for one authenticated account."""

import json

BACKGROUNDS = {
    "standard": "Growstar Standard",
    "graphite": "Graphit",
    "forest": "Waldgrün",
    "midnight": "Mitternachtsblau",
    "aubergine": "Aubergine",
}
ACTIONS = {"chart": "Diagramm öffnen", "quick": "Schnellmenü öffnen"}
_OPTIONS = {
    "background": BACKGROUNDS,
    "temperature_action": ACTIONS,
    "humidity_action": ACTIONS,
}


def read_app_preferences(user):
    try:
        values = json.loads((user or {}).get("app_preferences") or "{}")
    except (TypeError, ValueError):
        values = {}
    if not isinstance(values, dict):
        values = {}
    return {
        key: values[key] if isinstance(values.get(key), str) and values[key] in options else next(iter(options))
        for key, options in _OPTIONS.items()
    }


def validate_app_preferences(form):
    values = {key: form.get(key) for key in _OPTIONS}
    if any(value not in _OPTIONS[key] for key, value in values.items()):
        raise ValueError("Bitte wähle für jede Einstellung eine gültige Option.")
    return values
