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
 function color(v){return v>0?"#72b6a7":v<0?"#ff7584":"#9ba2aa";}
 return {amount,text,color};
})();
// Separate manual execution UI; reuses the exact existing V1.2 chart renderer.
(()=>{
 const by=id=>document.getElementById(id),layer=by("tradeLayer");
 let state=null,draft=null,kind="LIMIT",busy=false,polling=false,drag=null,version=0,preview=false;
 const nodes=new Map();
 const colors={TP:"#72b6a7",SL:"#ff7584",ENTRY:"#82b5f0",POSITION:"#82b5f0",CLOSE:"#d1b879",OTHER:"#92999e"};
 const symbol=ASJRView.initialSymbol,isFuture=symbol!=="COHR";
 const [step,multiplier]={MES:[0.25,5],MNQ:[0.25,2],COHR:[0.01,1]}[symbol];
 const snap=p=>Number((Math.round(p/step)*step).toFixed(2));
 const shown=()=>latest&&latest.symbol===symbol&&state?.symbol===symbol&&state.conId
    &&(isFuture?latest.volume_unit==="contracts"&&latest.contract===state.contract:latest.volume_unit==="shares");
 const picker=by("visualTicker");
 picker.value=symbol;by("paperTag").textContent="PAPER · "+symbol;
 let selecting=false;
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
   const next=picker.value;
   if(busy||drag||selecting){picker.value=symbol;return;}
   if(draft&&!window.confirm("Discard the unsent draft and change ticker?")){picker.value=symbol;return;}
   selecting=true;control();
   try{
     if(await prepareSymbol(next)){
       await post("/api/select",{symbol:next});
       draft=null;ASJRView.reload(next);return;
     }
   }catch(e){by("tradeError").textContent=String(e);}
   selecting=false;picker.value=symbol;control();
 };
 const mark=()=>shown()?latest.bars.at(-1)?.close:null;
 const number=p=>Number(p).toFixed(2);
 const pending=o=>["PendingSubmit","ApiPending","PendingCancel"].includes(o.status);
 const previewAllowed=()=>!!(state?.connected&&shown()&&(state.can_open||state.can_clear)&&!state.position);
 const draftAllowed=()=>preview?previewAllowed():!!(state?.connected&&shown()&&state.can_open);
 function control(){
  const can=!!(draftAllowed()&&!busy&&!draft&&!selecting);
  by("buyTrade").disabled=by("sellTrade").disabled=!can;
  by("tradeQty").disabled=!!draft||busy||selecting;
  picker.disabled=busy||!!drag||selecting;
  by("limitType").disabled=by("marketType").disabled=!!draft||busy;
  by("limitType").setAttribute("aria-pressed",String(kind==="LIMIT"));
  by("marketType").setAttribute("aria-pressed",String(kind==="MARKET"));
  by("confirmTrade").hidden=by("discardTrade").hidden=!draft;
  by("confirmTrade").disabled=busy||selecting||!(draft?.preview?previewAllowed():state?.can_open&&shown());
  by("confirmTrade").textContent=draft?.preview?"Test OK":"OK";
  by("testDraft").disabled=busy||!!draft||selecting||!previewAllowed();
  by("testDraft").setAttribute("aria-pressed",String(preview));
  by("testDraft").textContent="Test draft: "+(preview?"ON":"OFF");
  by("openOrders").textContent="Open Orders ("+(state?.connected?state.orders.length:"—")+")";
  by("discardTrade").disabled=busy;
  by("clearPending").disabled=busy||selecting||!!draft||!state?.connected||!state?.can_clear;
  if(!busy)by("tradeStatus").textContent=(preview?"TEST ONLY — no order sent · ":"")+(state?.message|| (state?.connected?(state.contract||symbol)+" · "+(state.position?"POSITION":state.orders.length?"ORDERS":"READY"):"Connecting / unavailable"));
 }
 function pnl(){
  const p=state?.position,m=mark(),out=by("tradePnl");
  if(!p){out.textContent=state?.connected?"Flat":"—";out.style.color="";return;}
  if(!shown()||p.conId!==state.conId||!Number.isFinite(m)){out.textContent=p.side+" "+Math.abs(p.quantity)+" · P&L unavailable";return;}
  const points=(m-p.entry)*Math.sign(p.quantity),dollars=points*multiplier*Math.abs(p.quantity);
  const signed=(n,d=2)=>(n>=0?"+":"")+n.toFixed(d);
  out.textContent=signed(dollars)+" USD · "+signed(points)+" pt · "+signed(points/step,0)+" ticks"+(latest.age==null||latest.age>30?" (stale)":"");
  out.style.color=dollars>=0?"#72b6a7":"#ff7584";
 }
 const ordersDialog=by("ordersDialog");
 by("openOrders").onclick=()=>{list();if(!ordersDialog.open)ordersDialog.showModal();};
 by("closeOrders").onclick=by("closeOrdersBottom").onclick=()=>ordersDialog.close();
 by("testDraft").onclick=()=>{if(!busy&&!draft&&previewAllowed()){preview=!preview;by("tradeError").textContent="";control();}};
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
  if(state.position){
   const p=state.position;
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
   if(token===version&&!busy&&!drag){state=next;if(draft&&(!(draft.preview?previewAllowed():state.can_open)||state.conId!==draft.conId))draft=null;if(preview&&!previewAllowed())preview=false;if(state.connected&&!state.uncertain&&by("tradeError").textContent.includes("Broker acknowledgement uncertain"))by("tradeError").textContent="";control();list();}
  }catch(e){if(token===version&&!busy&&!drag){state=null;draft=null;preview=false;by("tradeError").textContent=String(e);control();list();}}
  finally{polling=false;}
 }
 async function send(payload){
  if(busy||selecting||!state?.connected||(payload.action!=="clear_pending"&&!shown()))return;
  busy=true;version++;control();list();by("tradeError").textContent="";by("tradeStatus").textContent="Sending to IBKR…";
  try{
   const r=await fetch("/api/visual/order",{method:"POST",headers:{"Content-Type":"application/json"},
       body:JSON.stringify({...payload,symbol,conId:state.conId,request_id:crypto.randomUUID()})});
   const data=await r.json();
   if(!r.ok)throw Error(data.detail||"Broker request failed");
   state=data.state;draft=null;by("tradeStatus").textContent=data.outcome==="pending"?"PENDING — awaiting IBKR":"Broker request acknowledged";
  }catch(e){by("tradeError").textContent=String(e);draft=null;state=null;}
  finally{busy=false;control();list();poll();}
 }
 by("clearPending").onclick=()=>{
  if(busy||selecting||draft||!state?.can_clear)return;
  const ids=state.clear_ids||[];
  if(window.confirm("Clear all ASJR pending PAPER orders across MES, MNQ and COHR? No filled position will be closed. Unconfirmed cancellations remain blocked."))
    send({action:"clear_pending",confirmed:true,expected_ids:ids});
 };
 function confirmAction(row){
  if(busy||selecting||!state?.can_manage||!shown())return;
  const p=state.position;
  if(row.close){
   if(!p||p.conId!==state.conId)return;
   if(window.confirm("Close "+symbol+" "+p.side+" "+Math.abs(p.quantity)+" at market? Attached orders will be cancelled first."))
     send({action:"close",confirmed:true,expected_quantity:p.quantity});
   return;
  }
  const o=state.orders.find(x=>x.id===row.order&&x.conId===state.conId&&x.cancellable);
  if(!o)return;
  const what=o.role==="ENTRY"?"entry and attached TP/SL":o.role+" order"+(o.price==null?"":" at "+number(o.price));
  const warning=o.role==="SL"?" This may leave the trade without stop protection.":"";
  if(window.confirm("Cancel "+symbol+" "+what+"?"+warning))
    send({action:"cancel",order_id:o.id,confirmed:true,expected_role:o.role});
 }
 function start(side){
  const m=mark(),n=Number(by("tradeQty").value);
  if(!draftAllowed()||!Number.isFinite(m)||!Number.isInteger(n)||n<1||n>100)return;
  const entry=snap(m),sign=side==="BUY"?1:-1,offset=isFuture?10:Math.max(step,snap(entry*0.01));
  draft={side,kind,preview,quantity:n,conId:state.conId,entry,tp:snap(entry+sign*offset),sl:snap(entry-sign*offset)};
  by("tradeError").textContent="";control();
 }
 by("limitType").onclick=()=>{kind="LIMIT";control();};
 by("marketType").onclick=()=>{kind="MARKET";control();};
 by("buyTrade").onclick=()=>start("BUY");by("sellTrade").onclick=()=>start("SELL");
 by("discardTrade").onclick=()=>{draft=null;control();};
 by("confirmTrade").onclick=()=>{
  if(!draft)return;
  const d=draft;
  if(!(d.side==="BUY"?d.sl<d.entry&&d.entry<d.tp:d.tp<d.entry&&d.entry<d.sl)){
   by("tradeError").textContent="TP and SL must be on correct sides of entry";return;
  }
  if(d.preview){
   if(!previewAllowed())return;
   draft=null;control();draw();window.alert("Test draft validated. No order was sent to IBKR.");return;
  }
  if(!state?.can_open)return;
  send({action:"open",side:d.side,kind:d.kind,quantity:d.quantity,entry:d.entry,tp:d.tp,sl:d.sl});
 };
 function linePrice(row){
  return drag?.row.key===row.key?drag.price:row.price;
 }
 function lineAmount(row,rows){
  const value=linePrice(row),p=state?.position;
  const entry=rows.filter(r=>r.role==="ENTRY");
  const parent=entry.length===1?entry[0]:null;
  const position=p&&p.conId===state?.conId&&Number.isFinite(p.entry)?p:null;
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
  if(!shown())return [];
  if(draft)return ["tp","entry","sl"].map(k=>({key:"draft-"+k,role:k.toUpperCase(),price:draft[k],title:k==="entry"?draft.side+" "+draft.kind+(draft.kind==="MARKET"?" REF":""):k.toUpperCase(),side:k==="entry"?draft.side:draft.side==="BUY"?"SELL":"BUY",quantity:draft.quantity,draft:true,preview:draft.preview,field:k,editable:true}));
  const p=state.position,rows=[];
  if(p&&p.conId===state.conId)rows.push({key:"position",role:"POSITION",price:p.entry,title:p.side,side:p.side,quantity:Math.abs(p.quantity),remove:state.can_manage,close:true});
  for(const o of state.orders){
   if(o.conId!==state.conId||o.price==null||o.status==="PendingCancel")continue;
   const editable=state.can_manage&&o.editable&&(o.role==="ENTRY"?!p:["TP","SL"].includes(o.role));
   const removable=state.can_manage&&o.cancellable;
   rows.push({key:"order-"+o.client+"-"+o.id,role:o.role,price:o.price,title:o.role==="ENTRY"?o.side+" LIMIT":o.role,side:o.side,quantity:Math.max(0,o.quantity-o.filled),owned:o.owned,editable,remove:removable,order:o.id,pending:pending(o)});
  }
  return rows;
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
    handle.onpointerdown=e=>{
     if(busy||selecting||!n.row.editable||drag)return;
     e.preventDefault();e.stopPropagation();
     drag={row:{...n.row},price:n.row.price,pointerId:e.pointerId};handle.setPointerCapture(e.pointerId);
    };
    handle.onpointermove=move;handle.onpointerup=e=>end(e,true);handle.onpointercancel=e=>end(e,false);
    remove.onclick=()=>confirmAction(n.row);
   }
   n.row=row;
   const value=drag?.row.key===row.key?drag.price:row.price,y=series.priceToCoordinate(value);
   n.line.style.display=y==null||y<5||y>bottom-5?"none":"flex";
   n.line.style.top=y+"px";n.line.style.width=right+"px";n.line.style.setProperty("--line",row.pending?"#d1b879":colors[row.role]||colors.OTHER);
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
  }catch(e){by("tradeError").textContent=String(e);}
  await poll();
 })();
 setInterval(poll,3000);setInterval(draw,100);
})();
