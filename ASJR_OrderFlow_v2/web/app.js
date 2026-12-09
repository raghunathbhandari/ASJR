'use strict';
const $=id=>document.getElementById(id), storage=key=>'asjr.mckv2.'+key;
const get=(key,fallback)=>{try{return localStorage.getItem(storage(key))||fallback;}catch{return fallback;}};
const save=(key,value)=>{try{localStorage.setItem(storage(key),value);}catch{}};
let draft=null, direction=null, chartScale=null, drag=null;
// Keep user-action outcomes separate from continuously changing feed status.
const ASJRActionFeedback=(()=>{
 let sequence=0;
 function update(token,message,tone="info"){if(token!==sequence)return;const box=$('actionFeedback');box.hidden=false;box.dataset.tone=tone;$('actionFeedbackText').textContent=message;}
 function begin(message){const token=++sequence;update(token,message,"pending");return token;}
 $('dismissActionFeedback').onclick=()=>{++sequence;$('actionFeedback').hidden=true;};
 return {begin,update};
})();

const timeframes=[1,5,15,60,240,1440,10080], chartIds=['candle','vwap','footprint'], picked={}, panels={};
const analysisSettings=Object.fromEntries(ASJRChartCore.analysis.keys.map(k=>[k,get('analysis.'+k,'0')==='1']));analysisSettings.minTrade=Math.max(0,Math.min(1e9,Number(get('analysis.minTrade','0'))||0));
const referenceVisibility=Object.fromEntries(chartIds.map(id=>[id,{showReferenceLines:get('lines.'+id,'1')==='1',showWeeklyLines:get('weekly.'+id,'0')==='1',labelsVisible:get('labels.'+id,id==='footprint'?get('labels','1'):'1')==='1'}]));
let lastVWAPState=null,vwapPoints=[],workspaceTools=null,paperView=null,orderHandles=null,draftHandles=null;
const validTf=v=>timeframes.includes(Number(v))?Number(v):5;
const panelTf=Object.fromEntries(chartIds.map(id=>[id,validTf(get('tf.'+id,get('tf','5')))]));
const frameStates=new Map(),frameWaiting=new Set();
const requestedFrames=()=>[...new Set(['footprint','candle','vwap'].map(id=>panelTf[id]))];
function sameInstrument(a,b){return !!a&&!!b&&a.symbol===b.symbol&&a.contract===b.contract&&a.con_id===b.con_id&&a.day===b.day;}
function panelState(id){const s=frameStates.get(panelTf[id]);return sameInstrument(s,state)?s:null;}
function panelStale(id){const s=panelState(id);return !s||frameWaiting.has(panelTf[id])||!ASJRChartCore.mark(s)?.fresh;}
let selecting=false, awaitingTicker=null, awaitingSince=0,historyLimit=500,historyPending=false,linking=false;
const tfName=m=>m===60?'1H':m===240?'4H':m===1440?'1D':m===10080?'1W':m+'m';
function resetSelection(){draftHandles?.cancel();draftHandles?.paint(null);orderHandles?.cancel();orderHandles?.paint(null,[]);chartScale=null;for(const id of chartIds){delete picked[id];panels[id]?.clear();}}
function tfButtons(){for(const b of document.querySelectorAll('[data-tf]'))b.setAttribute('aria-pressed',String(chartIds.every(id=>panelTf[id]===Number(b.dataset.tf))));for(const e of document.querySelectorAll('[data-panel-tf]'))e.value=String(panelTf[e.dataset.panelTf]);}
tfButtons();
const mainMenu=$('mainMenu');
const dismissOutsideMenu=e=>{if(mainMenu.open&&!mainMenu.contains(e.target))mainMenu.open=false;};
for(const type of ['pointerdown','click'])document.addEventListener(type,dismissOutsideMenu,true);
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&mainMenu.open&&!document.querySelector('dialog[open]')){mainMenu.open=false;mainMenu.querySelector('summary')?.focus();e.stopImmediatePropagation();}},true);
let state=null, stale=true, pending=false, ws=null, timer=null, delay=1000, closed=false, lastMessage=0;
// Navigation is independent of chart snapshots. Disabled/empty charts must not trap the user.
let navigationState=null,navigationLoading=false,navigationDue=0;
const navigationSymbol=()=>awaitingTicker||state?.symbol||navigationState?.selected||navigationState?.symbol||'';
const disabledTicker=(s=navigationSymbol())=>(state||navigationState)?.enabled?.[s]===false||(state||navigationState)?.watch_rows?.some(r=>r.symbol===s&&r.enabled===false);
function stateForNavigation(){return state||navigationState;}
function navigationControls(){const sel=$('ticker');sel.disabled=selecting||!!paperView?.busy||!sel.options.length;for(const b of $('watchRows').querySelectorAll('.watch-row'))b.disabled=selecting||!!paperView?.busy;}
async function refreshNavigation(){if(state||navigationLoading||Date.now()<navigationDue)return;navigationLoading=true;navigationDue=Date.now()+5000;try{const r=await fetch('/api/watchlist',{cache:'no-store',signal:AbortSignal.timeout(5000)});const n=await r.json();if(!r.ok||!Array.isArray(n.watchlist)||state||selecting)return;navigationState=n;syncTicker();paintWatchlist();if(disabledTicker()){$('instrument').textContent=navigationSymbol()+' · DISABLED — Historical data only';status('DISABLED — Historical data only');}}catch{}finally{navigationLoading=false;}}
const dirtyPanels=new Set();let dirtyWorkspace=false;
function dirty(ids=chartIds,workspace=true){
 for(const id of ids)dirtyPanels.add(id);
 dirtyWorkspace=dirtyWorkspace||workspace;
 if(!pending){pending=true;requestAnimationFrame(()=>{
  pending=false;const selected=[...dirtyPanels],shared=dirtyWorkspace;dirtyPanels.clear();dirtyWorkspace=false;
  render(selected,shared);
 });}
}
function reconnectFrames(){
 clearTimeout(timer);const previous=ws;ws=null;previous?.close();delay=1000;connect();
}
function panelsForFrame(tf){return chartIds.filter(id=>panelTf[id]===tf);}
function status(text){if($('status').textContent!==text){$('status').textContent=text;ASJRLogs.log('FEED',text);}}
function restartFeed(){if(state)navigationState=state;historyPending=false;stale=true;state=null;frameStates.clear();frameWaiting.clear();lastVWAPState=null;vwapPoints=[];resetSelection();workspaceTools?.refreshReview();paperView?.invalidate();syncTicker();paintWatchlist();$('buyDraft').disabled=$('sellDraft').disabled=$('limitDraft').disabled=$('marketDraft').disabled=$('okDraft').disabled=true;for(const id of chartIds){$(id+'Tf').textContent=tfName(panelTf[id])+' · waiting';candleReadout(id,[]);$(id+'Readout').querySelector('.bar-info').textContent='Waiting for data';}rows('quoteRows',[]);rows('tape',[]);$('quoteState').textContent='Waiting';$('coverage').textContent='Waiting for matching market data';$('instrument').textContent=disabledTicker()?(navigationSymbol()+' · DISABLED — Historical data only'):'Awaiting feed';$('lastPrice').textContent='Last —';clearTimeout(timer);const previous=ws;ws=null;previous?.close();delay=1000;connect();}
function historyButtons(){const states=chartIds.map(panelState).filter(Boolean),known=states.filter(s=>Number.isInteger(s.history_total));const more=known.some(s=>s.history_shown<s.history_total&&!s.history_byte_limited);$('loadHistory').disabled=historyPending||!more||historyLimit>=10000||!!draft||!!paperView?.busy;$('resetHistory').disabled=historyPending||historyLimit===500||!!draft||!!paperView?.busy;$('historyWindow').textContent=known.length?known.map(s=>tfName(s.timeframe)+': '+count(s.history_shown)+'/'+count(s.history_total)+(s.history_byte_limited?' (byte limit)':'')).filter((v,i,a)=>a.indexOf(v)===i).join(' · '):'Waiting for chart history';}
function changeHistory(value){if(selecting||draft||paperView?.busy||historyPending)return;const next=Math.max(500,Math.min(10000,value));if(next===historyLimit)return;
 // Growing or shrinking the shared history window must not blank the charts.
 historyLimit=next;historyPending=true;stale=true;for(const m of requestedFrames())frameWaiting.add(m);
 reconnectFrames();historyButtons();dirty([],true);for(const id of chartIds)renderPanelHeader(id);
}
function requestOlder(id){const s=panelState(id);if(!s||frameWaiting.has(panelTf[id])||s.history_byte_limited||!Number.isInteger(s.history_total)||s.history_shown>=s.history_total||historyLimit>=10000)return;changeHistory(historyLimit+500);}
$('loadHistory').onclick=()=>changeHistory(historyLimit+500);$('resetHistory').onclick=()=>changeHistory(500);
function changeFrames(ids,m){if(!timeframes.includes(m)||ids.every(id=>panelTf[id]===m)){tfButtons();return;}if(selecting||historyPending||paperView?.busy){tfButtons();$('draftStatus').textContent='Finish current action before changing timeframe.';return;}const changed=ids.filter(id=>panelTf[id]!==m),mainChanged=changed.includes('footprint');
 if(mainChanged&&draft&&!confirm('Discard the unsent local draft?')){tfButtons();return;}
 if(mainChanged&&draft)discardDraft('Timeframe changed.');
 const previousFrames=requestedFrames(),before=[...previousFrames].sort((a,b)=>a-b).join(',');
 for(const id of changed){panelTf[id]=m;save('tf.'+id,String(m));delete picked[id];}
 // Existing frames remain available. Only a newly requested timeframe waits.
 const cached=frameStates.get(m);
 if(!previousFrames.includes(m)||!sameInstrument(cached,state))frameWaiting.add(m);
 if(mainChanged){if(sameInstrument(cached,state))state=cached;stale=!sameInstrument(cached,state)||frameWaiting.has(m)||!ASJRChartCore.mark(cached||{})?.fresh;}
 for(const id of changed){syncPanelMode(id);if(!panelState(id))panels[id]?.clear();}
 tfButtons();dirty(changed,mainChanged);
 const wanted=requestedFrames();for(const tf of [...frameStates.keys()])if(!wanted.includes(tf)){frameStates.delete(tf);frameWaiting.delete(tf);}
 if(before!==[...wanted].sort((a,b)=>a-b).join(','))reconnectFrames();}
