"use strict";
(()=>{
 const trigger=document.getElementById("transactionReport");
 if(!trigger)return;
 const d=document.createElement("dialog");d.id="transactionReportDialog";d.setAttribute("aria-labelledby","trTitle");
 d.innerHTML='<header class="tr-head"><div><small>ASJR ORDERFLOW / PAPER ACCOUNT</small><h2 id="trTitle">Transaction Report</h2><p>IBKR executions · UK dates and time</p></div><button type="button" data-close aria-label="Close report">×</button></header><form class="tr-filter"><label>From <input type="date" name="start" required></label><label>To <input type="date" name="end" required></label><button type="submit" data-search>Search</button><button type="button" data-today>Today</button><label class="tr-symbol-filter">Symbol <input type="search" data-symbol placeholder="All symbols"></label></form><section data-summary class="tr-summary" aria-label="Realized P&L summary"></section><p class="tr-status" data-status role="status"></p><div class="tr-table"><table><thead><tr><th>Symbol</th><th>Side</th><th>Qty</th><th>Entry time (UK)</th><th>Entry price</th><th>Fill time (UK)</th><th>Fill price</th><th>Gross est.</th><th>Fee</th><th>Realized P&L</th></tr></thead><tbody data-rows></tbody></table></div><div class="tr-pages"><small data-pages></small><button data-prev>Previous</button><button data-next>Next</button></div><footer><small data-note></small></footer>';
 document.body.append(d);
 const q=s=>d.querySelector(s),form=q("form"),start=form.elements.start,end=form.elements.end;
 const today=()=>{const p=new Intl.DateTimeFormat("en-GB",{timeZone:"Europe/London",year:"numeric",month:"2-digit",day:"2-digit"}).formatToParts(new Date());const get=k=>p.find(x=>x.type===k).value;return get("year")+"-"+get("month")+"-"+get("day");};
 let state=null,busy=false,page=0;const pageSize=15;
 const fmt=(v,digits=2)=>v==null||!Number.isFinite(Number(v))?"—":Number(v).toLocaleString("en-GB",{minimumFractionDigits:digits,maximumFractionDigits:digits});
 const money=(v,c)=>v==null?"—":(v>0?"+":"")+fmt(v)+" "+(c||"");
 const stamp=v=>v?new Date(v).toLocaleString("en-GB",{timeZone:"Europe/London",day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit",second:"2-digit",hourCycle:"h23"}):"—";
 const add=(parent,tag,value,cls)=>{const e=document.createElement(tag);e.textContent=value;if(cls)e.className=cls;parent.append(e);return e;};
 const tone=v=>v==null?"":v>0?"tr-gain":v<0?"tr-loss":"";
 function render(){
  const summary=q("[data-summary]"),tbody=q("[data-rows]");summary.replaceChildren();tbody.replaceChildren();
  const filter=q("[data-symbol]").value.trim().toUpperCase();
  const rows=(state?.rows||[]).filter(r=>!filter||[r.symbol,r.contract].some(s=>String(s||"").toUpperCase().includes(filter)));
  if(state){
   for(const s of state.summaries){
    const box=document.createElement("div");box.className="tr-currency";summary.append(box);
    add(box,"h3",s.currency+" · reported realized P&L");
    const grid=document.createElement("div");grid.className="tr-metrics";box.append(grid);
    for(const [label,value,cls] of [["Gains",money(s.gain,s.currency),"tr-gain"],["Losses",money(s.loss,s.currency),"tr-loss"],["Net realized",money(s.net,s.currency),tone(s.net)],["Reported fees",money(s.fees,s.currency),""]]){
     const m=document.createElement("div");grid.append(m);add(m,"small",label);add(m,"strong",value,cls);
    }
    add(box,"small",s.winners+" positive / "+s.losers+" negative realized executions · "+s.unknown+" P&L unverified · "+s.fee_unknown+" fee records unverified");
   }
   q("[data-note]").textContent=state.coverage+" Summary covers the entire selected date range; symbol filter affects the table only.";
  }else q("[data-note]").textContent="";
  const empty=message=>{const tr=document.createElement("tr"),td=add(tr,"td",message,"tr-empty");td.colSpan=10;tbody.append(tr);};
  page=Math.min(page,Math.max(0,Math.ceil(rows.length/pageSize)-1));
  if(!rows.length)empty(busy?"Loading broker records…":state?"No available executions match this selection.":"Select dates and Search.");
  for(const r of rows.slice(page*pageSize,(page+1)*pageSize)){
   const tr=document.createElement("tr");tbody.append(tr);
   add(tr,"td",r.contract||r.symbol,"tr-symbol");add(tr,"td",r.side,r.side==="BUY"?"tr-gain":"tr-loss");
   add(tr,"td",fmt(r.quantity,4),"tr-num");add(tr,"td",stamp(r.entry_time));add(tr,"td",fmt(r.entry_price,4),"tr-num");
   add(tr,"td",stamp(r.time));add(tr,"td",fmt(r.price,4),"tr-num");
   add(tr,"td",money(r.gross,r.currency),"tr-num "+tone(r.gross));add(tr,"td",money(r.commission,r.commission_currency),"tr-num");
   add(tr,"td",money(r.realized,r.commission_currency||r.currency),"tr-num "+tone(r.realized));
  }
  q("[data-pages]").textContent=rows.length?(page*pageSize+1)+"–"+Math.min(rows.length,(page+1)*pageSize)+" of "+rows.length+" executions":"0 executions";
  q("[data-prev]").disabled=busy||page===0;q("[data-next]").disabled=busy||(page+1)*pageSize>=rows.length;
  q("[data-search]").disabled=busy;q("[data-today]").disabled=busy;
 }
 function setToday(){const v=today();start.max=end.max=v;start.value=end.value=v;}
 async function load(){
  if(busy)return;
  if(!start.value||!end.value||start.value>end.value||end.value>today()){q("[data-status]").textContent="Select a valid From/To date range.";return;}
  busy=true;state=null;page=0;render();q("[data-status]").textContent="Loading available IBKR executions…";
  try{const r=await fetch("/api/transaction-report?"+new URLSearchParams({start:start.value,end:end.value}),{cache:"no-store"});const x=await r.json();if(!r.ok)throw Error(x.detail||"Report unavailable");state=x;q("[data-status]").textContent=x.start+" to "+x.end+" · "+x.fills+" available executions · "+x.refresh;}
  catch(e){q("[data-status]").textContent=String(e);}
  finally{busy=false;render();}
 }
 trigger.onclick=()=>{if(d.open)return;setToday();q("[data-symbol]").value="";d.showModal();load();};
 form.onsubmit=e=>{e.preventDefault();load();};q("[data-today]").onclick=()=>{setToday();load();};
 q("[data-symbol]").oninput=()=>{page=0;render();};
 q("[data-prev]").onclick=()=>{page--;render();};q("[data-next]").onclick=()=>{page++;render();};
 q("[data-close]").onclick=()=>d.close();
})();
