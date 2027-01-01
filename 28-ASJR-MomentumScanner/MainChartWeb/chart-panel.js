"use strict";
// Instance-based Institutional V1 renderer. No data fetching or broker ownership.
const ASJRChartPanel=(()=>{
const core=ASJRChartCore, num=Number.isFinite;
const fmt=n=>Number(n).toLocaleString("en-GB",{maximumFractionDigits:0});
const money=core.formatPrice;
const signed=n=>(n>0?"+":"")+fmt(n);
function readoutHoverAllowed(draft,linked,readoutWhileDraft){return !linked&&(!draft||!!readoutWhileDraft);}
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

function validBars(bars){return (bars||[]).filter(b=>[b.time,b.open,b.high,b.low,b.close].every(num));}
// Keep complete chart history; only paint overlay rows near the visible logical range.
function visibleBars(bars,range){
 if(!range||!num(range.from)||!num(range.to)||range.from>range.to)return bars;
 const start=Math.max(0,Math.floor(range.from)-2),end=Math.min(bars.length,Math.ceil(range.to)+3);
 return end<=start?[]:bars.slice(start,end);
}
function sameOHLC(a,b){return !!a&&!!b&&["time","open","high","low","close"].every(k=>a[k]===b[k]);}
function seriesChange(before,after){
 if(!before.length||after.length<before.length)return "reset";
 for(let i=0;i<before.length-1;i++)if(!sameOHLC(before[i],after[i]))return "reset";
 if(before.at(-1).time!==after[before.length-1]?.time)return "reset";
 return after.length===before.length&&sameOHLC(before.at(-1),after.at(-1))?"none":"tail";
}
// Each chart has independent controls; Lines OFF hides all reference annotations.
function referencePresentation(scope,palette,settings={}){
 const daily=settings.showReferenceLines!==false?core.referenceLabels(scope,palette):[];
 const weekly=settings.showWeeklyLines===true?core.weeklyLabels(scope,palette):[];
 const lines=daily.concat(weekly);
 return {lines,labels:settings.labelsVisible===false?[]:lines};
}
function referenceAxisOptions(presentation,palette,overlayLines){
 // With main labels OFF there are no reference price-line objects at all.
 // Main horizontal strokes are entirely separate from these native axis tags.
 const refs=overlayLines?presentation.labels:presentation.lines;
 return refs.map(r=>({price:r.price,color:r.color,lineStyle:r.lineStyle,lineWidth:r.lineWidth,lineVisible:!overlayLines&&!r.dashDot,axisLabelVisible:presentation.labels.includes(r),axisLabelColor:r.color,axisLabelTextColor:core.contrast(r.color,"#ffffff")>=core.contrast(r.color,"#111315")?"#ffffff":"#111315",title:""}));
}
function drawReferenceStrokes(ctx,series,refs,right,floor){
 ctx.save();
 for(const r of refs){
  const y=series.priceToCoordinate(r.price);if(!num(y)||y<0||y>floor)continue;
  ctx.strokeStyle=r.color;ctx.lineWidth=r.lineWidth;ctx.setLineDash(r.dashDot?[12,4,2,4]:r.lineStyle===2?[5,5]:r.lineStyle===1?[2,3]:[]);
  ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(right,y);ctx.stroke();
 }
 ctx.restore();
}
// Price-level delta bars inside footprint candles; no fabricated delta for absent rows.
function footprintDeltaBar(delta,peak,width){
 if(!num(delta)||delta===0||!num(peak)||peak<=0||width<=0)return null;
 return {width:Math.min(width,Math.max(Math.min(3,width),width*Math.abs(delta)/peak)),color:delta>0?"#269b58":"#d64b55"};
}
// Extra profile rendering replaces existing bars only when requested.
function paintAnalysisProfiles(ctx,series,profiles,right,floor,palette,split){
 const width=core.profiles.lane(right);
 ctx.save();ctx.beginPath();ctx.rect(0,0,right,floor);ctx.clip();
 for(const [side,p] of [["left",profiles.prior],["right",profiles.current]]){
  if(!p?.rows?.length)continue;
  const bins=new Map();
  for(const r of p.rows){
   const y=series.priceToCoordinate(r.price);if(!num(y)||y<0||y>floor||!num(r.volume)||r.volume<=0)continue;
   const k=Math.floor(y/5),b=bins.get(k)||{volume:0,buy:0,sell:0,unknown:0};b.volume+=r.volume;for(const n of ["buy","sell","unknown"])b[n]+=num(r[n])&&r[n]>=0?r[n]:0;bins.set(k,b);
  }
  const max=Math.max(1,...[...bins.values()].map(b=>b.volume));
  for(const [k,b] of bins){
   const w=(width-6)*b.volume/max;let x=side==="left"?2:right-2-w;
   ctx.globalAlpha=.82;
   if(split){
    for(const [n,color] of [["sell","#d64b55"],["buy","#269b58"],["unknown",palette.profile]]){
     const part=w*b[n]/b.volume;ctx.fillStyle=color;ctx.fillRect(x,k*5,part,4);x+=part;
    }
   }else{ctx.fillStyle=palette.profile;ctx.fillRect(x,k*5,w,4);}
  }
 }
 ctx.restore();
}
function paintCVD(ctx,chart,s,bars,right,floor,bottom,palette){
 const times=new Set(bars.map(b=>b.time)),pts=core.analysis.cvd(s).filter(p=>times.has(p.time)&&num(p.value)).map(p=>({...p,x:chart.timeScale().timeToCoordinate(p.time)})).filter(p=>num(p.x)&&p.x>=0&&p.x<=right);
 ctx.save();ctx.beginPath();ctx.rect(0,floor,right,bottom-floor);ctx.clip();ctx.fillStyle=palette.strip;ctx.fillRect(0,floor,right,bottom-floor);
 ctx.font="10px system-ui";ctx.textBaseline="top";ctx.textAlign="left";ctx.fillStyle=palette.text;
 ctx.fillText(pts.length?"CVD · loaded captured bins · partial":"CVD · unavailable",4,floor+2);
 if(pts.length){
  const min=Math.min(0,...pts.map(p=>p.value)),max=Math.max(0,...pts.map(p=>p.value)),scale=Math.max(1,max-min);
  const y=v=>bottom-4-(v-min)/scale*(bottom-floor-18);
  ctx.strokeStyle=palette.border;ctx.beginPath();ctx.moveTo(0,y(0));ctx.lineTo(right,y(0));ctx.stroke();
  let prev=null;
  for(const p of pts){
   if(prev&&p.day===prev.day&&!p.break&&p.time-prev.time===Number(s.timeframe)*60){
    ctx.strokeStyle=p.value>=prev.value?"#269b58":"#d64b55";ctx.lineWidth=1.5;ctx.beginPath();ctx.moveTo(prev.x,y(prev.value));ctx.lineTo(p.x,y(p.value));ctx.stroke();
   }else{ctx.fillStyle=palette.text;ctx.fillRect(p.x-1,y(p.value)-1,2,2);}
   prev=p;
  }
  ctx.textAlign="right";ctx.fillStyle=palette.text;ctx.fillText(core.formatNumber(pts.at(-1).value),right-3,floor+2);
 }
 ctx.restore();
}
function create(host,overlay,options={}){
 const L=options.library||globalThis.LightweightCharts;if(!L)throw Error("Existing V1 chart library unavailable");
 let palette=core.paletteFor("dark","monk"),theme="dark",scheme="monk",chartMode=options.mode||"normal",renkoBrick=2,renkoReversal=2,latest=null,displayBars=[],lastOHLC=[],vwapKey="",identity="",refKey="",priceLines=[],markLine=null,frame=0,picked=null,labelsVisible=true,draft=null,transportStale=true,lastSettings={},orderPrices=[];
 const legend={row:"",mode:"",delta:"",bubbles:""};
 const showProfile=options.showProfile!==false,showDeltaStrip=options.showDeltaStrip!==false;
 const chart=L.createChart(host,{autoSize:true,layout:{background:{color:palette.bg},textColor:palette.text},grid:{vertLines:{visible:false},horzLines:{visible:false}},rightPriceScale:{borderColor:palette.border,scaleMargins:{top:.08,bottom:showDeltaStrip ? .18 : .08}},timeScale:{timeVisible:true,secondsVisible:false,barSpacing:chartMode==="footprint"?146:18,borderColor:palette.border,tickMarkFormatter:(t,type)=>{if(!num(t))return null;const source=chartMode==="renko"?displayBars.find(b=>b.time===t)?.sourceTime:t;if(!num(source))return "";const period=latest?.timeframe>=1440?displayBars.find(b=>b.time===t)?.period_key:null;if(period)return period.slice(5);const date=new Date(source*1000);return type<=2?date.toLocaleDateString("en-GB",{timeZone:"Europe/London",day:"2-digit",month:"short"}):date.toLocaleTimeString("en-GB",{timeZone:"Europe/London",hour:"2-digit",minute:"2-digit"});}},localization:{priceFormatter:money,timeFormatter:t=>{const source=chartMode==="renko"?displayBars.find(b=>b.time===t)?.sourceTime:t;const period=latest?.timeframe>=1440?displayBars.find(b=>b.time===t)?.period_key:null;return period|| (num(source)?new Date(source*1000).toLocaleString("en-GB",{timeZone:"Europe/London"}):"—");}}});
 const series=chart.addSeries(L.CandlestickSeries,{upColor:"rgba(0,0,0,0)",downColor:"rgba(0,0,0,0)",wickVisible:false,borderVisible:false,lastValueVisible:false,priceLineVisible:false,autoscaleInfoProvider:original=>{const info=original(),mark=core.mark(latest||{})?.price;if(!info?.priceRange)return info;const prices=[mark,...orderPrices].filter(num);if(!prices.length)return info;return {...info,priceRange:{minValue:Math.min(info.priceRange.minValue,...prices),maxValue:Math.max(info.priceRange.maxValue,...prices)}};}});
 const vw=options.vwap?chart.addSeries(L.LineSeries,{color:palette.vwap,lineWidth:2,priceLineVisible:false,lastValueVisible:false}):null;
 const bandKeys=["upper1","lower1","upper2","lower2"],bands=vw?bandKeys.map((k,i)=>chart.addSeries(L.LineSeries,{color:palette.vwap,lineWidth:1,lineStyle:i<2?2:1,priceLineVisible:false,lastValueVisible:false,visible:false})):[];let bandDataKey="";
 const candleColors=up=>{const fill=up?palette.up:palette.down;return {fill,outline:theme==="light"&&fill==="#f2f4f5"?"#59666f":theme==="light"&&fill==="#e8c64d"?"#94721b":fill};};
 function schedule(){if(!frame&&!document.hidden&&host.clientWidth>0&&host.clientHeight>0)frame=requestAnimationFrame(()=>{frame=0;draw();});}
 let analysisMargin=null;
 function setAnalysis(settings){lastSettings={...lastSettings,analysis:settings};const margin=latest?.timeframe>=1440||latest?.data_mode==="candles" ? .08 : options.cvdPanel&&settings.cvd&&chartMode!=="renko" ? .30 : showDeltaStrip ? .18 : .08;if(margin!==analysisMargin){chart.priceScale("right").applyOptions({scaleMargins:{top:.08,bottom:margin}});analysisMargin=margin;}schedule();}
 function setReferenceVisibility(settings){
  lastSettings={...lastSettings,...settings};labelsVisible=lastSettings.labelsVisible!==false;
  if((lastSettings.showReferenceLines===false&&!lastSettings.showWeeklyLines)||(options.overlayReferenceLines&&!labelsVisible)){
   for(const l of priceLines)series.removePriceLine(l);priceLines=[];refKey="";
  }
  schedule();
 }
 function fit(){if(latest?.scanner_workspace)chart.priceScale("right").applyOptions({autoScale:true});if(!displayBars.length)return;const w=host.clientWidth-chart.priceScale("right").width(),spacing=chartMode==="footprint"?150:chartMode==="balloon"?64:18,pad=1.4;if(w<=0)return;chart.timeScale().applyOptions({rightOffset:pad,barSpacing:spacing});chart.timeScale().setVisibleLogicalRange({from:displayBars.length-1+pad-Math.max(1,w/spacing),to:displayBars.length-1+pad});}
 function select(t){picked=num(t)&&displayBars.some(b=>b.time===t)?t:null;options.onSelect?.(picked);schedule();}
 let linked=false;
 function linkCrosshair(t,p){linked=true;try{if(chartMode==='renko'||latest?.timeframe>=1440||!num(t)||!num(p)){chart.clearCrosshairPosition();return;}const step=(latest?.timeframe||5)*60,bucket=Math.floor(t/step)*step;if(displayBars.some(b=>b.time===bucket))chart.setCrosshairPosition(p,bucket,series);else chart.clearCrosshairPosition();}finally{linked=false;}}
 // Scanner workspace orders are an overlay, not a reason to freeze the candle readout.
 chart.subscribeCrosshairMove(p=>{if(!linked){if(readoutHoverAllowed(draft,linked,options.readoutWhileDraft))select(p.point?p.time:null);if(!draft)options.onCrosshair?.(p.point&&chartMode!=='renko'&&latest?.timeframe<1440?p.time:null,p.point?series.coordinateToPrice(p.point.y):null);}});
 chart.subscribeClick(p=>{if(!draft)select(p.time);});
 chart.timeScale().subscribeVisibleLogicalRangeChange(schedule);
 // Only an actual navigation gesture may request older data, never an initial fit or resize.
 function olderGesture(){requestAnimationFrame(()=>{const range=chart.timeScale().getVisibleLogicalRange();if(chartMode!=="renko"&&range&&range.from<=12&&displayBars.length)options.onOlder?.();});}
 host.addEventListener("pointerup",olderGesture);
 host.addEventListener("wheel",olderGesture,{passive:true});
 const ro=new ResizeObserver(schedule);ro.observe(host);
 function setMode(mode,brick,reversal=2){if(!core.modes.modes.includes(mode))return;chartMode=mode;renkoBrick=brick||2;renkoReversal=core.modes.reversalBoxes(reversal);identity="";setAnalysis(lastSettings.analysis||{});if(latest)update(latest,lastSettings);}
 function setPalette(t,s){if(theme===t&&scheme===s)return;theme=t;scheme=s;palette=core.paletteFor(t,s);refKey="";chart.applyOptions({layout:{background:{color:palette.bg},textColor:palette.text},rightPriceScale:{borderColor:palette.border},timeScale:{borderColor:palette.border}});vw?.applyOptions({color:palette.vwap});for(const band of bands)band.applyOptions({color:palette.vwap});if(latest)update(latest,lastSettings);}
 function clear(){if(latest?.scanner_workspace)chart.priceScale("right").applyOptions({autoScale:true});latest=null;displayBars=[];lastOHLC=[];identity="";refKey="";vwapKey="";picked=null;draft=null;orderPrices=[];for(const l of priceLines)series.removePriceLine(l);priceLines=[];if(markLine)series.removePriceLine(markLine);markLine=null;series.setData([]);vw?.setData([]);for(const band of bands)band.setData([]);bandDataKey='';schedule();}
 function setTransportStale(value){
  const next=!!value;if(transportStale===next)return;
  transportStale=next;lastSettings={...lastSettings,stale:next};
  if(markLine)markLine.applyOptions({title:next||!core.mark(latest||{})?.fresh?"STALE":""});
  schedule();
 }
 function update(s,settings={}){
  const previous=latest,hadBars=displayBars.length>0;latest=s;lastSettings=settings;if((previous?.timeframe>=1440)!==(s.timeframe>=1440)||previous?.data_mode!==s.data_mode)setAnalysis(settings.analysis||{});transportStale=!!settings.stale;draft=settings.draft||null;labelsVisible=settings.labelsVisible!==false;
  const key=[s.symbol,s.contract,s.day,s.timeframe,chartMode,renkoBrick,renkoReversal].join("/"),changed=key!==identity;
  if(previous?.bars!==s.bars||changed||(chartMode==='renko'&&previous!==s)){
   const previousBars=displayBars,previousRange=chart.timeScale().getVisibleLogicalRange();
   const real=validBars(s.bars);displayBars=chartMode==="renko"?core.modes.renko(real,s.timeframe*60,renkoBrick,s.volume_unit==="contracts"?.25:.01,Date.now()/1000,renkoReversal):real;
   const data=displayBars.map(({time,open,high,low,close})=>({time,open,high,low,close}));
   if(changed){identity=key;picked=null;series.applyOptions({priceFormat:{type:"custom",formatter:money,minMove:s.volume_unit==="contracts"?.25:.01}});}
   const change=changed?"reset":seriesChange(lastOHLC,data);
   if(change==="reset")series.setData(data);else if(change==="tail")for(let i=lastOHLC.length-1;i<data.length;i++)series.update(data[i]);
   lastOHLC=data;
   // A larger history window prepends bars; preserve the operator's current viewport.
   if(!changed&&chartMode!=="renko"&&previousRange&&previousBars.length&&displayBars[0]?.time<previousBars[0].time){
    const oldIndex=displayBars.findIndex(b=>b.time===previousBars[0].time);
    if(oldIndex>=0)chart.timeScale().setVisibleLogicalRange({from:previousRange.from+oldIndex,to:previousRange.to+oldIndex});
   }
  }
  if(vw){
   const v=chartMode==="renko"?[]:(settings.vwap||core.capturedVWAP(s)).filter(b=>num(b.vwap)).map(b=>({time:b.time,value:b.vwap}));const k=JSON.stringify(v);if(vwapKey!==k){vw.setData(v);vwapKey=k;}
   const show=settings.vwapBands===true&&chartMode!=="renko";
   const points=show?(settings.vwap||core.capturedVWAP(s)):[];
   const key=show?JSON.stringify(points.map(p=>[p.time,...bandKeys.map(k=>p[k])])):"";
   if(key!==bandDataKey){for(let i=0;i<bands.length;i++)bands[i].setData(points.filter(p=>num(p[bandKeys[i]])).map(p=>({time:p.time,value:p[bandKeys[i]]})));bandDataKey=key;}
   for(const band of bands)band.applyOptions({visible:show});
  }
  // Reference lines are scoped on draw to the visible trading date, not the packet's latest date.
  updateMark(s);
  if(changed||(s.scanner_workspace&&!hadBars&&displayBars.length))fit();schedule();
 }
 function updateMark(s){const m=core.mark(s);if(m){const color=palette.close,opts={price:m.price,color,lineStyle:1,lineWidth:1,lineVisible:!s.scanner_workspace,axisLabelVisible:true,axisLabelColor:color,axisLabelTextColor:core.contrast(color,"#ffffff")>=core.contrast(color,"#111315")?"#ffffff":"#111315",title:s.scanner_workspace?m.label:transportStale||!m.fresh?"STALE":""};if(markLine)markLine.applyOptions(opts);else markLine=series.createPriceLine(opts);}else if(markLine){series.removePriceLine(markLine);markLine=null;}}
 function setScannerMark(price){if(!latest?.scanner_workspace)return;latest={...latest,scanner_mark:price};transportStale=!num(price);updateMark(latest);schedule();}
 function draw(){
  if(document.hidden)return;const w=host.clientWidth,h=host.clientHeight,dpr=Math.min(2,globalThis.devicePixelRatio||1);if(!w||!h)return;
  if(overlay.width!==Math.round(w*dpr)||overlay.height!==Math.round(h*dpr)){overlay.width=Math.round(w*dpr);overlay.height=Math.round(h*dpr);}
  const ctx=overlay.getContext("2d");ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);if(!latest)return;
  const a=latest.timeframe>=1440||latest.data_mode==="candles"?{}:lastSettings.analysis||{},cvdVisible=options.cvdPanel&&a.cvd===true&&chartMode!=="renko";
  const right=w-chart.priceScale("right").width(),bottom=h-chart.timeScale().height(),floor=bottom-(cvdVisible?Math.min(64,Math.max(34,Math.floor(bottom*.25))):chartMode!=="renko"&&showDeltaStrip&&latest.timeframe<1440&&latest.data_mode!=="candles"?28:0);if(right<60||floor<40)return;
  ctx.save();ctx.globalAlpha=.09;ctx.fillStyle=palette.text;ctx.textAlign="center";ctx.font="600 28px system-ui";ctx.fillText((latest.contract||latest.symbol)+" · "+(latest.timeframe===1440?"1D":latest.timeframe===10080?"1W":latest.timeframe===240?"4H":latest.timeframe+"m"),right/2,floor/2,right*.78);ctx.restore();
  legend.row=legend.mode=legend.delta=legend.bubbles="";
  const range=chart.timeScale().getVisibleLogicalRange();
  const ix=range?Math.max(0,Math.min(displayBars.length-1,Math.floor(range.to))):displayBars.length-1;
  const atRight=ix>=displayBars.length-1;
  const viewBar=displayBars[ix],scope=core.sessionScope(latest,atRight?null:(viewBar?.period_day??viewBar?.sourceTime??viewBar?.time));
  const historical=scope.reference_target_day!==latest.reference_target_day;
  const presentation=referencePresentation(scope,palette,lastSettings);
  const extra=options.overlayReferenceLines&&(a.tickVP||a.splitVP||a.nodes)&&scope.reference_target_day?core.analysis.profiles(latest,scope.reference_target_day):null;
  const extras=[];
  if(extra&&a.tickVP){
   for(const [name,p] of [["D0",extra.current],["D-1",extra.prior]])if(p?.levels)for(const k of ["poc","vah","val"])extras.push({price:p.levels[k],name:name+" "+k.toUpperCase()+" T*",color:k==="poc"?palette.poc:palette.va,lineWidth:1,lineStyle:1});
  }
  if(extra&&a.nodes){
   const rows=extra.current?.rows||[];
   const nodes=core.vp.nodes(rows,Number(latest.bin_cents)).sort((x,y)=>Math.abs(y.ratio-1)-Math.abs(x.ratio-1)).slice(0,6);
   for(const n of nodes)extras.push({price:n.price,name:n.kind+" T*",color:n.kind==="HVN"?"#269b58":"#748dd2",lineWidth:1,lineStyle:2});
  }
  // Respect chart Lines/Labels master controls for extra horizontal levels.
  if(lastSettings.showReferenceLines!==false&&extras.length){presentation.lines=presentation.lines.concat(extras);if(lastSettings.labelsVisible!==false)presentation.labels=presentation.labels.concat(extras);}
  const allRefs=presentation.lines;
  const axisOptions=referenceAxisOptions(presentation,palette,options.overlayReferenceLines===true),rk=JSON.stringify(axisOptions);
  if(rk!==refKey){for(const l of priceLines)series.removePriceLine(l);priceLines=axisOptions.map(r=>series.createPriceLine(r));refKey=rk;}
  if(latest.session_levels)legend.mode="Levels "+scope.reference_target_day+(historical?" · historical session summary (not replay)":" · live session")+(scope.session_summary?"":" · unavailable")+(scope.reference_provisional?.length?" · * provisional":"");
  if(lastSettings.showWeeklyLines)legend.mode+=" · Weekly "+(core.weeklyLabels(scope,palette).length?"OHLCV ~ / * provisional":"unavailable")+" · historical week summary, not replay";
  if(latest.timeframe>=1440)legend.mode+=" · cached OHLCV; current/extended coverage may be partial; no period footprint";
  if(latest.data_mode==="candles")legend.mode+=" · Candle only · estimated VP/VWAP · no tick tools";
 const bars=visibleBars(displayBars,chart.timeScale().getVisibleLogicalRange()),mark=displayBars.at(-1)?.close,base=Number(latest.bin_cents)||Math.round((latest.volume_unit==='contracts'?25:1));
 if(!Number.isFinite(mark)||base<=0){if(chartMode==="renko"){legend.row="Renko · "+money(renkoBrick)+" points · no completed bricks";legend.mode=[legend.mode,"Completed source closes only"].filter(Boolean).join(" · ");legend.delta=showDeltaStrip?"No per-brick delta":"";}return;}
 const y0=series.priceToCoordinate(mark),y1=series.priceToCoordinate(mark+base/100);
 const pix=y0==null||y1==null?0:Math.abs(y1-y0);
 if(!pix)return;
 const group=Math.max(1,Math.ceil(13/pix)),step=base*group;
 const rowH=Math.min(18,Math.max(12,pix*group*.9));
 // Profiles are background bars, never a reserved candle exclusion lane.
 const edge=right;
 const spacing=chart.timeScale().options().barSpacing;
 const half=Math.min(73,Math.max(0,spacing/2-2));
 legend.row=chartMode==="footprint"?"Sell | OHLC | Buy | Δ · row $"+(step/100).toFixed(2)+(group>1?" (grouped)":"")+" · inferred":chartMode==="renko"?"Renko · "+money(renkoBrick)+" points · completed "+latest.timeframe+"m closes":chartMode==="balloon"?"Balloon · captured large trades":chartMode==="line"?"Line · real bar closes":"Normal · real OHLC candles";
 legend.mode=[legend.mode,chartMode==="footprint"?"Grey dot = unknown side · outline = bar POC":chartMode==="renko"?"Synthetic bricks · "+renkoReversal+"-brick reversal · real market levels":chartMode==="balloon"?"Circle size = trade size · colour = inferred side":"Gold dot = restored historical OHLC"].filter(Boolean).join(" · ");
 legend.delta=!showDeltaStrip||latest.timeframe>=1440||latest.data_mode==="candles"?"":chartMode==="renko"?"No per-brick delta · actual market price shown":"Bottom: captured bar delta";
 ctx.save();ctx.beginPath();ctx.rect(0,0,right,bottom);ctx.clip();
 if(showProfile&&latest.timeframe<1440){
  if(extra&&(a.tickVP||a.splitVP))paintAnalysisProfiles(ctx,series,extra,right,floor,palette,!!a.splitVP);
  else if(!historical||latest.scanner_workspace)core.profiles.profiles(ctx,series,latest,right,floor,palette);
 }
 if(extra&&(a.tickVP||a.splitVP||a.nodes))legend.mode+=" · T* captured bins, partial"+(a.tickVP||a.splitVP?" · D-1 "+(extra.prior?.rows?.length?"loaded history":"tick bins unavailable"):"");
 if(options.overlayReferenceLines&&a.imbalance&&chartMode==="footprint")legend.mode+=" · stacked 3:1";
 if(options.overlayReferenceLines&&a.candidates&&chartMode!=="renko")legend.mode+=" · Abs?/Exh? candidates";
 ctx.font="10px ui-monospace,Consolas,monospace";ctx.textBaseline="middle";
 const short=fmt; // Full grouped values, no K abbreviation.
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
  const analytical=options.overlayReferenceLines&&chartMode!=="renko"&&(a.imbalance||a.candidates)?core.analysis.features(b,base,latest.volume_unit==="contracts"?10:100,b.time+Number(latest.timeframe)*60<=Date.now()/1000):null;
  const groupedStack=a.imbalance&&analytical?.stack.size?new Map():null;
  if(groupedStack)for(const [c,side] of analytical.stack)groupedStack.set(Math.floor(c/step)*step,side);
  if(chartMode==="footprint"&&half>=64&&x-half>=0&&x+half<=edge){
   const rows=groupRows(b.footprint,step,base),peak=rows.reduce((m,r)=>Math.max(m,r.volume),0),maxD=rows.reduce((m,r)=>Math.max(m,Math.abs(r.delta)),1);
   for(const r of rows){
    const y=series.priceToCoordinate(r.price);if(y==null||y<rowH/2||y>floor-rowH/2)continue;
    const left=x-half+2,sellX=x-5,buyX=x+5,deltaX=x+half-25,barX=deltaX-24,barWidth=22;
    ctx.fillStyle=r.sell>r.buy?palette.sellCell:palette.neutral;ctx.fillRect(left,y-rowH/2,sellX-left-1,rowH);
    ctx.fillStyle=r.buy>r.sell?palette.buyCell:palette.neutral;ctx.fillRect(buyX,y-rowH/2,barX-buyX,rowH);
    // Dedicated track with an opaque, proportional red/green bar beside the signed delta.
    ctx.fillStyle=palette.neutral;ctx.fillRect(barX,y-rowH/2+1,barWidth,rowH-2);
    const deltaBar=footprintDeltaBar(r.delta,maxD,barWidth);
    if(deltaBar){ctx.fillStyle=deltaBar.color;ctx.fillRect(barX,y-rowH/2+2,deltaBar.width,rowH-4);}
    ctx.textAlign="right";ctx.fillStyle=palette.sellText;ctx.fillText(short(r.sell),sellX-2,y,sellX-left-2);
    ctx.textAlign="left";ctx.fillStyle=palette.buyText;ctx.fillText(short(r.buy),buyX+1,y,barX-buyX-2);
    ctx.textAlign="right";ctx.fillStyle=r.delta>=0?palette.pos:palette.neg;ctx.fillText(signed(r.delta),x+half-1,y,Math.max(12,x+half-deltaX));
    if(r.unknown){ctx.fillStyle=palette.unknown;ctx.beginPath();ctx.arc(x+3,y,1.8,0,Math.PI*2);ctx.fill();}
    if(peak>0&&r.volume===peak){ctx.strokeStyle=palette.outline;ctx.strokeRect(left,y-rowH/2,x+half-left,rowH);}
    const stacked=groupedStack?.get(Math.floor(Math.round(r.price*100)/step)*step);
    if(stacked){ctx.fillStyle=stacked==="buy"?"#269b58":"#d64b55";ctx.fillRect(stacked==="buy"?x+half-3:left,y-rowH/2,3,rowH);}
   }
  }
  if(a.candidates&&analytical?.candidate.length&&half>=12){
   ctx.save();ctx.font="10px system-ui";ctx.textAlign="center";ctx.textBaseline="bottom";
   for(const label of analytical.candidate){const low=label.endsWith("low"),y=low?yl+12:yh-3;ctx.fillStyle=low?"#269b58":"#d64b55";ctx.fillText(label,x,Math.max(12,Math.min(floor-2,y)),Math.max(24,half*2));}ctx.restore();
  }
  if(!latest.scanner_workspace&&(b.source==="historical"||b.source==="mixed")){ctx.fillStyle=palette.historic;ctx.beginPath();ctx.arc(x,yh-5,2,0,Math.PI*2);ctx.fill();}
 }
 if(chartMode==="balloon"){
  const tf=Number(latest.timeframe)*60,candidates=[];
  for(const b of latest.bubbles||[]){
   const x=chart.timeScale().timeToCoordinate(Math.floor(b.time/tf)*tf),y=series.priceToCoordinate(b.price),size=Number(b.size);
   if(x==null||y==null||!Number.isFinite(size)||size<=0||(a.largeTrades&&size<(Number(a.minTrade)||Number(latest.big_trade_min)||1))||x<0||x>edge||y<0||y>floor)continue;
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
  legend.bubbles="Visible "+fmt(placed.length)+" / "+fmt(candidates.length)+" captured large trades";
 }
 ctx.restore();
 // Real time-bar delta only on the main chart. Renko does not allocate inferred volume to synthetic bricks.
 if(showDeltaStrip&&chartMode!=="renko"&&latest.timeframe<1440&&latest.data_mode!=="candles"){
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
 if(cvdVisible)paintCVD(ctx,chart,latest,bars,right,floor,bottom,palette);
 if(chartMode==="footprint"&&half<64)legend.row+=" · zoom in for numbers";

  // Main chart lines are explicitly painted above custom footprint/profile graphics.
  // Axis tags remain native and independently toggleable; no duplicate native strokes.
  drawReferenceStrokes(ctx,series,options.overlayReferenceLines?allRefs:allRefs.filter(r=>r.dashDot),right,floor);
  // Native price tag plus an explicit full-width market-price line above custom graphics.
  const market=core.mark(latest),marketY=market?series.priceToCoordinate(market.price):null;
  if(num(marketY)&&marketY>=0&&marketY<=floor){ctx.save();ctx.strokeStyle=palette.close;ctx.lineWidth=1;ctx.setLineDash([2,3]);ctx.beginPath();ctx.moveTo(0,marketY);ctx.lineTo(right,marketY);ctx.stroke();ctx.restore();}
  const refs=presentation.labels;
  const fresh=core.mark(latest)?.fresh&&!transportStale;core.labels.draw(ctx,chart,series,fresh?latest:{...latest,status:"ERROR"},refs,right,Math.min(floor,bottom),latest.timeframe*60);
  // Reflect the renderer's last completed reference paint for acceptance diagnostics.
  overlay.dataset.referenceLines=String(allRefs.length);
  overlay.dataset.referenceLabels=String(refs.length);
  overlay.dataset.referenceAxisTags=String(axisOptions.filter(r=>r.axisLabelVisible).length);

  options.onDraw?.({legend,scale:{y:p=>series.priceToCoordinate(p),price:y=>series.coordinateToPrice(y),floor,axis:right},bars:displayBars,picked,visible:bars,spacing,x:t=>chart.timeScale().timeToCoordinate(t)});
 }
 return {timeAtX:x=>chart.timeScale().coordinateToTime(x),update,clear,fit,setScannerMark,setTransportStale,setDraft(value,prices=[]){draft=value;orderPrices=prices.filter(num);lastSettings={...lastSettings,draft:value};},setMode,setPalette,select,schedule,linkCrosshair,setReferenceVisibility,setAnalysis,get bars(){return displayBars;},get mode(){return chartMode;},destroy(){ro.disconnect();host.removeEventListener('pointerup',olderGesture);host.removeEventListener('wheel',olderGesture);if(frame)cancelAnimationFrame(frame);chart.remove();}};
}
return {create,seriesChange,validBars,visibleBars,referencePresentation,referenceAxisOptions,drawReferenceStrokes,footprintDeltaBar,readoutHoverAllowed};
})();
if(typeof module!=="undefined")module.exports=ASJRChartPanel;

