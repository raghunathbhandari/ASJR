"use strict";
// Shared toolbar controls for every version; data renderer stays unchanged.
(()=>{
 const by=id=>document.getElementById(id);
 const dialog=by("tickerDialog"),input=by("newTicker"),form=by("tickerForm");
 const message=by("tickerMessage"),save=by("saveTicker"),cancel=by("cancelTicker");
 let pending=false;
 by("addTicker").addEventListener("click",()=>{
  form.reset();message.textContent="";dialog.showModal();input.focus();
 });
 cancel.addEventListener("click",()=>{if(!pending)dialog.close();});
 dialog.addEventListener("cancel",e=>{if(pending)e.preventDefault();});
 form.addEventListener("submit",async e=>{
  e.preventDefault();
  if(pending)return;
  const symbol=input.value.trim().toUpperCase();
  if(!/^[A-Z][A-Z0-9.]{0,9}$/.test(symbol)){message.textContent="Enter one US ticker, e.g. COHR";return;}
  pending=true;save.disabled=true;cancel.disabled=true;message.textContent="Saving…";
  try{
   const r=await fetch("/api/watchlist",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({symbol})});
   const data=await r.json();
   if(!r.ok)throw Error(typeof data.detail==="string"?data.detail:"Could not add ticker");
   // Invalidate any in-flight response for the previous ticker.
   generation++;chosen=data.selected;latest=null;
   const sel=by("ticker");sel.replaceChildren(...data.watchlist.map(v=>new Option(v,v)));sel.value=chosen;
   if(series){series.setData([]);lines.forEach(l=>series.removePriceLine(l));lines=[];}
   overlay.getContext("2d").clearRect(0,0,overlay.width,overlay.height);
   by("empty").textContent="Waiting for "+chosen+" live ticks and today's backfill…";
   by("empty").style.display="block";
   dialog.close();refresh();
  }catch(err){message.textContent=err.message||"Could not add ticker";}
  finally{pending=false;save.disabled=false;cancel.disabled=false;}
 });
})();
