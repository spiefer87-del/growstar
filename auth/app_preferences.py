"""Allowlisted presentation preferences for one authenticated account."""

import json
import re

BACKGROUNDS = {
    "standard": "Growstar Standard",
    "graphite": "Graphit",
    "forest": "Waldgrün",
    "midnight": "Mitternachtsblau",
    "aubergine": "Aubergine",
    "custom": "Eigene Farbe",
}
ACTIONS = {"chart": "Diagramm öffnen", "quick": "Schnellmenü öffnen"}
FONTS = {
    "standard": ("Growstar Standard", ""),
    "sans": ("Sans Serif (Arial)", "Arial, sans-serif"),
    "serif": ("Serif (Georgia)", "Georgia, serif"),
    "mono": ("Monospace (Courier New)", "'Courier New', monospace"),
}
_FONT_FIELDS = ("system_font", "tile_font")
_ACTION_FIELDS = ("temperature_action", "humidity_action")
_OPTIONS = {
    "background": BACKGROUNDS,
    **dict.fromkeys(_ACTION_FIELDS, ACTIONS),
    **dict.fromkeys(_FONT_FIELDS, FONTS),
}


COLOR_FIELDS = {
    "background_color": ("Hintergrund", "#0f172a"),
    "settings_panel_color": ("Sekundärfarbe der Einstellungsblöcke", "#1b2638"),
    "settings_input_color": ("Eingabefelder der App-Einstellungen", "#10192a"),
    "appbar_color": ("Obere Menüleiste", "#080f1c"),
    "menu_color": ("Aufklappmenü", "#0b1220"),
    "secondary_color": ("Fläche hinter den Kacheln", "#1e293b"),
    "table_color": ("Tabellen", "#172033"),
    "button_color": ("Buttons und Stationsauswahl", "#273449"),
    "station_card_color": ("Karten in der Übersicht „Grow-Stationen“", "#1e293b"),
    "system_text_color": ("Schriftfarbe System", "#e5e7eb"),
    "tile_text_color": ("Schriftfarbe Kacheln", "#f8fafc"),
    "environment_color": ("Umgebungskacheln", "#1e293b"),
    "outside_color": ("Außenkacheln", "#172b43"),
    "device_on_color": ("Geräte: Ein", "#167b41"),
    "device_off_color": ("Geräte: Aus", "#243247"),
    "device_disabled_color": ("Geräte: Deaktiviert", "#7c2d12"),
}
ENV_TILE_COLORS = {
    "temp": "Temperatur",
    "hum": "Luftfeuchtigkeit",
    "vpd": "VPD",
    "profile": "Profil",
    "outside-temp": "Außentemperatur",
    "outside-hum": "Außenfeuchtigkeit",
    "ph": "pH-Wert",
    "ec": "EC-Wert",
    "water-temp": "Wassertemperatur",
    "light-level": "Helligkeit",
}
DEVICE_TILE_COLORS = {
    "heating": "Heizung", "light": "Beleuchtung", "fan": "Lüfter",
    "vent": "Ventilator", "irrigation": "Bewässerung", "humidifier": "Luftbefeuchter",
    "dehumidifier": "Entfeuchter", "light2": "Licht 2", "vent2": "Ventilator 2",
    "aux1": "Zusatzgerät 1", "aux2": "Zusatzgerät 2", "aux3": "Zusatzgerät 3", "aux4": "Zusatzgerät 4",
}
_TILE_FIELDS = {
    **{f"tile_{tile}_color": (tile, "env", label) for tile, label in ENV_TILE_COLORS.items()},
    **{f"tile_{tile}_{state}_color": (tile, state, f"{label}: {title}")
       for tile, label in DEVICE_TILE_COLORS.items() for state, title in (("on", "Ein"), ("off", "Aus"), ("disabled", "Deaktiviert"))},
}
_COLOR_LABELS = {
    **{key: label for key, (label, _) in COLOR_FIELDS.items()},
    **{key: label for key, (_, _, label) in _TILE_FIELDS.items()},
}
_HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")


def _normalize_color(value):
    if isinstance(value, str) and _HEX_COLOR.fullmatch(value.strip()):
        return value.strip().lower()
    return ""


def _contrast_ink(color):
    rgb = [int(color[start:start + 2], 16) / 255 for start in (1, 3, 5)]
    linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb]
    luminance = sum(v * weight for v, weight in zip(linear, (0.2126, 0.7152, 0.0722)))
    return "#000000" if luminance > 0.179 else "#ffffff"


def app_theme(preferences):
    """Return CSS values built from validated colors and allowlisted fonts."""
    roles, variables = [], []
    for key in COLOR_FIELDS:
        color = _normalize_color(preferences.get(key))
        if color:
            role = key.removesuffix("_color").replace("_", "-")
            roles.append(role)
            variables.append(f"--app-{role}-color:{color}")
            if not role.endswith("-text"):
                variables.append(f"--app-{role}-ink:{_contrast_ink(color)}")
    for key in _FONT_FIELDS:
        _, family = FONTS.get(preferences.get(key), FONTS["standard"])
        if family:
            role = key.replace("_", "-")
            roles.append(role)
            variables.append(f"--app-{role}:{family}")
    tiles = []
    for key, (tile, state, _) in _TILE_FIELDS.items():
        color = _normalize_color(preferences.get(key))
        if color:
            tiles.append({"id": tile, "state": state, "color": color, "ink": _contrast_ink(color)})
    return {"roles": " ".join(roles), "variables": ";".join(variables), "tiles": tiles}


def read_app_preferences(user):
    try:
        values = json.loads((user or {}).get("app_preferences") or "{}")
    except (TypeError, ValueError):
        values = {}
    if not isinstance(values, dict):
        values = {}
    preferences = {
        key: values[key] if isinstance(values.get(key), str) and values[key] in options else next(iter(options))
        for key, options in _OPTIONS.items()
    }
    preferences.update({key: _normalize_color(values.get(key)) for key in _COLOR_LABELS})
    if "table_color" not in values:
        # 3.18.9 used a single color for both tables and the tile grids.
        preferences["table_color"] = preferences["secondary_color"]
    if preferences["background"] == "custom" and not preferences["background_color"]:
        preferences["background"] = "standard"
    return preferences


def validate_app_preferences(form, current, *, design):
    option_fields = ("background", *_FONT_FIELDS) if design else _ACTION_FIELDS
    options = {
        key: form.get(key, current[key]) if key in _FONT_FIELDS else form.get(key)
        for key in option_fields
    }
    if any(value not in _OPTIONS[key] for key, value in options.items()):
        raise ValueError("Bitte wähle für jede Einstellung eine gültige Option.")
    values = current | options
    if design:
        for key, label in _COLOR_LABELS.items():
            raw = form.get(key, current[key]).strip()
            color = _normalize_color(raw)
            if raw and not color:
                raise ValueError(f"{label}: Bitte gib eine Farbe wie #ff69b4 ein.")
            values[key] = color
        if values["background"] == "custom" and not values["background_color"]:
            raise ValueError("Bitte wähle eine eigene Hintergrundfarbe oder eine Vorlage.")
    # Keep an explicit table reset so reading it cannot reapply the old combined color.
    return {key: value for key, value in values.items() if value or key == "table_color"}
