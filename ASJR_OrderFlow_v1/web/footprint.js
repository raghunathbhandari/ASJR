"use strict";
const el=id=>document.getElementById(id);
let chart,series,overlay=el("overlay"),latest=null,lastKey="",lastHistoryCount=0,lines=[],referenceLabels=[],busy=false,chosen=ASJRView.initialSymbol,generation=0;
const fmt=n=>Number(n).toLocaleString("en-GB",{maximumFractionDigits:0});
const money=n=>n==null?"—":Number(n).toFixed(2);
const uk=t=>t?new Date(t*1000).toLocaleString("en-GB",{timeZone:"Europe/London"}):"—";
const ukClock=t=>new Date(t*1000).toLocaleTimeString("en-GB",{timeZone:"Europe/London",hour:"2-digit",minute:"2-digit"});
// Keep the native series for coordinates, autoscaling, time axis and crosshair.
// Non-classic modes draw a narrow OHLC body once on the overlay.
const modeNames=["classic","footprint","bubbles","bars","zones"];
const initialMode=new URLSearchParams(window.location.search).get("view");
if(modeNames.includes(initialMode))el("mode").value=initialMode;
const compact=n=>Math.abs(n)>=1000?(n/1000).toFixed(1)+"k":fmt(n);
const signed=n=>(n>0?"+":"")+compact(n);
function modeLegend(){
 const mode=el("mode").value;
 el("modelegend").textContent={classic:"Classic OHLC candles",footprint:"Red sell × green buy · grey dot = unknown · outlined = highest volume",bubbles:"Top positive and negative net-delta rows per candle · area scaled by magnitude",bars:"Net delta by price row · red left / green right · total candle delta below",zones:"Strongest absolute net-delta price row per candle · signed value"}[mode];
}
function applyMode(){
 if(!series)return;
 const fp=el("mode").value!=="classic", clear="rgba(0,0,0,0)";
 modeLegend();
 series.applyOptions({upColor:fp?clear:"#bfc4c7",downColor:fp?clear:"#3975cb",
   wickUpColor:fp?clear:"#bfc4c7",wickDownColor:fp?clear:"#3975cb",
   wickVisible:!fp,borderVisible:false,priceLineColor:"#858b93"});
}
function recent(){
 if(!chart||!latest?.bars.length)return;
 const n=latest.bars.length;
 // Keep space for side profiles rather than putting candles underneath them.
 const plot=el("chartbox").clientWidth-chart.priceScale("right").width();
 const side=Math.min(145,plot*.22);
 const count=Math.max(1,Math.min(6,Math.floor((plot-2*side)/122)));
 const spacing=Math.max(122,chart.timeScale().options().barSpacing||128),pad=(side+spacing/2+14)/spacing;
 if(plot<=0)return;
 chart.timeScale().applyOptions({rightOffset:pad});
 chart.timeScale().setVisibleLogicalRange({from:n-1+pad-Math.max(1,plot/spacing),to:n-1+pad});
}
function boot(){
 if(!window.LightweightCharts){el("empty").textContent="Chart library not installed. See docs/05_VPS_BOT.md.";return;}
 const L=window.LightweightCharts;
 chart=L.createChart(el("chart"),{autoSize:true,layout:{background:{color:"#111315"},textColor:"#9da3aa",attributionLogo:true},
  grid:{vertLines:{visible:false},horzLines:{visible:false}},rightPriceScale:{borderColor:"#303437",scaleMargins:{top:.12,bottom:.12}},
  timeScale:{timeVisible:true,secondsVisible:false,barSpacing:128,minBarSpacing:3,rightOffset:1,borderColor:"#303437",tickMarkFormatter:(t,type)=>typeof t==="number"?(type<=2?new Date(t*1000).toLocaleDateString("en-GB",{timeZone:"Europe/London",day:"2-digit",month:"short"}):ukClock(t)):null},
  localization:{timeFormatter:t=>typeof t==="number"?uk(t):String(t)}});
 series=chart.addSeries(L.CandlestickSeries,{upColor:"#bfc4c7",downColor:"#3975cb",wickUpColor:"#bfc4c7",wickDownColor:"#3975cb",borderVisible:false,lastValueVisible:false,priceLineVisible:true,priceLineColor:"#858b93",priceLineWidth:1,priceLineStyle:2});
 applyMode();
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
 // Footprint mode: independent sell column | narrow OHLC | buy column.
 if(el("mode").value!=="classic"){
  const mode=el("mode").value;
  const bars=latest.bars, base=latest.bin_cents||10, ts=chart.timeScale();
  const coords=bars.map(b=>ts.timeToCoordinate(b.time));
  let spacing=Number(ts.options().barSpacing)||128;
  for(let i=1;i<coords.length;i++){
   if(coords[i]!=null&&coords[i-1]!=null){spacing=Math.abs(coords[i]-coords[i-1]);break;}
  }
  const close=bars.at(-1)?.close;
  const y0=close==null?null:series.priceToCoordinate(close);
  const y1=close==null?null:series.priceToCoordinate(close+base/100);
  let group=1, pixel=(y0==null||y1==null)?0:Math.abs(y1-y0);
  while(pixel>0&&pixel*group<16&&group<1024)group*=2;
  const rowStep=base*group, enough=spacing>=94&&pixel>0&&pixel*group>=12;
  el("fpinfo").textContent=enough?(mode==="footprint"?"Footprint":"Delta")+" row $"+(rowStep/100).toFixed(2)+" · inferred":"Zoom in for order-flow details";
  const half=Math.min(57,(spacing-12)/2), edge=colW+5;
  const bodyWidth=Math.max(1,Math.min(6,spacing*.22));
  const short=n=>n===0?"—":n>=10000?(n/1000).toFixed(1)+"k":n>=1000?(n/1000).toFixed(2)+"k":fmt(n);
  ctx.font="11px ui-monospace, SFMono-Regular, Consolas, monospace";
  ctx.textBaseline="middle";
  // Draw only in the center region so profile bars and candles never overlap.
  ctx.save();ctx.beginPath();ctx.rect(edge,0,Math.max(0,right-2*edge),bottom);ctx.clip();
  for(let i=0;i<bars.length;i++){
   const b=bars[i],x=coords[i];
   if(x==null||x<edge||x>right-edge)continue;
   const yo=series.priceToCoordinate(b.open),yc=series.priceToCoordinate(b.close);
   const yh=series.priceToCoordinate(b.high),yl=series.priceToCoordinate(b.low);
   if([yo,yc,yh,yl].some(v=>v==null||!Number.isFinite(v)))continue;
   if(enough&&x-half>=edge&&x+half<=right-edge){
    const grouped=new Map();
    for(const r of b.footprint||[]){
     const k=Math.floor(r.cents/rowStep)*rowStep;
     const a=grouped.get(k)||{buy:0,sell:0,unknown:0};
     a.buy+=r.buy;a.sell+=r.sell;a.unknown+=r.unknown;grouped.set(k,a);
    }
    let peak=-1,peakVolume=-1;
    for(const [k,r] of grouped){const v=r.buy+r.sell+r.unknown;if(v>peakVolume){peak=k;peakVolume=v;}}
    if(mode==="footprint")for(const [k,r] of grouped){
     const y=series.priceToCoordinate((k+(rowStep-base)/2)/100);
     if(y==null||y<8||y>bottom-8)continue;
     const left=x-half,rightCell=x+12, cellW=half-12;
     // Separate table cells. The center lane is always empty.
     ctx.fillStyle="#181b1e";
     ctx.fillRect(left,y-6,cellW,12);ctx.fillRect(rightCell,y-6,cellW,12);
     if(k===peak){
      ctx.strokeStyle="#81858a";ctx.lineWidth=.7;
      ctx.strokeRect(left,y-6,cellW,12);ctx.strokeRect(rightCell,y-6,cellW,12);
     }
     ctx.textAlign="right";ctx.fillStyle=r.sell?"#e27578":"#666c72";
     ctx.fillText(short(r.sell),x-14,y,cellW-4);
     ctx.textAlign="left";ctx.fillStyle=r.buy?"#6bc49c":"#666c72";
     ctx.fillText(short(r.buy),x+14,y,cellW-4);
     // Neutral marker is outside the candle and both numeric cells.
     if(r.unknown){ctx.fillStyle="#989ca1";ctx.beginPath();ctx.arc(x-8,y,1.6,0,Math.PI*2);ctx.fill();}
    }
    if(mode!=="footprint"){
     const points=[...grouped].map(([k,r])=>({k,d:r.buy-r.sell,y:series.priceToCoordinate((k+(rowStep-base)/2)/100)}))
      .filter(p=>p.d!==0&&p.y!=null&&Number.isFinite(p.y)&&p.y>=8&&p.y<=bottom-8);
     const maxAbs=Math.max(1,...points.map(p=>Math.abs(p.d)));
     const lane=Math.min(half-7,45), green="#6bc49c", red="#e27578";
     if(mode==="bars"){
      for(const p of points){
       const width=Math.max(1,lane*Math.abs(p.d)/maxAbs);
       ctx.fillStyle=p.d>0?green:red;
       ctx.globalAlpha=.8;
       ctx.fillRect(p.d>0?x+7:x-7-width,p.y-4,width,8);
      }
      ctx.globalAlpha=1;
      if(yl+14<bottom&&b.delta!=null){
       ctx.textAlign="center";ctx.fillStyle=b.delta>0?green:b.delta<0?red:"#9da3aa";
       ctx.fillText(signed(b.delta),x,yl+12,2*half);
      }
     }else{
      // Pick only one positive and one negative price row (or a single dominant row).
      const rank=points.slice().sort((a,b)=>Math.abs(b.d)-Math.abs(a.d));
      const picks=mode==="zones"?rank.slice(0,1):[rank.find(p=>p.d>0),rank.find(p=>p.d<0)].filter(Boolean);
      for(const p of picks){
       const c=p.d>0?green:red, sign=p.d>0?1:-1;
       if(mode==="bubbles"){
        const maxR=Math.min(19,(lane-3)/2), radius=Math.max(7,maxR*Math.sqrt(Math.abs(p.d)/maxAbs));
        const cx=x+sign*(radius+8);
        // Opposite signs occupy disjoint lanes, with no circle on the OHLC body.
        if(p.y-radius<0||p.y+radius>bottom)continue;
        ctx.beginPath();ctx.arc(cx,p.y,radius,0,Math.PI*2);
        ctx.fillStyle=c;ctx.globalAlpha=.18;ctx.fill();ctx.globalAlpha=.9;ctx.strokeStyle=c;ctx.lineWidth=1;ctx.stroke();
        ctx.globalAlpha=1;ctx.fillStyle=c;ctx.textAlign="center";ctx.fillText(compact(Math.abs(p.d)),cx,p.y,Math.max(1,2*radius-4));
       }else{
        const width=lane, left=p.d>0?x+7:x-7-width;
        if(p.y-7<0||p.y+7>bottom)continue;
        ctx.fillStyle=c;ctx.globalAlpha=.18;ctx.fillRect(left,p.y-7,width,14);
        ctx.globalAlpha=.85;ctx.strokeStyle=c;ctx.lineWidth=1;ctx.strokeRect(left,p.y-7,width,14);
        ctx.globalAlpha=1;ctx.fillStyle=c;ctx.textAlign="center";ctx.fillText(signed(p.d),left+width/2,p.y,width-4);
       }
      }
     }
    }
   }
   // Draw the real OHLC wick and a fixed-width body, never a wide native body.
   const c=b.close>=b.open?"#bfc4c7":"#3975cb";
   ctx.strokeStyle=c;ctx.lineWidth=1;ctx.beginPath();
   ctx.moveTo(x,yh);ctx.lineTo(x,yl);ctx.stroke();
   ctx.fillStyle=c;ctx.fillRect(x-bodyWidth/2,Math.min(yo,yc),bodyWidth,Math.max(1,Math.abs(yc-yo)));
  }
  ctx.restore();
 }else el("fpinfo").textContent="Classic candles";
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
 el("coverage").textContent="Captured NY day "+(s.day||"—")+" | "+uk(s.first_ts)+" → "+uk(s.last_ts)+" UK | Stream gaps: "+s.gaps+" | Last received trade: "+(s.age===null?"—":s.age+"s ago")+" | Captured data only; gaps may exist.";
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
  else{if(key!==lastKey&&s.bars.length){recent();lastKey=key;}}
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
el("mode").onchange=()=>{const u=new URL(window.location.href);u.searchParams.set("view",el("mode").value);window.history.replaceState(null,"",u);applyMode();if(latest)paint(latest);if(el("mode").value!=="classic")recent();draw();};
el("focus").onclick=()=>{recent();draw();};
boot();refresh();setInterval(refresh,1000);
