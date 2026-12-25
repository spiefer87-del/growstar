"""Lokaler Snapshot-Dienst für die VIVOSUN GrowCam C4 (VSC-GCC4)."""

from __future__ import annotations

from contextlib import contextmanager
import ipaddress
import datetime
import json
import os
from pathlib import Path
import secrets
import select
import shutil
import subprocess
import tempfile
import threading
import time
from urllib.parse import quote
import re

from services.growcam_hub import hub_for, jpeg_frames, video_preview
from services.grow_events import enqueue_event


ROOT = Path(__file__).resolve().parent.parent
CONFIG_FILE = ROOT / "instance" / "growcam.json"
CAMERA_DIR = ROOT / "instance" / "growcam"
LATEST_IMAGE = CAMERA_DIR / "latest.jpg"
TIMELAPSE_DIR = CAMERA_DIR / "timelapse"
PRIMARY_CAMERA_ID = "camera_1"
_CAMERA_ID_RE = re.compile(r"^camera_[1-9][0-9]*$")

DEFAULT_CONFIG = {
    "enabled": False,
    "name": "VIVOSUN GrowCam C4",
    "host": "",
    "port": 554,
    "path": "/live/ch00_0",
    "username": "admin",
    "auto_snapshots": False,
    "interval_sec": 60,
    "tent_id": "tent_1",
    "batch_id": None,
    "timelapse_enabled": False,
    "timelapse_interval_sec": 900,
    "timelapse_start_time": "",
    "timelapse_start_at": None,
    "timelapse_end_at": None,
    "retention_days": 30,
    "video_retention_count": 25,
    "live_width": 2560,
    "live_fps": 15,
}

_config_lock = threading.RLock()
_capture_lock = threading.Lock()
_config = dict(DEFAULT_CONFIG)
_status = {
    "capturing": False,
    "last_capture": None,
    "last_error": None,
    "consecutive_failures": 0,
    "last_duration_ms": None,
    "width": None,
    "height": None,
    "last_archived": None,
    "live_clients": 0,
    "live_error": None,
    "timelapse_rendering": False,
    "timelapse_error": None,
    "last_video": None,
    "render_options": None,
    "recording": False,
    "recording_error": None,
    "recording_started_at": None,
    "recording_duration_sec": None,
    "last_recording": None,
}
_timelapse_lock = threading.Lock()
_configs = {}
_statuses = {PRIMARY_CAMERA_ID: _status}
_capture_locks = {PRIMARY_CAMERA_ID: _capture_lock}
_timelapse_locks = {PRIMARY_CAMERA_ID: _timelapse_lock}
_recording_locks = {PRIMARY_CAMERA_ID: threading.Lock()}
_next_camera_number = 2
_started_at = time.time()
_AUTH_ERROR = (
    "Lokale RTSP-Anmeldung abgelehnt. Aufnahmen pausiert. "
    "Unter Verbindungen → Kamera-Verbindungen den lokalen Zugang prüfen und testen."
)
_ENDPOINT = ("host", "port", "username", "path")



def _normalize_camera_id(value):
    camera_id = str(value or "").strip().lower()
    if not _CAMERA_ID_RE.fullmatch(camera_id):
        raise ValueError("Die Kamera-ID ist ungültig.")
    return camera_id


def _new_status():
    return {
        "capturing": False,
        "last_capture": None,
        "last_error": None,
        "consecutive_failures": 0,
        "last_duration_ms": None,
        "width": None,
        "height": None,
        "last_archived": None,
        "live_clients": 0,
        "live_error": None,
        "timelapse_rendering": False,
        "timelapse_error": None,
        "last_video": None,
        "render_options": None,
        "recording": False,
        "recording_error": None,
        "recording_started_at": None,
        "recording_duration_sec": None,
        "last_recording": None,
    }


def _status_for(camera_id):
    camera_id = _normalize_camera_id(camera_id)
    with _config_lock:
        return _statuses.setdefault(camera_id, _new_status())


def _capture_lock_for(camera_id):
    camera_id = _normalize_camera_id(camera_id)
    with _config_lock:
        return _capture_locks.setdefault(camera_id, threading.Lock())


def _timelapse_lock_for(camera_id):
    camera_id = _normalize_camera_id(camera_id)
    with _config_lock:
        return _timelapse_locks.setdefault(camera_id, threading.Lock())


def _recording_lock_for(camera_id):
    camera_id = _normalize_camera_id(camera_id)
    with _config_lock:
        return _recording_locks.setdefault(camera_id, threading.Lock())


def _camera_dir(camera_id):
    camera_id = _normalize_camera_id(camera_id)
    # Die erste Kamera behält absichtlich den bisherigen Ordner. Damit bleiben
    # vorhandene Standbilder, Archive und Videos nach der Migration sichtbar.
    return CAMERA_DIR if camera_id == PRIMARY_CAMERA_ID else CAMERA_DIR / camera_id


def latest_image_path(camera_id=PRIMARY_CAMERA_ID):
    return LATEST_IMAGE if camera_id == PRIMARY_CAMERA_ID else _camera_dir(camera_id) / "latest.jpg"


def timelapse_dir_path(camera_id=PRIMARY_CAMERA_ID):
    return TIMELAPSE_DIR if camera_id == PRIMARY_CAMERA_ID else _camera_dir(camera_id) / "timelapse"


def recording_dir_path(camera_id=PRIMARY_CAMERA_ID):
    return _camera_dir(camera_id) / "recordings"


def _atomic_write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        prefix=".growcam-",
        suffix=".tmp",
        dir=str(path.parent),
        text=True,
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp_name, 0o600)
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def _normalize_config(data, camera_id=PRIMARY_CAMERA_ID):
    data = dict(data or {})
    result = dict(DEFAULT_CONFIG)
    result["camera_id"] = _normalize_camera_id(
        data.get("camera_id") or camera_id
    )
    result["enabled"] = bool(data.get("enabled", False))
    result["auto_snapshots"] = data.get("auto_snapshots") in (True, "1", "true", "on")
    result["name"] = str(data.get("name") or DEFAULT_CONFIG["name"]).strip()[:80]

    host = str(data.get("host") or "").strip()
    if host:
        try:
            address = ipaddress.ip_address(host)
        except ValueError as exc:
            raise ValueError("Die Kamera-IP ist ungültig.") from exc
        if address.version != 4 or not (address.is_private or address.is_link_local):
            raise ValueError("Die GrowCam muss eine lokale IPv4-Adresse verwenden.")
        host = str(address)
    result["host"] = host

    try:
        port = int(data.get("port", DEFAULT_CONFIG["port"]))
    except (TypeError, ValueError) as exc:
        raise ValueError("Der RTSP-Port ist ungültig.") from exc
    if not 1 <= port <= 65535:
        raise ValueError("Der RTSP-Port muss zwischen 1 und 65535 liegen.")
    result["port"] = port

    path = str(data.get("path") or DEFAULT_CONFIG["path"]).strip()
    if not path.startswith("/") or any(ord(char) < 32 for char in path):
        raise ValueError("Der RTSP-Pfad muss mit '/' beginnen.")
    if len(path) > 160:
        raise ValueError("Der RTSP-Pfad ist zu lang.")
    result["path"] = path

    username = str(data.get("username") or DEFAULT_CONFIG["username"]).strip()
    if not username or len(username) > 80:
        raise ValueError("Der RTSP-Benutzer ist ungültig.")
    result["username"] = username

    try:
        interval = int(data.get("interval_sec", DEFAULT_CONFIG["interval_sec"]))
    except (TypeError, ValueError) as exc:
        raise ValueError("Das Aufnahmeintervall ist ungültig.") from exc
    result["interval_sec"] = max(15, min(interval, 3600))

    tent_id = str(data.get("tent_id") or DEFAULT_CONFIG["tent_id"]).strip()
    if not tent_id or len(tent_id) > 64:
        raise ValueError("Die Stations-ID ist ungültig.")
    result["tent_id"] = tent_id

    raw_batch_id = data.get("batch_id")
    if raw_batch_id in (None, ""):
        result["batch_id"] = None
    else:
        try:
            batch_id = int(raw_batch_id)
        except (TypeError, ValueError) as exc:
            raise ValueError("Der ausgewählte Durchgang ist ungültig.") from exc
        if batch_id < 1:
            raise ValueError("Der ausgewählte Durchgang ist ungültig.")
        result["batch_id"] = batch_id

    result["timelapse_enabled"] = bool(data.get("timelapse_enabled", False))
    if result["timelapse_enabled"] and result["batch_id"] is None:
        raise ValueError("Für den Zeitraffer muss ein Durchgang ausgewählt sein.")

    for key, minimum, maximum in (
        ("timelapse_interval_sec", 60, 86400),
        ("retention_days", 1, 365),
        ("live_width", 480, 2560),
        ("live_fps", 1, 15),
    ):
        try:
            value = int(data.get(key, DEFAULT_CONFIG[key]))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Der Wert für {key} ist ungültig.") from exc
        result[key] = max(minimum, min(value, maximum))

    for key, label in (
        ("timelapse_start_at", "Startzeitpunkt"),
        ("timelapse_end_at", "Endzeitpunkt"),
    ):
        raw_value = data.get(key)
        if raw_value in (None, ""):
            result[key] = None
            continue
        try:
            result[key] = int(float(raw_value))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Der Zeitraffer-{label} ist ungültig.") from exc

    clock = str(data.get("timelapse_start_time") or "").strip()
    if clock and not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", clock):
        raise ValueError("Bitte eine gültige Startuhrzeit wählen.")
    result["timelapse_start_time"] = clock
    start_at = result["timelapse_start_at"]
    end_at = result["timelapse_end_at"]
    if start_at is not None and end_at is not None and end_at <= start_at:
        raise ValueError("Das letzte Zeitrafferbild muss nach dem Start liegen.")

    raw_video_retention = data.get("video_retention_count")
    if raw_video_retention in (None, ""):
        raw_video_retention = DEFAULT_CONFIG["video_retention_count"]
    try:
        video_retention_count = int(raw_video_retention)
    except (TypeError, ValueError) as exc:
        raise ValueError("Die Video-Aufbewahrung ist ungültig.") from exc
    if video_retention_count not in {0, 5, 10, 25, 50, 100}:
        raise ValueError("Die Video-Aufbewahrung ist ungültig.")
    result["video_retention_count"] = video_retention_count

    if result["enabled"] and not result["host"]:
        raise ValueError("Vor dem Aktivieren muss eine Kamera-IP eingetragen sein.")
    return result