for(const b of document.querySelectorAll('[data-tf]'))b.onclick=()=>changeFrames(chartIds,Number(b.dataset.tf));
for(const e of document.querySelectorAll('[data-panel-tf]'))e.onchange=()=>changeFrames([e.dataset.panelTf],Number(e.value));
async function selectTicker(symbol){if(paperView?.busy||selecting||!symbol||symbol===navigationSymbol()){if(!selecting)syncTicker();return;}const previous=navigationSymbol();if(draft&&!confirm('Discard the unsent local draft?')){$('ticker').value=previous;return;}selecting=true;$('ticker').disabled=true;stale=true;renderTrading();status('Selecting '+symbol+'…');const actionToken=ASJRActionFeedback.begin(symbol+' · Selecting ticker…');try{const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),8000);try{const response=await fetch('/api/select',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({symbol}),signal:controller.signal});if(!response.ok||(await response.json()).selected!==symbol)throw Error('Selection not confirmed');}finally{clearTimeout(timeout);}ASJRActionFeedback.update(actionToken,symbol+' · Selection confirmed by server; waiting for chart data');discardDraft('Ticker changed.');awaitingTicker=symbol;awaitingSince=Date.now();restartFeed();}catch{ASJRActionFeedback.update(actionToken,symbol+' · Selection not confirmed; checking current ticker','warning');discardDraft('Ticker selection not confirmed.');awaitingTicker=null;restartFeed();status('Selection uncertain — checking current ticker');}finally{selecting=false;syncTicker();paintWatchlist();navigationControls();}}
$('ticker').onchange=()=>selectTicker($('ticker').value);
function theme(){document.body.dataset.theme=$('theme').value;const colors=ASJRChartCore.paletteFor($('theme').value,$('scheme').value),p=colors.pos,n=colors.neg;for(const panel of Object.values(panels))panel.setPalette($('theme').value,$('scheme').value);document.body.style.setProperty('--pos',p);document.body.style.setProperty('--neg',n);for(const [name,value] of Object.entries({'--dom-bid':colors.posBar,'--dom-bid-text':colors.stripPosText,'--dom-ask':colors.negBar,'--dom-ask-text':colors.stripNegText}))document.body.style.setProperty(name,value);save('theme',$('theme').value);save('scheme',$('scheme').value);if(state)renderTrading();}
$('theme').value=get('theme','dark');if(!$('theme').value)$('theme').value='dark';$('scheme').value=get('scheme','monk');if(!$('scheme').value)$('scheme').value='monk';$('theme').onchange=$('scheme').onchange=theme;theme();
function setTradeHidden(hidden){document.body.classList.toggle('hide-trade',hidden);save('tradeHidden',hidden?'1':'0');const button=$('toggleTrade');button.setAttribute('aria-pressed',String(!hidden));button.querySelector('span').textContent=hidden?'Show Trade':'Hide Trade';}
setTradeHidden(get('tradeHidden','0')==='1');$('toggleTrade').onclick=()=>setTradeHidden(!document.body.classList.contains('hide-trade'));
const dims={support:['--support',120,0.42],trade:['--trade',110,0.25],quote:['--quote',100,0.35],left:['--left',60,0.8]};
function size(key,v){const vertical=key==='left',span=vertical?innerHeight:innerWidth;v=Math.round(Math.max(dims[key][1],Math.min(span*dims[key][2],v)));document.body.style.setProperty(dims[key][0],v+'px');save(key,v);}
for(const key of Object.keys(dims)){const v=Number(get(key,''));if(Number.isFinite(v)&&v>0)size(key,v);}
for(const el of document.querySelectorAll('[data-split]')){el.onpointerdown=e=>{if(e.button!==0)return;const key=el.dataset.split, vertical=key==='left', start=vertical?e.clientY:e.clientX, target=key==='support'||key==='left'?$('left'):key==='trade'?$('trade'):$('quote');const initial=key==='left'?$('left').firstElementChild.getBoundingClientRect().height:vertical?target.getBoundingClientRect().height:target.getBoundingClientRect().width;const span=vertical?innerHeight:innerWidth, sign=key==='quote'?-1:1;el.setPointerCapture(e.pointerId);el.onpointermove=ev=>size(key,Math.round(Math.max(dims[key][1],Math.min(span*dims[key][2],initial+sign*((vertical?ev.clientY:ev.clientX)-start)))));el.onpointerup=el.onpointercancel=()=>{el.onpointermove=null;};};}
let maximized=null;function maximize(id){maximized=maximized===id?null:id;if(maximized)document.body.dataset.maxPanel=maximized;else delete document.body.dataset.maxPanel;for(const b of document.querySelectorAll('[data-maximize]')){const on=b.dataset.maximize===maximized;b.textContent=on?'Restore':'Max';b.setAttribute('aria-pressed',String(on));}}for(const b of document.querySelectorAll('[data-maximize]'))b.onclick=()=>maximize(b.dataset.maximize);document.addEventListener('keydown',e=>{if(e.key==='Escape'&&maximized&&!document.querySelector('dialog[open]'))maximize(maximized);});$('resetLayout').onclick=()=>{if(maximized)maximize(maximized);for(const key of Object.keys(dims)){document.body.style.removeProperty(dims[key][0]);save(key,'');}setTradeHidden(false);};
const num=v=>typeof v==='number'&&Number.isFinite(v), fmt=ASJRChartCore.formatPrice, count=ASJRChartCore.formatNumber;
function rows(id,values){const body=$(id),key=JSON.stringify(values);if(body.dataset.rows===key)return;body.dataset.rows=key;body.replaceChildren();for(const row of values){const tr=document.createElement('tr');if(row.cls)tr.className=row.cls;for(const [i,v] of row.cells.entries()){const td=document.createElement('td');td.textContent=v;if(row.cellClasses?.[i])td.className=row.cellClasses[i];tr.append(td);}body.append(tr);}}
function syncPanelMode(id){
 const el=document.querySelector('[data-mode="'+id+'"]'),long=panelTf[id]>=1440;
 const candles=state?.data_mode==='candles',saved=get('mode.'+id,id==='footprint'?'footprint':'normal');
 for(const opt of el.options)opt.disabled=candles&&['footprint','balloon'].includes(opt.value);
 el.value=long?'normal':candles&&['footprint','balloon'].includes(saved)?'normal':ASJRChartCore.modes.modes.includes(saved)?saved:'normal';el.disabled=long;
 if(panels[id]?.mode!==el.value)panels[id]?.setMode(el.value,Number($('brick').value));
}
function bootPanels(){
 $('brick').value=get('brick','2');
 for(const id of chartIds){
  const modeEl=document.querySelector('[data-mode="'+id+'"]'),stored=get('mode.'+id,modeEl.value);
  if(ASJRChartCore.modes.modes.includes(stored))modeEl.value=stored;
  panels[id]=ASJRChartPanel.create($(id+'Target'),$(id),{mode:modeEl.value,vwap:id==='vwap',overlayReferenceLines:id==='footprint',cvdPanel:id==='candle',showProfile:id==='footprint',showDeltaStrip:id==='footprint',onOlder:()=>requestOlder(id),onCrosshair:(t,p)=>{if(linking||!$('linkedCrosshair').checked||draft||paperView?.busy)return;linking=true;try{for(const other of chartIds)if(other!==id)panels[other]?.linkCrosshair(t,p);}finally{linking=false;}},onSelect:t=>{if(t==null)delete picked[id];else picked[id]=t;if(panelState(id))candleReadout(id,panels[id].bars);workspaceTools?.refreshReview();},onDraw:v=>{if(id==='footprint'){chartScale=v.scale;renderOrderLayers();}$(id+'Legend').textContent=[v.legend.row,v.legend.mode,v.legend.delta,v.legend.bubbles].filter(Boolean).join(' · ');}});
  syncPanelMode(id);
  for(const kind of ['lines','weekly','labels']){
    const toggle=document.querySelector('[data-panel-'+kind+'="'+id+'"]');
    if(toggle){const field=kind==='lines'?'showReferenceLines':kind==='weekly'?'showWeeklyLines':'labelsVisible';toggle.checked=referenceVisibility[id][field];toggle.onchange=()=>{referenceVisibility[id][field]=toggle.checked;save(kind+'.'+id,toggle.checked?'1':'0');panels[id].setReferenceVisibility(referenceVisibility[id]);};}
  }
  panels[id].setPalette($('theme').value,$('scheme').value);
  panels[id].setAnalysis(id==='footprint'||id==='candle'?analysisSettings:{});
  modeEl.onchange=()=>{if(paperView?.busy){modeEl.value=panels[id].mode;return;}if(id==='footprint'&&draft){if(!confirm('Discard local draft?')){modeEl.value=panels[id].mode;return;}discardDraft('Chart mode changed.');}delete picked[id];save('mode.'+id,modeEl.value);panels[id].setMode(modeEl.value,Number($('brick').value));if(panelState(id))candleReadout(id,panels[id].bars);if(id==='footprint')renderTrading();};
  document.querySelector('[data-fit="'+id+'"]').onclick=()=>panels[id].fit();
 }
 const ad=$('analysisDialog');
 $('openAnalysis').onclick=()=>ad.showModal();$('closeAnalysis').onclick=()=>ad.close();
 ad.addEventListener('click',e=>{if(e.target===ad){const r=ad.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)ad.close();}});
 const syncAnalysis=()=>{for(const id of ['footprint','candle']){panels[id].setAnalysis(analysisSettings);if(panelState(id))candleReadout(id,panels[id].bars);}$('openAnalysis').setAttribute('aria-pressed',String(ASJRChartCore.analysis.keys.some(k=>analysisSettings[k])));if(state)renderTape();};
 for(const el of document.querySelectorAll('[data-analysis]')){const k=el.dataset.analysis;el.checked=!!analysisSettings[k];el.onchange=()=>{analysisSettings[k]=el.checked;save('analysis.'+k,el.checked?'1':'0');syncAnalysis();};}
 $('analysisMinTrade').value=analysisSettings.minTrade||'';$('analysisMinTrade').onchange=()=>{const n=Number($('analysisMinTrade').value);analysisSettings.minTrade=Number.isFinite(n)&&n>=0&&n<=1e9?n:0;$('analysisMinTrade').value=analysisSettings.minTrade||'';save('analysis.minTrade',String(analysisSettings.minTrade));syncAnalysis();};
 $('analysisReset').onclick=()=>{for(const el of document.querySelectorAll('[data-analysis]')){el.checked=false;analysisSettings[el.dataset.analysis]=false;save('analysis.'+el.dataset.analysis,'0');}syncAnalysis();};syncAnalysis();
 $('brick').onchange=()=>{const n=Number($('brick').value);if(!num(n)||n<=0||n>10000)$('brick').value='2';save('brick',$('brick').value);for(const id of chartIds){if(panels[id].mode!=='renko')continue;delete picked[id];panels[id].setMode('renko',Number($('brick').value));if(panelState(id))candleReadout(id,panels[id].bars);}};
 $('linkedCrosshair').checked=get('linkedCrosshair','0')==='1';$('linkedCrosshair').onchange=()=>{save('linkedCrosshair',$('linkedCrosshair').checked?'1':'0');if(!$('linkedCrosshair').checked)for(const panel of Object.values(panels))panel.linkCrosshair(null,null);};$('vwapBands').checked=get('vwapBands','0')==='1';$('vwapBands').onchange=()=>{save('vwapBands',$('vwapBands').checked?'1':'0');dirty(['vwap'],false);};
}
let renderedDataMode=null;
// Order/account changes are independent of market snapshots and chart series.
function visibleDraft(){return draft&&!draft.handoff?draft:paperView?.pendingDraft()||null;}
function renderOrderLayers(){
 const scale=panels.footprint?.mode==='renko'?null:chartScale;
 orderHandles?.paint(scale,scale?paperView?.lines()||[]:[]);
 draftHandles?.paint(scale);
}
function renderTrading(){
 navigationControls();if(!state)return;
 historyButtons();const enabled=canDraft();$('buyDraft').disabled=$('sellDraft').disabled=!enabled||!!drag;$('limitDraft').disabled=$('marketDraft').disabled=!enabled||!direction||!!drag;$('okDraft').disabled=!draft||!!draft.uncertain||!enabled||!!drag;$('cancelDraft').disabled=(!draft&&!direction)||!!paperView?.busy;$('tradeQty').disabled=!!draft||!!paperView?.busy||state.symbol==='MES';if(state.symbol==='MES')$('tradeQty').value='1';
 for(const b of $('watchRows').querySelectorAll('.watch-row'))b.disabled=selecting||!!paperView?.busy;
 paperView?.update();
 const shown=visibleDraft();
 panels.footprint?.setDraft(shown,[...(shown?[shown.entry,shown.tp,shown.sl]:[]),...(paperView?.lines()||[]).map(r=>r.price)]);
 renderOrderLayers();
}
function renderPanelHeader(id){
 const s=panelState(id),unfresh=panelStale(id);panels[id]?.setTransportStale(unfresh);$(id+'Tf').textContent=tfName(panelTf[id])+(id==='vwap'?(panelTf[id]>=1440?' · VWAP unavailable':(state?.data_mode==='candles'?' · OHLCV estimate':' · captured-session estimate')):'')+(!s?' · waiting':unfresh?' · stale':'');
}
function renderPanel(id){
 const s=panelState(id),unfresh=panelStale(id);renderPanelHeader(id);
 if(id==='vwap'){const vwapState=panelState('vwap');if(vwapState&&(lastVWAPState?.bars!==vwapState.bars||lastVWAPState?.vwap_points!==vwapState.vwap_points||lastVWAPState?.volume_unit!==vwapState.volume_unit)){vwapPoints=ASJRChartCore.capturedVWAP(vwapState);lastVWAPState=vwapState;}}
 if(!s){if(panels[id].bars.length)panels[id].clear();candleReadout(id,[]);return;}panels[id].update(s,{stale:unfresh,draft:id==='footprint'?draft:null,...referenceVisibility[id],analysis:s.data_mode==='candles'?{}:id==='footprint'||id==='candle'?analysisSettings:{},vwap:id==='vwap'?vwapPoints:undefined,vwapBands:id==='vwap'&&$('vwapBands').checked});candleReadout(id,panels[id].bars);
}
function renderTape(){const tape=state.tape||{};rows('tape',(tape.trades||[]).filter(t=>!analysisSettings.largeTrades||t.size>=(analysisSettings.minTrade||state.big_trade_min||1)).map(t=>({cls:t.side,cells:[new Date(t.ts*1000).toLocaleTimeString('en-GB',{timeZone:'Europe/London'}),fmt(t.price),count(t.size),(t.side==='buy'?'Buy':t.side==='sell'?'Sell':'?')+(t.source?' · raw':'')]})));}
function renderWorkspace(){
 navigationState=state;$('instrument').textContent=(state.contract||state.symbol||'—')+' · '+(disabledTicker(state.symbol)?'DISABLED — Historical data only':(state.status||'UNKNOWN'));syncTicker();paintWatchlist();const mark=ASJRChartCore.mark(state);$('lastPrice').textContent=(stale||!mark?.fresh?'Stale last ':'Last ')+fmt(mark?.price)+(mark?.fresh&&!stale?' · '+mark.label:'');
 const tape=state.tape||{},q=tape.quote;$('quoteState').textContent=!q?'No quote':stale||!tape.quote_fresh?'STALE L1':'LIVE L1';rows('quoteRows',ASJRWorkspaceTools.ladder(state).map(r=>({cls:r.mark?'mark':'',cellClasses:[r.bid!==null?'bid-live':'','',r.ask!==null?'ask-live':''],cells:[r.bid===null?'':count(r.bid),fmt(r.price),r.ask===null?'':count(r.ask)]})));renderTape();
 const vwapState=panelState('vwap');
 $('coverage').textContent=(state.demo?'SYNTHETIC DEMO — NOT BROKER DATA | ':'')+'D-1: '+(state.previous_session_profile?.coverage||'unavailable')+' | D0: '+(state.current_session_profile?.coverage||'unavailable')+' | '+(state.reference_target_day?'Levels target '+state.reference_target_day+' · D-1 '+(state.reference_day||'pending')+' | ':'')+(state.reference_status||'Reference coverage unavailable')+' | '+(state.opening_range_status||'Opening range pending verified producer')+' | VWAP: '+(vwapState?.vwap_provenance||'captured footprint bins, session estimate only')+(state.repair_provenance?' | '+state.repair_provenance:'')+(state.capture_gap_warning?' | '+state.capture_gap_warning:'')+(state.status==='COVERAGE UNVERIFIED'?' | COVERAGE UNVERIFIED — no new entry':'');
 renderTrading();
}
function render(ids=chartIds,workspace=true){
 if(!state)return;
 const mode=state.data_mode||'ticks';
 if(renderedDataMode!==mode){renderedDataMode=mode;for(const id of chartIds)syncPanelMode(id);$('openAnalysis').disabled=mode==='candles';ids=chartIds;workspace=true;}
 if(draft&&(draft.symbol!==state.symbol||draft.contract!==state.contract||draft.con_id!==state.con_id))discardDraft('Contract changed — draft discarded.');
 for(const id of ids)renderPanel(id);
 if(workspace)renderWorkspace();else historyButtons();
 if(ids.length)workspaceTools?.refreshReview();
}
function canDraft(){return panelTf.footprint<1440&&panels.footprint?.mode!=='renko'&&!selecting&&!historyPending&&!stale&&!paperView?.busy&&state&&!disabledTicker(state.symbol)&&ASJRChartCore.mark(state)?.fresh&&!state.demo&&(state.data_mode==='candles'?!!paperView?.draftMeta():['MES','MNQ','COHR'].includes(state.symbol)&&(state.symbol==='COHR'?state.volume_unit==='shares':state.volume_unit==='contracts'&&typeof state.contract==='string'&&state.contract.length>0))&&num(state.bars?.at(-1)?.close);}
const tick=p=>{const meta=state?.data_mode==='candles'?(draft||paperView?.draftMeta()):null,step=meta?.tick||(state?.volume_unit==='contracts'?.25:.01);return ASJROrderHandles.snap(p,step,meta?.tick_rules);};
function syncDraft(){if(!draft)return;$('footprint').classList.add('draft-active');for(const k of ['entry','tp','sl']){$(k).value=fmt(draft[k],state?.data_mode==='candles');$(k).disabled=!!draft.uncertain||!!drag||!!paperView?.busy||(k==='entry'&&draft.kind==='MARKET');}$('limitDraft').setAttribute('aria-pressed',String(draft.kind==='LIMIT'));$('marketDraft').setAttribute('aria-pressed',String(draft.kind==='MARKET'));renderTrading();}
function discardDraft(message){ASJRLogs.log('LOCAL DRAFT',message);draftHandles?.cancel();draft=null;direction=null;drag=null;$('footprint').classList.remove('draft-active');for(const k of ['entry','tp','sl']){$(k).value='';$(k).disabled=true;}for(const k of ['buyDraft','sellDraft','limitDraft','marketDraft'])$(k).setAttribute('aria-pressed','false');$('draftStatus').textContent=message;renderTrading();}
function startDraft(side){if(!canDraft())return;const quantity=state.symbol==='MES'?1:Number($('tradeQty').value);if(!Number.isInteger(quantity)||quantity<1||quantity>100){$('draftStatus').textContent='Quantity must be 1–100';return;}const entry=tick(state.bars.at(-1).close),sign=side==='BUY'?1:-1,risk=state.volume_unit==='contracts'?10:Math.max(.01,tick(entry*.01));draft={symbol:state.symbol,contract:state.contract,con_id:state.con_id,...(paperView?.draftMeta()||{}),side,kind:$('kind').value,quantity,entry,tp:tick(entry+sign*(state.symbol==='MES'?15:risk)),sl:tick(entry-sign*risk)};ASJRLogs.log('LOCAL DRAFT',side+' '+draft.kind+' qty='+quantity+' entry='+fmt(draft.entry)+' TP='+fmt(draft.tp)+' SL='+fmt(draft.sl)+' · no broker order');$('draftStatus').textContent=side+' · drag lines or edit fields';syncDraft();}
function chooseDirection(side){ASJRLogs.log('CLICK',side);if(!canDraft())return;if(draft)discardDraft('Direction changed. Choose order type.');direction=side;for(const [id,v] of [['buyDraft','BUY'],['sellDraft','SELL']])$(id).setAttribute('aria-pressed',String(side===v));$('draftStatus').textContent=side+' selected · choose LIMIT or MARKET';renderTrading();}
function chooseKind(kind){ASJRLogs.log('CLICK',kind);if(!direction||!canDraft())return;$('kind').value=kind;if(draft){draft.kind=kind;syncDraft();}else startDraft(direction);}
$('buyDraft').onclick=()=>chooseDirection('BUY');$('sellDraft').onclick=()=>chooseDirection('SELL');$('limitDraft').onclick=()=>chooseKind('LIMIT');$('marketDraft').onclick=()=>chooseKind('MARKET');
for(const k of ['entry','tp','sl'])$(k).onchange=()=>{const v=ASJRChartCore.parsePrice($(k).value,state?.data_mode==='candles');if(draft&&!draft.uncertain&&!drag&&!paperView?.busy&&!(k==='entry'&&draft.kind==='MARKET')){if(num(v)&&v>0&&v<1e7&&tick(v)>0){const prev=draft[k];draft[k]=tick(v);ASJRLogs.log('LOCAL PRICE',k.toUpperCase()+' '+fmt(prev)+' → '+fmt(draft[k]));}else{$('draftStatus').textContent='Invalid '+k.toUpperCase()+' price — previous value restored.';}}syncDraft();};
$('cancelDraft').onclick=()=>{if(!paperView?.busy)discardDraft('Local draft cancelled. No new order sent.');};
$('okDraft').onclick=async()=>{ASJRLogs.log('CLICK','OK');if(!draft||draft.uncertain||!canDraft()||drag)return;const {entry,tp,sl,side}=draft;if(![entry,tp,sl].every(p=>num(p)&&p>0)||(side==='BUY'?!(sl<entry&&entry<tp):!(tp<entry&&entry<sl))){$('draftStatus').textContent='Invalid ENTRY/TP/SL order.';return;}if(!paperView?.canOpen()){$('draftStatus').textContent=paperView?.openBlockReason()||'Execution unavailable — no order sent. Draft retained.';paperView?.openLogBlocked($('draftStatus').textContent);return;}const submitted=draft;const ok=await paperView.submit(submitted);if(ok&&draft===submitted)discardDraft('Paper request processed — see Order activity below.');else if(draft===submitted){$('draftStatus').textContent='Order not confirmed — see Order activity below.';syncDraft();}};


