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
  const d=by("tickerDialog"),form=by("tickerForm"),input=by("newTicker"),message=by("tickerMessage"),list=by("tickerEntries");let pending=false,saved=null,multi=null,poll=null,loaded=false,polling=false,generation=0;
  function row(parent,s,enabled,mode,status){
   const node=document.createElement("div"),name=document.createElement("strong"),flag=document.createElement("small"),b=document.createElement("button");node.className="ticker-entry";name.textContent=s;flag.textContent=status;flag.className="ticker-status";flag.dataset.state=!enabled?"off":/^(LIVE|Receiving)$/i.test(status)?"live":"other";b.type="button";b.className="ticker-toggle";b.textContent=enabled?"Disable":"Enable";b.disabled=pending;
   b.onclick=()=>save(multi?{action:mode==="ticks"?"primary":"secondary",symbol:s,enabled:!enabled,revision:multi.registry.revision}:{symbol:s,enabled:!enabled});
   const actions=document.createElement("div");actions.className="ticker-row-actions";actions.append(b);node.append(name,flag,actions);
   if(multi&&mode==="candles"){const back=document.createElement("button"),remove=document.createElement("button");back.type=remove.type="button";back.textContent="Backfill";back.disabled=pending||!enabled;back.onclick=()=>save({action:"backfill",symbol:s,revision:multi.registry.revision});remove.textContent="Remove";remove.disabled=pending||!multi.remove_available;remove.title="Broker must verify no position or order";remove.onclick=()=>{if(confirm("Remove "+s+" from watchlist? Historical candles are retained."))save({action:"remove",symbol:s,revision:multi.registry.revision});};remove.className="ticker-remove";actions.append(back,remove);}
   parent.append(node);
  }
  function heading(t){const el=document.createElement("div");el.className="multi-ticker-heading";el.textContent=t;list.append(el);}
  function paint(){
   list.replaceChildren();
   by("isFuture").closest("label").hidden=!!multi;
   by("tickerScope").textContent=multi?"US stocks/ETFs · disabling data does not cancel orders.":"Legacy importer active · secondary tickers require SharedData PAPER activation. Disabling a feed does not cancel orders.";by("newTicker").placeholder=multi?"e.g. AAPL or NVDA":"e.g. COIN";by("saveTicker").textContent=multi?"+ Add secondary":"+ Add";by("tickerForm").querySelector(".ticker-add-title").textContent=multi?"Add secondary ticker":"Add watchlist ticker";
   if(multi){const r=multi.registry,lookup=s=>multi.watch_rows?.find(x=>x.symbol===s)?.status||"Waiting";heading("Primary · "+r.primary.filter(x=>x.enabled).length+"/2 active");for(const p of r.primary)row(list,p.symbol,p.enabled,"ticks",lookup(p.symbol));heading("Secondary · "+r.secondary.length+"/"+r.secondary_capacity);if(!r.secondary.length){const empty=document.createElement("p");empty.className="ticker-empty";empty.textContent="No secondary tickers yet. Add a US stock or ETF below.";list.append(empty);}for(const p of r.secondary)row(list,p.instrument.symbol,p.enabled,"candles",lookup(p.instrument.symbol));for(const [s,status] of Object.entries(multi.add_jobs||{}))if(status!=="ADDED")heading(s+" · "+status);return;}
   heading("Existing watchlist · "+(saved?.watchlist?.length||0)+"/5 saved");for(const symbol of saved?.watchlist||[]){const enabled=saved.enabled?.[symbol]!==false;row(list,symbol,enabled,"ticks",enabled?(saved.desired?.includes(symbol)?"Enabled":"Enabled · queued"):"Disabled");}
  }
  function lock(v){pending=v;for(const id of ["saveTicker","cancelTicker","newTicker","isFuture"])by(id).disabled=v;paint();}
  async function request(path,payload){const ctl=new AbortController(),timer=setTimeout(()=>ctl.abort(),payload?.action==="remove"?30000:10000);try{const r=await fetch(path,payload?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload),signal:ctl.signal}:{cache:"no-store",signal:ctl.signal});const x=await r.json();if(!r.ok)throw Error(typeof x.detail==="string"?x.detail:"Watchlist unavailable");return x;}finally{clearTimeout(timer);}}
  async function refreshMulti(){const epoch=generation,x=await request("/api/v2/tickers");if(epoch!==generation||!d.open)return false;if(x.available){if((!pending||!loaded)&&(!multi||x.registry.revision>=multi.registry.revision)){multi=x;paint();}return true;}return false;}
  async function save(payload){if(pending||!loaded)return;++generation;lock(true);message.textContent="Saving…";try{if(multi){multi=await request("/api/v2/tickers",payload);if(payload.action==="remove")onSaved?.(multi);message.textContent=payload.action==="add"?"Queued for IBKR qualification":payload.action==="backfill"?"Recovery check queued":"Saved";}else{saved=await request("/api/watchlist",payload);if(!Array.isArray(saved.watchlist))throw Error("Watchlist unavailable");if(Object.hasOwn(payload,"enabled"))onSaved?.(saved);message.textContent="Saved · existing collector owns subscriptions";}input.value="";by("isFuture").checked=false;}catch(e){message.textContent=String(e)+" · verify current watchlist before retrying";}finally{lock(false);}}
  by("addTicker").onclick=async()=>{if(pending)return;++generation;form.reset();saved=null;multi=null;loaded=false;d.showModal();lock(true);message.textContent="Loading…";try{if(!await refreshMulti()){saved=await request("/api/watchlist");if(!Array.isArray(saved.watchlist))throw Error("Watchlist unavailable");}loaded=true;message.textContent="";}catch(e){message.textContent=String(e);}finally{lock(false);by("saveTicker").disabled=!loaded;}clearInterval(poll);poll=setInterval(async()=>{if(d.open&&multi&&!pending&&!polling){polling=true;try{await refreshMulti();}catch{}finally{polling=false;}}},3000);};
  by("cancelTicker").onclick=()=>{if(!pending)d.close();};d.addEventListener("cancel",e=>{if(pending)e.preventDefault();});d.addEventListener("close",()=>{++generation;clearInterval(poll);poll=null;});
  form.onsubmit=e=>{e.preventDefault();if(!loaded||pending)return;const symbol=input.value.trim().toUpperCase();if(!/^[A-Z][A-Z0-9.]{0,9}$/.test(symbol)){message.textContent="Enter one US ticker";return;}if(multi){if(multi.registry.primary.some(p=>p.symbol===symbol)||multi.registry.secondary.some(p=>p.instrument.symbol===symbol)){message.textContent="Already saved";return;}save({action:"add",symbol,revision:multi.registry.revision});return;}if(saved?.watchlist.includes(symbol)){message.textContent="Already saved";return;}save({symbol,futures:by("isFuture").checked});};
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
