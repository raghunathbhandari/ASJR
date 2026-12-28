"use strict";
// Local WinForms adapter only. No broker requests, network or synthetic tick candles.
const bridge=window.chrome?.webview;
const send=m=>bridge?.postMessage(m);
let snapshot=null,quote=null,draft=[],rendered=-1,liveRows=[],tradeStatus="Trade ticks not subscribed";
let prefs={mode:"normal",brick:.5,vol:true,delta:true,volHeight:100,deltaHeight:90};
try{prefs={...prefs,...JSON.parse(localStorage.getItem("asjr-mainchart-panels")||"{}")};}catch{}
function savePrefs(){try{localStorage.setItem("asjr-mainchart-panels",JSON.stringify(prefs));}catch{}}
const status=document.querySelector("#status");
const panels=[];
window.addEventListener("error",e=>send({type:"error",message:String(e.message)}));
function control(tag,text,cls){const e=document.createElement(tag);if(text)e.textContent=text;if(cls)e.className=cls;return e;}
function make(id,tf,main){
 const root=document.getElementById(id),bar=control("div","","bar"),name=control("strong",main?"Main":"Context");
 const frame=control("select");for(const n of [1,5,15,30,60]){const o=control("option",n===60?"1H":n+"m");o.value=n;frame.append(o);}frame.value=tf;
 const flags={};const flag=(key,label,on)=>{const l=control("label"),i=document.createElement("input");i.type="checkbox";i.checked=on;i.addEventListener("change",()=>paint(p));l.append(i,label);flags[key]=i;return l;};
 const levels=flag("levels","Levels",main),labels=flag("labels","Labels",main),vwap=flag("vwap","VWAP",main),profiles=flag("profiles","VP",main),rth=flag("rth","RTH",false);
 const fit=control("button","Latest");
 const mode=control("select");for(const [key,label,disabled] of [["normal","Candle",false],["line","Line",false],["renko","Renko",false],["footprint","Footprint (unavailable)",true],["balloon","Balloon (unavailable)",true]]){const o=control("option",label);o.value=key;o.disabled=disabled;mode.append(o);}mode.value=["normal","line","renko"].includes(prefs.mode)?prefs.mode:"normal";
 const brick=control("input");brick.type="number";brick.min=".01";brick.max="10000";brick.step=".01";brick.value=Number(prefs.brick)||.5;brick.className="brick";brick.title="Renko brick size";brick.hidden=mode.value!=="renko";
 function volumeFlag(key,label){const l=control("label"),i=control("input");i.type="checkbox";i.checked=!!prefs[key];l.append(i,label);i.onchange=()=>{prefs[key]=i.checked;savePrefs();applyPanels(p);};return l;}
 const volFlag=volumeFlag("vol","Vol"),deltaFlag=volumeFlag("delta","Δ Vol");fit.onclick=()=>p.chart.fit();
 bar.append(name,frame,levels,labels,vwap);if(main)bar.append(profiles,rth,mode,brick,volFlag,deltaFlag);bar.append(fit);
 const read=control("div","","readout"),plot=control("div","","plot"),host=control("div","","host"),overlay=control("canvas","","overlay"),orders=control("div","","orders");plot.append(host,overlay,orders);root.append(bar,read,plot);
 const p={name,frame,flags,read,host,orders,main,scale:null,chart:null,packet:null,dragging:null,root,plot,indicators:{}};
 if(main){for(const key of ["vol","delta"])p.indicators[key]=makeIndicator(p,key);applyPanels(p);new ResizeObserver(()=>applyPanels(p)).observe(root);}

 p.chart=ASJRChartPanel.create(host,overlay,{vwap:true,showProfile:main,showDeltaStrip:false,overlayReferenceLines:true,onDraw:({scale,bars,picked,visible,spacing,x})=>{
  p.scale=scale;p.lastCandleX=bars.length?x(bars.at(-1).time):null;
  const b=bars.find(x=>x.time===picked)||bars.at(-1);
  if(b)read.textContent=new Date((b.sourceTime??b.time)*1000).toLocaleString("en-GB",{timeZone:"Europe/London",day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit"})+" UK | O "+b.open.toFixed(2)+" H "+b.high.toFixed(2)+" L "+b.low.toFixed(2)+" C "+b.close.toFixed(2)+" | Vol "+(Number.isFinite(b.volume)?Math.round(b.volume).toLocaleString("en-GB"):"N/A")+(b.partial?" ~":"")+(main?" | Δ "+(Number.isFinite(b.delta)?Math.round(b.delta).toLocaleString("en-GB"):"N/A"):"");
  if(!p.dragging)drawOrders(p);if(main)drawIndicators(p,visible,spacing,x,scale.axis);
  if(main&&bars.length&&snapshot&&rendered!==snapshot.token){rendered=snapshot.token;send({type:"rendered",token:rendered});}
 }});
 p.chart.setPalette("dark","purple-green");
 if(main){const change=()=>{prefs.mode=mode.value;prefs.brick=Math.max(.01,Math.min(10000,Number(brick.value)||.5));brick.hidden=mode.value!=="renko";savePrefs();p.chart.setMode(mode.value,prefs.brick);applyPanels(p);paint(p);};mode.onchange=change;brick.onchange=change;p.chart.setMode(mode.value,Number(brick.value));}
 frame.onchange=()=>paint(p);panels.push(p);return p;
}
function paint(p){
 if(!snapshot)return;
 const key=String(p.frame.value)+(p.flags.rth.checked?"r":"a"),data=snapshot.frames[key];
 if(!data)return;
 const bars=ASJRLiveChart.merge(data,snapshot.frames["1a"]?.bars,liveRows,p.flags.rth.checked);
 let s={...data,bars,symbol:snapshot.symbol,contract:snapshot.symbol,day:snapshot.day,reference_target_day:snapshot.day,session_levels:snapshot.levels,scanner_workspace:true,scanner_mark:quote?.price??null,status:quote?.price!=null?"RECEIVING":"WAITING / STALE",data_mode:"candles",volume_unit:"shares",bin_cents:1,previous_session_profile:p.flags.profiles.checked?snapshot.previous:null,current_session_profile:p.flags.profiles.checked?snapshot.current:null};
 p.name.textContent=snapshot.symbol+" · "+(p.main?"Main":"Context");
 p.packet=s;p.chart.update(s,{showReferenceLines:p.flags.levels.checked,labelsVisible:p.flags.labels.checked,vwap:p.flags.vwap.checked?data.vwap_points:[],stale:quote?.price==null,analysis:{},draft:p.main&&draft.length?{}:null});
 p.chart.setDraft(p.main&&draft.length?{}:null,p.main?draft.map(x=>x.price):[]);p.chart.schedule();
}
function makeIndicator(p,key){
 const grip=control("div","","grip"),box=control("div","","hist-panel"),title=control("div",key==="vol"?"Volume":"Volume Delta · observed live only","hist-title"),canvas=control("canvas","","hist-canvas");
 grip.title="Drag to resize "+key;grip.setAttribute("role","separator");grip.setAttribute("aria-orientation","horizontal");
 box.append(title,canvas);p.root.append(grip,box);
 grip.onpointerdown=e=>{e.preventDefault();grip.setPointerCapture(e.pointerId);const y=e.clientY,h=box.clientHeight;
  grip.onpointermove=ev=>{const other=key==="vol"?"delta":"vol",otherHeight=p.indicators[other]?.box.hidden?0:p.indicators[other]?.box.clientHeight||0;
   const limit=Math.max(45,p.root.clientHeight-otherHeight-180);prefs[key+"Height"]=Math.min(limit,Math.max(45,h+y-ev.clientY));applyPanels(p);};
  grip.onpointerup=grip.onpointercancel=()=>{grip.onpointermove=null;savePrefs();};
 };
 return {grip,box,title,canvas};
}
function applyPanels(p){if(!p?.main)return;let available=Math.max(90,p.root.clientHeight-180);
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
  if(key==="delta"){ctx.strokeStyle="#485058";ctx.beginPath();ctx.moveTo(0,base);ctx.lineTo(right,base);ctx.stroke();}
  for(const b of valid){const v=value(b),bh=Math.abs(v)/peak*Math.max(1,available);ctx.fillStyle=(key==="vol"?b.close>=b.open:v>=0)?"#38b978":"#a97be9";ctx.globalAlpha=.80;ctx.fillRect(x(b.time)-bw/2,v>=0?base-bh:base,bw,Math.max(.5,bh));}
  ctx.restore();ctx.globalAlpha=1;ctx.fillStyle="#a9b6bf";ctx.font="10px Segoe UI";ctx.fillText(Math.round(peak).toLocaleString("en-GB"),right+3,10);if(key==="delta")ctx.fillText("0",right+3,base+3);
 }
}
function drawOrders(p){
 p.orders.replaceChildren();if(!p.main||!p.scale)return;
 const token=snapshot?.token;
 for(const d of draft){
  const y=p.scale.y(d.price);if(!Number.isFinite(y)||y<12||y>p.scale.floor-12)continue;
  const raw=d.caption||d.name;
  const pos=raw.match(/^IBKR position avg \(([-\d.]+)\)/);
  const external=raw.match(/^IBKR (BUY|SELL) (.+?) #(\d+)/);
  const group=raw.match(/#(\d+)$/);
  const entry=group&&draft.find(x=>x.name==="Entry"&&(x.caption||"").endsWith("#"+group[1]));
  const side=entry&&/^SELL/.test(entry.caption)?-1:1;
  const title=pos?(Number(pos[1])>0?"BUY":"SELL")+" filled | Qty "+Math.abs(Number(pos[1])):external?external[1]+" "+external[2]:raw;
  const format=price=>{
   let result=title+" | "+price.toFixed(2);
   if(entry&&entry.price>0&&d.name!=="Entry"){
    const pct=side*(price-entry.price)/entry.price*100;
    result+=" | "+(pct>=0?"+":"")+pct.toFixed(2)+"%";
   }
   return result;
  };
  const line=control("div","","order-line"+(d.movable?" drag":""));
  Object.assign(line.style,{top:y+"px",left:"4px",width:Math.max(0,p.scale.axis-8)+"px",color:d.color});
  const head=control("div","","order-head");
  Object.assign(head.style,{left:"0",top:"-11px"});
  const label=control("span",format(d.price));label.title=raw;
  const allowed=d.canCancel&&Number.isInteger(d.orderId)&&d.orderId>0;
  function cancelButton(){
   const cancel=control("button","×","order-cancel");
   cancel.title=allowed?(d.closePosition?"Close filled position at market":"Cancel working order")+" #"+d.orderId+" (confirmation required)":"Read-only broker order: manage in IBKR TWS";
   cancel.setAttribute("aria-label",cancel.title);
   if(!allowed){cancel.setAttribute("aria-disabled","true");cancel.style.opacity=".55";cancel.style.cursor="not-allowed";}
   cancel.onpointerdown=e=>{e.preventDefault();e.stopPropagation();if(allowed&&snapshot?.token===token)send({type:"orderCancel",token,name:d.name,orderId:d.orderId});else status.textContent=cancel.title;};
   return cancel;
  }
  head.append(cancelButton(),label);line.append(head);
  const right=cancelButton();Object.assign(right.style,{position:"absolute",right:"0",top:"-11px"});line.append(right);p.orders.append(line);
  label.style.maxWidth=Math.max(40,p.scale.axis-64)+"px";label.style.overflow="hidden";label.style.textOverflow="ellipsis";
  if(d.movable)label.onpointerdown=e=>{
   e.preventDefault();e.stopPropagation();p.dragging=d.name;label.setPointerCapture(e.pointerId);
   const getPrice=ev=>p.scale.price(ev.clientY-p.host.getBoundingClientRect().top);
   label.onpointermove=ev=>{const price=getPrice(ev);if(Number.isFinite(price)&&price>0){line.style.top=(ev.clientY-p.host.getBoundingClientRect().top)+"px";label.textContent=format(price);}};
   label.onpointerup=ev=>{const price=getPrice(ev);p.dragging=null;label.onpointermove=null;label.onpointerup=null;if(snapshot?.token===token&&Number.isFinite(price)&&price>0)send({type:"draftMove",token,name:d.name,price,orderId:d.orderId||0});drawOrders(p);};
   label.onpointercancel=()=>{p.dragging=null;drawOrders(p);};
  };
 }
}
try{
 make("context1",60,false);make("context2",15,false);make("main",1,true);
 bridge?.addEventListener("message",({data:m})=>{try{
  if(m.type==="snapshot"){if(snapshot?.token!==m.token){quote=null;draft=[];liveRows=[];tradeStatus="Trade ticks not subscribed";rendered=-1;for(const p of panels)p.chart.clear();}snapshot=m;for(const p of panels)paint(p);status.textContent=m.summary;}
  else if(m.type==="quote"&&snapshot?.token===m.token){if(quote?.price===m.price)return;quote=m;for(const p of panels)p.chart.setScannerMark(m.price);}
  else if(m.type==="liveMinutes"&&snapshot?.token===m.token){liveRows=m.rows||[];tradeStatus=m.status||"";for(const p of panels)paint(p);}
  else if(m.type==="draft"&&snapshot?.token===m.token){draft=m.lines;for(const p of panels){p.chart.setDraft(p.main&&draft.length?{}:null,p.main?draft.map(x=>x.price):[]);p.chart.schedule();}}
 }catch(e){send({type:"error",message:String(e.message)});}});
 send({type:"ready"});
}catch(e){status.textContent="Chart engine unavailable: "+e.message;send({type:"error",message:String(e.message)});}
