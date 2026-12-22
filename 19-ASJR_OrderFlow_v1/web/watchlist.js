"use strict";
// Watchlist management: viewing a disabled symbol never enables its feed.
(()=>{
 const by=id=>document.getElementById(id);
 const dialog=by("tickerDialog"),input=by("newTicker"),form=by("tickerForm");
 const message=by("tickerMessage"),save=by("saveTicker"),close=by("cancelTicker"),list=by("tickerEntries");
 let pending=false,state=null;
 const full=document.body.classList.contains("full-workspace");
 function render(data){
  state=data;list.replaceChildren();
  for(const symbol of data.watchlist){
   const row=document.createElement("div");row.className="ticker-entry";
   const name=document.createElement("strong");name.textContent=symbol+(data.futures?.[symbol]?" · FUT":"");
   const flag=document.createElement("span");const enabled=data.enabled?.[symbol]!==false;
   flag.className=enabled?"ticker-on":"ticker-off";
   flag.textContent=enabled?(data.desired.includes(symbol)?"Enabled":"Enabled · queued"):"Disabled";
   const button=document.createElement("button");button.type="button";
   button.textContent=enabled?"Disable":"Enable";button.disabled=pending;
   button.className=enabled?"ticker-disable":"ticker-enable";
   button.addEventListener("click",()=>update({symbol,enabled:!enabled}));
   row.append(name,flag,button);list.append(row);
  }
 }
 function locked(value){pending=value;save.disabled=value;close.disabled=value;input.disabled=value;by("isFuture").disabled=value;if(state)render(state);}
 async function update(payload){
  if(pending)return;
  locked(true);message.textContent="Saving…";
  try{
   const response=await fetch("/api/watchlist",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
   const data=await response.json();
   if(!response.ok)throw Error(typeof data.detail==="string"?data.detail:"Could not save watchlist");
   render(data);
   generation++;
   if(!("enabled" in payload)){
    if(!full){ASJRView.reload(data.selected);return;}
    // The visual page retains the current chart/draft. Only the explicit
    // trading ticker selector may change the instrument and discard a draft.
    input.value="";by("isFuture").checked=false;
   }
   const sel=by("ticker");sel.replaceChildren(...data.watchlist.map(v=>new Option(v,v)));sel.value=chosen||data.selected;
   refresh();message.textContent=full&&! ("enabled" in payload)?"Added "+payload.symbol+" · use Charts → V1.2 Bubbles for other instruments":"Saved";
  }catch(err){message.textContent=err.message||"Could not save watchlist";}
  finally{locked(false);}
 }
 by("addTicker").addEventListener("click",async()=>{
  form.reset();message.textContent="Loading…";list.replaceChildren();state=null;
  dialog.showModal();locked(true);
  try{
   const r=await fetch("/api/watchlist",{cache:"no-store"});if(!r.ok)throw Error("Could not load watchlist");
   render(await r.json());message.textContent="";
  }catch(err){message.textContent=err.message;}
  finally{locked(false);input.focus();}
 });
 close.addEventListener("click",()=>{if(!pending)dialog.close();});
 dialog.addEventListener("cancel",e=>{if(pending)e.preventDefault();});
 form.addEventListener("submit",e=>{
  e.preventDefault();
  const symbol=input.value.trim().toUpperCase();
  if(!/^[A-Z][A-Z0-9.]{0,9}$/.test(symbol)){message.textContent="Enter one US ticker, e.g. COHR";return;}
  if(full&&state?.watchlist.includes(symbol)){message.textContent="Already saved; use Enable or Disable above";return;}
  update({symbol,futures:by("isFuture").checked});
 });
})();
