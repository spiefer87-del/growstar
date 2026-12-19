// Exercise the comparison renderer without network, DOM framework, or hardware.
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const page = fs.readFileSync(path.join(__dirname, '../../templates/environment_history.html'), 'utf8');
const code = page.match(/<script>([\s\S]*?)<\/script>/g).at(-1)
    .replace(/^<script>|<\/script>$/g, '')
    .replace(/{{\s*tent_id\|tojson\s*}}/g, '"tent_2"')
    .replace(/{{\s*initial_metric\|tojson\s*}}/g, '"compare"');

const elements = new Map();
function node(tag = 'div') {
    return {
        tag, children: [], style: {}, classList: {toggle() {}, add() {}, remove() {}},
        append(...children) { this.children.push(...children); },
        appendChild(child) { this.children.push(child); return child; },
        replaceChildren(...children) { this.children = children; },
        remove() {}, removeAttribute() {}, setAttribute(name, value) { this[name] = value; }, addEventListener() {},
    };
}
const document = {
    getElementById(id) { if (!elements.has(id)) elements.set(id, node()); return elements.get(id); },
    querySelector() { return node(); }, querySelectorAll() { return []; },
    createElement: node, createTextNode: text => text, addEventListener() {}, hidden: false,
};
const calls = [];
class Chart {
    constructor(canvas, config) { this.canvas = canvas; this.config = config; this.data = config.data; this.options = config.options; calls.push(this); }
    destroy() { this.destroyed = true; }
    update() { this.updates = (this.updates || 0) + 1; }
    setActiveElements(items) { this.active = items; }
}
const series = ['temp', 'water_temp', 'outside_temp', 'hum', 'outside_hum', 'vpd', 'ppfd'];
const rows = [
    {ts: 1000, temp: 26, water_temp: null, outside_temp: 21, hum: 60, outside_hum: 50, vpd: 1.2, ppfd: 400},
    {ts: 1100, temp: 25.8, water_temp: 22, outside_temp: 20, hum: 62, outside_hum: 52, vpd: 1.1, ppfd: 390},
];
const intervals = new Map(), timeouts = new Map();
let nextInterval = 1, stateRequests = 0;
const historyRequests = [];
const now = Date.now() / 1000;
const themeValues = {
    '--app-settings-panel-color': '#f0ead6', '--app-settings-panel-ink': '#000000',
    '--app-button-color': '#f1ede4', '--app-chart-secondary-color': '#1c5a80',
    '--app-chart-target-color': '#685013',
};
const state = {snapshot_ts: now, last_loop_ts: now - 1, temp_ok: true, hum_ok: true,
    temp_age: 1, hum_age: 1, temp: 26.2, hum: 61, vpd: 1.15,
    water_temp: 22.1, water_temp_source: {last_seen: now - 1},
    outside_temp: 20.5, outside_temp_source: {last_seen: now - 1},
    outside_hum: 51, outside_hum_source: {last_seen: now - 1},
    light_ppfd: 420, light_ppfd_source: {last_seen: now - 1}};