def _public_camera(config):
    public = dict(config)
    public["has_rtsp_password"] = bool(public.pop("rtsp_password", ""))
    return public


def _saved_camera(item):
    camera = _normalize_config(item, item.get("camera_id") or PRIMARY_CAMERA_ID)
    if item.get("rtsp_password"):
        camera["rtsp_password"] = item["rtsp_password"]
    _copy_pause(camera, item)
    return camera


def load_config():
    global _config, _configs, _next_camera_number
    with _config_lock:
        data = {}
        if CONFIG_FILE.is_file():
            try:
                data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            except Exception as exc:
                print("⚠️ GrowCam-Konfiguration konnte nicht gelesen werden:", exc)
        try:
            if isinstance(data, dict) and isinstance(data.get("cameras"), list):
                loaded = {}
                for item in data["cameras"]:
                    if not isinstance(item, dict):
                        raise ValueError("Ungültiger Kameraeintrag.")
                    normalized = _saved_camera(item)
                    loaded[normalized["camera_id"]] = normalized
                _configs = loaded
                highest = max(
                    (int(key.split("_", 1)[1]) for key in loaded),
                    default=0,
                )
                _next_camera_number = max(
                    highest + 1,
                    int(data.get("next_camera_number") or 1),
                )
            else:
                # Format 1 enthielt genau eine Kamera. Sie bleibt camera_1 und
                # verwendet weiter den historischen Medienordner.
                legacy = _normalize_config(data, PRIMARY_CAMERA_ID)
                _configs = {PRIMARY_CAMERA_ID: legacy}
                _next_camera_number = 2
            if not _configs:
                empty = _normalize_config({}, PRIMARY_CAMERA_ID)
                _configs = {PRIMARY_CAMERA_ID: empty}
            _config = _public_camera(_configs.get(PRIMARY_CAMERA_ID) or next(iter(_configs.values())))
        except (TypeError, ValueError) as exc:
            print("⚠️ GrowCam-Konfiguration ist ungültig:", exc)
            _config = _normalize_config({}, PRIMARY_CAMERA_ID)
            _configs = {PRIMARY_CAMERA_ID: dict(_config)}
            _next_camera_number = 2
        return dict(_config)


def _save_registry():
    _atomic_write_json(CONFIG_FILE, {
        "version": 2,
        "next_camera_number": _next_camera_number,
        "cameras": [dict(_configs[key]) for key in sorted(_configs)],
    })


def _set_credentials(camera, previous, password, clear):
    if password and clear:
        raise ValueError("Entweder ein neues RTSP-Kennwort eingeben oder das bisherige entfernen.")
    if password and (len(password) > 256 or any(ord(char) < 32 for char in password)):
        raise ValueError("Ungültiges lokales RTSP-Kennwort.")
    if password:
        camera["rtsp_password"] = password
    elif previous.get("rtsp_password") and not clear:
        if any(camera[key] != previous[key] for key in ("host", "port", "username")):
            raise ValueError("Für dieses neue Ziel das lokale Kennwort erneut eingeben oder entfernen.")
        camera["rtsp_password"] = previous["rtsp_password"]
    _copy_pause(camera, previous)


def _copy_pause(camera, previous):
    camera["auth_paused"] = bool(previous.get("auth_paused"))
    if camera["auth_paused"]:
        camera["pause_reason"] = previous.get("pause_reason") or "auth"
        camera["pause_id"] = previous.get("pause_id") or secrets.token_hex(12)


def save_config(data, camera_id=None, *, rtsp_password=None, clear_password=False):
    requested_id = camera_id or dict(data or {}).get("camera_id") or PRIMARY_CAMERA_ID
    normalized = _normalize_config(data, requested_id)
    key = normalized["camera_id"]
    with _config_lock:
        previous = _configs.get(key)
        _set_credentials(normalized, previous or {}, rtsp_password, clear_password)
        return _commit_camera(normalized, previous)


def _commit_camera(normalized, previous):
    """Call under _config_lock. Publish the entire camera in a single write."""
    global _config
    key = normalized["camera_id"]
    _configs[key] = normalized
    try:
        _save_registry()
    except Exception:
        if previous is None:
            del _configs[key]
        else:
            _configs[key] = previous
        raise
    if key == PRIMARY_CAMERA_ID or not _config:
        _config = _public_camera(normalized)
    return _public_camera(normalized)


def public_config(camera_id=None):
    with _config_lock:
        if camera_id is None:
            camera_id = PRIMARY_CAMERA_ID if PRIMARY_CAMERA_ID in _configs else next(iter(_configs), None)
        if camera_id is None:
            return _normalize_config({}, PRIMARY_CAMERA_ID)
        try:
            camera_id = _normalize_camera_id(camera_id)
        except ValueError:
            return None
        config = _configs.get(camera_id)
        return _public_camera(config) if config else None


def list_public_configs():
    with _config_lock:
        return [_public_camera(_configs[key]) for key in sorted(_configs)]


def create_camera(data, *, rtsp_password=None):
    global _next_camera_number
    with _config_lock:
        number = max(1, int(_next_camera_number))
        while f"camera_{number}" in _configs:
            number += 1
        camera_id = f"camera_{number}"
        # Check under the same lock as insertion to catch repeated submissions.
        item = {**dict(data or {}), "camera_id": camera_id}
        candidate = _normalize_config(item, camera_id)
        if candidate["host"] and any(
            all(cam.get(field) == candidate[field] for field in ("tent_id", *_ENDPOINT))
            for cam in _configs.values()
        ):
            raise ValueError("Diese Kameraverbindung ist für die Station bereits eingerichtet.")
        previous_number = _next_camera_number
        _next_camera_number = number + 1
        try:
            return save_config(item, rtsp_password=rtsp_password)
        except Exception:
            _next_camera_number = previous_number
            raise


def cameras_for_tent(tent_id, *, enabled_only=True):
    """Return all cameras of this station, in creation order."""
    station = str(tent_id or "")
    matches = [
        item for item in list_public_configs()
        if item.get("tent_id") == station
        and (not enabled_only or (item.get("enabled") and item.get("host")))
    ]
    return sorted(matches, key=lambda item: int(item["camera_id"].split("_")[1]))


def camera_for_tent(tent_id, *, enabled_only=True):
    """Compatibility for callers needing a single camera."""
    return next(iter(cameras_for_tent(tent_id, enabled_only=enabled_only)), None)


def _rtsp_url(config):
    user = quote(str(config.get("username") or "admin"), safe="")
    host = config["host"]
    port = int(config["port"])
    path = config["path"]
    password = quote(config.get("rtsp_password") or "", safe="")
    return f"rtsp://{user}:{password}@{host}:{port}{path}"


def _stream_config(camera_id):
    with _config_lock:
        public = public_config(camera_id)
        return dict(_configs[public["camera_id"]]) if public else None


def _pause_message(config):
    reason = config.get("pause_reason")
    if reason == "maintenance":
        return "Kamera für die Einrichtung pausiert. Unter Kamera-Verbindungen einmal testen."
    return f"RTSP {reason} · {_AUTH_ERROR}" if reason in ("401", "403") else _AUTH_ERROR


