"""Plan explicit station sensor moves before changing any runtime."""
from copy import deepcopy
from threading import RLock
from types import SimpleNamespace

from core.runtime import list_runtimes
from core.hardware.vivosun import canonical_source_id
from core.sensor_sources import SENSOR_FIELDS
from core.tents import manager, DEFAULT_TENT_ID
from core.tent_config import load_tent_config, save_tent_config

LOCK = RLock()
LABELS = dict(temperature="Innentemperatur", humidity="Innenfeuchte",
              outside_temperature="Außentemperatur", outside_humidity="Außenfeuchte",
              water_temperature="Wassertemperatur", ppfd="Helligkeit / PPFD")
KEY = "SENSOR_ASSIGNMENTS"


class Conflict(ValueError):
    def __init__(self, moves):
        self.moves = moves
        super().__init__("Dieser Messwert ist bereits zugewiesen.")


def _stations(target):
    peers = {rt.tent_id: rt for rt in list_runtimes()}
    registered = peers.get(target.tent_id) is target
    peers[target.tent_id] = target
    if registered:
        # Even a disabled station must not reclaim a moved probe on restart.
        for tent in manager.list_tents():
            tid = tent["id"]
            if tid in peers or tid == DEFAULT_TENT_ID:
                continue
            cfg = load_tent_config(tid)
            peers[tid] = SimpleNamespace(tent_id=tid, name=tent.get("name") or tid,
                config=cfg, persist_config=lambda t=tid, c=cfg: save_tent_config(t, c))
    return peers


def _slots(assignments):
    for name, measurement in SENSOR_FIELDS.items():
        item = assignments.get(name) or {}
        for role, value in (("primary", item), ("fallback", item.get("fallback") or {})):
            source = canonical_source_id(value.get("source_id"))
            if source:
                yield (name, role), (source, measurement)


def _describe(rt, name, role):
    return f"{getattr(rt, 'name', None) or rt.tent_id} · {LABELS[name]} · " + (
        "Fallback" if role == "fallback" else "Primärsensor")


def duplicates(target):
    with LOCK:
        peers = _stations(target)
        used = {}
        for rt in peers.values():
            for slot, channel in _slots(rt.config.get(KEY) or {}):
                used.setdefault(channel, []).append((rt, slot))
        result = []
        for (source, _), group in used.items():
            if len(group) < 2:
                continue
            for rt, (name, role) in group:
                if rt is target:
                    result.append(dict(field=name, role=role, source_id=source,
                        others=[_describe(peer, *slot) for peer, slot in group
                                if peer is not target or slot != (name, role)]))
        return result


def commit(target, proposed, offsets, data, reset, apply):
    peers = _stations(target) if "keep_slot" in data or data.keys() & SENSOR_FIELDS.keys() else {target.tent_id: target}
    tid = target.tent_id
    before = {k: deepcopy(rt.config.get(KEY) or {}) for k, rt in peers.items()}
    after = deepcopy(before)
    after[tid] = deepcopy(proposed)
    old = dict(_slots(before[tid]))
    wanted = {}
    keep = data.get("keep_slot")
    for slot, channel in _slots(proposed):
        if old.get(slot) == channel and keep != list(slot):
            continue
        if channel in wanted:
            raise ValueError("Denselben Messwert bitte nur einem neuen Ziel zuweisen.")
        wanted[channel] = slot

    if keep is not None and (not wanted or len(wanted) != 1 or
                             data.get("keep_source") != next(iter(wanted))[0]):
        raise ValueError("Die Belegung hat sich geändert. Bitte neu laden.")
    moves = []
    for channel, dest in wanted.items():
        field, role = dest
        item = proposed[field]
        label = (item if role == "primary" else item["fallback"]).get("label") or channel[0]
        for key in sorted(peers):
            for slot, occupied in _slots(before[key]):
                if occupied != channel or (key == tid and slot == dest):
                    continue
                name, kind = slot
                current = after[key].get(name) or {}
                effect = "Die bisherige Zuordnung entfällt."
                if dict(_slots(after[key])).get(slot) == channel:
                    if kind == "fallback":
                        current.pop("fallback", None)
                    elif current.get("fallback"):
                        backup = current["fallback"]
                        after[key][name] = backup
                        effect = f"{backup.get('label') or backup['source_id']} wird dort Primärsensor."
                    else:
                        after[key].pop(name)
                        effect = "Das bisherige Feld bleibt ohne Sensor."
                        if name in ("temperature", "humidity"):
                            effect += " Das kann die Klimaregelung unterbrechen."
                moves.append(dict(source=channel[0], label=label, origin=[key, *slot],
                    destination=[tid, *dest], target_before=before[tid].get(field),
                    origin_before=before[key].get(name), previous=_describe(peers[key], *slot),
                    target=_describe(target, *dest), effect=effect))
    if moves and data.get("confirmed_moves") != moves:
        raise Conflict(moves)
    if not moves and data.get("confirmed_moves"):
        raise ValueError("Die Zuordnung hat sich geändert. Bitte neu laden.")
    for channel, slot in wanted.items():
        owners = [(key, position) for key, assignments in after.items()
                  for position, value in _slots(assignments) if value == channel]
        if owners != [(tid, slot)]:
            raise ValueError("Mehrdeutige Zuordnung. Bitte die Messwerte einzeln verschieben.")

    changed = [key for key in peers if key != tid and before[key] != after[key]] + [tid]
    saved = []
    old_offsets = {k: target.config.get(k) for k in offsets}
    try:
        # Remove old owners first. A failed write must never activate the new owner.
        for key in changed:
            rt = peers[key]
            saved.append(key)
            rt.config[KEY] = after[key]
            if key == tid:
                rt.config.update(offsets)
            rt.persist_config()
    except Exception as exc:
        failed = False
        for key in reversed(saved):
            rt = peers[key]
            rt.config[KEY] = before[key]
            if key == tid:
                for k, value in old_offsets.items():
                    if value is None:
                        rt.config.pop(k, None)
                    else:
                        rt.config[k] = value
            try:
                rt.persist_config()
            except Exception:
                failed = True
        raise ValueError("Speicherfehler. Bitte die betroffenen Stationen prüfen." if failed
                         else "Speichern fehlgeschlagen. Die bisherige Belegung bleibt erhalten.") from exc

    for key in changed:
        rt = peers[key]
        if not hasattr(rt, "state"):
            continue
        climate_changed = any(before[key].get(n) != after[key].get(n)
                              for n in ("temperature","humidity","outside_temperature","outside_humidity"))
        if climate_changed or (key == tid and offsets):
            reset(runtime=rt, reason="Sensorzuweisung geändert" if climate_changed else "Sensor-Offset geändert")
        result = apply(runtime=rt)
    return result
