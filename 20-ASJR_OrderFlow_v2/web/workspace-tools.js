"use strict";
const ASJRWorkspaceTools=(()=>{
 const finite=Number.isFinite, qty=n=>finite(n)?n.toLocaleString("en-GB",{maximumFractionDigits:2}):"—", signed=n=>finite(n)?(n>0?"+":"")+qty(n):"—";
 function ladder(s){
  if(s.data_mode==="candles")return [];
  const step=s.volume_unit==="contracts"?.25:.01,q=s.tape?.quote,mark=s.bars?.at(-1)?.close,mid=q&&finite(q.bid)&&finite(q.ask)&&q.bid>0&&q.bid<=q.ask?(q.bid+q.ask)/2:mark;
  if(!finite(mid))return [];
  const valid=q&&finite(q.bid)&&finite(q.ask)&&q.bid>0&&q.ask>=q.bid,center=Math.round(mid/step),bid=valid&&finite(q.bid_size)&&q.bid_size>=0?Math.round(q.bid/step):null,ask=valid&&finite(q.ask_size)&&q.ask_size>=0?Math.round(q.ask/step):null;
  return Array.from({length:25},(_,i)=>{const k=center+12-i;return {price:k*step,bid:k===bid?q.bid_size:null,ask:k===ask?q.ask_size:null,mark:finite(mark)&&Math.round(mark/step)===k};});
 }
 function review(s,bar,renko,core){
  const fmt=core.formatPrice,t=renko?null:core.vp.totals(bar),mes=s.symbol==="MES"&&s.volume_unit==="contracts";
  return {totals:t,footprint:t?[...t.rows].sort((a,b)=>b.cents-a.cents).map(r=>[fmt(r.cents/100),qty(r.sell),qty(r.buy),qty(r.unknown),signed(r.buy-r.sell)]):[["Unavailable","—","—","—","—"]],ranges:core.vp.ranges(core.levels(s)).map(r=>[r.upper+" → "+r.lower,fmt(r.hi)+" → "+fmt(r.lo),qty(r.distance),mes?((Number.isInteger(r.distance/.25)?"":"~")+qty(r.distance/.25)):"—",mes?"$"+fmt(r.distance*5):"—"]),nodes:core.vp.nodes(s.profile,Number(s.bin_cents)).slice(0,100).map(r=>[r.kind,fmt(r.price),qty(r.volume),fmt(r.ratio)+"×"])};
 }
 if(typeof document==="undefined")return {ladder,review};
 const by=id=>document.getElementById(id);
 function cells(id,rows){const body=by(id);body.replaceChildren();for(const values of rows){const tr=document.createElement("tr");for(const v of values){const td=document.createElement("td");td.textContent=v;tr.append(td);}body.append(tr);}}
 function initWatchlist(onSaved){
  const d=by("tickerDialog"),form=by("tickerForm"),input=by("newTicker"),message=by("tickerMessage"),list=by("tickerEntries");let pending=false,saved=null,multi=null,poll=null,loaded=false,polling=false,generation=0,lastBackfill=null,lastAdd=null;
  function feedback(text,tone="info"){message.textContent=text;message.dataset.tone=tone;}
  function addFeedback(){
   if(!lastAdd)return;
   const state=multi?.add_jobs?.[lastAdd];
   const saved=multi?.registry?.secondary?.some(e=>e.instrument.symbol===lastAdd);
   if(saved){feedback(lastAdd+" · Added to registry; live feed readiness is shown in its row","success");return;}
   const labels={QUEUED:"Queued for IBKR qualification",QUALIFYING:"Qualifying contract with IBKR",FAILED:"Qualification failed — ticker not added"};
   feedback(lastAdd+" · "+(labels[state]||"Result not confirmed — check registry"),state==="FAILED"||!state?"warning":"info");
  }
  function backfillFeedback(){
   if(!lastBackfill)return;
   const job=multi?.backfill?.[lastBackfill];
   if(!job){feedback(lastBackfill+" · Recovery check accepted; execution status unavailable on this server.");return;}
   const labels={"RUNNING":"Fetching historical candles from IBKR","QUEUED":"Queued — waiting for shared historical scheduler","RETRY WAIT":"Retry scheduled — awaiting next eligible request","SAVING":"Saving received candles","NO QUEUED GAPS":"Check finished — no queued gaps (not a full coverage guarantee)","WAITING FOR CALENDAR":"Waiting for broker session calendar","NO CLOSED WINDOW":"No closed session window to recover","WORKER STOPPED":"Historical worker stopped — not running","PAUSED":"Historical importer paused — not running","BLOCKED":"Recovery blocked — inspect importer health","DISABLED":"Ticker disabled — not running"};
   const tone=["WORKER STOPPED","BLOCKED","DISABLED","PAUSED"].includes(job.status)?"warning":job.status==="NO QUEUED GAPS"?"success":"info";
   feedback(lastBackfill+" · "+(labels[job.status]||job.status)+(job.windows>0?" · "+job.windows+" window(s) pending":""),tone);
  }
  function row(parent,s,enabled,mode,status){
   const node=document.createElement("div"),name=document.createElement("strong"),flag=document.createElement("small"),b=document.createElement("button");node.className="ticker-entry";name.textContent=s;flag.textContent=status;flag.className="ticker-status";flag.dataset.state=!enabled?"off":/^(LIVE|Receiving)$/i.test(status)?"live":"other";b.type="button";b.className="ticker-toggle";b.textContent=enabled?"Disable":"Enable";b.disabled=pending;
   b.onclick=()=>save(multi?{action:mode==="ticks"?"primary":"secondary",symbol:s,enabled:!enabled,revision:multi.registry.revision}:{symbol:s,enabled:!enabled});
   const actions=document.createElement("div");actions.className="ticker-row-actions";actions.append(b);node.append(name,flag,actions);
   if(multi&&mode==="candles"){const back=document.createElement("button"),remove=document.createElement("button");back.type=remove.type="button";back.textContent="Backfill";back.disabled=pending||!enabled;back.onclick=()=>save({action:"backfill",symbol:s,revision:multi.registry.revision});remove.textContent="Remove";remove.disabled=pending||!multi.remove_available;remove.title="Broker must verify no position or order";remove.onclick=()=>{if(confirm("Remove "+s+" from watchlist? Historical candles are retained."))save({action:"remove",symbol:s,revision:multi.registry.revision});};remove.className="ticker-remove";actions.append(back,remove);}
   parent.append(node);
  }
  const primarySymbols=["MES","COHR","MNQ"],primary=by("primaryTickerEntries"),secondary=by("secondaryTickerEntries"),secondaryNote=by("secondaryTickerNote");
  function empty(parent,t){const el=document.createElement("p");el.className="ticker-empty";el.textContent=t;parent.append(el);}
  function paint(){
   primary.replaceChildren();secondary.replaceChildren();
   const r=multi?.registry,lookup=s=>multi?.watch_rows?.find(x=>x.symbol===s)?.status||"Waiting";
   const ready=!!r||!!saved,known=saved?.watchlist||[],legacySecondary=known.filter(s=>!primarySymbols.includes(s));
   by("primaryTickerCount").textContent=r?r.primary.filter(p=>p.enabled).length+"/2 enabled":saved?primarySymbols.filter(s=>saved.desired?.includes(s)).length+"/2 requested":"—";
   by("secondaryTickerCount").textContent=r?r.secondary.length+"/"+r.secondary_capacity+" saved":saved?legacySecondary.length+" saved":"—";
   by("tickerScope").textContent="Disabling a data feed does not cancel orders.";
   const canAdd=!!r&&r.secondary.length+Object.values(multi.add_jobs||{}).filter(s=>s==="QUEUED"||s==="QUALIFYING").length<r.secondary_capacity;
   secondaryNote.textContent=!ready?"Loading ticker settings…":!r?"Secondary candle service is not active. Existing saved tickers are listed above.":!canAdd?"Secondary capacity reached.":"US stocks and ETFs · 1-minute candles.";
   input.disabled=pending||!loaded||!canAdd;by("saveTicker").disabled=pending||!loaded||!canAdd;
   if(r){
    for(const p of r.primary)row(primary,p.symbol,p.enabled,"ticks",lookup(p.symbol));
    if(!r.secondary.length)empty(secondary,"No secondary tickers added.");
    for(const p of r.secondary)row(secondary,p.instrument.symbol,p.enabled,"candles",lookup(p.instrument.symbol));
    for(const [s,status] of Object.entries(multi.add_jobs||{}))if(status!=="ADDED")empty(secondary,s+" · "+status);
   }else if(saved){
    const status=s=>saved.enabled?.[s]===false?"Disabled":saved.active?.includes(s)?"Active":saved.desired?.includes(s)?"Requested":"Queued";
    for(const s of primarySymbols){if(known.includes(s))row(primary,s,saved.enabled?.[s]!==false,"ticks",status(s));else empty(primary,s+" · Not configured");}
    if(!legacySecondary.length)empty(secondary,"No secondary tickers added.");
    for(const s of legacySecondary){const node=document.createElement("div"),name=document.createElement("strong"),flag=document.createElement("small");node.className="ticker-entry";name.textContent=s;flag.className="ticker-status";flag.textContent=status(s)+" · candle service unavailable";node.append(name,flag);secondary.append(node);}
   }else{empty(primary,"Loading…");empty(secondary,"Loading…");}
  }
  function lock(v){pending=v;by("cancelTicker").disabled=v;paint();}
  async function request(path,payload){const ctl=new AbortController(),timer=setTimeout(()=>ctl.abort(),payload?.action==="remove"?30000:10000);try{const r=await fetch(path,payload?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload),signal:ctl.signal}:{cache:"no-store",signal:ctl.signal});const x=await r.json();if(!r.ok)throw Error(typeof x.detail==="string"?x.detail:"Watchlist unavailable");return x;}finally{clearTimeout(timer);}}
  async function refreshMulti(){const epoch=generation,x=await request("/api/v2/tickers");if(epoch!==generation||!d.open)return false;if(x.available){if((!pending||!loaded)&&(!multi||x.registry.revision>=multi.registry.revision)){multi=x;paint();if(!pending){if(lastBackfill)backfillFeedback();else if(lastAdd)addFeedback();}}return true;}return false;}
  async function save(payload){if(pending||!loaded)return;++generation;lastBackfill=null;lastAdd=null;lock(true);const action=payload.action==="backfill"?"Backfill":payload.action==="add"?"Add":payload.action==="remove"?"Remove":payload.enabled?"Enable":"Disable";feedback(payload.symbol+" · "+action+" request in progress…");try{if(multi){multi=await request("/api/v2/tickers",payload);if(payload.action==="remove")onSaved?.(multi);if(payload.action==="backfill"){lastBackfill=payload.symbol;backfillFeedback();}else if(payload.action==="add"){lastAdd=payload.symbol;addFeedback();}else{
    const entries=payload.action==="primary"?multi.registry.primary:multi.registry.secondary;
    const entry=entries.find(e=>(e.symbol||e.instrument?.symbol)===payload.symbol);
    const verified=payload.action==="remove"?!entry:entry?.enabled===payload.enabled;
    feedback(payload.symbol+" · "+(verified?(payload.action==="remove"?"Removed from registry; history retained":payload.enabled?"Enabled in registry; feed status shown below":"Disabled in registry; existing orders unchanged"):"Registry change not confirmed"),verified?"success":"warning");
   }}else{saved=await request("/api/watchlist",payload);if(!Array.isArray(saved.watchlist))throw Error("Watchlist unavailable");if(Object.hasOwn(payload,"enabled"))onSaved?.(saved);message.textContent="Saved · existing collector owns subscriptions";}input.value="";}catch(e){feedback(payload.symbol+" · Request not confirmed: "+String(e)+" · verify current watchlist before retrying","warning");}finally{lock(false);}}
  by("addTicker").onclick=async()=>{if(pending)return;++generation;form.reset();saved=null;multi=null;loaded=false;lastBackfill=null;lastAdd=null;d.showModal();lock(true);message.textContent="Loading…";try{if(!await refreshMulti()){saved=await request("/api/watchlist");if(!Array.isArray(saved.watchlist))throw Error("Watchlist unavailable");}loaded=true;message.textContent="";}catch(e){message.textContent=String(e);}finally{lock(false);}clearInterval(poll);poll=setInterval(async()=>{if(d.open&&multi&&!pending&&!polling){polling=true;try{await refreshMulti();}catch{if(lastBackfill||lastAdd)feedback((lastBackfill||lastAdd)+" · Unable to refresh status; last result is not current","warning");}finally{polling=false;}}},3000);};
  by("cancelTicker").onclick=()=>{if(!pending)d.close();};d.addEventListener("cancel",e=>{if(pending)e.preventDefault();});d.addEventListener("close",()=>{++generation;clearInterval(poll);poll=null;});
  form.onsubmit=e=>{e.preventDefault();if(!loaded||pending)return;const symbol=input.value.trim().toUpperCase();if(!/^[A-Z][A-Z0-9.]{0,9}$/.test(symbol)){message.textContent="Enter one US ticker";return;}if(multi){if(multi.registry.primary.some(p=>p.symbol===symbol)||multi.registry.secondary.some(p=>p.instrument.symbol===symbol)){message.textContent="Already saved";return;}save({action:"add",symbol,revision:multi.registry.revision});return;}message.textContent="Secondary candle service is not active.";};
 }
 function init(getState,getPanel,getSelected,onSaved){
  let active="footprint";const dialog=by("reviewDialog"),fmt=ASJRChartCore.formatPrice;
  function refreshReview(){if(!dialog.open)return;const s=getState(active),p=getPanel(active);if(!s||!p){by("reviewSummary").textContent="Waiting for data";by("reviewCoverage").textContent="";for(const id of ["reviewFootprint","reviewRanges","reviewNodes"])cells(id,[]);return;}const b=p.bars.find(b=>b.time===getSelected(active))||p.bars.at(-1),renko=p.mode==="renko",scope=ASJRChartCore.sessionScope(s,b?.period_day??b?.sourceTime??b?.time),r=review(scope,b,renko,ASJRChartCore),t=r.totals;if(scope.reference_target_day!==s.reference_target_day)r.nodes=[];by("reviewSummary").textContent=s.symbol+" · "+(b?new Date((b.sourceTime??b.time)*1000).toLocaleString("en-GB",{timeZone:"Europe/London"})+" UK · O "+fmt(b.open)+" H "+fmt(b.high)+" L "+fmt(b.low)+" C "+fmt(b.close):"No candle")+(renko?" · Renko": " · Vol "+qty(b?.volume)+" Δ "+signed(t?.delta)+" Buy "+qty(t?.buy)+" Sell "+qty(t?.sell)+" Unknown "+qty(t?.unknown));by("reviewCoverage").textContent=(scope.reference_target_day!==s.reference_target_day?"Historical session summary "+scope.reference_target_day+" (not replay) · ":"")+(renko?"Synthetic bricks: no per-brick footprint.":!t?"No captured footprint; missing is not zero.":"Captured "+qty(t.volume)+" / bar volume "+qty(b?.volume)+" · "+(t.volume===b.volume?"volumes agree; coverage not certified":"partial or inconsistent coverage")+" · inferred side · "+s.status+(b?.reviewed_repair_minutes?" · reviewed historical replacement":""));cells("reviewFootprint",r.footprint);cells("reviewRanges",r.ranges);cells("reviewNodes",r.nodes);}
  document.querySelectorAll("[data-review]").forEach(b=>b.onclick=()=>{active=b.dataset.review;if(!dialog.open)dialog.showModal();refreshReview();});by("closeReview").onclick=()=>dialog.close();
  function move(step){const p=getPanel(active),bars=p?.bars||[];if(!bars.length)return;if(step===0)p.select(null);else{const ix=bars.findIndex(b=>b.time===getSelected(active)),i=ix<0?bars.length-1:ix;p.select(bars[Math.max(0,Math.min(bars.length-1,i+step))].time);}refreshReview();}
  by("reviewPrev").onclick=()=>move(-1);by("reviewNext").onclick=()=>move(1);by("reviewLatest").onclick=()=>move(0);
  initWatchlist(onSaved);
  // Read the actual server mode; selecting a requested mode is not activation.
  const modeDialog=by("tradingModeDialog"),modeChoice=by("requestedTradingMode"),modeStatus=by("activeTradingMode"),modeResult=by("tradingModeResult"),modeCheck=by("validateTradingMode");
  let modeBusy=false;
  async function modeRequest(path,data){
   const ctl=new AbortController(),timer=setTimeout(()=>ctl.abort(),30000);
   try{const r=await fetch(path,data?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data),signal:ctl.signal}:{cache:"no-store",signal:ctl.signal});const result=await r.json();if(!r.ok)throw Error("Mode validation unavailable");return result;}finally{clearTimeout(timer);}
  }
  function showMode(r){modeStatus.textContent="Active mode: "+r.active_mode+(r.paper_enabled?" · PAPER execution enabled":" · execution disabled");}
  function modeLock(v){modeBusy=v;modeChoice.disabled=modeCheck.disabled=by("closeTradingMode").disabled=v;}
  by("openTradingMode").onclick=async()=>{
   if(modeBusy)return;
   modeChoice.value="PAPER";modeStatus.textContent="Checking server mode…";modeResult.textContent="Choose a mode and validate; no connection is switched.";
   modeDialog.showModal();modeLock(true);
   try{showMode(await modeRequest("/api/v2/trading-mode"));}catch{modeStatus.textContent="Active mode: unknown";modeResult.textContent="Server mode unavailable.";}finally{modeLock(false);}
  };
  modeChoice.onchange=()=>{modeResult.textContent="Validation required. Current mode is unchanged.";};
  modeCheck.onclick=async()=>{
   if(modeBusy)return;modeLock(true);modeResult.textContent="Validating…";
   try{const r=await modeRequest("/api/v2/trading-mode/validate",{mode:modeChoice.value});showMode(r);modeResult.textContent=r.valid?"PAPER account verified, flat, no working or unresolved orders. Mode unchanged.":"Blocked: "+(r.blockers||["Validation unavailable"]).join(" · ");}catch{modeResult.textContent="Validation unavailable. Mode unchanged.";}finally{modeLock(false);}
  };
  by("closeTradingMode").onclick=()=>{if(!modeBusy)modeDialog.close();};
  modeDialog.addEventListener("cancel",e=>{if(modeBusy)e.preventDefault();});

  const clock=()=>{by("ukClock").textContent=new Date().toLocaleTimeString("en-GB",{timeZone:"Europe/London",hour12:false})+" UK";};clock();setInterval(()=>{if(!document.hidden)clock();},1000);
  return {refreshReview};
 }
 return {init,ladder,review};
})();
if(typeof module!=="undefined")module.exports=ASJRWorkspaceTools;
