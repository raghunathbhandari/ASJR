"use strict";
const ASJRVP=(()=>{
 const qty=n=>Number.isFinite(n)?n.toLocaleString("en-GB",{maximumFractionDigits:2}):"—";
 const price=n=>Number.isFinite(n)?n.toFixed(2):"—";
 const signed=n=>Number.isFinite(n)?(n>0?"+":"")+qty(n):"—";
 const utc=new Intl.DateTimeFormat("en-GB",{timeZone:"Europe/London",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",second:"2-digit",timeZoneName:"short"});
 function totals(b){
  const rows=(b?.footprint||[]).filter(r=>Number.isFinite(r.cents)&&["buy","sell","unknown"].every(k=>Number.isFinite(r[k])&&r[k]>=0));
  if(!rows.length)return null;
  const t=rows.reduce((a,r)=>{for(const k of ["buy","sell","unknown"])a[k]+=r[k];return a;},{buy:0,sell:0,unknown:0});
  return {...t,delta:t.buy-t.sell,volume:t.buy+t.sell+t.unknown,rows};
 }
 function ranges(levels){
  const groups=new Map();
  for(const [name,p] of Object.entries(levels||{}))if(Number.isFinite(p)){
   const k=Math.round(p*1e6)/1e6;
   if(!groups.has(k))groups.set(k,[]);
   groups.get(k).push(name.replace(/_est$/," ~").replace(/^rthh$/i,"RTH H").replace(/^rthl$/i,"RTH L").toUpperCase());
  }
  const g=[...groups].sort((a,b)=>b[0]-a[0]);
  return g.slice(1).map(([lo,l],i)=>({hi:g[i][0],lo,upper:g[i][1].join(" / "),lower:l.join(" / "),distance:g[i][0]-lo}));
 }
 function nodes(profile,bin){
  if(!Number.isInteger(bin)||bin<=0)return [];
  const by=new Map((profile||[]).filter(r=>Number.isFinite(r.price)&&Number.isFinite(r.volume)&&r.volume>0).map(r=>[Math.round(r.price*100),r.volume]));
  const out=[];
  for(const [p,v] of by){
   const neighbors=[-2,-1,1,2].map(i=>by.get(p+i*bin));
   if(neighbors.some(x=>!Number.isFinite(x)))continue;
   const mean=neighbors.reduce((a,b)=>a+b,0)/4;
   const kind=v>Math.max(...neighbors)&&v>=1.5*mean?"HVN":v<Math.min(...neighbors)&&v<=.5*mean?"LVN":null;
   if(kind)out.push({kind,price:p/100,volume:v,ratio:v/mean});
  }
  return out.sort((a,b)=>b.price-a.price);
 }
 if(typeof document==="undefined")return {totals,ranges,nodes};
 let state=null,chart=null,bars=[],levels={},index=new Map(),selected=null,identity="",panel,strip,summary,fp,rangesBody,nodeBody,status,stamp,lastRender="",isRenko=false;
 function element(tag,text,cls){const e=document.createElement(tag);if(text!=null)e.textContent=text;if(cls)e.className=cls;return e;}
 function table(headers){const t=element("table"),head=element("thead"),tr=element("tr"),body=element("tbody");headers.forEach(x=>tr.append(element("th",x)));head.append(tr);t.append(head,body);return {t,body};}
 function row(body,values){const r=element("tr");values.forEach(x=>r.append(element("td",x)));body.append(r);}
 function fold(title,headers){const d=element("details"),s=element("summary",title),wrap=element("div",null,"vp-review-scroll"),{t,body}=table(headers);wrap.append(t);d.append(s,wrap);panel.append(d);d.addEventListener("toggle",()=>{if(d.open)render(true);});return body;}
 function setup(){
  const box=document.getElementById("chartbox"),legend=document.querySelector(".legend");
  if(!box||!legend)return false;
  panel=element("section",null,"vp-review");panel.setAttribute("aria-label","ASJR VP trade review");
  const controls=element("div",null,"vp-review-controls"),title=element("strong","ASJR VP · Candle review");
  const prev=element("button","‹"),next=element("button","›"),live=element("button","Latest");
  for(const [b,label] of [[prev,"Previous candle"],[next,"Next candle"],[live,"Latest candle"]]){b.type="button";b.setAttribute("aria-label",label);}
  prev.onclick=()=>move(-1);next.onclick=()=>move(1);live.onclick=()=>{selected=null;render(true);};
  controls.append(title,prev,next,live);
  stamp=element("div","Waiting for captured data","vp-review-stamp");summary=element("div","—","vp-review-summary");
  status=element("small","Captured tick quantities only; inferred side.");
  strip=element("canvas",null,"vp-review-strip");strip.setAttribute("role","img");strip.setAttribute("aria-label","Visible candle delta histogram; tap a bar to inspect");
  strip.onclick=e=>{if(isRenko||!chart)return;const r=strip.getBoundingClientRect(),x=(e.clientX-r.left)*box.clientWidth/r.width;let nearest=null,dist=Infinity;for(const b of bars){const p=chart.timeScale().timeToCoordinate(b.time);if(p!=null&&Math.abs(p-x)<dist){nearest=b;dist=Math.abs(p-x);}}if(nearest&&dist<=Math.max(12,chart.timeScale().options().barSpacing/2)){selected=nearest.time;render(true);}};
  panel.append(controls,stamp,summary,strip,status);
  fp=fold("Selected candle · Footprint (base bins)",["Price","Sell","Buy","Unknown","Δ"]);
  rangesBody=fold("Tradable range · Adjacent levels (15/20pt research bands)",["From → To","Prices","Points","Ticks","Gross MES USD"]);
  nodeBody=fold("Research HVN/LVN candidates · Captured profile",["Type","Price bin","Volume","Local ratio"]);
  legend.after(panel);
  const css=element("style");css.textContent=".vp-review{box-sizing:border-box;min-width:0;width:100%;flex:0 0 auto;padding:8px 10px;border:1px solid #66747b55;border-radius:6px;font:12px system-ui,sans-serif;color:inherit;background:transparent;margin:5px 0}.vp-review-controls{display:flex;gap:6px;align-items:center;flex-wrap:wrap}.vp-review-controls strong{flex:1 1 130px}.vp-review-controls button{font:inherit;color:inherit;border:1px solid #66747b99;border-radius:4px;background:transparent;padding:4px 8px;cursor:pointer}.vp-review-stamp{font-weight:600;margin-top:5px}.vp-review-summary{font-variant-numeric:tabular-nums;line-height:1.6;overflow-wrap:anywhere}.vp-review-strip{display:block;width:100%;height:46px;cursor:crosshair;touch-action:pan-y}.vp-review small{display:block;opacity:.82;line-height:1.4}.vp-review details{margin-top:5px}.vp-review details summary{cursor:pointer;font-weight:600;padding:4px 0}.vp-review-scroll{overflow:auto;max-height:220px}.vp-review table{border-collapse:collapse;width:100%;font:inherit;font-variant-numeric:tabular-nums}.vp-review th,.vp-review td{padding:4px 6px;text-align:right;white-space:nowrap;border-bottom:1px solid #66747b33}.vp-review th:first-child,.vp-review td:first-child{text-align:left}";
  css.textContent+=".full-workspace .full-chart-pane:has(.vp-review){overflow-y:auto}.full-workspace .vp-review{margin:5px 0 0}.full-workspace .vp-review-scroll{max-height:170px}.vp-review .vp-band-wide{color:var(--asjr-trade-positive,#38ad7a);font-weight:600}.vp-review .vp-band-mid{color:#c69c42;font-weight:600}@media(max-width:760px){.full-workspace .full-chart-pane:has(.vp-review){min-height:560px}.vp-review{padding:6px 8px}.vp-review-strip{height:46px}}";document.head.append(css);
  return true;
 }
 function move(dir){if(!bars.length||isRenko)return;let i=selected==null?bars.length-1:bars.findIndex(b=>b.time===selected);i=Math.max(0,Math.min(bars.length-1,i+dir));selected=bars[i].time;render(true);}
 function paintStrip(){
  if(!strip||!chart)return;
  const box=document.getElementById("chartbox"),w=strip.clientWidth,h=46,dpr=window.devicePixelRatio||1;
  if(!w||!box?.clientWidth)return;
  if(strip.width!==Math.round(w*dpr)||strip.height!==Math.round(h*dpr)){strip.width=Math.round(w*dpr);strip.height=Math.round(h*dpr);}
  const ctx=strip.getContext("2d");ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);
  const computed=getComputedStyle(panel),fg=computed.color,pos=computed.getPropertyValue("--asjr-trade-positive").trim()||"#38ad7a",neg=computed.getPropertyValue("--asjr-trade-negative").trim()||"#d45d70";
  ctx.fillStyle=fg;ctx.globalAlpha=.3;ctx.fillRect(0,h/2,w,1);ctx.globalAlpha=1;
  if(isRenko){ctx.fillStyle=fg;ctx.fillText("No per-brick Delta",8,16);return;}
  const scale=w/box.clientWidth,edge=(box.clientWidth-chart.priceScale("right").width())*scale;
  const spacing=chart.timeScale().options().barSpacing*scale;
  const visible=[];for(const b of bars){const x=chart.timeScale().timeToCoordinate(b.time);if(x!=null&&x*scale>=0&&x*scale<=edge)visible.push({x:x*scale,b,d:totals(b)?.delta??null});}
  const max=visible.reduce((m,r)=>Math.max(m,Math.abs(r.d??0)),1);
  const bw=Math.max(1,Math.min(30,spacing*.72));ctx.save();ctx.beginPath();ctx.rect(0,0,edge,h);ctx.clip();
  for(const r of visible){ctx.fillStyle=r.d==null?"#7e8791":r.d>=0?pos:neg;const bh=r.d==null?2:Math.max(1,Math.abs(r.d)/max*17);ctx.fillRect(r.x-bw/2,r.d!=null&&r.d>=0?h/2-bh:h/2,bw,bh);if(r.b.time===(selected??bars.at(-1)?.time)){ctx.strokeStyle=fg;ctx.strokeRect(r.x-bw/2-1,1,bw+2,h-2);}}
  ctx.restore();
 }
 function render(force=false){
  if(!panel||!state)return;
  const b=index.get(selected)||bars.at(-1),t=isRenko?null:totals(b);
  const timeframe=state.chart_tf??document.getElementById("tf")?.value;
  const forming=!!b&&!isRenko&&Number.isFinite(Number(timeframe))&&b.time+Number(timeframe)*60>Date.now()/1000;
  const desc=b?(selected==null?"Latest":"Selected")+" · "+utc.format(new Date((b.sourceTime??b.time)*1000))+" · "+(isRenko?"Renko":timeframe+"m")+(forming?" · forming":""):"No candle";
  stamp.textContent=state.symbol+" · "+desc+(String(timeframe)!==String(document.getElementById("tf")?.value)?" · timeframe change pending":"");
  summary.textContent=b?"O "+price(b.open)+"  H "+price(b.high)+"  L "+price(b.low)+"  C "+price(b.close)+(isRenko?"":"  Vol "+qty(b.volume)+"  Δ "+signed(t?.delta)+"  Buy "+qty(t?.buy)+"  Sell "+qty(t?.sell)+"  Unknown "+qty(t?.unknown)):"—";
  status.textContent=isRenko?"Synthetic bricks: no per-brick volume/Delta/Footprint.":!t?"No captured footprint for this candle. Missing is not zero.":"Captured "+qty(t.volume)+" / bar volume "+qty(b.volume)+" · "+(t.volume===b.volume?"volumes agree; coverage not certified":"different coverage; partial or inconsistent")+" · inferred side · feed "+(state.status??"unknown")+(Number.isFinite(state.age)?" · last trade "+state.age+"s ago":"");
  const key=JSON.stringify([identity,b?.time,b?.volume,t?.rows,levels,nodeBody.closest("details").open?state.profile:state.profile?.length,state.last_ts,isRenko]);
  if(force||key!==lastRender){
   lastRender=key;if(fp.closest("details").open){fp.replaceChildren();if(t)for(const r of [...t.rows].sort((a,b)=>b.cents-a.cents))row(fp,[price(r.cents/100),qty(r.sell),qty(r.buy),qty(r.unknown),signed(r.buy-r.sell)]);else row(fp,["Unavailable","—","—","—","—"]);}
   if(rangesBody.closest("details").open){rangesBody.replaceChildren();for(const r of ranges(levels)){const mes=state.symbol==="MES"&&state.volume_unit==="contracts";const ticks=mes?r.distance/.25:null;row(rangesBody,[r.upper+" → "+r.lower,price(r.hi)+" → "+price(r.lo),qty(r.distance),ticks===null?"—":(Number.isInteger(ticks)?qty(ticks):"~"+qty(ticks)),mes?"$"+price(r.distance*5):"—"]);const c=rangesBody.lastElementChild.children[2];if(mes)c.className=r.distance>=20?"vp-band-wide":r.distance>=15?"vp-band-mid":"";}
   if(!rangesBody.children.length)row(rangesBody,["No adjacent levels","—","—","—","—"]);}
   if(nodeBody.closest("details").open){nodeBody.replaceChildren();const n=nodes(state.profile,Number(state.bin_cents));for(const x of n.slice(0,100))row(nodeBody,[x.kind,price(x.price),qty(x.volume),x.ratio.toFixed(2)+"×"]);if(!n.length)row(nodeBody,["None / insufficient contiguous bins","—","—","—"]);if(n.length>100)row(nodeBody,["Showing 100 / "+n.length,"—","—","—"]);}
   nodeBody.parentElement.parentElement.title="Experimental local 5-bin extrema: HVN ≥1.5× neighbor mean, LVN ≤0.5×. Requires all 4 neighbors with captured positive volume. Not validated; no missing bins inferred.";
   rangesBody.parentElement.parentElement.title="Geometric distances, not achievable profits. ~ denotes estimated reference; fractional ticks are non-executable.";
  }
  paintStrip();
 }
 function update(c,s,display,marketLevels,renko=false){
  if(!c||!s)return;
  if(!panel&&!setup())return;
  if(chart!==c){chart=c;chart.subscribeClick(p=>{if(isRenko||typeof p.time!=="number"||!index.has(p.time))return;selected=p.time;render(true);});chart.timeScale().subscribeVisibleLogicalRangeChange(()=>paintStrip());}
  const id=[s.symbol,s.contract,s.day,s.chart_tf??document.getElementById("tf")?.value,renko].join("/");
  if(identity!==id){identity=id;selected=null;lastRender="";}
  state=s;bars=display||s.bars||[];levels=marketLevels||{};isRenko=renko;index=new Map(bars.map(b=>[b.time,b]));if(selected!=null&&!index.has(selected))selected=null;
  render();
 }
 return {update,totals,ranges,nodes};
})();
if(typeof module!=="undefined")module.exports=ASJRVP;
