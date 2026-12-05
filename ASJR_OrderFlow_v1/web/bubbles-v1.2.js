"use strict";
const el=id=>document.getElementById(id);
let chart,series,fullVolume,overlay=el("overlay"),latest=null,lastKey="",lastHistoryCount=0,lines=[],referenceLabels=[],busy=false,chosen=ASJRView.initialSymbol,generation=0;
const fullChart=document.body.classList.contains("full-workspace");
const fmt=n=>Number(n).toLocaleString("en-GB",{maximumFractionDigits:0});
const money=n=>n==null?"—":Number(n).toFixed(2);
const uk=t=>t?new Date(t*1000).toLocaleString("en-GB",{timeZone:"Europe/London"}):"—";
const ukClock=t=>new Date(t*1000).toLocaleTimeString("en-GB",{timeZone:"Europe/London",hour:"2-digit",minute:"2-digit"});
// Compact bubble sizes: diameter <= 65% of bar spacing, capped at 36 CSS px.
function bubbleRadius(size,spacing){
 const cap=Math.min(18,Math.floor(spacing*.65/2));
 if(cap<7)return 0;
 const floor=Math.min(8,cap);
 const min=latest?.volume_unit==="contracts"?latest.big_trade_min:500;
 const max=latest?.volume_unit==="contracts"?min*10:10000;
 const t=Math.max(0,Math.min(1,(size-min)/(max-min)));
 return Math.sqrt(floor*floor+t*(cap*cap-floor*floor));
}
// Allow small circle-edge overlap, but preserve readable central labels.
function placeBubbles(items,top,bottom,maxShift=38){
 const placed=[];
 const sorted=items.slice().sort((a,b)=>b.size-a.size||a.x-b.x||a.y-b.y||a.time-b.time);
 const minDistance=(p,q)=>Math.max(12,p.r+q.r-Math.min(4,.20*Math.min(p.r,q.r)*2));
 for(const p of sorted){
  const lo=Math.max(top+p.r,p.y-maxShift),hi=Math.min(bottom-p.r,p.y+maxShift);
  if(lo>hi)continue;
  const clamp=v=>Math.min(hi,Math.max(lo,v));
  const candidates=[clamp(p.y),lo,hi];
  const nearby=placed.filter(q=>Math.abs(p.x-q.x)<minDistance(p,q));
  for(const q of nearby){
   const dy=Math.sqrt(Math.max(0,minDistance(p,q)**2-(p.x-q.x)**2));
   candidates.push(clamp(q.cy-dy-.01),clamp(q.cy+dy+.01));
  }
  candidates.sort((a,b)=>Math.abs(a-p.y)-Math.abs(b-p.y)||a-b);
  const cy=candidates.find(y=>nearby.every(q=>Math.hypot(p.x-q.x,y-q.cy)>=minDistance(p,q)-.001));
  if(cy!==undefined)placed.push({...p,cy});
 }
 return placed;
}
// Full workspace visual grouping only: preserve captured quantities, not estimated ticks.
function fullLaneWidths(right){
 const lane=Math.min(210,Math.max(0,Math.floor(right*.18)));
 return {left:lane,right:lane};
}
function fullProfileBins(rows,tickSize,pixelsPerTick){
 const ticksPerBin=Math.max(1,Math.min(10000,Math.ceil(4/Math.max(.0004,pixelsPerTick))));
 const bins=new Map();
 for(const r of rows){
  if(!Number.isFinite(r.price))continue;
  const index=Math.floor(Math.round(r.price/tickSize)/ticksPerBin);
  let b=bins.get(index);
  if(!b){b={price:(index*ticksPerBin+(ticksPerBin-1)/2)*tickSize,buy:0,sell:0,unknown:0,volume:0,delta:0};bins.set(index,b);}
  for(const k of ["buy","sell","unknown","volume","delta"])b[k]+=Number(r[k])||0;
 }
 return {rows:[...bins.values()],step:tickSize*ticksPerBin};
}
function fullLevelStyle(key){
 if(["pdh","pdl"].includes(key))return {color:"#e56b78",lineWidth:2,lineStyle:0};
 if(["ovh","ovl"].includes(key))return {color:"#ad86e8",lineWidth:1,lineStyle:2};
 if(["vah","val"].includes(key))return {color:"#619bf1",lineWidth:1,lineStyle:2};
 return {color:"#70b69a",lineWidth:1,lineStyle:2};
}
function fitView(){
 if(!fullChart||!latest?.bars?.length){chart.timeScale().fitContent();return;}
 const n=latest.bars.length,box=el("chartbox");
 const right=box.clientWidth-chart.priceScale("right").width();
 if(right<180){chart.timeScale().fitContent();return;}
 const lane=fullLaneWidths(right).left;
 // Reserve space for both profiles on Fit; the shared price coordinates remain unchanged.
 const pad=Math.ceil(n*lane/Math.max(1,right-2*lane))+1;
 chart.timeScale().setVisibleLogicalRange({from:-pad,to:n-1+pad});
}
function boot(){
 if(!window.LightweightCharts){el("empty").textContent="Chart library not installed. See docs/05_VPS_BOT.md.";return;}
 const L=window.LightweightCharts;
 chart=L.createChart(el("chart"),{autoSize:true,layout:{background:{color:"#111315"},textColor:"#9da3aa",attributionLogo:true},
  grid:{vertLines:{visible:false},horzLines:{visible:false}},rightPriceScale:{borderColor:"#303437",scaleMargins:{top:.12,bottom:fullChart?.20:.12}},
  timeScale:{timeVisible:true,secondsVisible:false,barSpacing:90,borderColor:"#303437",tickMarkFormatter:(t,type)=>typeof t==="number"?(type<=2?new Date(t*1000).toLocaleDateString("en-GB",{timeZone:"Europe/London",day:"2-digit",month:"short"}):ukClock(t)):null},
  localization:{timeFormatter:t=>typeof t==="number"?uk(t):String(t)}});
 series=chart.addSeries(L.CandlestickSeries,{upColor:"#bfc4c7",downColor:"#3975cb",wickUpColor:"#bfc4c7",wickDownColor:"#3975cb",borderVisible:false,lastValueVisible:false,priceLineVisible:true,priceLineColor:fullChart?"#c4c8cc":"#858b93",priceLineWidth:1,priceLineStyle:fullChart?1:2});
 if(fullChart){
  fullVolume=chart.addSeries(L.HistogramSeries,{priceScaleId:"full-volume",priceFormat:{type:"volume"},lastValueVisible:false,priceLineVisible:false});
  chart.priceScale("full-volume").applyOptions({scaleMargins:{top:.86,bottom:0}});
 }
 el("fit").onclick=fitView;
 setInterval(draw,100);
}
function draw(){
 if(!chart||!series||!latest)return;
 const box=el("chartbox"),w=box.clientWidth,h=box.clientHeight,dpr=window.devicePixelRatio||1;
 if(overlay.width!==Math.round(w*dpr)||overlay.height!==Math.round(h*dpr)){overlay.width=Math.round(w*dpr);overlay.height=Math.round(h*dpr);}
 const ctx=overlay.getContext("2d");ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);
 const right=w-chart.priceScale("right").width(), bottom=h-chart.timeScale().height();
 if(right<=0||bottom<=0)return;
 ctx.save();ctx.beginPath();ctx.rect(0,0,right,bottom);ctx.clip();
 ASJRView.watermark(ctx,latest.symbol,latest.chart_tf||el("tf").value,right,bottom);
 const raw=latest.profile||[];
 let rows=raw,step=raw.length>1?Math.min(...raw.slice(1).map((r,i)=>r.price-raw[i].price)):.1;
 let vpW=Math.min(190,right*.24),deltaW=Math.min(165,right*.22);
 const laneBottom=fullChart?Math.floor(bottom*.86):bottom;
 if(fullChart){
  const lanes=fullLaneWidths(right);vpW=lanes.left-5;deltaW=lanes.right-5;
  const tick=latest.volume_unit==="contracts"?.25:.01;
  const ref=latest.bars.at(-1)?.close??raw[0]?.price;
  const y=series.priceToCoordinate(ref),y2=series.priceToCoordinate(ref+tick);
  const pixels=y!=null&&y2!=null?Math.abs(y-y2):4;
  const grouped=fullProfileBins(raw,tick,pixels);rows=grouped.rows;step=grouped.step;
  ctx.globalAlpha=1;ctx.fillStyle="rgba(23,27,31,.88)";
  ctx.fillRect(0,0,lanes.left,laneBottom);ctx.fillRect(right-lanes.right,0,lanes.right,laneBottom);
  ctx.strokeStyle="#384049";ctx.lineWidth=1;ctx.beginPath();
  ctx.moveTo(lanes.left+.5,0);ctx.lineTo(lanes.left+.5,laneBottom);
  ctx.moveTo(right-lanes.right-.5,0);ctx.lineTo(right-lanes.right-.5,laneBottom);
  ctx.moveTo(0,laneBottom+.5);ctx.lineTo(lanes.left,laneBottom+.5);
  ctx.moveTo(right-lanes.right,laneBottom+.5);ctx.lineTo(right,laneBottom+.5);ctx.stroke();
  const deltaLabel=document.querySelector(".full-delta-label");
  if(deltaLabel)deltaLabel.style.right=(w-right+5)+"px";
  ctx.save();ctx.beginPath();ctx.rect(0,0,right,laneBottom);ctx.clip();
 }
 const maxV=rows.reduce((m,r)=>Math.max(m,r.volume),1),maxD=rows.reduce((m,r)=>Math.max(m,Math.abs(r.delta)),1);
 for(const r of rows){
  const y=series.priceToCoordinate(r.price), y2=series.priceToCoordinate(r.price+step);
  if(y==null||y2==null)continue;
  const bh=Math.max(1,Math.min(24,Math.abs(y-y2)*.94));
  let vx=2;ctx.globalAlpha=fullChart?.86:.67;
  for(const [vol,color] of [[r.buy,"#72b6a7"],[r.sell,"#b57883"],[r.unknown,"#858b93"]]){
   const vw=vpW*Math.max(0,Number(vol)||0)/maxV;
   if(vw>0){ctx.fillStyle=color;ctx.fillRect(vx,y-bh/2,vw,bh);vx+=vw;}
  }
  ctx.fillStyle=fullChart?(r.delta>=0?"#39c987":"#df526a"):(r.delta>=0?"#72b6a7":"#b57898");ctx.globalAlpha=fullChart?.92:.80;
  const dw=deltaW*Math.abs(r.delta)/maxD;ctx.fillRect(right-dw-2,y-bh/2,dw,bh);
 }
 if(fullChart){
  // Continue the market levels across both lanes at their exact chart coordinates.
  const lanes=fullLaneWidths(right);
  const last=latest.bars.at(-1)?.close;
  const marks=referenceLabels.concat(Number.isFinite(last)?[{price:last,color:"#c4c8cc",lineWidth:1,lineStyle:1}]:[]);
  ctx.globalAlpha=.85;
  for(const r of marks){
   const y=series.priceToCoordinate(r.price);if(y==null||y<0||y>laneBottom)continue;
   ctx.strokeStyle=r.color;ctx.lineWidth=r.lineWidth||1;ctx.setLineDash(r.lineStyle===0?[]:r.lineStyle===1?[1,3]:[5,4]);ctx.beginPath();
   ctx.moveTo(0,y);ctx.lineTo(lanes.left,y);ctx.moveTo(right-lanes.right,y);ctx.lineTo(right,y);ctx.stroke();
  }
  ctx.setLineDash([]);ctx.restore();
 }
 ctx.globalAlpha=1;
 const tf=Number(el("tf").value)*60;
 const spacing=chart.timeScale().options().barSpacing;
 const candidates=[];
 for(const b of latest.bubbles||[]){
  const x=chart.timeScale().timeToCoordinate(Math.floor(b.time/tf)*tf),y=series.priceToCoordinate(b.price);
  if(x==null||y==null||x<0||x>right||y<0||y>bottom)continue;
  const label=latest.volume_unit==="contracts"?fmt(b.size):b.size>=1000?(b.size/1000).toFixed(1)+"K":fmt(b.size);
  const r=bubbleRadius(b.size,spacing);
  candidates.push({...b,x,y,r,label});
 }
 const lane=fullChart?fullLaneWidths(right).left:0;
 const placed=placeBubbles(candidates.filter(p=>p.r>0&&p.x-p.r>=lane&&p.x+p.r<=right-lane),3,(fullChart?laneBottom:bottom)-3);
 el("bubblecount").textContent="Visible "+placed.length+" / "+candidates.length+" large trades · zoom in to reveal hidden prints";
 // Leaders drawn first: displaced circles still point to the exact price.
 for(const p of placed){
  if(Math.abs(p.cy-p.y)<1)continue;
  ctx.globalAlpha=.7;ctx.strokeStyle="#aeb5bb";ctx.lineWidth=1;
  ctx.setLineDash([2,3]);ctx.beginPath();ctx.moveTo(p.x,p.y);ctx.lineTo(p.x,p.cy);ctx.stroke();ctx.setLineDash([]);
  ctx.beginPath();ctx.arc(p.x,p.y,2,0,Math.PI*2);ctx.fillStyle="#c7cbd1";ctx.fill();
 }
 for(const p of placed.slice().reverse()){
  const c=p.side==="buy"?"#20e58b":p.side==="sell"?"#ff5264":"#b1b7c0";
  ctx.beginPath();ctx.arc(p.x,p.cy,p.r,0,Math.PI*2);
  ctx.globalAlpha=.32;ctx.fillStyle=c;ctx.fill();
  ctx.globalAlpha=1;ctx.strokeStyle=c;ctx.lineWidth=1.8;ctx.stroke();
  ctx.font="600 "+Math.min(12,Math.max(9,Math.round(p.r*.8)))+"px system-ui, sans-serif";ctx.textAlign="center";ctx.textBaseline="middle";
  ctx.lineJoin="round";ctx.strokeStyle="#111315";ctx.lineWidth=2;
  ctx.strokeText(p.label,p.x,p.cy,2*p.r-5);
  ctx.fillStyle=p.side==="buy"?"#b3ffdb":p.side==="sell"?"#ffd1d6":"#f0f2f5";
  ctx.fillText(p.label,p.x,p.cy,2*p.r-5);
 }
 ctx.globalAlpha=1;
 // Source marker: no candle recolouring, no invented trade bubbles.
 ctx.globalAlpha=1;ctx.fillStyle="rgba(211,168,95,0.34)";
 for(const b of latest.bars){
  if(b.source!=="historical"&&b.source!=="mixed")continue;
  const x=chart.timeScale().timeToCoordinate(b.time), y=series.priceToCoordinate(b.high);
  if(x==null||y==null||x<0||x>right||y-7<3||y>bottom)continue;
  ctx.beginPath();ctx.arc(x,y-5,1.5,0,Math.PI*2);ctx.fill();
 }
 // Full view reserves the right-side delta bars inside the price plot; labels sit just inside them.
 ASJRLabels.draw(ctx,chart,series,latest,referenceLabels,fullChart&&right>260?right-fullLaneWidths(right).right-4:right,fullChart?laneBottom:bottom,Number(el("tf").value)*60);
 ctx.restore();
}
function paint(s){
 s.chart_tf=el("tf").value;latest=s;
 const sel=el("ticker"),before=sel.value;
 if([...sel.options].map(o=>o.value).join(",")!==s.watchlist.join(",")){
  sel.replaceChildren(...s.watchlist.map(v=>new Option(v,v)));
 }
 sel.value=s.watchlist.includes(chosen)?chosen:s.symbol;
 if(before&&!s.watchlist.includes(before))chosen=s.symbol;
 el("status").textContent=(s.demo?"DEMO · ":"")+s.status;
 el("active").textContent="Streams: "+(s.active.join(", ")||"none")+" | Requested: "+s.desired.join(", ")+(s.volume_unit==="contracts"?" | "+(s.contract||s.symbol)+" · CME · Big trade ≥ "+s.big_trade_min+" contracts":"");
 el("trades").textContent=fmt(s.trades);
 const v=s.volumes,total=v.buy+v.sell+v.unknown;
 el("delta").textContent=fmt(v.buy-v.sell);
 el("unknown").textContent=total?((v.unknown/total)*100).toFixed(1)+"%":"—";
 const b=s.bars.at(-1);el("price").textContent=money(b?.close);
 const vp=s.swing_profile||s.levels;
 el("poc").textContent=money(vp?.poc);el("va").textContent=money(vp?.vah)+" / "+money(vp?.val);
 el("coverage").textContent="Captured NY day "+(s.day||"—")+" | "+uk(s.first_ts)+" → "+uk(s.last_ts)+" UK | Stream gaps: "+s.gaps+" | Last received trade: "+(s.age===null?"—":s.age+"s ago")+" | Not full-session data.";
 if(s.backfilled_minutes!==undefined)el("coverage").textContent+=" | OHLCV restored: "+s.backfilled_minutes+" min"+(s.missing_minutes===undefined?"":" | Unfilled: "+s.missing_minutes+" min")+" | Gold dots = historical/mixed OHLCV; side profiles use available ticks only; VP levels use full-swing OHLCV.";
 if(s.tick_backfilled_minutes!==undefined)el("coverage").textContent+=" | Historical ticks restored: "+s.tick_backfilled_minutes+" min | Tick recovery pending: "+s.tick_pending_minutes+" min";
 if(s.reference_status)el("coverage").textContent+=" | "+(s.reference_day||"D-1")+" | "+s.reference_status+" | Reference chart candles: "+(s.reference_chart_bars||0)+" (OHLCV only)";
 el("error").textContent=[s.error,s.watch_error].filter(Boolean).join(" | ");
 if(!chart)return;
 el("empty").style.display=b?"none":"block";el("empty").textContent=s.demo?"Waiting for demo trades…":"Waiting for captured IBKR trades…";
 const key=s.symbol+"/"+el("tf").value;
 series.applyOptions({priceFormat:{type:"price",precision:2,minMove:s.volume_unit==="contracts"?0.25:0.01}});
 series.setData(s.bars.map(({time,open,high,low,close})=>({time,open,high,low,close})));
 if(fullVolume)fullVolume.setData(s.bars.filter(v=>Number.isFinite(v.volume)&&v.volume>=0).map(v=>({time:v.time,value:v.volume,color:v.close>=v.open?"#939da5":"#3975cb"})));
 const historyCount=s.reference_chart_bars||0;
 if(s.bars.length&&(key!==lastKey||(!lastHistoryCount&&historyCount))){
  if(fullChart||historyCount){fitView();lastKey=key;}
  else{if(key!==lastKey&&s.bars.length){const n=s.bars.length;chart.timeScale().setVisibleLogicalRange({from:Math.max(-1,n-8),to:n+1});lastKey=key;}}
 }
 lastHistoryCount=historyCount;
 lines.forEach(l=>series.removePriceLine(l));lines=[];referenceLabels=[];
 // Full-swing estimated levels match the Pine anchor; side profiles remain observed ticks.
 const refs=s.reference_levels||{}, fixed=Number.isFinite(refs.poc_est);
 const chartLevels=fixed?{vah_est:refs.vah_est,val_est:refs.val_est,poc_est:refs.poc_est}:Object.assign({},s.levels||{});
 for(const k of ["pdh","pdl","ovh","ovl","rthh","rthl"])if(Number.isFinite(refs[k]))chartLevels[k]=refs[k];
 for(const [label,p] of Object.entries(chartLevels)){
  if(!Number.isFinite(p))continue;
  const key=label.replace("_est",""), high=key==="pdh"||key==="ovh", low=key==="pdl"||key==="ovl";
  const isRth=key==="rthh"||key==="rthl";
  const color=isRth?"#c5ac76":high?"#b87979":low?"#70a38c":key==="poc"?"#c5ac76":"#8e7fae";
  const name=isRth?(key==="rthh"?"RTH H":"RTH L"):label.endsWith("_est")?key.toUpperCase()+" ~":key.toUpperCase();
  const style=fullChart?fullLevelStyle(key):{color,lineWidth:1,lineStyle:key==="poc"||isRth?0:key.startsWith("ov")?1:2};
  referenceLabels.push({price:p,name,...style});
  lines.push(series.createPriceLine({price:p,...style,axisLabelVisible:false,title:name}));
 }
 draw();
}
async function refresh(){
 if(busy||ASJRView.switching)return;busy=true;
 const token=generation;
 try{
  const q=new URLSearchParams({symbol:chosen,minutes:el("tf").value});
  let r=await fetch("/api/state?"+q,{cache:"no-store"});
  if(!r.ok)throw Error("HTTP "+r.status);
  const s=await r.json();if(token===generation&&!ASJRView.switching){
   if(chosen&&s.symbol!==chosen)throw Error("Unexpected chart ticker");
   chosen=s.symbol;ASJRView.remember(chosen);paint(s);
  }
 }catch(e){if(token===generation&&!ASJRView.switching){el("status").textContent="WEB FEED OFFLINE";el("error").textContent=String(e);}}
 finally{busy=false;}
}
el("ticker").onchange=()=>ASJRView.select(el("ticker").value,chosen,()=>{generation++;});
el("tf").onchange=()=>{if(ASJRView.switching)return;generation++;ASJRView.remember(chosen);refresh();};
boot();
async function startView(){
 if(!chosen&&document.body.dataset.market==="futures"){
  try{
   const r=await fetch("/api/watchlist",{cache:"no-store"}), w=await r.json();
   const first=w.futures?.[w.selected]?w.selected:w.watchlist.find(v=>w.futures?.[v]&&w.enabled?.[v])||w.watchlist.find(v=>w.futures?.[v]);
   if(first){chosen=first;await fetch("/api/select",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({symbol:first})});}
  }catch(e){console.warn("Futures selection",e);}
 }
 refresh();setInterval(refresh,1000);
}
startView();
