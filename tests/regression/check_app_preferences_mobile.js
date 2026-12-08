// Use HTML rendered by check_app_preferences_quick_setpoints.py, with mocked sensors.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require('playwright');

(async () => {
    const root = path.resolve(__dirname, '../..');
    const fixtures = process.env.GROWSTAR_QUICK_FIXTURES;
    if (!fixtures) throw Error('Run the Flask checks with GROWSTAR_QUICK_FIXTURES first.');
    const browser = await chromium.launch({executablePath: process.env.GROWSTAR_CHROMIUM || undefined});
    try {
        const page = await browser.newPage({viewport: {width: 360, height: 800}});
        const errors = [], writes = [], designWrites = [];
        let both = false, conflict = false, themed = false, design = false, blowerStopped = false;
        const station = '/grow-control/tents/tent_2';
        const sectionFixtures = {
            [`${station}/temperature`]: 'chart-design.html',
            [`${station}/profiles`]: 'profiles-design.html',
            [`${station}/vpd-chart`]: 'vpd-chart-design.html',
            '/energie/diagramme': 'energy-chart-design.html',
        };
        page.on('pageerror', e => errors.push(e.message));
        await page.route('https://cdn.jsdelivr.net/npm/**', route => route.fulfill({
            contentType: 'application/javascript',
            body: route.request().url().endsWith('/chart.js') ? `
                window.Chart = class {
                    constructor(canvas, config) { this.data = config.data; this.options = config.options; window.testChart = this; }
                    update() {} destroy() {} setActiveElements() {}
                };
            ` : '',
        }));
        await page.route('http://growstar.test/**', async route => {
            const request = route.request(), pathname = new URL(request.url()).pathname;
            if (pathname.startsWith('/static/')) {
                await route.fulfill({path: path.join(root, pathname.slice(1))});
            } else if (pathname === '/account/design') {
                let fixture = 'app-design.html';
                if (request.method() === 'POST') {
                    const form = new URLSearchParams(request.postData());
                    designWrites.push(form);
                    fixture = {
                        'preset:waldlicht': 'app-design-preset.html',
                        'preset:sandstein': 'app-design-sandstein.html',
                        store: 'app-design-saved.html',
                        reset: 'app-design-reset.html',
                    }[form.get('design_action')] || fixture;
                }
                await route.fulfill({path: path.join(fixtures, fixture)});
            } else if (pathname === '/account/app') {
                await route.fulfill({path: path.join(fixtures, 'preferences.html')});
            } else if (pathname === '/grow-control/design' || pathname === '/grow-control/tents/tent_1/design') {
                await route.fulfill({path: path.join(fixtures, 'dashboard-design.html')});
            } else if (pathname === station) {
                const fixture = design ? 'station-design.html' : themed ? 'station-themed.html' : both ? 'station-both.html' : 'station.html';
                await route.fulfill({path: path.join(fixtures, fixture)});
            } else if (sectionFixtures[pathname]) {
                await route.fulfill({path: path.join(fixtures, sectionFixtures[pathname])});
            } else if (pathname === '/grow-control') {
                await route.fulfill({path: path.join(fixtures, 'overview-themed.html')});
            } else if (pathname === '/admin/roles') {
                await route.fulfill({path: path.join(fixtures, 'roles-design.html')});
            } else if (pathname.endsWith('/quick-setpoints')) {
                if (request.method() === 'POST') {
                    writes.push({payload: request.postDataJSON(), pathname, headers: request.headers()});
                    await route.fulfill(conflict ? {status: 409, json: {success: false, message: 'Profil inzwischen geändert.'}} : {json: {success: true}});
                } else await route.fulfill({json: {success: true, vpd_auto: true, profile: 'Vegetation',
                    values: {DAY_TEMP: 24, NIGHT_TEMP: 20, DAY_HUM: 55, NIGHT_HUM: 60,
                        DAY_TEMP_TOL: 1, NIGHT_TEMP_TOL: 0, DAY_HUM_TOL: 5, NIGHT_HUM_TOL: 3},
                    tolerance_limits: {temp: [0, 10], hum: [0, 30]},
                    limits: {MIN_TEMP: 17, MAX_TEMP: 30, MIN_HUM: 35, MAX_HUM: 80}}});
            } else if (pathname === '/api/energy/history') {
                await route.fulfill({json: {label: 'Heute', series: [{name: 'Zelt 2', controller: false,
                    points: [{ts: 1000, power: 20}, {ts: 1100, power: 22}]}]}});
            } else if (pathname.endsWith('/history')) {
                await route.fulfill({json: [{ts: Date.now() / 1000, temp: 23, hum: 56, target: 22}]});
            } else if (pathname.endsWith('/profiles')) {
                await route.fulfill({json: {success: true, active_profile: 'Vegetation', profiles: {Vegetation: {}}}});
            } else if (pathname.endsWith('/config')) await route.fulfill({json: {config: {}}});
            else if (pathname === '/api/tents') await route.fulfill({json: {tents: [{id: 'tent_2', name: 'Zelt 2', runtime_loaded: true, control_enabled: true}]}});
            else if (pathname.endsWith('/state')) {
                const on = {assigned: true, mode: 'ENV', physical_known: true, physical_on: true};
                await route.fulfill({json: {temp: 23, hum: 56, outside_temp: 16.1, outside_hum: 48.4, devices: themed ? {
                    light: on, heating: {...on, safety_blocked: true}, dehumidifier: {mode: 'OFF', assigned: true},
                    vent: {...on, physical_on: false},
                    fan: blowerStopped ? {...on, env_phase: 'controller_idle', controller_readback: {motor_stopped: true}} : on,
                } : {}}});
            }
            else await route.fulfill({status: 404});
        });
        await page.goto('http://growstar.test/account/app');
        const widthFits = () => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);
        assert(await widthFits());
        assert.equal(await page.locator('#temperature_action').inputValue(), 'quick');
        assert.equal(await page.locator('#app-background').count(), 0);
        await page.getByRole('button', {name: 'Growstar Navigation öffnen'}).click();
        await page.locator('#growstar-settings-submenu a[href="/account/design"]').click();
        assert.equal(await page.locator('#temperature_action').count(), 0);
        const designNav = page.getByRole('navigation', {name: 'Design'});
        await designNav.getByRole('link', {name: 'Dashboard-Design'}).click();
        assert.equal(await designNav.getByRole('link', {name: 'Dashboard-Design'}).getAttribute('aria-current'), 'page');
        assert.equal(await page.locator('#stationSelect').inputValue(), '/grow-control/tents/tent_1/design');
        assert(await widthFits());
        await designNav.getByRole('link', {name: 'App-Design'}).click();
        assert.equal(await designNav.getByRole('link', {name: 'App-Design'}).getAttribute('aria-current'), 'page');
        assert.equal(await page.locator('#app-background').inputValue(), 'forest');
        assert.equal(await page.locator('body').evaluate(el => getComputedStyle(el).backgroundColor), 'rgb(16, 37, 30)');
        await page.locator('#app-background').selectOption('aubergine');
        assert.equal(await page.locator('body').evaluate(el => getComputedStyle(el).backgroundColor), 'rgb(37, 25, 48)');
        await page.reload();
        assert.equal(await page.locator('#app-background').inputValue(), 'forest');

        await page.goto(`http://growstar.test${station}`);
        const dialog = page.locator('#climate-quick');
        const day = page.locator('#climate-quick-day'), night = page.locator('#climate-quick-night');
        const temperature = page.locator('#temp-card');
        assert.equal(await page.locator('#hum-card').locator('..').getAttribute('href'), `${station}/humidity`);
        assert.equal(await page.locator('#hum-card').locator('..').getAttribute('aria-haspopup'), null);
        await temperature.click();
        await day.waitFor();
        assert.equal(await day.inputValue(), '24');
        assert.equal(await night.inputValue(), '20');
        assert.equal(await page.locator('#climate-quick-day-band').textContent(), 'Tag: 23 bis 25 °C');
        assert(await dialog.getByRole('button', {name: 'Toleranz Nacht senken'}).isDisabled());
        await dialog.getByRole('button', {name: 'Sollwert Tag erhöhen'}).click();
        await dialog.getByRole('button', {name: 'Toleranz Tag erhöhen'}).click();
        assert.equal(await day.inputValue(), '24.1');
        assert.equal(await page.locator('#climate-quick-day-tol').inputValue(), '1.1');
        assert.equal(await page.locator('#climate-quick-day-band').textContent(), 'Tag: 23 bis 25,2 °C');
        assert(await dialog.getByText('Zelt 2 · Tag und Nacht', {exact: true}).isVisible());
        assert(await dialog.getByText(/VPD-Automatik:/).isVisible());
        assert.equal(await dialog.getByRole('link', {name: 'Diagramm öffnen'}).getAttribute('href'), `http://growstar.test${station}/temperature`);
        assert(await widthFits());
        await night.fill('21.3');
        assert.equal(writes.length, 0);
        await dialog.getByRole('button', {name: 'Schließen'}).click();
        assert.equal(writes.length, 0);
        await temperature.click();
        await day.waitFor();
        assert.equal(await night.inputValue(), '20');
        await day.fill('31');
        await dialog.getByRole('button', {name: 'Speichern'}).click();
        assert.equal(writes.length, 0);
        await day.fill('24.5');
        await dialog.getByRole('button', {name: 'Toleranz Tag erhöhen'}).click();
        await dialog.getByRole('button', {name: 'Speichern'}).click();
        await dialog.waitFor({state: 'hidden'});
        assert.equal(writes[0].pathname, '/api/tents/tent_2/quick-setpoints');
        assert.equal(writes[0].headers['x-csrf-token'], 'test-csrf');
        assert.deepEqual(writes[0].payload, {values: {DAY_TEMP: 24.5, DAY_TEMP_TOL: 1.1}, before: {DAY_TEMP: 24, DAY_TEMP_TOL: 1}, profile: 'Vegetation'});
        assert(await page.getByText('Temperatur: Sollwerte und Toleranzen für diese Station gespeichert.').isVisible());

        both = conflict = true;
        await page.reload();
        await page.locator('#hum-card').click();
        await day.waitFor();
        assert.equal(await dialog.getByRole('heading').textContent(), 'Luftfeuchtigkeit einstellen');
        assert.equal(await day.inputValue(), '55');
        assert.equal(await night.inputValue(), '60');
        assert.equal(await page.locator('#climate-quick-night-band').textContent(), 'Nacht: 57 bis 63 %');
        await page.setViewportSize({width: 320, height: 640});
        await dialog.getByRole('button', {name: 'Toleranz Nacht senken'}).click();
        assert.equal(await page.locator('#climate-quick-night-tol').inputValue(), '2');
        assert.equal(await page.locator('#climate-quick-night-band').textContent(), 'Nacht: 58 bis 62 %');
        assert(await widthFits());
        assert(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth));
        await dialog.getByRole('button', {name: 'Speichern'}).click();
        await dialog.getByText('Profil inzwischen geändert.', {exact: true}).waitFor();
        assert.deepEqual(writes[1].payload, {values: {NIGHT_HUM_TOL: 2}, before: {NIGHT_HUM: 60, NIGHT_HUM_TOL: 3}, profile: 'Vegetation'});
        assert(await dialog.getByRole('button', {name: 'Speichern'}).isDisabled());
        // A custom background and each group and card can be changed independently.
        await page.goto('http://growstar.test/account/design');
        await page.locator('#color-background_color').fill('#000000');
        await page.locator('#color-device_on_color').fill('#ff69b4');
        await page.locator('#color-device_off_color').fill('#000000');
        const style = (selector, property) => page.locator(selector).evaluate((el, prop) => getComputedStyle(el)[prop], property);
        assert.equal(await page.locator('#app-background').inputValue(), 'custom');
        assert.equal(await style('body', 'backgroundColor'), 'rgb(0, 0, 0)');
        assert.equal(await style('[data-preview-tile="device-on"]', 'backgroundColor'), 'rgb(255, 105, 180)');
        assert.match(await style('[data-preview-tile="device-on"]', 'backgroundImage'), /linear-gradient/);
        assert.equal(await style('[data-preview-tile="device-on"]', 'color'), 'rgb(0, 0, 0)');
        assert.equal(await style('[data-preview-tile="device-off"]', 'color'), 'rgb(255, 255, 255)');
        await page.getByText('Einzelne Gerätekacheln', {exact: true}).click();
        await page.locator('.app-color-device summary').getByText('Lüfter', {exact: true}).click();
        await page.locator('#color-tile_fan_on_color').fill('#008b8b');
        assert.equal(await style('[data-preview-tile="device-on"]', 'backgroundColor'), 'rgb(0, 139, 139)');
        assert.match(await style('[data-preview-tile="device-on"]', 'backgroundImage'), /linear-gradient/);
        assert.equal(await page.locator('[data-preview-tile="device-on"] span').textContent(), 'Lüfter');
        await page.getByRole('button', {name: 'Farbe zurücksetzen: Ein, Lüfter', exact: true}).click();
        assert.equal(await style('[data-preview-tile="device-on"]', 'backgroundColor'), 'rgb(255, 105, 180)');
        await page.locator('#color-device_disabled_color').fill('#ffcc00');
        assert.equal(await style('[data-preview-tile="device-disabled"]', 'backgroundColor'), 'rgb(255, 204, 0)');
        await page.getByRole('button', {name: 'Farbe zurücksetzen: Geräte: Deaktiviert', exact: true}).click();
        assert.equal(await page.locator('#color-device_disabled_color').inputValue(), '');
        await page.locator('#color-button_color').fill('#d2f0f8');
        assert.equal(await style('#app-pref-form .app-pref-actions button:not([name])', 'backgroundColor'), 'rgb(210, 240, 248)');
        assert.equal(await page.locator('#color-appbar_color').isVisible(), false);
        await page.locator('#color-menu_surfaces').fill('#243548');
        await page.locator('#color-panel_surfaces').fill('#345678');
        assert.equal(await page.locator('#color-appbar_color').inputValue(), '#243548');
        assert.equal(await page.locator('#color-menu_color').inputValue(), '#243548');
        assert.equal(await page.locator('#color-settings_panel_color').inputValue(), '#345678');
        assert.equal(await page.locator('#color-table_color').inputValue(), '#345678');
        await page.getByText('Einzelfarben für Menü und Flächen', {exact: true}).click();
        await page.locator('#color-settings_panel_color').fill('#f0ead6');
        await page.locator('#color-settings_input_color').fill('#e6ccff');
        await page.locator('#color-appbar_color').fill('#2b3146');
        await page.locator('#color-menu_color').fill('#dad1e7');
        await page.locator('#color-secondary_color').fill('#254e58');
        assert.equal(await page.locator('#color-menu_surfaces').getAttribute('placeholder'), 'Unterschiedlich');
        assert.equal(await style('#app-pref-form fieldset:first-of-type', 'backgroundColor'), 'rgb(240, 234, 214)');
        assert.equal(await style('#app-pref-form fieldset:first-of-type legend', 'color'), 'rgb(0, 0, 0)');
        assert.equal(await style('#app-background', 'backgroundColor'), 'rgb(230, 204, 255)');
        assert.equal(await style('#color-background_color', 'backgroundColor'), 'rgb(230, 204, 255)');
        assert.equal(await style('.growstar-appbar', 'backgroundColor'), 'rgb(43, 49, 70)');
        await page.getByRole('button', {name: 'Growstar Navigation öffnen'}).click();
        assert.equal(await style('.growstar-nav-drawer.is-open', 'backgroundColor'), 'rgb(218, 209, 231)');
        assert.equal(await style('.growstar-nav-brand strong', 'color'), 'rgb(0, 0, 0)');
        await page.locator('#growstar-navigation-overlay.is-open').waitFor();
        await page.keyboard.press('Escape');
        await page.getByRole('button', {name: 'Farbe zurücksetzen: Sekundärfarbe der Einstellungsblöcke', exact: true}).click();
        assert.equal(await style('#app-pref-form fieldset:first-of-type', 'backgroundColor'), 'rgb(27, 38, 56)');
        assert.equal(await style('#app-background', 'backgroundColor'), 'rgb(230, 204, 255)');
        await page.locator('#color-system_text_color').fill('#fde68a');
        await page.locator('#system_font').selectOption('serif');
        await page.locator('#color-tile_text_color').fill('#add8e6');
        await page.locator('#tile_font').selectOption('mono');
        assert.equal(await style('body', 'backgroundColor'), 'rgb(0, 0, 0)');
        assert.equal(await style('.app-color-preview', 'backgroundColor'), 'rgb(37, 78, 88)');
        assert.equal(await style('h1', 'color'), 'rgb(253, 230, 138)');
        assert.match(await style('h1', 'fontFamily'), /Georgia/);
        assert.match(await style('[data-preview-tile="device-on"]', 'fontFamily'), /Courier New/);
        assert.equal(await style('[data-preview-tile="device-on"]', 'color'), 'rgb(173, 216, 230)');
        await page.getByRole('button', {name: 'Farbe zurücksetzen: Schriftfarbe Kacheln', exact: true}).click();
        assert.equal(await style('[data-preview-tile="device-on"]', 'color'), 'rgb(0, 0, 0)');
        assert.equal(await style('h1', 'color'), 'rgb(253, 230, 138)');
        assert(await widthFits());

        themed = true;
        await page.goto(`http://growstar.test${station}`);
        await page.waitForFunction(() => document.getElementById('light-state')?.textContent === 'EIN');
        assert.equal(await style('#light-card', 'backgroundColor'), 'rgb(255, 105, 180)');
        assert.equal(await style('#light-card h2', 'color'), 'rgb(0, 0, 0)');
        assert.equal(await style('#vent-card', 'backgroundColor'), 'rgb(0, 0, 0)');
        assert.equal(await style('#fan-card', 'backgroundColor'), 'rgb(0, 139, 139)');
        assert.match(await style('#fan-card', 'backgroundImage'), /linear-gradient/);
        assert.equal(await style('#temp-card', 'backgroundColor'), 'rgb(234, 230, 255)');
        assert.equal(await style('#outside-temp-card', 'backgroundColor'), 'rgb(255, 205, 89)');
        assert((await style('#heating-card', 'backgroundImage')).includes('linear-gradient'));
        assert.equal(await page.locator('#heating-state').textContent(), 'SAFE AUS');
        assert.equal(await page.locator('#dehumidifier-state').textContent(), 'DEAKTIVIERT');
        assert.equal(await style('#dehumidifier-card', 'backgroundColor'), 'rgb(100, 34, 121)');
        assert.equal(await style('#humidifier-card', 'backgroundColor'), 'rgb(255, 204, 0)');
        for (const selector of ['.back-link', '.header-camera-link', '.tent-switcher', '.growstar-menu-toggle']) {
            assert.equal(await style(selector, 'backgroundColor'), 'rgb(210, 240, 248)');
            assert.equal(await style(selector, 'color'), 'rgb(0, 0, 0)');
        }
        blowerStopped = true;
        await page.waitForFunction(() => document.getElementById('fan-state')?.textContent === '0 %');
        assert.equal(await style('#fan-card', 'backgroundColor'), 'rgb(10, 10, 10)');
        assert.equal(await page.locator('#fan-mode').textContent(), 'Umgebung');
        assert.equal(await page.locator('#fan-detail').textContent(), '');
        assert(await widthFits());

        const safetyBackground = await style('#heating-card', 'backgroundImage');
        const safetyText = await style('#heating-card h2', 'color');
        design = true;
        await page.reload();
        await page.waitForFunction(() => document.getElementById('light-state')?.textContent === 'EIN');
        assert.equal(await style('body', 'backgroundColor'), 'rgb(255, 0, 255)');
        assert.equal(await style('#env-grid', 'backgroundColor'), 'rgb(0, 255, 255)');
        assert.equal(await style('#device-grid', 'backgroundColor'), 'rgb(0, 255, 255)');
        assert.equal(await style('#outside-temp-card', 'backgroundColor'), 'rgb(15, 23, 42)');
        assert.equal(await style('#outside-hum-card', 'backgroundColor'), 'rgb(15, 23, 42)');
        assert.match(await style('#outside-temp-card', 'backgroundImage'), /linear-gradient/);
        assert.equal(await page.locator('#outside-temp-value').textContent(), '16.1');
        assert.equal(await style('.growstar-appbar', 'backgroundColor'), 'rgb(43, 49, 70)');
        assert.equal(await style('.heading-content h1', 'color'), 'rgb(253, 230, 138)');
        assert.match(await style('.growstar-appbar', 'fontFamily'), /Georgia/);
        assert.equal(await style('#temp-card h2', 'color'), 'rgb(173, 216, 230)');
        assert.match(await style('#temp-card h2', 'fontFamily'), /Courier New/);
        assert.equal(await style('#heating-card', 'backgroundImage'), safetyBackground);
        assert.equal(await style('#heating-card h2', 'color'), safetyText);
        assert(await widthFits());
        await page.goto('http://growstar.test/admin/roles');
        assert.equal(await style('table', 'backgroundColor'), 'rgb(37, 78, 88)');
        assert.equal(await style('table th:first-child', 'color'), 'rgb(253, 230, 138)');
        await page.goto('http://growstar.test/grow-control');
        await page.getByRole('link', {name: 'Zelt 2 öffnen'}).waitFor();
        assert.equal(await style('.tent-card', 'backgroundColor'), 'rgb(255, 238, 204)');
        assert.equal(await style('.tent-card .tent-id', 'color'), 'rgb(0, 0, 0)');
        assert.equal(await style('.tent-values-outside .tent-value:first-child strong', 'color'), 'rgb(0, 0, 0)');
        const tools = page.locator('.grow-tools .module-card');
        assert.deepEqual(await tools.locator('h3').allTextContents(),
            ['Profile', 'Design', 'Grow Intelligence', 'Diagramme', 'Energie']);
        const toolColors = () => tools.evaluateAll(cards => cards.map(card => ({
            background: getComputedStyle(card).backgroundColor,
            action: getComputedStyle(card.querySelector('.module-action')).color,
            accent: getComputedStyle(card, '::after').backgroundColor,
        })));
        const themedTools = await toolColors();
        for (const card of themedTools) {
            assert.equal(card.background, 'rgb(255, 238, 204)');
            assert.equal(card.action, 'rgb(0, 0, 0)');
            assert.equal(card.accent, themedTools[0].accent);
        }
        await page.locator('body').evaluate(body => body.style.setProperty('--app-button-color', '#8b315a'));
        assert.notEqual((await toolColors())[0].accent, themedTools[0].accent);
        await page.locator('body').evaluate(body => {
            body.dataset.appColors = 'settings-panel';
            body.style.removeProperty('--app-station-card-color');
            body.style.removeProperty('--app-station-card-ink');
            body.style.removeProperty('--app-button-color');
            body.style.setProperty('--app-settings-panel-color', '#2e343e');
            body.style.setProperty('--app-settings-panel-ink', '#ffffff');
        });
        for (const card of await toolColors()) {
            assert.equal(card.background, 'rgb(46, 52, 62)');
            assert.equal(card.action, 'rgb(255, 255, 255)');
        }
        await page.locator('body').evaluate(body => body.removeAttribute('data-app-colors'));
        assert.match(await style('.grow-tools .module-card.profiles', 'backgroundImage'), /linear-gradient/);
        assert.equal(await style('.grow-tools .module-card.profiles .module-action', 'color'), 'rgb(34, 197, 94)');
        assert(await widthFits());

        await page.goto('http://growstar.test/account/design');
        await page.getByRole('button', {name: 'Waldlicht', exact: true}).click();
        assert.equal(designWrites[0].get('design_action'), 'preset:waldlicht');
        await page.locator('#color-menu_surfaces').waitFor();
        assert.equal(await page.locator('#color-menu_surfaces').inputValue(), '#122b23');
        assert.equal(await style('.growstar-appbar', 'backgroundColor'), 'rgb(18, 43, 35)');
        await page.locator('#color-menu_surfaces').fill('#2b3146');
        await page.locator('#design-name').fill('Nacht & Morgentau');
        await page.getByRole('button', {name: 'Als eigenes Design speichern', exact: true}).click();
        assert.equal(designWrites[1].get('design_action'), 'store');
        assert.equal(designWrites[1].get('appbar_color'), '#2b3146');
        assert.equal(designWrites[1].get('menu_color'), '#2b3146');
        assert.equal(await page.locator('#saved-design').inputValue(), 'Nacht & Morgentau');
        await page.locator('#color-menu_surfaces').waitFor();
        assert.equal(await page.locator('#color-menu_surfaces').getAttribute('placeholder'), 'Unterschiedlich');
        await page.getByRole('button', {name: 'Auf Growstar-Standard zurücksetzen', exact: true}).click();
        assert.equal(designWrites[2].get('design_action'), 'reset');
        assert.equal(await page.locator('#app-background').inputValue(), 'standard');
        assert.equal(await page.locator('#tile_font').inputValue(), 'standard');
        assert.equal(await page.locator('#saved-design').inputValue(), 'Nacht & Morgentau');
        assert(await widthFits());

        const presets = page.locator('.app-design-preset');
        assert.deepEqual(await presets.locator('strong').allTextContents(), [
            'Waldlicht', 'Tiefsee', 'Kupferabend', 'Amethyst',
            'Sandstein', 'Nordlicht', 'Kirschholz', 'Mondstaub',
        ]);
        await presets.getByText('Sandstein', {exact: true}).click();
        assert.equal(designWrites[3].get('design_action'), 'preset:sandstein');
        await page.locator('#color-panel_surfaces').waitFor();
        assert.equal(await style('.app-design-library fieldset', 'backgroundColor'), 'rgb(231, 216, 192)');
        assert.equal(await style('.app-design-preset:first-child', 'color'), 'rgb(0, 0, 0)');
        assert.equal(await style('[data-preview-tile="outside"]', 'backgroundColor'), 'rgb(198, 167, 119)');
        assert.equal(await style('[data-preview-tile="outside"]', 'color'), 'rgb(0, 0, 0)');
        assert(await widthFits());

        await page.getByRole('button', {name: 'Growstar Navigation öffnen'}).click();
        const activeMenu = '#growstar-settings-submenu a.active';
        assert.match(await style(activeMenu, 'backgroundColor'), /color\(srgb/);
        assert.match(await style('.growstar-nav-group-row.active .growstar-nav-icon', 'backgroundColor'), /color\(srgb/);

        await page.goto(`http://growstar.test${station}/temperature`);
        await page.waitForFunction(() => window.testChart?.data.datasets.length === 2);
        assert.equal(await style('#history-card', 'backgroundColor'), 'rgb(240, 234, 214)');
        assert.equal(await style('.summary-card.current', 'backgroundColor'), 'rgb(240, 234, 214)');
        assert.equal(await style('.metric-tabs', 'backgroundColor'), 'rgb(240, 234, 214)');
        assert.equal(await style('.pill[data-range="24h"]', 'backgroundColor'), 'rgb(210, 240, 248)');
        assert.equal(await style('.pill[data-range="6h"]', 'backgroundColor'), 'rgb(230, 204, 255)');
        assert.deepEqual(await page.evaluate(() => window.testChart.data.datasets.map(item => item.borderColor)),
            ['#8b315a', '#685013']);
        await page.locator('#toggle-secondary').click();
        await page.waitForFunction(() => window.testChart.data.datasets.length === 3);
        assert.equal(await page.evaluate(() => window.testChart.data.datasets[2].borderColor), '#1c5a80');
        assert(await widthFits());

        await page.goto(`http://growstar.test${station}/profiles`);
        assert.equal(await style('#profile-selection-card', 'backgroundColor'), 'rgb(240, 234, 214)');
        assert.equal(await style('.status-item:first-child', 'backgroundColor'), 'rgb(230, 204, 255)');
        assert.equal(await style('.profile-station-switch select', 'backgroundColor'), 'rgb(210, 240, 248)');
        assert.equal(await style('.profile-selection-actions .activate-button', 'backgroundColor'), 'rgb(210, 240, 248)');
        assert(await widthFits());

        await page.goto(`http://growstar.test${station}/vpd-chart`);
        assert.equal(await style('.vc-chart-card', 'backgroundColor'), 'rgb(240, 234, 214)');
        await page.waitForFunction(() => document.getElementById('vc-detail').textContent.includes('gespeicherte Innenpunkte'));
        const corner = await page.locator('#vc-canvas').evaluate(canvas =>
            [...canvas.getContext('2d').getImageData(1, 1, 1, 1).data]);
        assert.deepEqual(corner, [230, 204, 255, 255]);
        assert(await widthFits());

        await page.goto('http://growstar.test/energie/diagramme');
        await page.locator('#stationChart polyline').waitFor();
        assert.equal(await style('.chart-card:first-child', 'backgroundColor'), 'rgb(240, 234, 214)');
        assert.equal(await style('#stationChart .chart-svg text:first-of-type', 'fill'), 'rgb(253, 230, 138)');
        assert.notEqual(await page.locator('#stationChart polyline').getAttribute('stroke'), '#38bdf8');
        assert(await widthFits());
        assert.deepEqual(errors, []);
        console.log('✅ Mobil: Vorlagen, Menümarkierungen, Diagramme, Profile und Standard-Reset geprüft');
    } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exit(1); });
