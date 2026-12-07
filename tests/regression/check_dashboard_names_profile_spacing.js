const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

(async () => {
    const root = path.resolve(__dirname, '../..');
    const source = file => process.argv.includes('--baseline')
        ? execFileSync('git', ['show', `HEAD:${file}`], {cwd: root, encoding: 'utf8'})
        : fs.readFileSync(path.join(root, file), 'utf8');
    const dashboard = source('templates/grow_control.html');
    const profile = source('templates/profiles.html');
    const browser = await chromium.launch({
        executablePath: process.env.GROWSTAR_CHROMIUM || undefined,
        headless: true, args: ['--no-sandbox']
    });
    try {
        const page = await browser.newPage({viewport: {width: 390, height: 844}});
        await page.setContent('<div id="env-grid"></div><div id="device-grid">' +
            ['aux1','aux2','aux3','aux4'].map(id => `<a><div id="${id}-card"><h2 id="${id}-title">Alter Name</h2></div></a>`).join('') + '</div>');
        const names = dashboard.slice(dashboard.indexOf('    const AUX_DEVICES'), dashboard.indexOf('    const safeText'));
        const rendering = dashboard.slice(dashboard.indexOf('    function collectCards()'), dashboard.indexOf('    function updateRuntimeMode'));
        await page.addScriptTag({content: `const CONFIG_URL='/config';\n${names}\n${rendering}\nwindow.renderTest=renderDashboard; collectCards();`});
        await page.evaluate(() => {
            window.config = {DEVICE_LABELS: {aux1:'Wasserpumpen', aux2:'Sauerstoffsteine', aux3:'Reserve'}, DASH_DEVICE:{aux1:true,aux2:true,aux3:false,aux4:false}};
            window.fetch = async () => ({ok:true,json:async()=>({config:window.config})});
        });
        await page.evaluate(() => window.renderTest());
        if (await page.locator('#aux2-title').textContent() !== '🔌 Sauerstoffsteine') throw Error('Gespeicherter Zusatzgerätename geht beim Sortieren verloren');
        await page.evaluate(() => {
            window.config={DEVICE_LABELS:{aux2:'Station 2',aux3:'<b>Nur Text</b>'}, DASH_DEVICE:{aux1:false,aux2:true,aux3:true,aux4:false},DASH_DEVICE_ORDER:{aux3:0,aux2:1}};
        });
        await page.evaluate(() => window.renderTest());
        if (await page.locator('#aux3-title').textContent() !== '🔌 <b>Nur Text</b>' || await page.locator('#aux3-title b').count()) throw Error('Ausgeblendeter Name oder Textsicherheit fehlerhaft');
        if (await page.locator('#aux2-title').textContent() !== '🔌 Station 2') throw Error('Andere Stationsnamen werden nicht übernommen');
        await page.evaluate(() => {window.config.DEVICE_LABELS={};});
        await page.evaluate(() => window.renderTest());
        if (await page.locator('#aux2-title').textContent() !== '🔌 Zusatzgerät 2') throw Error('Standardname wird nicht wiederhergestellt');

        const css = profile.match(/<style>([\s\S]*?)<\/style>/)[1];
        const markup = profile.split('{% block page %}')[1].split('<script')[0]
            .replace(/\{\{[\s\S]*?\}\}/g, '#').replace(/\{%[\s\S]*?%\}/g, '');
        await page.setContent(`<style>${css}</style>${markup}`);
        const accordions = profile.slice(profile.indexOf('function closeProfileAccordions'),profile.indexOf('function orderedProfileNames'));
        await page.addScriptTag({content: `const el=id=>document.getElementById(id);\n${accordions}\nsetupProfileAccordions();selectProfileSection('classic');`});
        for (const width of [390, 1024]) {
            await page.setViewportSize({width,height:844});
            const gap = await page.evaluate(() => {
                const sun=document.getElementById('profile-light-sun-card');
                const devices=document.getElementById('profile-device-editor').closest('[data-profile-accordion]');
                return {sameGrid: sun.parentElement === devices.parentElement && sun.parentElement.classList.contains('grid'),
                    actual: devices.getBoundingClientRect().top - sun.getBoundingClientRect().bottom,
                    expected:parseFloat(getComputedStyle(sun.parentElement).rowGap)};
            });
            if(!gap.sameGrid || Math.abs(gap.actual-gap.expected)>.5 || gap.expected<=0) throw Error(`Profilabstand bei ${width}px fehlerhaft: ${JSON.stringify(gap)}`);
        }
        console.log('✅ Zusatzgerätenamen einschließlich versteckter Kacheln und Stationswechsel; einheitlicher Profilabstand bei 390/1024 px');
    } finally {await browser.close();}
})().catch(error=>{console.error(error.message);process.exit(1);});
