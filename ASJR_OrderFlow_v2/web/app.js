'use strict';
const $=id=>document.getElementById(id), storage=key=>'asjr.mckv2.'+key;
const get=(key,fallback)=>{try{return localStorage.getItem(storage(key))||fallback;}catch{return fallback;}};
const save=(key,value)=>{try{localStorage.setItem(storage(key),value);}catch{}};
let draft=null, chartScale=null, drag=null;
const timeframes=[1,5,15,60,240], chartIds=['candle','vwap','footprint'], picked={}, panels={};
let lastVWAPState=null,vwapPoints=[],workspaceTools=null,paperView=null,orderHandles=null;
const validTf=v=>timeframes.includes(Number(v))?Number(v):5;
const panelTf=Object.fromEntries(chartIds.map(id=>[id,validTf(get('tf.'+id,get('tf','5')))]));
const frameStates=new Map(),frameWaiting=new Set();
const requestedFrames=()=>[...new Set(['footprint','candle','vwap'].map(id=>panelTf[id]))];
function sameInstrument(a,b){return !!a&&!!b&&a.symbol===b.symbol&&a.contract===b.contract&&a.day===b.day;}
function panelState(id){const s=frameStates.get(panelTf[id]);return sameInstrument(s,state)?s:null;}
function panelStale(id){const s=panelState(id);return !s||frameWaiting.has(panelTf[id])||!ASJRChartCore.mark(s)?.fresh;}
let selecting=false, awaitingTicker=null, awaitingSince=0;
const tfName=m=>m===60?'1H':m===240?'4H':m+'m';
function resetSelection(){orderHandles?.cancel();orderHandles?.paint(null,[]);chartScale=null;for(const id of chartIds){delete picked[id];panels[id]?.clear();}}
function tfButtons(){for(const b of document.querySelectorAll('[data-tf]'))b.setAttribute('aria-pressed',String(chartIds.every(id=>panelTf[id]===Number(b.dataset.tf))));for(const e of document.querySelectorAll('[data-panel-tf]'))e.value=String(panelTf[e.dataset.panelTf]);}
tfButtons();
let state=null, stale=true, pending=false, ws=null, timer=null, delay=1000, closed=false, lastMessage=0;
function dirty(){if(!pending){pending=true;requestAnimationFrame(()=>{pending=false;render();});}}
function status(text){if($('status').textContent!==text){$('status').textContent=text;ASJRLogs.log('FEED',text);}}
function restartFeed(){stale=true;state=null;frameStates.clear();frameWaiting.clear();lastVWAPState=null;vwapPoints=[];resetSelection();workspaceTools?.refreshReview();paperView?.invalidate();$('ticker').disabled=true;$('buyDraft').disabled=$('sellDraft').disabled=$('okDraft').disabled=true;for(const id of chartIds){panels[id]?.clear();$(id+'Tf').textContent=tfName(panelTf[id])+' · waiting';$(id+'Readout').querySelector('.bar-info').textContent='Waiting for data';$(id+'Readout').querySelector('.ohlc').textContent='O — H — L — C —';$(id+'Readout').querySelector('.flow-info').textContent='Δ —';}rows('quoteRows',[]);rows('tape',[]);$('quoteState').textContent='Waiting';$('coverage').textContent='Waiting for matching market data';$('instrument').textContent='Awaiting feed';$('lastPrice').textContent='Last —';clearTimeout(timer);const previous=ws;ws=null;previous?.close();delay=1000;connect();}
function changeFrames(ids,m){if(!timeframes.includes(m)||selecting||paperView?.busy||ids.every(id=>panelTf[id]===m)){tfButtons();return;}if(draft&&!confirm('Discard the unsent local draft?')){tfButtons();return;}discardDraft('Timeframe changed.');for(const id of ids){panelTf[id]=m;save('tf.'+id,String(m));}tfButtons();restartFeed();}
for(const b of document.querySelectorAll('[data-tf]'))b.onclick=()=>changeFrames(chartIds,Number(b.dataset.tf));
for(const e of document.querySelectorAll('[data-panel-tf]'))e.onchange=()=>changeFrames([e.dataset.panelTf],Number(e.value));
$('ticker').onchange=async()=>{const symbol=$('ticker').value;if(paperView?.busy){$('ticker').value=state?.symbol||'';return;}if(selecting||!state||symbol===state.symbol)return;const previous=state.symbol;if(draft&&!confirm('Discard the unsent local draft?')){$('ticker').value=previous;return;}selecting=true;$('ticker').disabled=true;stale=true;dirty();status('Selecting '+symbol+'…');try{const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),8000);try{const response=await fetch('/api/select',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({symbol}),signal:controller.signal});if(!response.ok||(await response.json()).selected!==symbol)throw Error('Selection not confirmed');}finally{clearTimeout(timeout);}discardDraft('Ticker changed.');awaitingTicker=symbol;awaitingSince=Date.now();restartFeed();}catch{discardDraft('Ticker selection not confirmed.');awaitingTicker=null;restartFeed();status('Selection uncertain — checking current ticker');}finally{selecting=false;if(state)$('ticker').disabled=false;}};
function theme(){document.body.dataset.theme=$('theme').value;const colors=ASJRChartCore.paletteFor($('theme').value,$('scheme').value),p=colors.pos,n=colors.neg;for(const panel of Object.values(panels))panel.setPalette($('theme').value,$('scheme').value);document.body.style.setProperty('--pos',p);document.body.style.setProperty('--neg',n);save('theme',$('theme').value);save('scheme',$('scheme').value);dirty();}
$('theme').value=get('theme','dark');if(!$('theme').value)$('theme').value='dark';$('scheme').value=get('scheme','monk');if(!$('scheme').value)$('scheme').value='monk';$('theme').onchange=$('scheme').onchange=theme;theme();
$('toggleTrade').onclick=()=>{document.body.classList.toggle('hide-trade');dirty();};
const dims={support:['--support',120,0.42],trade:['--trade',110,0.25],quote:['--quote',100,0.35],left:['--left',60,0.8],bottom:['--bottom',40,0.6]};
function size(key,v){document.body.style.setProperty(dims[key][0],v+'px');save(key,v);dirty();}
for(const key of Object.keys(dims)){const v=Number(get(key,''));if(v>0&&v<2000)size(key,v);}
for(const el of document.querySelectorAll('[data-split]')){el.onpointerdown=e=>{if(e.button!==0)return;const key=el.dataset.split, vertical=key==='left'||key==='bottom', start=vertical?e.clientY:e.clientX, target=key==='support'||key==='left'?$('left'):key==='trade'?$('trade'):key==='quote'?$('quote'):$('blotter');const initial=key==='left'?$('left').firstElementChild.getBoundingClientRect().height:vertical?target.getBoundingClientRect().height:target.getBoundingClientRect().width;const span=vertical?innerHeight:innerWidth, sign=key==='quote'||key==='bottom'?-1:1;el.setPointerCapture(e.pointerId);el.onpointermove=ev=>size(key,Math.round(Math.max(dims[key][1],Math.min(span*dims[key][2],initial+sign*((vertical?ev.clientY:ev.clientX)-start)))));el.onpointerup=el.onpointercancel=()=>{el.onpointermove=null;};};}
$('resetLayout').onclick=()=>{for(const key of Object.keys(dims)){document.body.style.removeProperty(dims[key][0]);save(key,'');}document.body.classList.remove('hide-trade');dirty();};
const num=v=>typeof v==='number'&&Number.isFinite(v), fmt=v=>num(v)?v.toFixed(2):'—', count=v=>num(v)?v.toLocaleString('en-GB',{maximumFractionDigits:1}):'—';
function rows(id,values){const body=$(id),key=JSON.stringify(values);if(body.dataset.rows===key)return;body.dataset.rows=key;body.replaceChildren();for(const row of values){const tr=document.createElement('tr');if(row.cls)tr.className=row.cls;for(const v of row.cells){const td=document.createElement('td');td.textContent=v;tr.append(td);}body.append(tr);}}
function bootPanels(){
 $('brick').value=get('brick','2');
 for(const id of chartIds){
  const modeEl=document.querySelector('[data-mode="'+id+'"]'),stored=get('mode.'+id,modeEl.value);
  if(ASJRChartCore.modes.modes.includes(stored))modeEl.value=stored;
  panels[id]=ASJRChartPanel.create($(id+'Target'),$(id),{mode:modeEl.value,vwap:id==='vwap',onSelect:t=>{if(t==null)delete picked[id];else picked[id]=t;if(panelState(id))candleReadout(id,panels[id].bars);workspaceTools?.refreshReview();},onDraw:v=>{if(id==='footprint'){chartScale=v.scale;orderHandles?.paint(v.scale,panels[id].mode==='renko'?[]:paperView?.lines()||[]);}$(id+'Legend').textContent=[v.legend.row,v.legend.mode,v.legend.delta,v.legend.bubbles].filter(Boolean).join(' · ');}});
  panels[id].setMode(modeEl.value,Number($('brick').value));
  panels[id].setPalette($('theme').value,$('scheme').value);
  modeEl.onchange=()=>{if(paperView?.busy){modeEl.value=panels[id].mode;return;}if(id==='footprint'&&draft){if(!confirm('Discard local draft?')){modeEl.value=panels[id].mode;return;}discardDraft('Chart mode changed.');}delete picked[id];save('mode.'+id,modeEl.value);panels[id].setMode(modeEl.value,Number($('brick').value));dirty();};
  document.querySelector('[data-fit="'+id+'"]').onclick=()=>panels[id].fit();
 }
 $('brick').onchange=()=>{const n=Number($('brick').value);if(!num(n)||n<=0||n>10000)$('brick').value='2';save('brick',$('brick').value);for(const id of chartIds){delete picked[id];panels[id].setMode(panels[id].mode,Number($('brick').value));}dirty();};
 $('marketLabels').checked=get('labels','1')==='1';$('marketLabels').onchange=()=>{save('labels',$('marketLabels').checked?'1':'0');dirty();};
}
function render(){if(!state)return;if(draft&&(draft.symbol!==state.symbol||draft.contract!==state.contract))discardDraft('Contract changed — draft discarded.');const enabled=canDraft();$('buyDraft').disabled=$('sellDraft').disabled=!enabled;$('okDraft').disabled=!enabled||!!drag||($('paperArm').checked&&!paperView?.canOpen());$('tradeQty').disabled=!!draft||!!paperView?.busy||state.symbol==='MES';if(state.symbol==='MES')$('tradeQty').value='1';$('instrument').textContent=(state.contract||state.symbol||'—')+' · '+(state.status||'UNKNOWN');syncTicker();const mark=ASJRChartCore.mark(state);$('lastPrice').textContent=(stale||!mark?.fresh?'Stale last ':'Last ')+fmt(mark?.price)+(mark?.fresh&&!stale?' · '+mark.label:'');const vwapState=panelState('vwap');if(vwapState&&(lastVWAPState?.bars!==vwapState.bars||lastVWAPState?.volume_unit!==vwapState.volume_unit)){vwapPoints=ASJRChartCore.capturedVWAP(vwapState);lastVWAPState=vwapState;}for(const id of chartIds){const s=panelState(id),unfresh=panelStale(id);$(id+'Tf').textContent=tfName(panelTf[id])+(id==='vwap'?' · captured-session estimate':'')+(!s?' · waiting':unfresh?' · stale':'');if(!s){panels[id].clear();candleReadout(id,[]);continue;}panels[id].update(s,{stale:unfresh,draft:id==='footprint'?draft:null,brokerLines:id==='footprint'?paperView?.lines()||[]:[],labelsVisible:$('marketLabels').checked,vwap:id==='vwap'?vwapPoints:undefined});candleReadout(id,panels[id].bars);}const tape=state.tape||{},q=tape.quote;$('quoteState').textContent=!q?'No quote':stale||!tape.quote_fresh?'Last captured quote — stale':'Fresh captured L1';rows('quoteRows',ASJRWorkspaceTools.ladder(state).map(r=>({cls:r.mark?'mark':r.bid!==null?'buy':r.ask!==null?'sell':'',cells:[r.bid===null?'':count(r.bid),fmt(r.price),r.ask===null?'':count(r.ask)]})));rows('tape',(tape.trades||[]).map(t=>({cls:t.side,cells:[new Date(t.ts*1000).toLocaleTimeString('en-GB',{timeZone:'Europe/London'}),fmt(t.price),count(t.size),t.side==='buy'?'Buy':t.side==='sell'?'Sell':'?']})));$('coverage').textContent=(state.demo?'SYNTHETIC DEMO — NOT BROKER DATA | ':'')+'D-1: '+(state.previous_session_profile?.coverage||'unavailable')+' | D0: '+(state.current_session_profile?.coverage||'unavailable')+' | '+(state.reference_status||'Reference coverage unavailable')+' | VWAP: captured footprint bins, session estimate only';workspaceTools?.refreshReview();paperView?.update();}
function canDraft(){return panels.footprint?.mode!=='renko'&&!selecting&&!stale&&!paperView?.busy&&state&&ASJRChartCore.mark(state)?.fresh&&!state.demo&&['MES','MNQ','COHR'].includes(state.symbol)&&(state.symbol==='COHR'?state.volume_unit==='shares':state.volume_unit==='contracts'&&typeof state.contract==='string'&&state.contract.length>0)&&num(state.bars?.at(-1)?.close);}
const tick=p=>{const step=state?.volume_unit==='contracts'?.25:.01;return Number((Math.round(p/step)*step).toFixed(2));};
function syncDraft(){if(!draft)return;$('footprint').classList.add('draft-active');for(const k of ['entry','tp','sl']){$(k).step=state?.volume_unit==='contracts'?'0.25':'0.01';$(k).value=String(draft[k]);$(k).disabled=k==='entry'&&draft.kind==='MARKET';}$('draftFields').hidden=false;dirty();}
function discardDraft(message){ASJRLogs.log('LOCAL DRAFT',message);draft=null;drag=null;$('footprint').classList.remove('draft-active');$('draftFields').hidden=true;$('draftStatus').textContent=message;dirty();}
function startDraft(side){if(!canDraft())return;const quantity=state.symbol==='MES'?1:Number($('tradeQty').value);if(!Number.isInteger(quantity)||quantity<1||quantity>100){$('draftStatus').textContent='Quantity must be 1–100';return;}const entry=tick(state.bars.at(-1).close),sign=side==='BUY'?1:-1,risk=state.volume_unit==='contracts'?10:Math.max(.01,tick(entry*.01));draft={symbol:state.symbol,contract:state.contract,side,kind:$('kind').value,quantity,entry,tp:tick(entry+sign*(state.symbol==='MES'?15:risk)),sl:tick(entry-sign*risk)};ASJRLogs.log('LOCAL DRAFT',side+' '+draft.kind+' qty='+quantity+' entry='+draft.entry+' TP='+draft.tp+' SL='+draft.sl+' · no broker order');$('draftStatus').textContent=side+' · drag lines or edit fields';syncDraft();}
$('buyDraft').onclick=()=>startDraft('BUY');$('sellDraft').onclick=()=>startDraft('SELL');$('kind').onchange=()=>{if(draft){draft.kind=$('kind').value;syncDraft();}};
for(const k of ['entry','tp','sl'])$(k).onchange=()=>{const v=Number($(k).value);if(draft&&$(k).value!==''&&num(v)&&v>0&&!(k==='entry'&&draft.kind==='MARKET'))draft[k]=tick(v);syncDraft();};
$('cancelDraft').onclick=()=>{if(!paperView?.busy)discardDraft('Local draft cancelled. No new order sent.');};
$('okDraft').onclick=async()=>{if(!draft||!canDraft()||drag)return;const {entry,tp,sl,side}=draft;if(![entry,tp,sl].every(p=>num(p)&&p>0)||(side==='BUY'?!(sl<entry&&entry<tp):!(tp<entry&&entry<sl))){$('draftStatus').textContent='Invalid ENTRY/TP/SL order.';return;}if(!$('paperArm').checked){discardDraft('Draft validated locally. No order sent.');return;}const submitted=draft;const ok=await paperView.submit(submitted);if(ok&&draft===submitted)discardDraft('Paper request processed — inspect broker outcome.');};
const fc=$('footprint');fc.onpointerdown=e=>{if(!draft||!chartScale||!canDraft()||e.button!==0)return;const yy=e.clientY-fc.getBoundingClientRect().top;const k=['entry','tp','sl'].filter(k=>k!=='entry'||draft.kind!=='MARKET').sort((a,b)=>Math.abs(chartScale.y(draft[a])-yy)-Math.abs(chartScale.y(draft[b])-yy))[0];if(Math.abs(chartScale.y(draft[k])-yy)>12)return;drag={key:k,price:chartScale.price,floor:chartScale.floor};fc.setPointerCapture(e.pointerId);};fc.onpointermove=e=>{if(!drag||!draft||!canDraft())return;const yy=Math.max(8,Math.min(drag.floor-8,e.clientY-fc.getBoundingClientRect().top)),p=tick(drag.price(yy));if(p>0){draft[drag.key]=p;syncDraft();}};fc.onpointerup=fc.onpointercancel=()=>{drag=null;};

