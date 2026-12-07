"use strict";
const ASJRView=(()=>{
 const by=id=>document.getElementById(id);
 const valid=s=>typeof s==="string"&&/^[A-Z][A-Z0-9.]{0,9}$/.test(s);
 const url=new URL(window.location.href), symbol=url.searchParams.get("symbol"), tf=url.searchParams.get("tf"), mode=url.searchParams.get("view");
 const initialSymbol=valid(symbol)?symbol:"";
 const timeframeNames={"1":"1m","5":"5m","15":"15m","60":"1Hr","240":"4Hr"};
 if(Object.hasOwn(timeframeNames,tf)&&[...document.querySelectorAll("[data-tf]")].some(b=>b.dataset.tf===tf))by("tf").value=tf;
 if(by("mode")&&[...by("mode").options].some(o=>o.value===mode))by("mode").value=mode;
 // A ticker switch is a fresh chart view, not a return to the old page scroll.
 if("scrollRestoration" in history)history.scrollRestoration="manual";
 function topOfPage(){
  window.scrollTo({top:0,left:0,behavior:"instant"});
  const pane=by("fullTradePane"),chartPane=document.querySelector(".full-chart-pane");
  for(const el of [pane,chartPane])if(el)el.scrollTop=0;
 }
 if(!url.hash){
  topOfPage();
  window.addEventListener("pageshow",e=>{
   if(!e.persisted&&!window.location.hash)topOfPage();
  },{once:true});
 }
 let switching=false;
 function target(symbol){
  const u=new URL(window.location.href);
  if(valid(symbol))u.searchParams.set("symbol",symbol);else u.searchParams.delete("symbol");
  u.searchParams.set("tf",by("tf").value);
  if(by("mode"))u.searchParams.set("view",by("mode").value);
  return u;
 }
 function remember(symbol){
  if(switching||!valid(symbol))return;
  const u=target(symbol);
  if(u.href!==window.location.href)window.history.replaceState(null,"",u.href);
 }
 function reload(symbol){
  if(!valid(symbol))throw Error("Invalid ticker");
  switching=true;
  const u=target(symbol);
  // Activity Logs links add a fragment; never carry that fragment to a new ticker.
  u.hash="";
  if("scrollRestoration" in history)history.scrollRestoration="manual";
  topOfPage();
  if(u.href===window.location.href)window.location.reload();else window.location.assign(u.href);
 }
 async function select(symbol,previous,invalidate){
  if(switching||!valid(symbol))return;
  switching=true;invalidate();
  by("ticker").disabled=true;by("addTicker").disabled=true;
  by("status").textContent="SWITCHING";
  try{
   const r=await fetch("/api/select",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({symbol})});
   if(!r.ok)throw Error("Selection failed: "+r.status);
   if((await r.json()).selected!==symbol)throw Error("Unexpected selected ticker");
   reload(symbol);
  }catch(e){
   switching=false;by("ticker").disabled=false;by("addTicker").disabled=false;
   by("ticker").value=previous;by("status").textContent="SELECTION FAILED";by("error").textContent=String(e);
  }
 }
 function watermark(ctx,symbol,tf,right,bottom,color="#c4c8cc"){
  if(!valid(symbol)||!Object.hasOwn(timeframeNames,String(tf)))return;
  ctx.save();ctx.globalAlpha=.09;ctx.fillStyle=color;
  ctx.font="600 "+Math.round(Math.max(24,Math.min(64,right*.12)))+"px system-ui, sans-serif";
  ctx.textAlign="center";ctx.textBaseline="middle";
  ctx.fillText(symbol+" · "+timeframeNames[String(tf)],right/2,bottom/2,right*.78);ctx.restore();
 }
 return {initialSymbol,remember,reload,select,watermark,get switching(){return switching;}};
})();
