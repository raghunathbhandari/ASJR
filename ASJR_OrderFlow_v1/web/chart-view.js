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

/* Display-only session profiles; both sides use the chart's exact price scale. */
const ASJRSessionProfiles=(()=>{
 function lane(right){return Math.min(150,Math.max(34,right*.16));}
 function profiles(ctx,series,s,right,floor,colors={}){
  if(right<100||floor<40)return;
  const width=lane(right),previous=s.previous_session_profile,current=s.current_session_profile;
  const neutral=colors.profile||"#84949a",text=colors.text||"#b7c0c5",bg=colors.bg||"#111315";
  ctx.save();ctx.beginPath();ctx.rect(0,0,right,floor);ctx.clip();
  if(previous?.rows?.length&&previous.step>0){
   const max=previous.rows.reduce((a,v)=>Math.max(a,v),1);
   for(let i=0;i<previous.rows.length;i++){
    const v=previous.rows[i];if(!(v>0))continue;
    const lo=previous.bottom+i*previous.step,hi=lo+previous.step;
    const y0=series.priceToCoordinate(lo),y1=series.priceToCoordinate(hi);
    if(y0==null||y1==null)continue;
    const h=Math.abs(y0-y1),w=(width-6)*v/max;
    ctx.globalAlpha=.66;ctx.fillStyle=neutral;ctx.fillRect(2,Math.min(y0,y1),w,Math.max(1,h-.5));
   }
  }
  const rows=current?.rows||[],bins=new Map();
  // Merge screen-neighbouring price rows when zoomed out; preserve observed volume.
  for(const r of rows){
   const y=series.priceToCoordinate(r.price);
   if(y==null||!Number.isFinite(y))continue;
   const k=Math.floor(y/5),b=bins.get(k)||{volume:0,delta:0};
   b.volume+=Number(r.volume)||0;b.delta+=Number(r.delta)||0;bins.set(k,b);
  }
  const peak=[...bins.values()].reduce((m,r)=>Math.max(m,r.volume),1);
  for(const [k,r] of bins){
   if(r.volume<=0)continue;
   const w=(width-6)*r.volume/peak;
   ctx.globalAlpha=.82;ctx.fillStyle=neutral;ctx.fillRect(right-2-w,k*5,w,4.5);
   if(r.delta){ctx.globalAlpha=1;ctx.fillStyle=r.delta>0?(colors.profileBuy||"#52b88c"):(colors.profileSell||"#d16a7a");ctx.fillRect(right-3,k*5,2,4.5);}
  }
  ctx.globalAlpha=1;ctx.font="600 10px system-ui";ctx.textBaseline="top";
  const label=(x,align,title,sub)=>{ctx.textAlign=align;ctx.fillStyle=bg;ctx.globalAlpha=.88;const w=Math.max(ctx.measureText(title).width,ctx.measureText(sub).width)+8;ctx.fillRect(align==="left"?x-3:x-w+3,3,w,28);ctx.globalAlpha=1;ctx.fillStyle=text;ctx.fillText(title,x,5);ctx.font="9px system-ui";ctx.fillText(sub,x,17);ctx.font="600 10px system-ui";};
  label(5,"left","D-1 VP · EST",previous?.day||"Unavailable");
  label(right-5,"right","D0 VP · TICKS",current?.day||"Unavailable");
  ctx.restore();
 }
 function delta(ctx,chart,bars,right,bottom,colors={}){
  if(bottom<40||right<40)return;
  const h=24,y=bottom-h,spacing=chart.timeScale().options().barSpacing||12;
  ctx.save();ctx.beginPath();ctx.rect(0,y,right,h);ctx.clip();ctx.fillStyle=colors.strip||"#20262a";ctx.fillRect(0,y,right,h);
  const visible=[];
  for(const b of bars||[]){const x=chart.timeScale().timeToCoordinate(b.time);if(x!=null&&x>=0&&x<=right)visible.push({x,b});}
  const max=visible.reduce((m,v)=>Math.max(m,Math.abs(v.b.delta||0)),1),w=Math.max(1,Math.min(70,spacing-2));
  for(const {x,b} of visible){
   const v=b.delta;
   if(v==null){ctx.fillStyle=colors.missing||"#353e44";ctx.fillRect(x-w/2,y+3,w,18);continue;}
   const bh=Math.max(1,Math.abs(v)/max*10);
   ctx.fillStyle=v>=0?(colors.posBar||"#35a678"):(colors.negBar||"#bb526e");
   ctx.fillRect(x-w/2,y+12-(v>=0?bh:0),w,bh);
   if(w>=34){ctx.font="9px system-ui";ctx.textAlign="center";ctx.textBaseline="top";ctx.fillStyle=colors.text||"#c8d0d7";ctx.fillText((v>0?"+":"")+Math.round(v),x,y+2,w-2);}
  }
  ctx.restore();
 }
 return {lane,profiles,delta};
})();
