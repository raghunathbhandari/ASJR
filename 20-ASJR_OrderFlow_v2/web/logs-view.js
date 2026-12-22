"use strict";
// V1 activity retrieval and bounded browser logging; only load server logs while open.
const ASJRLogs=(()=>{
 const by=id=>document.getElementById(id),dialog=by("logsDialog");
 let activity=[],getSymbol=()=>"SYSTEM",timer=null;
 const logTabs=["trade","data","backfill","ibkr","server","health","application"];
 const serverLogs=Object.fromEntries(logTabs.filter(k=>k!=="trade"&&k!=="data").map(k=>[k,{rows:[],stream:"",cursor:0,status:"Not loaded",health:null,application:null}]));
 let manualState=null,manualBusy=false,manualPolling=false,manualError="";
 let activeLog="trade",logVersion=0,logController=null,dataRows=[],dataLog="",dataStatus="Not loaded";
 const ukLogTime=t=>new Date(t).toLocaleString("en-GB",{timeZone:"Europe/London",hour12:false});
 function selectedLog(){
  if(activeLog==="trade")return activity.join("\n");
  if(activeLog==="data")return dataLog;
  return serverLogs[activeLog].rows.join("\n");
 }
 function renderLog(){
  const out=by("activityLog"),text=selectedLog();
  if(out.textContent!==text){const follow=out.scrollHeight-out.scrollTop-out.clientHeight<24;out.textContent=text;if(follow)out.scrollTop=out.scrollHeight;}
  const isData=activeLog==="data";
  by("dataCoverage").hidden=!isData;by("refreshDataLogs").hidden=!isData;by("manualCandleDownload").hidden=!isData;by("clearActivity").disabled=isData;
  if(isData){by("activityStatus").textContent=dataStatus;const body=by("dataCoverageRows");body.replaceChildren();for(const r of dataRows){const tr=document.createElement("tr");r.forEach((v,i)=>{const td=document.createElement("td");td.textContent=typeof v==="number"?ASJRChartCore.formatNumber(v):String(v);if((i===4||i===5)&&typeof v==="number")td.dataset.gaps=v>0?"yes":"no";tr.append(td);});body.append(tr);}return;}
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
 function renderManual(){
  const s=manualState,b=by("manualCandleDownload");
  b.disabled=manualBusy||manualPolling||!s?.available||s.state==="RUNNING";
  b.textContent=s?.state==="RUNNING"?"Downloading 1m candles…":"Manual Data Downloader";
  by("manualCandleStatus").textContent=s?"Manual downloader: "+s.state+(s.available?"":" · unavailable"):"Downloader status unavailable";
  if(manualError)by("manualCandleStatus").textContent+=" · "+manualError;
  by("manualCandleLog").textContent=(s?.logs||[]).join("\n");
 }
 async function pollManual(){
  if(!dialog.open||activeLog!=="data"||document.hidden||manualPolling||manualBusy)return;
  manualPolling=true;renderManual();
  try{
   const r=await fetch("/api/v2/manual-candles",{cache:"no-store"});
   if(!r.ok)throw Error("HTTP "+r.status);
   const next=await r.json(),wasRunning=manualState?.state==="RUNNING";
   manualState=next;renderManual();
   if(wasRunning&&next.state!=="RUNNING"&&dialog.open&&activeLog==="data")fetchLog(true);
  }catch{manualState=null;renderManual();}
  finally{manualPolling=false;renderManual();}
 }
 async function startManual(){
  if(manualBusy||manualPolling||!manualState?.available||manualState.state==="RUNNING")return;
  manualBusy=true;manualError="";renderManual();
  try{
   const r=await fetch("/api/v2/manual-candles",{method:"POST",headers:{"Content-Type":"application/json"},body:"{}"});
   const next=await r.json();if(!r.ok)throw Error(typeof next.detail==="string"?next.detail:"Request refused");
   manualState=next;
  }catch(e){manualError=String(e);}
  finally{manualBusy=false;renderManual();pollManual();}
 }
 // Data coverage uses existing 1-minute snapshots only when explicitly requested.
 const etClock=new Intl.DateTimeFormat("en-GB",{timeZone:"America/New_York",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hourCycle:"h23"});
 const etParts=ms=>Object.fromEntries(etClock.formatToParts(ms).filter(p=>p.type!=="literal").map(p=>[p.type,p.value]));
 function shiftDay(day,n){const t=new Date(day+"T00:00:00Z");t.setUTCDate(t.getUTCDate()+n);return t.toISOString().slice(0,10);}
 function weekday(day){const n=new Date(day+"T00:00:00Z").getUTCDay();return n!==0&&n!==6;}
 function priorDay(day){let d=shiftDay(day,-1);while(!weekday(d))d=shiftDay(d,-1);return d;}
 function etStamp(day,h,m=0){
  const target=Date.parse(day+"T00:00:00Z")+(h*60+m)*60000;let guess=target;
  for(let i=0;i<3;i++){const p=etParts(guess),seen=Date.parse(p.year+"-"+p.month+"-"+p.day+"T"+p.hour+":"+p.minute+":00Z");guess+=target-seen;}
  return guess/1000;
 }
 function sessionDay(now,future){const p=etParts(now*1000);let d=p.year+"-"+p.month+"-"+p.day;if(Number(p.hour)>=(future||new Date(d+"T00:00:00Z").getUTCDay()===0?18:20))d=shiftDay(d,1);while(!weekday(d))d=shiftDay(d,-1);return d;}
 function sessionWindow(day,future){return [etStamp(shiftDay(day,-1),future||new Date(day+"T00:00:00Z").getUTCDay()===1?18:20),etStamp(day,future?17:20)];}
 function missingRanges(missing){const groups=[];for(const t of missing){const last=groups.at(-1);if(last&&last[1]+60===t)last[1]=t;else groups.push([t,t]);}return groups.map(([a,b])=>ukLogTime(a*1000)+(a===b?"":" → "+ukLogTime(b*1000))).join("\n");}
 function candleCoverage(symbol,d,now){
  if(!Array.isArray(d.bars)||d.symbol!==symbol||d.demo)throw Error("No matching non-demo 1-minute snapshot");
  const future=symbol!=="COHR",d0=d.reference_target_day||sessionDay(now,future),d1=typeof d.reference_day==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(d.reference_day)&&d.reference_day<d0?d.reference_day:priorDay(d0);
  const valid=new Map();for(const b of d.bars)if(Number.isInteger(b.time)&&b.time%60===0&&[b.open,b.high,b.low,b.close].every(v=>Number.isFinite(v)&&v>0)&&b.low<=Math.min(b.open,b.close)&&b.high>=Math.max(b.open,b.close))valid.set(b.time,b);
  const count=ASJRChartCore.formatNumber;
  const output=[],lines=[symbol+" | Stream: "+(d.status||"UNKNOWN")+" | snapshot day "+(d.day||"unknown")];
  for(const [name,day] of [["D0",d0],["D-1",d1]]){
   const set=d.session_levels?.[day], [lo,end]=set?[set.start,set.end]:sessionWindow(day,future),hi=Math.min(end,Math.floor(now/60)*60),rlo=etStamp(day,9,30),rhi=etStamp(day,16);
   const missing=[];let expected=0,available=0,rthGaps=0;
   for(let t=lo;t<hi;t+=60){expected++;if(valid.has(t))available++;else{missing.push(t);if(t>=rlo&&t<rhi)rthGaps++;}}
   output.push([symbol,name+" "+day,expected,available,missing.length,rthGaps]);
   lines.push(name+" "+day+" | "+count(available)+"/"+count(expected)+" candles | "+count(missing.length)+" absent minute(s) | RTH gaps "+count(rthGaps));
   if(missing.length)lines.push(missingRanges(missing));
  }
  const refs=ASJRChartCore.levels(d),keys=["pdh","pdl","ovh","ovl","orh","orl"],provisional=d.reference_provisional||[];
  lines.push("SR snapshot: "+keys.map(k=>k.toUpperCase()+" "+(Number.isFinite(refs[k])?ASJRChartCore.formatPrice(refs[k])+(provisional.includes(k)?" (provisional)":""):"UNAVAILABLE")).join(" | "));
  lines.push("SR values present do not certify full session coverage.");
  for(const [name,day] of [["D0",d0],["D-1",d1]]){const coverage=(d.tick_coverage_by_day||[]).filter(x=>x.day===day);lines.push(name+" historical tick recovery: "+(coverage.length?coverage.map(x=>(x.route?x.route+" ":"")+(x.live_minutes!=null?count(x.live_minutes)+" live, ":"")+count(x.recovered_minutes)+" recovered, "+count(x.pending_minutes)+" pending").join(" | "):"Not reported"));}
  return {rows:output,detail:lines.join("\n")};
 }
 async function fetchData(){
  const token=logVersion,controller=new AbortController();logController=controller;
  dataRows=[];dataLog="";dataStatus="Reading MES, MNQ and COHR 1-minute snapshots…";renderLog();by("refreshDataLogs").disabled=true;
  const details=[],now=Math.floor(Date.now()/1000);let errors=0;
  try{
   for(const symbol of ["MES","MNQ","COHR"]){
    if(controller.signal.aborted||token!==logVersion||activeLog!=="data")return;
    try{
     const r=await fetch("/api/state?"+new URLSearchParams({symbol,minutes:"1",view:"v2"}),{cache:"no-store",signal:controller.signal});
     if(!r.ok)throw Error("HTTP "+r.status);
     const d=await r.json();if(token!==logVersion||controller.signal.aborted||activeLog!=="data")return;
     const result=candleCoverage(symbol,d,now);dataRows.push(...result.rows);details.push(result.detail);
    }catch(e){if(controller.signal.aborted||token!==logVersion)return;errors++;dataRows.push([symbol,"D0 / D-1","—","—","Unknown","Unknown"]);details.push(symbol+" | Coverage unavailable: "+String(e));}
    dataLog=details.join("\n\n");renderLog();
   }
   dataStatus="Checked "+ukLogTime(Date.now())+" UK · "+(errors?errors+" snapshot(s) unavailable":"3 snapshots read")+" · manual refresh; nominal session gaps";
   renderLog();
  }finally{if(logController===controller){logController=null;by("refreshDataLogs").disabled=false;}}
 }
 async function fetchLog(force=false){
  if(!dialog.open||activeLog==="trade"||document.hidden||logController)return;
  if(activeLog==="data"){pollManual();if(force===true)await fetchData();return;}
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
  activeLog=tab;by("refreshDataLogs").disabled=false;
  for(const b of document.querySelectorAll("[data-log-tab]")){const chosen=b.dataset.logTab===tab;b.setAttribute("aria-selected",String(chosen));b.tabIndex=chosen?0:-1;}
  by("activityTabPanel").setAttribute("aria-labelledby","logTab-"+tab);
  renderLog();by("activityLog").scrollTop=activeLog==="data"?0:by("activityLog").scrollHeight;fetchLog(true);
 }

 function stop(){clearInterval(timer);timer=null;logVersion++;if(logController){logController.abort();logController=null;}by("refreshDataLogs").disabled=false;}
 function start(){stop();renderLog();fetchLog(true);timer=setInterval(()=>{pollManual();fetchLog();},5000);}
 function init(symbol){getSymbol=symbol;by("openLogs").onclick=()=>{if(!dialog.open){dialog.showModal();start();}};by("closeLogs").onclick=()=>dialog.close();dialog.addEventListener("close",stop);
 document.querySelectorAll("[data-log-tab]").forEach(b=>{
  b.addEventListener("click",()=>chooseLog(b.dataset.logTab));
  b.addEventListener("keydown",e=>{if(!["ArrowLeft","ArrowRight","Home","End"].includes(e.key))return;e.preventDefault();const i=logTabs.indexOf(activeLog),next=e.key==="Home"?0:e.key==="End"?logTabs.length-1:(i+(e.key==="ArrowRight"?1:-1)+logTabs.length)%logTabs.length;chooseLog(logTabs[next]);by("logTab-"+logTabs[next]).focus();});
 });
 by("refreshDataLogs").onclick=()=>fetchLog(true);
 by("manualCandleDownload").onclick=startManual;
 by("clearActivity").onclick=()=>{if(activeLog==="data")return;if(activeLog==="trade"){activity=[];log("LOG","Cleared browser trade history");}else{serverLogs[activeLog].rows=[];renderLog();}};
 by("copyActivity").onclick=async()=>{try{await navigator.clipboard.writeText(selectedLog());}catch(e){by("activityStatus").textContent="Clipboard unavailable; select log text to copy";}};
 document.addEventListener("visibilitychange",()=>{if(document.hidden&&logController){logVersion++;logController.abort();logController=null;by("refreshDataLogs").disabled=false;}else if(!document.hidden&&dialog.open)fetchLog();});
 }
 return {init,log};
})();
