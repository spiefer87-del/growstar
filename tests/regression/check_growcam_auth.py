"""Simulate independent local RTSP logins and a persistent 401 pause."""
from pathlib import Path
import json
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import quote

from flask import Flask, g
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from services import growcam as cam
from routes import camera


def main():
    app = Flask(__name__)
    app.config.update(TESTING=True, SECRET_KEY="local-regression-only")
    app.add_url_rule("/grow-control/connections", "grow_control_connections", lambda: "")
    camera.register(app)
    permissions = []

    @app.before_request
    def user():
        g.current_user = {"id": 1, "permissions": permissions}

    password = "local /?@%#' Test"
    encoded = quote(password, safe="")
    form = {"camera_id": "camera_1", "host": "192.168.10.2", "name": "Kamera A",
            "username": "local", "port": "554", "path": "/live/ch00_0", "tent_id": "tent_1",
            "rtsp_password": password, "action": "test"}
    url = "/grow-control/connections/growcam/konfiguration"
    client = app.test_client()
    with tempfile.TemporaryDirectory() as td, patch.object(cam.shutil, "which", return_value="ffmpeg"), \
         patch.object(camera.tent_manager, "get", return_value={"id": "tent_1"}), \
         patch.object(camera, "write_audit") as audit, patch.object(cam.subprocess, "run") as run:
        cam.CONFIG_FILE = Path(td, "instance/growcam.json")
        cam.CAMERA_DIR = Path(td, "instance/growcam")
        cam.LATEST_IMAGE = cam.CAMERA_DIR / "latest.jpg"
        cam.load_config()
        cam.save_config({"host": form["host"], "enabled": True})
        cam.create_camera({"auto_snapshots": True, "host": "192.168.10.3", "enabled": True, "tent_id": "tent_2"})
        assert client.post(url, data=form).status_code == 403
        assert not run.called
        permissions.append("hardware.configure")

        def refused(args, **kwargs):
            assert password not in str(args) and encoded not in str(args)
            assert encoded in kwargs["stdin"].read().decode()
            return SimpleNamespace(returncode=1, stderr=f"RTSP returned 401 Unauthorized {password} {encoded}")

        run.side_effect = refused
        assert client.post(url, data=form).status_code == 302
        assert run.call_count == 1
        assert cam.CONFIG_FILE.stat().st_mode & 0o777 == 0o600
        paused = cam.load_config()
        assert paused["auth_paused"] and paused["pause_reason"] == "401"
        assert not paused["has_rtsp_password"] and password not in cam.CONFIG_FILE.read_text()
        assert paused["name"] != form["name"]
        assert client.post(url, data=form).status_code == 302
        assert run.call_count == 1
        assert client.post(url, data={**form, "pause_id": paused["pause_id"]}).status_code == 302
        assert run.call_count == 1
        assert not cam.public_config("camera_2")["auth_paused"]
        assert not cam.capture_snapshot()["success"]
        assert not cam.start_video_recording(30, 1)["success"]
        assert client.get("/pflanzenmanagement/kamera/live.mjpg?camera_id=camera_1").status_code == 503
        assert run.call_count == 1
        assert cam.camera_health_snapshot()[0]["stale"]
        with client.session_transaction() as session:
            visible = str([session.get("_flashes"), audit.call_args_list, cam.list_public_configs(),
                           cam.camera_health_snapshot(), cam.status_snapshot(), cam._config])
        assert password not in visible and encoded not in visible
        print("✅ 401 stoppt nur die betroffene Kamera, auch nach einem Neustart. Status und Audit enthalten kein Kennwort.")

        with patch.object(cam.time, "sleep", side_effect=InterruptedError), \
             patch.object(cam, "capture_snapshot", return_value={"success": True}) as snapshot:
            try:
                cam.growcam_loop()
            except InterruptedError:
                pass
            assert snapshot.call_count == 1 and snapshot.call_args.kwargs["camera_id"] == "camera_2"

        def success(args, **kwargs):
            assert encoded in kwargs["stdin"].read().decode()
            Image.new("RGB", (320, 180)).save(args[-1], format="JPEG")
            return SimpleNamespace(returncode=0, stderr="")

        cam.save_config({**cam.public_config(), "enabled": False})
        run.side_effect = success
        recovery = {**form, "pause_id": paused["pause_id"], "confirmed": "1"}
        assert client.post(url, data=recovery).status_code == 302
        restored = cam.load_config()
        assert restored["has_rtsp_password"] and not restored["auth_paused"]
        assert not restored["enabled"] and not cam.LATEST_IMAGE.exists()
        assert run.call_count == 2
        assert client.post(url, data=recovery).status_code == 302
        assert run.call_count == 2  # replaying an old recovery request must not connect
        assert restored["name"] == form["name"]

        assert client.post(url, data={"action": "pause", "camera_id": "camera_1"}).status_code == 302
        maintenance = cam.load_config()
        assert maintenance["pause_reason"] == "maintenance"
        assert not cam.public_config("camera_2")["auth_paused"]
        assert run.call_count == 2
        retry = {**recovery, "pause_id": maintenance["pause_id"], "path": "/", "rtsp_password": ""}
        run.side_effect = None
        run.return_value = SimpleNamespace(returncode=1, stderr="404 Not Found")
        assert client.post(url, data=retry).status_code == 302
        assert cam.load_config() == maintenance
        assert run.call_count == 3

        run.return_value = SimpleNamespace(returncode=1, stderr="403 Forbidden")
        assert client.post(url, data={**retry, "rtsp_password": "trial-only"}).status_code == 302
        denied = cam.load_config()
        assert denied["pause_reason"] == "403" and denied["pause_id"] != maintenance["pause_id"]
        assert denied["path"] == form["path"] and "trial-only" not in cam.CONFIG_FILE.read_text()
        assert client.post(url, data=retry).status_code == 302
        assert run.call_count == 4
        retry["pause_id"] = denied["pause_id"]
        run.side_effect = success
        with patch.object(cam, "_atomic_write_json", side_effect=OSError("test")):
            assert client.post(url, data=retry).status_code == 302
            assert cam.public_config() == denied
        assert cam.load_config() == denied
        assert client.post(url, data=retry).status_code == 302
        restored = cam.load_config()
        assert restored["path"] == "/" and not restored["auth_paused"]
        assert restored["has_rtsp_password"] and not restored["enabled"]
        assert not cam.LATEST_IMAGE.exists() and run.call_count == 6
        print("✅ Wartung, 404, 403, alte Formulare und Schreibfehler erhalten die bisherigen Verbindungsdaten.")
        try:
            cam.save_config({**restored, "host": "192.168.10.5"})
        except ValueError:
            pass
        else:
            raise AssertionError("Kennwort würde an ein neues Ziel weitergereicht")
        cam.save_config(restored, clear_password=True)
        assert not cam.load_config()["has_rtsp_password"]
        assert password not in cam.CONFIG_FILE.read_text()
        assert not cam.public_config("camera_2")["has_rtsp_password"]
        print("✅ Ein erfolgreicher Einzeltest beendet die Pause und respektiert deaktivierte Aufnahmen.")

        run.side_effect = None
        run.return_value = SimpleNamespace(returncode=1, stderr="Connection refused")
        assert "Port" in cam.capture_snapshot(camera_id="camera_2")["error"]
        assert not cam.public_config("camera_2")["auth_paused"]
        prior = json.loads(cam.CONFIG_FILE.read_text())
        with patch.object(cam, "_atomic_write_json", side_effect=OSError("test")):
            try:
                cam.save_config(cam.public_config(), rtsp_password=password)
            except OSError:
                pass
        assert not cam.public_config()["has_rtsp_password"]
        assert json.loads(cam.CONFIG_FILE.read_text()) == prior
        print("✅ Netzwerkfehler lösen keine Anmeldepause aus. Schreibfehler erhalten die gespeicherte Konfiguration.")

        # 3.18.19 registries stored only auth_paused.
        prior["cameras"][0]["auth_paused"] = True
        cam.CONFIG_FILE.write_text(json.dumps(prior))
        legacy = cam.load_config()
        assert legacy["auth_paused"] and legacy["pause_reason"] == "auth"
        count = run.call_count
        assert not cam.capture_snapshot()["success"] and count == run.call_count
        assert client.post(url, data={**form, "action": "save"}).status_code == 302
        assert not cam.public_config()["has_rtsp_password"] and count == run.call_count
        print("✅ Eine bestehende Pause aus 3.18.19 bleibt ohne neue Anmeldung bestehen.")


if __name__ == "__main__":
    main()