def _pause_camera(config, reason):
    global _config
    with _config_lock:
        current = _configs.get(config["camera_id"])
        if not current or any(current.get(key) != config.get(key)
                              for key in (*_ENDPOINT, "rtsp_password", "pause_id")):
            return
        current.update(auth_paused=True, pause_reason=reason, pause_id=secrets.token_hex(12))
        if current["camera_id"] == PRIMARY_CAMERA_ID:
            _config = _public_camera(current)
        status = _status_for(config["camera_id"])
        status["last_error"] = _pause_message(current)
        try:
            _save_registry()
        except OSError:
            # Keep the in-memory pause even if disk persistence fails.
            status["last_error"] = "Die Pause konnte nicht dauerhaft gespeichert werden."
            raise RuntimeError(status["last_error"]) from None


def pause_for_setup(camera_id):
    with _config_lock:
        current = _stream_config(camera_id)
        if current and not current.get("auth_paused"):
            _pause_camera(current, "maintenance")


@contextmanager
def _camera_input(config):
    url = _rtsp_url(config)
    if not config.get("rtsp_password"):
        yield ["-rtsp_transport", "tcp", "-i", url], subprocess.DEVNULL
        return

    # Feed the URL to FFmpeg on stdin, keeping credentials out of process lists.
    # A single quoted ffconcat file entry also protects spaces in RTSP paths.
    escaped = url.replace("'", "'\\''")
    playlist = f"ffconcat version 1.0\nfile '{escaped}'\noption rtsp_transport tcp\n"
    with tempfile.TemporaryFile() as source:
        source.write(playlist.encode("utf-8"))
        source.seek(0)
        yield [
            "-protocol_whitelist", "pipe,rtsp,tcp,udp,rtp",
            "-safe", "0", "-f", "concat", "-i", "pipe:0",
        ], source


def _auth_reason(stderr):
    message = str(stderr or "").lower()
    if re.search(r"\b(?:401 unauthorized|403 forbidden|authorization failed|authentication failed)\b", message):
        code = re.search(r"\b(401|403)\b", message)
        return code.group(1) if code else "auth"
    return None


def _camera_error(stderr, config, *, previous=None):
    # FFmpeg can include the full URL in multiple lines. Only surface known errors.
    message = str(stderr or "").lower()
    reason = _auth_reason(message)
    if reason:
        if previous and previous["host"] != config["host"]:
            return "Die neue Kamera-IP hat die Anmeldung abgelehnt. Bitte den lokalen Zugang prüfen."
        _pause_camera(previous or config, reason)
        return _pause_message({"pause_reason": reason})
    if "404 not found" in message:
        return "Kamera erreichbar. Bitte den lokalen RTSP-Pfad prüfen (404)."
    if "connection refused" in message:
        return "Verbindung abgelehnt. Bitte den RTSP-Port der Kamera prüfen."
    if "timed out" in message or "unreachable" in message or "no route" in message:
        return "Die Kamera antwortet nicht. Bitte Kamera-IP und Netzwerk prüfen."
    return "GrowCam konnte den RTSP-Stream nicht lesen."


def _image_dimensions(path):
    try:
        from PIL import Image
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            return int(image.width), int(image.height)
    except Exception as exc:
        raise RuntimeError("FFmpeg erzeugte kein gültiges JPEG-Bild.") from exc


def _safe_error(stderr, rtsp_url):
    text = str(stderr or "").strip().replace(rtsp_url, "rtsp://growcam")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return (lines[-1] if lines else "GrowCam-Aufnahme fehlgeschlagen")[:300]


def _batch_dir(batch_id, camera_id=PRIMARY_CAMERA_ID):
    return timelapse_dir_path(camera_id) / f"batch_{int(batch_id)}"


def _thumbnail_dir(batch_id, camera_id=PRIMARY_CAMERA_ID):
    return _batch_dir(batch_id, camera_id) / "thumbnails"


def _safe_media_name(filename, *, prefix, suffix):
    name = str(filename or "")
    if not name.startswith(prefix) or not name.endswith(suffix):
        return None
    if any(
        char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_."
        for char in name
    ):
        return None
    return name


def _create_thumbnail(source, target):
    from PIL import Image

    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        prefix=".growcam-thumb-",
        suffix=".jpg",
        dir=str(target.parent),
    )
    os.close(fd)
    try:
        with Image.open(source) as image:
            image = image.convert("RGB")
            image.thumbnail((480, 270))
            image.save(temp_name, format="JPEG", quality=78, optimize=True)
        os.chmod(temp_name, 0o640)
        os.replace(temp_name, target)
    finally:
        try:
            if os.path.exists(temp_name):
                os.unlink(temp_name)
        except OSError:
            pass


def _archive_latest(config, captured_at):
    camera_id = config["camera_id"]
    batch_id = config.get("batch_id")
    if not config.get("timelapse_enabled") or not batch_id:
        return None
    directory = _batch_dir(batch_id, camera_id)
    directory.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(captured_at))
    target = directory / f"frame-{stamp}-{time.time_ns() % 1_000_000:06d}.jpg"
    shutil.copy2(latest_image_path(camera_id), target)
    os.chmod(target, 0o640)
    _create_thumbnail(target, _thumbnail_dir(batch_id, camera_id) / target.name)

    # Keep collecting new frames, but postpone pruning during export/deletion.
    lock = _timelapse_lock_for(camera_id)
    if not lock.acquire(blocking=False):
        return target
    try:
        cutoff = captured_at - int(config.get("retention_days") or 120) * 86400
        for old_frame in directory.glob("frame-*.jpg"):
            try:
                if old_frame.stat().st_mtime < cutoff:
                    old_frame.unlink()
                    thumbnail = _thumbnail_dir(batch_id, camera_id) / old_frame.name
                    if thumbnail.is_file():
                        thumbnail.unlink()
            except OSError:
                pass
    finally:
        lock.release()
    return target


def _latest_timelapse_frame_at(config):
    batch_id = config.get("batch_id")
    if not batch_id:
        return None
    try:
        frames = _batch_dir(batch_id, config["camera_id"]).glob("frame-*.jpg")
        return max((frame.stat().st_mtime for frame in frames), default=None)
    except (OSError, TypeError, ValueError):
        return None


def next_timelapse_capture_label(config):
    """Compatibility with existing media routes installed before date-range plans."""
    if not config.get("enabled") or not config.get("host"):
        return None
    plan = timelapse_schedule_snapshot(config)
    next_at = plan.get("next_capture_at")
    return time.strftime("%d.%m.%Y, %H:%M", time.localtime(next_at)) if next_at else None


def frame_date_range(start_date=None, end_date=None):
    dates = []
    for value in (start_date, end_date):
        value = str(value or "").strip()
        try:
            if value and datetime.date.fromisoformat(value).isoformat() != value:
                raise ValueError
        except ValueError:
            raise ValueError("Bitte ein gültiges Datum wählen.") from None
        dates.append(value)
    start, end = dates
    if start and end and start > end:
        raise ValueError("Das Enddatum liegt vor dem Startdatum.")
    return start, end


def _frame_index(batch_id, camera_id):
    """Use the Pi's local calendar day for the archive, preview count and export."""
    if not batch_id:
        return
    directory = _batch_dir(batch_id, camera_id)
    if directory.is_symlink():
        return
    if not directory.is_dir():
        return
    with os.scandir(directory) as entries:
        for frame in entries:
            if not _safe_media_name(frame.name, prefix="frame-", suffix=".jpg"):
                continue
            try:
                if not frame.is_file(follow_symlinks=False):
                    continue
                stat = frame.stat(follow_symlinks=False)
            except OSError:
                continue
            local = time.localtime(stat.st_mtime)
            yield {"filename": frame.name, "captured_at": stat.st_mtime,
                   "size_bytes": stat.st_size, "day": time.strftime("%Y-%m-%d", local),
                   "clock": time.strftime("%H:%M:%S", local)}


def _in_range(frame, start, end):
    return (not start or frame["day"] >= start) and (not end or frame["day"] <= end)


def timelapse_frame_days(batch_id, *, camera_id=PRIMARY_CAMERA_ID):
    counts = {}
    for frame in _frame_index(batch_id, camera_id):
        day = frame["day"]
        counts[day] = counts.get(day, 0) + 1
    return counts


def timelapse_download_filename(video, tent_id, *, camera_id=PRIMARY_CAMERA_ID):
    """Return a station-specific filename for previously rendered videos."""
    if re.fullmatch(r"timelapse-.+-\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-\d{6}\.mp4", video.name):
        return video.name
    tent_id = str(tent_id or "").strip()
    label = ("Zelt-" + tent_id[5:]) if re.fullmatch(r"tent_[1-9][0-9]*", tent_id) else (
        re.sub(r"[^A-Za-z0-9]+", "-", tent_id).strip("-") or camera_id
    )
    stamp = time.strftime("%Y-%m-%d_%H-%M-%S", time.localtime(video.stat().st_mtime))
    return f"timelapse-{label}-{stamp}.mp4"


def _planned_timelapse_images(start_at, end_at, interval):
    if start_at is None or end_at is None or end_at < start_at:
        return None
    regular_steps = (end_at - start_at) // interval
    count = regular_steps + 1
    if start_at + regular_steps * interval != end_at:
        count += 1
    return count


