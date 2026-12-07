/* Portable device drafts. No request in this editor changes the running station. */
window.GrowstarDeviceEditor = (() => {
    let host, changed = () => {}, options = [], current = {}, draft = {}, busy = false;
    const clone = value => JSON.parse(JSON.stringify(value));
    const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    const modes = {OFF:'Deaktiviert',ON:'Dauerbetrieb',TIME:'Zeitgesteuert',TIMER:'Zeitschaltuhr',INTERVAL:'Intervall',ENV:'Umgebung / Profil'};
    const blank = () => ({mode:'OFF', params:{}, env_config:{}});
    function select(path,label,value,choices){return `<label>${label}<select data-path="${path}">${Object.entries(choices).map(([v,l])=>`<option value="${v}" ${v===value?'selected':''}>${l}</option>`).join('')}</select></label>`;}
    function check(path,label,value){return `<label class="pd-check"><input type="checkbox" data-path="${path}" ${value?'checked':''}> ${label}</label>`;}
    function number(path,label,value,min,max,step=1){return `<label>${label}<input type="number" data-path="${path}" value="${esc(value)}" min="${min}" max="${max}" step="${step}" required></label>`;}
    const clock = value => `${String(Math.floor((value||0)/60)).padStart(2,'0')}:${String((value||0)%60).padStart(2,'0')}`;
    function time(path,label,value){return `<label>${label}<input type="time" data-path="${path}" data-clock value="${clock(value)}" required></label>`;}
    function state(entry,name,opt){
        const p=entry.params||{}, states=p.control_states||{};
        let raw=states[name]||{};
        const defaultOn=!['env_standby','interval_b','interval_b_night'].includes(name);
        const power=raw.power ?? defaultOn;
        const values=raw.controller || (defaultOn ? p.controller : {}) || {};
        return `<div class="pd-state">${check(`params.control_states.${name}.power`,'Ausgang einschalten',power)}<div class="pd-grid">${Object.entries(opt.schema||{}).map(([key,spec])=>number(`params.control_states.${name}.controller.${key}`,`${esc(spec.label)} (${esc(spec.unit)})`,values[key]??spec.min,spec.min,spec.max,spec.step)).join('')}</div></div>`;
    }
    function phaseFields(entry,opt){
        const p=entry.params||{}, e=entry.env_config||{};
        let html=select('mode','Betriebsart',entry.mode,modes);
        if(entry.mode==='TIME')html+=`<div class="pd-grid">${time('params.start_min','Von',p.start_min)}${time('params.end_min','Bis',p.end_min)}</div>`;
        if(entry.mode==='TIMER'){
            html+=`<p>Täglich wiederkehrende Einschaltfenster</p><div class="pd-windows">${(p.timer_windows||[]).map((w,i)=>`<div class="pd-window">${time(`params.timer_windows.${i}.start_min`,'Von',w.start_min)}${time(`params.timer_windows.${i}.end_min`,'Bis',w.end_min)}<button type="button" data-action="remove-window" data-index="${i}" aria-label="Zeitfenster entfernen">Entfernen</button></div>`).join('')}</div><button type="button" data-action="add-window">Zeitfenster hinzufügen</button>`;
        }
        if(entry.mode==='INTERVAL'){
            html+=`<div class="pd-grid">${number('params.interval_on','Phase A · Minuten',(p.interval_on??300)/60,1/60,10080,'any')}${number('params.interval_off','Phase B · Minuten',(p.interval_off??900)/60,1/60,10080,'any')}</div><h4>Phase A</h4>${state(entry,'interval_a',opt)}<h4>Phase B</h4>${state(entry,'interval_b',opt)}`;
            if(p.interval_night_enabled)html+='<p>Die kopierten Intervall-Nachtwerte bleiben erhalten. Bei einem eigenen Nachtprofil unten dessen Phase-A-/Phase-B-Werte einstellen.</p>';
        }else if(entry.mode!=='OFF')html+=state(entry,{ON:'on',TIME:'time',TIMER:'timer',ENV:'env'}[entry.mode],opt);
        if(entry.mode==='ENV' && !['light','heating'].includes(opt.id)){
            html+=`<div class="pd-grid">${check('env_config.use_temp','Temperatur auswerten',e.use_temp)}${check('env_config.use_hum','Feuchte auswerten',e.use_hum)}${select('env_config.logic','Verknüpfung',e.logic||'OR',{OR:'ODER',AND:'UND'})}${select('env_config.direction','Regeln bei',e.direction||'HIGH',{HIGH:'Zu hohem Wert',LOW:'Zu niedrigem Wert'})}</div>`;
            if(opt.id==='fan')html+=`${check('env_config.standby_enabled','Grundlüftung aktivieren',e.standby_enabled)}<h4>Grundlüftung</h4>${state(entry,'env_standby',opt)}`;
        }
        if(entry.mode==='ENV' && opt.id==='light')html+='<p>Das Profillicht folgt Tag Start und Nacht Start. Die Nachtphase ist bei dieser Betriebsart ausgeschaltet. Für eine andere Betriebsart nachts ein eigenes Nachtprofil aktivieren.</p>';
        if(entry.mode==='ENV' && opt.id==='heating')html+=check('params.predictive_heating','Vorausschauende Heizregelung',p.predictive_heating);
        return html;
    }
    function applyBusy(){if(host)host.querySelectorAll('input,select,button').forEach(el=>{el.disabled=busy;});}
    function render(){
        if(!host)return;
        const open = new Set([...host.querySelectorAll('details[open]')].map(e=>e.dataset.device));
        host.innerHTML=options.map(opt=>{
            const item=draft[opt.id], included=!!item;
            const shown=item||current[opt.id]||{day:blank(),night:null};
            return `<details data-device="${opt.id}" ${open.has(opt.id)?'open':''}><summary>${esc(opt.icon)} ${esc(opt.label)} <span>${included?'Im Profil':'Unverändert lassen'}</span></summary><div class="pd-body">${check('include','Gerät mit diesem Profil übernehmen',included)}${!opt.configured?'<p>Keine vollständige Hardwarezuordnung in dieser Station. Aktive Betriebsarten können hier erst nach Zuordnung aktiviert werden.</p>':''}<fieldset ${included?'':'disabled'}><section data-phase="day"><h3>☀️ Tag</h3>${phaseFields(shown.day,opt)}</section>${check('night-enabled','Eigene Nachtwerte verwenden',!!shown.night)}${shown.night?`<section data-phase="night"><h3>🌙 Nacht</h3>${phaseFields(shown.night,opt)}</section>`:'<p>Ohne eigene Nachtwerte gelten die Tagwerte auch nachts. Zeitgesteuerte Betriebsarten und das Profillicht beachten weiterhin ihre Zeitfenster.</p>'}</fieldset></div></details>`;
        }).join('');
        applyBusy();
    }
    function setPath(object,path,value){
        const parts=path.split('.');let cursor=object;
        parts.slice(0,-1).forEach((key,i)=>{if(cursor[key]===undefined)cursor[key]=/^\d+$/.test(parts[i+1])?[]:{};cursor=cursor[key];});cursor[parts.at(-1)]=value;
    }
    function edit(event){
        if(busy)return;
        const input=event.target, path=input.dataset.path;
        if(!path)return;
        const details=input.closest('details'), id=details.dataset.device;
        if(path==='include'){
            if(input.checked)draft[id]=clone(current[id]||{day:blank(),night:null});else delete draft[id];
            render();changed();return;
        }
        if(!draft[id])return;
        if(path==='night-enabled'){
            draft[id].night=input.checked?clone(draft[id].day):null;
            if(draft[id].night)draft[id].night.params.interval_night_enabled=false;
            render();changed();return;
        }
        const phase=input.closest('[data-phase]').dataset.phase;
        let value=input.type==='checkbox'?input.checked:input.value;
        if(input.type==='number')value=Number(value);
        if(input.hasAttribute('data-clock')){const [h,m]=value.split(':').map(Number);value=h*60+m;}
        if(path==='params.interval_on'||path==='params.interval_off')value=Math.round(value*60);
        setPath(draft[id][phase],path,value);
        if(path==='mode')render();
        changed();
    }
    return {
        init(element,onChange){host=element;changed=onChange;host.addEventListener('change',edit);host.addEventListener('input',event=>{if(event.target.type==='number'||event.target.type==='time')edit(event);});
            host.addEventListener('click',event=>{
                const button=event.target.closest('[data-action]');if(busy||!button)return;
                const id=button.closest('details').dataset.device,phase=button.closest('[data-phase]').dataset.phase;
                const params=draft[id][phase].params;
                params.timer_windows=params.timer_windows||[];
                if(button.dataset.action==='add-window' && params.timer_windows.length<12)params.timer_windows.push({start_min:1260,end_min:1263});
                if(button.dataset.action==='remove-window')params.timer_windows.splice(Number(button.dataset.index),1);
                render();changed();
            });
        },
        setBusy(value){busy=!!value;applyBusy();},
        configure(meta,snapshot){options=meta||[];current=clone(snapshot||{});render();},
        load(values){draft=clone(values||{});render();},
        collect(){
            const out=clone(draft);
            // Make every displayed default explicit; hidden modes keep their saved values.
            host.querySelectorAll('[data-phase] input[data-path], [data-phase] select[data-path]').forEach(input=>{
                const id=input.closest('details').dataset.device;if(!out[id])return;
                const phase=input.closest('[data-phase]').dataset.phase;
                if(input.type==='number'&&!input.checkValidity())throw new Error('Bitte die Gerätewerte prüfen.');
                let value=input.type==='checkbox'?input.checked:input.type==='number'?Number(input.value):input.value;
                if(input.hasAttribute('data-clock')){const [h,m]=input.value.split(':').map(Number);value=h*60+m;}
                if(input.dataset.path==='params.interval_on'||input.dataset.path==='params.interval_off')value=Math.round(value*60);
                setPath(out[id][phase],input.dataset.path,value);
            });
            for(const item of Object.values(out))if(item.night)item.night.params.interval_night_enabled=false;
            return out;
        }
    };
})();
