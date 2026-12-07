(() => {
    const dialog = document.getElementById('climate-quick');
    if (!dialog?.showModal) return;
    const $ = suffix => document.getElementById(`climate-quick-${suffix}`);
    const fields = $('fields'), status = $('status'), save = $('save'), close = $('close');
    const inputs = [$('day'), $('night')];
    const modes = {
        temp: {label: 'Temperatur', unit: '°C', keys: ['DAY_TEMP', 'NIGHT_TEMP'], bounds: ['MIN_TEMP', 'MAX_TEMP']},
        hum: {label: 'Luftfeuchtigkeit', unit: '%', keys: ['DAY_HUM', 'NIGHT_HUM'], bounds: ['MIN_HUM', 'MAX_HUM']},
    };
    let mode, original, returnFocus, generation = 0, saving = false;

    function message(text, error = false) {
        status.textContent = text;
        status.dataset.error = String(error);
    }

    async function request(options) {
        const response = await fetch(dialog.dataset.url, {cache: 'no-store', ...options});
        const data = await response.json().catch(() => ({}));
        if (!response.ok || !data.success) {
            const error = new Error(data.message || `Sollwerte nicht verfügbar (HTTP ${response.status}).`);
            error.status = response.status;
            throw error;
        }
        return data;
    }

    document.addEventListener('click', async event => {
        const link = event.target.closest('a[data-quick-setpoint]');
        const selected = modes[link?.dataset.quickSetpoint];
        if (!selected || event.defaultPrevented || event.button !== 0 ||
            event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || dialog.open) return;
        event.preventDefault();
        returnFocus = link;
        mode = selected;
        original = null;
        const requestGeneration = ++generation;
        save.disabled = true;
        fields.hidden = true;
        $('vpd').hidden = true;
        $('title').textContent = `${mode.label} einstellen`;
        $('chart').href = link.href;
        $('confirmation').textContent = '';
        message('Sollwerte werden geladen …');
        dialog.showModal();
        close.focus();
        try {
            const data = await request();
            if (!dialog.open || requestGeneration !== generation) return;
            const [min, max] = mode.bounds.map(key => data.limits[key]);
            if (![min, max, ...mode.keys.map(key => data.values[key])].every(value =>
                value !== null && value !== '' && Number.isFinite(Number(value))) || Number(min) >= Number(max)) {
                throw new Error('Die Sollwerte oder Grenzen dieser Station fehlen.');
            }
            inputs.forEach((input, i) => {
                input.value = data.values[mode.keys[i]];
                input.min = min;
                input.max = max;
                input.labels[0].textContent = `${i === 0 ? 'Tag' : 'Nacht'} · ${mode.unit}`;
            });
            original = data;
            fields.hidden = false;
            $('vpd').hidden = !data.vpd_auto;
            message('');
            save.disabled = false;
        } catch (error) {
            if (dialog.open && requestGeneration === generation) message(error.message, true);
        }
    });

    close.addEventListener('click', () => dialog.close());
    dialog.addEventListener('cancel', event => { if (saving) event.preventDefault(); });
    dialog.addEventListener('close', () => {
        if (!dialog.open) {
            generation++;
            returnFocus?.focus();
        }
    });

    $('form').addEventListener('submit', async event => {
        event.preventDefault();
        if (!original || saving) return;
        const values = {}, before = {};
        for (const [i, key] of mode.keys.entries()) {
            const input = inputs[i], value = input.valueAsNumber;
            if (value === Number(original.values[key])) continue;
            if (!input.reportValidity() || !Number.isFinite(value)) return;
            values[key] = value;
            before[key] = original.values[key];
        }
        if (!Object.keys(values).length) {
            message('Keine Änderungen vorhanden.');
            return;
        }
        saving = true;
        save.disabled = close.disabled = true;
        $('chart').hidden = true;
        inputs.forEach(input => { input.disabled = true; });
        message('Sollwerte werden gespeichert …');
        try {
            await request({method: 'POST', headers: {
                'Content-Type': 'application/json',
                'X-CSRF-Token': document.querySelector('meta[name="csrf-token"]')?.content || '',
            }, body: JSON.stringify({values, before, profile: original.profile})});
            $('confirmation').textContent = `${mode.label}: Sollwerte für diese Station gespeichert.`;
            dialog.close();
        } catch (error) {
            if (error.status === 409) original = null;
            message(error.message, true);
        } finally {
            saving = false;
            close.disabled = false;
            save.disabled = !original;
            $('chart').hidden = false;
            inputs.forEach(input => { input.disabled = false; });
        }
    });
})();
