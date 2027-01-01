"use strict";
// Local WinForms adapter only. No broker requests, network or synthetic tick candles.
const bridge=window.chrome?.webview;
const send=m=>bridge?.postMessage(m);
let snapshot=null,quote=null,draft=[],rendered=-1,liveRows=[],tradeStatus="Trade ticks not subscribed",tradePrints=[],tradeGeneration=null;
const timeframes=[1,5,15,30,60,240,1440];
let prefs={theme:"dark",scheme:"purple-green",studies:[],timeframes:{},bigTrades:{},mode:"normal",brick:.5,reversal:2,vol:true,delta:true,volHeight:100,deltaHeight:90};
try{prefs={...prefs,...JSON.parse(localStorage.getItem("asjr-mainchart-panels")||"{}")};}catch{}
if(!["dark","light"].includes(prefs.theme))prefs.theme="dark";
const schemes=["monk","green-red","white-blue","purple-green","grey-white","teal-red","orange-blue"];
if(!schemes.includes(prefs.scheme))prefs.scheme="purple-green";
const palette=()=>ASJRChartCore.paletteFor(prefs.theme,prefs.scheme);
function applyAppearance(){const p=palette();document.body.dataset.theme=prefs.theme;for(const [k,v] of Object.entries({bg:p.bg,text:p.text,border:p.border,surface:p.strip,accent:p.pos}))document.body.style.setProperty("--chart-"+k,v);for(const pane of panels){pane.chart.setPalette(prefs.theme,prefs.scheme);pane.chart.schedule();}}
const benchmarkCache=new Map(),benchmarkRequested=new Map();
function benchmarkRows(p){const rows={};if(p.chart.mode==="renko")return rows;for(const a of ASJRIndicatorUI.studyList().filter(a=>a.enabled&&a.type==="rs")){const frame=Number(p.frame.value),rth=p.flags.rth.checked,k=[a.benchmark,frame,rth].join("|");rows[a.benchmark]=benchmarkCache.get(k)||[];if(Date.now()-(benchmarkRequested.get(k)||0)>10000){benchmarkRequested.set(k,Date.now());send({type:"benchmarkRequest",token:snapshot.token,symbol:a.benchmark,frame,rth});}}return rows;}
function savePrefs(){try{localStorage.setItem("asjr-mainchart-panels",JSON.stringify(prefs));}catch{}}
const status=document.querySelector("#status");
const panels=[];
window.addEventListener("error",e=>send({type:"error",message:String(e.message)}));
function control(tag,text,cls){const e=document.createElement(tag);if(text)e.textContent=text;if(cls)e.className=cls;return e;}
function bigTradePrefs(){
 const key=snapshot?.symbol;
 const saved=key&&prefs.bigTrades?.[key]||{};
 return {shape:["circle","diamond","rectangle"].includes(saved.shape)?saved.shape:"diamond",enabled:saved.enabled!==false,min:Math.max(1,Math.min(100000000,Number(saved.min)||1000)),radius:Math.max(4,Math.min(24,Number(saved.radius)||12))};
}
function drawBigTrades(p,visible,x,scale){
 const canvas=p.bigTradeCanvas,w=canvas.clientWidth,h=canvas.clientHeight,dpr=Math.min(2,window.devicePixelRatio||1);
 if(!w||!h)return;if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);}
 const ctx=canvas.getContext("2d");ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);p.bigTradeHits=[];
 const s=bigTradePrefs();if(!s.enabled||prefs.mode!=="normal"){canvas.dataset.markers="0";p.bigTradeTip.hidden=true;return;}
 const times=new Set(visible.map(b=>b.time)),candidates=[];
 for(const t of p.largeTrades||[]){if(!times.has(t.bucket))continue;const cx=x(t.bucket),cy=scale.y(t.price);if(!Number.isFinite(cx)||!Number.isFinite(cy)||cx<0||cx>scale.axis||cy<0||cy>scale.floor)continue;candidates.push({...t,x:cx,y:cy,r:ASJRLiveChart.tradeRadius(t.size,s.min,s.radius)});}
 candidates.sort((a,b)=>b.size-a.size||b.seq-a.seq);
 // Keep the largest print when markers visually overlap; do not combine trade sizes.
 for(const t of candidates){if(p.bigTradeHits.length>=250)break;if(p.bigTradeHits.some(q=>Math.abs(q.x-t.x)+Math.abs(q.y-t.y)<q.r+t.r))continue;p.bigTradeHits.push(t);}
 ctx.save();ctx.beginPath();ctx.rect(0,0,scale.axis,scale.floor);ctx.clip();
 for(const t of [...p.bigTradeHits].reverse()){
  const pal=palette(),color=t.side===1?pal.posBar:t.side===-1?pal.negBar:pal.unknown;
  ctx.beginPath();if(s.shape==="circle")ctx.arc(t.x,t.y,t.r,0,2*Math.PI);else if(s.shape==="rectangle")ctx.rect(t.x-t.r,t.y-t.r*.28,t.r*2,t.r*.56);else{ctx.moveTo(t.x,t.y-t.r);ctx.lineTo(t.x+t.r,t.y);ctx.lineTo(t.x,t.y+t.r);ctx.lineTo(t.x-t.r,t.y);ctx.closePath();}
  ctx.fillStyle=color;ctx.globalAlpha=.55;ctx.fill();ctx.globalAlpha=1;ctx.strokeStyle=color;ctx.lineWidth=1.5;ctx.stroke();
 }
 ctx.restore();canvas.dataset.markers=String(p.bigTradeHits.length);
}