const context = {
    document, Chart, console, Date, Set, Object, Number, String, JSON, TextDecoder, URLSearchParams,
    getComputedStyle: () => ({getPropertyValue: key => themeValues[key] || ''}),
    location: {search: ""},
    localStorage: {getItem: () => JSON.stringify(series), setItem() {}},
    fetch: async url => {if (url.endsWith('/state')) stateRequests++;if (url.includes('/history?')) historyRequests.push(url);
        return {ok: true, json: async () => url === '/api/tents'
            ? {tents: [{id: 'tent_2', name: 'Zelt 2'}]} : url.endsWith('/state') ? state : rows};},
    setInterval(callback) {const id = nextInterval++; intervals.set(id, callback); return id;},
    clearInterval(id) {intervals.delete(id);},
    setTimeout(callback, delay) {const id = nextInterval++; timeouts.set(id, {callback, delay}); return id;},
    clearTimeout(id) {timeouts.delete(id);},
    history: {replaceState() {}}, window: {location: {href: ''}, addEventListener() {}},
};
const sandbox = vm.createContext(context);
vm.runInContext(fs.readFileSync(path.join(__dirname, '../../static/js/chart-sources.js'), 'utf8'), sandbox);
context.GrowstarChartSources = context.window.GrowstarChartSources;
vm.runInContext(fs.readFileSync(path.join(__dirname, '../../static/js/chart-theme.js'), 'utf8'), sandbox);
context.GrowstarChartTheme = context.window.GrowstarChartTheme;
vm.runInContext(code, sandbox);
setImmediate(async () => {
    if (calls.length !== 1) throw new Error(`Erwartet genau ein Diagramm, erhalten: ${calls.length}`);
    const chart = calls[0];
    if (vm.runInContext('currentRange="1h"; xScale().time.unit', sandbox) !== 'minute')
        throw new Error('Das Stundenfenster verwendet keine Minuteneinteilung');
    vm.runInContext('currentRange="24h"', sandbox);
    if (chart.options.scales.x.ticks.color !== '#000000' || chart.options.scales.x.grid.color !== '#00000028' ||
        chart.data.datasets[0].borderColor === themeValues['--app-button-color'])
        throw new Error('Das helle Diagramm verwendet keine kontrastierenden Achsen und Kurven');
    vm.runInContext('metric="temp"; showSecondary=true', sandbox);
    const trend = vm.runInContext('dataSets([], [])', sandbox);
    if (trend[1].borderColor !== '#685013' || trend[1].borderDash.join(',') !== '7,6' ||
        trend[2].borderColor !== '#1c5a80' || !trend[2].borderDash.length)
        throw new Error('Eigene Sollwert- und Zusatzfarben oder die Linienmuster fehlen');
    vm.runInContext('metric="compare"; showSecondary=false', sandbox);
    const datasets = chart.config.data.datasets;
    if (datasets.length !== 7) throw new Error(`Erwartet sieben Kurven, erhalten: ${datasets.length}`);
    if (!datasets.slice(0, 3).every(item => item.yAxisID === 'y_temp'))
        throw new Error('Die drei Temperaturen teilen nicht dieselbe Achse');
    if (datasets[1].data[0].y !== null) throw new Error('Fehlender Wasserwert wurde aufgefüllt');
    if (chart.config.options.scales.y_vpd.display !== false ||
        chart.config.options.scales.y_temp.display !== true)
        throw new Error('Zusatzskalen verdrängen die Temperaturachse');
    if (elements.get('compare-views').children.filter(item => item.className === 'compare-canvas').length !== 1)
        throw new Error('Mehr als eine Zeichenfläche erzeugt');
    console.log('✅ Sieben Kurven auf genau einer großen Zeichenfläche, korrekte Achsen und Messlücken');
    const missingRows = vm.runInContext(
        'downsample([{temp:23,water_temp:19},{temp:null,water_temp:19},' +
        '{temp:24,water_temp:null},{temp:24,water_temp:20},{temp:25,water_temp:21}],2,["temp","water_temp"])',
        sandbox,
    );
    if (!missingRows.some(row => row.temp === null) || !missingRows.some(row => row.water_temp === null))
        throw new Error('Messlücken von Zelt und Tank gingen beim Reduzieren verloren');
    vm.runInContext(`
        const previousState = sourceState;
        sourceState = {temp:null, water_temp:null, sensor_health:{
            temperature:{configured:true, stale:true, label:"Pico Sensor 2", detail:"Keine frischen MQTT-Messpakete."},
            water_temperature:{configured:true, stale:true, label:"Pico Sensor 2", detail:"Lesefehler am Fühler."}
        }};
        metric="temp"; renderSources(); updateStats([{temp:23}]);
    `, sandbox);
    if (elements.get('current-value').textContent !== '--' ||
        !elements.get('history-sources').children.some(row => row.textContent?.includes('Keine frischen MQTT-Messpakete')))
        throw new Error('Veraltete Zelttemperatur wird noch als aktuell gezeigt oder die MQTT-Diagnose fehlt');
    vm.runInContext('metric="water_temp"; renderSources(); updateStats([{water_temp:18}])', sandbox);
    if (elements.get('current-value').textContent !== '--' ||
        !elements.get('history-sources').children.some(row => row.textContent?.includes('Lesefehler am Fühler')))
        throw new Error('Veraltete Tanktemperatur wird noch als aktuell gezeigt oder die Fühlerdiagnose fehlt');
    vm.runInContext('sourceState=previousState; metric="compare"; renderSources()', sandbox);
    console.log('✅ Tank- und Zeltdiagramme zeigen die Ursachen und erhalten Datenlücken');
    const bytes = Buffer.from(JSON.stringify(rows));
    const halfway = Math.floor(bytes.length / 2);
    let releaseSecond;
    let reads = 0;
    context.streamResponse = {ok: true, headers: {get: name => name === 'Content-Length' ? String(bytes.length) : null}, body: {getReader: () => ({
        read: () => ++reads === 1 ? Promise.resolve({done: false, value: bytes.subarray(0, halfway)})
            : reads === 2 ? new Promise(resolve => { releaseSecond = () => resolve({done: false, value: bytes.subarray(halfway)}); })
            : Promise.resolve({done: true}),
    })}};
    vm.runInContext('beginHistoryLoad(loadGeneration)', sandbox);
    const streamed = vm.runInContext('readHistory(streamResponse, loadGeneration)', sandbox);
    await new Promise(resolve => setImmediate(resolve));
    if (elements.get('history-loading').hidden !== false ||
        elements.get('loading-fill').style.width !== `${Math.floor(halfway / bytes.length * 100)}%`)
        throw new Error('Ladebalken zeigt den tatsächlichen Fortschritt des Datenstroms nicht an');
    releaseSecond();
    const decoded = await streamed;
    if (decoded.length !== rows.length || elements.get('loading-fill').style.width !== '100%')
        throw new Error('Datenstrom wurde nicht vollständig gelesen');
    vm.runInContext('finishHistoryLoad(loadGeneration)', sandbox);
    if (elements.get('history-loading').hidden !== true)
        throw new Error('Ladebalken bleibt nach dem Laden stehen');
    vm.runInContext('beginHistoryLoad(loadGeneration); updateHistoryProgress(400, 0, loadGeneration); finishHistoryLoad(loadGeneration - 1)', sandbox);
    if (elements.get('history-loading').hidden !== false ||
        elements.get('loading-detail').textContent !== 'Daten werden übertragen' ||
        elements.get('loading-fill').style.width !== '')
        throw new Error('Unbekannte Größe oder alter Abruf erzeugt eine falsche Prozentanzeige');
    vm.runInContext('finishHistoryLoad(loadGeneration)', sandbox);
    console.log('✅ Ladebalken zeigt echte übertragenen Bytes und schließt nach Abschluss');
    if (stateRequests !== 1 || vm.runInContext('liveRows.length || liveEnabled', sandbox))
        throw new Error('Quellenabfrage darf keine Live-Aufzeichnung starten');
    const sourceRequests = stateRequests;
    vm.runInContext('selectMetric("live")', sandbox);
    await new Promise(resolve => setImmediate(resolve));
    if (calls.length !== 1 || elements.get('history-card').hidden !== true ||
        elements.get('range-bar').hidden !== true || elements.get('live-controls').hidden !== false ||
        elements.get('compare-picker').hidden !== false || elements.get('compare-picker').open !== true ||
        stateRequests !== sourceRequests)
        throw new Error('Live-Reiter zeigt nur Live-Einstellungen ohne Historie und startet nicht selbstständig');
    const before = datasets[0].data.length;
    vm.runInContext('toggleLive()', sandbox);
    await new Promise(resolve => setImmediate(resolve));
    const live = calls[1];
    if (stateRequests !== sourceRequests + 1 || calls.length !== 2 || live === chart ||
        datasets[0].data.length !== before || live.data.datasets[1].data.at(-1).y !== 22.1 || !live.updates)
        throw new Error('Live-Polling muss auf einem eigenen Canvas zeichnen, ohne die Historie zu verändern');
    if (live.options.events.length !== 1 || live.options.events[0] !== 'click')
        throw new Error('Live-Werte dürfen beim Überfahren nicht automatisch erscheinen');
    live.options.onClick();
    const tooltipTimeout = [...timeouts.values()].at(-1);
    if (tooltipTimeout.delay !== 2000) throw new Error('Live-Wert muss nach zwei Sekunden verschwinden');
    tooltipTimeout.callback();
    if (!Array.isArray(live.active) || live.active.length !== 0)
        throw new Error('Live-Tooltip wurde nach zwei Sekunden nicht geschlossen');
    const liveMin = live.options.scales.x.min;
    vm.runInContext('setRange("30d")', sandbox);
    await new Promise(resolve => setImmediate(resolve));
    if (live.options.scales.x.min !== liveMin || calls.length !== 2)
        throw new Error('30 Tage dürfen im Live-Reiter weder Historie noch Live-Zeitachse verändern');
    const activeTick = [...intervals.values()].at(-1);
    vm.runInContext('toggleLive()', sandbox);
    await new Promise(resolve => setImmediate(resolve));
    activeTick();
    await new Promise(resolve => setImmediate(resolve));
    if (stateRequests !== sourceRequests + 1) throw new Error('Ausgeschaltete Live-Aufzeichnung fragt weiterhin Daten ab');
    console.log('✅ Eigener Live-Canvas bleibt unabhängig vom Zeitraum und stoppt die Abfrage wieder');
    const stale = vm.runInContext('liveSample({snapshot_ts: 2000, last_loop_ts: 1999, temp_ok: false, hum_ok: false, temp: 28, hum: 70, water_temp: 24, water_temp_source: {last_seen: 1800}})', sandbox);
    if (stale.temp !== null || stale.hum !== null || stale.water_temp !== null)
        throw new Error('Veraltete Werte wurden als frische Live-Punkte gezeichnet');
    vm.runInContext('toggleLive(); selectMetric("temp")', sandbox);
    await new Promise(resolve => setImmediate(resolve));
    const requestsBefore = stateRequests;
    [...intervals.values()].forEach(callback => callback());
    await new Promise(resolve => setImmediate(resolve));
    if (stateRequests !== requestsBefore + 1 || vm.runInContext('liveEnabled', sandbox))
        throw new Error('Historienaktualisierung muss nur Quellen abfragen, ohne Live fortzusetzen');
    console.log('✅ Veraltete Sensoren erzeugen Lücken und andere Reiter stoppen Live');
    vm.runInContext('openRangeDialog()', sandbox);
    const today = vm.runInContext('localDateInput(new Date())', sandbox);
    const yesterday = vm.runInContext('const d = new Date(); d.setDate(d.getDate()-1); localDateInput(d)', sandbox);
    elements.get('range-from').value = today;
    elements.get('range-to').value = yesterday;
    const countBefore = historyRequests.length;
    vm.runInContext('applyCustomRange({preventDefault(){}})', sandbox);
    if (historyRequests.length !== countBefore || !elements.get('range-error').textContent)
        throw new Error('Vertauschte Kalenderdaten dürfen keine Abfrage auslösen');
    elements.get('range-from').value = yesterday;
    elements.get('range-to').value = today;
    vm.runInContext('applyCustomRange({preventDefault(){}})', sandbox);
    await new Promise(resolve => setImmediate(resolve));
    if (!historyRequests.at(-1).includes('range=custom') || !historyRequests.at(-1).includes('&from=') ||
        !historyRequests.at(-1).includes('&to=') || !elements.get('chart-subtitle').textContent.includes('–'))
        throw new Error('Kalenderauswahl wurde nicht im Diagramm und in der API-Abfrage übernommen');
    vm.runInContext('selectMetric("compare")', sandbox);
    await new Promise(resolve => setImmediate(resolve));
    if (!historyRequests.at(-1).includes('range=custom') || !historyRequests.at(-1).includes('type=all'))
        throw new Error('Der Vergleich übernimmt den ausgewählten Kalenderzeitraum nicht');
    console.log('✅ Kalender prüft Daten und übernimmt denselben Zeitraum in Diagramm und Vergleich');
});
