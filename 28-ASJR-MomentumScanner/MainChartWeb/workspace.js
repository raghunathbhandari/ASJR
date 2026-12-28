"use strict";
// Local WinForms adapter only. No broker requests, network or synthetic tick candles.
const bridge=window.chrome?.webview;
const send=m=>bridge?.postMessage(m);
let snapshot=null,quote=null,draft=[],rendered=-1;
const status=document.querySelector("#status");
const panels=[];
window.addEventListener("error",e=>send({type:"error",message:String(e.message)}));
function control(tag,text,cls){const e=document.createElement(tag);if(text)e.textContent=text;if(cls)e.className=cls;return e;}
function make(id,tf,main){
 const root=document.getElementById(id),bar=control("div","","bar"),name=control("strong",main?"Main":"Context");
 const frame=control("select");for(const n of [1,5,15,30,60]){const o=control("option",n===60?"1H":n+"m");o.value=n;frame.append(o);}frame.value=tf;
 const flags={};const flag=(key,label,on)=>{const l=control("label"),i=document.createElement("input");i.type="checkbox";i.checked=on;i.addEventListener("change",()=>paint(p));l.append(i,label);flags[key]=i;return l;};
 const levels=flag("levels","Levels",main),labels=flag("labels","Labels",main),vwap=flag("vwap","VWAP",main),profiles=flag("profiles","VP",main),rth=flag("rth","RTH",false);
 const fit=control("button","Latest");fit.onclick=()=>p.chart.fit();
 bar.append(name,frame,levels,labels,vwap);if(main)bar.append(profiles,rth);bar.append(fit);
 const read=control("div","","readout"),plot=control("div","","plot"),host=control("div","","host"),overlay=control("canvas","","overlay"),orders=control("div","","orders");plot.append(host,overlay,orders);root.append(bar,read,plot);
 const p={name,frame,flags,read,host,orders,main,scale:null,chart:null,packet:null,dragging:null};
 p.chart=ASJRChartPanel.create(host,overlay,{vwap:true,showProfile:main,showDeltaStrip:false,overlayReferenceLines:true,onDraw:({scale,bars,picked})=>{
  p.scale=scale;
  const b=bars.find(x=>x.time===picked)||bars.at(-1);
  if(b)read.textContent=new Date(b.time*1000).toLocaleString("en-GB",{timeZone:"Europe/London",day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit"})+" UK | O "+b.open.toFixed(2)+" H "+b.high.toFixed(2)+" L "+b.low.toFixed(2)+" C "+b.close.toFixed(2)+" | Vol "+Math.round(b.volume).toLocaleString("en-GB");
  if(!p.dragging)drawOrders(p);
  if(main&&bars.length&&snapshot&&rendered!==snapshot.token){rendered=snapshot.token;send({type:"rendered",token:rendered});}
 }});
 p.chart.setPalette("dark","purple-green");frame.onchange=()=>paint(p);panels.push(p);return p;
}
function paint(p){
 if(!snapshot)return;
 const key=String(p.frame.value)+(p.flags.rth.checked?"r":"a"),data=snapshot.frames[key];
 if(!data)return;
 let s={...data,symbol:snapshot.symbol,contract:snapshot.symbol,day:snapshot.day,reference_target_day:snapshot.day,session_levels:snapshot.levels,scanner_workspace:true,scanner_mark:quote?.price??null,status:quote?.price!=null?"RECEIVING":"WAITING / STALE",data_mode:"candles",volume_unit:"shares",bin_cents:1,previous_session_profile:p.flags.profiles.checked?snapshot.previous:null,current_session_profile:p.flags.profiles.checked?snapshot.current:null};
 p.name.textContent=snapshot.symbol+" · "+(p.main?"Main":"Context");
 p.packet=s;p.chart.update(s,{showReferenceLines:p.flags.levels.checked,labelsVisible:p.flags.labels.checked,vwap:p.flags.vwap.checked?data.vwap_points:[],stale:quote?.price==null,analysis:{},draft:draft.length?{}:null});
 p.chart.setDraft(draft.length?{}:null,draft.map(x=>x.price));p.chart.schedule();
}
function drawOrders(p){
 p.orders.replaceChildren();if(!p.scale)return;
 for(const d of draft){const y=p.scale.y(d.price);if(!Number.isFinite(y)||y<0||y>p.scale.floor)continue;
  const line=control("div","","order-line"+(p.main&&d.movable?" drag":""));line.style.top=y+"px";line.style.width=p.scale.axis+"px";line.style.color=d.color;const label=control("span",d.name+" "+d.price.toFixed(2));line.append(label);p.orders.append(line);
  if(p.main&&d.movable)label.onpointerdown=e=>{e.preventDefault();e.stopPropagation();p.dragging=d.name;label.setPointerCapture(e.pointerId);const move=ev=>{const price=p.scale.price(ev.clientY-p.host.getBoundingClientRect().top);if(Number.isFinite(price)&&price>0){line.style.top=(ev.clientY-p.host.getBoundingClientRect().top)+"px";label.textContent=d.name+" "+price.toFixed(2);}};label.onpointermove=move;label.onpointerup=ev=>{const price=p.scale.price(ev.clientY-p.host.getBoundingClientRect().top);p.dragging=null;label.onpointermove=null;label.onpointerup=null;if(Number.isFinite(price)&&price>0)send({type:"draftMove",token:snapshot.token,name:d.name,price});drawOrders(p);};label.onpointercancel=()=>{p.dragging=null;drawOrders(p);};};
 }
}
try{
 make("context1",60,false);make("context2",15,false);make("main",1,true);
 bridge?.addEventListener("message",({data:m})=>{try{
  if(m.type==="snapshot"){if(snapshot?.token!==m.token){quote=null;draft=[];rendered=-1;for(const p of panels)p.chart.clear();}snapshot=m;for(const p of panels)paint(p);status.textContent=m.summary;}
  else if(m.type==="quote"&&snapshot?.token===m.token){if(quote?.price===m.price)return;quote=m;for(const p of panels)p.chart.setScannerMark(m.price);}
  else if(m.type==="draft"&&snapshot?.token===m.token){draft=m.lines;for(const p of panels){p.chart.setDraft(draft.length?{}:null,draft.map(x=>x.price));p.chart.schedule();}}
 }catch(e){send({type:"error",message:String(e.message)});}});
 send({type:"ready"});
}catch(e){status.textContent="Chart engine unavailable: "+e.message;send({type:"error",message:String(e.message)});}