function syncTicker(){const sel=$('ticker'),symbols=Array.isArray(state.watchlist)?state.watchlist:[state.symbol];const key=JSON.stringify([symbols,state.enabled||{}]);if(sel.dataset.key!==key){sel.replaceChildren();for(const s of symbols){const opt=document.createElement('option');opt.value=s;opt.textContent=s+(state.enabled?.[s]===false?' (disabled)':'');sel.append(opt);}sel.dataset.key=key;}if(!selecting)sel.value=state.symbol;sel.disabled=selecting||!symbols.length;}
function candleReadout(id,bars){const el=$(id+'Readout'),selected=bars.find(b=>b.time===picked[id]),b=selected||bars.at(-1);if(!selected)delete picked[id];el.querySelector('.bar-info').textContent=(selected?'Selected':'Latest')+' · '+(num(b?.time)?new Date((b.sourceTime??b.time)*1000).toLocaleString('en-GB',{timeZone:'Europe/London'})+' UK':'—');el.querySelector('.ohlc').textContent=['open','high','low','close'].map((k,i)=>'OHLC'[i]+' '+fmt(b?.[k])).join('  ');const change=num(b?.open)&&num(b?.close)?b.close-b.open:null,sign=v=>num(v)?(v>0?'+':'')+v.toFixed(2):'—';el.querySelector('.flow-info').textContent='Chg '+sign(change)+' pts / '+(num(change)&&b.open!==0?sign(change/b.open*100)+'%':'—')+' · Vol '+count(b?.volume)+' · Δ '+sign(b?.delta)+' · Unknown '+count(b?.unknown);}
for(const b of document.querySelectorAll('[data-candle]'))b.onclick=()=>{const id=b.dataset.candle,p=panels[id],bars=p?.bars||[],step=Number(b.dataset.step);if(!bars.length)return;if(!step){p.select(null);return;}const ix=bars.findIndex(b=>b.time===picked[id]),i=ix<0?bars.length-1:ix;p.select(bars[Math.max(0,Math.min(bars.length-1,i+step))].time);};
function connect(){
 if(closed)return;
 lastMessage=Date.now();status('Connecting…');
 const frames=requestedFrames(),socket=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/api/v2/stream?frames='+frames.join(','));
 ws=socket;const sequences=new Map();
 for(const m of frames)frameWaiting.add(m);
 socket.onmessage=e=>{if(ws!==socket)return;try{
  const m=JSON.parse(e.data),tf=m.timeframe;
  if(!frames.includes(tf))throw Error('Unexpected timeframe');
  lastMessage=Date.now();
  if(m.type==='snapshot'||m.type==='patch'){
   const next=ASJRStream.apply(sequences.get(tf)||null,m);
   if(next.data.timeframe!==tf)throw Error('Timeframe mismatch');
   sequences.set(tf,next);
   if(selecting)return;
   if(awaitingTicker&&next.data.symbol!==awaitingTicker&&Date.now()-awaitingSince<15000){status('Waiting for selected ticker…');return;}
   frameStates.set(tf,next.data);frameWaiting.delete(tf);
   if(tf===panelTf.footprint){
    awaitingTicker=null;
    if(state&&!sameInstrument(state,next.data)){resetSelection();paperView?.invalidate();}
    state=next.data;stale=!ASJRChartCore.mark(state)?.fresh;delay=1000;
    status(stale?'Data stale / waiting'+(state.source_error_code?' · IBKR '+state.source_error_code:''):'Receiving');
   }
   dirty();
  }else if(m.type==='waiting'){
   frameWaiting.add(tf);
   if(tf===panelTf.footprint){stale=true;status('API waiting — retrying');}
   dirty();
  }else if(m.type==='heartbeat'){
   if(sequences.get(tf)?.revision!==m.revision)throw Error('Heartbeat mismatch');
  }else throw Error('Invalid stream message');
 }catch{stale=true;for(const t of frames)frameWaiting.add(t);status('Invalid feed — reconnecting');socket.close();}};
 socket.onclose=()=>{if(ws!==socket||closed)return;stale=true;for(const t of frames)frameWaiting.add(t);dirty();status('Disconnected — retrying');clearTimeout(timer);timer=setTimeout(connect,delay+Math.floor(Math.random()*500));delay=Math.min(60000,delay*2);};
 socket.onerror=()=>socket.close();
}
ASJRLogs.init(()=>state?.symbol);paperView=ASJRPaperView.init(()=>state,()=>draft,()=>stale||!ASJRChartCore.mark(state||{})?.fresh,(event,detail)=>ASJRLogs.log(event,detail),dirty);orderHandles=ASJROrderHandles.create($('workingOrderLayer'),paperView,v=>paperView.setDragging(v));workspaceTools=ASJRWorkspaceTools.init(id=>panelState(id),id=>panels[id],id=>picked[id],()=>{discardDraft('Watchlist changed. Rechecking data.');restartFeed();});try{bootPanels();}catch(e){status('Chart library unavailable');$('coverage').textContent='Existing V1 chart library required. Preview cannot start.';throw e;}new ResizeObserver(dirty).observe($('workspace'));for(const id of ['candle','vwap','footprint'])new ResizeObserver(dirty).observe($(id));document.addEventListener('visibilitychange',()=>{if(!document.hidden)dirty();});setInterval(()=>{if(state&&!document.hidden){const mark=ASJRChartCore.mark(state);if(!mark?.fresh&&!stale){stale=true;status('Data stale — last trade expired');dirty();$('buyDraft').disabled=$('sellDraft').disabled=$('okDraft').disabled=true;} $('lastPrice').textContent=(stale?'Stale last ':'Last ')+fmt(mark?.price)+(mark?.fresh&&!stale?' · '+mark.label:'');for(const id of chartIds){const s=panelState(id);if(s){$(id+'Tf').textContent=tfName(panelTf[id])+(id==='vwap'?' · captured-session estimate':'')+(panelStale(id)?' · stale':'');panels[id].schedule();}}}},1000);setInterval(()=>{if(!closed&&ws&&lastMessage&&Date.now()-lastMessage>15000){lastMessage=0;ws.close();}},5000);window.addEventListener('pagehide',()=>{closed=true;clearTimeout(timer);ws?.close();});window.addEventListener('pageshow',e=>{if(e.persisted){closed=false;lastMessage=0;connect();}});connect();
