"use strict";
const ASJRTradeHistory=(()=>{
 const limit=20;
 function ukDay(date=new Date()){
  const p=new Intl.DateTimeFormat("en-GB",{timeZone:"Europe/London",year:"numeric",month:"2-digit",day:"2-digit"}).formatToParts(date);
  const f=k=>p.find(x=>x.type===k).value;return f("year")+"-"+f("month")+"-"+f("day");
 }
 function formatNumber(n){return Number.isFinite(n)?n.toLocaleString("en-GB",{maximumFractionDigits:4}):"—";}
 function price(n){return Number.isFinite(n)?n.toLocaleString("en-GB",{minimumFractionDigits:2,maximumFractionDigits:2,useGrouping:true}):"—";}
 function money(n,c){return Number.isFinite(n)?(n>0?"+":"")+n.toLocaleString("en-GB",{minimumFractionDigits:2,maximumFractionDigits:2,useGrouping:true})+(c?" "+c:""):"—";}
 function ukTime(v){const t=typeof v==="string"?Date.parse(v):NaN;return Number.isFinite(t)?new Date(t).toLocaleString("en-GB",{timeZone:"Europe/London",hourCycle:"h23"}):"—";}
 function normalize(tab,data,day){
  if(tab==="filled"){
   if(data?.mode!=="PAPER"||!Array.isArray(data.filled))throw Error("Paper history unavailable");
   return {headers:["Contract","Side","Filled qty","Average price","Broker time","Status"],note:data.fill_status||"Available broker history only",rows:data.filled.map(r=>[r.contract||r.symbol||"—",r.side||"—",formatNumber(r.filled),price(r.price),r.time||"—",r.status||"—"])};
  }
  if(tab!=="today"||data?.start!==day||data?.end!==day||!Array.isArray(data.rows))throw Error("Today’s report unavailable");
  return {headers:["Contract","Side","Qty","Time UK","Fill price","Gross est.","Fee","Realized P&L"],note:[data.refresh,data.coverage].filter(Boolean).join(" · "),rows:data.rows.map(r=>[r.contract||r.symbol||"—",r.side||"—",formatNumber(r.quantity),ukTime(r.time),price(r.price),money(r.gross,r.currency),money(r.commission,r.commission_currency),money(r.realized,r.commission_currency||r.currency)])};
 }
 if(typeof document==="undefined")return {normalize,ukDay};
 function init(adapter,getDraft,log){
  const by=id=>document.getElementById(id),blotter=by("blotter");let tab="running",data=null,page=0,controller=null,seq=0,busy=false;
  function row(parent,values,tag){const tr=document.createElement("tr");for(const v of values){const td=document.createElement(tag);td.textContent=v;tr.append(td);}parent.append(tr);}
  function paint(){
   by("runningBlotter").hidden=tab!=="running";by("historyBlotter").hidden=tab==="running";
   for(const b of document.querySelectorAll("[data-blotter]")){b.setAttribute("aria-pressed",String(b.dataset.blotter===tab));b.disabled=busy;}
   by("historyRefresh").disabled=busy;
   const head=by("historyHead"),body=by("historyRows");head.replaceChildren();body.replaceChildren();
   const total=data?.rows.length||0;page=Math.min(page,Math.max(0,Math.ceil(total/limit)-1));
   if(data){row(head,data.headers,"th");for(const r of data.rows.slice(page*limit,(page+1)*limit))row(body,r,"td");}
   by("historyCount").textContent=data?(total?String(page*limit+1)+"–"+Math.min(total,(page+1)*limit)+" of "+total:"0 available records"):"";
   by("historyPrev").disabled=busy||page===0;by("historyNext").disabled=busy||(page+1)*limit>=total;
  }
  async function load(){
   if(tab==="running"||busy||!blotter.open||document.hidden)return;
   if(adapter.busy||getDraft()){by("historyStatus").textContent="Finish the current trading action or local draft before refreshing history.";return;}
   busy=true;adapter.setHistoryBusy(true);data=null;page=0;paint();
   const own=++seq,which=tab,day=ukDay(),ctl=new AbortController();controller=ctl;
   const timeout=setTimeout(()=>ctl.abort(),30000);
   by("historyStatus").textContent="Loading available paper records…";
   try{
    const path=which==="filled"?"/api/paper-account":"/api/transaction-report?start="+day+"&end="+day;
    const response=await fetch(path,{cache:"no-store",signal:ctl.signal});if(!response.ok)throw Error("Report unavailable");
    const next=normalize(which,await response.json(),day);
    if(seq!==own||which!==tab||!blotter.open||document.hidden)return;
    data=next;by("historyStatus").textContent=(next.note||"Available paper records")+" · Retrieved "+new Date().toLocaleTimeString("en-GB",{timeZone:"Europe/London"})+" UK";
    log("REPORT","Paper "+which+" records loaded");
   }catch(e){if(seq===own){data=null;by("historyStatus").textContent="History unavailable or request expired; not an empty account. Refresh manually.";}}
   finally{clearTimeout(timeout);if(controller===ctl){controller=null;busy=false;adapter.setHistoryBusy(false);paint();}}
  }
  function abandon(){seq++;data=null;page=0;if(controller)controller.abort();by("historyStatus").textContent="Records cleared; refresh to retrieve available history.";paint();}
  for(const b of document.querySelectorAll("[data-blotter]"))b.onclick=()=>{if(busy||b.dataset.blotter===tab)return;tab=b.dataset.blotter;data=null;page=0;paint();if(tab!=="running")load();};
  by("historyRefresh").onclick=load;by("historyPrev").onclick=()=>{page--;paint();};by("historyNext").onclick=()=>{page++;paint();};
  blotter.addEventListener("toggle",()=>{if(!blotter.open)abandon();});
  document.addEventListener("visibilitychange",()=>{if(document.hidden)abandon();});window.addEventListener("pagehide",abandon);
  paint();return {load};
 }
 return {init,normalize,ukDay};
})();
if(typeof module!=="undefined")module.exports=ASJRTradeHistory;
