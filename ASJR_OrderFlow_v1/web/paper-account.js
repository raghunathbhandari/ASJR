"use strict";
(()=>{
 const trigger=document.getElementById("paperAccount");
 if(!trigger)return;
 const d=document.createElement("dialog");
 d.id="paperAccountDialog";
 d.style.cssText="width:min(92vw,850px);max-height:85vh;overflow:auto";
 d.innerHTML='<div class="orders-head"><strong>IBKR Paper Account · all instruments</strong><button type="button" data-close>×</button></div><div class="orders-actions" data-tabs><button data-tab="orders">Pending / Open</button><button data-tab="filled">Filled / Executions</button><button data-tab="positions">Positions</button></div><p data-status role="status"></p><div data-list></div><p data-journal></p><div class="orders-actions"><button data-refresh>Refresh</button><button data-cancel>Cancel All Orders</button><button data-flatten>Close All Positions &amp; Cancel Orders</button><button data-reset>Reset Stale Paper Requests</button></div><p>Paper only. Close acts on the current position, not a historical fill. Cancel All is account-wide; external orders require IBKR or account-wide cancellation. Uncertain requests remain blocked.</p>';
 document.body.append(d);
 const q=s=>d.querySelector(s);
 let state=null,tab="orders",busy=false;
 function render(){
  const box=q("[data-list]");box.replaceChildren();
  for(const b of d.querySelectorAll("[data-tab]"))b.setAttribute("aria-pressed",String(b.dataset.tab===tab));
  q("[data-cancel]").disabled=busy||!state||!state.orders.length;
  q("[data-reset]").disabled=busy||!state||!!state.orders.length||!!state.positions.length||!state.unresolved.length;
  q("[data-flatten]").disabled=busy||!state||!(state.positions.length||state.orders.length);
  q("[data-refresh]").disabled=busy;
  if(!state)return;
  const rows=state[tab];
  q("[data-journal]").textContent="Unresolved ASJR requests: "+state.unresolved.length+" (reset only after flat broker check; history retained)";
  if(tab==="filled")q("[data-status]").textContent=state.fill_status;
  else q("[data-status]").textContent="Broker snapshot · "+state.orders.length+" open orders · "+state.positions.length+" positions";
  if(!rows.length)box.textContent="No "+tab+" reported.";
  for(const x of rows){
   const r=document.createElement("div");r.className="order-row";
   const t=document.createElement("span");
   t.textContent=x.contract+" · "+(x.side||x.type)+" · Qty "+x.quantity+(x.status?" · "+x.status:"")+(x.price!=null?" @ "+x.price:"")+(x.filled!=null?" · Filled "+x.filled:"");
   r.append(t);box.append(r);
   const p=state.positions.find(p=>p.conId===x.conId);
   let action=null,extra={},label="";
   if(tab==="orders"&&x.cancellable){action="cancel";extra={key:x.key};label="Cancel";}
   if(tab!=="orders"&&p){action="close";extra={conId:p.conId};label="Close position";}
   if(action){const b=document.createElement("button");b.textContent=label;b.disabled=busy;b.onclick=()=>send(action,extra,label+" "+x.contract+"?");r.append(b);}
  }
 }
 async function refresh(){
  if(busy)return;busy=true;state=null;render();q("[data-status]").textContent="Loading fresh broker snapshot…";
  try{const r=await fetch("/api/paper-account",{cache:"no-store"});const x=await r.json();if(!r.ok)throw Error(x.detail);state=x;}
  catch(e){q("[data-status]").textContent=String(e);}
  finally{busy=false;render();}
 }
 async function send(action,extra,question){
  if(busy||!state||!window.confirm(question+" PAPER account only. Market exits can fill at different prices. Continue?"))return;
  const token=state.token;
  busy=true;render();q("[data-status]").textContent="Awaiting broker confirmation…";
  let message="";
  try{const r=await fetch("/api/paper-account/action",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({...extra,action,token,confirmed:true,request_id:crypto.randomUUID()})});const x=await r.json();if(!r.ok)throw Error(x.detail);message="Broker result: "+x.outcome;}
  catch(e){message=String(e)+" — inspect IBKR before retrying.";}
  finally{busy=false;await refresh();q("[data-status]").textContent=message;}
 }
 trigger.onclick=()=>{d.showModal();refresh();};
 q("[data-close]").onclick=()=>{if(!busy)d.close();};
 d.addEventListener("cancel",e=>{if(busy)e.preventDefault();});
 q("[data-refresh]").onclick=refresh;
 q("[data-tabs]").onclick=e=>{if(e.target.dataset.tab){tab=e.target.dataset.tab;render();}};
 q("[data-cancel]").onclick=()=>send("cancel_all",{},"Cancel every open paper order across the account, including protective stops and targets? Existing positions will remain open.");
 q("[data-reset]").onclick=()=>send("reset_stale",{},"Reset stale local requests after reconnect and broker flat check? Original journal history retained. This is operator review, not broker acknowledgement.");
 q("[data-flatten]").onclick=()=>send("flatten",{},"Cancel ALL paper orders, including protection, then market-close ALL current paper positions?");
})();
