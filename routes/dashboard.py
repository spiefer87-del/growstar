from flask import abort, jsonify, redirect, render_template, request, url_for

from core.devices import get_device_default_label, get_device_icon, get_device_label
from core.runtime import get_runtime
from core.tents import manager as tent_manager, validate_tent_id
from services.growcam import (
    camera_for_tent as growcam_for_tent,
    list_public_configs as growcam_public_configs,
)
from services.spiderfarmer import list_controllers as list_spiderfarmer_controllers


_DEVICE_META = {
    "heating": {"label": "Heizung", "icon": "🔥"},
    "fan": {"label": "Lüfter", "icon": "💨"},
    "light": {"label": "Beleuchtung", "icon": "💡"},
    "vent": {"label": "Ventilator", "icon": "🌀"},
    "irrigation": {"label": "Bewässerung", "icon": "💧"},
    "humidifier": {"label": "Luftbefeuchter", "icon": "💦"},
    "dehumidifier": {"label": "Entfeuchter", "icon": "🌬️"},
    "light2": {"label": "Licht 2", "icon": "💡"},
    "vent2": {"label": "Ventilator 2", "icon": "🌀"},
    "aux1": {"label": "Wasserpumpen", "icon": "💧"},
    "aux2": {"label": "Zusatzgerät 2", "icon": "🔌"},
    "aux3": {"label": "Zusatzgerät 3", "icon": "🔌"},
    "aux4": {"label": "Zusatzgerät 4", "icon": "🔌"},
}


def _tent_page_context(tent_id):
    try:
        tent_id = validate_tent_id(tent_id)
    except ValueError:
        abort(404)

    tent = tent_manager.get(tent_id)
    if tent is None:
        abort(404)

    camera = growcam_for_tent(tent_id)
    camera_available = bool(camera)

    return {
        "tent_id": tent_id,
        "tent_name": tent.get("name") or tent_id,
        "default_tent_id": tent_manager.default_tent_id(),
        "station_camera_available": camera_available,
        "station_camera_name": camera.get("name") if camera_available else None,
        "station_camera_id": camera.get("camera_id") if camera_available else None,
    }


def _design_page_context(tent_id):
    context = _tent_page_context(tent_id)
    context["design_tents"] = tent_manager.list_tents()
    return context


def _default_tent_url(endpoint, **values):
    return url_for(
        endpoint,
        tent_id=tent_manager.default_tent_id(),
        **values,
    )


def _spiderfarmer_controllers_payload():
    """Return only the normalized, existing read model for the UI.

    SF.3C deliberately does not create a command abstraction. It exposes the
    already-normalized SF.3A/SF.3B controller/device projection through one GET
    endpoint so the browser can display real controller state.
    """

    controllers = list_spiderfarmer_controllers()

    return {
        "success": True,
        "phase": "SF.3C",
        "read_only": True,
        "controller_count": len(controllers),
        "controllers": controllers,
    }


