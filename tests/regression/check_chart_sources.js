// Exercise the real history page and source renderer with mocked sensor data.
const {chromium} = require('playwright');
const fs = require('fs');
const path = require('path');
(async () => {
    const root = path.resolve(__dirname, '../..');
    const template = fs.readFileSync(path.join(root, 'templates/environment_history.html'), 'utf8');
    const browser = await chromium.launch({executablePath: process.env.GROWSTAR_CHROMIUM || undefined,
        headless: true, args: ['--no-sandbox']});
    try {
        const page = await browser.newPage({viewport: {width: 390, height: 844}});
        const errors = [];
        page.on('pageerror', error => errors.push(String(error)));
        const markup = template.split('{% block page %}')[1].split('<script>')[0]
            .replace(/\{\{[\s\S]*?\}\}/g, '#');
        await page.setContent(`<style>${template.match(/<style>([\s\S]*?)<\/style>/)[1]}</style>${markup}`);
        await page.addStyleTag({path: path.join(root, 'static/css/chart-sources.css')});
        await page.evaluate(() => {
            const now = Date.now() / 1000;
            window.state = {snapshot_ts: now, last_loop_ts: now - 1,
                temp: 22.3, temp_source: 'Innenfühler', temp_ok: true, temp_age: 1,
                hum: 48, hum_source: 'Feuchtefühler', hum_ok: true, hum_age: 1,
                outside_temp: 15.9, outside_temp_source: {label: 'AeroLab', last_seen: now},
                outside_hum: 48.3, outside_hum_source: {label: 'Keller', last_seen: now},
                water_temp: 18.1, water_temp_source: {label: 'Wasserfühler', last_seen: now},
                light_ppfd: 200, light_ppfd_source: {label: 'Lichtsensor', last_seen: now}, vpd: 1.4};
            window.failSources = false;
            history.replaceState = () => {};
            window.Chart = class {
                constructor(canvas, config) { this.data = config.data; this.options = config.options; }
                update() {} destroy() {} setActiveElements() {}
            };
            window.fetch = async url => {
                if (url.endsWith('/state') && window.failSources) throw Error('offline');
                return {ok: true, json: async () => url.endsWith('/state') ? window.state :
                    url === '/api/tents' ? {tents: []} : [{ts: now, temp: 22.3, hum: 48, target: 22}]};
            };
        });
        await page.addScriptTag({path: path.join(root, 'static/js/chart-sources.js')});
        await page.addScriptTag({path: path.join(root, 'static/js/chart-theme.js')});
        const script = template.match(/<script>([\s\S]*?)<\/script>/)[1]
            .replace(/\{\{\s*tent_id\|tojson\s*\}\}/g, '"tent_1"')
            .replace(/\{\{\s*initial_metric\|tojson\s*\}\}/g, '"temp"');
        await page.addScriptTag({content: script});
        const sources = page.locator('#history-sources');
        await sources.getByText('Temperatur innen: Innenfühler', {exact: true}).waitFor();
        if ((await sources.textContent()).includes('Feuchtefühler')) throw Error('Nicht gewählte Quelle sichtbar');
        await page.evaluate(() => toggleSecondary());
        await sources.getByText('Feuchtigkeit innen: Feuchtefühler', {exact: true}).waitFor();
        await page.evaluate(() => selectMetric('vpd'));
        await sources.getByText('Temperatur innen: Innenfühler', {exact: true}).waitFor();
        await sources.getByText('Feuchtigkeit innen: Feuchtefühler', {exact: true}).waitFor();
        for (const [metric, label] of [['water_temp', 'Wasserfühler'], ['ppfd', 'Lichtsensor']]) {
            await page.evaluate(metric => selectMetric(metric), metric);
            await sources.getByText(new RegExp(label)).waitFor();
        }
        await page.evaluate(() => {
            selectedSeries.clear(); selectedSeries.add('outside_temp'); selectedSeries.add('outside_hum');
            selectMetric('compare');
        });
        await sources.getByText('Außentemperatur: AeroLab', {exact: true}).waitFor();
        await sources.getByText('Außenfeuchtigkeit: Keller', {exact: true}).waitFor();
        if ((await sources.textContent()).includes('Innenfühler')) throw Error('Abgewählte Innenquelle sichtbar');
        await page.evaluate(async () => {
            window.state.outside_temp_source.label = '<img src=x onerror=alert(1)> Ersatzfühler';
            window.state.sensor_fallbacks = {outside_temperature: true};
            await refreshSources();
        });
        if (!(await sources.textContent()).includes('Ersatzfühler · Fallback') || await sources.locator('img').count())
            throw Error('Aktive Ersatzquelle nicht sicher als Text dargestellt');
        await page.evaluate(async () => {
            window.state.outside_temp = null; window.state.outside_temp_source = null;
            await refreshSources();
        });
        await sources.getByText('Außentemperatur: keine aktuelle Quelle', {exact: true}).waitFor();
        await page.evaluate(async () => { window.failSources = true; await refreshSources(); });
        await sources.getByText('Messquellen zurzeit nicht verfügbar', {exact: true}).waitFor();
        if ((await sources.textContent()).includes('Keller')) throw Error('Fehlgeschlagener Abruf zeigt alte Quellen als aktuell');
        await page.evaluate(() => { window.failSources = false; selectMetric('live'); toggleLive(); });
        await page.locator('#live-sources').getByText('Außenfeuchtigkeit: Keller', {exact: true}).waitFor();
        await page.evaluate(() => stopLive());
        for (const width of [390, 1024]) {
            await page.setViewportSize({width, height: 844});
            if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth))
                throw Error(`Quellenhinweise laufen bei ${width}px über`);
        }
        // The separate VPD climate map uses the same source footer.
        const vpdTemplate = fs.readFileSync(path.join(root, 'templates/vpd_chart.html'), 'utf8');
        const vpdMarkup = vpdTemplate.split('{% block page %}')[1].split('<script>')[0]
            .replace(/\{\{[\s\S]*?\}\}/g, '#').replace(/\{%[\s\S]*?%\}/g, '');
        await page.setContent(`<style>${vpdTemplate.match(/<style>([\s\S]*?)<\/style>/)[1]}</style>${vpdMarkup}`);
        await page.addStyleTag({path: path.join(root, 'static/css/chart-sources.css')});
        await page.addScriptTag({content: vpdTemplate.match(/<script>([\s\S]*?)<\/script>/)[1]
            .replace(/\{\{\s*tent_id\|tojson\s*\}\}/g, '"tent_1"')});
        await page.locator('#vc-sources').getByText('Temperatur innen: Innenfühler', {exact: true}).waitFor();
        await page.locator('#vc-sources').getByText('Außenfeuchtigkeit: Keller', {exact: true}).waitFor();
        if (errors.length) throw Error(errors.join('\n'));
        console.log('✅ Diagrammquellen: Innen, Außen, Wasser, Licht, VPD, Vergleich, Live, Fallback, Ausfall und mobile Breite');
    } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exit(1); });
