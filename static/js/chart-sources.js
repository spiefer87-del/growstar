/* Current effective sensor sources. Historical samples do not record provenance. */
(() => {
    const sources = {
        temp: {label: 'Temperatur innen', field: 'temp', source: 'temp_source', sensor: 'temperature'},
        hum: {label: 'Feuchtigkeit innen', field: 'hum', source: 'hum_source', sensor: 'humidity'},
        water_temp: {label: 'Wassertemperatur', field: 'water_temp', source: 'water_temp_source', sensor: 'water_temperature'},
        outside_temp: {label: 'Außentemperatur', field: 'outside_temp', source: 'outside_temp_source', sensor: 'outside_temperature'},
        outside_hum: {label: 'Außenfeuchtigkeit', field: 'outside_hum', source: 'outside_hum_source', sensor: 'outside_humidity'},
        ppfd: {label: 'Licht', field: 'light_ppfd', source: 'light_ppfd_source', sensor: 'ppfd'},
    };
    function render(element, keys, state, status = 'Messquellen werden geladen …') {
        if (!element) return;
        // VPD is calculated from the two indoor measurements, not a separate sensor.
        const selected = [...new Set(keys.flatMap(key => key === 'vpd' ? ['temp', 'hum'] : [key]))]
            .filter(key => sources[key]);
        element.replaceChildren();
        element.hidden = !selected.length;
        if (!selected.length) return;
        const heading = document.createElement('span');
        heading.textContent = 'Aktuelle Messquellen';
        heading.title = 'Aktuell verwendete Sensoren; die Quelle älterer Messpunkte ist nicht gespeichert.';
        element.appendChild(heading);
        if (!state) {
            const message = document.createElement('span');
            message.textContent = status;
            element.appendChild(message);
            return;
        }
        for (const key of selected) {
            const item = sources[key], source = state[item.source];
            const health = state.sensor_health?.[item.sensor];
            if (health?.stale) {
                const row = document.createElement('span');
                row.textContent = `${item.label}: ${health.label || 'Sensor'} · ${health.detail || 'kein aktueller Messwert'}`;
                element.appendChild(row);
                continue;
            }
            const label = typeof source === 'string' ? source : source?.label;
            const value = state[item.field];
            const age = key === 'temp' ? state.temp_age : key === 'hum' ? state.hum_age : null;
            const stale = (key === 'temp' && state.temp_ok === false) ||
                (key === 'hum' && state.hum_ok === false) ||
                (age != null && Number(age) > 120) ||
                (source?.last_seen != null && Date.now() / 1000 - Number(source.last_seen) > 120);
            const valid = value !== null && value !== undefined && value !== '' &&
                Number.isFinite(Number(value)) && !stale;
            const text = label ? `${label}${valid ? '' : ' (kein aktueller Messwert)'}` : 'keine aktuelle Quelle';
            const row = document.createElement('span');
            row.textContent = `${item.label}: ${text}${label && valid && state.sensor_fallbacks?.[item.sensor] ? ' · Fallback' : ''}`;
            element.appendChild(row);
        }
        const timestamp = Number(state.snapshot_ts);
        if (Number.isFinite(timestamp) && timestamp > 0) {
            const time = document.createElement('span');
            time.textContent = `Stand ${new Date(timestamp * 1000).toLocaleTimeString('de-DE')}`;
            element.appendChild(time);
        }
    }
    window.GrowstarChartSources = {render};
})();
