"use strict";
const ASJRTradeAmounts=(()=>{
 // Instrument-specific gross price-based estimate.
 function amount(side,entry,target,quantity,multiplier){
  if(!["BUY","SELL"].includes(side)||![entry,target,quantity,multiplier].every(Number.isFinite)||entry<=0||target<=0||quantity<=0)return null;
  const v=(target-entry)*(side==="BUY"?1:-1)*quantity*multiplier;
  return Math.round((v+Number.EPSILON)*100)/100;
 }
 function text(v){
  if(v===null||!Number.isFinite(v))return "—";
  return (v>0?"+":v<0?"−":"")+"$"+Math.abs(v).toFixed(2);
 }
 function points(side,entry,target){
  if(!["BUY","SELL"].includes(side)||![entry,target].every(Number.isFinite)||entry<=0||target<=0)return null;
  return Math.round((target-entry)*(side==="BUY"?1:-1)*100)/100;
 }
 function riskText(v,p){
  if(v===null||p===null||!Number.isFinite(v)||!Number.isFinite(p))return "—";
  return text(v)+" ("+(p>0?"+":p<0?"−":"")+Math.abs(p).toFixed(2)+" pts)";
 }
 function color(v){return v>0?"var(--asjr-trade-positive, #39ff88)":v<0?"var(--asjr-trade-negative, #ff476f)":"#c4cbd1";}
 return {amount,text,color,points,riskText};
})();
// Separate manual execution UI; reuses the exact existing V1.2 chart renderer.
(()=>{
 const by=id=>document.getElementById(id),layer=by("tradeLayer");
 let state=null,draft=null,kind=null,busy=false,polling=false,drag=null,version=0,preview=false;
 const nodes=new Map();let activeOrderLabel=null;
 let side=null,lastSnapshot="",lastPollError="",activity=[];
 const logTabs=["trade","backfill","ibkr","server","health","application"];
 const serverLogs=Object.fromEntries(logTabs.slice(1).map(k=>[k,{rows:[],stream:"",cursor:0,status:"Not loaded",health:null,application:null}]));
 let activeLog="trade",logVersion=0,logController=null;
 const ukLogTime=t=>new Date(t).toLocaleString("en-GB",{timeZone:"Europe/London",hour12:false});
 function selectedLog(){
  if(activeLog==="trade")return activity.join("\n");
  return serverLogs[activeLog].rows.join("\n");
 }
 function renderLog(){
  const out=by("activityLog"),text=selectedLog();
  if(out.textContent!==text){const follow=out.scrollHeight-out.scrollTop-out.clientHeight<24;out.textContent=text;if(follow)out.scrollTop=out.scrollHeight;}
  const s=activeLog==="trade"?null:serverLogs[activeLog];
  let status=s?s.status:"Browser trade history · records even when tab hidden";
  if(s?.health){const h=s.health;status+=" | Collector: "+h.connection+" | Streams: "+(h.active.join(", ")||"none")+" | Paper: "+(h.paper_connected?"connected":"not connected")+" | Uptime: "+Math.floor(h.uptime_seconds/60)+"m";}
  if(s?.application){const a=s.application,c=a.chart;status+=" | Web API: "+a.api+" | Database: "+a.database+" | Chart API: "+c.status+" | Last successful chart request: "+(c.last_success?ukLogTime(c.last_success*1000):"—")+" | Chart requests: "+c.requests+" | Errors: "+c.errors+" | Server processing: "+(c.latency_ms==null?"—":c.latency_ms+" ms")+" | Uptime: "+Math.floor(a.uptime_seconds/60)+"m";}
  if(by("activityStatus").textContent!==status)by("activityStatus").textContent=status;
 }
 const log=(event,detail="")=>{
  const safe=String(detail).replace(/[\r\n]+/g," ").slice(0,900);
  activity.push(ukLogTime(Date.now())+" | "+symbol+" | "+event+(safe?" | "+safe:""));
  if(activity.length>180)activity.shift();
  if(activeLog==="trade")renderLog();
 };
 async function fetchLog(){
  if(activeLog==="trade"||document.hidden||logController)return;
  const tab=activeLog,s=serverLogs[tab],token=logVersion,controller=new AbortController();
  logController=controller;
  try{
   const query=new URLSearchParams({tab,stream:s.stream,after:String(s.cursor)});
   const r=await fetch("/api/visual/activity?"+query,{cache:"no-store",signal:controller.signal});
   if(!r.ok)throw Error("HTTP "+r.status);
   const d=await r.json();
   if(token!==logVersion||tab!==activeLog)return;
   if(d.reset&&s.stream)s.rows.push(ukLogTime(Date.now())+" | SYSTEM | Server restarted · new log stream");
   if(d.truncated)s.rows.push(ukLogTime(Date.now())+" | SYSTEM | Older events expired from server buffer");
   for(const e of d.events||[]){
    let detail=e.detail;
    detail=detail.replace(/start=(\d{10})/g,(_,v)=>"window="+ukLogTime(Number(v)*1000));
    s.rows.push(ukLogTime(e.ts*1000)+" | "+e.symbol+" | "+e.event+" | "+detail);
   }
   s.rows=s.rows.slice(-300);s.stream=d.stream;s.cursor=d.cursor;s.health=d.health||null;s.application=d.application||null;
   s.status="Updated "+ukLogTime(Date.now())+" · bounded server events";
   renderLog();
  }catch(e){if(token===logVersion&&e.name!=="AbortError"){s.status="Log unavailable · "+String(e);renderLog();}}
  finally{if(logController===controller)logController=null;}
 }
 function chooseLog(tab){
  if(!logTabs.includes(tab)||tab===activeLog)return;
  logVersion++;if(logController){logController.abort();logController=null;}
  activeLog=tab;
  for(const b of document.querySelectorAll("[data-log-tab]")){const chosen=b.dataset.logTab===tab;b.setAttribute("aria-selected",String(chosen));b.tabIndex=chosen?0:-1;}
  by("activityTabPanel").setAttribute("aria-labelledby","logTab-"+tab);
  renderLog();by("activityLog").scrollTop=by("activityLog").scrollHeight;fetchLog();
 }
 const stateSummary=s=>s?JSON.stringify({connected:s.connected,contract:s.contract,can_open:s.can_open,can_clear:s.can_clear,uncertain:s.uncertain,pending:s.pending,message:s.message,position:s.position?{contract:s.position.contract,side:s.position.side,quantity:s.position.quantity}:null,orders:(s.orders||[]).map(o=>({id:o.id,contract:o.contract,role:o.role,status:o.status,quantity:o.quantity,filled:o.filled,price:o.price})),completed:(s.reconciliation?.broker_completed||[]).map(o=>({status:o.status,filled:o.filled,ref:o.ref}))}):"Unavailable";
 function noteState(s){const summary=stateSummary(s);if(summary!==lastSnapshot){lastSnapshot=summary;log("BROKER STATE",summary);}}
 function reportError(msg){by("tradeError").textContent=msg;log("ERROR",msg);}

 const colors={TP:"var(--asjr-trade-positive, #39ff88)",SL:"var(--asjr-trade-negative, #ff476f)",ENTRY:"#38bfff",POSITION:"#38bfff",CLOSE:"#ffc857",OTHER:"#c4cbd1"};
 const symbol=ASJRView.initialSymbol,isFuture=symbol!=="COHR";
 const [step,multiplier]={MES:[0.25,5],MNQ:[0.25,2],COHR:[0.01,1]}[symbol];
 const snap=p=>Number((Math.round(p/step)*step).toFixed(2));
 const chartReady=()=>!!(latest&&latest.symbol===symbol&&(isFuture?latest.volume_unit==="contracts"&&latest.contract:latest.volume_unit==="shares")&&Number.isFinite(latest.bars.at(-1)?.close));
 const shown=()=>chartReady()&&state?.symbol===symbol&&state.conId&&(isFuture?latest.contract===state.contract:true);
 const picker=by("visualTicker");
 picker.value=symbol;by("paperTag").textContent="PAPER · "+symbol;
 let selecting=false;
 log("PAGE","Visual Trading V1 · paper · draft UI ready when chart price available");
 document.querySelectorAll("[data-log-tab]").forEach(b=>{
  b.addEventListener("click",()=>chooseLog(b.dataset.logTab));
  b.addEventListener("keydown",e=>{
   if(!["ArrowLeft","ArrowRight","Home","End"].includes(e.key))return;e.preventDefault();
   const i=logTabs.indexOf(activeLog),next=e.key==="Home"?0:e.key==="End"?logTabs.length-1:(i+(e.key==="ArrowRight"?1:-1)+logTabs.length)%logTabs.length;
   chooseLog(logTabs[next]);by("logTab-"+logTabs[next]).focus();
  });
 });
 by("clearActivity").onclick=()=>{
  if(activeLog==="trade"){activity=[];log("LOG","Cleared browser trade history");}
  else{serverLogs[activeLog].rows=[];renderLog();}
 };
 by("copyActivity").onclick=async()=>{
  try{await navigator.clipboard.writeText(selectedLog());}
  catch(e){by("activityStatus").textContent="Clipboard unavailable; select log text to copy";}
 };
 document.addEventListener("visibilitychange",()=>{
  if(document.hidden&&logController){logVersion++;logController.abort();logController=null;}
  else if(!document.hidden)fetchLog();
 });
 setInterval(fetchLog,5000);
 document.querySelectorAll("[data-tf]").forEach(b=>b.addEventListener("click",()=>log("CLICK","Timeframe "+b.textContent)));
 by("fit").addEventListener("click",()=>log("CLICK","Fit chart"));
 const post=async(path,payload)=>{
   const r=await fetch(path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
   const data=await r.json();if(!r.ok)throw Error(data.detail||"Request failed");return data;
 };
 async function prepareSymbol(s){
   const r=await fetch("/api/watchlist",{cache:"no-store"});if(!r.ok)throw Error("Watchlist unavailable");
   const w=await r.json(),future=s!=="COHR";
   if(!w.watchlist.includes(s)){
     if(!window.confirm("Add "+s+" to the existing watchlist?"))return false;
     await post("/api/watchlist",{symbol:s,futures:future});
   }else{
     if(!!w.futures[s]!==future)throw Error("Correct "+s+" instrument type in the read-only chart watchlist first");
     if(!w.enabled[s]){
       if(!window.confirm("Enable "+s+" in the existing watchlist?"))return false;
       await post("/api/watchlist",{symbol:s,enabled:true});
     }
   }
   return true;
 }
 picker.onchange=async()=>{
   const next=picker.value;log("CLICK","Ticker "+next);
   if(busy||drag||selecting){picker.value=symbol;return;}
   if(draft&&!window.confirm("Discard the unsent draft and change ticker?")){log("UI","Ticker change declined");picker.value=symbol;return;}
   selecting=true;control();
   try{
     if(await prepareSymbol(next)){
       await post("/api/select",{symbol:next});
       draft=null;ASJRView.reload(next);return;
     }
   }catch(e){by("tradeError").textContent=String(e);}
   selecting=false;picker.value=symbol;control();
 };
 const mark=()=>chartReady()?latest.bars.at(-1)?.close:null;
 const number=p=>Number(p).toFixed(2);
 const pending=o=>["PendingSubmit","ApiPending","PendingCancel"].includes(o.status);
 const draftAllowed=()=>chartReady();
 const matchesDraft=d=>!!(d&&shown()&&(!isFuture||d.contract===state.contract));
 const canSubmit=d=>!!(matchesDraft(d)&&state.connected&&state.can_open&&!busy&&!selecting&&!drag);
 function control(){
  const locked=busy||selecting||!!drag;
  by("buyTrade").disabled=by("sellTrade").disabled=locked;
  by("buyTrade").setAttribute("aria-pressed",String(side==="BUY"));
  by("sellTrade").setAttribute("aria-pressed",String(side==="SELL"));
  by("buyTrade").textContent=side==="BUY"?"✓ BUY":"BUY";
  by("sellTrade").textContent=side==="SELL"?"✓ SELL":"SELL";
  if(symbol==="MES")by("tradeQty").value="1";
  by("tradeQty").disabled=busy||selecting||!!drag||symbol==="MES";
  picker.disabled=busy||!!drag||selecting;
  by("limitType").disabled=by("marketType").disabled=locked||!side||!draftAllowed();
  by("limitType").setAttribute("aria-pressed",String(kind==="LIMIT"));
  by("marketType").setAttribute("aria-pressed",String(kind==="MARKET"));
  by("confirmTrade").disabled=!draft||locked;
  by("confirmTrade").title=!draft?"Select direction and order type first":draft?.preview?"Validate locally; no broker order":canSubmit(draft)?"Submit paper bracket":"Broker submission blocked; click to see reason in log";
  by("confirmTrade").textContent=draft?.preview?"Test OK":"OK";
  by("testDraft").disabled=busy||selecting||!!drag;
  by("testDraft").setAttribute("aria-pressed",String(preview));
  by("testDraft").textContent="Test Mode: "+(preview?"ON":"OFF");
  by("openOrders").textContent="Open Orders ("+(state?.connected?state.orders.length:"—")+")";
  by("discardTrade").disabled=!draft||locked;
  by("clearPending").disabled=busy||selecting||!!draft||!state?.connected||!state?.can_clear;
  if(by("fullDraftDetails"))paintFullDraft();
  if(!busy){
   const instruction=!side?"Select BUY or SELL":!draft?(!chartReady()?"Waiting for chart price":"Select LIMIT or MARKET"):preview?"Adjust lines, then Test OK":canSubmit(draft)?"Adjust lines, then OK to submit":"Adjust lines · broker submission blocked";
   by("tradeStatus").textContent=(preview?"TEST ONLY — no order sent · ":"")+instruction+" · "+(state?.message||(state?.connected?(state.contract||symbol)+" · "+(state.position?"POSITION":state.orders.length?"ORDERS":"READY"):"Connecting / unavailable"));
  }
 }
 function pnl(){
  const p=state?.position,m=mark(),out=by("tradePnl");
  if(!p){out.textContent=state?.connected?"Flat":"—";out.style.color="";return;}
  if(!shown()||p.conId!==state.conId||!Number.isFinite(m)){out.textContent=p.side+" "+Math.abs(p.quantity)+" · P&L unavailable";return;}
  const points=(m-p.entry)*Math.sign(p.quantity),dollars=points*multiplier*Math.abs(p.quantity);
  const signed=(n,d=2)=>(n>=0?"+":"")+n.toFixed(d);
  out.textContent=signed(dollars)+" USD · "+signed(points)+" pt · "+signed(points/step,0)+" ticks"+(latest.age==null||latest.age>30?" (stale)":"");
  out.style.color=dollars>=0?"var(--asjr-trade-positive, #72b6a7)":"var(--asjr-trade-negative, #ff7584)";
 }
 const settingsDialog=by("settingsDialog");
 let settingsBusy=false;
 const settingsKeys={multipleTrades:"multiple_trades",multiplePendingOrders:"multiple_pending_orders"};
 function lockSettings(locked){by("saveSettings").disabled=locked;for(const id of Object.keys(settingsKeys))by(id).disabled=locked;}
 by("tradeSettings").onclick=async()=>{
  log("CLICK","Settings");if(settingsBusy)return;
  settingsBusy=true;lockSettings(true);by("settingsMessage").textContent="Loading…";settingsDialog.showModal();
  try{
   const r=await fetch("/api/visual/settings",{cache:"no-store"});if(!r.ok)throw Error("Settings unavailable");
   const d=await r.json();for(const [id,key] of Object.entries(settingsKeys)){if(typeof d[key]!=="boolean")throw Error("Settings backend update required");by(id).checked=d[key];}
   lockSettings(false);by("settingsMessage").textContent="Changes take effect on Save; existing orders are unchanged.";
  }catch(e){by("settingsMessage").textContent=String(e);log("ERROR",e);}finally{settingsBusy=false;}
 };
 by("closeSettings").onclick=by("cancelSettings").onclick=()=>{if(!settingsBusy)settingsDialog.close();};
 by("saveSettings").onclick=async()=>{
  if(settingsBusy)return;
  settingsBusy=true;lockSettings(true);
  const payload=Object.fromEntries(Object.entries(settingsKeys).map(([id,key])=>[key,by(id).checked]));
  log("CLICK","Save Settings");
  try{const d=await post("/api/visual/settings",payload);if(Object.keys(payload).some(k=>d[k]!==payload[k]))throw Error("Settings response not confirmed");log("SETTINGS","Multiple trades "+(payload.multiple_trades?"ON":"OFF")+" | Multiple pending orders "+(payload.multiple_pending_orders?"ON":"OFF"));state=null;version++;control();settingsDialog.close();poll();}
  catch(e){by("settingsMessage").textContent=String(e);log("ERROR",e);}
  finally{settingsBusy=false;lockSettings(false);}
 };
 const ordersDialog=by("ordersDialog");
 by("openOrders").onclick=()=>{log("CLICK","Open Orders");list();if(!ordersDialog.open)ordersDialog.showModal();};
 by("closeOrders").onclick=by("closeOrdersBottom").onclick=()=>ordersDialog.close();
 ordersDialog.addEventListener("close",()=>log("UI","Open Orders closed"));
 by("testDraft").onclick=()=>{if(!busy&&!drag){preview=!preview;if(draft)draft.preview=preview;log("CLICK","Test draft "+(preview?"ON":"OFF"));by("tradeError").textContent="";control();draw();}};
 function list(){
  const box=by("tradeOrders");box.replaceChildren();
  by("ordersSummary").textContent=state?.connected?(state.message||"Broker snapshot · pilot orders"):"Broker unavailable — order status unknown";
  if(!state?.connected)return;
  const row=(label,action)=>{
   const r=document.createElement("div");r.className="order-row";
   const t=document.createElement("span");t.textContent=label;r.append(t);box.append(r);
   if(action){const b=document.createElement("button");b.textContent=action.label;b.disabled=busy;b.onclick=action.click;r.append(b);}
   return t;
  };
  for(const p of state.positions||(state.position?[state.position]:[])){
   row("POSITION · "+p.contract+" "+p.side+" "+Math.abs(p.quantity)+" @ "+number(p.entry),state.can_manage&&p.conId===state.conId?{label:"× Close position",click:()=>confirmAction({close:true})}:null);
  }
  if(!state.orders.length)row("No open pilot orders reported.");
  for(const o of state.orders){
   const t=row(o.contract+" · "+o.role+" "+o.side+" "+o.quantity+" @ "+(o.price==null?o.kind:number(o.price))+" · "+o.status+" · Filled "+o.filled+(o.owned?"":" · external")+(o.status==="PendingCancel"?" · Chart hidden; awaiting broker":""),state.can_manage&&o.conId===state.conId&&o.cancellable?{label:"× Cancel "+o.role,click:()=>confirmAction({order:o.id})}:null);
   if(pending(o))t.style.color="#d1b879";
  }
 }
 async function poll(){
  if(busy||polling||drag||selecting)return;
  polling=true;const token=version;
  try{
   const r=await fetch("/api/visual/state?symbol="+encodeURIComponent(symbol),{cache:"no-store"});if(!r.ok)throw Error("Trading API "+r.status);
   const next=await r.json();
   if(token===version&&!busy&&!drag){state=next;lastPollError="";noteState(state);if(state.connected&&!state.uncertain&&by("tradeError").textContent.includes("Broker acknowledgement uncertain"))by("tradeError").textContent="";control();list();}
  }catch(e){if(token===version&&!busy&&!drag){state=null;noteState(null);if(lastPollError!==String(e)){lastPollError=String(e);reportError(lastPollError);}control();list();}}
  finally{polling=false;}
 }
 async function send(payload){
  if(busy||selecting||!state?.connected||(payload.action!=="clear_pending"&&!shown())||(payload.action==="open"&&(!canSubmit(draft)||draft.preview))){log("BLOCKED","No broker request sent: "+payload.action);return;}
  const request={...payload,symbol,conId:state.conId,request_id:crypto.randomUUID()};
  log("API POST","/api/visual/order "+JSON.stringify(request));
  busy=true;version++;control();list();by("tradeError").textContent="";by("tradeStatus").textContent="Sending to IBKR…";
  try{
   const r=await fetch("/api/visual/order",{method:"POST",headers:{"Content-Type":"application/json"},
       body:JSON.stringify(request)});
   const data=await r.json();
   log("API RESPONSE","HTTP "+r.status+" · "+(data.outcome||data.detail||"No outcome"));if(!r.ok)throw Error(data.detail||"Broker request failed");
   state=data.state;noteState(state);draft=null;kind=null;by("tradeStatus").textContent=data.outcome==="pending"?"PENDING — awaiting IBKR":"Broker request acknowledged";
  }catch(e){reportError(String(e));draft=null;kind=null;state=null;noteState(null);}
  finally{busy=false;control();list();poll();}
 }
 by("clearPending").onclick=()=>{
  log("CLICK","Clear Pending Orders");if(busy||selecting||draft||!state?.can_clear){log("BLOCKED","Clear pending unavailable");return;}
  const ids=state.clear_ids||[];
  if(window.confirm("Clear all ASJR pending PAPER orders across MES, MNQ and COHR? No filled position will be closed. Unconfirmed cancellations remain blocked."))
    send({action:"clear_pending",confirmed:true,expected_ids:ids});else log("UI","Clear pending declined");
 };
 function confirmAction(row){
  log("CLICK",row.close?"Close position":"Cancel order "+row.order);if(busy||selecting||!state?.can_manage||!shown()){log("BLOCKED","Order management unavailable");return;}
  const p=state.position;
  if(row.close){
   if(!p||p.conId!==state.conId)return;
   if(window.confirm("Close "+symbol+" "+p.side+" "+Math.abs(p.quantity)+" at market? Attached orders will be cancelled first."))
     send({action:"close",confirmed:true,expected_quantity:p.quantity});else log("UI","Close declined");
   return;
  }
  const o=state.orders.find(x=>x.id===row.order&&x.conId===state.conId&&x.cancellable);
  if(!o)return;
  const what=o.role==="ENTRY"?"entry and attached TP/SL":o.role+" order"+(o.price==null?"":" at "+number(o.price));
  const warning=o.role==="SL"?" This may leave the trade without stop protection.":"";
  if(window.confirm("Cancel "+symbol+" "+what+"?"+warning))
    send({action:"cancel",order_id:o.id,confirmed:true,expected_role:o.role});else log("UI","Cancel declined");
 }
 // Optional full-workspace price fields share the exact draft object used by chart dragging.
 function paintFullDraft(){
  const locked=busy||selecting||!!drag;
  const d=draft;
  const p=state?.position,selected=(state?.orders||[]).filter(o=>o.conId===state?.conId&&o.status!=="PendingCancel");
  const e=selected.find(o=>o.role==="ENTRY");
  const sl=selected.find(o=>o.role==="SL"),tp=selected.find(o=>o.role==="TP");
  const values=d||{entry:p?.entry??e?.price,sl:sl?.price,tp:tp?.price,side:p?.side??e?.side,quantity:p?Math.abs(p.quantity):e?.quantity};
  for(const [id,k] of [["fullEntry","entry"],["fullSL","sl"],["fullTP","tp"]]){
   const input=by(id);input.step=String(step);input.disabled=!d||locked;
   if(document.activeElement!==input||locked)input.value=Number.isFinite(values[k])?number(values[k]):"";
  }
  const risk=ASJRTradeAmounts.amount(values.side,values.entry,values.sl,values.quantity,multiplier);
  const reward=ASJRTradeAmounts.amount(values.side,values.entry,values.tp,values.quantity,multiplier);
  const riskPoints=ASJRTradeAmounts.points(values.side,values.entry,values.sl);
  const rewardPoints=ASJRTradeAmounts.points(values.side,values.entry,values.tp);
  by("fullRisk").textContent=ASJRTradeAmounts.riskText(risk,riskPoints);by("fullRisk").style.color=ASJRTradeAmounts.color(risk);
  by("fullReward").textContent=ASJRTradeAmounts.riskText(reward,rewardPoints);by("fullReward").style.color=ASJRTradeAmounts.color(reward);
  by("fullRR").textContent=risk<0&&reward>0?"1 : "+(reward/-risk).toFixed(2):"—";
  by("fullDraftNote").textContent=d?(d.kind==="MARKET"?"Market entry is a reference only. ":"")+"Draft only · edit or drag; OK submits.":p||e?"Broker values · use chart handles to amend working orders.":"Select direction and order type.";
 }
 for(const [id,k] of [["fullEntry","entry"],["fullSL","sl"],["fullTP","tp"]]){
  const input=by(id);if(!input)continue;
  input.addEventListener("change",()=>{
   if(!draft||busy||selecting||drag)return;
   const n=Number(input.value);
   if(!Number.isFinite(n)||n<=0||n>=1e7){reportError("Enter a positive valid "+k+" price");input.value=number(draft[k]);return;}
   const prev=draft[k];draft[k]=snap(n);
   input.value=number(draft[k]);log("LOCAL PRICE",k.toUpperCase()+" "+prev+" → "+draft[k]+" · local only");draw();
  });
 }
 function draftText(d){return d.side+" "+d.kind+" qty="+d.quantity+" entry="+d.entry+" TP="+d.tp+" SL="+d.sl+(d.preview?" TEST":"");}
 function start(nextSide,nextKind){
  if(!["BUY","SELL"].includes(nextSide)||!["LIMIT","MARKET"].includes(nextKind)){reportError("Select BUY or SELL, then LIMIT or MARKET");return;}
  log("CLICK",nextKind+" / "+nextSide);
  const m=mark(),n=symbol==="MES"?1:Number(by("tradeQty").value);
  if(busy||selecting||drag||!draftAllowed()||!Number.isFinite(m)||!Number.isInteger(n)||n<1||n>100){reportError("Draft requires a chart price and quantity 1–100");return;}
  const entry=draft?.entry??snap(m),sign=nextSide==="BUY"?1:-1,offset=isFuture?10:Math.max(step,snap(entry*0.01));
  const old=draft,changedSide=old&&old.side!==nextSide;
  side=nextSide;kind=nextKind;
  draft={side,kind,preview,quantity:n,contract:old?.contract??latest.contract,entry,
    tp:old?(changedSide?snap(entry-(old.tp-entry)):old.tp):snap(entry+sign*offset),
    sl:old?(changedSide?snap(entry-(old.sl-entry)):old.sl):snap(entry-sign*offset)};
  by("tradeError").textContent="";log("LOCAL DRAFT",draftText(draft)+" · no broker order");control();draw();
 }
 by("limitType").onclick=()=>start(side,"LIMIT");
 by("marketType").onclick=()=>start(side,"MARKET");
 function chooseSide(next){
  if(busy||selecting||drag)return;
  log("DIRECTION",next+" selected · local only");
  if(draft){if(next!==side)start(next,kind);return;}
  side=next;kind=null;by("tradeError").textContent="";control();draw();
 }
 by("buyTrade").onclick=()=>chooseSide("BUY");by("sellTrade").onclick=()=>chooseSide("SELL");
 by("tradeQty").onchange=()=>{
  const n=Number(by("tradeQty").value);log("CHANGE","Quantity "+n);
  if(!Number.isInteger(n)||n<1||n>100){reportError("Quantity must be 1–100");return;}
  if(draft){draft.quantity=n;log("LOCAL DRAFT",draftText(draft));draw();}
 };
 by("discardTrade").onclick=()=>{log("CLICK","Cancel local draft · no broker order");draft=null;kind=null;control();draw();};
 by("confirmTrade").onclick=()=>{
  log("CLICK",draft?.preview?"Test OK":"OK");
  if(!draft||busy||selecting||drag)return;
  const d=draft,n=symbol==="MES"?1:Number(by("tradeQty").value);
  if(!Number.isInteger(n)||n<1||n>100){reportError("Quantity must be 1–100");return;}
  d.quantity=n;
  if(!chartReady()||(isFuture&&d.contract!==latest.contract)){reportError("Draft chart contract changed or unavailable; discard and create again");return;}
  if(!(d.side==="BUY"?0<d.sl&&d.sl<d.entry&&d.entry<d.tp:0<d.tp&&d.tp<d.entry&&d.entry<d.sl)){
   reportError("TP and SL must be positive and on correct sides of entry");return;
  }
  log("VALIDATED",draftText(d));
  if(d.preview){draft=null;kind=null;control();draw();log("TEST OK","Validated locally; no order sent to IBKR");return;}
  if(!canSubmit(d)){reportError("Submission blocked — "+(state?.message||"broker state or matching contract unavailable")+". No order sent.");return;}
  send({action:"open",side:d.side,kind:d.kind,quantity:d.quantity,entry:d.entry,tp:d.tp,sl:d.sl});
 };
 function linePrice(row){
  return drag?.row.key===row.key?drag.price:row.price;
 }
 function lineAmount(row,rows){
  const value=linePrice(row),p=state?.position;
  const entry=rows.filter(r=>r.role==="ENTRY"&&!!r.draft===!!row.draft);
  const parent=entry.length===1?entry[0]:null;
  const position=!row.draft&&p&&p.conId===state?.conId&&Number.isFinite(p.entry)?p:null;
  const current=mark();
  let v=null,prefix="",suffix="";
  if(row.role==="POSITION"&&position){
   v=ASJRTradeAmounts.amount(position.side,position.entry,current,Math.abs(position.quantity),multiplier);
   suffix=latest.age==null||latest.age>30?" · stale":"";
  }else if(row.role==="ENTRY"){
   // A resting/draft entry has no actual unrealized profit or loss.
   v=ASJRTradeAmounts.amount(row.side,value,current,row.quantity,multiplier);
   prefix="Est. ";
   suffix=latest.age==null||latest.age>30?" · stale":"";
  }else if(row.role==="TP"||row.role==="SL"){
   if(position&&row.side===(position.side==="BUY"?"SELL":"BUY")){
    // Remaining order size, limited to the existing position.
    const n=Math.min(row.quantity,Math.abs(position.quantity));
    v=ASJRTradeAmounts.amount(position.side,position.entry,value,n,multiplier);
   }else if(!position&&parent&&(row.draft||row.owned&&parent.owned)
       &&row.side===(parent.side==="BUY"?"SELL":"BUY")){
    v=ASJRTradeAmounts.amount(parent.side,linePrice(parent),value,Math.min(row.quantity,parent.quantity),multiplier);
   }
  }else return null;
  return {text:prefix+ASJRTradeAmounts.text(v)+(v===null?"":suffix),color:ASJRTradeAmounts.color(v)};
 }
 function entries(){
  if(!chartReady())return [];
  const drafts=draft&&(!isFuture||draft.contract===latest.contract)?["tp","entry","sl"].map(k=>({key:"draft-"+k,role:k.toUpperCase(),price:draft[k],title:k==="entry"?draft.side+" "+draft.kind+(draft.kind==="MARKET"?" REF":""):k.toUpperCase(),side:k==="entry"?draft.side:draft.side==="BUY"?"SELL":"BUY",quantity:draft.quantity,draft:true,preview:draft.preview,field:k,editable:true})):[];
  if(!shown())return drafts;
  const p=state.position,rows=[];
  if(p&&p.conId===state.conId)rows.push({key:"position",role:"POSITION",price:p.entry,title:p.side,side:p.side,quantity:Math.abs(p.quantity),remove:state.can_manage&&!draft,close:true});
  for(const o of state.orders){
   if(o.conId!==state.conId||o.price==null||o.status==="PendingCancel")continue;
   const editable=!draft&&state.can_manage&&o.editable&&(o.role==="ENTRY"?!p:["TP","SL"].includes(o.role));
   const removable=!draft&&state.can_manage&&o.cancellable;
   rows.push({key:"order-"+o.client+"-"+o.id,role:o.role,price:o.price,title:o.role==="ENTRY"?o.side+" LIMIT":o.role,side:o.side,quantity:Math.max(0,o.quantity-o.filled),owned:o.owned,editable,remove:removable,order:o.id,pending:pending(o)});
  }
  return rows.concat(drafts);
 }
 function move(e){
  if(!drag||e.pointerId!==drag.pointerId)return;
  const p=series.coordinateToPrice(e.clientY-layer.getBoundingClientRect().top);
  if(Number.isFinite(p)&&p>0){
   drag.price=snap(p);
   if(draft&&drag.row.draft)draft[drag.row.field]=drag.price;
   draw();
  }
 }
 function end(e,commit){
  if(!drag||e.pointerId!==drag.pointerId)return;
  const d=drag;drag=null;
  if(!commit&&draft&&d.row.draft)draft[d.row.field]=d.row.price;
  log("DRAG "+(commit?"END":"CANCEL"),d.row.role+" "+d.row.price+" → "+d.price+(d.row.draft?" · local only":""));
  if(commit&&!d.row.draft&&d.price!==d.row.price)send({action:"modify",order_id:d.row.order,price:d.price,expected_price:d.row.price});
  draw();
 }
 function draw(){
  control();pnl();
  if(!chart||!series)return;
  const rows=entries(),keep=new Set(),right=layer.clientWidth-chart.priceScale("right").width(),bottom=layer.clientHeight-chart.timeScale().height();
  for(const row of rows){
   keep.add(row.key);
   let n=nodes.get(row.key);
   if(!n){
    const line=document.createElement("div"),handle=document.createElement("button"),remove=document.createElement("button");
    line.className="trade-line";handle.className="trade-handle";remove.className="trade-remove";remove.textContent="×";
    const label=document.createElement("span"),amount=document.createElement("span");amount.className="trade-amount";
    handle.append(label,amount);line.append(handle,remove);layer.append(line);n={line,handle,label,amount,remove,row};nodes.set(row.key,n);
    const raise=()=>{activeOrderLabel=n.row.key;for(const [k,v] of nodes)v.line.style.zIndex=k===activeOrderLabel?"100":"1";};
    line.addEventListener("pointerenter",raise);
    line.addEventListener("focusin",raise);
    handle.onpointerdown=e=>{
     raise();
     if(busy||selecting||!n.row.editable||drag)return;
     e.preventDefault();e.stopPropagation();
     log("DRAG START",n.row.role+" "+n.row.price+(n.row.draft?" · local only":""));drag={row:{...n.row},price:n.row.price,pointerId:e.pointerId};handle.setPointerCapture(e.pointerId);
    };
    handle.onpointermove=move;handle.onpointerup=e=>end(e,true);handle.onpointercancel=e=>end(e,false);
    remove.onpointerdown=raise;
    remove.onclick=()=>confirmAction(n.row);
   }
   n.row=row;
   const value=drag?.row.key===row.key?drag.price:row.price,y=series.priceToCoordinate(value);
   n.line.style.display=y==null||y<5||y>bottom-5?"none":"flex";
   n.line.style.top=y+"px";n.line.style.zIndex=(drag?.row.key||activeOrderLabel)===row.key?"100":"1";n.line.style.width=right+"px";n.line.style.setProperty("--line",row.pending?"#ffc857":colors[row.role]||colors.OTHER);
   n.line.className="trade-line"+(row.draft?" draft"+(row.preview?" preview":""):row.close?" position":"");
   n.handle.className="trade-handle"+(row.editable?"":" fixed");
   n.label.textContent=(row.preview?"TEST · ":"")+row.title+": "+(["ENTRY","POSITION"].includes(row.role)?row.quantity+" - ":"")+number(value);
   const a=lineAmount(row,rows);
   n.amount.hidden=!a;
   n.amount.textContent=a?" | "+a.text:"";
   n.amount.style.color=a?.color||"";
   n.handle.title=(row.pending?"PENDING · ":"")+row.quantity+(isFuture?" contract(s) · ":" share(s) · ")+(row.role==="ENTRY"?"Hypothetical P&L until filled":row.role==="POSITION"?"Estimated unrealized P&L, excluding fees":"Projected gross P&L at order price, excluding fees");
   n.remove.hidden=!row.remove;n.remove.disabled=busy;n.remove.title=row.close?"Close position at market":row.role==="ENTRY"?"Cancel entry and attached orders":"Cancel "+row.role+" order";n.remove.setAttribute("aria-label",n.remove.title);
  }
  for(const [k,n] of nodes)if(!keep.has(k)){n.line.remove();nodes.delete(k);}
 }
 // Explicit ticker choice shares the existing two-stream collector.
 (async()=>{
  try{
   if(await prepareSymbol(symbol))await post("/api/select",{symbol});
  }catch(e){reportError(String(e));}
  await poll();
 })();
 setInterval(poll,3000);setInterval(draw,100);
})();
