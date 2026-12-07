(() => {
    const dialog = document.getElementById('climate-quick');
    if (!dialog?.showModal) return;
    const $ = suffix => document.getElementById(`climate-quick-${suffix}`);
    const fields = $('fields'), status = $('status'), save = $('save'), close = $('close');
    const inputs = [$('day'), $('night'), $('day-tol'), $('night-tol')];
    const buttons = [...fields.querySelectorAll('button[data-step-target]')];
    const format = new Intl.NumberFormat('de-DE', {maximumFractionDigits: 2});
    const modes = {
        temp: {label: 'Temperatur', unit: '°C', toleranceUnit: '°C', step: 0.1, keys: ['DAY_TEMP', 'NIGHT_TEMP'], bounds: ['MIN_TEMP', 'MAX_TEMP']},
        hum: {label: 'Luftfeuchtigkeit', unit: '%', toleranceUnit: 'Prozentpunkte', step: 1, keys: ['DAY_HUM', 'NIGHT_HUM'], bounds: ['MIN_HUM', 'MAX_HUM']},
    };
    let mode, keys, original, returnFocus, generation = 0, saving = false;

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

    function renderThresholds() {
        for (const [i, phase] of ['day', 'night'].entries()) {
            const target = inputs[i].valueAsNumber, tolerance = inputs[i + 2].valueAsNumber;
            const valid = Number.isFinite(target) && Number.isFinite(tolerance) && tolerance >= 0;
            const band = valid ? `${format.format(target - tolerance)} bis ${format.format(target + tolerance)} ${mode.unit}` : '–';
            $(`${phase}-band`).textContent = `${i === 0 ? 'Tag' : 'Nacht'}: ${band}`;
        }
        buttons.forEach(button => {
            const input = document.getElementById(button.dataset.stepTarget);
            const direction = Number(button.dataset.stepDirection);
            const value = input.valueAsNumber;
            button.disabled = saving || !original || (Number.isFinite(value) &&
                (direction < 0 ? value <= Number(input.min) : value >= Number(input.max)));
        });
    }

    fields.addEventListener('input', renderThresholds);
    buttons.forEach(button => button.addEventListener('click', () => {
        if (saving || !original) return;
        const input = document.getElementById(button.dataset.stepTarget);
        const current = Number.isFinite(input.valueAsNumber) ? input.valueAsNumber : Number(original.values[keys[inputs.indexOf(input)]]);
        const next = Number((current + Number(button.dataset.stepDirection) * mode.step).toFixed(10));
        input.value = Math.max(Number(input.min), Math.min(Number(input.max), next));
        renderThresholds();
    }));

    document.addEventListener('click', async event => {
        const link = event.target.closest('a[data-quick-setpoint]');
        const selected = modes[link?.dataset.quickSetpoint];
        if (!selected || event.defaultPrevented || event.button !== 0 ||
            event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || dialog.open) return;
        event.preventDefault();
        returnFocus = link;
        mode = selected;
        keys = [...mode.keys, ...mode.keys.map(key => `${key}_TOL`)];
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
            const [tolMin, tolMax] = data.tolerance_limits?.[link.dataset.quickSetpoint] || [];
            if (![min, max, tolMin, tolMax, ...keys.map(key => data.values[key])].every(value =>
                value !== null && value !== '' && Number.isFinite(Number(value))) || Number(min) >= Number(max) || Number(tolMin) >= Number(tolMax)) {
                throw new Error('Die Sollwerte oder Grenzen dieser Station fehlen.');
            }
            inputs.forEach((input, i) => {
                const isTolerance = i >= 2;
                const phase = i % 2 === 0 ? 'Tag' : 'Nacht';
                input.value = data.values[keys[i]];
                input.min = isTolerance ? tolMin : min;
                input.max = isTolerance ? tolMax : max;
                input.labels[0].textContent = isTolerance ? `${phase} · ± ${mode.unit}` : `${phase} · ${mode.unit}`;
                if (isTolerance) input.setAttribute('aria-label', `Regel-Toleranz ${phase} in ${mode.toleranceUnit}`);
            });
            original = data;
            renderThresholds();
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
        for (const [i, key] of keys.entries()) {
            const input = inputs[i], value = input.valueAsNumber;
            if (value === Number(original.values[key])) continue;
            if (!input.reportValidity() || !Number.isFinite(value)) return;
            values[key] = value;
            before[key] = original.values[key];
            const pair = keys[(i + 2) % inputs.length];
            before[pair] = original.values[pair];
        }
        if (!Object.keys(values).length) {
            message('Keine Änderungen vorhanden.');
            return;
        }
        saving = true;
        save.disabled = close.disabled = true;
        $('chart').hidden = true;
        inputs.forEach(input => { input.disabled = true; });
        renderThresholds();
        message('Einstellungen werden gespeichert …');
        try {
            await request({method: 'POST', headers: {
                'Content-Type': 'application/json',
                'X-CSRF-Token': document.querySelector('meta[name="csrf-token"]')?.content || '',
            }, body: JSON.stringify({values, before, profile: original.profile})});
            $('confirmation').textContent = `${mode.label}: Sollwerte und Toleranzen für diese Station gespeichert.`;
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
            renderThresholds();
        }
    });
})();
