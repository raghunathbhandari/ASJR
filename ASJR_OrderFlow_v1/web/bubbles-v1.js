"use strict";
const el=id=>document.getElementById(id);
let chart,series,overlay=el("overlay"),latest=null,lastKey="",lastHistoryCount=0,lines=[],referenceLabels=[],busy=false,chosen=ASJRView.initialSymbol,generation=0;
const fmt=n=>Number(n).toLocaleString("en-GB",{maximumFractionDigits:0});
const money=n=>n==null?"—":Number(n).toFixed(2);
const uk=t=>t?new Date(t*1000).toLocaleString("en-GB",{timeZone:"Europe/London"}):"—";
const ukClock=t=>new Date(t*1000).toLocaleTimeString("en-GB",{timeZone:"Europe/London",hour:"2-digit",minute:"2-digit"});
function boot(){
 if(!window.LightweightCharts){el("empty").textContent="Chart library not installed. See docs/05_VPS_BOT.md.";return;}
 const L=window.LightweightCharts;
 chart=L.createChart(el("chart"),{autoSize:true,layout:{background:{color:"#111315"},textColor:"#9da3aa",attributionLogo:true},
  grid:{vertLines:{visible:false},horzLines:{visible:false}},rightPriceScale:{borderColor:"#303437",scaleMargins:{top:.12,bottom:.12}},
  timeScale:{timeVisible:true,secondsVisible:false,borderColor:"#303437",tickMarkFormatter:(t,type)=>typeof t==="number"?(type<=2?new Date(t*1000).toLocaleDateString("en-GB",{timeZone:"Europe/London",day:"2-digit",month:"short"}):ukClock(t)):null},
  localization:{timeFormatter:t=>typeof t==="number"?uk(t):String(t)}});
 series=chart.addSeries(L.CandlestickSeries,{upColor:"#bfc4c7",downColor:"#3975cb",wickUpColor:"#bfc4c7",wickDownColor:"#3975cb",borderVisible:false,lastValueVisible:false,priceLineVisible:true,priceLineColor:"#858b93",priceLineWidth:1,priceLineStyle:2});
 el("fit").onclick=()=>chart.timeScale().fitContent();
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
 const rows=latest.profile, maxV=Math.max(1,...rows.map(r=>r.volume)),maxD=Math.max(1,...rows.map(r=>Math.abs(r.delta)));
 const vpW=Math.min(190,right*.24), deltaW=Math.min(165,right*.22), colW=Math.max(vpW,deltaW);
 const step=rows.length>1?Math.min(...rows.slice(1).map((r,i)=>r.price-rows[i].price)):.1;
 for(const r of rows){
  const y=series.priceToCoordinate(r.price), y2=series.priceToCoordinate(r.price+step);
  if(y==null||y2==null)continue;
  const bh=Math.max(1,Math.min(24,Math.abs(y-y2)*.94));
  // Total-volume width is preserved; classified buys/sells are stacked, unknown stays grey.
  let vx=2;ctx.globalAlpha=.67;
  for(const [vol,color] of [[r.buy,"#72b6a7"],[r.sell,"#b57883"],[r.unknown,"#858b93"]]){
   const vw=vpW*Math.max(0,Number(vol)||0)/maxV;
   if(vw>0){ctx.fillStyle=color;ctx.fillRect(vx,y-bh/2,vw,bh);vx+=vw;}
  }
  ctx.fillStyle=r.delta>=0?"#72b6a7":"#b57898";ctx.globalAlpha=.80;
  const dw=deltaW*Math.abs(r.delta)/maxD;ctx.fillRect(right-dw-2,y-bh/2,dw,bh);
 }
 ctx.globalAlpha=1;
 const tf=Number(el("tf").value)*60;
 for(const b of latest.bubbles){
  const x=chart.timeScale().timeToCoordinate(Math.floor(b.time/tf)*tf),y=series.priceToCoordinate(b.price);
  if(x==null||y==null||x<0||x>right||y<0||y>bottom)continue;
  const radius=Math.min(24,Math.max(9,Math.sqrt(b.size*(latest?.volume_unit==="contracts"?500/latest.big_trade_min:1))*.35));
  const c=b.side==="buy"?"#73c5ad":b.side==="sell"?"#c07b9f":"#a0a3a8";
  ctx.beginPath();ctx.arc(x,y,radius,0,Math.PI*2);ctx.fillStyle=c;ctx.globalAlpha=.25;ctx.fill();
  ctx.globalAlpha=.9;ctx.strokeStyle=c;ctx.lineWidth=1.4;ctx.stroke();ctx.fillStyle=c;
  ctx.globalAlpha=1;ctx.font="600 12px system-ui, sans-serif";ctx.textAlign="center";ctx.textBaseline="middle";
  const label=latest.volume_unit==="contracts"?fmt(b.size):b.size>=1000?(b.size/1000).toFixed(1)+"K":fmt(b.size);
  ctx.lineJoin="round";ctx.strokeStyle="#111315";ctx.lineWidth=2.8;
  ctx.strokeText(label,x,y);ctx.fillStyle=b.side==="buy"?"#a5eed6":b.side==="sell"?"#f3b4d3":"#e3e5e8";
  ctx.fillText(label,x,y);
 }
 // Source marker: no candle recolouring, no invented trade bubbles.
 ctx.globalAlpha=1;ctx.fillStyle="rgba(211,168,95,0.34)";
 for(const b of latest.bars){
  if(b.source!=="historical"&&b.source!=="mixed")continue;
  const x=chart.timeScale().timeToCoordinate(b.time), y=series.priceToCoordinate(b.high);
  if(x==null||y==null||x<0||x>right||y-7<3||y>bottom)continue;
  ctx.beginPath();ctx.arc(x,y-5,1.5,0,Math.PI*2);ctx.fill();
 }
 ASJRLabels.draw(ctx,chart,series,latest,referenceLabels,right,bottom,Number(el("tf").value)*60);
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
 const historyCount=s.reference_chart_bars||0;
 if(s.bars.length&&(key!==lastKey||(!lastHistoryCount&&historyCount))){
  if(historyCount){chart.timeScale().fitContent();lastKey=key;}
  else{if(key!==lastKey&&s.bars.length){chart.timeScale().fitContent();lastKey=key;}}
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
  referenceLabels.push({price:p,color,name});
  lines.push(series.createPriceLine({price:p,color,lineWidth:1,lineStyle:key==="poc"||isRth?0:key.startsWith("ov")?1:2,axisLabelVisible:false,title:name}));
 }
 ASJRVP.update(chart,s,s.bars,chartLevels);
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
boot();refresh();setInterval(refresh,1000);
