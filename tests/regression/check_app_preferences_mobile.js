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
        const errors = [], writes = [];
        let both = false, conflict = false;
        const station = '/grow-control/tents/tent_2';
        page.on('pageerror', e => errors.push(e.message));
        await page.route('http://growstar.test/**', async route => {
            const request = route.request(), pathname = new URL(request.url()).pathname;
            if (pathname.startsWith('/static/')) {
                await route.fulfill({path: path.join(root, pathname.slice(1))});
            } else if (pathname === '/account/app' || pathname === station) {
                const fixture = pathname === '/account/app' ? 'preferences.html' : both ? 'station-both.html' : 'station.html';
                await route.fulfill({path: path.join(fixtures, fixture)});
            } else if (pathname.endsWith('/quick-setpoints')) {
                if (request.method() === 'POST') {
                    writes.push({payload: request.postDataJSON(), pathname, headers: request.headers()});
                    await route.fulfill(conflict ? {status: 409, json: {success: false, message: 'Profil inzwischen geändert.'}} : {json: {success: true}});
                } else await route.fulfill({json: {success: true, vpd_auto: true, profile: 'Vegetation',
                    values: {DAY_TEMP: 24, NIGHT_TEMP: 20, DAY_HUM: 55, NIGHT_HUM: 60,
                        DAY_TEMP_TOL: 1, NIGHT_TEMP_TOL: 0, DAY_HUM_TOL: 5, NIGHT_HUM_TOL: 3},
                    tolerance_limits: {temp: [0, 10], hum: [0, 30]},
                    limits: {MIN_TEMP: 17, MAX_TEMP: 30, MIN_HUM: 35, MAX_HUM: 80}}});
            } else if (pathname.endsWith('/config')) await route.fulfill({json: {config: {}}});
            else if (pathname === '/api/tents') await route.fulfill({json: {tents: [{id: 'tent_2', name: 'Zelt 2'}]}});
            else if (pathname.endsWith('/state')) await route.fulfill({json: {temp: 23, hum: 56}});
            else await route.fulfill({status: 404});
        });
        await page.goto('http://growstar.test/account/app');
        const widthFits = () => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);
        assert(await widthFits());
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
        assert.deepEqual(errors, []);
        console.log('✅ Mobil: Farbvorschau, Kachelaktionen, Dialog mit Diagrammlink, Abbrechen, Grenzen, Speichern und Konflikt geprüft');
    } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exit(1); });
