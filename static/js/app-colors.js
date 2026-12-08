(() => {
    const form = document.getElementById('app-pref-form');
    if (!form) return;
    const background = form.elements.background;
    const fields = [...form.querySelectorAll('[data-color-field]')];
    const fieldsByName = new Map(fields.map(field => [field.dataset.colorField, field]));
    const colorText = field => field.querySelector('[data-color-text]');
    const colorPicker = field => field.querySelector('[data-color-picker]');
    const groups = [...form.querySelectorAll('[data-color-group]')].map(control => ({
        control,
        members: control.dataset.colorGroup.split(' ').map(name => fieldsByName.get(name)),
    }));
    const fonts = [...form.querySelectorAll('[data-font-role]')];
    const previews = new Map([...form.querySelectorAll('[data-preview-tile]')].map(tile => [
        tile.dataset.previewTile, {tile, text: tile.querySelector('span'), name: tile.querySelector('span').textContent},
    ]));
    const displayed = new Map();
    const hex = /^#[0-9a-f]{6}$/i;
    const baseColors = fields.filter(field => !field.dataset.colorScope);
    const backgroundField = baseColors.find(field => field.dataset.colorPreview === 'background');
    const saved = new Map(fields.map(field => [field, field.querySelector('[data-color-text]').value]));
    const savedFonts = new Map(fonts.map(select => [select, select.value]));
    const savedBackground = background.value;

    function syncPicker(field) {
        const picker = colorPicker(field);
        const color = colorText(field).value;
        picker.value = hex.test(color) ? color : picker.dataset.colorFallback;
    }

    function syncGroup(group) {
        const {control, members} = group;
        const colors = new Set(members.map(field => colorText(field).value.toLowerCase()));
        const text = colorText(control);
        group.mixed = colors.size > 1;
        text.value = group.mixed ? '' : colors.values().next().value;
        text.placeholder = group.mixed ? 'Unterschiedlich' : 'Standard';
        syncPicker(control);
    }

    function contrast(color) {
        const rgb = [1, 3, 5].map(start => parseInt(color.slice(start, start + 2), 16) / 255);
        const linear = rgb.map(v => v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
        return linear[0] * 0.2126 + linear[1] * 0.7152 + linear[2] * 0.0722 > 0.179 ? '#000000' : '#ffffff';
    }

    function render() {
        const roles = [];
        document.body.dataset.appBackground = background.value;
        for (const field of baseColors) {
            const role = field.dataset.colorPreview;
            const color = field.querySelector('[data-color-text]').value;
            const valid = hex.test(color);
            if (valid) roles.push(role);
            if (valid) {
                document.body.style.setProperty(`--app-${role}-color`, color);
                if (!role.endsWith('-text')) document.body.style.setProperty(`--app-${role}-ink`, contrast(color));
            } else {
                document.body.style.removeProperty(`--app-${role}-color`);
                document.body.style.removeProperty(`--app-${role}-ink`);
            }
        }
        for (const select of fonts) {
            const role = `${select.dataset.fontRole}-font`;
            const family = select.selectedOptions[0].dataset.fontFamily;
            if (family) {
                roles.push(role);
                document.body.style.setProperty(`--app-${role}`, family);
            } else {
                document.body.style.removeProperty(`--app-${role}`);
            }
        }
        document.body.dataset.appColors = roles.join(' ');
        for (const [role, preview] of previews) {
            const field = displayed.get(role);
            const color = field?.querySelector('[data-color-text]').value;
            if (hex.test(color || '')) {
                preview.tile.style.background = `var(--app-tile-shading), ${color}`;
                preview.tile.style.setProperty('--app-tile-ink', contrast(color));
            } else {
                preview.tile.style.removeProperty('background');
                preview.tile.style.removeProperty('--app-tile-ink');
            }
            preview.text.textContent = field?.dataset.colorScope || preview.name;
        }
    }
    for (const select of fonts) select.addEventListener('change', render);

    function activate(field) {
        const role = field.dataset.colorPreview;
        if (role === 'background') {
            if (hex.test(field.querySelector('[data-color-text]').value)) background.value = 'custom';
        } else if (field.dataset.colorScope) {
            displayed.set(role, field);
        } else {
            displayed.delete(role);
        }
        for (const group of groups) {
            if (group.members.includes(field)) syncGroup(group);
        }
        render();
    }

    for (const field of fields) {
        const picker = colorPicker(field);
        const text = colorText(field);
        picker.addEventListener('input', () => { text.value = picker.value; activate(field); });
        text.addEventListener('input', () => { syncPicker(field); activate(field); });
        field.querySelector('[data-color-reset]').addEventListener('click', () => {
            text.value = '';
            syncPicker(field);
            if (field === backgroundField) background.value = 'standard';
            activate(field);
        });
    }
    for (const group of groups) {
        const {control, members} = group;
        const picker = colorPicker(control);
        const text = colorText(control);
        const apply = color => {
            for (const member of members) {
                colorText(member).value = color;
                syncPicker(member);
            }
            syncGroup(group);
            render();
        };
        picker.addEventListener('input', () => apply(picker.value));
        text.addEventListener('input', () => {
            if (hex.test(text.value)) apply(text.value);
        });
        text.addEventListener('change', () => {
            if (!text.value && !group.mixed) apply('');
        });
        control.querySelector('[data-color-reset]').addEventListener('click', () => apply(''));
        syncGroup(group);
        control.hidden = false;
    }
    background.addEventListener('change', () => {
        if (background.value === 'custom') {
            const text = backgroundField.querySelector('[data-color-text]');
            if (!hex.test(text.value)) text.value = backgroundField.querySelector('[data-color-picker]').value;
        }
        render();
    });
    form.addEventListener('invalid', event => {
        // Make an invalid hex field reachable, even inside a closed section.
        for (let parent = event.target.parentElement; parent && parent !== form; parent = parent.parentElement) {
            if (parent.tagName === 'DETAILS') parent.open = true;
        }
    }, true);
    window.addEventListener('pageshow', event => {
        if (!event.persisted) return;
        background.value = savedBackground;
        for (const [select, value] of savedFonts) select.value = value;
        for (const [field, value] of saved) {
            field.querySelector('[data-color-text]').value = value;
            syncPicker(field);
        }
        groups.forEach(syncGroup);
        displayed.clear();
        render();
    });
    render();
})();
