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
  const d=by("tickerDialog"),form=by("tickerForm"),input=by("newTicker"),message=by("tickerMessage"),list=by("tickerEntries");let pending=false,saved=null;
  function paint(){list.replaceChildren();for(const symbol of saved?.watchlist||[]){const row=document.createElement("div"),name=document.createElement("strong"),flag=document.createElement("span"),b=document.createElement("button"),enabled=saved.enabled?.[symbol]!==false;row.className="ticker-entry";name.textContent=symbol+(saved.futures?.[symbol]?" · FUT":"");flag.textContent=enabled?(saved.desired?.includes(symbol)?"Enabled":"Enabled · queued"):"Disabled";b.type="button";b.textContent=enabled?"Disable":"Enable";b.disabled=pending;b.onclick=()=>save({symbol,enabled:!enabled});row.append(name,flag,b);list.append(row);}}
  function lock(v){pending=v;for(const id of ["saveTicker","cancelTicker","newTicker","isFuture"])by(id).disabled=v;paint();}
  async function request(payload){const ctl=new AbortController(),timer=setTimeout(()=>ctl.abort(),10000);try{const r=await fetch("/api/watchlist",payload?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload),signal:ctl.signal}:{cache:"no-store",signal:ctl.signal});const x=await r.json();if(!r.ok||!Array.isArray(x.watchlist))throw Error(typeof x.detail==="string"?x.detail:"Watchlist unavailable");return x;}finally{clearTimeout(timer);}}
  async function save(payload){if(pending)return;lock(true);message.textContent="Saving…";try{saved=await request(payload);input.value="";by("isFuture").checked=false;onSaved?.(saved);message.textContent="Saved · existing collector owns subscriptions";}catch(e){message.textContent=String(e)+" · verify current watchlist before retrying";}finally{lock(false);}}
  by("addTicker").onclick=async()=>{if(pending)return;form.reset();saved=null;d.showModal();lock(true);message.textContent="Loading…";try{saved=await request();message.textContent="";}catch(e){message.textContent=String(e);}finally{lock(false);}};
  by("cancelTicker").onclick=()=>{if(!pending)d.close();};d.addEventListener("cancel",e=>{if(pending)e.preventDefault();});
  form.onsubmit=e=>{e.preventDefault();const symbol=input.value.trim().toUpperCase();if(!/^[A-Z][A-Z0-9.]{0,9}$/.test(symbol)){message.textContent="Enter one US ticker";return;}if(saved?.watchlist.includes(symbol)){message.textContent="Already saved";return;}save({symbol,futures:by("isFuture").checked});};
 }
 function init(getState,getPanel,getSelected,onSaved){
  let active="footprint";const dialog=by("reviewDialog"),fmt=ASJRChartCore.formatPrice;
  function refreshReview(){if(!dialog.open)return;const s=getState(active),p=getPanel(active);if(!s||!p){by("reviewSummary").textContent="Waiting for data";by("reviewCoverage").textContent="";for(const id of ["reviewFootprint","reviewRanges","reviewNodes"])cells(id,[]);return;}const b=p.bars.find(b=>b.time===getSelected(active))||p.bars.at(-1),renko=p.mode==="renko",scope=ASJRChartCore.sessionScope(s,b?.period_day??b?.sourceTime??b?.time),r=review(scope,b,renko,ASJRChartCore),t=r.totals;if(scope.reference_target_day!==s.reference_target_day)r.nodes=[];by("reviewSummary").textContent=s.symbol+" · "+(b?new Date((b.sourceTime??b.time)*1000).toLocaleString("en-GB",{timeZone:"Europe/London"})+" UK · O "+fmt(b.open)+" H "+fmt(b.high)+" L "+fmt(b.low)+" C "+fmt(b.close):"No candle")+(renko?" · Renko": " · Vol "+qty(b?.volume)+" Δ "+signed(t?.delta)+" Buy "+qty(t?.buy)+" Sell "+qty(t?.sell)+" Unknown "+qty(t?.unknown));by("reviewCoverage").textContent=(scope.reference_target_day!==s.reference_target_day?"Historical session summary "+scope.reference_target_day+" (not replay) · ":"")+(renko?"Synthetic bricks: no per-brick footprint.":!t?"No captured footprint; missing is not zero.":"Captured "+qty(t.volume)+" / bar volume "+qty(b?.volume)+" · "+(t.volume===b.volume?"volumes agree; coverage not certified":"partial or inconsistent coverage")+" · inferred side · "+s.status+(b?.reviewed_repair_minutes?" · reviewed historical replacement":""));cells("reviewFootprint",r.footprint);cells("reviewRanges",r.ranges);cells("reviewNodes",r.nodes);}
  document.querySelectorAll("[data-review]").forEach(b=>b.onclick=()=>{active=b.dataset.review;if(!dialog.open)dialog.showModal();refreshReview();});by("closeReview").onclick=()=>dialog.close();
  function move(step){const p=getPanel(active),bars=p?.bars||[];if(!bars.length)return;if(step===0)p.select(null);else{const ix=bars.findIndex(b=>b.time===getSelected(active)),i=ix<0?bars.length-1:ix;p.select(bars[Math.max(0,Math.min(bars.length-1,i+step))].time);}refreshReview();}
  by("reviewPrev").onclick=()=>move(-1);by("reviewNext").onclick=()=>move(1);by("reviewLatest").onclick=()=>move(0);
  initWatchlist(onSaved);
  const clock=()=>{by("ukClock").textContent=new Date().toLocaleTimeString("en-GB",{timeZone:"Europe/London",hour12:false})+" UK";};clock();setInterval(()=>{if(!document.hidden)clock();},1000);
  return {refreshReview};
 }
 return {init,ladder,review};
})();
if(typeof module!=="undefined")module.exports=ASJRWorkspaceTools;