// Common right-click chart settings surface. Add future chart options here.
let activeChartSettings=null;
function closeChartSettings(){if(activeChartSettings){activeChartSettings.remove();activeChartSettings=null;}}
document.addEventListener("pointerdown",e=>{if(activeChartSettings&&!activeChartSettings.contains(e.target))closeChartSettings();},true);
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&activeChartSettings){e.preventDefault();closeChartSettings();}});
window.addEventListener("resize",closeChartSettings);
function openChartSettings(p,x,y){
 closeChartSettings();
 const form=control("form","","chart-settings");form.setAttribute("role","dialog");form.setAttribute("aria-label","Chart settings");
 const row=(name,field)=>{const label=control("label");label.append(control("span",name),field);return label;};
 const frame=p.frame.cloneNode(true);frame.value=p.frame.value;frame.name="timeframe";
 form.append(control("h3","Chart settings"),row("Timeframe",frame));
 let mode,brick,reversal,renko,theme,scheme;
 const position=()=>{form.style.left=Math.max(6,Math.min(x,window.innerWidth-form.offsetWidth-6))+"px";form.style.top=Math.max(6,Math.min(y,window.innerHeight-form.offsetHeight-6))+"px";};
 if(p.main){
  mode=p.mode.cloneNode(true);mode.value=p.mode.value;mode.name="chartType";form.append(row("Chart type",mode));
  renko=control("div","","renko-settings");
  brick=control("input");brick.type="number";brick.name="brickSize";brick.min=".01";brick.max="10000";brick.step=".01";brick.required=true;brick.value=p.brick.value;
  reversal=control("select");reversal.name="reversalBoxes";
  for(let n=1;n<=5;n++){const option=control("option",String(n));option.value=n;reversal.append(option);}
  reversal.value=ASJRChartCore.modes.reversalBoxes(prefs.reversal);
  const info=control("small",""),refresh=()=>{renko.hidden=mode.value!=="renko";brick.disabled=reversal.disabled=renko.hidden;const move=Number(brick.value)*Number(reversal.value);info.textContent=Number.isFinite(move)&&move>0?"Reversal move: "+Number(move.toFixed(2))+" price points · completed source closes only":"Completed source closes only";position();};
  const reset=control("button","Reset Renko defaults","settings-reset");reset.type="button";reset.onclick=()=>{brick.value=".5";reversal.value="2";refresh();};
  renko.append(control("strong","Renko"),row("Brick size (price)",brick),row("Reversal (bricks)",reversal),info,reset);form.append(renko);
  mode.onchange=brick.oninput=reversal.onchange=refresh;renko.hidden=mode.value!=="renko";brick.disabled=reversal.disabled=renko.hidden;info.textContent="Reversal move: "+Number((Number(brick.value)*Number(reversal.value)).toFixed(2))+" price points · completed source closes only";
  const choose=(name,options,value)=>{const el=control("select");el.name=name;for(const [v,label] of options){const o=control("option",label);o.value=v;el.append(o);}el.value=value;return el;};
  theme=choose("chartTheme",[["dark","Dark"],["light","Light"]],prefs.theme);
  scheme=choose("candleScheme",schemes.map((v,i)=>[v,["Monk · gold/red","Green/red","White/blue","Green/purple","Grey/white","Teal/red","Orange/blue"][i]]),prefs.scheme);
  const indicator=control("button","Indicators…");indicator.type="button";indicator.onclick=()=>ASJRIndicatorUI.open(p,x,y);
  form.append(control("strong","Appearance"),row("Background",theme),row("Candle colours",scheme),indicator);
 }
 const actions=control("div","","settings-actions"),cancel=control("button","Cancel"),apply=control("button","Apply");cancel.type="button";cancel.onclick=closeChartSettings;apply.type="submit";actions.append(cancel,apply);form.append(actions);
 form.onsubmit=e=>{e.preventDefault();if(!form.reportValidity())return;const tf=Number(frame.value);if(timeframes.includes(tf))p.frame.value=String(tf);
  if(p.main){prefs.theme=theme.value;prefs.scheme=scheme.value;applyAppearance();p.mode.value=mode.value;if(mode.value==="renko"){p.brick.value=brick.value;prefs.reversal=ASJRChartCore.modes.reversalBoxes(reversal.value);}prefs.timeframes={...prefs.timeframes,[p.root.id]:tf};p.applyMode();}
  else p.frame.onchange();
  closeChartSettings();
 };
 document.body.append(form);activeChartSettings=form;position();frame.focus({preventScroll:true});
}
function make(id,tf,main){
 const root=document.getElementById(id),bar=control("div","","bar"),name=control("strong",main?"Main":"Context");
 const frame=control("select");for(const n of timeframes){const o=control("option",n===1440?"1D":n===240?"4H":n===60?"1H":n+"m");o.value=n;frame.append(o);}const savedFrame=prefs.timeframes?.[id];frame.value=timeframes.includes(savedFrame)?savedFrame:tf;
 const flags={};const flag=(key,label,on)=>{const l=control("label"),i=document.createElement("input");i.type="checkbox";i.checked=on;i.addEventListener("change",()=>paint(p));l.append(i,label);flags[key]=i;return l;};
 const levels=flag("levels","Levels",main),labels=flag("labels","Labels",main),vwap=flag("vwap","VWAP",main),profiles=flag("profiles","VP",main),rth=flag("rth","RTH",false);
 const fit=control("button","Latest");
 const mode=control("select");for(const [key,label,disabled] of [["normal","Candle",false],["line","Line",false],["renko","Renko",false],["footprint","Footprint (unavailable)",true],["balloon","Balloon (unavailable)",true]]){const o=control("option",label);o.value=key;o.disabled=disabled;mode.append(o);}mode.value=["normal","line","renko"].includes(prefs.mode)?prefs.mode:"normal";
 const brick=control("input");brick.type="number";brick.min=".01";brick.max="10000";brick.step=".01";brick.value=Number(prefs.brick)||.5;brick.className="brick";brick.title="Renko brick size";brick.hidden=mode.value!=="renko";
 function volumeFlag(key,label){const l=control("label"),i=control("input");i.type="checkbox";i.checked=!!prefs[key];l.append(i,label);i.onchange=()=>{prefs[key]=i.checked;savePrefs();applyPanels(p);};return l;}
 const volFlag=volumeFlag("vol","Vol"),deltaFlag=volumeFlag("delta","Δ Vol");fit.onclick=()=>p.chart.fit();
 bar.append(name,frame,levels,labels,vwap);if(main)bar.append(profiles,rth,mode,brick,volFlag,deltaFlag);bar.append(fit);
 const read=control("div","","readout"),plot=control("div","","plot"),host=control("div","","host"),overlay=control("canvas","","overlay"),orders=control("div","","orders");plot.append(host,overlay,orders);root.append(bar,read,plot);
 // Stable labelled groups keep the readout legible without rewriting its layout on every tick.
 const readTime=control("span","—","readout-time"),readOhlc=control("div","","readout-group"),readFlow=control("div","","readout-group readout-flow");
 const readFields={};
 function readField(parent,key,label){const item=control("span","","readout-field"),value=control("b","—","readout-value");item.append(control("span",label+" -","readout-label"),value);parent.append(item);readFields[key]=value;}
 for(const [key,label] of [["open","O"],["high","H"],["low","L"],["close","C"]])readField(readOhlc,key,label);
 readField(readFlow,"volume","Vol");if(main)readField(readFlow,"delta","Δ");
 const readPriceRow=control("div","","readout-row");readPriceRow.append(readTime,readOhlc);
 read.append(readPriceRow,readFlow);
 function updateReadout(b){
  const put=(el,value)=>{if(el.textContent!==value)el.textContent=value;};
  put(readTime,b?new Date((b.sourceTime??b.time)*1000).toLocaleString("en-GB",{timeZone:"Europe/London",day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit"})+" UK":"—");
  for(const k of ["open","high","low","close"])put(readFields[k],Number.isFinite(b?.[k])?b[k].toFixed(2):"—");
  put(readFields.volume,b?(Number.isFinite(b.volume)?Math.round(b.volume).toLocaleString("en-GB"):"N/A")+(b.partial?" ~":""):"—");
  if(main)put(readFields.delta,b?(Number.isFinite(b.delta)?Math.round(b.delta).toLocaleString("en-GB"):"N/A"):"—");
 }
 const p={name,frame,mode,brick,flags,read,host,orders,main,scale:null,chart:null,packet:null,dragging:null,root,plot,indicators:{}};
 if(main){
  p.bigTradeCanvas=control("canvas","","big-trade-canvas");p.bigTradeTip=control("div","","big-trade-tip");p.bigTradeTip.hidden=true;p.bigTradeHits=[];
  plot.append(p.bigTradeCanvas,p.bigTradeTip);ASJRIndicatorUI.setup(p);
  host.addEventListener("pointermove",e=>{const r=plot.getBoundingClientRect(),mx=e.clientX-r.left,my=e.clientY-r.top,shape=bigTradePrefs().shape,t=p.bigTradeHits.find(q=>shape==="circle"?Math.hypot(q.x-mx,q.y-my)<=q.r+3:shape==="rectangle"?Math.abs(q.x-mx)<=q.r+3&&Math.abs(q.y-my)<=q.r*.28+3:Math.abs(q.x-mx)+Math.abs(q.y-my)<=q.r+3);
   if(!t){p.bigTradeTip.hidden=true;return;}
   const side=t.side===1?"Buy-side (estimated)":t.side===-1?"Sell-side (estimated)":"Unclassified";
   p.bigTradeTip.textContent=side+" | "+Number(t.size).toLocaleString("en-GB")+" shares @ "+t.price.toFixed(2)+" | "+new Date(t.time*1000).toLocaleTimeString("en-GB",{timeZone:"Europe/London"})+" UK";
   p.bigTradeTip.hidden=false;p.bigTradeTip.style.left=Math.max(0,Math.min(mx+10,plot.clientWidth-p.bigTradeTip.offsetWidth-4))+"px";p.bigTradeTip.style.top=Math.max(0,my-27)+"px";
  });host.addEventListener("pointerleave",()=>p.bigTradeTip.hidden=true);
 } 
 if(main){for(const key of ["vol","delta"])p.indicators[key]=makeIndicator(p,key);applyPanels(p);new ResizeObserver(()=>applyPanels(p)).observe(root);}

 p.chart=ASJRChartPanel.create(host,overlay,{vwap:true,showProfile:main,showDeltaStrip:false,overlayReferenceLines:true,readoutWhileDraft:true,onDraw:({scale,bars,picked,visible,spacing,x})=>{
  p.scale=scale;p.lastCandleX=bars.length?x(bars.at(-1).time):null;
  const b=bars.find(x=>x.time===picked)||bars.at(-1);
  updateReadout(b);
  if(!p.dragging)drawOrders(p);if(main){drawIndicators(p,visible,spacing,x,scale.axis);drawBigTrades(p,visible,x,scale);ASJRIndicatorUI.draw(p,{visible,x,scale});}
  if(main&&bars.length&&snapshot&&rendered!==snapshot.token){rendered=snapshot.token;send({type:"rendered",token:rendered});}
 }});
 p.chart.setPalette(prefs.theme,prefs.scheme);
 if(main){const change=()=>{prefs.mode=mode.value;prefs.brick=Math.max(.01,Math.min(10000,Number(brick.value)||.5));brick.value=prefs.brick;prefs.reversal=ASJRChartCore.modes.reversalBoxes(prefs.reversal);brick.hidden=mode.value!=="renko";savePrefs();p.chart.setMode(mode.value,prefs.brick,prefs.reversal);applyPanels(p);paint(p);};p.applyMode=change;mode.onchange=change;brick.onchange=change;p.chart.setMode(mode.value,Number(brick.value),ASJRChartCore.modes.reversalBoxes(prefs.reversal));}
 plot.addEventListener("contextmenu",e=>{e.preventDefault();if(!p.dragging&&!e.target.closest(".order-head,.order-price"))openChartSettings(p,e.clientX,e.clientY);});
 frame.onchange=()=>{const value=Number(frame.value);if(timeframes.includes(value)){prefs.timeframes={...prefs.timeframes,[id]:value};savePrefs();}paint(p);};panels.push(p);return p;
}
function setSubchartsVisible(visible){
 const workspace=document.getElementById("workspace");
 workspace.classList.toggle("main-only",!visible);
 for(const p of panels){if(!p.main)p.root.hidden=!visible;p.chart.schedule();}
 if(visible)for(const p of panels)if(!p.main)paint(p);
}
function paint(p){
 if(!snapshot)return;
 const key=String(p.frame.value)+(p.flags.rth.checked?"r":"a"),data=snapshot.frames[key];
 if(!data)return;
 const bars=ASJRLiveChart.merge(data,snapshot.frames[p.flags.rth.checked?"1r":"1a"]?.bars,liveRows,p.flags.rth.checked);
 let s={...data,bars,symbol:snapshot.symbol,contract:snapshot.symbol,day:snapshot.day,reference_target_day:snapshot.day,session_levels:snapshot.levels,scanner_workspace:true,scanner_mark:quote?.price??null,status:quote?.price!=null?"RECEIVING":"WAITING / STALE",data_mode:"candles",volume_unit:"shares",bin_cents:1,previous_session_profile:p.flags.profiles.checked?snapshot.previous:null,current_session_profile:p.flags.profiles.checked?snapshot.current:null};
 p.name.textContent=snapshot.symbol+" · "+(p.main?"Main":"Context");
 if(p.main){p.largeTrades=ASJRLiveChart.tradeMarkers(tradePrints,liveRows,data.timeframe,p.flags.rth.checked,bigTradePrefs().min);}
 p.packet=s;if(p.main){ASJRIndicatorUI.refresh(p,bars,{mode:p.chart.mode,tf:data.timeframe,cutoff:snapshot.cutoff,daily:snapshot.pivotDays||[],benchmarks:benchmarkRows(p)});applyPanels(p);}p.chart.update(s,{showReferenceLines:p.flags.levels.checked,labelsVisible:p.flags.labels.checked,vwap:p.flags.vwap.checked?data.vwap_points:[],stale:quote?.price==null,analysis:{},draft:p.main&&draft.length?{}:null});
 p.chart.setDraft(p.main&&draft.length?{}:null,p.main?draft.map(x=>x.price):[]);p.chart.schedule();
}
function makeIndicator(p,key){
 const grip=control("div","","grip"),box=control("div","","hist-panel"),title=control("div",key==="vol"?"Volume":"Volume Delta · observed live only","hist-title"),canvas=control("canvas","","hist-canvas");
 grip.title="Drag to resize "+key;grip.setAttribute("role","separator");grip.setAttribute("aria-orientation","horizontal");
 box.append(title,canvas);p.root.append(grip,box);
 grip.onpointerdown=e=>{e.preventDefault();grip.setPointerCapture(e.pointerId);const y=e.clientY,h=box.clientHeight;
  grip.onpointermove=ev=>{const other=key==="vol"?"delta":"vol",otherHeight=p.indicators[other]?.box.hidden?0:p.indicators[other]?.box.clientHeight||0;
   const limit=Math.max(45,p.root.clientHeight-otherHeight-180-(p.studyHeight||0));prefs[key+"Height"]=Math.min(limit,Math.max(45,h+y-ev.clientY));applyPanels(p);};
  grip.onpointerup=grip.onpointercancel=()=>{grip.onpointermove=null;savePrefs();};
 };
 return {grip,box,title,canvas};
}
function applyPanels(p){if(!p?.main)return;let available=Math.max(90,p.root.clientHeight-180-(p.studyHeight||0));
 for(const key of ["vol","delta"]){const item=p.indicators[key];if(!item)continue;const visible=!!prefs[key]&&prefs.mode!=="renko";item.box.hidden=item.grip.hidden=!visible;
  if(visible){const other=key==="vol"?"delta":"vol",reserve=prefs[other]?45:0;const height=Math.min(Math.max(45,available-reserve),Math.max(45,Number(prefs[key+"Height"])||90));item.box.style.height=height+"px";available-=height;}
 }
 p.chart?.schedule();
}
function drawIndicators(p,bars,spacing,x,right){
 for(const key of ["vol","delta"]){const item=p.indicators[key];if(!item||item.box.hidden)continue;const {canvas,title}=item,w=canvas.clientWidth,h=canvas.clientHeight,dpr=Math.min(2,window.devicePixelRatio||1);
  if(!w||!h)continue;if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);}
  const ctx=canvas.getContext("2d");ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);
  const value=b=>key==="vol"?b.volume:b.delta,valid=bars.filter(b=>Number.isFinite(value(b))&&Number.isFinite(x(b.time))&&x(b.time)>=0&&x(b.time)<=right);
  title.textContent=key==="vol"?"Volume"+(valid.some(b=>b.partial)?" · ~ forming / observed":""):"Volume Delta · "+(valid.length?"classified live only (partial)":"N/A — no classified trades")+" | "+tradeStatus;
  const peak=Math.max(1,...valid.map(b=>Math.abs(value(b)))),base=key==="vol"?h-2:h/2,available=key==="vol"?h-4:h/2-3,bw=Math.max(1,Math.min(34,spacing*.78));
  ctx.save();ctx.beginPath();ctx.rect(0,0,right,h);ctx.clip();
  if(key==="delta"){ctx.strokeStyle=palette().border;ctx.beginPath();ctx.moveTo(0,base);ctx.lineTo(right,base);ctx.stroke();}
  for(const b of valid){const v=value(b),bh=Math.abs(v)/peak*Math.max(1,available);ctx.fillStyle=(key==="vol"?b.close>=b.open:v>=0)?palette().posBar:palette().negBar;ctx.globalAlpha=.80;ctx.fillRect(x(b.time)-bw/2,v>=0?base-bh:base,bw,Math.max(.5,bh));}
  ctx.restore();ctx.globalAlpha=1;ctx.fillStyle=palette().text;ctx.font="10px Segoe UI";ctx.fillText(Math.round(peak).toLocaleString("en-GB"),right+3,10);if(key==="delta")ctx.fillText("0",right+3,base+3);
 }
}
function orderText(d,price){
 const side=d.side===-1?"SELL":"BUY";
 if(d.name==="Entry"&&d.side&&d.quantity>0){
  const prefix=side+" | "+Number(d.quantity.toFixed(4))+" | ";
  if(d.closePosition){
   const cost=!(d.entryReference>0),profit=ASJRLiveChart.orderPnlText(d,price,quote?.pnlPrice??quote?.price,quote?.pnlSource);
   return prefix+(profit?(cost?"COST | ":"")+profit:(cost?"COST":"POS")+" | P&L —");
  }
  return prefix+(d.orderType||"LMT");
 }
 if(d.name==="TP"||d.name==="SL"){
  const profit=ASJRLiveChart.orderPnlText(d,price,null,null);
  return d.name+(d.ocaLinked?" ⛓︎":"")+" | "+(profit?(d.referenceIsCost?"COST | ":"")+profit:"—");
 }
 if(d.name==="Entry"&&d.side)return side+" | "+(d.closePosition?"POS":d.orderType||"ORDER");
 return d.name;
}
function positionOrderRow(row,offset){
 row.head.style.top=offset+"px";row.price.style.top=offset+"px";
 for(const leader of [row.leader,row.priceLeader]){leader.style.top=Math.min(0,offset)+"px";leader.style.height=Math.abs(offset)+"px";}
}
function drawOrders(p){
 if(!p.main||!p.scale)return;
 const token=snapshot?.token;
 if(!p.orderRows)p.orderRows=new Map();
 const rows=[],keys=new Set(),occurrences=new Map();
 for(const d of draft){
  const y=p.scale.y(d.price);
  if(!Number.isFinite(y)||y<0||y>p.scale.floor)continue;
  const base=token+":"+d.name+":"+d.orderId+":"+ (d.caption||"");
  const n=occurrences.get(base)||0;occurrences.set(base,n+1);
  const key=base+":"+n;keys.add(key);
  let row=p.orderRows.get(key);
  if(!row){
   const line=control("div","","order-line"),stroke=control("div","","order-stroke"),leader=control("div","","order-leader"),priceLeader=control("div","","order-price-leader"),head=control("div","","order-head"),label=control("span","","order-label"),price=control("span","","order-price");
   row={line,stroke,leader,priceLeader,head,label,price,token,d}; 
   const button=cls=>{
    const b=control("button","×","order-cancel "+cls);b.type="button";
    b.onpointerdown=e=>e.stopPropagation();
    b.onclick=e=>{e.stopPropagation();const current=row.d;
     if(row.token!==snapshot?.token||!draft.some(x=>x.orderId===current.orderId&&x.name===current.name&&x.caption===current.caption&&x.canCancel))return;
     if(current.canCancel&&Number.isInteger(current.orderId)&&current.orderId>=0)send({type:"orderCancel",token:row.token,name:current.name,orderId:current.orderId});
     else status.textContent=b.title;
    };return b;
   };
   row.buttons=[button("first")];row.exitButtons=[];
   if(d.name==="Entry"){
    head.classList.add("with-exits");
    for(const name of ["TP","SL"]){
     const flag="canDrag"+name,grip=control("button",name,"order-exit "+name.toLowerCase());grip.type="button";row.exitButtons.push(grip);
     grip.onclick=e=>e.stopPropagation();
     grip.onpointerdown=e=>{
      const current=row.d;if(e.button!==0||!current[flag]||p.dragging||row.token!==snapshot?.token||!Number.isInteger(current.exitHandleVersion)||!Number.isInteger(current.orderId))return;
      e.preventDefault();e.stopPropagation();const origin=e.clientY;let moved=false;
      const ghost=control("div","","order-exit-ghost "+name.toLowerCase()),ghostText=control("span","","");ghost.append(ghostText);p.orders.append(ghost);ghost.hidden=true;
      p.dragging=row;grip.setPointerCapture(e.pointerId);
      const getPrice=ev=>p.scale.price(Math.max(0,Math.min(p.scale.floor,ev.clientY-p.plot.getBoundingClientRect().top)));
      grip.onpointermove=ev=>{if(!moved&&Math.abs(ev.clientY-origin)<3)return;moved=true;const value=getPrice(ev);if(Number.isFinite(value)&&value>0){ghost.hidden=false;const left=line.offsetLeft+head.offsetLeft;ghost.style.left=left+"px";ghost.style.width=Math.max(0,p.scale.axis-left-4)+"px";ghost.style.top=p.scale.y(value)+"px";ghostText.textContent=name+" "+value.toFixed(2);}};
      const finish=(ev,commit)=>{
       if(p.dragging!==row)return;p.dragging=null;grip.onpointermove=grip.onpointerup=grip.onpointercancel=grip.onlostpointercapture=null;ghost.remove();
       const fresh=draft.find(x=>x.name===current.name&&x.orderId===current.orderId&&x.caption===current.caption),bounds=p.plot.getBoundingClientRect(),y=ev.clientY-bounds.top,x=ev.clientX-bounds.left,value=commit?getPrice(ev):NaN;
       if(commit&&moved&&x>=0&&x<=p.scale.axis&&y>=0&&y<=p.scale.floor&&fresh?.[flag]&&fresh.exitHandleVersion===current.exitHandleVersion&&row.token===snapshot?.token&&Number.isFinite(value)&&value>0)
        send({type:"exitDrag",token:row.token,name,price:value,orderId:current.orderId,version:current.exitHandleVersion});
       else if(commit&&moved&&row.token===snapshot?.token)
        send({type:"exitDragRejected",token:row.token,name,price:Number.isFinite(value)?value:0,reason:!fresh?.[flag]?"Exit no longer actionable or already exists.":fresh.exitHandleVersion!==current.exitHandleVersion?"Position or exit context changed during drag.":"Drop the exit inside the price chart."});
       drawOrders(p);
      };
      grip.onpointerup=ev=>finish(ev,true);grip.onpointercancel=ev=>finish(ev,false);grip.onlostpointercapture=ev=>finish(ev,false);
     };
    }
   }
   head.append(label,...row.buttons,...row.exitButtons);line.append(stroke,leader,priceLeader,head,price);p.orders.append(line);p.orderRows.set(key,row);
   const startDrag=e=>{
    const current=row.d;if(e.button!==0||!current.movable||p.dragging||row.token!==snapshot?.token)return;
    e.preventDefault();e.stopPropagation();const grip=e.currentTarget,origin=e.clientY,start=p.scale.y(current.price),original=current.price;
    p.dragging=row;grip.setPointerCapture(e.pointerId);
    const getPrice=ev=>p.scale.price(Math.max(0,Math.min(p.scale.floor,start+ev.clientY-origin)));
    let moved=false;
    grip.onpointermove=ev=>{if(Math.abs(ev.clientY-origin)<3&&!moved)return;moved=true;const value=getPrice(ev);if(Number.isFinite(value)&&value>0){
      const yy=p.scale.y(value);line.style.top=yy+"px";positionOrderRow(row,Math.max(12,Math.min(p.scale.floor-12,yy))-yy);label.textContent=orderText(current,value);price.textContent=value.toFixed(2);
    }};
    const finish=(ev,commit)=>{
     if(p.dragging!==row)return;p.dragging=null;grip.onpointermove=grip.onpointerup=grip.onpointercancel=grip.onlostpointercapture=null;
     const value=commit&&moved?getPrice(ev):original;
     const fresh=draft.find(x=>x.name===current.name&&x.orderId===current.orderId&&x.caption===current.caption);
     if(commit&&moved&&fresh?.movable&&fresh.price===original&&row.token===snapshot?.token&&Number.isFinite(value)&&value>0&&Math.abs(value-original)>=.005)
      send({type:"draftMove",token:row.token,name:current.name,price:value,orderId:current.orderId||0});
     drawOrders(p);
    };
    grip.onpointerup=ev=>finish(ev,true);grip.onpointercancel=ev=>finish(ev,false);grip.onlostpointercapture=ev=>finish(ev,false);
   };
   label.onpointerdown=price.onpointerdown=startDrag;
  }
  row.d=d;row.line.classList.toggle("drag",!!d.movable);
  const color=d.name==="TP"?"#28754e":d.name==="SL"?"#9a3b48":d.side===-1?"#9a3b48":d.side===1?"#28754e":d.color;
  row.line.style.setProperty("--order-color",color);
  row.line.style.width=Math.max(0,p.scale.axis-8)+"px";row.line.style.top=y+"px";
  row.label.textContent=orderText(d,d.price);row.price.textContent=d.price.toFixed(2);row.label.title=(d.caption||d.name)+(d.referenceIsCost?" | IBKR reported cost basis":"")+(d.closePosition&&quote?.pnlAt?" | P&L mark "+Number(quote.pnlPrice).toFixed(2)+" ("+quote.pnlSource+") · "+new Date(quote.pnlAt*1000).toLocaleString("en-GB",{timeZone:"Europe/London"})+" UK":"");row.price.title=d.movable?"Drag to change order price":String(d.price);
  const allowed=d.canCancel&&Number.isInteger(d.orderId)&&d.orderId>=0;
  for(const b of row.buttons){b.setAttribute("aria-disabled",String(!allowed));b.title=allowed?(d.closePosition?"Close filled position at market":"Cancel working order")+(d.orderId===0?" (discard local preview)":" #"+d.orderId):"Not currently actionable — check order/connection in IBKR";b.setAttribute("aria-label",b.title);}
  for(const b of row.exitButtons){const name=b.textContent,enabled=!!d["canDrag"+name];b.setAttribute("aria-disabled",String(!enabled));b.title=enabled?"Drag "+name+" to desired price"+(d.orderId===0?" (preview, then OK)":" (submit on drop)"):"Exit already exists or entry is not uniquely actionable";b.setAttribute("aria-label",b.title);}
  rows.push({row,y,display:Math.max(12,Math.min(p.scale.floor-12,y))});
 }
 for(const [key,row] of p.orderRows)if(!keys.has(key)){row.line.remove();p.orderRows.delete(key);}
 // Only reserve the width actually needed by the longest visible description and price.
 if(rows.length){
  const ctx=(p.orderMeasure||(p.orderMeasure=document.createElement("canvas").getContext("2d")));
  const style=getComputedStyle(rows[0].row.label);ctx.font=style.fontSize+" "+style.fontFamily;
  const labelWidth=Math.ceil(Math.max(...rows.map(({row})=>ctx.measureText(row.label.textContent).width)))+14;
  const priceStyle=getComputedStyle(rows[0].row.price);ctx.font=priceStyle.fontWeight+" "+priceStyle.fontSize+" "+priceStyle.fontFamily;
  const priceWidth=Math.ceil(Math.max(...rows.map(({row})=>ctx.measureText(row.price.textContent).width)))+8;
  p.orders.style.setProperty("--order-price-width",priceWidth+"px");
  p.orders.style.setProperty("--order-label-width",labelWidth+"px");
  p.orders.style.setProperty("--order-group-width",(labelWidth+(rows.some(({row})=>row.d.name==="Entry")?88:26))+"px");
 }
 // Keep close price levels independently clickable without changing the actual order price.
 rows.sort((a,b)=>a.y-b.y);const spacing=Math.min(27,Math.max(1,(p.scale.floor-24)/Math.max(1,rows.length-1)));
 for(let i=1;i<rows.length;i++)rows[i].display=Math.max(rows[i].display,rows[i-1].display+spacing);
 if(rows.length&&rows.at(-1).display>p.scale.floor-12){rows.at(-1).display=p.scale.floor-12;for(let i=rows.length-2;i>=0;i--)rows[i].display=Math.min(rows[i].display,rows[i+1].display-spacing);}
 for(const {row,y,display} of rows)positionOrderRow(row,display-y);
}
try{
 make("context1",60,false);make("context2",15,false);make("main",1,true);applyAppearance();
 bridge?.addEventListener("message",({data:m})=>{try{
  if(m.type==="subcharts"&&typeof m.visible==="boolean"){setSubchartsVisible(m.visible);}
   else if(m.type==="snapshot"){if(snapshot?.token!==m.token){benchmarkCache.clear();benchmarkRequested.clear();for(const p of panels)if(p.main)ASJRIndicatorUI.cancelPick(p);closeChartSettings();quote=null;draft=[];liveRows=[];tradePrints=[];tradeGeneration=null;tradeStatus="Trade ticks not subscribed";rendered=-1;for(const p of panels)p.chart.clear();}snapshot=m;for(const p of panels)paint(p);status.textContent=m.summary;}
  else if(m.type==="benchmarkData"&&snapshot?.token===m.token){benchmarkCache.set([m.symbol,m.frame,m.rth].join("|"),m.bars||[]);for(const p of panels)if(p.main&&Number(p.frame.value)===m.frame&&p.flags.rth.checked===m.rth)paint(p);}
  else if(m.type==="quote"&&snapshot?.token===m.token){if(quote?.price===m.price&&quote?.pnlPrice===m.pnlPrice&&quote?.pnlSource===m.pnlSource&&quote?.pnlAt===m.pnlAt)return;quote=m;for(const p of panels){p.chart.setScannerMark(m.price);p.chart.schedule();}}
  else if(m.type==="liveMinutes"&&snapshot?.token===m.token){liveRows=m.rows||[];tradeStatus=m.status||"";if(tradeGeneration!==m.generation){tradeGeneration=m.generation;tradePrints=[];}if(Array.isArray(m.prints)&&m.prints.length)tradePrints=tradePrints.concat(m.prints).slice(-20000);for(const p of panels)paint(p);}
  else if(m.type==="draft"&&snapshot?.token===m.token){draft=m.lines;for(const p of panels){p.chart.setDraft(p.main&&draft.length?{}:null,p.main?draft.map(x=>x.price):[]);p.chart.schedule();}}
 }catch(e){send({type:"error",message:String(e.message)});}});
 send({type:"ready"});
}catch(e){status.textContent="Chart engine unavailable: "+e.message;send({type:"error",message:String(e.message)});}
