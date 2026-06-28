class MidnightControlHubCard extends HTMLElement {
  setConfig(config) {
    this.config = config || {};
    this.view = this.config.view || 'home';
    if (!this.shadowRoot) this.attachShadow({mode:'open'});
    this._busy = this._busy || new Set();
    this._toast = this._toast || null;
    this._audioCtx = this._audioCtx || null;
    this._stream = this._stream || {query:'', status:'idle', options:[], page:null, title:null, error:'', intent_id:null, selected:null};
  }
  set hass(hass) { this._hass = hass; this.render(); }
  get hass() { return this._hass; }
  static getStubConfig() { return { view: 'home' }; }
  getCardSize() { return 8; }
  st(id){ return this._hass && this._hass.states ? this._hass.states[id] : undefined; }
  val(id, fallback='—'){ const s=this.st(id); return s ? s.state : fallback; }
  attr(id,k,fallback=''){ const s=this.st(id); return s && s.attributes && s.attributes[k] != null ? s.attributes[k] : fallback; }
  name(id,fallback){ return this.attr(id,'friendly_name',fallback || id); }
  unit(id){ return this.attr(id,'unit_of_measurement',''); }
  isOn(id){ const v=this.val(id,'off'); return ['on','playing','heat','cool','auto','fan_only','dry'].includes(v); }
  call(domain, service, data={}, target){ if(!this._hass) return Promise.reject(new Error('Home Assistant unavailable')); return this._hass.callService(domain, service, data, target); }
  toggle(id){ const domain=id.split('.')[0]; return this.call(domain, 'toggle', {}, {entity_id:id}); }
  turn(id,on){ const domain=id.split('.')[0]; return this.call(domain, on?'turn_on':'turn_off', {}, {entity_id:id}); }
  remote(cmd){ return this.call('remote','send_command',{command:cmd},{entity_id:'remote.apple_tv_box'}); }
  powerWake(){ return this.call('script','turn_on',{}, {entity_id:'script.apple_tv_power_or_wake'}); }
  media(service){ return this.call('media_player',service,{}, {entity_id:'media_player.apple_tv_box'}); }
  source(src){ return this.call('media_player','select_source',{source:src},{entity_id:'media_player.apple_tv_box'}); }
  hermesBase(){
    if (this.config && this.config.hermes_api_base) return this.config.hermes_api_base;
    const stored = localStorage.getItem('midnightHermesApiBase');
    if (stored) return stored;
    try { if (import.meta && import.meta.url) return new URL(import.meta.url).origin; } catch(e) {}
    return window.location.origin;
  }
  escapeHtml(v){ return String(v==null?'':v).replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',"'":'&#39;'}[c]||c)); }
  streamOptionLabel(o){ const provider=o.provider || o.provider_name || 'Provider'; const flag=o.flag || ''; const cc=o.country_code || o.country || ''; return `${provider} — ${flag} ${cc}`.trim(); }
  async streamingSearch(start=0){
    const q=(this._stream && this._stream.query || '').trim();
    if(!q){ this._stream={...this._stream,status:'error',error:'Type a movie or show first'}; this.render(); return; }
    this._stream={...this._stream,status:'loading',error:'', selected:null}; this.render();
    try{
      const res=await fetch(`${this.hermesBase().replace(/\/$/,'')}/api/streaming/search`, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({query:q,start:start,limit:5})});
      const data=await res.json().catch(()=>({success:false,error:{message:'Invalid JSON from Hermes'}}));
      if(!res.ok || data.success===false) throw new Error((data.error&&data.error.message)||data.message||`Hermes ${res.status}`);
      this._stream={query:q,status:'ready',options:data.options||[],page:data.page||{},title:data.title||null,error:'',intent_id:data.intent_id||null,selected:null};
    }catch(e){
      this._stream={...this._stream,status:'error',error:e && e.message ? e.message : String(e), options:[]};
    }
    this.render();
  }
  async streamingPrepare(optionId){
    if(!optionId || !this._stream.intent_id) return;
    this._stream={...this._stream,status:'preparing',selected:optionId,error:''}; this.render();
    try{
      const res=await fetch(`${this.hermesBase().replace(/\/$/,'')}/api/watch/prepare`, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({intent_id:this._stream.intent_id, option_id:optionId, dry_run:true})});
      const data=await res.json().catch(()=>({success:false,error:{message:'Invalid JSON from Hermes'}}));
      if(!res.ok || data.success===false) throw new Error((data.error&&data.error.message)||data.message||`Hermes ${res.status}`);
      const opt=(data.selection&&data.selection.option)||{};
      this._stream={...this._stream,status:'ready',selected:optionId,error:`Dry run: ${this.streamOptionLabel(opt)}. VPN/app actions not executed.`};
    }catch(e){
      this._stream={...this._stream,status:'error',error:e && e.message ? e.message : String(e)};
    }
    this.render();
  }
  streamingSearchCard(){
    const s=this._stream || {query:'',status:'idle',options:[]};
    const title=s.title ? `${this.escapeHtml(s.title.name||s.title.title||'Matched title')}${s.title.year?` <small>${this.escapeHtml(s.title.year)}</small>`:''}` : 'Find where to watch';
    const rows=(s.options||[]).map((o,i)=>`<button class="stream-row ha-action" data-stream-option="${this.escapeHtml(o.option_id||'')}"><span><b>${this.escapeHtml(o.provider||o.provider_name||'Provider')}</b><small>${this.escapeHtml(o.flag||'')} ${this.escapeHtml(o.country_code||o.country||'')}</small></span><em>${s.selected===(o.option_id||'')?'Selected':'Dry run'}</em></button>`).join('');
    const more=s.page && s.page.has_more ? `<button class="stream-more ha-action" data-stream-more="${Number(s.page.next_start||0)}">More</button>` : '';
    const msg=s.status==='loading'?'Searching Hermes…':s.status==='preparing'?'Preparing dry run…':s.error?this.escapeHtml(s.error):(rows?'':'Search results will appear here.');
    return `<section class="stream-card"><div class="stream-head"><div><small>Streaming search</small><b>${title}</b></div><span>Hermes</span></div><div class="stream-form"><input class="stream-input" type="search" placeholder="Movie or show…" value="${this.escapeHtml(s.query||'')}"/><button class="stream-submit ha-action">Search</button></div>${msg?`<p class="stream-msg ${s.status==='error'?'bad':''}">${msg}</p>`:''}<div class="stream-results">${rows}</div>${more}<p class="stream-note">Shows provider + country only. Watch actions are dry-run until VPN/app control is approved.</p></section>`;
  }
  climateTemp(delta){ const e='climate.ac_lounge'; const cur=Number(this.attr(e,'temperature',24)); return this.call('climate','set_temperature',{temperature: Math.round((cur+delta)*2)/2},{entity_id:e}); }
  hvac(mode){ return this.call('climate','set_hvac_mode',{hvac_mode:mode},{entity_id:'climate.ac_lounge'}); }
  soundEnabled(){ return localStorage.getItem('midnightTapSound') === 'on'; }
  setSoundEnabled(on){ localStorage.setItem('midnightTapSound', on ? 'on' : 'off'); this._toast={kind:on?'ok':'muted', text:on?'Tap sound on':'Tap sound off'}; this.render(); }
  playTap(){
    if(!this.soundEnabled()) return;
    try{
      const AC=window.AudioContext||window.webkitAudioContext; if(!AC) return;
      const ctx=this._audioCtx || (this._audioCtx=new AC()); if(ctx.state==='suspended') ctx.resume();
      const osc=ctx.createOscillator(), gain=ctx.createGain();
      osc.type='sine'; osc.frequency.setValueAtTime(660,ctx.currentTime); osc.frequency.exponentialRampToValueAtTime(420,ctx.currentTime+0.035);
      gain.gain.setValueAtTime(0.0001,ctx.currentTime); gain.gain.exponentialRampToValueAtTime(0.022,ctx.currentTime+0.006); gain.gain.exponentialRampToValueAtTime(0.0001,ctx.currentTime+0.055);
      osc.connect(gain); gain.connect(ctx.destination); osc.start(); osc.stop(ctx.currentTime+0.06);
    }catch(e){}
  }
  async action(el, fn, label='Done'){
    if(!el || el.classList.contains('busy')) return;
    this.playTap(); el.classList.add('pressed','busy'); el.setAttribute('aria-busy','true');
    try{ await fn(); el.classList.remove('pressed'); el.classList.add('ok'); this._toast={kind:'ok',text:label}; setTimeout(()=>{ if(el.isConnected) el.classList.remove('ok'); },650); }
    catch(e){ el.classList.remove('pressed'); el.classList.add('fail'); this._toast={kind:'fail',text:'Command failed'}; setTimeout(()=>{ if(el.isConnected) el.classList.remove('fail'); },950); console.warn('Midnight action failed', e); }
    finally{ el.classList.remove('busy'); el.removeAttribute('aria-busy'); this.render(); }
  }
  nav(path){ history.pushState(null,'',path); window.dispatchEvent(new CustomEvent('location-changed')); }
  fmtNum(id, digits=1){ const v=Number(this.val(id)); if(Number.isFinite(v)) return v.toFixed(digits); return this.val(id); }
  stateLabel(id){ const v=this.val(id,'unknown'); if(v==='on') return 'On'; if(v==='off') return 'Off'; if(v==='idle') return 'Idle'; if(v==='playing') return 'Playing'; if(v==='paused') return 'Paused'; if(v==='unavailable') return 'Unavailable'; return v; }
  chip(label, value, tone='blue'){ return `<div class="chip ${tone}"><span>${label}</span><b>${value}</b></div>`; }
  tile(id, icon, label, sub='', tone='blue', action='toggle'){
    const on=this.isOn(id); const state=this.stateLabel(id); const cls=on?'on':''; const subline=sub || state;
    return `<button class="tile ha-action ${cls} tone-${tone}" data-action="${action}" data-entity="${id}"><span class="ico">${icon}</span><span class="meta"><b>${label}</b><small>${subline}</small></span><span class="pill">${state}</span></button>`;
  }
  section(title, icon, body, extra=''){ return `<section class="section ${extra}"><div class="heading"><span>${icon}</span><b>${title}</b></div>${body}</section>`; }
  header(){
    const d=new Date(); const hour=d.getHours(); const greet=hour<12?'Good morning':hour<18?'Good afternoon':'Good evening';
    const wan=this.val('binary_sensor.rt_ax59u_16f0_wan_status')==='on'?'WAN online':'WAN issue';
    const tv=this.stateLabel('media_player.apple_tv_box'); const ac=this.attr('climate.ac_lounge','current_temperature','—');
    const active=this.view;
    const dashboardPath=(this.config && this.config.dashboard_path) || '/control-hub';
    const tab=(v,label,icon)=>`<button class="tab ha-action ${active===v?'active':''}" data-nav="${dashboardPath}/${v}">${icon}<span>${label}</span></button>`;
    const compact=active==='remote';
    return `<div class="backdrop"></div><div class="appbar"><div class="tabs">${tab('home','Home','⌂')}${tab('lights','Lights','◐')}${tab('map','Map','⌖')}${tab('remote','Remote','⌁')}</div></div><header class="vheader ${compact?'compact':''}">${compact?'':`<h1>${greet}, Aryeh</h1><p>${d.toLocaleDateString(undefined,{weekday:'long',day:'numeric',month:'long'})} · Midnight Control Hub</p>`}<div class="chips">${this.chip('Network',wan,wan.includes('online')?'green':'red')}${this.chip('AC',`${ac}° now`,'orange')}${this.chip('Apple TV',tv,'blue')}</div></header>`;
  }
  homeView(){
    const acState=this.val('climate.ac_lounge'); const cur=this.attr('climate.ac_lounge','current_temperature','—'); const target=this.attr('climate.ac_lounge','temperature','—');
    const download=this.fmtNum('sensor.rt_ax59u_16f0_download_speed',1); const upload=this.fmtNum('sensor.rt_ax59u_16f0_upload_speed',1);
    const p0=this.fmtNum('sensor.shellyplus2pm_a0dd6c4ea244_output_0_power',0); const p1=this.fmtNum('sensor.shellyplus2pm_a0dd6c4ea244_output_1_power',0);
    return `${this.header()}<main class="view home-grid">
      ${this.section('Everyday controls','✦',`<div class="grid2">${this.tile('switch.all_lights','💡','All lights','Whole-home helper','amber')}${this.tile('switch.kitchen_lights','🍳','Kitchen lights','Shelly relay group','amber')}${this.tile('switch.ac_lounge_panel_light','▣','AC panel light','','teal')}${this.tile('media_player.apple_tv_box','','Apple TV',this.stateLabel('media_player.apple_tv_box'),'blue','navremote')}</div>`)}
      ${this.section('Climate','☽',`<div class="climate-card"><div><small>AC Lounge</small><strong>${cur}<sup>°</sup></strong><em>${acState} · target ${target}°</em></div><div class="tempctl"><button class="ha-action" data-climate="-1">−</button><button class="ha-action" data-climate="1">+</button></div></div><div class="modes"><button class="ha-action" data-hvac="cool">Cool</button><button class="ha-action" data-hvac="heat">Heat</button><button class="ha-action" data-hvac="dry">Dry</button><button class="ha-action" data-hvac="fan_only">Fan</button><button class="ha-action" data-hvac="off">Off</button></div><div class="minirow">${this.tile('switch.ac_lounge_quiet_mode','◌','Quiet mode','','purple')}${this.tile('switch.ac_lounge_fresh_air','↻','Fresh air','','teal')}</div>`)}
      ${this.section('House signal','⌁',`<div class="stats"><div><b>${download}</b><small>Download ${this.unit('sensor.rt_ax59u_16f0_download_speed')}</small></div><div><b>${upload}</b><small>Upload ${this.unit('sensor.rt_ax59u_16f0_upload_speed')}</small></div><div><b>${p0}W</b><small>Kitchen output 0</small></div><div><b>${p1}W</b><small>Kitchen output 1</small></div></div>`)}
      ${this.section('Now playing','▰',this.nowPlayingCompact())}
    </main>`;
  }
  lightsView(){
    return `${this.header()}<main class="view"><div class="hero"><h2>Lights</h2><p>Real switch-domain light circuits. No light.* assumptions.</p></div>
      ${this.section('Groups','✦',`<div class="grid2">${this.tile('switch.all_lights','💡','all.lights','Kitchen + AC panel helper','amber')}${this.tile('switch.kitchen_lights','🍳','kitchen.lights','Two Shelly outputs','amber')}</div>`)}
      ${this.section('Kitchen relays','▥',`<div class="grid2">${this.tile('switch.shellyplus2pm_a0dd6c4ea244_output_0','①','Output 0',`${this.fmtNum('sensor.shellyplus2pm_a0dd6c4ea244_output_0_power',0)}W`,'amber')}${this.tile('switch.shellyplus2pm_a0dd6c4ea244_output_1','②','Output 1',`${this.fmtNum('sensor.shellyplus2pm_a0dd6c4ea244_output_1_power',0)}W`,'amber')}</div>`)}
      ${this.section('Lounge / AC lighting','☽',`<div class="grid2">${this.tile('switch.ac_lounge_panel_light','▣','AC panel light','Display/panel illumination','teal')}${this.tile('switch.ac_lounge_xtra_fan','≈','Xtra fan','AC auxiliary fan switch','blue')}</div>`)}
    </main>`;
  }
  mapView(){
    const person=this.st('person.aryeh'); const loc=person ? person.state : 'unknown'; const home=this.name('zone.home','Home');
    return `${this.header()}<main class="view"><div class="map-surface"><div class="orbit"><span class="home-dot">⌂</span><span class="person-dot">●</span></div><h2>${home}</h2><p>A compact presence surface, using live HA person/zone entities without a noisy stock map dump.</p><div class="chips">${this.chip('Aryeh',loc,loc==='home'?'green':'blue')}${this.chip('Zone',this.val('zone.home','configured'),'blue')}</div></div>${this.section('Map entities','⌖',`<div class="stats"><div><b>${loc}</b><small>person.aryeh</small></div><div><b>${home}</b><small>zone.home</small></div></div>`)}</main>`;
  }
  nowPlayingCompact(){
    const e='media_player.apple_tv_box'; const app=this.attr(e,'app_name','Apple TV'); const title=this.attr(e,'media_title','Nothing playing'); const state=this.stateLabel(e); const pic=this.attr(e,'entity_picture','');
    return `<div class="now"><div class="art" style="${pic?`background-image:url(${pic})`:''}">${pic?'':''}</div><div><small>${state} · ${app || 'Apple TV'}</small><b>${title || 'No title exposed'}</b><em>${this.attr(e,'media_artist','')}</em></div></div>`;
  }
  remoteButton(cmd,label,icon,cls=''){ const attr=cmd==='power_wake'?'data-power-wake="1"':`data-remote="${cmd}"`; return `<button class="rbtn ha-action ${cls}" ${attr}><span>${icon}</span><small>${label}</small></button>`; }
  remoteView(){
    const sources=this.attr('media_player.apple_tv_box','source_list',[]); const sourceList=Array.isArray(sources)?sources:[]; const hasSources=sourceList.length>0;
    const apps=['TV','Netflix','YouTube','Prime Video','Disney+','Max'];
    const appBtns=apps.map(a=>`<button class="appbtn ha-action ${hasSources && !sourceList.includes(a)?'dim':''}" data-source="${a}">${a}</button>`).join('');
    return `${this.header()}<main class="remote-view">
      <section class="remote-shell"><div class="remote-top compact-title"><div><b>Apple TV</b><span>${this.stateLabel('media_player.apple_tv_box')} · ${this.attr('media_player.apple_tv_box','app_name','source list unavailable')}</span></div><button class="sound-toggle ha-action" data-sound-toggle="1" aria-pressed="${this.soundEnabled()?'true':'false'}">${this.soundEnabled()?'Sound on':'Sound off'}</button></div>${this._toast?`<div class="toast ${this._toast.kind}">${this._toast.text}</div>`:''}${this.nowPlayingCompact()}
      <div class="remote-grid">${this.remoteButton('power_wake','Power/Wake','⏻','power')}${this.remoteButton('menu','Back','‹')}${this.remoteButton('home','Home','⌂')}${this.remoteButton('top_menu','TV','')}</div>
      <div class="pad"><button data-remote="up" class="up ha-action">⌃</button><button data-remote="left" class="left ha-action">‹</button><button data-remote="select" class="select ha-action">Select</button><button data-remote="right" class="right ha-action">›</button><button data-remote="down" class="down ha-action">⌄</button></div>
      <div class="remote-grid transport">${this.remoteButton('volume_down','Vol −','−')}${this.remoteButton('play_pause','Play','▶︎')}${this.remoteButton('volume_up','Vol +','+')}</div>
      ${this.streamingSearchCard()}
      <div class="apps">${appBtns}</div><p class="limit">${hasSources?'App launch uses media_player.select_source with live source names where available.':'Apple TV source_list is not exposed while idle/off; app buttons are best-effort until HA exposes sources.'}</p>
      </section>
    </main>`;
  }
  styles(){ return `<style>
    :host{display:block;margin:-56px -16px -16px;background:#07090f;color:#e9ecf4;min-height:calc(100vh + 16px);font-family:Roboto,-apple-system,BlinkMacSystemFont,"SF Pro Text",system-ui,sans-serif;color-scheme:dark;--card:#10131d;--raised:#1a1f2e;--hair:rgba(160,178,230,.07);--dim:#8d94a5;--blue:#42a5f5;--amber:#ffc107;--green:#66bb6a;--red:#ef5350;--orange:#ffa726;--teal:#26a69a;--purple:#ab47bc}ha-card{background:transparent!important;box-shadow:none!important;border:0!important}.backdrop{position:fixed;inset:0;z-index:-1;background:#07090f radial-gradient(ellipse 120% 420px at 50% -90px,#131b38 0%,rgba(10,14,27,.6) 55%,rgba(7,9,15,0) 75%) no-repeat}.appbar{position:sticky;top:0;z-index:2;background:rgba(7,9,15,.88);backdrop-filter:blur(16px);border-bottom:1px solid rgba(160,178,230,.06)}.tabs{display:flex;justify-content:center;gap:4px;padding:6px 8px 0;overflow:auto}.tab{border:0;background:transparent;color:var(--dim);font-weight:700;padding:8px 13px 9px;border-bottom:3px solid transparent;display:flex;gap:6px;align-items:center}.tab.active{color:#e9ecf4;border-bottom-color:#03a9f4}.vheader{text-align:center;padding:28px 14px 8px}.vheader.compact{padding:7px 8px 4px}.vheader.compact .chips{margin-top:0;flex-wrap:nowrap;overflow-x:auto;justify-content:flex-start;padding:0 2px}.vheader.compact .chip{padding:5px 9px;font-size:.68rem;white-space:nowrap}.vheader h1{font-size:1.48rem;font-weight:550;letter-spacing:.2px;margin:0}.vheader p{margin:5px 0 0;color:var(--dim);font-size:.86rem}.chips{display:flex;gap:8px;justify-content:center;flex-wrap:wrap;margin-top:10px}.chip{display:flex;gap:8px;align-items:center;padding:7px 12px;border-radius:999px;background:#10131d;border:1px solid var(--hair);font-size:.74rem}.chip span{color:var(--dim)}.chip b{font-size:.78rem}.chip.green b{color:var(--green)}.chip.red b{color:var(--red)}.chip.orange b{color:var(--orange)}.chip.blue b{color:var(--blue)}.view{max-width:1080px;margin:0 auto;padding:8px 12px 92px;display:grid;grid-template-columns:repeat(auto-fit,minmax(310px,1fr));gap:10px 16px;align-items:start}.home-grid{grid-template-columns:repeat(auto-fit,minmax(310px,1fr))}.section{display:flex;flex-direction:column;gap:8px;padding:8px 4px;border-radius:18px}.heading{display:flex;align-items:center;gap:8px;font-size:.98rem;font-weight:650;padding:10px 8px 2px}.grid2{display:grid;grid-template-columns:1fr 1fr;gap:8px}.minirow{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:8px}.tile{min-height:72px;background:var(--card);border:1px solid transparent;border-radius:14px;color:#e9ecf4;padding:12px;display:flex;align-items:center;text-align:left;gap:11px;cursor:pointer;box-shadow:inset 0 1px 0 rgba(255,255,255,.045),0 1px 2px rgba(0,0,0,.5),0 12px 28px -14px rgba(0,0,0,.65)}.tile:active{transform:scale(.985)}.tile .ico{width:40px;height:40px;border-radius:50%;display:grid;place-items:center;background:rgba(255,255,255,.08);font-size:1.08rem;flex:0 0 auto}.tile .meta{min-width:0;flex:1}.tile .meta b{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:.86rem}.tile .meta small{display:block;color:var(--dim);font-size:.73rem;margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.pill{font-size:.68rem;color:var(--dim);padding:4px 7px;border-radius:99px;background:rgba(255,255,255,.05)}.tile.on{border-color:rgba(255,255,255,.075)}.tile.on.tone-amber .ico,.tile.on.tone-amber .pill{color:var(--amber);background:rgba(255,193,7,.16)}.tile.on.tone-blue .ico,.tile.on.tone-blue .pill{color:var(--blue);background:rgba(66,165,245,.16)}.tile.on.tone-teal .ico,.tile.on.tone-teal .pill{color:var(--teal);background:rgba(38,166,154,.16)}.tile.on.tone-purple .ico,.tile.on.tone-purple .pill{color:var(--purple);background:rgba(171,71,188,.16)}.climate-card{background:var(--card);border-radius:14px;padding:17px 14px;display:flex;justify-content:space-between;align-items:center;border:1px solid var(--hair);box-shadow:inset 0 1px 0 rgba(255,255,255,.045),0 12px 28px -14px rgba(0,0,0,.65)}.climate-card small,.climate-card em{display:block;color:var(--dim);font-style:normal;font-size:.78rem}.climate-card strong{font-size:2.55rem;font-weight:300;line-height:1.05}.climate-card sup{font-size:1.1rem;color:var(--dim)}.tempctl{display:flex;gap:10px}.tempctl button,.modes button,.rbtn,.appbtn{border:1px solid var(--hair);background:var(--raised);color:#e9ecf4;border-radius:12px;cursor:pointer}.tempctl button{width:44px;height:44px;font-size:1.4rem}.modes{display:flex;gap:7px;margin-top:8px;overflow:auto}.modes button{padding:11px 10px;color:var(--dim);font-weight:700}.stats{display:grid;grid-template-columns:1fr 1fr;gap:8px}.stats>div{background:var(--card);border:1px solid var(--hair);border-radius:14px;padding:16px;text-align:center}.stats b{font-size:1.35rem}.stats small{display:block;color:var(--dim);font-size:.72rem;margin-top:3px}.now{background:var(--card);border:1px solid var(--hair);border-radius:14px;padding:10px;display:flex;gap:10px;align-items:center;box-shadow:inset 0 1px 0 rgba(255,255,255,.045),0 12px 28px -14px rgba(0,0,0,.65)}.art{width:58px;height:58px;border-radius:13px;background:linear-gradient(135deg,#18233f,#090b11);background-size:cover;background-position:center;display:grid;place-items:center;font-size:1.45rem}.now small,.now em{display:block;color:var(--dim);font-style:normal;font-size:.75rem}.now b{display:block;font-size:.92rem;margin:2px 0;max-width:230px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.hero,.map-surface{background:linear-gradient(135deg,rgba(26,31,46,.95),rgba(16,19,29,.98));border:1px solid var(--hair);border-radius:20px;padding:22px;text-align:center;grid-column:1/-1}.hero h2,.map-surface h2{margin:0 0 4px;font-size:1.5rem}.hero p,.map-surface p{margin:0;color:var(--dim);font-size:.86rem}.map-surface{min-height:430px;display:flex;flex-direction:column;align-items:center;justify-content:center}.orbit{width:220px;height:220px;border-radius:50%;border:1px solid rgba(66,165,245,.25);position:relative;background:radial-gradient(circle,rgba(66,165,245,.18),transparent 62%);box-shadow:0 0 80px rgba(66,165,245,.1)}.home-dot,.person-dot{position:absolute;border-radius:50%;display:grid;place-items:center}.home-dot{inset:82px;background:#10131d;border:1px solid var(--hair);font-size:2rem}.person-dot{right:25px;top:42px;color:var(--green);font-size:1.5rem}.remote-view{max-width:680px;margin:0 auto;padding:4px 10px 82px}.remote-shell{background:linear-gradient(180deg,rgba(26,31,46,.94),rgba(10,13,22,.98));border:1px solid rgba(160,178,230,.09);border-radius:24px;padding:12px;box-shadow:inset 0 1px 0 rgba(255,255,255,.05),0 28px 70px -40px #000}.remote-top{text-align:center;margin-bottom:8px}.remote-top.compact-title{display:flex;align-items:center;justify-content:space-between;gap:10px;text-align:left;margin:0 2px 8px}.remote-top.compact-title b{font-size:.96rem}.remote-top.compact-title span{color:var(--dim);font-size:.72rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.remote-top h2{margin:0;font-size:1.2rem}.remote-top p{margin:3px 0 0;color:var(--dim);font-size:.78rem}.remote-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:7px;margin-top:8px}.transport{grid-template-columns:repeat(3,1fr)}.rbtn{height:52px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px}.rbtn.power{border-color:rgba(66,165,245,.45);background:linear-gradient(180deg,rgba(26,45,74,.92),rgba(18,23,36,.96))}.rbtn span{font-size:1.15rem}.rbtn small{font-size:.68rem;color:var(--dim)}.pad{height:244px;border-radius:50%;margin:12px auto;max-width:244px;background:radial-gradient(circle at 50% 50%,#151a28,#0d1019);border:1px solid rgba(160,178,230,.12);position:relative;box-shadow:inset 0 1px 0 rgba(255,255,255,.05),0 20px 50px -35px #000}.pad button{position:absolute;border:0;background:transparent;color:#e9ecf4;font-weight:800}.pad .select{inset:78px;border-radius:50%;background:#1a1f2e;border:1px solid var(--hair);box-shadow:inset 0 1px 0 rgba(255,255,255,.05)}.pad .up{top:14px;left:88px;right:88px;height:52px}.pad .down{bottom:14px;left:88px;right:88px;height:52px}.pad .left{left:14px;top:88px;bottom:88px;width:52px}.pad .right{right:14px;top:88px;bottom:88px;width:52px}.apps{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-top:12px}.appbtn{height:48px;font-weight:800}.appbtn.dim{opacity:.58}.limit{color:var(--dim);font-size:.74rem;text-align:center;margin:12px 4px 0}@media(max-width:520px){:host{margin:-56px 0 -16px;max-width:100vw;overflow-x:hidden}.view{grid-template-columns:1fr;padding-left:10px;padding-right:10px}.grid2,.minirow{grid-template-columns:1fr 1fr}.tile{min-height:70px;padding:10px;gap:9px}.tile .ico{width:38px;height:38px}.pill{display:none}.remote-shell{border-radius:22px;padding:10px}.appbar{top:0}.vheader{padding-top:28px}.vheader.compact{padding-top:6px}.remote-grid{grid-template-columns:repeat(4,1fr)}}
    .stream-card{border:1px solid rgba(160,178,230,.1);background:linear-gradient(180deg,rgba(18,23,36,.95),rgba(11,14,23,.95));border-radius:22px;padding:12px;display:flex;flex-direction:column;gap:9px;box-shadow:0 18px 45px rgba(0,0,0,.22)}.stream-head{display:flex;align-items:flex-start;justify-content:space-between;gap:10px}.stream-head small{display:block;color:var(--dim);font-size:.68rem;text-transform:uppercase;letter-spacing:.08em;font-weight:900}.stream-head b{display:block;font-size:.92rem;color:#eef4ff}.stream-head b small{display:inline;color:#8d94a5;letter-spacing:0;text-transform:none;margin-left:4px}.stream-head span{font-size:.64rem;font-weight:900;color:#64b5f6;border:1px solid rgba(100,181,246,.22);background:rgba(100,181,246,.09);border-radius:999px;padding:4px 8px}.stream-form{display:grid;grid-template-columns:1fr auto;gap:8px}.stream-input{min-width:0;border:1px solid rgba(160,178,230,.12);border-radius:16px;background:rgba(255,255,255,.06);color:#eef4ff;padding:11px 12px;font:inherit;font-weight:750;outline:none}.stream-input:focus{border-color:rgba(100,181,246,.45);box-shadow:0 0 0 3px rgba(100,181,246,.12)}.stream-submit,.stream-more{border:0;border-radius:16px;background:#1e88e5;color:white;font-weight:900;padding:0 13px}.stream-msg{margin:0;color:#aeb8cc;font-size:.74rem;line-height:1.35}.stream-msg.bad{color:#ffcdd2}.stream-results{display:flex;flex-direction:column;gap:7px}.stream-row{width:100%;border:1px solid rgba(160,178,230,.1);border-radius:15px;background:rgba(255,255,255,.045);color:#eef4ff;padding:10px 11px;display:flex;align-items:center;justify-content:space-between;text-align:left;gap:10px}.stream-row b{display:block;font-size:.84rem}.stream-row small{display:block;color:#b7c1d4;font-size:.74rem;margin-top:2px}.stream-row em{font-style:normal;color:#64b5f6;font-size:.68rem;font-weight:900}.stream-note{margin:0;color:#737d91;font-size:.68rem;line-height:1.32}.stream-more{min-height:36px;background:rgba(100,181,246,.16);color:#cfe8ff;border:1px solid rgba(100,181,246,.22)}

    button{touch-action:manipulation;-webkit-tap-highlight-color:transparent}.ha-action{position:relative;overflow:hidden;transition:transform .12s ease,filter .12s ease,box-shadow .18s ease,border-color .18s ease,background .18s ease}.ha-action::after{content:"";position:absolute;inset:50%;width:0;height:0;border-radius:999px;background:rgba(255,255,255,.18);transform:translate(-50%,-50%);opacity:0;pointer-events:none}.ha-action.pressed,.ha-action:active{transform:scale(.965);filter:brightness(1.18);box-shadow:0 0 0 1px rgba(100,181,246,.35),0 0 22px rgba(66,165,245,.16)}.ha-action.pressed::after{animation:ripple .42s ease-out}.ha-action.busy{cursor:progress;filter:saturate(.8) brightness(.95)}.ha-action.busy::before{content:"";position:absolute;right:8px;top:8px;width:7px;height:7px;border-radius:50%;background:#64b5f6;box-shadow:0 0 14px rgba(100,181,246,.9);animation:pulse .7s infinite alternate}.ha-action.ok{box-shadow:0 0 0 1px rgba(102,187,106,.5),0 0 24px rgba(102,187,106,.24)!important}.ha-action.fail{box-shadow:0 0 0 1px rgba(239,83,80,.62),0 0 24px rgba(239,83,80,.24)!important}.ha-action:focus-visible{outline:2px solid #90caf9;outline-offset:3px;box-shadow:0 0 0 4px rgba(144,202,249,.16)}.sound-toggle{border:1px solid rgba(160,178,230,.14);border-radius:999px;background:rgba(255,255,255,.055);color:#cfd7e8;font-size:.68rem;font-weight:800;padding:6px 9px;white-space:nowrap}.toast{margin:0 0 6px;padding:7px 10px;border:1px solid rgba(160,178,230,.12);border-radius:12px;background:rgba(16,19,29,.92);color:#dfe7f8;text-align:center;font-size:.76rem;font-weight:800;animation:toastIn .18s ease}.toast.ok{border-color:rgba(102,187,106,.34)}.toast.fail{border-color:rgba(239,83,80,.42);color:#ffcdd2}.toast.muted{color:#aeb8cc}.compact-title{align-items:center}.compact-title>div{min-width:0;display:flex;flex-direction:column}.remote-view{padding-top:2px!important}.remote-shell{gap:7px!important}.remote-grid{gap:7px!important}.rbtn{min-height:52px!important}.pad{margin:3px auto!important}.apps{margin-top:5px!important}.limit{margin:5px 2px 0!important}@keyframes ripple{0%{inset:50%;width:0;height:0;opacity:.36}100%{inset:50%;width:220px;height:220px;opacity:0}}@keyframes pulse{from{opacity:.38;transform:scale(.82)}to{opacity:1;transform:scale(1.1)}}@keyframes toastIn{from{opacity:0;transform:translateY(-4px)}to{opacity:1;transform:translateY(0)}}@media (prefers-reduced-motion:reduce){.ha-action{transition:none}.ha-action.pressed::after,.ha-action.busy::before,.toast{animation:none}}

  </style>`; }
  installKioskChrome(){
    document.body.setAttribute('data-midnight-control-hub','1');
    const hide = () => {
      const seen = new Set();
      const walk = (n) => {
        if(!n || seen.has(n)) return; seen.add(n);
        if(n.nodeType === Node.ELEMENT_NODE){
          const cls = String(n.className || '');
          if(n.localName === 'ha-tab-group' || cls.split(/\s+/).includes('header')) n.style.display = 'none';
          if(n.localName === 'hui-view') { n.style.top = '0px'; n.style.paddingTop = '0px'; }
          if(n.localName === 'hui-panel-view') { n.style.paddingTop = '0px'; }
          if(n.shadowRoot) walk(n.shadowRoot);
          for(const c of n.children || []) walk(c);
        } else if(n.nodeType === Node.DOCUMENT_FRAGMENT_NODE || n.nodeType === Node.DOCUMENT_NODE){
          for(const c of n.children || []) walk(c);
        }
      };
      walk(document);
    };
    hide(); setTimeout(hide, 250); setTimeout(hide, 1200);
  }
  render(){ if(!this.shadowRoot || !this._hass) return; this.installKioskChrome(); const body=this.view==='remote'?this.remoteView():this.view==='lights'?this.lightsView():this.view==='map'?this.mapView():this.homeView(); this.shadowRoot.innerHTML=`${this.styles()}<ha-card>${body}</ha-card>`; this.wire(); }
  wire(){
    const pressOn=e=>{ const el=e.currentTarget; if(!el.classList.contains('busy')) el.classList.add('pressed'); };
    const pressOff=e=>e.currentTarget.classList.remove('pressed');
    this.shadowRoot.querySelectorAll('.ha-action').forEach(el=>{ el.addEventListener('pointerdown',pressOn,{passive:true}); el.addEventListener('pointerup',pressOff,{passive:true}); el.addEventListener('pointercancel',pressOff,{passive:true}); el.addEventListener('pointerleave',pressOff,{passive:true}); });
    this.shadowRoot.querySelectorAll('[data-action="toggle"]').forEach(el=>el.onclick=()=>this.action(el,()=>this.toggle(el.dataset.entity),'Toggle sent'));
    this.shadowRoot.querySelectorAll('[data-action="navremote"]').forEach(el=>el.onclick=()=>{ this.playTap(); this.nav(((this.config && this.config.dashboard_path) || '/control-hub') + '/remote'); });
    this.shadowRoot.querySelectorAll('[data-nav]').forEach(el=>el.onclick=()=>{ this.playTap(); this.nav(el.dataset.nav); });
    this.shadowRoot.querySelectorAll('[data-climate]').forEach(el=>el.onclick=()=>this.action(el,()=>this.climateTemp(Number(el.dataset.climate)),'Temperature sent'));
    this.shadowRoot.querySelectorAll('[data-hvac]').forEach(el=>el.onclick=()=>this.action(el,()=>this.hvac(el.dataset.hvac),'Mode sent'));
    this.shadowRoot.querySelectorAll('[data-power-wake]').forEach(el=>el.onclick=()=>this.action(el,()=>this.powerWake(),'Power/Wake sent'));
    this.shadowRoot.querySelectorAll('[data-remote]').forEach(el=>el.onclick=()=>this.action(el,()=>this.remote(el.dataset.remote),'Remote command sent'));
    this.shadowRoot.querySelectorAll('[data-source]').forEach(el=>el.onclick=()=>this.action(el,()=>this.source(el.dataset.source),'App command sent'));
    const streamInput=this.shadowRoot.querySelector('.stream-input');
    if(streamInput){ streamInput.oninput=e=>{ this._stream={...(this._stream||{}), query:e.target.value}; }; streamInput.onkeydown=e=>{ if(e.key==='Enter') this.streamingSearch(0); }; }
    const streamSubmit=this.shadowRoot.querySelector('.stream-submit'); if(streamSubmit) streamSubmit.onclick=()=>this.streamingSearch(0);
    this.shadowRoot.querySelectorAll('[data-stream-more]').forEach(el=>el.onclick=()=>this.streamingSearch(Number(el.dataset.streamMore||0)));
    this.shadowRoot.querySelectorAll('[data-stream-option]').forEach(el=>el.onclick=()=>this.streamingPrepare(el.dataset.streamOption));
    this.shadowRoot.querySelectorAll('[data-sound-toggle]').forEach(el=>el.onclick=()=>{ this.playTap(); this.setSoundEnabled(!this.soundEnabled()); });
  }
}
if (!customElements.get('midnight-control-hub-card-v2')) customElements.define('midnight-control-hub-card-v2', MidnightControlHubCard);
// Compatibility alias for the original YAML-mode /home-midnight dashboard.
// A CustomElementRegistry cannot use the exact same constructor for two names,
// so the legacy element gets a tiny subclass with identical behavior.
if (!customElements.get('midnight-control-hub-card')) customElements.define('midnight-control-hub-card', class MidnightControlHubCardLegacy extends MidnightControlHubCard {});
window.customCards = window.customCards || [];
window.customCards.push({type:'midnight-control-hub-card-v2', name:'Midnight Control Hub', description:'Aryeh midnight HA control hub'});
window.customCards.push({type:'midnight-control-hub-card', name:'Midnight Control Hub legacy alias', description:'Aryeh midnight HA control hub'});