// Keep click targets alive while live prices/status update. Rebuild only when
// the actual roster changes, not on every quote or age update.
function paintWatchlist(state=stateForNavigation()){
 if(!state)return;const rowsEl=$('watchRows'),data=state.watch_rows||((state.watchlist||[]).map(s=>({symbol:s,mode:'ticks',enabled:state.enabled?.[s]!==false,price:s===state.symbol?ASJRChartCore.mark(state)?.price:null,change_pct:null,status:state.enabled?.[s]===false?'DISABLED':state.active?.includes(s)?'Active':'Waiting'})));
 const roster=JSON.stringify(data.map(r=>[r.mode,r.symbol]));
 if(rowsEl.dataset.roster!==roster){
  rowsEl.dataset.roster=roster;rowsEl.replaceChildren();
  for(const [mode,label] of [['ticks','PRIMARY · TICK DATA'],['candles','SECONDARY · 1m CANDLES']]){
   const group=document.createElement('div');group.className='watch-group';group.textContent=label;rowsEl.append(group);
   const list=data.filter(r=>r.mode===mode);
   if(!list.length){const note=document.createElement('small');note.className='watch-note';note.textContent=mode==='candles'?'No secondary tickers configured':'No primary tickers';rowsEl.append(note);}
   for(const r of list){const button=document.createElement('button'),name=document.createElement('strong'),price=document.createElement('span'),status=document.createElement('small');button.type='button';button.className='watch-row';button.dataset.symbol=r.symbol;name.textContent=r.symbol;button.append(name,price,status);button.onclick=()=>selectTicker(r.symbol);rowsEl.append(button);}
  }
 }
 const lookup=new Map(data.map(r=>[r.symbol,r]));
 for(const button of rowsEl.querySelectorAll('.watch-row')){
  const r=lookup.get(button.dataset.symbol);if(!r)continue;
  button.setAttribute('aria-current',String(r.symbol===navigationSymbol()));
  button.disabled=selecting||!!paperView?.busy;
  const price=fmt(r.price),detail=r.status+(num(r.change_pct)?' · '+(r.change_pct>0?'+':'')+fmt(r.change_pct)+'% ~':'')+(num(r.age)?' · '+Math.round(r.age)+'s':'')+(r.mode==='candles'?' · 1m':'');
  button.title=r.change_basis||'Prior session change unavailable';
  if(button.children[1].textContent!==price)button.children[1].textContent=price;
  if(button.children[2].textContent!==detail)button.children[2].textContent=detail;
 }
}
function switchMiddle(tab){const watch=tab==='watch';$('middleWatch').hidden=!watch;$('middleTrade').hidden=watch;$('watchTab').setAttribute('aria-selected',String(watch));$('tradeTab').setAttribute('aria-selected',String(!watch));save('middleTab',tab);}
$('watchTab').onclick=()=>switchMiddle('watch');$('tradeTab').onclick=()=>switchMiddle('trade');switchMiddle(get('middleTab','watch')==='trade'?'trade':'watch');
function syncTicker(){const nav=state||navigationState;if(!nav){navigationControls();return;}const sel=$('ticker'),symbols=[...new Set([...(nav.watchlist||[]),...(nav.watch_rows||[]).map(r=>r.symbol),nav.symbol,nav.selected,awaitingTicker].filter(Boolean))];const key=JSON.stringify(symbols.map(s=>[s,!!disabledTicker(s)]));if(sel.dataset.key!==key){sel.replaceChildren();for(const s of symbols){const opt=document.createElement('option');opt.value=s;opt.textContent=s+(disabledTicker(s)?' (disabled)':'');sel.append(opt);}sel.dataset.key=key;}if(!selecting)sel.value=navigationSymbol();navigationControls();}
function readoutPairs(el,fields){
 const key=fields.map(f=>f[0]).join('|');
 if(el.dataset.fields!==key){el.replaceChildren();for(const [label] of fields){const pair=document.createElement('span'),name=document.createElement('span'),value=document.createElement('span');pair.className='readout-pair';name.className='readout-label';name.textContent=label+' ';value.className='readout-value';pair.append(name,value);el.append(pair);}el.dataset.fields=key;}
 fields.forEach((f,i)=>{const value=el.children[i].lastElementChild;if(value.textContent!==f[1])value.textContent=f[1];value.dataset.sign=f[2]||'neutral';});
}
function candleReadout(id,bars){
 const el=$(id+'Readout'),selected=bars.find(b=>b.time===picked[id]),b=selected||bars.at(-1);if(!selected)delete picked[id];
 const stamp=(selected?'Selected':'Latest')+' · '+(b?.period_key?b.period_key+' · available minutes '+count(b.minute_count):num(b?.time)?new Date((b.sourceTime??b.time)*1000).toLocaleString('en-GB',{timeZone:'Europe/London'})+' UK':'—'),info=el.querySelector('.bar-info');
 if(info.textContent!==stamp)info.textContent=stamp;
 const change=num(b?.open)&&num(b?.close)?b.close-b.open:null,sign=v=>num(v)?(v>0?'+':'')+fmt(v):'—',tone=v=>num(v)&&v!==0?(v>0?'positive':'negative'):'neutral';
 const ohlc=['open','high','low','close'].map((k,i)=>['OHLC'[i],fmt(b?.[k]),k==='close'?tone(change):'neutral']);
 const flow=[['Chg',sign(change)+' pts / '+(num(change)&&b.open!==0?sign(change/b.open*100)+'%':'—'),tone(change)],['Vol',count(b?.volume)]];if(state?.data_mode!=='candles')flow.push(['Δ',sign(b?.delta),tone(b?.delta)],['Unknown',count(b?.unknown)]);
 if(id==='footprint'){
 if(state?.data_mode!=='candles'&&analysisSettings.stats&&panelTf[id]<1440&&panels[id]?.mode!=='renko'){const t=ASJRChartCore.analysis.stats(b);flow.push(['Δ%',num(t?.deltaPct)?sign(t.deltaPct)+'%':'—',tone(t?.deltaPct)],['B/S',t?.oneSided?'Buy only':num(t?.ratio)?fmt(t.ratio)+'×':'—'],['Captured',num(t?.coverage)?fmt(t.coverage)+'%':'—']);}
 readoutPairs(el.querySelector('.ohlc'),ohlc);
 readoutPairs(el.querySelector('.flow-info'),flow.concat(b?.reviewed_repair_minutes?[['Source','reviewed repair']]:[]));
 }else{
 el.querySelector('.ohlc').textContent=ohlc.map(f=>f[0]+' '+f[1]).join('  ');
 el.querySelector('.flow-info').textContent=flow.map(f=>f[0]+' '+f[1]).join(' · ')+(b?.reviewed_repair_minutes?' · reviewed repair':'');
 }
}
for(const b of document.querySelectorAll('[data-candle]'))b.onclick=()=>{const id=b.dataset.candle,p=panels[id],bars=p?.bars||[],step=Number(b.dataset.step);if(!bars.length)return;if(!step){p.select(null);return;}const ix=bars.findIndex(b=>b.time===picked[id]),i=ix<0?bars.length-1:ix;p.select(bars[Math.max(0,Math.min(bars.length-1,i+step))].time);};
function connect(){
 if(closed)return;
 lastMessage=Date.now();status('Connecting…');
 const frames=requestedFrames(),socket=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/api/v2/stream?frames='+frames.join(',')+'&account=1&history='+historyLimit);
 ws=socket;const sequences=new Map();
 for(const m of frames)if(!sameInstrument(frameStates.get(m),state))frameWaiting.add(m);
 socket.onmessage=e=>{if(ws!==socket)return;try{
  const m=JSON.parse(e.data),tf=m.timeframe;
  if(m.type==='account'){if(!selecting)paperView?.acceptAccount(m);return;}
  if(!frames.includes(tf))throw Error('Unexpected timeframe');
  lastMessage=Date.now();
  if(m.type==='snapshot'||m.type==='patch'){
   const next=ASJRStream.apply(sequences.get(tf)||null,m);
   if(next.data.timeframe!==tf)throw Error('Timeframe mismatch');
   sequences.set(tf,next);
   if(selecting)return;
   if(awaitingTicker&&next.data.symbol!==awaitingTicker&&Date.now()-awaitingSince<15000){status('Waiting for selected ticker…');return;}
   const wasWaiting=frameWaiting.has(tf),wasHistoryPending=historyPending;
   frameStates.set(tf,next.data);frameWaiting.delete(tf);if(historyPending&&!frames.some(m=>frameWaiting.has(m)))historyPending=false;
   let identityChanged=false;
   if(tf===panelTf.footprint){
    awaitingTicker=null;
    if(!sameInstrument(state,next.data)){identityChanged=true;if(state){resetSelection();paperView?.invalidate();}}
    state=next.data;stale=!ASJRChartCore.mark(state)?.fresh;delay=1000;
    status(disabledTicker(state.symbol)?'DISABLED — Historical data only':stale?'Data stale / waiting'+(state.source_error_code?' · IBKR '+state.source_error_code:''):'Receiving');
   }
   // Watchlist/account-adjacent-only patches must not redraw chart graphics.
   const metaOnly=m.type==='patch'&&!m.bars&&!wasWaiting&&
    [...Object.keys(m.set||{}),...(m.remove||[])].every(k=>['watch_rows','multi_ticker','candle_health','trade_ready'].includes(k));
   dirty(identityChanged?chartIds:metaOnly?[]:panelsForFrame(tf),tf===panelTf.footprint||identityChanged||wasHistoryPending!==historyPending);
  }else if(m.type==='waiting'){
   frameWaiting.add(tf);
   if(tf===panelTf.footprint){stale=true;status(disabledTicker()?'DISABLED — Historical data only':'API waiting — retrying');if(!state)refreshNavigation();}
   for(const id of panelsForFrame(tf))renderPanelHeader(id);if(tf===panelTf.footprint&&state)renderWorkspace();historyButtons();
  }else if(m.type==='heartbeat'){
   if(sequences.get(tf)?.revision!==m.revision)throw Error('Heartbeat mismatch');
  }else throw Error('Invalid stream message');
 }catch{stale=true;for(const t of frames)frameWaiting.add(t);status('Invalid feed — reconnecting');socket.close();}};
 socket.onclose=()=>{if(ws!==socket||closed)return;historyPending=false;paperView?.invalidate(true);stale=true;for(const t of frames)frameWaiting.add(t);for(const id of chartIds)renderPanelHeader(id);if(state)renderWorkspace();status('Disconnected — retrying');if(!state)refreshNavigation();clearTimeout(timer);timer=setTimeout(connect,delay+Math.floor(Math.random()*500));delay=Math.min(60000,delay*2);};
 socket.onerror=()=>socket.close();
}
ASJRLogs.init(()=>state?.symbol);paperView=ASJRPaperView.init(()=>state,()=>draft,()=>stale||!ASJRChartCore.mark(state||{})?.fresh,(event,detail)=>ASJRLogs.log(event,detail),renderTrading);orderHandles=ASJROrderHandles.create($('workingOrderLayer'),paperView,v=>paperView.setDragging(v));draftHandles=ASJROrderHandles.createDraft($('draftOrderLayer'),visibleDraft,()=>!!draft&&!draft.uncertain&&!draft.handoff&&canDraft(),()=>ASJRChartCore.mark(state||{})?.price,syncDraft,v=>{drag=v;syncDraft();});workspaceTools=ASJRWorkspaceTools.init(id=>panelState(id),id=>panels[id],id=>picked[id],()=>{if(draft)discardDraft('Watchlist changed. Rechecking data.');stale=true;paperView?.invalidate();if(state)renderTrading();status('Watchlist saved — waiting for shared feed');});try{bootPanels();}catch(e){status('Chart library unavailable');$('coverage').textContent='Existing V1 chart library required. Preview cannot start.';throw e;}document.addEventListener('visibilitychange',()=>{if(!document.hidden){for(const panel of Object.values(panels))panel.schedule();if(state)renderWorkspace();}});setInterval(()=>{if(state&&!document.hidden){const mark=ASJRChartCore.mark(state);if(!mark?.fresh&&!stale){stale=true;status(disabledTicker(state.symbol)?'DISABLED — Historical data only':'Data stale — last trade expired');renderWorkspace();$('buyDraft').disabled=$('sellDraft').disabled=$('okDraft').disabled=true;} $('lastPrice').textContent=(stale?'Stale last ':'Last ')+fmt(mark?.price)+(mark?.fresh&&!stale?' · '+mark.label:'');for(const id of chartIds)renderPanelHeader(id);renderOrderLayers();}},1000);setInterval(()=>{if(!closed&&ws&&lastMessage&&Date.now()-lastMessage>15000){lastMessage=0;ws.close();}},5000);window.addEventListener('pagehide',()=>{closed=true;clearTimeout(timer);ws?.close();});window.addEventListener('pageshow',e=>{if(e.persisted){closed=false;lastMessage=0;connect();}});connect();refreshNavigation();
