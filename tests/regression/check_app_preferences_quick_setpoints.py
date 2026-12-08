#!/usr/bin/env python3
"""Exercise account preferences and station setpoints via the real Flask routes."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import json
import os
import sys
import threading

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from flask import Flask, url_for
from werkzeug.routing import BuildError

import db
from auth.app_design_presets import DESIGN_PRESETS
from auth.app_preferences import read_app_preferences
from auth.database import ADMIN_ROLE_NAME, assign_role, create_user, get_user_by_id, init_auth_db, save_app_preferences
from auth.middleware import install_auth
from core.config import DEFAULT_CONFIG
from core.runtime import TentRuntime
from routes import admin, auth, dashboard, energy, tents


def make_app():
    app = Flask(__name__, template_folder=str(ROOT / "templates"), static_folder=str(ROOT / "static"))
    app.config.update(SECRET_KEY="test-only-key", TESTING=True)
    auth.register(app)
    admin.register(app)
    dashboard.register(app)
    energy.register(app)
    tents.register(app)
    install_auth(app)

    def template_url(endpoint, **kwargs):
        # Unrelated menu destinations are registered by other modules in production.
        try:
            return url_for(endpoint, **kwargs)
        except BuildError:
            assert endpoint not in {
                "app_preferences_page", "app_design_page", "api_tent_quick_setpoints", "hardware_management_dashboard",
                "grow_control_tent_temperature", "grow_control_tent_humidity",
            }
            return "/fixture/" + endpoint

    app.jinja_env.globals["url_for"] = template_url
    return app


def sign_in(app, user_id):
    client = app.test_client()
    with client.session_transaction() as session:
        session.update(user_id=user_id, session_version=1, _csrf_token="test-csrf")
    return client


def station(identifier, name):
    saved = []
    cfg = deepcopy(DEFAULT_CONFIG)
    cfg.update(ACTIVE_PROFILE="Vegetation", VPD_CONTROL_MODE="OFF")
    rt = TentRuntime(identifier, name, SimpleNamespace(ramp_active=False, live_state={}),
                     cfg, threading.RLock(), _save_config_callback=lambda current: saved.append(deepcopy(current)))
    return rt, saved


def main():
    with TemporaryDirectory() as work, patch.object(db, "DB_FILE", str(Path(work) / "test.db")):
        init_auth_db()
        editor_id = create_user("editor", "Editor", "unused")
        reader_id = create_user("reader", "Reader", "unused")
        assign_role(editor_id, "Manager")
        assign_role(reader_id, "Viewer")
        # Start from the previous schema with existing accounts and role assignments.
        connection = db.get_db()
        connection.execute("ALTER TABLE users DROP COLUMN app_preferences")
        connection.commit()
        connection.close()
        init_auth_db()
        init_auth_db()
        assert get_user_by_id(editor_id)["app_preferences"] == "{}"

        app = make_app()
        editor, reader = sign_in(app, editor_id), sign_in(app, reader_id)
        anonymous = app.test_client()
        settings_url = "/account/app"
        design_url = "/account/design"
        station_url = "/grow-control/tents/tent_2"
        api_url = "/api/tents/tent_2/quick-setpoints"
        prefs = {"temperature_action": "quick", "humidity_action": "chart"}
        hdr = {"X-CSRF-Token": "test-csrf"}
        assert anonymous.get(settings_url).status_code == 302
        assert anonymous.get(design_url).status_code == 302
        assert anonymous.get(api_url).status_code == 401
        assert editor.post(settings_url, data=prefs).status_code == 400
        assert editor.post(design_url, data={"background": "forest"}).status_code == 400
        assert editor.post(design_url, data={"csrf_token": "test-csrf", "background": "other"}).status_code == 400
        assert editor.post(settings_url, data=dict(prefs, csrf_token="test-csrf", humidity_action="other")).status_code == 400
        with ThreadPoolExecutor(max_workers=2) as pool:
            action_save = pool.submit(editor.post, settings_url, data=dict(prefs, csrf_token="test-csrf",
                                                                          user_id=reader_id, background="midnight"))
            design_save = pool.submit(sign_in(app, editor_id).post, design_url, data={
                "csrf_token": "test-csrf", "background": "forest", "temperature_action": "chart",
            })
            assert action_save.result().location == settings_url
            assert design_save.result().location == design_url
        assert 'data-app-background="forest"' in sign_in(app, editor_id).get(settings_url).text
        assert 'data-app-background="standard"' in reader.get(settings_url).text
        # Preferences can be set by accounts without any administrative permissions.
        plain = sign_in(app, create_user("plain", "Plain", "unused"))
        assert plain.get(settings_url).status_code == 200
        assert plain.get(design_url).status_code == 200
        assert 'class="design-navigation"' not in plain.get(design_url).text
        assert plain.post(design_url, data={"csrf_token": "test-csrf", "background": "graphite"}).status_code == 303
        assert plain.get("/grow-control/design").status_code == 403
        assert plain.post(settings_url, data=dict(prefs, csrf_token="test-csrf")).status_code == 303
        assert reader.post(settings_url, data=dict(prefs, csrf_token="test-csrf")).status_code == 303
        print("✅ Bestehende Konten migriert, persönliche Auswahl gespeichert, Rollen und CSRF geprüft")

        one, writes_one = station("tent_1", "Zelt 1")
        two, writes_two = station("tent_2", "Zelt 2")
        runtimes = {one.tent_id: one, two.tent_id: two}
        manager = SimpleNamespace(get=lambda tent: {"name": runtimes[tent].name} if tent in runtimes else None,
                                  default_tent_id=lambda: "tent_1",
                                  list_tents=lambda: [{"id": item.tent_id, "name": item.name} for item in runtimes.values()])
        with patch.object(tents, "tent_manager", manager), patch.object(dashboard, "tent_manager", manager), \
             patch.object(tents, "get_runtime", side_effect=runtimes.__getitem__), \
             patch.object(dashboard, "growcam_for_tent", return_value=None), \
             patch.object(tents, "enqueue_setting_change_event") as log:
            dash = editor.get(station_url)
            assert dash.status_code == 200
            assert 'data-quick-setpoint="temp"' in dash.text and 'data-quick-setpoint="hum"' not in dash.text
            assert 'data-quick-setpoint=' not in reader.get(station_url).text
            assert f'href="{station_url}/humidity"' in dash.text
            app_settings = editor.get(settings_url).text
            app_design = editor.get(design_url).text
            station_design = editor.get(station_url + "/design")
            assert '<h1>App-Einstellungen</h1>' in app_settings and 'name="temperature_action"' in app_settings
            assert 'name="background"' not in app_settings and 'app-colors.js' not in app_settings
            assert '<h1>App-Design</h1>' in app_design and 'name="background"' in app_design
            assert 'name="temperature_action"' not in app_design
            default_design = editor.get("/grow-control/design", follow_redirects=True)
            assert default_design.request.path == "/grow-control/tents/tent_1/design"
            assert default_design.status_code == 200 and '<div class="meta">Zelt 1 · tent_1</div>' in default_design.text
            assert station_design.status_code == 200 and '<div class="meta">Zelt 2 · tent_2</div>' in station_design.text
            assert 'href="/account/design" aria-current="page"' in app_design
            assert 'href="/account/design">App-Design</a>' in station_design.text
            assert 'class="active" href="/account/design"' in station_design.text
            snapshot = editor.get(api_url).get_json()
            assert snapshot['values']['DAY_TEMP'] == two.config['DAY_TEMP']
            value = two.config['DAY_TEMP'] + 0.5
            body = {"values": {"DAY_TEMP": value}, "before": {"DAY_TEMP": two.config['DAY_TEMP']},
                    "profile": snapshot['profile']}
            assert editor.post(api_url, json=body).status_code == 400
            assert reader.post(api_url, json=body, headers=hdr).status_code == 403
            assert editor.post(api_url, json=dict(body, values={"MIN_TEMP": 0}), headers=hdr).status_code == 400
            for invalid in [True, "25", None, float("nan"), two.config['MAX_TEMP'] + 1]:
                assert editor.post(api_url, json=dict(body, values={"DAY_TEMP": invalid}), headers=hdr).status_code == 400
            assert editor.post(api_url, json=dict(body, profile="Anderes Profil"), headers=hdr).status_code == 409
            assert not writes_two
            saved = editor.post(api_url, json=body, headers=hdr)
            assert saved.status_code == 200, saved.text
            assert saved.get_json()['changed_keys'] == ['DAY_TEMP']
            assert writes_two == [dict(one.config, DAY_TEMP=value)] and not writes_one
            assert log.call_args.kwargs['station_id'] == 'tent_2'
            assert editor.post(api_url, json=body, headers=hdr).status_code == 409
            assert len(writes_two) == 1

            assert snapshot['values']['NIGHT_TEMP_TOL'] == two.config['NIGHT_TEMP_TOL']
            assert snapshot['tolerance_limits'] == {'temp': [0, 10], 'hum': [0, 30]}
            changes = {'DAY_TEMP_TOL': 1.3, 'NIGHT_HUM_TOL': 4.5}
            expected = {key: two.config[key] for key in (*changes, 'DAY_TEMP', 'NIGHT_HUM')}
            tolerances = {'values': changes, 'before': expected, 'profile': snapshot['profile']}
            assert reader.post(api_url, json=tolerances, headers=hdr).status_code == 403
            for key, invalid in [('DAY_TEMP_TOL', -0.1), ('DAY_TEMP_TOL', 10.1), ('NIGHT_HUM_TOL', 30.1)]:
                bad = dict(tolerances, values=dict(changes, **{key: invalid}))
                assert editor.post(api_url, json=bad, headers=hdr).status_code == 400
            stale_target = dict(tolerances, before=dict(expected, DAY_TEMP=expected['DAY_TEMP'] - 0.1))
            assert editor.post(api_url, json=stale_target, headers=hdr).status_code == 409
            assert len(writes_two) == 1
            assert editor.post(api_url, json=tolerances, headers=hdr).get_json()['changed_keys'] == sorted(changes)
            assert len(writes_two) == 2 and not writes_one
            assert writes_two[-1] == dict(writes_two[0], **changes)
            assert editor.get(api_url).get_json()['values']['NIGHT_HUM_TOL'] == 4.5

            fixture_dir = os.environ.get("GROWSTAR_QUICK_FIXTURES")
            if fixture_dir:
                Path(fixture_dir, 'station.html').write_text(dash.text, encoding='utf-8')
                Path(fixture_dir, 'preferences.html').write_text(app_settings, encoding='utf-8')
                Path(fixture_dir, 'app-design.html').write_text(app_design, encoding='utf-8')
                Path(fixture_dir, 'dashboard-design.html').write_text(default_design.text, encoding='utf-8')
                assert editor.post(settings_url, data=dict(prefs, csrf_token="test-csrf", humidity_action="quick")).status_code == 303
                Path(fixture_dir, 'station-both.html').write_text(editor.get(station_url).text, encoding='utf-8')

            for key in ("device_disabled_color", "tile_dehumidifier_disabled_color", "button_color", "station_card_color"):
                assert f'name="{key}"' in app_design and f'name="{key}"' not in app_settings
            colors = dict(prefs, csrf_token="test-csrf", background="custom",
                          background_color="#000000", device_on_color="#FF69B4",
                          device_off_color="#000000", environment_color="#ffffff",
                          device_disabled_color="#ffcc00", button_color="#d2f0f8", station_card_color="#ffeecc",
                          tile_dehumidifier_disabled_color="#642279",
                          **{"tile_fan_on_color": "#008b8b", "tile_fan_off_color": "#0a0a0a",
                             "tile_temp_color": "#eae6ff", "tile_outside-temp_color": "#ffcd59"})
            disallowed = dict(colors, device_on_color="#123456; color: red")
            assert editor.post(design_url, data=disallowed).status_code == 400
            for key in ("device_disabled_color", "tile_dehumidifier_disabled_color", "button_color", "station_card_color"):
                assert editor.post(design_url, data=dict(colors, **{key: "#aabbcc!important"})).status_code == 400
            assert editor.post(design_url, data=dict(colors, background_color="")).status_code == 400
            assert editor.post(design_url, data=colors).status_code == 303
            with patch.object(dashboard, "growcam_for_tent", return_value={"camera_id": "test", "name": "Kamera"}):
                themed = sign_in(app, editor_id).get(station_url).text
            assert 'class="header-camera-link"' in themed
            assert 'data-app-background="custom"' in themed
            assert '--app-device-on-color:#ff69b4;--app-device-on-ink:#000000' in themed
            assert '--app-device-off-color:#000000;--app-device-off-ink:#ffffff' in themed
            assert '#device-grid #fan-card.on' in themed and '#device-grid #fan-card.off' in themed
            assert '#env-grid #temp-card.env' in themed and '#env-grid #outside-temp-card.env' in themed
            assert '#device-grid #dehumidifier-card.disabled' in themed
            overview = editor.get('/grow-control')
            assert overview.status_code == 200 and 'tent-overview-grid' in overview.text
            for token in ('--app-device-disabled-color:#ffcc00;--app-device-disabled-ink:#000000',
                          '--app-button-color:#d2f0f8;--app-button-ink:#000000',
                          '--app-station-card-color:#ffeecc;--app-station-card-ink:#000000'):
                assert token in themed and token in overview.text
                assert token not in reader.get(station_url).text
            if fixture_dir:
                Path(fixture_dir, 'overview-themed.html').write_text(overview.text, encoding='utf-8')
            assert '--app-device-on-color' not in reader.get(station_url).text
            assert 'data-quick-setpoint="temp"' in themed
            if fixture_dir:
                Path(fixture_dir, 'station-themed.html').write_text(themed, encoding='utf-8')
            assert editor.post(design_url, data=dict(colors, tile_fan_on_color="")).status_code == 303
            reset = editor.get(station_url).text
            assert '#device-grid #fan-card.on' not in reset
            assert '#device-grid #fan-card.off' in reset and '--app-device-on-color:#ff69b4' in reset
            assert editor.post(design_url, data=dict(colors, button_color="", station_card_color="",
                               device_disabled_color="", tile_dehumidifier_disabled_color="")).status_code == 303
            unthemed = editor.get(station_url).text
            for token in ("--app-button-color:", "--app-station-card-color:", "--app-device-disabled-color:",
                          "#device-grid #dehumidifier-card.disabled"):
                assert token not in unthemed
            print("✅ Freie Farben und Kontrast je Konto, ungültige CSS-Werte und Rücksetzen einzelner Farben geprüft")

            save_app_preferences(editor_id, dict(prefs, secondary_color="#00ffff"))
            legacy_design = editor.get(station_url).text
            assert '--app-secondary-color:#00ffff' in legacy_design and '--app-table-color:#00ffff' in legacy_design
            assert editor.post(design_url, data={"csrf_token": "test-csrf", "background": "forest", "table_color": ""}).status_code == 303
            reset_table = editor.get(station_url).text
            assert '--app-secondary-color:#00ffff' in reset_table and '--app-table-color:' not in reset_table

            design = dict(colors, background_color="#ff00ff", secondary_color="#00ffff",
                          table_color="#254e58", settings_panel_color="#f0ead6", settings_input_color="#e6ccff",
                          appbar_color="#2b3146", menu_color="#dad1e7",
                          system_text_color="#fde68a", system_font="serif",
                          tile_text_color="#add8e6", tile_font="mono",
                          chart_line_color="#8b315a", chart_secondary_color="#1c5a80",
                          chart_target_color="#685013", **{"tile_outside-temp_color": ""})
            for key, invalid in [('secondary_color', 'red'), ('settings_panel_color', 'transparent'),
                                 ('table_color', 'blue'), ('settings_input_color', '#0'),
                                 ('appbar_color', '#12345678'), ('menu_color', 'blue'), ('system_text_color', '#123'),
                                 ('tile_text_color', 'inherit'), ('tile_font', 'serif; color:red'),
                                 ('chart_line_color', '#123'), ('chart_target_color', 'blue')]:
                assert editor.post(design_url, data=dict(design, **{key: invalid})).status_code == 400
            assert editor.post(design_url, data=design).status_code == 303
            station_design = sign_in(app, editor_id).get(station_url).text
            reader_design = reader.get(station_url).text
            for token in ('--app-background-color:#ff00ff', '--app-secondary-color:#00ffff',
                          '--app-table-color:#254e58', '--app-settings-panel-color:#f0ead6',
                          '--app-settings-input-color:#e6ccff', '--app-appbar-color:#2b3146', '--app-menu-color:#dad1e7',
                          '--app-system-text-color:#fde68a', '--app-system-font:Georgia, serif',
                          '--app-chart-line-color:#8b315a', '--app-chart-secondary-color:#1c5a80',
                          '--app-chart-target-color:#685013',
                          '--app-tile-text-color:#add8e6', '--app-tile-font:'):
                assert token in station_design and token not in reader_design
            if fixture_dir:
                Path(fixture_dir, 'station-design.html').write_text(station_design, encoding='utf-8')
                for page, suffix in (('temperature', 'chart'), ('profiles', 'profiles'), ('vpd-chart', 'vpd-chart')):
                    response = editor.get(f'{station_url}/{page}')
                    assert response.status_code == 200 and '--app-chart-line-color:#8b315a' in response.text
                    Path(fixture_dir, f'{suffix}-design.html').write_text(response.text, encoding='utf-8')
                energy_charts = editor.get('/energie/diagramme')
                assert energy_charts.status_code == 200 and 'chart-theme.js' in energy_charts.text
                Path(fixture_dir, 'energy-chart-design.html').write_text(energy_charts.text, encoding='utf-8')
                admin_id = create_user("administrator", "Administrator", "unused")
                assign_role(admin_id, ADMIN_ROLE_NAME)
                administrator = sign_in(app, admin_id)
                assert administrator.post(design_url, data=design).status_code == 303
                roles = administrator.get('/admin/roles')
                assert roles.status_code == 200 and '<table>' in roles.text
                Path(fixture_dir, 'roles-design.html').write_text(roles.text, encoding='utf-8')
            assert editor.post(settings_url, data=dict(prefs, csrf_token="test-csrf")).status_code == 303
            assert '--app-system-font:Georgia, serif' in editor.get(station_url).text
            assert editor.post(design_url, data=dict(design, tile_font="standard", tile_text_color="")).status_code == 303
            reset_design = editor.get(station_url).text
            assert '--app-tile-font:' not in reset_design and '--app-tile-text-color:' not in reset_design
            assert '--app-system-font:Georgia, serif' in reset_design and '--app-secondary-color:#00ffff' in reset_design
            print("✅ Flächenfarben und Schriften je Konto gespeichert, alte Tabellenfarbe übernommen und einzeln zurückgesetzt")

            theme_data = {"csrf_token": "test-csrf"}
            name = "Nacht & Morgentau"
            custom = dict(design, design_action="store", design_name=name, tile_fan_on_color="#556677")
            assert editor.post(design_url, data=custom).status_code == 303
            account_design = editor.get(design_url).text
            assert "Nacht &amp; Morgentau" in account_design and "Nacht &amp; Morgentau" not in reader.get(design_url).text
            assert '--app-appbar-color:#2b3146' in account_design and '--app-menu-color:#dad1e7' in account_design
            duplicate = editor.post(design_url, data=dict(custom, design_name=name.upper(), background_color="#1199cc"))
            assert duplicate.status_code == 400
            assert "bereits ein Design gespeichert" in duplicate.text and 'value="#1199cc"' in duplicate.text
            assert '#1199cc' not in editor.get(design_url).text
            for key, (_, palette) in DESIGN_PRESETS.items():
                assert editor.post(design_url, data=dict(theme_data, design_action=f"preset:{key}")).status_code == 303
                themed_page = editor.get(design_url).text
                assert f'--app-background-color:{palette["background_color"]}' in themed_page
                assert 'name="tile_fan_on_color" value=""' in themed_page
                if key == "waldlicht" and fixture_dir:
                    Path(fixture_dir, 'app-design-preset.html').write_text(themed_page, encoding='utf-8')
                if key == "sandstein" and fixture_dir:
                    Path(fixture_dir, 'app-design-sandstein.html').write_text(themed_page, encoding='utf-8')
            assert reader.post(design_url, data=dict(theme_data, design_action="apply", saved_design=name)).status_code == 400
            assert editor.post(design_url, data=dict(theme_data, design_action="preset:unbekannt")).status_code == 400
            assert editor.post(design_url, data=dict(theme_data, design_action="apply", saved_design=name)).status_code == 303
            restored = editor.get(station_url).text
            assert '#556677' in restored and '--app-system-font:Georgia, serif' in restored
            assert '--app-chart-line-color:#8b315a' in restored
            assert '--app-appbar-color:#2b3146' in restored and '--app-menu-color:#dad1e7' in restored
            assert editor.post(design_url, data={"design_action": "reset"}).status_code == 400
            assert editor.post(design_url, data=dict(theme_data, design_action="reset")).status_code == 303
            standard_page = editor.get(design_url).text
            active = read_app_preferences(get_user_by_id(editor_id))
            defaults = read_app_preferences(None)
            for key in defaults.keys() - {"saved_designs", "temperature_action", "humidity_action"}:
                assert active[key] == defaults[key], key
            assert active["temperature_action"] == "quick" and active["humidity_action"] == "chart"
            assert set(active["saved_designs"]) == {name}
            assert json.loads(get_user_by_id(editor_id)["app_preferences"])["table_color"] == ""
            if fixture_dir:
                Path(fixture_dir, 'app-design-saved.html').write_text(account_design, encoding='utf-8')
                Path(fixture_dir, 'app-design-reset.html').write_text(standard_page, encoding='utf-8')
            assert editor.post(design_url, data=dict(theme_data, design_action="apply", saved_design=name)).status_code == 303
            assert '#556677' in editor.get(station_url).text
            assert editor.post(design_url, data=dict(theme_data, design_action="delete", saved_design=name)).status_code == 303
            assert not read_app_preferences(get_user_by_id(editor_id))["saved_designs"]
            assert '#556677' in editor.get(station_url).text
            print("✅ Vorlagen, eigene Designs, Kontotrennung und vollständiger App-Design-Reset geprüft")

            print("✅ Schreibrechte, getrennte Kachelwahl, Stationstrennung, Teilupdate, Wertebereich und veraltete Dialoge geprüft")


if __name__ == '__main__':
    main()
