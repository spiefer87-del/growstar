"""Station creation, multiple cameras per station, and isolated connection edits."""
from contextlib import contextmanager
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

from flask import Flask, g
from jinja2 import ChoiceLoader, DictLoader, FileSystemLoader

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from core.tents import TentManager
from routes import camera, dashboard
from services import growcam as cam


@contextmanager
def isolated_app():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        registry = TentManager(str(folder / "tents.json"))
        registry.load()
        registry.add_tent("tent_2", name="Zelt 2")
        with patch.object(camera, "tent_manager", registry), patch.object(dashboard, "tent_manager", registry), \
             patch.object(camera, "write_audit"), patch.object(camera, "list_batches", return_value=[]), \
             patch.multiple(cam, CONFIG_FILE=folder / "growcam.json", CAMERA_DIR=folder / "growcam",
                            LATEST_IMAGE=folder / "latest.jpg", TIMELAPSE_DIR=folder / "timelapse",
                            _configs={}, _config={}, _next_camera_number=2):
            cam.load_config()
            cam.save_config(dict(host="192.168.10.11", enabled=True, name="Oben", tent_id="tent_1"),
                            rtsp_password="test-only-secret")
            app = Flask(__name__)
            app.config.update(TESTING=True, SECRET_KEY="local-testing")
            app.jinja_loader = ChoiceLoader([
                DictLoader({"base.html": '<!doctype html><meta name="viewport" content="width=device-width">'
                           '{% block head %}{% endblock %}{% block page %}{% endblock %}'}),
                FileSystemLoader(str(ROOT / "templates")),
            ])
            permissions = ["grow.view", "hardware.view", "hardware.configure", "plants.edit"]
            app.jinja_env.globals.update(has_permission=lambda key: key in permissions,
                                         has_all_permissions=lambda *args: False,
                                         csrf_token=lambda: "test")
            @app.before_request
            def setup_user():
                g.current_user = {"id": 1, "permissions": permissions}

            camera.register(app)
            dashboard.register(app)
            app.add_url_rule("/photos", "plant_photo_manager", lambda: "")
            yield app, registry, permissions


def main():
    with isolated_app() as (app, registry, permissions):
        client = app.test_client()
        add = "/grow-control/connections/growcam/hinzufuegen"
        edit = "/grow-control/connections/growcam/konfiguration"
        def connections(station):
            return client.get("/grow-control/connections", query_string={"tent":station}).get_data(as_text=True)
        def station_page(station):
            return client.get("/grow-control/tents/" + station).get_data(as_text=True)
        def ids(station):
            return [c["camera_id"] for c in cam.cameras_for_tent(station)]
        form = dict(tent_id="tent_1", name="Seite", host="192.168.10.12", username="admin")
        assert 'id="growcam-add"' in connections("tent_1")
        assert 'class="header-camera-link"' in station_page("tent_1")
        permissions.remove("hardware.configure")
        assert 'id="growcam-add"' not in connections("tent_1")
        assert client.post(add, data=form).status_code == 403
        permissions.append("hardware.configure")
        assert "camera=camera_2" in client.post(add, data=form).location
        client.post(add, data=form)
        assert ids("tent_1") == ["camera_1","camera_2"]
        assert 'class="station-camera-picker"' in station_page("tent_1")
        assert 'id="growcam-camera_2"' in connections("tent_1")
        assert 'id="growcam-camera_2"' not in connections("tent_2")
        assert "test-only-secret" not in connections("tent_1")
        assert client.post(edit, data=form).status_code == 400
        form.update(camera_id="camera_2", connection_tent_id="tent_1", port="554", path="/live/ch00_0")
        original = cam.public_config("camera_1")
        client.post(edit, data=dict(form, name="Seitenansicht"))
        assert cam.public_config("camera_2")["name"] == "Seitenansicht"
        client.post(edit, data=dict(form, action="pause"))
        paused = cam.public_config("camera_2")
        assert paused["auth_paused"] and cam.public_config("camera_1") == original
        with patch.object(cam, "_read_frame", return_value=(640,480)) as read:
            client.post(edit, data=dict(form, action="test", confirmed="1", pause_id=paused["pause_id"]))
            assert read.call_count == 1
        assert not cam.public_config("camera_2")["auth_paused"]
        assert cam.public_config("camera_1") == original

        # Create the station after the app has started, including a non-numeric ID.
        registry.add_tent("nord_A", name="Zelt 3")
        empty = connections("nord_A")
        assert "Zelt 3" in empty and "noch keine Kamera" in empty and 'id="growcam-add"' in empty
        assert 'id="growcam-camera_' not in empty and 'class="header-camera-link"' not in station_page("nord_A")
        client.post(add, data=dict(tent_id="nord_A", host="192.168.10.14", name="Nord oben"))
        client.post(add, data=dict(tent_id="nord_A", host="192.168.10.14", path="/side", name="Nord Seite"))
        client.post(add, data=dict(tent_id="missing", host="192.168.10.15"))
        assert len(cam.list_public_configs()) == 4 and ids("nord_A") == ["camera_3","camera_4"]
        assert "camera_id=camera_4" in station_page("nord_A")
        assert "camera_id=camera_1" not in station_page("nord_A")
        result = client.get("/pflanzenmanagement/kamera?camera_id=camera_4").get_data(as_text=True)
        assert "Nord Seite" in result and "Oben" in result and "camera=camera_4" in result
        client.post("/pflanzenmanagement/kamera/konfiguration", data=dict(
            tent_id="nord_A", camera_id="camera_2", enabled="1", interval_sec="60", live_width="960", live_fps="15"))
        assert ids("nord_A") == ["camera_2","camera_3","camera_4"]
        client.post(edit, data=dict(form, action="pause"))
        assert not cam.public_config("camera_2")["auth_paused"]
        cam.load_config()
        assert ids("tent_1") == ["camera_1"] and ids("nord_A") == ["camera_2","camera_3","camera_4"]
        assert cam.public_config("camera_1") == original
        cam.save_config(dict(cam.public_config("camera_4"),enabled=False))
        assert ids("nord_A") == ["camera_2","camera_3"]
        assert len(cam.cameras_for_tent("nord_A",enabled_only=False)) == 3
        assert 'id="growcam-camera_4"' in connections("nord_A")
        assert 'camera_id=camera_4' not in station_page("nord_A")
        print("OK: mehrere Kameras, neue Station, Stationswechsel, Rechte, Speichern, Test und Neustart")

if __name__ == "__main__":
    main()
