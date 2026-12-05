"use strict";
(()=>{
 const by=id=>document.getElementById(id),dialog=by("diagnosticDialog"),out=by("diagnosticResult"),status=by("diagnosticStatus");
 let running=false;
 async function run(){
  if(!dialog.open)dialog.showModal();
  if(running)return;
  running=true;by("rerunDiagnostic").disabled=true;status.textContent="Checking dependencies…";out.textContent="";
  const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),35000);
  try{
   const r=await fetch("/api/diagnostics",{method:"POST",headers:{"Content-Type":"application/json"},body:"{}",signal:controller.signal,cache:"no-store"});
   if(!r.ok)throw Error("HTTP "+r.status);
   const d=await r.json();status.textContent=d.time+" | "+d.overall;
   const lines=[];
   if(d.first_failure)lines.push("FIRST FAILURE: "+d.first_failure.name+" | "+d.first_failure.action,"");
   else lines.push("No definite failure; inspect WARN/UNKNOWN.","");
   d.checks.forEach((x,i)=>{lines.push(String(i+1).padStart(2,"0")+" "+x.status+" "+x.name+" | "+x.evidence);if(x.action&&["FAIL","WARN","UNKNOWN"].includes(x.status))lines.push("   Next: "+x.action);});
   out.textContent=lines.join("\n")+"\n\nRead-only. No repair or order sent.";
  }catch(e){
   status.textContent="Health Check unavailable";
   out.textContent="Use SSH: cd /root/trading/ASJR/ASJR_OrderFlow_v1 && bash bot.sh healthcheck\nDiscord: !runSCommand orderflow-healthcheck\n"+String(e);
  }finally{clearTimeout(timeout);running=false;by("rerunDiagnostic").disabled=false;}
 }
 document.querySelectorAll("[data-health-check]").forEach(b=>b.addEventListener("click",run));
 by("rerunDiagnostic").onclick=run;
 by("closeDiagnostic").onclick=()=>dialog.close();
 by("copyDiagnostic").onclick=async()=>{try{await navigator.clipboard.writeText(status.textContent+"\n"+out.textContent);}catch(e){status.textContent="Clipboard unavailable; select the report to copy";}};
})();
