"use strict";
// Separate manual execution UI; reuses the exact existing V1.2 chart renderer.
(()=>{
 const by=id=>document.getElementById(id),layer=by("tradeLayer");
 let state=null,draft=null,kind="LIMIT",busy=false,polling=false,drag=null,version=0;
 const nodes=new Map();
 const colors={TP:"#72b6a7",SL:"#ff7584",ENTRY:"#82b5f0",POSITION:"#82b5f0",CLOSE:"#d1b879",OTHER:"#92999e"};
 const snap=p=>Math.round(p*4)/4;
 const shown=()=>latest&&latest.symbol==="MES"&&latest.volume_unit==="contracts"&&latest.contract===state?.contract;
 const mark=()=>shown()?latest.bars.at(-1)?.close:null;
 const number=p=>Number(p).toFixed(2);
 const pending=o=>["PendingSubmit","ApiPending","PendingCancel"].includes(o.status);
 function control(){
  const can=!!(state?.connected&&shown()&&state.can_open&&!busy&&!draft);
  by("buyTrade").disabled=by("sellTrade").disabled=!can;
  by("tradeQty").disabled=!!draft||busy;
  by("limitType").disabled=by("marketType").disabled=!!draft||busy;
  by("limitType").setAttribute("aria-pressed",String(kind==="LIMIT"));
  by("marketType").setAttribute("aria-pressed",String(kind==="MARKET"));
  by("confirmTrade").hidden=by("discardTrade").hidden=!draft;
  by("confirmTrade").disabled=busy||!state?.can_open||!shown();
  by("discardTrade").disabled=busy;
  if(!busy)by("tradeStatus").textContent=state?.message|| (state?.connected?(state.contract||"MES")+" · "+(state.position?"POSITION":state.orders.length?"ORDERS":"READY"):"Connecting / unavailable");
 }
 function pnl(){
  const p=state?.position,m=mark(),out=by("tradePnl");
  if(!p){out.textContent=state?.connected?"Flat":"—";out.style.color="";return;}
  if(!shown()||p.conId!==state.conId||!Number.isFinite(m)){out.textContent=p.side+" "+Math.abs(p.quantity)+" · P&L unavailable";return;}
  const points=(m-p.entry)*Math.sign(p.quantity),dollars=points*5*Math.abs(p.quantity);
  const signed=(n,d=2)=>(n>=0?"+":"")+n.toFixed(d);
  out.textContent=signed(dollars)+" USD · "+signed(points)+" pt · "+signed(points*4,0)+" ticks"+(latest.age==null||latest.age>30?" (stale)":"");
  out.style.color=dollars>=0?"#72b6a7":"#ff7584";
 }
 function list(){
  const box=by("tradeOrders");box.replaceChildren();
  if(!state?.connected)return;
  if(state.position){
   const p=state.position,t=document.createElement("span");t.textContent=p.contract+" "+p.side+" "+Math.abs(p.quantity)+" @ "+number(p.entry);box.append(t);
   if(state.can_manage&&p.conId===state.conId){
    const b=document.createElement("button");b.textContent="× Close position";b.disabled=busy;b.onclick=()=>send({action:"close"});box.append(b);
   }
  }
  for(const o of state.orders){
   const t=document.createElement("span");t.textContent=o.contract+" "+o.role+" "+o.side+" "+o.quantity+" "+(o.price==null?o.kind:number(o.price))+" · "+o.status+(o.owned?"":" · external");if(pending(o))t.style.color="#d1b879";box.append(t);
   if(state.can_manage&&o.cancellable&&(o.role==="ENTRY"?!state.position:!!state.position)&&["ENTRY","TP","SL"].includes(o.role)){
    const b=document.createElement("button");b.textContent="× "+o.role;b.disabled=busy;b.onclick=()=>send({action:"cancel",order_id:o.id});box.append(b);
   }
  }
 }
 async function poll(){
  if(busy||polling||drag)return;
  polling=true;const token=version;
  try{
   const r=await fetch("/api/visual/state",{cache:"no-store"});if(!r.ok)throw Error("Trading API "+r.status);
   const next=await r.json();
   if(token===version&&!busy){state=next;if(draft&&(!state.can_open||state.conId!==draft.conId))draft=null;if(state.connected&&!state.uncertain&&by("tradeError").textContent.includes("Broker acknowledgement uncertain"))by("tradeError").textContent="";control();list();}
  }catch(e){if(token===version&&!busy){state=null;draft=null;by("tradeError").textContent=String(e);control();list();}}
  finally{polling=false;}
 }
 async function send(payload){
  if(busy||!state?.connected||!shown())return;
  busy=true;version++;control();list();by("tradeError").textContent="";by("tradeStatus").textContent="Sending to IBKR…";
  try{
   const r=await fetch("/api/visual/order",{method:"POST",headers:{"Content-Type":"application/json"},
       body:JSON.stringify({...payload,conId:state.conId,request_id:crypto.randomUUID()})});
   const data=await r.json();
   if(!r.ok)throw Error(data.detail||"Broker request failed");
   state=data.state;draft=null;by("tradeStatus").textContent=data.outcome==="pending"?"PENDING — awaiting IBKR":"Broker request acknowledged";
  }catch(e){by("tradeError").textContent=String(e);draft=null;state=null;}
  finally{busy=false;control();list();poll();}
 }
 function start(side){
  const m=mark(),n=Number(by("tradeQty").value);
  if(!state?.can_open||!Number.isFinite(m)||!Number.isInteger(n)||n<1||n>100)return;
  const entry=snap(m),sign=side==="BUY"?1:-1;
  draft={side,kind,quantity:n,conId:state.conId,entry,tp:entry+sign*10,sl:entry-sign*10};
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
  send({action:"open",side:d.side,kind:d.kind,quantity:d.quantity,entry:d.entry,tp:d.tp,sl:d.sl});
 };
 function entries(){
  if(!shown())return [];
  if(draft)return ["tp","entry","sl"].map(k=>({key:"draft-"+k,role:k.toUpperCase(),price:draft[k],label:(k==="entry"?draft.side+" "+draft.kind:k.toUpperCase())+" "+number(draft[k]),draft:true,field:k,editable:k!=="entry"||draft.kind==="LIMIT"}));
  const p=state.position,rows=[];
  if(p&&p.conId===state.conId)rows.push({key:"position",role:"POSITION",price:p.entry,label:p.side+" "+Math.abs(p.quantity)+" @ "+number(p.entry),remove:state.can_manage,close:true});
  for(const o of state.orders){
   if(o.conId!==state.conId||o.price==null)continue;
   const editable=state.can_manage&&o.editable&&(o.role==="ENTRY"?!p:!!p)&&["ENTRY","TP","SL"].includes(o.role);
   const removable=state.can_manage&&o.cancellable&&(o.role==="ENTRY"?!p:!!p)&&["ENTRY","TP","SL"].includes(o.role);
   rows.push({key:"order-"+o.client+"-"+o.id,role:o.role,price:o.price,label:(o.role==="ENTRY"?o.side+" LIMIT":o.role)+" "+number(o.price)+" · "+o.quantity+(pending(o)?" · PENDING":""),editable,remove:removable,order:o.id,pending:pending(o)});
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
  if(commit&&!d.row.draft&&d.price!==d.row.price)send({action:"modify",order_id:d.row.order,price:d.price});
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
    line.append(handle,remove);layer.append(line);n={line,handle,remove,row};nodes.set(row.key,n);
    handle.onpointerdown=e=>{
     if(busy||!n.row.editable||drag)return;
     e.preventDefault();e.stopPropagation();
     drag={row:{...n.row},price:n.row.price,pointerId:e.pointerId};handle.setPointerCapture(e.pointerId);
    };
    handle.onpointermove=move;handle.onpointerup=e=>end(e,true);handle.onpointercancel=e=>end(e,false);
    remove.onclick=()=>{if(!busy)send(n.row.close?{action:"close"}:{action:"cancel",order_id:n.row.order});};
   }
   n.row=row;
   const value=drag?.row.key===row.key?drag.price:row.price,y=series.priceToCoordinate(value);
   n.line.style.display=y==null||y<5||y>bottom-5?"none":"flex";
   n.line.style.top=y+"px";n.line.style.width=right+"px";n.line.style.setProperty("--line",row.pending?"#d1b879":colors[row.role]||colors.OTHER);
   n.line.className="trade-line"+(row.draft?" draft":row.close?" position":"");
   n.handle.className="trade-handle"+(row.editable?"":" fixed");
   n.handle.textContent=drag?.row.key===row.key&&!row.draft?row.role+" "+number(value):row.label;
   n.remove.hidden=!row.remove;n.remove.disabled=busy;n.remove.title=row.close?"Close position at market":"Cancel order";
  }
  for(const [k,n] of nodes)if(!keep.has(k)){n.line.remove();nodes.delete(k);}
 }
 // Request MES subscription without changing the existing read-only pages.
 (async()=>{
  try{const r=await fetch("/api/watchlist",{cache:"no-store"}),w=await r.json();
   if(w.futures?.MES&&w.enabled?.MES)await fetch("/api/select",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({symbol:"MES"})});
  }catch(e){by("tradeError").textContent=String(e);}
  await poll();
 })();
 setInterval(poll,3000);setInterval(draw,100);
})();
