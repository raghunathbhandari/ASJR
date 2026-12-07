"use strict";
(()=>{
 const trigger=document.getElementById("transactionReport"),root=document.getElementById("transactionReportPage");
 if(trigger){
  trigger.onclick=()=>{const url=new URL("/static/transaction-report.html",location.origin);url.searchParams.set("return",location.pathname+location.search);window.open(url.href,"_blank","noopener");};
  return;
 }
 if(!root)return;
 const q=s=>root.querySelector(s),form=q("form"),start=form.elements.start,end=form.elements.end;
 const returnPath=new URLSearchParams(location.search).get("return");
 if(returnPath){try{const u=new URL(returnPath,location.origin);if(u.origin===location.origin&&["/static/visual-full.html","/static/visual-v1.html","/static/institutional-v1.html"].includes(u.pathname)){for(const a of document.querySelectorAll("[data-return]"))a.href=u.pathname+u.search;}}catch{}}
 const today=()=>{const p=new Intl.DateTimeFormat("en-GB",{timeZone:"Europe/London",year:"numeric",month:"2-digit",day:"2-digit"}).formatToParts(new Date());const get=k=>p.find(x=>x.type===k).value;return get("year")+"-"+get("month")+"-"+get("day");};
 let state=null,busy=false,page=0,tab="closed";const pageSize=20;
 const fmt=(v,digits=2,min=digits)=>v==null||!Number.isFinite(Number(v))?"—":Number(v).toLocaleString("en-GB",{minimumFractionDigits:min,maximumFractionDigits:digits});
 const money=(v,c)=>v==null?"—":(v>0?"+":"")+fmt(v)+" "+(c||"");
 const stamp=v=>v?new Date(v).toLocaleString("en-GB",{timeZone:"Europe/London",day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit",second:"2-digit",hourCycle:"h23"}):"—";
 const add=(parent,tag,value,cls)=>{const e=document.createElement(tag);e.textContent=value;if(cls)e.className=cls;parent.append(e);return e;};
 const tone=v=>v==null?"muted":v>0?"gain":v<0?"loss":"";
 const tabs={closed:"Closed trades",all:"All executions",gain:"Gains",loss:"Losses"};
 const test={closed:r=>r.gross!=null||r.realized!=null,all:()=>true,gain:r=>r.realized!=null&&r.realized>0,loss:r=>r.realized!=null&&r.realized<0};
 function render(){
  const summary=q("[data-summary]"),tbody=q("[data-rows]"),head=q("[data-head]");summary.replaceChildren();tbody.replaceChildren();head.replaceChildren();
  const filter=q("[data-symbol]").value.trim().toUpperCase();
  const filtered=(state?.rows||[]).filter(r=>!filter||[r.symbol,r.contract].some(s=>String(s||"").toUpperCase().includes(filter)));
  const rows=filtered.filter(test[tab]);
  for(const b of root.querySelectorAll("[data-tab]")){const k=b.dataset.tab;b.setAttribute("aria-pressed",String(k===tab));b.replaceChildren(document.createTextNode(tabs[k]));if(state)add(b,"span",String(filtered.filter(test[k]).length),"tab-count");}
  q("[data-tab-note]").textContent=tab==="closed"?"Matched ASJR exits or executions with broker-reported realized P&L. Partial exits are separate rows.":tab==="all"?"Every available broker fill, including opening executions.": "Only executions with confirmed "+(tab==="gain"?"positive":"negative")+" broker-reported realized P&L.";
  const summaries=state?.summaries?.length?state.summaries:[{currency:"",gain:null,loss:null,net:null,fees:null,known:0,unknown:0,winners:0,losers:0,fee_unknown:0}];
  for(const s of summaries){
   const box=document.createElement("div");summary.append(box);add(box,"h2",s.currency?s.currency+" · Selected period":"Selected period","currency-heading");
   const grid=document.createElement("div");grid.className="metrics";box.append(grid);
   for(const [label,value,cls,unit] of [["Net realized P&L",s.net,tone(s.net),s.currency],["Total gains",s.gain,"gain",s.currency],["Total losses",s.loss,"loss",s.currency],["Reported fees",s.fees,"",s.currency],["Executions",state?(state.rows||[]).filter(r=>(r.commission_currency||r.currency||"Unknown")===s.currency).length:null,"","fills"]]){
    const m=document.createElement("div");m.className="metric";grid.append(m);add(m,"small",label);add(m,"strong",value==null?"—":label==="Executions"?String(value):(value>0&&label!=="Reported fees"?"+":"")+fmt(value),cls);add(m,"span",unit||"","unit");
   }
   if(state&&s.currency)add(box,"p",s.winners+" positive / "+s.losers+" negative realized executions · "+s.unknown+" P&L unverified · "+s.fee_unknown+" fee records unverified","summary-note");
  }
  const closed=tab!=="all";
  const columns=closed?["Symbol","Exit side","Qty","Entry time (UK)","Entry price","Exit time (UK)","Exit price","Gross est.","Fee","Realized P&L"]:["Symbol","Side","Qty","Fill time (UK)","Fill price","Gross est.","Fee","Realized P&L"];
  const trh=document.createElement("tr");head.append(trh);for(const label of columns)add(trh,"th",label,["Qty","Entry price","Exit price","Fill price","Gross est.","Fee","Realized P&L"].includes(label)?"num":"");
  const empty=message=>{const tr=document.createElement("tr"),td=add(tr,"td",message,"empty");td.colSpan=columns.length;tbody.append(tr);};
  page=Math.min(page,Math.max(0,Math.ceil(rows.length/pageSize)-1));
  if(!rows.length)empty(busy?"Loading broker records…":state?"No available records in this tab. Select All executions to inspect opening or unverified fills.":"Select dates and Search.");
  for(const r of rows.slice(page*pageSize,(page+1)*pageSize)){
   const tr=document.createElement("tr");tbody.append(tr);
   add(tr,"td",r.contract||r.symbol||"—","sym");add(tr,"td",r.side||"—","side "+(r.side==="BUY"?"gain":"loss"));
   add(tr,"td",fmt(r.quantity,4,0),"num");
   if(closed){add(tr,"td",stamp(r.entry_time));add(tr,"td",fmt(r.entry_price,4,2),"num");}
   add(tr,"td",stamp(r.time));add(tr,"td",fmt(r.price,4,2),"num");
   add(tr,"td",money(r.gross,r.currency),"num "+tone(r.gross));add(tr,"td",money(r.commission,r.commission_currency),"num");
   add(tr,"td",money(r.realized,r.commission_currency||r.currency),"num "+tone(r.realized));
  }
  q("[data-pages]").textContent=rows.length?(page*pageSize+1)+"–"+Math.min(rows.length,(page+1)*pageSize)+" of "+rows.length+" records":"0 records";
  q("[data-prev]").disabled=busy||page===0;q("[data-next]").disabled=busy||(page+1)*pageSize>=rows.length;
  q("[data-search]").disabled=q("[data-today]").disabled=q("[data-refresh]").disabled=busy;
  start.disabled=end.disabled=busy;
  q("[data-note]").textContent=state?state.coverage+" Summary covers the selected date range, across symbols. Tabs and symbol search filter the table only.":"Realized P&L and fees come from available IBKR records. Missing amounts are not assumed to be zero.";
 }
 function setToday(){const v=today();start.max=end.max=v;start.value=end.value=v;}
 async function load(){
  if(busy)return;
  const status=q("[data-status]");status.classList.remove("error");
  if(!start.value||!end.value||start.value>end.value||end.value>today()){status.textContent="Select a valid From/To date range.";status.classList.add("error");return;}
  busy=true;state=null;page=0;render();status.textContent="Loading available IBKR executions…";
  try{const r=await fetch("/api/transaction-report?"+new URLSearchParams({start:start.value,end:end.value}),{cache:"no-store"});const x=await r.json();if(!r.ok)throw Error(x.detail||"Report unavailable");state=x;status.textContent=x.start+" to "+x.end+" · "+x.fills+" available executions · "+x.refresh;}
  catch(e){status.textContent=String(e);status.classList.add("error");}
  finally{busy=false;render();}
 }
 form.onsubmit=e=>{e.preventDefault();load();};q("[data-today]").onclick=()=>{setToday();load();};q("[data-refresh]").onclick=load;
 q("[data-symbol]").oninput=()=>{page=0;render();};
 for(const b of root.querySelectorAll("[data-tab]"))b.onclick=()=>{tab=b.dataset.tab;page=0;render();};
 q("[data-prev]").onclick=()=>{page--;render();};q("[data-next]").onclick=()=>{page++;render();};
 setToday();load();
})();
