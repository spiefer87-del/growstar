"""Regression for energy shortcuts and station-scoped camera connections."""
import ast
from pathlib import Path
from unittest.mock import Mock
from flask import Flask, request

ROOT = Path(__file__).resolve().parents[2]

def read(name):
    return (ROOT / name).read_text(encoding="utf-8")

def extract_function(path, name, namespace):
    node = next(n for n in ast.walk(ast.parse(read(path)))
                if isinstance(n, ast.FunctionDef) and n.name == name)
    node.decorator_list = []
    exec(compile(ast.Module(body=[node], type_ignores=[]), path, "exec"), namespace)
    return namespace[name]

def main():
    app = Flask(__name__)
    manager = Mock()
    manager.list_tents.return_value = [{"id": "tent_1"}, {"id": "tent_2"}, {"id": "tent_3"}]
    manager.default_tent_id.return_value = "tent_1"
    cameras = [{"camera_id": "camera_1", "tent_id": "tent_1"},
               {"camera_id": "camera_2", "tent_id": "tent_2"}]
    scope = extract_function("routes/dashboard.py", "grow_control_connections", {
        "request": request, "tent_manager": manager, "growcams_for_tent": lambda station_id, enabled_only: [c for c in cameras if c["tent_id"] == station_id],
        "render_template": lambda name, **values: values,
    })
    for query, station, expected in [
        ("", "tent_1", [cameras[0]]),
        ("?tent=tent_2", "tent_2", [cameras[1]]),
        ("?tent=tent_3", "tent_3", []),
        ("?tent=unknown", "tent_1", [cameras[0]]),
    ]:
        with app.test_request_context("/grow-control/connections"+query):
            context = scope()
            assert context["connection_tent_id"] == station
            assert context["cameras"] == expected
    manager.list_tents.return_value = []
    with app.test_request_context("/grow-control/connections"):
        assert scope()["cameras"] == []

    from flask import flash, redirect, url_for
    app.secret_key = "isolated-regression"
    app.add_url_rule("/grow-control/connections", "grow_control_connections", lambda: "")
    save = Mock()
    pause = Mock()
    audit = Mock()
    manager.get.return_value = {"id": "tent_1"}
    config = {"camera_id": "camera_1", "tent_id": "tent_1", "name": "Kamera 1",
              "host": "192.0.2.1", "port": 554}
    save.return_value = config
    configure = extract_function("routes/camera.py", "growcam_hardware_configure", dict(
        request=request, selected_camera=lambda: config, save_config=save,
        pause_for_setup=pause, _audit=audit, flash=flash, redirect=redirect,
        url_for=url_for, tent_manager=manager,
    ))
    with app.test_request_context("/", method="POST", data={
        "connection_tent_id": "tent_2", "tent_id": "tent_2", "action": "pause"}):
        response = configure()
        assert "tent=tent_1" in response.location
        assert not pause.called and not save.called
    with app.test_request_context("/", method="POST", data={
        "connection_tent_id": "tent_1", "tent_id": "tent_1", "action": "pause"}):
        assert "tent=tent_1" in configure().location
        pause.assert_called_once_with("camera_1")
    with app.test_request_context("/", method="POST", data={
        "connection_tent_id": "tent_1", "tent_id": "tent_1", "action": "save"}):
        assert "tent=tent_1" in configure().location
        assert save.call_count == 1

    energy = read("templates/energie.html")
    for target in ("energy-current", "energy-today", "energy-total", "energy-reset"):
        assert energy.count(f'data-energy-target="{target}"') == 2
        assert energy.count(f'id="{target}"') == 1
    assert "parent.open = true" in energy and "target.scrollIntoView(" in energy
    assert "fragment.content.querySelectorAll" in energy
    connections = read("templates/connections.html")
    assert "connection_tent_id|tojson" in connections
    assert 'name="connection_tent_id"' in connections
    assert 'id="growcam-add"' in connections and "and connection_tent_id and not cameras" not in connections
    assert "location.assign(url)" in connections
    camera = read("templates/plants/camera.html")
    assert camera.count("tent=camera.tent_id, camera=camera.camera_id") == 2
    assert "{% for camera_item in cameras %}" in camera
    print("OK: station scope, stale camera scope, redirects, energy targets, global camera menu")

if __name__ == "__main__":
    main()
