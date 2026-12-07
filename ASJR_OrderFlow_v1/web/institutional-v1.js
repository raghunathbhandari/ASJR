"use strict";
const el=id=>document.getElementById(id);
let chart,series,fullVolume,overlay=el("overlay"),latest=null,lastKey="",lastHistoryCount=0,lines=[],referenceLabels=[],busy=false,chosen=ASJRView.initialSymbol,generation=0;
const fullChart=document.body.classList.contains("full-workspace");
const MODE_KEY="asjr.institutional.chartType";
let chartMode="footprint",displayBars=[],displayIndex=new Map(),renkoBrick=2;
try{const v=localStorage.getItem(MODE_KEY);if(ASJRChartModes.modes.includes(v))chartMode=v;}catch(e){}
const modeMenu=el("instChartModeMenu"),modeSummary=modeMenu.querySelector("summary"),modeOptions=modeMenu.querySelector(".inst-mode-options");
const modeButtons=[...modeOptions.querySelectorAll("[data-chart-mode]")];
function syncChartMenu(){
 for(const b of modeButtons)b.setAttribute("aria-pressed",String(b.dataset.chartMode===chartMode));
 const selected=modeButtons.find(b=>b.dataset.chartMode===chartMode);
 if(!selected)return;
 el("instChartModeIcon").replaceChildren(selected.querySelector("svg").cloneNode(true));
 el("instChartModeName").textContent=selected.dataset.shortLabel;
 modeSummary.setAttribute("aria-label","Chart type: "+selected.dataset.shortLabel);
}
function positionChartMenu(){
 if(!modeMenu.open)return;
 const rect=modeSummary.getBoundingClientRect(),w=modeOptions.offsetWidth;
 modeOptions.style.top=(rect.bottom+6)+"px";
 modeOptions.style.left=Math.max(4,Math.min(rect.left,window.innerWidth-w-4))+"px";
}
syncChartMenu();
modeMenu.addEventListener("toggle",()=>{if(modeMenu.open)positionChartMenu();});
window.addEventListener("resize",positionChartMenu);
document.addEventListener("pointerdown",e=>{if(modeMenu.open&&!modeMenu.contains(e.target))modeMenu.open=false;});
modeMenu.addEventListener("keydown",e=>{
 if(e.key==="Escape"&&modeMenu.open){e.preventDefault();modeMenu.open=false;modeSummary.focus();return;}
 if(!["ArrowDown","ArrowUp","Home","End"].includes(e.key))return;
 e.preventDefault();modeMenu.open=true;positionChartMenu();
 const i=modeButtons.indexOf(document.activeElement),n=modeButtons.length;
 const next=e.key==="Home"?0:e.key==="End"?n-1:e.key==="ArrowDown"?(i+1)%n:i<0?n-1:(i+n-1)%n;
 modeButtons[next].focus();
});
function currentBrick(s){
 const tick=s?.volume_unit==="contracts"?.25:.01;
 const key="asjr.institutional.brick."+(s?.symbol||chosen||"MES");
 let n=ASJRChartModes.defaultBrick(s?.symbol||chosen||"MES");
 try{const v=localStorage.getItem(key);if(v!==null&&Number(v)>=tick&&Number(v)<=10000)n=Number(v);}catch(e){}
 return ASJRChartModes.brickTicks(n,tick)*tick;
}
function updateChartControls(s){
 const tick=s?.volume_unit==="contracts"?.25:.01;
 renkoBrick=currentBrick(s);
 el("instBrickControl").hidden=chartMode!=="renko";
 const input=el("instBrick");
 input.step=String(tick);input.min=String(tick);
 if(document.activeElement!==input)input.value=String(renkoBrick);
 el("fit").textContent=chartMode==="footprint"?"Recent footprint":chartMode==="renko"?"Recent bricks":"Recent chart";
}
function changeChartMode(value){
 if(!ASJRChartModes.modes.includes(value))return;
 chartMode=value;lastKey="";candleHoverTime=null;syncChartMenu();
 try{localStorage.setItem(MODE_KEY,value);}catch(e){}
 updateChartControls(latest);
 if(chart)chart.timeScale().applyOptions({barSpacing:value==="footprint"?146:value==="balloon"?64:18});
 if(latest)paint(latest);else draw();
}
for(const b of modeButtons)b.addEventListener("click",()=>{
 changeChartMode(b.dataset.chartMode);
 modeMenu.open=false;modeSummary.focus();
});
el("instBrick").addEventListener("change",()=>{
 const tick=latest?.volume_unit==="contracts"?.25:.01;
 const n=Number(el("instBrick").value);
 if(!Number.isFinite(n)||n<tick||n>10000){el("instBrick").value=String(renkoBrick);return;}
 renkoBrick=ASJRChartModes.brickTicks(n,tick)*tick;
 try{localStorage.setItem("asjr.institutional.brick."+(latest?.symbol||chosen||"MES"),String(renkoBrick));}catch(e){}
 lastKey="";el("instBrick").value=String(renkoBrick);
 if(latest)paint(latest);
});
const fmt=n=>Number(n).toLocaleString("en-GB",{maximumFractionDigits:0});
const money=n=>n==null?"—":Number(n).toFixed(2);
const uk=t=>t?new Date(t*1000).toLocaleString("en-GB",{timeZone:"Europe/London"}):"—";
const ukClock=t=>new Date(t*1000).toLocaleTimeString("en-GB",{timeZone:"Europe/London",hour:"2-digit",minute:"2-digit"});
// Institutional chart only; the shared visual-v1.js owns all paper execution.
const PALETTES={
 dark:{bg:"#111315",text:"#c8d0d7",border:"#343b42",profile:"#77868b",profileBuy:"#35c77b",profileSell:"#ef6676",up:"#52c58b",down:"#e66a78",sellCell:"#38252c",buyCell:"#203a2d",neutral:"#1c2328",sellText:"#f0a0aa",buyText:"#95e0ae",pos:"#62d994",neg:"#ff8495",posBar:"#259d56",negBar:"#bd4056",unknown:"#a3abb1",outline:"#a8b4b9",historic:"#d1b879",strip:"#20262a",missing:"#353e44",missingText:"#aeb9c0",close:"#c8d6df",vwap:"#d1b879",pdh:"#e56b78",ov:"#ad86e8",va:"#619bf1",poc:"#e8cc55",rth:"#70b69a",tagText:"#111315"},
 light:{bg:"#ffffff",text:"#34424a",border:"#c6cdd1",profile:"#bdc7c6",profileBuy:"#238b50",profileSell:"#b64d55",up:"#267d48",down:"#993a45",sellCell:"#f8e4e3",buyCell:"#e0f0df",neutral:"#f3f5f4",sellText:"#8d3541",buyText:"#246b36",pos:"#146d34",neg:"#a51d31",posBar:"#219a4a",negBar:"#bc2738",unknown:"#7d8588",outline:"#7d8588",historic:"#a98435",strip:"#eef1f2",missing:"#d6dcdf",missingText:"#566168",close:"#273842",vwap:"#b28a25",pdh:"#b44b57",ov:"#8959b6",va:"#4079bd",poc:"#ac861c",rth:"#508875",tagText:"#ffffff"}
};
const THEME_KEY="asjr.institutional.theme";
let theme="dark";
try{if(localStorage.getItem(THEME_KEY)==="light")theme="light";}catch(e){}
let palette={...PALETTES[theme]};
document.body.dataset.instTheme=theme;
el("instTheme").value=theme;
function setTheme(value){
 if(!Object.hasOwn(PALETTES,value))return;
 theme=value;applyDirectionalPalette();document.body.dataset.instTheme=theme;
 el("instTheme").value=theme;
 try{localStorage.setItem(THEME_KEY,theme);}catch(e){}
 if(chart){chart.applyOptions({layout:{background:{color:palette.bg},textColor:palette.text},rightPriceScale:{borderColor:palette.border},timeScale:{borderColor:palette.border}});if(latest)paint(latest);else draw();}
}
el("instTheme").addEventListener("change",()=>setTheme(el("instTheme").value));
// All directional appearance shares a palette; quantities and order logic are unchanged.
// Each pair is bullish (close >= open), then bearish (close < open).
const CANDLE_SCHEMES={
 "green-red":null, // Original theme-aware green/red.
 "white-blue":["#f2f4f5","#4289e8"],
 "purple-green":["#38b978","#a97be9"], // Legacy saved key; green bullish, purple bearish.
 "grey-white":["#8a969f","#f2f4f5"],
 "monk":["#e8c64d","#db4b51"],
 "teal-red":["#26a69a","#ef5350"],
 "orange-blue":["#f39b38","#4389db"]
};
const CANDLE_KEY="asjr.institutional.candleColors";
let candleScheme="green-red";
try{const v=localStorage.getItem(CANDLE_KEY);if(Object.hasOwn(CANDLE_SCHEMES,v))candleScheme=v;}catch(e){}
el("instCandleColors").value=candleScheme;
function mixColor(a,b,t){
 const ch=(s,i)=>parseInt(s.slice(i,i+2),16);
 const hex=n=>Math.round(n).toString(16).padStart(2,"0");
 return "#"+[1,3,5].map(i=>hex(ch(a,i)*(1-t)+ch(b,i)*t)).join("");
}
function luminance(hex){
 const channels=[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4);
 return .2126*channels[0]+.7152*channels[1]+.0722*channels[2];
}
function contrast(a,b){const x=luminance(a),y=luminance(b);return (Math.max(x,y)+.05)/(Math.min(x,y)+.05);}
function readable(color,bg,min=4.5){
 const target=luminance(bg)>.35?"#000000":"#ffffff";
 let result=color;
 for(let i=1;i<=20&&contrast(result,bg)<min;i++)result=mixColor(color,target,i/20);
 return result;
}
function directionalColors(mode){
 const p={...PALETTES[mode]},pair=CANDLE_SCHEMES[candleScheme];
 if(pair){
  const [up,down]=pair;
  const cell=base=>mixColor(p.bg,base,mode==="dark"?.20:.16);
  const buyCell=cell(up),sellCell=cell(down);
  const buy=readable(up,buyCell),sell=readable(down,sellCell);
  const bar=base=>readable(base,p.bg,2.5);
  Object.assign(p,{up,down,buyCell,sellCell,buyText:buy,sellText:sell,
   pos:readable(up,p.bg),neg:readable(down,p.bg),posBar:bar(up),negBar:bar(down),
   profileBuy:bar(up),profileSell:bar(down),pdh:bar(down),rth:bar(up)});
 }
 // Signed labels must be legible on solid delta bars (including white/yellow).
 p.stripPos=pair?p.posBar:"#27894b";p.stripNeg=pair?p.negBar:"#a82d3d";
 const foreground=bg=>contrast("#ffffff",bg)>=contrast("#111315",bg)?"#ffffff":"#111315";
 p.stripPosText=foreground(p.stripPos);p.stripNegText=foreground(p.stripNeg);
 return p;
}
function applyDirectionalPalette(){
 palette=directionalColors(theme);
 const panel=directionalColors("dark");
 const vars={"--inst-pos":palette.pos,"--inst-neg":palette.neg,"--inst-buy-cell":palette.buyCell,"--inst-sell-cell":palette.sellCell,
 "--inst-buy-text":palette.buyText,"--inst-sell-text":palette.sellText,"--inst-pos-bar":palette.stripPos,"--inst-neg-bar":palette.stripNeg,
 "--inst-pos-bar-text":palette.stripPosText,"--inst-neg-bar-text":palette.stripNegText,
 "--asjr-trade-positive":panel.pos,"--asjr-trade-negative":panel.neg,
 "--inst-trade-buy-bg":panel.buyCell,"--inst-trade-sell-bg":panel.sellCell};
 for(const [k,val] of Object.entries(vars))document.body.style.setProperty(k,val);
}
applyDirectionalPalette();
el("instCandleColors").addEventListener("change",()=>{
 const v=el("instCandleColors").value;
 if(!Object.hasOwn(CANDLE_SCHEMES,v))return;
 candleScheme=v;
 try{localStorage.setItem(CANDLE_KEY,v);}catch(e){}
 applyDirectionalPalette();
 if(latest)paint(latest);else draw();
});
function candleColors(up){
 const pair=CANDLE_SCHEMES[candleScheme];
 const fill=pair?pair[up?0:1]:(up?palette.up:palette.down);
 // White and gold remain visible on a light chart with a contrasting wick/outline.
 const outline=theme==="light"&&fill==="#f2f4f5"?"#59666f":
               theme==="light"&&fill==="#e8c64d"?"#94721b":fill;
 return {fill,outline};
}
const signed=n=>(n>0?"+":"")+fmt(n);
const px=()=>latest?.volume_unit==="contracts"?.25:.01;
function fullLevelStyle(k){
 if(["pdh","pdl"].includes(k))return {color:palette.pdh,lineWidth:2,lineStyle:0};
 if(["ovh","ovl"].includes(k))return {color:palette.ov,lineWidth:1,lineStyle:2};
 if(["vah","val"].includes(k))return {color:palette.va,lineWidth:1,lineStyle:2};
 if(k==="poc")return {color:palette.poc,lineWidth:1,lineStyle:2};
 return {color:palette.rth,lineWidth:1,lineStyle:2};
}
function fitView(){
 const n=displayBars.length;if(!n)return;
 const w=el("chartbox").clientWidth-chart.priceScale("right").width();
 const spacing=chartMode==="footprint"?150:chartMode==="balloon"?64:18;
 const lane=Math.min(126,Math.max(50,w*.18));
 const pad=chartMode==="footprint"?Math.max(1.4,(lane+spacing/2+12)/spacing):1.4;
 if(w<=0)return;
 chart.timeScale().applyOptions({rightOffset:pad});
 chart.timeScale().setVisibleLogicalRange({from:n-1+pad-Math.max(1,w/spacing),to:n-1+pad});
}
let candleHoverTime=null;
let candleIndex=new Map();
function candleChange(b){
 const valid=Number.isFinite(b?.open)&&b.open>0&&Number.isFinite(b?.close);
 const points=valid?b.close-b.open:null;
 const percent=valid?points/b.open*100:null;
 const fmt=(v,suffix)=>v===null?"—":(v>0?"+":v<0?"−":"")+Math.abs(v).toFixed(2)+suffix;
 return {points:fmt(points," pts"),percent:fmt(percent,"%"),direction:points===null||points===0?"flat":points>0?"up":"down"};
}
function candleReadout(){
 const bars=displayBars;
 const hovered=candleHoverTime===null?null:candleIndex.get(candleHoverTime);
 const b=hovered||bars.at(-1);
 const label=el("instCandleTime"),change=el("instChg");
 label.textContent=(hovered?"Selected":"Latest")+(chartMode==="renko"?" brick":"")+" · "+(b?uk(b.sourceTime??b.time):"—");
 for(const [id,key] of [["instO","open"],["instH","high"],["instL","low"],["instC","close"]]){
  el(id).textContent=Number.isFinite(b?.[key])?money(b[key]):"—";
 }
 const delta=candleChange(b),points=el("instChgPts");
 change.textContent=delta.percent;points.textContent=delta.points;
 change.dataset.direction=points.dataset.direction=delta.direction;
}
function boot(){
 if(!window.LightweightCharts){el("empty").textContent="Chart library not installed";return;}
 const L=window.LightweightCharts;
 chart=L.createChart(el("chart"),{autoSize:true,layout:{background:{color:palette.bg},textColor:palette.text,attributionLogo:true},
 grid:{vertLines:{visible:false},horzLines:{visible:false}},rightPriceScale:{borderColor:palette.border,scaleMargins:{top:.08,bottom:.18}},
 timeScale:{timeVisible:true,secondsVisible:false,barSpacing:chartMode==="footprint"?146:chartMode==="balloon"?64:18,borderColor:palette.border,tickMarkFormatter:(t,type)=>{
  if(typeof t!=="number")return null;
  if(chartMode==="renko"){const source=displayIndex.get(t)?.sourceTime;return source?ukClock(source):"";}
  return type<=2?new Date(t*1000).toLocaleDateString("en-GB",{timeZone:"Europe/London",day:"2-digit",month:"short"}):ukClock(t);
 }},localization:{timeFormatter:t=>typeof t==="number"?(chartMode==="renko"?(displayIndex.has(t)?uk(displayIndex.get(t).sourceTime):"Brick") :uk(t)):String(t)}});
 series=chart.addSeries(L.CandlestickSeries,{upColor:"rgba(0,0,0,0)",downColor:"rgba(0,0,0,0)",wickVisible:false,borderVisible:false,lastValueVisible:false,priceLineVisible:false,
 autoscaleInfoProvider:original=>{const info=original(),mark=latest?.bars?.at(-1)?.close;if(chartMode!=="renko"||!info?.priceRange||!Number.isFinite(mark))return info;return {...info,priceRange:{minValue:Math.min(info.priceRange.minValue,mark),maxValue:Math.max(info.priceRange.maxValue,mark)}};}
 });
 chart.subscribeCrosshairMove(param=>{
  candleHoverTime=typeof param.time==="number"&&param.point&&candleIndex.has(param.time)?param.time:null;
  candleReadout();
 });
 el("chartbox").addEventListener("pointerleave",()=>{candleHoverTime=null;candleReadout();});
 updateChartControls(latest);el("fit").onclick=fitView;
 setInterval(draw,150);
}
function groupRows(rows,step,base,profile=false){
 const out=new Map();
 for(const r of rows||[]){
  const cents=profile?Math.round(Number(r.price)*100):r.cents;
  if(!Number.isFinite(cents))continue;
  const k=Math.floor(cents/step)*step;
  if(!out.has(k))out.set(k,{price:(k+(step-base)/2)/100,buy:0,sell:0,unknown:0});
  const v=out.get(k);for(const name of ["buy","sell","unknown"])v[name]+=Number(r[name])||0;
 }
 return [...out.values()].map(v=>({...v,volume:v.buy+v.sell+v.unknown,delta:v.buy-v.sell}));
}
function draw(){
 if(!chart||!series||!latest)return;
 const box=el("chartbox"),w=box.clientWidth,h=box.clientHeight,dpr=window.devicePixelRatio||1;
 if(overlay.width!==Math.round(w*dpr)||overlay.height!==Math.round(h*dpr)){overlay.width=Math.round(w*dpr);overlay.height=Math.round(h*dpr);}
 const ctx=overlay.getContext("2d");ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);
 const right=w-chart.priceScale("right").width(),bottom=h-chart.timeScale().height(),floor=chartMode==="renko"?bottom:bottom-28;
 if(right<60||floor<40)return;
 // Background only: use the rendered data identity, not a pending selection.
 ASJRView.watermark(ctx,latest.symbol,latest.chart_tf,right,floor,palette.text);
 const bars=displayBars,mark=bars.at(-1)?.close,base=Number(latest.bin_cents)||Math.round(px()*100);
 if(!Number.isFinite(mark)||base<=0){if(chartMode==="renko"){el("instRowInfo").textContent="Renko · "+money(renkoBrick)+" points · no completed bricks";el("instModeLegend").textContent="Completed source closes only";el("instDeltaLegend").textContent="No per-brick delta";}return;}
 const y0=series.priceToCoordinate(mark),y1=series.priceToCoordinate(mark+base/100);
 const pix=y0==null||y1==null?0:Math.abs(y1-y0);
 if(!pix)return;
 const group=Math.max(1,Math.ceil(13/pix)),step=base*group;
 const rowH=Math.min(18,Math.max(12,pix*group*.9));
 const lane=Math.min(126,Math.max(50,right*.18)),edge=right-lane-5;
 const spacing=chart.timeScale().options().barSpacing;
 const half=Math.min(73,Math.max(0,spacing/2-2));
 el("instRowInfo").textContent=chartMode==="footprint"?"Sell | OHLC | Buy | Δ · row $"+(step/100).toFixed(2)+(group>1?" (grouped)":"")+" · inferred":chartMode==="renko"?"Renko · "+money(renkoBrick)+" points · completed "+el("tf").value+"m closes":chartMode==="balloon"?"Balloon · captured large trades":chartMode==="line"?"Line · real bar closes":"Normal · real OHLC candles";
 el("instModeLegend").textContent=chartMode==="footprint"?"Grey dot = unknown side · outline = bar POC":chartMode==="renko"?"Synthetic bricks · 2-brick reversal · real market levels":chartMode==="balloon"?"Circle size = trade size · colour = inferred side":"Gold dot = restored historical OHLC";
 el("instDeltaLegend").textContent=chartMode==="renko"?"No per-brick delta · actual market price shown":"Bottom: captured bar delta";
 ctx.save();ctx.beginPath();ctx.rect(0,0,right,bottom);ctx.clip();
 const profiles=groupRows(latest.profile,step,base,true);
 const maxV=profiles.reduce((m,r)=>Math.max(m,r.volume),1);
 for(const r of profiles){const y=series.priceToCoordinate(r.price);if(y==null||y<0||y>floor)continue;const vw=(lane-9)*r.volume/maxV;
  ctx.fillStyle=palette.profile;ctx.fillRect(right-vw-2,y-rowH/2,vw,rowH);
  ctx.fillStyle=r.delta>=0?palette.profileBuy:palette.profileSell;ctx.fillRect(right-3,y-rowH/2,3,rowH);
 }
 ctx.strokeStyle=palette.border;ctx.beginPath();ctx.moveTo(edge+2,0);ctx.lineTo(edge+2,floor);ctx.stroke();
 ctx.font="10px ui-monospace,Consolas,monospace";ctx.textBaseline="middle";
 const short=n=>Math.abs(n)>=10000?(n/1000).toFixed(1)+"k":fmt(n);
 ctx.save();ctx.beginPath();ctx.rect(0,0,edge,floor);ctx.clip();
 if(chartMode==="line"){
  ctx.strokeStyle=palette.close;ctx.lineWidth=1.6;ctx.beginPath();let connected=false;
  for(const b of bars){
   const x=chart.timeScale().timeToCoordinate(b.time),y=series.priceToCoordinate(b.close);
   if(x==null||y==null||!Number.isFinite(x)||!Number.isFinite(y)){connected=false;continue;}
   if(connected)ctx.lineTo(x,y);else ctx.moveTo(x,y);connected=true;
  }
  ctx.stroke();
 }
 for(const b of bars){
  const x=chart.timeScale().timeToCoordinate(b.time);if(x==null||x<0||x>edge)continue;
  const yo=series.priceToCoordinate(b.open),yc=series.priceToCoordinate(b.close),yh=series.priceToCoordinate(b.high),yl=series.priceToCoordinate(b.low);
  if([yo,yc,yh,yl].some(v=>v==null||!Number.isFinite(v)))continue;
  const {fill,outline}=candleColors(b.close>=b.open);
  if(chartMode!=="line"){
   if(chartMode!=="renko"){ctx.strokeStyle=outline;ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(x,yh);ctx.lineTo(x,yl);ctx.stroke();}
   const bodyY=Math.min(yo,yc),bodyH=Math.max(1,Math.abs(yo-yc));
   const bodyW=chartMode==="footprint"?4:chartMode==="balloon"?Math.max(3,Math.min(9,spacing*.18)):Math.max(1,Math.min(34,spacing*.78));
   ctx.fillStyle=fill;ctx.fillRect(x-bodyW/2,bodyY,bodyW,bodyH);
   if(outline!==fill){ctx.strokeStyle=outline;ctx.strokeRect(x-bodyW/2,bodyY,bodyW,bodyH);}
  }
  if(chartMode==="footprint"&&half>=64&&x-half>=0&&x+half<=edge){
   const rows=groupRows(b.footprint,step,base),peak=rows.reduce((m,r)=>Math.max(m,r.volume),0),maxD=rows.reduce((m,r)=>Math.max(m,Math.abs(r.delta)),1);
   for(const r of rows){
    const y=series.priceToCoordinate(r.price);if(y==null||y<rowH/2||y>floor-rowH/2)continue;
    const left=x-half+2,sellX=x-5,buyX=x+5,deltaX=x+half-25,barX=x+half-43;
    ctx.fillStyle=r.sell>r.buy?palette.sellCell:palette.neutral;ctx.fillRect(left,y-rowH/2,sellX-left-1,rowH);
    ctx.fillStyle=r.buy>r.sell?palette.buyCell:palette.neutral;ctx.fillRect(buyX,y-rowH/2,barX-buyX,rowH);
    ctx.fillStyle=r.delta>=0?palette.posBar:palette.negBar;ctx.fillRect(barX,y-rowH/2+1,Math.max(0,17*Math.abs(r.delta)/maxD),rowH-2);
    ctx.textAlign="right";ctx.fillStyle=palette.sellText;ctx.fillText(short(r.sell),sellX-2,y,sellX-left-2);
    ctx.textAlign="left";ctx.fillStyle=palette.buyText;ctx.fillText(short(r.buy),buyX+1,y,barX-buyX-2);
    ctx.textAlign="right";ctx.fillStyle=r.delta>=0?palette.pos:palette.neg;ctx.fillText(short(r.delta),x+half-1,y,Math.max(12,x+half-deltaX));
    if(r.unknown){ctx.fillStyle=palette.unknown;ctx.beginPath();ctx.arc(x+3,y,1.8,0,Math.PI*2);ctx.fill();}
    if(peak>0&&r.volume===peak){ctx.strokeStyle=palette.outline;ctx.strokeRect(left,y-rowH/2,x+half-left,rowH);}
   }
  }
  if(b.source==="historical"||b.source==="mixed"){ctx.fillStyle=palette.historic;ctx.beginPath();ctx.arc(x,yh-5,2,0,Math.PI*2);ctx.fill();}
 }
 if(chartMode==="balloon"){
  const tf=Number(el("tf").value)*60,candidates=[];
  for(const b of latest.bubbles||[]){
   const x=chart.timeScale().timeToCoordinate(Math.floor(b.time/tf)*tf),y=series.priceToCoordinate(b.price),size=Number(b.size);
   if(x==null||y==null||!Number.isFinite(size)||size<=0||x<0||x>edge||y<0||y>floor)continue;
   candidates.push({...b,x,y,size});
  }
  const maxSize=candidates.reduce((m,b)=>Math.max(m,b.size),1),placed=[];
  for(const b of candidates.sort((a,b)=>b.size-a.size).slice(0,250)){
   const radius=Math.min(18,Math.max(3,Math.min(spacing*.30,18)*Math.sqrt(b.size/maxSize)));
   if(b.x-radius<0||b.x+radius>edge||b.y-radius<0||b.y+radius>floor||placed.some(p=>Math.hypot(p.x-b.x,p.y-b.y)<p.radius+radius+2))continue;
   placed.push({...b,radius});
  }
  for(const b of placed.reverse()){
   const c=b.side==="buy"?palette.posBar:b.side==="sell"?palette.negBar:palette.unknown;
   ctx.beginPath();ctx.arc(b.x,b.y,b.radius,0,2*Math.PI);
   ctx.fillStyle=c;ctx.globalAlpha=.35;ctx.fill();ctx.globalAlpha=1;ctx.strokeStyle=c;ctx.lineWidth=1.4;ctx.stroke();
   if(b.radius>=8){ctx.font="10px system-ui";ctx.textAlign="center";ctx.fillStyle=palette.text;ctx.fillText(short(b.size),b.x,b.y,b.radius*2-2);}
  }
  el("bubblecount").textContent="Visible "+placed.length+" / "+candidates.length+" captured large trades";
 }
 ctx.restore();
 // Real time-bar delta only. Renko does not allocate inferred volume to synthetic bricks.
 if(chartMode!=="renko"){
 ctx.fillStyle=palette.strip;ctx.fillRect(0,floor,right,bottom-floor);
 for(const b of bars){const x=chart.timeScale().timeToCoordinate(b.time);if(x==null||x<0||x>edge)continue;
  const has=(b.footprint||[]).length>0;
  const d=has?(b.footprint||[]).reduce((s,r)=>s+(Number(r.buy)||0)-(Number(r.sell)||0),0):null;
  const a=Math.min(half,72);
  ctx.fillStyle=d==null?palette.missing:d>=0?palette.stripPos:palette.stripNeg;ctx.fillRect(x-a,floor+2,2*a-2,22);
  if(a>13){ctx.textAlign="center";ctx.fillStyle=d==null?palette.missingText:d>=0?palette.stripPosText:palette.stripNegText;ctx.fillText(d==null?"—":signed(d),x,floor+13,2*a-5);}
 }
 }
 ctx.restore();
 if(chartMode==="footprint"&&half<64)el("instRowInfo").textContent+=" · zoom in for numbers";
 const labelCanvas=el("fullLabelCanvas"),scroll=el("chartScroll");
 if(labelCanvas&&scroll&&scroll.scrollLeft>0){
  const lw=labelCanvas.clientWidth,lh=labelCanvas.clientHeight;
  if(lw&&lh){if(labelCanvas.width!==Math.round(lw*dpr)||labelCanvas.height!==Math.round(lh*dpr)){labelCanvas.width=Math.round(lw*dpr);labelCanvas.height=Math.round(lh*dpr);}
   const lc=labelCanvas.getContext("2d");lc.setTransform(dpr,0,0,dpr,0,0);lc.clearRect(0,0,lw,lh);ASJRLabels.draw(lc,chart,series,latest,referenceLabels,lw,Math.min(floor,lh),Number(el("tf").value)*60);}
 }
}
// VWAP from captured footprint price bins, reset at the displayed exchange session.
// For equities bins may be wider than the exchange tick; not official session VWAP.
const nyDay=new Intl.DateTimeFormat("en-CA",{timeZone:"America/New_York",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",hourCycle:"h23"});
function sessionKey(t,future){
 const parts=Object.fromEntries(nyDay.formatToParts(new Date(t*1000)).map(p=>[p.type,p.value]));
 const d=new Date(Date.UTC(+parts.year,+parts.month-1,+parts.day+(future&&+parts.hour>=18?1:0)));
 return d.toISOString().slice(0,10);
}
function context(s){
 const canvas=el("instContext"),w=canvas.clientWidth,h=canvas.clientHeight,dpr=window.devicePixelRatio||1;
 if(!w||!h)return;
 canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);const c=canvas.getContext("2d");c.scale(dpr,dpr);
 const bars=s.bars||[];let day=null,pv=0,vol=0;const points=[];
 for(const b of bars){const key=sessionKey(b.time,s.volume_unit==="contracts");if(key!==day){day=key;pv=0;vol=0;}
  for(const r of b.footprint||[]){const size=(Number(r.buy)||0)+(Number(r.sell)||0)+(Number(r.unknown)||0);if(size>0&&Number.isFinite(r.cents)){vol+=size;pv+=r.cents/100*size;}}
  points.push({close:b.close,vwap:vol?pv/vol:null,day});
 }
 const p=points.filter(v=>v.day===day).slice(-45);const vals=p.flatMap(r=>[r.close,r.vwap]).filter(Number.isFinite);
 el("instVwap").textContent=vol?"VWAP ~ "+money(pv/vol)+" · captured session only":"No captured footprint volume";
 if(!vals.length)return;const lo=Math.min(...vals),hi=Math.max(...vals),range=Math.max(px(),hi-lo);
 const xy=(i,v)=>[5+i*Math.max(1,w-10)/Math.max(1,p.length-1),h-8-(v-lo)*(h-16)/range];
 for(const [field,color] of [["close",palette.close],["vwap",palette.vwap]]){c.beginPath();c.strokeStyle=color;c.lineWidth=1.4;let open=false;
  p.forEach((r,i)=>{if(!Number.isFinite(r[field])){open=false;return;}const [x,y]=xy(i,r[field]);if(open)c.lineTo(x,y);else{c.moveTo(x,y);open=true;}});c.stroke();}
}
let tapeBusy=false;
function makeRow(body,values,cls=""){const row=document.createElement("tr");row.className=cls;for(const value of values){const cell=document.createElement("td");cell.textContent=value;row.append(cell);}body.append(row);return row;}
async function tape(){
 if(tapeBusy||!latest||ASJRView.switching||document.hidden)return;tapeBusy=true;
 const symbol=latest.symbol;
 try{const response=await fetch("/api/institutional/tape?"+new URLSearchParams({symbol}),{cache:"no-store"});if(!response.ok)throw Error("HTTP "+response.status);
  const s=await response.json();if(latest?.symbol!==symbol||s.symbol!==symbol||s.contract!==latest.contract)return;
  const body=el("instTape");body.replaceChildren();
  for(const r of s.trades){makeRow(body,[new Date(r.ts*1000).toLocaleTimeString("en-GB",{timeZone:"Europe/London",hour12:false}),money(r.price),fmt(r.size),r.side==="buy"?"Buy":r.side==="sell"?"Sell":"?"],r.side);}
  el("instTapeStatus").textContent=s.trades.length?"Last "+s.trades.length+" captured":"No captured tape";
  const q=s.quote,ladder=el("instLadder");ladder.replaceChildren();
  const step=px(),mark=latest.bars.at(-1)?.close,mid=q?(q.bid+q.ask)/2:mark;
  el("instQuoteStatus").textContent=q?(s.quote_fresh?"LIVE L1":"STALE L1 · "+uk(q.ts)):"No quote";
  if(Number.isFinite(mid)){
   const center=Math.round(mid/step),bid=q?Math.round(q.bid/step):null,ask=q?Math.round(q.ask/step):null;
   for(let k=center+12;k>=center-12;k--){const price=k*step,row=makeRow(ladder,[k===bid?fmt(q.bid_size):"",money(price),k===ask?fmt(q.ask_size):""],Math.round(mark/step)===k?"mark":"");
    if(k===bid)row.cells[0].className="bid-live";if(k===ask)row.cells[2].className="ask-live";}
  }
 }catch(e){el("instTapeStatus").textContent="Unavailable";el("instQuoteStatus").textContent="Unavailable";el("instTape").replaceChildren();el("instLadder").replaceChildren();}
 finally{tapeBusy=false;}
}
function paint(s){
 s.chart_tf??=el("tf").value;
 if(latest&&(latest.symbol!==s.symbol||latest.chart_tf!==s.chart_tf))candleHoverTime=null;
 latest=s;updateChartControls(s);
 displayBars=chartMode==="renko"?ASJRChartModes.renko(s.bars,Number(s.chart_tf)*60,renkoBrick,s.volume_unit==="contracts"?.25:.01,Date.now()/1000):s.bars||[];
 displayIndex=new Map(displayBars.map(b=>[b.time,b]));candleIndex=displayIndex;
 if(!candleIndex.has(candleHoverTime))candleHoverTime=null;
 candleReadout();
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
 el("delta").textContent=fmt(v.buy-v.sell);el("delta").dataset.direction=v.buy>v.sell?"up":v.buy<v.sell?"down":"flat";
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
 el("empty").style.display=displayBars.length?"none":"block";el("empty").textContent=chartMode==="renko"?"No completed Renko bricks at this size":s.demo?"Waiting for demo trades…":"Waiting for captured IBKR trades…";
 const key=s.symbol+"/"+el("tf").value+"/"+chartMode+(chartMode==="renko"?"/"+renkoBrick:"");
 series.applyOptions({priceFormat:{type:"price",precision:2,minMove:s.volume_unit==="contracts"?0.25:0.01}});
 series.setData(displayBars.map(({time,open,high,low,close})=>({time,open,high,low,close})));
 
 const historyCount=s.reference_chart_bars||0;
 if(displayBars.length&&(key!==lastKey||(!lastHistoryCount&&historyCount))){
  if(chartMode==="footprint"||fullChart||historyCount){fitView();lastKey=key;}
  else{if(key!==lastKey&&displayBars.length){const n=displayBars.length;chart.timeScale().setVisibleLogicalRange({from:Math.max(-1,n-8),to:n+1});lastKey=key;}}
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
  lines.push(series.createPriceLine({price:p,...style,axisLabelVisible:fullChart,title:fullChart?"":name,...(fullChart?{axisLabelColor:style.color,axisLabelTextColor:contrast(style.color,"#ffffff")>=contrast(style.color,"#111315")?"#ffffff":"#111315"}:{})}));
 }
 // Numeric tags only on native scale; descriptive labels remain in the scroll extension.
 if(fullChart&&Number.isFinite(b?.close))lines.push(series.createPriceLine({price:b.close,color:"#c4c8cc",lineWidth:1,lineStyle:1,axisLabelVisible:true,axisLabelColor:"#c4c8cc",axisLabelTextColor:"#111315",title:""}));
 context(s);
 ASJRVP.update(chart,s,displayBars,chartLevels,chartMode==="renko");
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
   chosen=s.symbol;s.chart_tf=q.get("minutes");ASJRView.remember(chosen);paint(s);
  }
 }catch(e){if(token===generation&&!ASJRView.switching){el("status").textContent="WEB FEED OFFLINE";el("error").textContent=String(e);}}
 finally{busy=false;}
}
el("ticker").onchange=()=>ASJRView.select(el("ticker").value,chosen,()=>{generation++;});
el("tf").onchange=()=>{if(ASJRView.switching)return;candleHoverTime=null;candleReadout();generation++;ASJRView.remember(chosen);refresh();};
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
startView();tape();setInterval(tape,2000);