def register(app):

    # ================================================================
    # Growstar Main Dashboard
    # ================================================================

    @app.route("/")
    def dashboard():
        return render_template("dashboard.html")

    # ================================================================
    # Grow Control Hub + generische Stationsseiten
    # ================================================================

    @app.route("/grow-control")
    def grow_control_dashboard():
        return render_template("grow_control_dashboard.html")

    @app.route("/hardware")
    def hardware_management_dashboard():
        return render_template("hardware/dashboard.html")

    @app.route("/grow-control/sensors")
    def grow_control_sensors_dashboard():
        return render_template("grow_control_sensors.html")

    @app.route("/grow-control/setup")
    def grow_control_setup():
        return render_template("grow_control_setup.html")

    @app.route("/grow-control/connections")
    def grow_control_connections():
        tents = tent_manager.list_tents()
        station_ids = {tent["id"] for tent in tents}
        station_id = request.args.get("tent") or tent_manager.default_tent_id()
        if station_id not in station_ids:
            station_id = next(iter(tents), {}).get("id", "")
        return render_template(
            "connections.html",
            cameras=[camera for camera in growcam_public_configs()
                     if station_id and camera.get("tent_id") == station_id],
            tents=tents,
            connection_tent_id=station_id,
        )

    @app.route("/grow-control/watchdog")
    def grow_control_watchdog():
        return render_template("watchdog.html")

    @app.route("/grow-control/live")
    def grow_control_live():
        return redirect(
            _default_tent_url("grow_control_tent"),
            code=302,
        )

    @app.route("/grow-control/profiles")
    def grow_control_profiles():
        return redirect(
            _default_tent_url("grow_control_tent_profiles"),
            code=302,
        )

    @app.route("/grow-control/design")
    def grow_control_design():
        return redirect(
            _default_tent_url("grow_control_tent_design"),
            code=302,
        )

    @app.route("/grow-control/diagrams")
    def grow_control_diagrams_dashboard():
        return render_template(
            "grow_control_diagrams.html",
            tents=tent_manager.list_tents(),
            default_tent_id=tent_manager.default_tent_id(),
        )

    @app.route("/grow-control/diagrams/temperature")
    def grow_control_diagram_temperature():
        return redirect(
            _default_tent_url("grow_control_tent_temperature"),
            code=302,
        )

    @app.route("/grow-control/diagrams/humidity")
    def grow_control_diagram_humidity():
        return redirect(
            _default_tent_url("grow_control_tent_humidity"),
            code=302,
        )

    @app.route("/grow-control/diagrams/vpd")
    def grow_control_diagram_vpd():
        return redirect(
            _default_tent_url("grow_control_tent_vpd"),
            code=302,
        )

    @app.route("/grow-control/tents/<tent_id>")
    def grow_control_tent(tent_id):
        return render_template(
            "grow_control.html",
            **_tent_page_context(tent_id),
        )

    def _environment_history_page(tent_id, metric):
        context = _tent_page_context(tent_id)
        meta = {
            "temp": ("Temperatur", "🌡️"),
            "hum": ("Luftfeuchtigkeit", "💧"),
            "vpd": ("VPD", "🌱"),
            "ppfd": ("Helligkeit", "☀️"),
            "water_temp": ("Wassertemperatur", "🌡️"),
            "compare": ("Messwerte vergleichen", "📊"),
            "live": ("Live-Aufzeichnung", "🔴"),
        }
        title, icon = meta[metric]
        return render_template(
            "environment_history.html",
            initial_metric=metric,
            metric_title=title,
            metric_icon=icon,
            **context,
        )

    @app.route("/grow-control/tents/<tent_id>/temperature")
    def grow_control_tent_temperature(tent_id):
        return _environment_history_page(tent_id, "temp")

    @app.route("/grow-control/tents/<tent_id>/humidity")
    def grow_control_tent_humidity(tent_id):
        return _environment_history_page(tent_id, "hum")

    @app.route("/grow-control/tents/<tent_id>/vpd")
    def grow_control_tent_vpd(tent_id):
        return _environment_history_page(tent_id, "vpd")

    @app.route("/grow-control/tents/<tent_id>/vpd-chart")
    def grow_control_tent_vpd_chart(tent_id):
        return render_template(
            "vpd_chart.html",
            tents=tent_manager.list_tents(),
            **_tent_page_context(tent_id),
        )

    @app.route("/grow-control/tents/<tent_id>/vpd-control")
    def grow_control_tent_vpd_control(tent_id):
        return render_template(
            "vpd_control_log.html",
            **_tent_page_context(tent_id),
        )

    @app.route("/grow-control/tents/<tent_id>/ppfd")
    def grow_control_tent_ppfd(tent_id):
        return _environment_history_page(tent_id, "ppfd")

    @app.route("/grow-control/tents/<tent_id>/water-temperature")
    def grow_control_tent_water_temperature(tent_id):
        return _environment_history_page(tent_id, "water_temp")

    @app.route("/grow-control/tents/<tent_id>/compare")
    def grow_control_tent_compare(tent_id):
        return _environment_history_page(tent_id, "compare")

    @app.route("/grow-control/tents/<tent_id>/live-chart")
    def grow_control_tent_live_chart(tent_id):
        return _environment_history_page(tent_id, "live")

    @app.route("/grow-control/tents/<tent_id>/settings")
    def grow_control_tent_settings(tent_id):
        return render_template(
            "settings.html",
            **_tent_page_context(tent_id),
        )

    @app.route("/grow-control/tents/<tent_id>/profiles")
    def grow_control_tent_profiles(tent_id):
        return render_template(
            "profiles.html",
            **_tent_page_context(tent_id),
        )

    @app.route("/grow-control/tents/<tent_id>/design")
    def grow_control_tent_design(tent_id):
        return render_template(
            "design.html",
            **_design_page_context(tent_id),
        )

    @app.route("/grow-control/tents/<tent_id>/sensors")
    def grow_control_tent_sensors(tent_id):
        return render_template(
            "sensoren.html",
            **_tent_page_context(tent_id),
        )

    @app.route("/grow-control/tents/<tent_id>/devices/<device>")
    def grow_control_tent_device(tent_id, device):
        context = _tent_page_context(tent_id)
        meta = _DEVICE_META.get(device)
        if meta is None:
            abort(404)

        try:
            runtime = get_runtime(context["tent_id"])
            device_label = get_device_label(device, runtime=runtime)
        except KeyError:
            device_label = get_device_default_label(device)

        return render_template(
            "device_control.html",
            device_key=device,
            device_label=device_label,
            device_icon=get_device_icon(device),
            **context,
        )

    # ================================================================
    # Spider Farmer · SF.3C native read-only UI
    # ================================================================

    @app.get("/system/spiderfarmer")
    def spiderfarmer_system_page():
        return render_template("spiderfarmer.html")

    @app.get("/api/spiderfarmer/controllers")
    def api_spiderfarmer_controllers():
        return jsonify(_spiderfarmer_controllers_payload())

    # ================================================================
    # Legacy URLs -> Default-Station
    # ================================================================

    @app.route("/settings")
    def settings():
        return redirect(_default_tent_url("grow_control_tent_settings"), code=302)

    @app.route("/profiles")
    def profiles():
        return redirect(_default_tent_url("grow_control_tent_profiles"), code=302)

    @app.route("/sensoren")
    def sensoren_page():
        return redirect(_default_tent_url("grow_control_tent_sensors"), code=302)

    @app.route("/temperature")
    def temperature_page():
        return redirect(_default_tent_url("grow_control_tent_temperature"), code=302)

    @app.route("/humidity")
    def humidity_page():
        return redirect(_default_tent_url("grow_control_tent_humidity"), code=302)

    @app.route("/vpd")
    def vpd_page():
        return redirect(_default_tent_url("grow_control_tent_vpd"), code=302)

    @app.route("/light-level")
    def light_level_page():
        return redirect(_default_tent_url("grow_control_tent_ppfd"), code=302)

    @app.route("/heizung")
    def heizung_page():
        return redirect(_default_tent_url("grow_control_tent_device", device="heating"), code=302)

    @app.route("/abluft")
    def abluft_page():
        return redirect(_default_tent_url("grow_control_tent_device", device="fan"), code=302)

    @app.route("/licht")
    def licht_page():
        return redirect(_default_tent_url("grow_control_tent_device", device="light"), code=302)

    @app.route("/ventilator")
    def ventilator_page():
        return redirect(_default_tent_url("grow_control_tent_device", device="vent"), code=302)

    @app.route("/bewaesserung")
    def bewaesserung_page():
        return redirect(_default_tent_url("grow_control_tent_device", device="irrigation"), code=302)

    @app.route("/luftbefeuchter")
    def luftbefeuchter_page():
        return redirect(_default_tent_url("grow_control_tent_device", device="humidifier"), code=302)

    @app.route("/luftentfeuchter")
    def luftentfeuchter_page():
        return redirect(_default_tent_url("grow_control_tent_device", device="dehumidifier"), code=302)

    @app.route("/licht2")
    def licht2_page():
        return redirect(_default_tent_url("grow_control_tent_device", device="light2"), code=302)

    @app.route("/ventilator2")
    def ventilator2_page():
        return redirect(_default_tent_url("grow_control_tent_device", device="vent2"), code=302)

    # ================================================================
    # Weitere bestehende globale Module
    # ================================================================

    @app.route("/diagrams")
    def diagrams_page():
        return render_template("diagrams.html")

    @app.route("/system")
    def system_page():
        # Rückwärtskompatibler Einstieg für alte Lesezeichen. Das frühere
        # System-Kacheldashboard duplizierte nur die aktuelle Hardware-Navigation.
        return redirect(url_for("hardware_management_dashboard"), code=302)

    @app.route("/design")
    def design_page():
        return render_template(
            "design.html",
            **_design_page_context(tent_manager.default_tent_id()),
        )

    @app.route("/energie")
    def energie_page():
        return render_template("energie.html")

    @app.route("/energie/settings")
    def energie_settings_page():
        return render_template("energie_settings.html")

    @app.route("/connections")
    def connections_page():
        # Rückwärtskompatibler Einstieg: dieselbe zentrale Multi-Station-Seite,
        # mit dem Default-Zelt vorausgewählt.
        return redirect(
            url_for(
                "grow_control_connections",
                tent=tent_manager.default_tent_id(),
            ),
            code=302,
        )

    @app.route("/watchdog")
    def watchdog_page():
        return redirect(url_for("grow_control_watchdog"), code=302)

    @app.route("/devices")
    def devices():
        return render_template("devices.html")

    @app.route("/devices/<gateway_id>")
    def gateway_page(gateway_id):
        return render_template("gateway.html", gateway_id=gateway_id)

    @app.route("/devices/blu/<device_id>")
    def bluetooth_device_page(device_id):
        return render_template("blu_device.html", device_id=device_id)