def timelapse_schedule_snapshot(config=None, *, camera_id=None, now=None, last_archived_at=None):
    """Berechnet den Zeitplan ausschließlich aus persistenten Wandzeiten.

    Dadurch bleibt jeder Slot auch über Prozess- und Raspberry-Neustarts hinweg
    stabil. Ein nicht ausgerichteter Endzeitpunkt wird als letztes Bild ergänzt.
    """
    if config is None:
        config = public_config(camera_id)
    config = dict(config or {})
    now = time.time() if now is None else float(now)
    interval = max(60, int(config.get("timelapse_interval_sec") or 900))
    start_at = config.get("timelapse_start_at")
    end_at = config.get("timelapse_end_at")
    start_at = int(start_at) if start_at is not None else None
    end_at = int(end_at) if end_at is not None else None
    enabled = bool(config.get("timelapse_enabled") and config.get("batch_id"))

    # Alte Konfigurationen ohne Startzeit bleiben kompatibel und werden an
    # echten Unix-Zeitgrenzen ausgerichtet, statt nach jedem Restart zu driften.
    anchor = start_at if start_at is not None else 0
    if start_at is None and config.get("timelapse_start_time"):
        # A local clock sets the phase of the interval, not a daily on/off window.
        hour, minute = map(int, config["timelapse_start_time"].split(":"))
        today = datetime.datetime.fromtimestamp(now).replace(
            hour=hour, minute=minute, second=0, microsecond=0)
        anchor = int(today.timestamp())
        if anchor > now:
            anchor = int((today - datetime.timedelta(days=1)).timestamp())
    due_at = None
    next_capture_at = None
    if enabled and now >= anchor and (end_at is None or now <= end_at + 60):
        capped_now = min(now, end_at) if end_at is not None else now
        due_at = anchor + int((capped_now - anchor) // interval) * interval
        if end_at is not None and now >= end_at:
            due_at = end_at

    if enabled:
        if now < anchor:
            next_capture_at = anchor
        elif end_at is None or now < end_at:
            next_regular = anchor + (int((now - anchor) // interval) + 1) * interval
            next_capture_at = min(next_regular, end_at) if end_at is not None else next_regular

    if last_archived_at is None:
        last_archived_at = _latest_timelapse_frame_at(config)
    capture_due = bool(
        due_at is not None
        and (last_archived_at is None or float(last_archived_at) + 0.5 < due_at)
    )

    if not enabled:
        state = "disabled"
    elif start_at is not None and now < start_at:
        state = "upcoming"
    elif end_at is not None and now > end_at:
        state = "finishing" if capture_due else "completed"
        if capture_due:
            next_capture_at = end_at
    else:
        state = "running"

    return {
        "state": state,
        "start_at": start_at,
        "end_at": end_at,
        "interval_sec": interval,
        "last_archived_at": last_archived_at,
        "next_capture_at": next_capture_at,
        "due_at": due_at,
        "capture_due": capture_due,
        "planned_images": _planned_timelapse_images(start_at, end_at, interval),
        "timezone": datetime.datetime.fromtimestamp(now).astimezone().tzname() or "lokal",
    }


def _source_key(config):
    # Private in-memory identity. Never include it in statistics or logs.
    fields = (*_ENDPOINT, "rtsp_password", "pause_id", "live_width", "live_fps", "tent_id")
    return tuple(config.get(k) for k in fields)


def _current_source(config):
    current = _stream_config(config["camera_id"])
    return bool(current and current.get("enabled") and not current.get("auth_paused")
                and _source_key(current) == _source_key(config))


def _check_source(config):
    if not _current_source(config):
        raise RuntimeError("Die Kamera wurde pausiert oder geändert.")


def _read_frame(config, temp_name, *, previous=None):
    hub = hub_for(config["camera_id"])

    def validate():
        if previous is None:
            _check_source(config)
        elif previous != _stream_config(config["camera_id"]):
            raise RuntimeError("Die Kamera wurde während des Tests geändert.")

    with hub.connection("test" if previous is not None else "snapshot", _source_key(config), validate) as jpeg:
        if jpeg is not None:
            Path(temp_name).write_bytes(jpeg)
            return _image_dimensions(temp_name)
        return _single_frame(config, temp_name, previous=previous)


def _single_frame(config, temp_name, *, previous=None):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg ist nicht installiert.")
    with _camera_input(config) as (inputs, source):
        process = subprocess.run(
            [
                ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                *inputs, "-frames:v", "1", "-q:v", "3", temp_name,
            ],
            stdin=source, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            text=True, errors="replace", timeout=12 if previous is not None else 30, check=False,
        )
    if process.returncode != 0:
        raise RuntimeError(_camera_error(process.stderr, config, previous=previous))
    if not os.path.isfile(temp_name) or os.path.getsize(temp_name) < 1024:
        raise RuntimeError("GrowCam lieferte kein vollständiges Bild.")

    return _image_dimensions(temp_name)


def test_and_save_connection(data, *, rtsp_password=None, clear_password=False,
                             confirmed=False, pause_id=""):
    """Never expose trial settings to the background worker or write them on failure."""
    key = _normalize_camera_id(data["camera_id"])
    lock = _capture_lock_for(key)
    if not lock.acquire(blocking=False):
        raise ValueError("Für diese Kamera läuft bereits eine Aufnahme oder ein Test.")
    try:
        previous = _stream_config(key)
        if not previous or (previous.get("pause_id") or "") != pause_id:
            raise ValueError("Der Kamerastatus hat sich geändert. Bitte die Seite neu laden.")
        if previous.get("auth_paused") and not confirmed:
            raise ValueError("Bitte zuerst den lokalen Zugang prüfen und die Bestätigung setzen.")
        candidate = _normalize_config(data, key)
        _set_credentials(candidate, previous, rtsp_password, clear_password)
        if not candidate["host"]:
            raise ValueError("GrowCam-IP fehlt.")
        for field in ("pause_reason", "pause_id"):
            candidate.pop(field, None)
        candidate["auth_paused"] = False
        with tempfile.TemporaryDirectory() as folder:
            width, height = _read_frame(candidate, str(Path(folder) / "test.jpg"), previous=previous)
        with _config_lock:
            if _configs.get(key) != previous:
                raise ValueError("Die Kamera wurde während des Tests geändert. Test verworfen.")
            saved = _commit_camera(candidate, previous)
            _status_for(key).update(last_error=None, live_error=None, recording_error=None,
                                    consecutive_failures=0)
        return saved, width, height
    except subprocess.TimeoutExpired:
        raise ValueError("Zeitüberschreitung beim Verbindungstest.") from None
    except OSError:
        raise ValueError("Kameratest oder Speichern fehlgeschlagen. Speicherplatz und Rechte prüfen.") from None
    finally:
        lock.release()


def capture_snapshot(*, archive=False, camera_id=None):
    config = _stream_config(camera_id)
    if config is None:
        return {"success": False, "error": "GrowCam wurde nicht gefunden."}
    camera_id = config["camera_id"]
    capture_lock = _capture_lock_for(camera_id)
    status = _status_for(camera_id)
    if config.get("auth_paused"):
        return {"success": False, "error": _pause_message(config)}
    if not config.get("enabled"):
        return {"success": False, "error": "GrowCam ist nicht aktiviert."}
    if not config.get("host"):
        return {"success": False, "error": "GrowCam-IP fehlt."}
    if not capture_lock.acquire(blocking=False):
        return {"success": False, "error": "Eine GrowCam-Aufnahme läuft bereits."}

    if config != _stream_config(camera_id):
        capture_lock.release()
        return {"success": False, "error": "Die Kameraeinstellungen wurden geändert."}
    started = time.monotonic()
    temp_name = None
    with _config_lock:
        status["capturing"] = True
    try:
        camera_dir = _camera_dir(camera_id)
        camera_dir.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(
            prefix=".growcam-frame-",
            suffix=".jpg",
            dir=str(camera_dir),
        )
        os.close(fd)
        width, height = _read_frame(config, temp_name)
        _check_source(config)
        os.chmod(temp_name, 0o640)
        os.replace(temp_name, latest_image_path(camera_id))
        temp_name = None
        captured_at = time.time()
        archived = _archive_latest(config, captured_at) if archive else None
        with _config_lock:
            status.update({
                "capturing": False,
                "last_capture": captured_at,
                "last_error": None,
                "consecutive_failures": 0,
                "last_duration_ms": round((time.monotonic() - started) * 1000),
                "width": width,
                "height": height,
                "last_archived": captured_at if archived else status.get("last_archived"),
            })
        return {"success": True, **status_snapshot(camera_id)}
    except subprocess.TimeoutExpired:
        error = "GrowCam-Aufnahme hat nach 30 Sekunden nicht geantwortet."
    except Exception as exc:
        error = str(exc).strip() or type(exc).__name__
    finally:
        if temp_name:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
        with _config_lock:
            status["capturing"] = False
        capture_lock.release()

    with _config_lock:
        status["last_error"] = error[:300]
        status["consecutive_failures"] = int(status.get("consecutive_failures") or 0) + 1
    return {"success": False, "error": error, **status_snapshot(camera_id)}


def camera_health_snapshot(*, now=None):
    """Read-only Aufnahme- und Archivfrische je aktiver Kamera."""
    now = time.time() if now is None else float(now)
    items = []
    for config in list_public_configs():
        if not config.get("enabled") or not config.get("host"):
            continue
        camera_id = config["camera_id"]
        with _config_lock:
            status = dict(_status_for(camera_id))
        image = latest_image_path(camera_id)
        try:
            last_capture = max(
                float(status.get("last_capture") or 0),
                image.stat().st_mtime if image.is_file() else 0,
            )
        except OSError:
            last_capture = float(status.get("last_capture") or 0)
        interval = int(config.get("interval_sec") or 60)
        grace = max(300, 3 * interval)
        age = max(0, now - (last_capture or _started_at))
        failures = int(status.get("consecutive_failures") or 0)
        stale = bool(config.get("auth_paused") or
                     (config.get("auto_snapshots") and (age > grace or failures >= 2)))
        plan = timelapse_schedule_snapshot(config, now=now)
        archive_expected = plan["state"] in {"running", "finishing"}
        archived = plan["last_archived_at"]
        archive_reference = max(float(config.get("timelapse_start_at") or 0), _started_at)
        archive_age = max(0, now - (archived or archive_reference))
        archive_stale = archive_expected and archive_age > max(300, 2 * plan["interval_sec"] + 60)
        items.append({
            "camera_id": camera_id, "name": config.get("name") or camera_id,
            "tent_id": config.get("tent_id"), "state": "error" if stale or archive_stale else "ok",
            "stale": stale, "archive_stale": archive_stale,
            "last_capture": last_capture or None, "last_archived_at": archived,
            "age": round(age), "archive_age": round(archive_age),
            "failures": failures, "last_error": _pause_message(config) if config.get("auth_paused") else status.get("last_error"),
            "interval_sec": interval, "archive_expected": archive_expected,
        })
    return items


def status_snapshot(camera_id=None):
    config = public_config(camera_id)
    if config is None:
        return {"configured": False, "enabled": False, "error": "GrowCam wurde nicht gefunden."}
    camera_id = config["camera_id"]
    status_ref = _status_for(camera_id)
    latest_image = latest_image_path(camera_id)
    with _config_lock:
        status = dict(status_ref)
    _render_progress(camera_id, status)
    status["auth_paused"] = bool(config.get("auth_paused"))
    if status["auth_paused"]:
        status["last_error"] = _pause_message(config)
    image_exists = latest_image.is_file()
    if image_exists and not status.get("last_capture"):
        status["last_capture"] = latest_image.stat().st_mtime
    batch_id = config.get("batch_id")
    archive = timelapse_summary(batch_id, camera_id=camera_id)
    return {
        **status,
        **hub_for(camera_id).stats(),
        "auto_snapshots": bool(config.get("auto_snapshots")),
        "enabled": bool(config.get("enabled")),
        "configured": bool(config.get("host")),
        "name": config.get("name"),
        "camera_id": camera_id,
        "tent_id": config.get("tent_id"),
        "interval_sec": config.get("interval_sec"),
        "batch_id": batch_id,
        "timelapse_enabled": bool(config.get("timelapse_enabled")),
        "timelapse_interval_sec": config.get("timelapse_interval_sec"),
        "timelapse_start_at": config.get("timelapse_start_at"),
        "timelapse_end_at": config.get("timelapse_end_at"),
        "retention_days": config.get("retention_days"),
        "video_retention_count": config.get("video_retention_count"),
        "live_width": config.get("live_width"),
        "live_fps": config.get("live_fps"),
        "timelapse": archive,
        "timelapse_schedule": timelapse_schedule_snapshot(config),
        "image_available": image_exists,
        "image_version": int(latest_image.stat().st_mtime) if image_exists else None,
    }


def _video_files(batch_id, camera_id=PRIMARY_CAMERA_ID):
    if not batch_id:
        return []
    return sorted(_batch_dir(batch_id, camera_id).glob("timelapse-*.mp4"), reverse=True)


def timelapse_summary(batch_id=None, *, camera_id=PRIMARY_CAMERA_ID):
    try:
        directory = _batch_dir(batch_id, camera_id) if batch_id else None
        frames = list(directory.glob("frame-*.jpg")) if directory and directory.is_dir() else []
        videos = _video_files(batch_id, camera_id)
    except (OSError, TypeError, ValueError):
        frames, videos = [], []
    latest_video = videos[0] if videos else None
    return {
        "frame_count": len(frames),
        "latest_video": latest_video.name if latest_video else None,
        "latest_video_mtime": latest_video.stat().st_mtime if latest_video else None,
    }


def resolve_timelapse_video(batch_id, filename, *, camera_id=PRIMARY_CAMERA_ID):
    name = _safe_media_name(filename, prefix="timelapse-", suffix=".mp4")
    if name is None:
        return None
    candidate = _batch_dir(batch_id, camera_id) / name
    return candidate if candidate.is_file() else None


def list_timelapse_videos(batch_id=None, *, camera_id=None, page=1, per_page=24):
    """Listet erzeugte Videos sicher über alle oder genau einen Durchgang."""

    candidates = []
    try:
        camera_ids = [camera_id] if camera_id else [item["camera_id"] for item in list_public_configs()]
        for current_camera_id in camera_ids:
            if batch_id:
                directories = [_batch_dir(batch_id, current_camera_id)]
            else:
                base = timelapse_dir_path(current_camera_id)
                directories = [
                    path for path in base.glob("batch_*")
                    if path.is_dir() and path.name[6:].isdigit()
                ]
            for directory in directories:
                directory_batch_id = int(directory.name[6:])
                for video in directory.glob("timelapse-*.mp4"):
                    try:
                        stat = video.stat()
                    except OSError:
                        continue
                    candidates.append({
                        "camera_id": current_camera_id,
                        "batch_id": directory_batch_id,
                        "filename": video.name,
                        "created_at": stat.st_mtime,
                        "size_bytes": stat.st_size,
                    })
    except (OSError, TypeError, ValueError):
        candidates = []

    candidates.sort(key=lambda item: item["created_at"], reverse=True)
    per_page = max(6, min(int(per_page), 100))
    pages = (len(candidates) + per_page - 1) // per_page
    page = max(1, min(int(page), pages or 1))
    start = (page - 1) * per_page
    return {
        "items": candidates[start:start + per_page],
        "page": page,
        "pages": pages,
        "total": len(candidates),
    }


def delete_timelapse_video(batch_id, filename, *, camera_id=PRIMARY_CAMERA_ID):
    if _timelapse_lock_for(camera_id).locked():
        return {
            "success": False,
            "error": "Während der Videoerstellung können keine Videos gelöscht werden.",
        }
    video = resolve_timelapse_video(batch_id, filename, camera_id=camera_id)
    if video is None:
        return {"success": False, "error": "Zeitraffer-Video wurde nicht gefunden."}
    try:
        video.unlink()
    except OSError as exc:
        return {
            "success": False,
            "error": f"Zeitraffer-Video konnte nicht gelöscht werden: {exc}",
        }
    return {"success": True, "filename": video.name}


def growcam_storage_summary():
    """Ermittelt die tatsächlich belegten GrowCam-Dateien ohne Dateiinhalte zu lesen."""

    totals = {
        "latest_count": 0,
        "latest_bytes": 0,
        "frame_count": 0,
        "frame_bytes": 0,
        "thumbnail_count": 0,
        "thumbnail_bytes": 0,
        "video_count": 0,
        "video_bytes": 0,
        "recording_count": 0,
        "recording_bytes": 0,
    }
    for camera in list_public_configs():
        latest_image = latest_image_path(camera["camera_id"])
        if latest_image.is_file():
            try:
                totals["latest_count"] += 1
                totals["latest_bytes"] += latest_image.stat().st_size
            except OSError:
                pass
    try:
        seen = set()
        files = []
        for camera in list_public_configs():
            directory = timelapse_dir_path(camera["camera_id"])
            if directory.is_dir() and directory not in seen:
                seen.add(directory)
                files.extend(directory.rglob("*"))
        for path in files:
            if not path.is_file():
                continue
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if path.name.startswith("frame-") and path.suffix.lower() == ".jpg":
                if path.parent.name == "thumbnails":
                    totals["thumbnail_count"] += 1
                    totals["thumbnail_bytes"] += size
                else:
                    totals["frame_count"] += 1
                    totals["frame_bytes"] += size
            elif path.name.startswith("timelapse-") and path.suffix.lower() == ".mp4":
                totals["video_count"] += 1
                totals["video_bytes"] += size
    except OSError:
        pass
    for camera in list_public_configs():
        try:
            for path in _recording_files(camera["camera_id"]):
                totals["recording_count"] += 1
                totals["recording_bytes"] += path.stat().st_size
        except OSError:
            pass
    totals["total_bytes"] = sum(
        totals[key]
        for key in (
            "latest_bytes", "frame_bytes", "thumbnail_bytes",
            "video_bytes", "recording_bytes",
        )
    )
    return totals


def list_timelapse_frames(batch_id, *, camera_id=PRIMARY_CAMERA_ID, page=1, per_page=24,
                          start_date=None, end_date=None):
    start, end = frame_date_range(start_date, end_date)
    frames, counts = [], {}
    for item in _frame_index(batch_id, camera_id):
        counts[item["day"]] = counts.get(item["day"], 0) + 1
        if _in_range(item, start, end):
            frames.append(item)
    frames.sort(key=lambda f: (f["captured_at"], f["filename"]), reverse=True)
    per_page = max(6, min(int(per_page), 60))
    pages = (len(frames) + per_page - 1) // per_page
    page = max(1, min(int(page), pages or 1))
    offset = (page - 1) * per_page
    return {"items": frames[offset:offset + per_page], "page": page, "pages": pages,
            "total": len(frames), "day_counts": counts}


def list_all_timelapse_frames(*, camera_id=None, page=1, per_page=24):
    """Listet Zeitrafferbilder aller Durchgänge für die zentrale Medienansicht."""

    candidates = []
    try:
        camera_ids = [camera_id] if camera_id else [item["camera_id"] for item in list_public_configs()]
        for current_camera_id in camera_ids:
            base = timelapse_dir_path(current_camera_id)
            directories = [
                path for path in base.glob("batch_*")
                if path.is_dir() and path.name[6:].isdigit()
            ]
            for directory in directories:
                directory_batch_id = int(directory.name[6:])
                for frame in directory.glob("frame-*.jpg"):
                    try:
                        stat = frame.stat()
                    except OSError:
                        continue
                    candidates.append({
                        "camera_id": current_camera_id,
                        "batch_id": directory_batch_id,
                        "filename": frame.name,
                        "captured_at": stat.st_mtime,
                        "size_bytes": stat.st_size,
                    })
    except OSError:
        candidates = []
    candidates.sort(key=lambda item: item["captured_at"], reverse=True)
    per_page = max(6, min(int(per_page), 100))
    pages = (len(candidates) + per_page - 1) // per_page
    page = max(1, min(int(page), pages or 1))
    start = (page - 1) * per_page
    return {
        "items": candidates[start:start + per_page],
        "page": page,
        "pages": pages,
        "total": len(candidates),
    }


def resolve_timelapse_frame(batch_id, filename, *, camera_id=PRIMARY_CAMERA_ID, thumbnail=False):
    name = _safe_media_name(filename, prefix="frame-", suffix=".jpg")
    if name is None:
        return None
    source = _batch_dir(batch_id, camera_id) / name
    if not source.is_file():
        return None
    if not thumbnail:
        return source
    target = _thumbnail_dir(batch_id, camera_id) / name
    if not target.is_file():
        try:
            _create_thumbnail(source, target)
        except Exception:
            return source
    return target


def delete_timelapse_frames(batch_id, filenames, *, camera_id=PRIMARY_CAMERA_ID):
    """Check all submitted names before removing any file. Never expand patterns."""
    names = list(dict.fromkeys(filenames))
    if not 1 <= len(names) <= 60:
        return {"success": False, "error": "Bitte 1 bis 60 Bilder auswählen."}
    lock = _timelapse_lock_for(camera_id)
    if not lock.acquire(blocking=False):
        return {"success": False, "error": "Archiv belegt. Bitte die Videoerstellung oder Bearbeitung abwarten."}
    deleted = []
    try:
        folder = _batch_dir(batch_id, camera_id)
        thumbs = _thumbnail_dir(batch_id, camera_id)
        if folder.is_symlink() or thumbs.is_symlink():
            return {"success": False, "error": "Ungültiges Bildarchiv."}
        for name in names:
            if (not _safe_media_name(name, prefix="frame-", suffix=".jpg")
                    or (folder / name).is_symlink() or not (folder / name).is_file()):
                return {"success": False, "error": "Auswahl veraltet oder ungültig. Es wurde nichts gelöscht."}
        for name in names:
            (folder / name).unlink()
            deleted.append(name)
            (thumbs / name).unlink(missing_ok=True)
        return {"success": True, "deleted": deleted}
    except OSError:
        return {"success": False, "deleted": deleted,
                "error": f"Dateifehler. {len(deleted)} von {len(names)} Bildern entfernt. Bitte Archiv prüfen."}
    finally:
        lock.release()


def delete_timelapse_frame(batch_id, filename, *, camera_id=PRIMARY_CAMERA_ID):
    result = delete_timelapse_frames(batch_id, [filename], camera_id=camera_id)
    if result["success"]:
        result["filename"] = filename
    return result


def _normalize_render_options(data):
    data = dict(data or {})
    try:
        fps = int(data.get("video_fps", 15))
        width = int(data.get("video_width", 1920))
        crf = int(data.get("video_crf", 23))
    except (TypeError, ValueError) as exc:
        raise ValueError("Die Videoeinstellungen sind ungültig.") from exc
    if fps not in {5, 10, 15, 20, 25, 30, 50, 60}:
        raise ValueError("Die Zeitraffer-Bildrate ist ungültig.")
    if width not in {960, 1280, 1920, 2560}:
        raise ValueError("Die Videoauflösung ist ungültig.")
    if crf not in {18, 21, 23, 26, 28, 32}:
        raise ValueError("Die Videokompression ist ungültig.")
    start, end = frame_date_range(data.get("start_date"), data.get("end_date"))
    return {"video_fps": fps, "video_width": width, "video_crf": crf,
            "start_date": start, "end_date": end}


_progress_paths = {}


def _render_progress(camera_id, status):
    with _config_lock:
        path = _progress_paths.get(camera_id)
    if not path or not status.get("timelapse_rendering"):
        return
    try:
        with path.open("rb") as stream:
            stream.seek(max(0, os.fstat(stream.fileno()).st_size - 4096))
            values = re.findall(rb"(?m)^frame= *([0-9]+)\r?\n", stream.read())
        if values:
            total = status["timelapse_total_frames"]
            done = min(total, int(values[-1]))
            status.update(timelapse_processed_frames=done, timelapse_progress=min(99, 100 * done // total),
                          timelapse_stage="Video wird erstellt" if done < total else "Video wird gespeichert")
    except OSError:
        pass  # The worker may already have removed the temporary file.


def _render_timelapse_worker(config, options, frames):
    camera_id = config["camera_id"]
    status = _status_for(camera_id)
    render_lock = _timelapse_lock_for(camera_id)
    batch_id = config["batch_id"]
    directory = _batch_dir(batch_id, camera_id)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + f"-{time.time_ns() % 1_000_000_000:09d}"
    output = directory / f"timelapse-{stamp}.mp4"
    temp_output = directory / f".timelapse-{stamp}.mp4"
    try:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("FFmpeg ist nicht installiert.")
        # Relative, validated basenames only. No shell, wildcard, or user-supplied path.
        with tempfile.TemporaryDirectory() as work, tempfile.NamedTemporaryFile(
                mode="w", encoding="ascii", dir=directory, suffix=".ffconcat") as manifest:
            manifest.write("ffconcat version 1.0\n")
            for name in frames:
                manifest.write(f"file {name}\n")
            manifest.flush()
            progress = Path(work) / "progress.txt"
            with _config_lock:
                _progress_paths[camera_id] = progress
            process = subprocess.run(
                [
                    ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                    "-progress", str(progress), "-nostats", "-r", str(options["video_fps"]),
                    "-f", "concat", "-safe", "1", "-i", manifest.name,
                    "-vf", f"scale={options['video_width']}:-2:force_original_aspect_ratio=decrease,format=yuv420p",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", str(options["video_crf"]),
                    "-movflags", "+faststart", str(temp_output),
                ],
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, timeout=600, check=False,
            )
        if process.returncode != 0 or not temp_output.is_file():
            raise RuntimeError(_safe_error(process.stderr, _rtsp_url(config)))
        os.chmod(temp_output, 0o640)
        os.replace(temp_output, output)
        retention_count = int(config.get("video_retention_count") or 0)
        if retention_count:
            for old_video in _video_files(batch_id, camera_id)[retention_count:]:
                try:
                    old_video.unlink()
                except OSError:
                    pass
        with _config_lock:
            status["last_video"] = output.name
            status["timelapse_error"] = None
        enqueue_event(
            station_id=config.get("tent_id"),
            category="media",
            event_type="timelapse_video_created",
            severity="success",
            title=f"Zeitraffer erstellt: {config.get('name') or camera_id}",
            summary="Die Zeitrafferbilder wurden erfolgreich zu einem Video verarbeitet.",
            source="growcam",
            source_id=camera_id,
            correlation_id=f"timelapse:{camera_id}:{batch_id}",
            dedupe_key=f"timelapse-video:{camera_id}:{batch_id}:{output.name}",
            metadata={
                "durchgang": batch_id,
                "bilder": len(frames),
                "von": options["start_date"], "bis": options["end_date"],
                "bildrate": f"{options['video_fps']} Bilder/s",
                "datei": output.name,
            },
        )
    except subprocess.TimeoutExpired:
        with _config_lock:
            status["timelapse_error"] = "Zeitraffer-Erstellung hat nach zehn Minuten nicht geantwortet."
        enqueue_event(
            station_id=config.get("tent_id"),
            category="media",
            event_type="timelapse_video_failed",
            severity="warning",
            title=f"Zeitraffer fehlgeschlagen: {config.get('name') or camera_id}",
            summary="Die Videoerstellung hat das Zeitlimit überschritten.",
            source="growcam",
            source_id=camera_id,
            correlation_id=f"timelapse:{camera_id}:{batch_id}",
            dedupe_key=f"timelapse-video-error:{camera_id}:{batch_id}:{stamp}",
        )
    except Exception as exc:
        error = str(exc).strip() or type(exc).__name__
        with _config_lock:
            status["timelapse_error"] = error
        enqueue_event(
            station_id=config.get("tent_id"),
            category="media",
            event_type="timelapse_video_failed",
            severity="warning",
            title=f"Zeitraffer fehlgeschlagen: {config.get('name') or camera_id}",
            summary=error,
            source="growcam",
            source_id=camera_id,
            correlation_id=f"timelapse:{camera_id}:{batch_id}",
            dedupe_key=f"timelapse-video-error:{camera_id}:{batch_id}:{stamp}",
        )
    finally:
        try:
            if temp_output.is_file():
                temp_output.unlink()
        except OSError:
            pass
        with _config_lock:
            _progress_paths.pop(camera_id, None)
            status["timelapse_rendering"] = False
            status["render_options"] = None
            if status["timelapse_error"]:
                status["timelapse_stage"] = "Fehler"
            else:
                status.update(timelapse_progress=100, timelapse_processed_frames=len(frames),
                              timelapse_stage="Fertig")
        render_lock.release()


def start_timelapse_render(options=None, *, camera_id=None, batch_id=None):
    config = public_config(camera_id)
    if config is None:
        return {"success": False, "error": "GrowCam wurde nicht gefunden."}
    camera_id = config["camera_id"]
    status = _status_for(camera_id)
    render_lock = _timelapse_lock_for(camera_id)
    if batch_id is None:
        batch_id = config.get("batch_id")
    if not isinstance(batch_id, int) or batch_id < 1:
        return {"success": False, "error": "Bitte einen Durchgang wählen."}
    config = dict(config, batch_id=batch_id)
    try:
        render_options = _normalize_render_options(options)
    except ValueError as exc:
        return {"success": False, "error": str(exc)}
    if not render_lock.acquire(blocking=False):
        return {"success": False, "error": "Das Archiv wird gerade bearbeitet. Bitte kurz warten."}
    started = False
    try:
        selected = sorted((item["captured_at"], item["filename"])
                          for item in _frame_index(batch_id, camera_id)
                          if _in_range(item, render_options["start_date"], render_options["end_date"]))
        frames = tuple(name for _, name in selected)
        if len(frames) < 2:
            return {"success": False, "error": "Im gewählten Zeitraum werden mindestens zwei Bilder benötigt."}
        with _config_lock:
            status.update(timelapse_rendering=True, timelapse_error=None,
                          render_options=dict(render_options, batch_id=batch_id),
                          timelapse_total_frames=len(frames), timelapse_processed_frames=0,
                          timelapse_progress=0, timelapse_stage="Bilder werden vorbereitet")
        threading.Thread(target=_render_timelapse_worker, args=(config, render_options, frames),
                         name="growstar-growcam-timelapse", daemon=True).start()
        started = True
        return {"success": True, "frame_count": len(frames), "options": render_options}
    except (OSError, RuntimeError):
        with _config_lock:
            status.update(timelapse_rendering=False, render_options=None)
        return {"success": False, "error": "Der Export konnte nicht gestartet werden."}
    finally:
        if not started:
            render_lock.release()


def _recording_files(camera_id, batch_id=None):
    base = recording_dir_path(camera_id)
    if batch_id:
        directories = [base / f"batch_{int(batch_id)}"]
    else:
        directories = [
            path for path in base.glob("batch_*")
            if path.is_dir() and path.name[6:].isdigit()
        ] if base.is_dir() else []
    files = []
    for directory in directories:
        files.extend(directory.glob("recording-*.mp4"))
    return sorted(files, reverse=True)


def resolve_recording(camera_id, batch_id, filename):
    name = _safe_media_name(filename, prefix="recording-", suffix=".mp4")
    if name is None:
        return None
    candidate = recording_dir_path(camera_id) / f"batch_{int(batch_id)}" / name
    return candidate if candidate.is_file() else None


def list_recordings(*, camera_id=None, batch_id=None, page=1, per_page=24):
    candidates = []
    camera_ids = [camera_id] if camera_id else [item["camera_id"] for item in list_public_configs()]
    try:
        for current_camera_id in camera_ids:
            for video in _recording_files(current_camera_id, batch_id):
                directory_batch_id = int(video.parent.name[6:])
                stat = video.stat()
                candidates.append({
                    "camera_id": current_camera_id,
                    "batch_id": directory_batch_id,
                    "filename": video.name,
                    "created_at": stat.st_mtime,
                    "size_bytes": stat.st_size,
                })
    except (OSError, TypeError, ValueError):
        candidates = []
    candidates.sort(key=lambda item: item["created_at"], reverse=True)
    per_page = max(6, min(int(per_page), 100))
    pages = (len(candidates) + per_page - 1) // per_page
    page = max(1, min(int(page), pages or 1))
    start = (page - 1) * per_page
    return {
        "items": candidates[start:start + per_page],
        "page": page,
        "pages": pages,
        "total": len(candidates),
    }


def delete_recording(camera_id, batch_id, filename):
    if _recording_lock_for(camera_id).locked():
        return {"success": False, "error": "Während der Aufnahme kann kein Video gelöscht werden."}
    video = resolve_recording(camera_id, batch_id, filename)
    if video is None:
        return {"success": False, "error": "Videoaufnahme wurde nicht gefunden."}
    try:
        video.unlink()
    except OSError as exc:
        return {"success": False, "error": f"Videoaufnahme konnte nicht gelöscht werden: {exc}"}
    return {"success": True, "filename": video.name}


def _recording_worker(config, batch_id, duration_sec):
    camera_id = config["camera_id"]
    status = _status_for(camera_id)
    recording_lock = _recording_lock_for(camera_id)
    directory = recording_dir_path(camera_id) / f"batch_{int(batch_id)}"
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    output = directory / f"recording-{stamp}.mp4"
    temp_output = directory / f".recording-{stamp}.mp4"
    try:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("FFmpeg ist nicht installiert.")
        directory.mkdir(parents=True, exist_ok=True)
        hub = hub_for(camera_id)
        with hub.connection("video", _source_key(config), lambda: _check_source(config)):
            with _camera_input(config) as (inputs, source), video_preview(hub) as preview:
                process = subprocess.run(
                    [
                        ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                        *inputs, "-t", str(duration_sec), *_preview_args(config),
                        "-t", str(duration_sec), "-map", "0:v:0", "-an",
                        "-c:v", "copy", "-movflags", "+faststart", str(temp_output),
                    ],
                    stdin=source, stdout=preview, stderr=subprocess.PIPE,
                    text=True, errors="replace", timeout=duration_sec + 30, check=False,
                )
            if process.returncode != 0 or not temp_output.is_file() or temp_output.stat().st_size < 1024:
                raise RuntimeError(_camera_error(process.stderr, config))
        os.chmod(temp_output, 0o640)
        os.replace(temp_output, output)
        with _config_lock:
            status["last_recording"] = {
                "batch_id": int(batch_id),
                "filename": output.name,
                "created_at": output.stat().st_mtime,
            }
            status["recording_error"] = None
        enqueue_event(
            station_id=config.get("tent_id"),
            category="media",
            event_type="camera_recording_created",
            severity="success",
            title=f"Videoaufnahme gespeichert: {config.get('name') or camera_id}",
            summary=f"Die {duration_sec} Sekunden lange Aufnahme wurde dem Durchgang zugeordnet.",
            source="growcam",
            source_id=camera_id,
            correlation_id=f"recording:{camera_id}:{batch_id}:{stamp}",
            dedupe_key=f"camera-recording:{camera_id}:{batch_id}:{output.name}",
            metadata={
                "durchgang": batch_id,
                "dauer": f"{duration_sec} s",
                "datei": output.name,
            },
        )
    except subprocess.TimeoutExpired:
        with _config_lock:
            status["recording_error"] = "Videoaufnahme hat das Zeitlimit überschritten."
        enqueue_event(
            station_id=config.get("tent_id"),
            category="media",
            event_type="camera_recording_failed",
            severity="warning",
            title=f"Videoaufnahme fehlgeschlagen: {config.get('name') or camera_id}",
            summary="Die Kameraaufnahme hat das Zeitlimit überschritten.",
            source="growcam",
            source_id=camera_id,
            correlation_id=f"recording:{camera_id}:{batch_id}:{stamp}",
            dedupe_key=f"camera-recording-error:{camera_id}:{batch_id}:{stamp}",
        )
    except Exception as exc:
        error = str(exc).strip() or type(exc).__name__
        with _config_lock:
            status["recording_error"] = error
        enqueue_event(
            station_id=config.get("tent_id"),
            category="media",
            event_type="camera_recording_failed",
            severity="warning",
            title=f"Videoaufnahme fehlgeschlagen: {config.get('name') or camera_id}",
            summary=error,
            source="growcam",
            source_id=camera_id,
            correlation_id=f"recording:{camera_id}:{batch_id}:{stamp}",
            dedupe_key=f"camera-recording-error:{camera_id}:{batch_id}:{stamp}",
        )
    finally:
        try:
            if temp_output.is_file():
                temp_output.unlink()
        except OSError:
            pass
        with _config_lock:
            status["recording"] = False
            status["recording_started_at"] = None
            status["recording_duration_sec"] = None
        recording_lock.release()


def start_video_recording(duration_sec, batch_id, *, camera_id=None):
    config = _stream_config(camera_id)
    if config is None:
        return {"success": False, "error": "GrowCam wurde nicht gefunden."}
    if config.get("auth_paused"):
        return {"success": False, "error": _pause_message(config)}
    if not config.get("enabled") or not config.get("host"):
        return {"success": False, "error": "GrowCam ist nicht aktiviert."}
    try:
        duration_sec = int(duration_sec)
        batch_id = int(batch_id)
    except (TypeError, ValueError):
        return {"success": False, "error": "Dauer oder Durchgang ist ungültig."}
    if duration_sec < 30 or duration_sec > 600:
        return {"success": False, "error": "Die Aufnahmedauer muss zwischen 30 Sekunden und 10 Minuten liegen."}
    if batch_id < 1:
        return {"success": False, "error": "Bitte einen Durchgang auswählen."}
    camera_id = config["camera_id"]
    recording_lock = _recording_lock_for(camera_id)
    if not recording_lock.acquire(blocking=False):
        return {"success": False, "error": "Diese Kamera nimmt bereits ein Video auf."}
    status = _status_for(camera_id)
    with _config_lock:
        status["recording"] = True
        status["recording_error"] = None
        status["recording_started_at"] = time.time()
        status["recording_duration_sec"] = duration_sec
    worker = threading.Thread(
        target=_recording_worker,
        args=(config, batch_id, duration_sec),
        name=f"growstar-growcam-recording-{camera_id}",
        daemon=True,
    )
    try:
        worker.start()
    except Exception as exc:
        with _config_lock:
            status["recording"] = False
            status["recording_error"] = str(exc).strip() or type(exc).__name__
            status["recording_started_at"] = None
            status["recording_duration_sec"] = None
        recording_lock.release()
        return {"success": False, "error": status["recording_error"]}
    return {"success": True, "camera_id": camera_id, "batch_id": batch_id, "duration_sec": duration_sec}


def _preview_args(config):
    return ["-map", "0:v:0", "-an", "-sn", "-dn",
            "-vf", f"fps={config['live_fps']},scale={config['live_width']}:-2",
            "-q:v", "5", "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"]


def _live_reader(config, hub, ffmpeg):
    def validate():
        _check_source(config)
        if not hub.wanted():
            raise InterruptedError()

    with hub.connection("live", _source_key(config), validate), tempfile.TemporaryFile() as errors:
        with _camera_input(config) as (inputs, source):
            process = subprocess.Popen(
                [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", *inputs,
                 *_preview_args(config)],
                stdin=source, stdout=subprocess.PIPE, stderr=errors, bufsize=0,
            )
        last_frame = time.monotonic()
        ended = False

        def chunks():
            nonlocal ended
            while hub.wanted() and _current_source(config):
                if time.monotonic() - last_frame > 15:
                    raise RuntimeError("Die Kamera liefert kein aktuelles Livebild.")
                if not select.select([process.stdout], [], [], 0.25)[0]:
                    continue
                chunk = process.stdout.read(65536)
                if not chunk:
                    ended = True
                    return
                yield chunk

        try:
            for frame in jpeg_frames(chunks()):
                last_frame = time.monotonic()
                hub.publish(frame)
        finally:
            process.stdout.close()
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            # Classify stderr only after FFmpeg has exited, including on disconnect.
            errors.seek(0)
            stderr = errors.read(8192).decode("utf-8", "replace")
            if ended or _auth_reason(stderr):
                raise RuntimeError(_camera_error(stderr, config))


def mjpeg_stream(camera_id=None):
    config = _stream_config(camera_id)
    if not config or not config.get("enabled") or not config.get("host"):
        raise RuntimeError("GrowCam ist nicht aktiviert oder nicht konfiguriert.")
    if config.get("auth_paused"):
        raise RuntimeError(_pause_message(config))
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg ist nicht installiert.")
    hub = hub_for(config["camera_id"])
    status = _status_for(config["camera_id"])

    def on_error(exc):
        if not isinstance(exc, InterruptedError):
            with _config_lock:
                status["live_error"] = str(exc) if isinstance(exc, RuntimeError) else "Livebild fehlgeschlagen."

    with _config_lock:
        status["live_error"] = None
    frames = hub.frames(_source_key(config), lambda: _live_reader(config, hub, ffmpeg), on_error,
                        lambda: _current_source(config))
    try:
        for frame in frames:
            yield (b"--growcam\r\nContent-Type: image/jpeg\r\n"
                   + f"Content-Length: {len(frame)}\r\n\r\n".encode("ascii")
                   + frame + b"\r\n")
    finally:
        frames.close()


def growcam_loop():
    print("📷 GrowCam Snapshot-Thread gestartet")
    schedules = {}
    while True:
        monotonic_now = time.monotonic()
        wall_now = time.time()
        cameras = list_public_configs()
        active_ids = {camera["camera_id"] for camera in cameras}
        for stale_id in set(schedules) - active_ids:
            schedules.pop(stale_id, None)
        for config in cameras:
            camera_id = config["camera_id"]
            if (config.get("auth_paused") or not config.get("enabled")
                    or not (config.get("auto_snapshots") or config.get("timelapse_enabled"))):
                schedules.pop(camera_id, None)
                continue
            current_key = (
                config.get("auto_snapshots"), config.get("interval_sec"),
                config.get("timelapse_enabled"), config.get("timelapse_interval_sec"),
                config.get("timelapse_start_time"), config.get("timelapse_start_at"), config.get("timelapse_end_at"),
                config.get("batch_id"), config.get("host"),
            )
            schedule = schedules.setdefault(camera_id, {
                "key": None, "next_capture": 0.0, "last_archive_attempt": 0.0,
            })
            if current_key != schedule["key"]:
                schedule.update({"key": current_key, "next_capture": 0.0, "last_archive_attempt": 0.0})
            preview_due = config.get("auto_snapshots") and monotonic_now >= schedule["next_capture"]
            plan = timelapse_schedule_snapshot(config, now=wall_now)
            archive_due = bool(
                plan["capture_due"]
                and wall_now - schedule["last_archive_attempt"] >= 30
            )
            if config.get("host") and (preview_due or archive_due):
                # Another camera may have blocked the loop while the plan was edited.
                if config != public_config(camera_id):
                    continue
                if archive_due:
                    schedule["last_archive_attempt"] = wall_now
                result = capture_snapshot(archive=bool(archive_due), camera_id=camera_id)
                if not result.get("success"):
                    print(f"⚠️ GrowCam {camera_id} Aufnahme fehlgeschlagen:", result.get("error"))
                finished = time.monotonic()
                if config.get("auto_snapshots"):
                    schedule["next_capture"] = finished + int(config.get("interval_sec") or 60)
        time.sleep(1)


load_config()


__all__ = (
    "LATEST_IMAGE",
    "PRIMARY_CAMERA_ID",
    "TIMELAPSE_DIR",
    "camera_for_tent",
    "cameras_for_tent",
    "camera_health_snapshot",
    "capture_snapshot",
    "create_camera",
    "delete_recording",
    "delete_timelapse_frame",
    "delete_timelapse_frames",
    "frame_date_range",
    "delete_timelapse_video",
    "growcam_storage_summary",
    "list_all_timelapse_frames",
    "list_timelapse_videos",
    "growcam_loop",
    "latest_image_path",
    "list_recordings",
    "load_config",
    "list_timelapse_frames",
    "list_public_configs",
    "public_config",
    "mjpeg_stream",
    "next_timelapse_capture_label",
    "recording_dir_path",
    "resolve_recording",
    "resolve_timelapse_video",
    "resolve_timelapse_frame",
    "save_config",
    "status_snapshot",
    "start_timelapse_render",
    "timelapse_schedule_snapshot",
    "start_video_recording",
    "timelapse_summary",
    "timelapse_frame_days",
    "timelapse_download_filename",
)
