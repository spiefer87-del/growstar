const {chromium}=require('playwright');
const fs=require('fs');
const path=require('path');
(async()=>{
 const root=path.resolve(__dirname,'../..');
 const read=name=>fs.readFileSync(path.join(root,'templates',name),'utf8');
 const dash=read('grow_control.html'),design=read('design.html'),history=read('environment_history.html');
 function fixture(source){
  const css=source.match(/<style>([\s\S]*?)<\/style>/)[1];
  const markup=source.split('{% block page %}')[1].split('<script>')[0].replace(/\{\{[\s\S]*?\}\}/g,'#').replace(/\{%[\s\S]*?%\}/g,'');
  return `<style>${css}</style>${markup}`;
 }
 const browser=await chromium.launch({executablePath:process.env.GROWSTAR_CHROMIUM||undefined,headless:true,args:['--no-sandbox']});
 try{
  const page=await browser.newPage({viewport:{width:390,height:844},locale:'de-DE'});
  const errors=[];page.on('pageerror',error=>errors.push(String(error)));
  await page.setContent(fixture(design));
  await page.evaluate(()=>{
   window.cfg={DASH_ENV:{temp:true,hum:true,vpd:true,profile:true,ph:false,ec:false,water_temp:false,light_level:false,future_tile:false},DASH_ENV_ORDER:{temp:1,hum:2,vpd:3,profile:4},DEVICE_LABELS:{aux2:'Sauerstoffsteine'}};
   window.fetch=async (url,options={})=>{
    if(options.method==='POST')window.saved=window.cfg=JSON.parse(options.body);
    return {ok:true,json:async()=>({config:window.cfg,success:true})};
   };
  });
  const script=design.match(/<script>([\s\S]*?)<\/script>/)[1].replace(/\{\{\s*tent_id\|tojson\s*\}\}/g,'"tent_1"').replace(/\{\{\s*tent_name\|tojson\s*\}\}/g,'"Zelt 1"').replace(/\{\{[\s\S]*?\}\}/g,'true');
  await page.addScriptTag({content:script});
  const outside=page.locator('#envList [data-key="outside_temp"]');
  await outside.waitFor();
  if(!await outside.locator('input').isChecked())throw Error('Neue Außentemperatur ist nicht standardmäßig sichtbar');
  while(await outside.evaluate(row=>Array.from(row.parentElement.children).indexOf(row)>0))await outside.locator('button').first().click();
  await page.locator('#envList [data-key="outside_hum"] label.toggle').click();
  await page.locator('#saveButton').click();
  await page.waitForFunction(()=>window.saved);
  const config=await page.evaluate(()=>window.saved);
  if(config.DASH_ENV_ORDER.outside_temp!==1 || config.DASH_ENV.outside_hum!==false || config.DASH_ENV.future_tile!==false)throw Error('Sichtbarkeit/Reihenfolge oder Bestand nicht erhalten');
  await page.setContent(fixture(dash));
  const declarations=dash.slice(dash.indexOf('    const AUX_DEVICES'),dash.indexOf('    function renderProfileSummary'));
  const rendering=dash.slice(dash.indexOf('    function collectCards()'),dash.indexOf('    function updateRuntimeMode'));
  const update=dash.slice(dash.indexOf('    function updateOutsideTiles'),dash.indexOf('    async function loadState'));
  await page.evaluate(cfg=>{window.fetch=async()=>({ok:true,json:async()=>({config:cfg})});},config);
  await page.addScriptTag({content:`const CONFIG_URL='/api/tents/tent_1/config';${declarations}${rendering}${update}collectCards();window.renderTest=renderDashboard;window.valuesTest=updateOutsideTiles;`});
  await page.evaluate(()=>window.renderTest());
  if(await page.locator('#env-grid > a').first().getAttribute('id')!=='outside-temp-link')throw Error('Gespeicherte Reihenfolge nicht angewendet');
  if(await page.locator('#outside-hum-card').count())throw Error('Ausgeblendete Außenfeuchte ist noch im Dashboard');
  if(await page.locator('.outside-summary').count())throw Error('Feste Außenleiste noch vorhanden');
  await page.evaluate(()=>window.valuesTest({outside_temp:15.9,outside_temp_source:{label:'Außensensor'}}));
  if(await page.locator('#outside-temp-value').textContent()!=='15.9')throw Error('Temperatur falsch');
  if(await page.locator('#outside-temp-card h2').textContent()!=='Temperatur' ||
     await page.locator('#outside-temp-card .sub').textContent()!=='Außentemperatur' ||
     (await page.locator('#outside-temp-card').textContent()).includes('Außensensor'))throw Error('Außentemperatur: Titel/Unterzeile oder Sensorname falsch');
  await page.evaluate(()=>window.valuesTest({outside_temp:null}));
  if(await page.locator('#outside-temp-value').textContent()!=='--')throw Error('Fehlender Wert wird als Null angezeigt');
  config.DASH_ENV.outside_hum=true;
  await page.evaluate(cfg=>{window.fetch=async()=>({ok:true,json:async()=>({config:cfg})});},config);
  await page.evaluate(()=>window.renderTest());
  await page.evaluate(()=>window.valuesTest({outside_temp:0,outside_hum:63.2,outside_hum_source:{label:'Feuchtesensor'}}));
  if(await page.locator('#outside-hum-value').textContent()!=='63.2' || await page.locator('#outside-temp-value').textContent()!=='0.0')throw Error('Außenfeuchte oder echte Nulltemperatur falsch');
  if(await page.locator('#outside-hum-card h2').textContent()!=='Feuchtigkeit' ||
     await page.locator('#outside-hum-card .sub').textContent()!=='Außenfeuchtigkeit' ||
     (await page.locator('#outside-hum-card').textContent()).includes('Feuchtesensor'))throw Error('Außenfeuchtigkeit: Titel/Unterzeile oder Sensorname falsch');
  if(!(await page.locator('#outside-hum-link').getAttribute('href')).includes('series=hum,outside_hum'))throw Error('Vergleichslink falsch');
  for(const width of [390,1024]){
   await page.setViewportSize({width,height:844});
   if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth))throw Error(`Überlauf bei ${width}px`);
  }
  // The comparison accepts only known series and overrides a saved selection.
  const selected=history.slice(history.indexOf('const selectedSeries='),history.indexOf('const byId='));
  const focus=await page.evaluate(code=>{
   const location={search:'?series=hum,outside_hum,unknown'};
   const INITIAL_METRIC='compare',TENT_ID='tent_1',COMPARE_SERIES={temp:{},water_temp:{},outside_temp:{},hum:{},outside_hum:{}};
   const localStorage={getItem:()=>JSON.stringify(['temp'])};
   return eval(code+';Array.from(selectedSeries)');
  },selected);
  if(focus.join(',')!=='hum,outside_hum')throw Error('Kurvenfokus falsch');
  if(errors.length)throw Error(errors.join('\n'));
  console.log('✅ Außenkacheln: Design speichern, Reihenfolge, Ein-/Ausblenden, Messwerte, Leerwerte, Vergleich und 390/1024 px geprüft');
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exit(1);});
