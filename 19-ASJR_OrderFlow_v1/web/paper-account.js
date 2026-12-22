"use strict";
(()=>{
 const trigger=document.getElementById("paperAccount"),pageRoot=document.getElementById("paperAccountPage");
 if(!trigger&&!pageRoot)return;
 const d=pageRoot||document.createElement("dialog");
 if(!pageRoot)d.id="paperAccountDialog";
 d.setAttribute("aria-labelledby","paTitle");
 if(!pageRoot)d.innerHTML='<header class="pa-header"><div><small>ASJR ORDERFLOW / ACCOUNT</small><h2 id="paTitle">Order Management</h2><p>IBKR Paper · All instruments · Current broker state</p></div><div class="pa-head-right"><span class="pa-paper">PAPER</span><button type="button" data-close aria-label="Close">×</button></div></header><div class="pa-summary"><div><small>Pending orders</small><strong data-count="orders">—</strong></div><div><small>Filled orders</small><strong data-count="filled">—</strong></div><div><small>Open positions</small><strong data-count="positions">—</strong></div><div><small>Unresolved requests</small><strong data-count="unresolved">—</strong></div></div><nav class="pa-tabs" data-tabs><button data-tab="orders">Working Orders</button><button data-tab="filled">Filled Orders</button><button data-tab="positions">Running Positions</button></nav><section class="pa-content"><div class="pa-toolbar"><div><strong data-title>Running Positions</strong><p data-status role="status">Loading broker account data… If this persists, refresh the page.</p></div><input type="search" data-filter placeholder="Filter symbol or status" aria-label="Filter orders"></div><div class="pa-table-wrap"><table><thead data-head><tr><th>Symbol</th><th>Side</th><th>Quantity</th><th>Status</th><th>Action</th></tr></thead><tbody data-list><tr><td class="pa-empty" colspan="5">Awaiting broker snapshot</td></tr></tbody></table></div><div class="pa-pages"><small data-page-info></small><button data-prev>Previous</button><button data-next>Next</button></div><small data-note></small></section><footer class="pa-footer"><p data-result role="status"></p><div class="pa-actions"><button data-refresh>Refresh</button><button data-pilot title="Selected chart pilot orders and detailed controls">Chart Orders</button><button data-reset>Reset Stale Requests</button><span class="pa-spacer"></span><button class="pa-danger" data-cancel>Cancel All Orders</button><button class="pa-danger" data-flatten>Close All Positions</button></div><small>Paper account only. Close acts on the current position. Cancel All includes protective orders.</small></footer>';
 if(!pageRoot)document.body.append(d);
 else{
  d.querySelector("[data-close]").hidden=true;
  d.querySelector("[data-pilot]").hidden=true;
  const path=new URLSearchParams(location.search).get("return");
  if(path)try{const u=new URL(path,location.origin);if(u.origin===location.origin&&["/static/visual-full.html","/static/visual-v1.html","/static/institutional-v1.html"].includes(u.pathname)){for(const a of document.querySelectorAll("[data-return]"))a.href=u.pathname+u.search;}}catch{}
 }
 const q=s=>d.querySelector(s);
 const resultNode=q("[data-result]");q(".pa-toolbar")?.after(resultNode);
 let state=null,tab="positions",busy=false,page=0,sortKey="contract",dir=1;
 const size=10,labels={orders:"Working Orders",filled:"Filled Orders",positions:"Running Positions"};
 const cols={orders:[["contract","Symbol"],["side","Side"],["type","Type"],["quantity","Qty"],["price","Order price"],["filled","Filled"],["status","Status"]],filled:[["contract","Symbol"],["side","Side"],["quantity","Order qty"],["filled","Filled qty"],["price","Fill price"],["status","Status"],["time","Broker time"]],positions:[["contract","Symbol"],["side","Side"],["type","Type"],["quantity","Position qty"],["avgCost","Avg cost"],["currency","CCY"]]};
 const side=x=>x.side==="BOT"?"BUY":x.side==="SLD"?"SELL":x.side||(x.quantity>0?"LONG":"SHORT");
 const val=(x,k)=>k==="side"?side(x):x[k];
 const fmt=v=>v==null||!Number.isFinite(Number(v))?"—":Number(v).toLocaleString("en-GB",{maximumFractionDigits:4});
 function render(){
  const box=q("[data-list]"),head=q("[data-head]");box.replaceChildren();head.replaceChildren();
  for(const b of d.querySelectorAll("[data-tab]")){b.disabled=false;b.setAttribute("aria-pressed",String(b.dataset.tab===tab));b.textContent=labels[b.dataset.tab]+(state?" ("+state[b.dataset.tab].length+")":"");}
  for(const e of d.querySelectorAll("[data-count]"))e.textContent=state?.[e.dataset.count]?.length??"—";
  q("[data-title]").textContent=labels[tab];
  q("[data-cancel]").disabled=busy||!state||!state.orders.length;
  q("[data-reset]").disabled=busy||!state||!!state.orders.length||!!state.positions.length||!state.unresolved.length;
  q("[data-flatten]").disabled=busy||!state||!(state.positions.length||state.orders.length);
  q("[data-refresh]").disabled=busy;
  q("[data-pilot]").disabled=busy;
  const hr=document.createElement("tr");head.append(hr);
  for(const [k,label] of cols[tab]){const th=document.createElement("th"),button=document.createElement("button");button.textContent=label+(sortKey===k?(dir===1?" ↑":" ↓"):"");button.onclick=()=>{dir=sortKey===k?-dir:1;sortKey=k;page=0;render();};th.append(button);hr.append(th);}
  const ah=document.createElement("th");ah.textContent="Action";hr.append(ah);
  const empty=message=>{const tr=document.createElement("tr"),td=document.createElement("td");td.colSpan=cols[tab].length+1;td.className="pa-empty";td.textContent=message;tr.append(td);box.append(tr);};
  if(!state){q("[data-note]").textContent="";q("[data-page-info]").textContent="";q("[data-prev]").disabled=q("[data-next]").disabled=true;empty(busy?"Loading broker snapshot…":"Refresh to load orders");return;}
  q("[data-status]").textContent=state.orders.length+" open orders · "+state.positions.length+" positions";
  q("[data-note]").textContent=tab==="filled"?state.fill_status+" · — means unknown. For today’s closed trades and gain/loss, open Transaction Report.":tab==="positions"?"Avg cost is broker reported; futures cost may include multiplier.":"Working entries and protective exits. External orders may require IBKR.";
  const search=q("[data-filter]").value.trim().toLowerCase();
  const rows=state[tab].filter(x=>!search||[x.contract,x.symbol,x.status,side(x),x.type].join(" ").toLowerCase().includes(search)).sort((a,b)=>{const x=val(a,sortKey),y=val(b,sortKey);if(x==null)return y==null?0:1;if(y==null)return -1;return dir*(typeof x==="number"&&typeof y==="number"?x-y:String(x).localeCompare(String(y)));});
  page=Math.min(page,Math.max(0,Math.ceil(rows.length/size)-1));
  q("[data-page-info]").textContent=rows.length?(page*size+1)+"–"+Math.min(rows.length,(page+1)*size)+" of "+rows.length:"0 records";
  q("[data-prev]").disabled=page===0;q("[data-next]").disabled=(page+1)*size>=rows.length;
  if(!rows.length)empty(search?"No matching records.":"No "+labels[tab].toLowerCase()+" reported.");
  for(const x of rows.slice(page*size,(page+1)*size)){
   const tr=document.createElement("tr");box.append(tr);
   for(const [k] of cols[tab]){const td=document.createElement("td"),v=val(x,k),num=["quantity","price","filled","avgCost"].includes(k);td.textContent=num?fmt(v):(v||"—");if(num)td.classList.add("pa-number");if(k==="contract")td.classList.add("pa-symbol");if(k==="side")td.classList.add(["BUY","LONG"].includes(v)?"pa-buy":"pa-sell");if(k==="status")td.classList.add(["Filled","Execution"].includes(v)?"pa-buy":"pa-warn");tr.append(td);}
   const td=document.createElement("td");tr.append(td);const p=state.positions.find(p=>p.conId===x.conId);let action=null,extra={},label="";
   if(tab==="orders"&&x.cancellable){action="cancel";extra={key:x.key};label="Cancel";}
   if(tab==="positions"&&p){action="close";extra={conId:p.conId};label="Close position";}
   if(action){const btn=document.createElement("button");btn.className="pa-danger";btn.textContent=label;btn.disabled=busy;btn.onclick=()=>{
    let payload={...extra},question=label+" "+x.contract+"?";
    if(action==="close"&&p.type==="STK"){
     const raw=prompt("Close "+p.contract+" — "+(p.quantity>0?"SELL":"BUY")+" limit price (Outside RTH enabled). Leave blank for regular-hours Market close.","");
     if(raw===null)return;
     if(raw.trim()){const price=Number(raw);if(!Number.isFinite(price)||price<=0){q("[data-result]").textContent="Invalid closing limit price — no order sent";return;}payload.limit_price=price;question="Close "+p.contract+" at LIMIT "+price+" · Outside RTH enabled; may remain unfilled?";}
    }
    return send(action,payload,question);
   };td.append(btn);}
   else td.textContent="—";
  }
 }
 async function refresh(){
  if(busy)return;busy=true;state=null;render();q("[data-status]").textContent="Loading fresh broker snapshot…";
  try{const r=await fetch("/api/paper-account",{cache:"no-store"});const x=await r.json();if(!r.ok)throw Error(x.detail||"HTTP "+r.status);if(!["orders","positions","filled","unresolved"].every(k=>Array.isArray(x[k])))throw Error("Unexpected account response; check deployed backend");state=x;}
  catch(e){q("[data-status]").textContent=String(e);q("[data-result]").textContent="Account data unavailable: "+String(e);}
  finally{busy=false;render();}
 }
 async function send(action,extra,question){
  if(busy||!state||!window.confirm(question+" PAPER account only. Market exits can fill at different prices. Continue?"))return;
  const token=state.token;
  busy=true;render();q("[data-status]").textContent="Awaiting broker confirmation…";
  let message="";
  try{const r=await fetch("/api/paper-account/action",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({...extra,action,token,confirmed:true,request_id:crypto.randomUUID()})});const x=await r.json();if(!r.ok)throw Error(x.detail);message=x.outcome==="working"?"Outside RTH close order working — position not yet closed":"Broker result: "+x.outcome;}
  catch(e){message=String(e)+" — inspect IBKR before retrying.";}
  finally{busy=false;await refresh();q("[data-result]").textContent=message;}
 }
 if(trigger)trigger.addEventListener("click",()=>{if(d.open)return;page=0;tab="orders";q("[data-result]").textContent="";d.showModal();refresh();});
 q("[data-close]").onclick=()=>{if(!busy&&!pageRoot)d.close();};
 d.addEventListener("cancel",e=>{if(busy)e.preventDefault();});
 q("[data-refresh]").onclick=refresh;
 q("[data-pilot]").onclick=()=>{if(!busy&&!pageRoot){d.close();document.getElementById("openOrders")?.click();}};
 q("[data-tabs]").onclick=e=>{if(e.target.dataset.tab){tab=e.target.dataset.tab;page=0;sortKey="contract";dir=1;render();}};
 q("[data-filter]").oninput=()=>{page=0;render();};
 q("[data-prev]").onclick=()=>{page=Math.max(0,page-1);render();};
 q("[data-next]").onclick=()=>{page++;render();};
 q("[data-cancel]").onclick=()=>send("cancel_all",{},"Cancel every open paper order across the account, including protective stops and targets? Existing positions will remain open.");
 q("[data-reset]").onclick=()=>send("reset_stale",{},"Reset stale local requests after reconnect and broker flat check? Original journal history retained. This is operator review, not broker acknowledgement.");
 q("[data-flatten]").onclick=()=>send("flatten",{},"Cancel ALL paper orders, including protection, then market-close ALL current paper positions?");
 if(pageRoot){render();refresh();}
})();
