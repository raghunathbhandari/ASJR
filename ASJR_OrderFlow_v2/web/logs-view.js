"use strict";
// V1 activity retrieval and bounded browser logging; only load server logs while open.
const ASJRLogs=(()=>{
 const by=id=>document.getElementById(id),dialog=by("logsDialog");
 let activity=[],getSymbol=()=>"SYSTEM",timer=null;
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
  activity.push(ukLogTime(Date.now())+" | "+(getSymbol()||"SYSTEM")+" | "+event+(safe?" | "+safe:""));
  if(activity.length>180)activity.shift();
  if(activeLog==="trade")renderLog();
 };
 async function fetchLog(){
  if(!dialog.open||activeLog==="trade"||document.hidden||logController)return;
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

 function stop(){clearInterval(timer);timer=null;logVersion++;if(logController){logController.abort();logController=null;}}
 function start(){stop();renderLog();fetchLog();timer=setInterval(fetchLog,5000);}
 function init(symbol){getSymbol=symbol;by("openLogs").onclick=()=>{if(!dialog.open){dialog.showModal();start();}};by("closeLogs").onclick=()=>dialog.close();dialog.addEventListener("close",stop);
 document.querySelectorAll("[data-log-tab]").forEach(b=>{
  b.addEventListener("click",()=>chooseLog(b.dataset.logTab));
  b.addEventListener("keydown",e=>{if(!["ArrowLeft","ArrowRight","Home","End"].includes(e.key))return;e.preventDefault();const i=logTabs.indexOf(activeLog),next=e.key==="Home"?0:e.key==="End"?logTabs.length-1:(i+(e.key==="ArrowRight"?1:-1)+logTabs.length)%logTabs.length;chooseLog(logTabs[next]);by("logTab-"+logTabs[next]).focus();});
 });
 by("clearActivity").onclick=()=>{if(activeLog==="trade"){activity=[];log("LOG","Cleared browser trade history");}else{serverLogs[activeLog].rows=[];renderLog();}};
 by("copyActivity").onclick=async()=>{try{await navigator.clipboard.writeText(selectedLog());}catch(e){by("activityStatus").textContent="Clipboard unavailable; select log text to copy";}};
 document.addEventListener("visibilitychange",()=>{if(document.hidden&&logController){logVersion++;logController.abort();logController=null;}else if(!document.hidden&&dialog.open)fetchLog();});
 }
 return {init,log};
})();
