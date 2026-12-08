(() => {
    function rgb(hex) {
        return [1, 3, 5].map(offset => parseInt(hex.slice(offset, offset + 2), 16));
    }

    function luminance(hex) {
        const channels = rgb(hex).map(channel => {
            const value = channel / 255;
            return value <= .04045 ? value / 12.92 : ((value + .055) / 1.055) ** 2.4;
        });
        return channels[0] * .2126 + channels[1] * .7152 + channels[2] * .0722;
    }

    function mix(color, ink, weight) {
        const end = rgb(ink);
        return '#' + rgb(color).map((value, index) =>
            Math.round(value + (end[index] - value) * weight).toString(16).padStart(2, '0')
        ).join('');
    }

    function read() {
        const style = getComputedStyle(document.body);
        const color = role => style.getPropertyValue(`--app-${role}-color`).trim();
        const ink = role => style.getPropertyValue(`--app-${role}-ink`).trim();
        const panel = color('settings-panel');
        const panelInk = ink('settings-panel') || '#ffffff';
        const panelLuminance = luminance(panel || '#1e293b');

        function fitLine(line) {
            for (const weight of [0, .2, .4, .6, .8, 1]) {
                const candidate = mix(line, panelInk, weight);
                const light = luminance(candidate);
                if ((Math.max(light, panelLuminance) + .05) / (Math.min(light, panelLuminance) + .05) >= 3) {
                    return candidate;
                }
            }
            return panelInk;
        }

        const foreground = color('system-text') || ink('settings-panel');
        return {
            line: color('chart-line') || (color('button') || panel ? fitLine(color('button') || '#22c55e') : '#22c55e'),
            secondary: color('chart-secondary') || (color('outside') || panel ? fitLine(color('outside') || '#38bdf8') : '#38bdf8'),
            target: color('chart-target') || (panel ? fitLine('#94a3b8') : '#94a3b8'),
            foreground,
            grid: foreground ? `${foreground}28` : undefined,
            canvas: color('settings-input') || panel,
            canvasInk: color('system-text') || ink('settings-input') || ink('settings-panel'),
            seriesColor: line => panel ? fitLine(line) : line,
        };
    }

    window.GrowstarChartTheme = {read};
})();
