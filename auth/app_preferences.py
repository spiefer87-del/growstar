"""Allowlisted presentation preferences for one authenticated account."""

import json
import re

from .app_design_presets import DESIGN_NAME_LIMIT, DESIGN_PRESETS, SAVED_DESIGN_LIMIT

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
_DESIGN_OPTIONS = ("background", *_FONT_FIELDS)
_OPTIONS = {
    "background": BACKGROUNDS,
    **dict.fromkeys(_ACTION_FIELDS, ACTIONS),
    **dict.fromkeys(_FONT_FIELDS, FONTS),
}


COLOR_FIELDS = {
    "background_color": ("Hintergrund", "#0f172a"),
    "settings_panel_color": ("Sekundärfarbe der Einstellungsblöcke", "#1b2638"),
    "settings_input_color": ("Eingabefelder und Innenflächen", "#10192a"),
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
    "chart_line_color": ("Messkurve", "#22c55e"),
    "chart_secondary_color": ("Zusatzkurve", "#38bdf8"),
    "chart_target_color": ("Sollwert", "#94a3b8"),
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


def _read_options(values, fields):
    return {
        key: values[key] if isinstance(values.get(key), str) and values[key] in _OPTIONS[key]
        else next(iter(_OPTIONS[key]))
        for key in fields
    }


def _read_design(values):
    design = _read_options(values, _DESIGN_OPTIONS)
    design.update({key: _normalize_color(values.get(key)) for key in _COLOR_LABELS})
    if "table_color" not in values:
        # 3.18.9 used a single color for both tables and the tile grids.
        design["table_color"] = design["secondary_color"]
    if design["background"] == "custom" and not design["background_color"]:
        design["background"] = "standard"
    return design


def _design_snapshot(values):
    return {
        key: values[key] for key in (*_DESIGN_OPTIONS, *_COLOR_LABELS)
        if values[key] or key == "table_color"
    }


def app_design_draft(form, preferences):
    """Keep the editor inputs when a design could not be saved."""
    return preferences | {
        key: form.get(key, preferences[key]) for key in (*_DESIGN_OPTIONS, *_COLOR_LABELS)
    }


def _valid_design_name(name):
    return 0 < len(name) <= DESIGN_NAME_LIMIT and name.isprintable() and name == name.strip()


def read_app_preferences(user):
    try:
        values = json.loads((user or {}).get("app_preferences") or "{}")
    except (TypeError, ValueError):
        values = {}
    if not isinstance(values, dict):
        values = {}
    saved = values.get("saved_designs")
    saved_designs = {}
    if isinstance(saved, dict):
        for name, snapshot in saved.items():
            if _valid_design_name(name) and isinstance(snapshot, dict):
                saved_designs[name] = _design_snapshot(_read_design(snapshot))
            if len(saved_designs) >= SAVED_DESIGN_LIMIT:
                break
    return _read_options(values, _ACTION_FIELDS) | _read_design(values) | {"saved_designs": saved_designs}


def _validate_options(form, current, fields):
    options = {
        key: form.get(key, current[key]) if key in _FONT_FIELDS else form.get(key)
        for key in fields
    }
    if any(value not in _OPTIONS[key] for key, value in options.items()):
        raise ValueError("Bitte wähle für jede Einstellung eine gültige Option.")
    return options


def _validate_design_fields(form, current):
    design = _validate_options(form, current, _DESIGN_OPTIONS)
    for key, label in _COLOR_LABELS.items():
        raw = form.get(key, current[key]).strip()
        color = _normalize_color(raw)
        if raw and not color:
            raise ValueError(f"{label}: Bitte gib eine Farbe wie #ff69b4 ein.")
        design[key] = color
    if design["background"] == "custom" and not design["background_color"]:
        raise ValueError("Bitte wähle eine eigene Hintergrundfarbe oder eine Vorlage.")
    return design


def _update_design(form, current):
    action, _, preset_key = form.get("design_action", "save").partition(":")
    saved = current["saved_designs"].copy()

    if action == "reset":
        return _read_design({}), saved
    if action == "preset":
        if preset_key not in DESIGN_PRESETS:
            raise ValueError("Diese Designvorlage ist nicht verfügbar.")
        return _read_design({"background": "custom", **DESIGN_PRESETS[preset_key][1]}), saved
    if action in {"apply", "delete"}:
        name = form.get("saved_design")
        if name not in saved:
            raise ValueError("Bitte wähle eines deiner gespeicherten Designs.")
        if action == "apply":
            return _read_design(saved[name]), saved
        del saved[name]
        return _read_design(current), saved
    if action not in {"save", "store"}:
        raise ValueError("Diese Designaktion ist nicht verfügbar.")

    design = _validate_design_fields(form, current)
    if action == "store":
        name = form.get("design_name", "").strip()
        if not _valid_design_name(name):
            raise ValueError(f"Bitte gib einen Designnamen mit bis zu {DESIGN_NAME_LIMIT} Zeichen ein.")
        if any(name.casefold() == existing.casefold() for existing in saved):
            raise ValueError("Unter diesem Namen ist bereits ein Design gespeichert.")
        if len(saved) >= SAVED_DESIGN_LIMIT:
            raise ValueError(f"Du kannst bis zu {SAVED_DESIGN_LIMIT} eigene Designs speichern.")
        saved[name] = _design_snapshot(design)
    return design, saved


def validate_app_preferences(form, current, *, design):
    if design:
        updated, saved = _update_design(form, current)
        values = current | updated | {"saved_designs": saved}
    else:
        values = current | _validate_options(form, current, _ACTION_FIELDS)
    # Keep an explicit table reset so reading it cannot reapply the old combined color.
    return {key: value for key, value in values.items() if value or key == "table_color"}
