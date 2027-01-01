"use strict";
// Main price chart only. All settings/picking are local and read-only.
const ASJRIndicatorUI=(()=>{
 const I=ASJRIndicators;
 const studyList=()=>I.list(prefs.studies);
 const key=p=>[snapshot?.symbol||"",p.frame.value,p.flags.rth.checked?"r":"a"].join("|");
 const row=(label,input)=>{const l=control("label");l.append(control("span",label),input);return l;};
 function choose(options,value){const s=control("select");for(const [v,t] of options){let o=control("option",t);o.value=v;s.append(o);}s.value=value;return s;}
 function num(value,min,max,step=1){let n=control("input");n.type="number";n.required=true;n.min=min;n.max=max;n.step=step;n.value=value;return n;}
 function button(label,action,cls){let b=control("button",label,cls);b.type="button";b.onclick=action;return b;}
 function include(a,context){return a.enabled&&context.mode!=="renko";}
 function open(p,x,y){
  if(!p.main)return;
  closeChartSettings();const form=control("form","","chart-settings indicator-settings");
  form.setAttribute("role","dialog");form.setAttribute("aria-label","Indicators");
  let items=studyList(),symbol=snapshot?.symbol,bt={...bigTradePrefs()},positions=control("div","","indicator-list");
  const position=()=>{form.style.left=Math.max(6,Math.min(x,window.innerWidth-form.offsetWidth-6))+"px";form.style.top=Math.max(6,Math.min(y,window.innerHeight-form.offsetHeight-6))+"px";};
  const header=control("div","","settings-head");header.append(control("h3","Indicators"),button("Back",()=>openChartSettings(p,x,y)));form.append(header);
  const add=choose(Object.entries(I.types), "ma"),addrow=control("div","","indicator-add");
  addrow.append(add,button("+ Add",()=>{if(items.length>=30)return;if(["rvol","rs"].includes(add.value)&&items.filter(a=>["rvol","rs"].includes(a.type)).length>=4){notice.textContent="Maximum four separate indicator panels.";return;}
   const id=String(Date.now())+"-"+Math.random().toString(36).slice(2,9);items.push(I.normalize({type:add.value,id}));render(id);
  }));form.append(addrow);
  const notice=control("small","");form.append(notice,positions);
  const save=()=>{if(!form.reportValidity())return false;if(symbol!==snapshot?.symbol){notice.textContent="Ticker changed — reopen settings.";return false;}
   prefs.studies=I.list(items);if(symbol)prefs.bigTrades={...prefs.bigTrades,[symbol]:{enabled:bt.enabled,min:Math.max(1,Math.min(100000000,Math.round(Number(bt.min)||1000))),radius:Math.max(4,Math.min(24,Number(bt.radius)||12)),shape:["circle","diamond","rectangle"].includes(bt.shape)?bt.shape:"diamond"}};
   savePrefs();closeChartSettings();paint(p);return true;};
  function render(openId){
   positions.replaceChildren();
   for(const a of items){
    const d=control("details","","indicator-item"),summary=control("summary",""),sw=control("span","", "indicator-swatch");sw.style.background=a.color;
    const enabled=control("input");enabled.type="checkbox";enabled.checked=a.enabled;enabled.onclick=e=>e.stopPropagation();enabled.onchange=()=>a.enabled=enabled.checked;enabled.setAttribute("aria-label","Enable "+I.label(a));
    summary.append(enabled,sw,control("span",I.label(a)),button("×",()=>{items=items.filter(i=>i.id!==a.id);render();},"indicator-remove"));d.append(summary);
    const fields=control("div","","indicator-fields");
    function field(label,k,input){input.name=k;input.onchange=()=>{a[k]=input.type==="number"?Number(input.value):input.value;if(k==="color")sw.style.background=input.value;summary.children[2].textContent=I.label(a);};input.oninput=input.onchange;fields.append(row(label,input));}
    const opt=(list,v)=>choose(list.map(x=>[x,x]),v);
    if(a.type==="ma")field("MA type","method",opt(["SMA","EMA","WMA","RMA"],a.method));
    if(["ma","bb","rvol","rs"].includes(a.type))field("Period","period",num(a.period,1,500));
    if(a.type==="bb")field("Deviation","deviation",num(a.deviation,.1,10,.1));
    if(a.type==="rs")field("Benchmark","benchmark",opt(["SPY","QQQ"],a.benchmark));
    if(a.type==="zigzag"){field("Threshold","threshold",num(a.threshold,.01,10000,.01));field("Unit","unit",choose([["percent","Percent"],["price","Price points"]],a.unit));}
    if(a.type==="frvp")field("Price bins","bins",num(a.bins,8,100));
    if(a.type==="dpoc"){field("Bin size","step",num(a.step,.01,10000,.01));field("Scope","scope",choose([["session","Session"],["range","Selected range"]],a.scope));}
    if(a.type==="ribbon"){const t=control("input");t.type="text";t.required=true;t.value=a.periods;t.pattern="[0-9, ]+";t.title="Comma-separated periods 1–500, up to 10";field("EMA periods","periods",t);}
    if(a.type==="pivot")field("Period","periodKind",choose([["daily","Daily"],["weekly","Weekly"]],a.periodKind));
    const color=control("input");color.type="color";color.value=a.color;field("Colour","color",color);field("Width","width",num(a.width,1,4));field("Style","style",opt(["solid","dashed","dotted"],a.style));
    if(["avwap","frvp","dpoc"].includes(a.type)){
     const anchor=a.anchors[key(p)],range=a.type!=="avwap";
     const anchorText=anchor?new Date(anchor.start*1000).toLocaleString("en-GB",{timeZone:"Europe/London"})+(anchor.end!=null?" – "+new Date(anchor.end*1000).toLocaleString("en-GB",{timeZone:"Europe/London"}):""):"Not selected";
     fields.append(control("small",anchorText),button(range?"Pick start / end on chart":"Pick anchor on chart",()=>{if(!snapshot||p.chart.mode==="renko"){notice.textContent="Load a time-based chart before selecting candles.";return;}if(save())beginPick(p,a.id,range);}));
    }
    d.append(fields);d.open=openId===a.id;positions.append(d);
   }
   if(!items.length)positions.append(control("small","No added indicators"));
   position();
  }
  render();
  const big=control("details","","indicator-item"),bs=control("summary","Big Trades"),fields=control("div","","indicator-fields");big.append(bs,fields);
  const enabled=control("input");enabled.type="checkbox";enabled.checked=bt.enabled;enabled.onchange=()=>bt.enabled=enabled.checked;
  const min=num(bt.min,1,100000000),radius=num(bt.radius,4,24),shape=choose([["circle","Circle"],["diamond","Diamond"],["rectangle","Small rectangle"]],bt.shape);
  min.oninput=()=>bt.min=Number(min.value);radius.oninput=()=>bt.radius=Number(radius.value);shape.onchange=()=>bt.shape=shape.value;
  fields.append(row("Enabled",enabled),row("Min shares / trade",min),row("Max marker size (px)",radius),row("Shape",shape),control("small",symbol?"Saved for "+symbol+" · size scales with observed prints":"Load ticker to save its Big Trades settings"));form.append(big);
  const actions=control("div","","settings-actions"),apply=control("button","Apply");apply.type="submit";actions.append(button("Cancel",closeChartSettings),apply);form.append(actions);
  form.onsubmit=e=>{e.preventDefault();save();};document.body.append(form);activeChartSettings=form;position();add.focus({preventScroll:true});
 }
 function beginPick(p,id,range){cancelPick(p);p.anchorPick={id,range,key:key(p),token:snapshot?.token,start:null};p.pickBanner.hidden=false;p.pickBanner.textContent=range?"Select first candle for range · Esc cancels":"Select anchor candle · Esc cancels";}
 function cancelPick(p){p.anchorPick=null;if(p.pickBanner)p.pickBanner.hidden=true;}
 function pick(p,e){const a=p.anchorPick;if(!a||e.button!==0)return;
  if(a.token!==snapshot?.token||a.key!==key(p)||p.chart.mode==="renko"){cancelPick(p);return;}
  const t=p.chart.timeAtX(e.clientX-p.host.getBoundingClientRect().left);if(!Number.isFinite(t)||!p.packet?.bars.some(b=>b.time===t))return;
  if(a.range&&a.start===null){a.start=t;p.pickBanner.textContent="Select last candle for range · Esc cancels";return;}
  prefs.studies=studyList().map(s=>s.id===a.id?{...s,anchors:{...s.anchors,[a.key]:{start:a.range?Math.min(a.start,t):t,end:a.range?Math.max(a.start,t):null}}}:s);
  savePrefs();cancelPick(p);paint(p);
 }
 function setup(p){
  p.studyCanvas=control("canvas","","study-canvas");p.studyLegend=control("div","","study-legend");p.pickBanner=control("div","","study-pick");p.pickBanner.hidden=true;p.plot.append(p.studyCanvas,p.studyLegend,p.pickBanner);
  p.studyPanels=new Map();p.host.addEventListener("click",e=>pick(p,e));
  document.addEventListener("keydown",e=>{if(e.key==="Escape"&&p.anchorPick){e.preventDefault();cancelPick(p);}});
 }
 function refresh(p,bars,context){
  if(p.anchorPick&&(p.anchorPick.key!==key(p)||p.anchorPick.token!==snapshot?.token||context.mode==="renko"))cancelPick(p);
  const items=studyList().filter(a=>include(a,context));
  const results=[];
  for(const a of items){try{results.push(I.compute(a,bars,{...context,anchorKey:key(p)}));}catch(e){results.push({id:a.id,label:I.label(a),type:a.type,panel:false,lines:[],note:"Unavailable",color:a.color});}}
  p.studies=results;
  const panelIds=new Set(results.filter(r=>r.panel).slice(0,4).map(r=>r.id));
  for(const [id,panel] of p.studyPanels)if(!panelIds.has(id)){panel.box.remove();p.studyPanels.delete(id);}
  for(const r of results.filter(r=>panelIds.has(r.id)))if(!p.studyPanels.has(r.id)){
   const box=control("div","","study-panel"),title=control("div","","hist-title"),canvas=control("canvas","","hist-canvas");box.append(title,canvas);p.root.append(box);p.studyPanels.set(r.id,{box,title,canvas});
  }
  // The chart always retains its minimum plotting height.
  const h=Math.max(35,Math.min(80,Math.floor((p.root.clientHeight-220)/Math.max(1,p.studyPanels.size+2))));
  for(const panel of p.studyPanels.values())panel.box.style.height=h+"px";
  p.studyHeight=p.studyPanels.size*h;
  const labels=results.filter(r=>!r.panel).map(r=>{const latest=r.lines[0]?.points?.at(-1)?.value;return r.label+(Number.isFinite(latest)?" "+latest.toFixed(2):r.profile?"":" —")+(r.note?" · "+r.note:"");});
  if(context.mode==="renko"&&studyList().some(a=>a.enabled))labels.push("Time-bar indicators hidden in Renko");
  const text=labels.join("  |  ");if(p.studyLegend.textContent!==text)p.studyLegend.textContent=text;
  p.studyLegend.hidden=!text;
 }
 function canvas2d(canvas){const w=canvas.clientWidth,h=canvas.clientHeight,dpr=Math.min(2,window.devicePixelRatio||1);if(!w||!h)return null;if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);}const c=canvas.getContext("2d");c.setTransform(dpr,0,0,dpr,0,0);c.clearRect(0,0,w,h);return {c,w,h};}
 function stroke(c,line,result,x,y,start,end){
  c.strokeStyle=line.color||result.color;c.lineWidth=result.width||1;c.globalAlpha=line.opacity??1;c.setLineDash((line.style||result.style)==="dashed"?[5,4]:(line.style||result.style)==="dotted"?[1,3]:[]);
  c.beginPath();let begun=false;for(const t of line.points||[]){
   if(!line.sparse&&(t.time<start||t.time>end))continue;
   const px=x(t.time),py=Number.isFinite(t.value)?y(t.value):null;
   if(!Number.isFinite(px)||!Number.isFinite(py)){begun=false;continue;}if(begun)c.lineTo(px,py);else{c.moveTo(px,py);begun=true;}
  }c.stroke();c.globalAlpha=1;c.setLineDash([]);
 }
 function draw(p,{visible,x,scale}){
  const a=canvas2d(p.studyCanvas);if(!a)return;const {c}=a,first=visible[0]?.time??0,last=visible.at(-1)?.time??0;
  if(!visible.length)return;
  c.save();c.beginPath();c.rect(0,0,scale.axis,scale.floor);c.clip();
  for(const r of p.studies||[]){if(r.panel)continue;for(const line of r.lines||[])stroke(c,line,r,x,scale.y,first,last);
   if(r.profile){const q=r.profile,start=x(q.start),end=x(q.end);if(Number.isFinite(start)&&Number.isFinite(end)&&end>=0&&start<=scale.axis){
    const left=Math.max(0,start),width=Math.max(5,Math.min(120,(end-start+20)*.45)),peak=Math.max(...q.bins.map(b=>b.volume),1);
    c.globalAlpha=.4;c.fillStyle=r.color;for(const b of q.bins){let y0=scale.y(b.high),y1=scale.y(b.low);if(Number.isFinite(y0)&&Number.isFinite(y1))c.fillRect(left,y0,b.volume/peak*width,Math.max(1,y1-y0));}
    c.globalAlpha=1;c.strokeStyle=r.color;c.lineWidth=r.width||1;let yp=scale.y(q.poc);if(Number.isFinite(yp)){c.beginPath();c.moveTo(left,yp);c.lineTo(Math.min(scale.axis,end+8),yp);c.stroke();}
   }}
  }c.restore();
  for(const r of (p.studies||[]).filter(r=>r.panel)){const item=p.studyPanels.get(r.id);if(!item)continue;const a=canvas2d(item.canvas);if(!a)continue;
   const line=r.lines[0],pts=(line?.points||[]).filter(t=>t.time>=first&&t.time<=last&&Number.isFinite(t.value));
   const lastValue=line?.points?.at(-1)?.value;item.title.textContent=r.label+" | "+(Number.isFinite(lastValue)?lastValue.toFixed(2):"N/A")+" · "+r.note;
   if(!pts.length)continue;const values=pts.map(t=>t.value);if(Number.isFinite(r.baseline))values.push(r.baseline);
   const min=Math.min(...values),max=Math.max(...values),pad=Math.max(.001,(max-min)*.1),y=v=>a.h-4-(v-min+pad)*Math.max(1,a.h-8)/(max-min+2*pad);
   a.c.save();a.c.beginPath();a.c.rect(0,0,scale.axis,a.h);a.c.clip();
   if(Number.isFinite(r.baseline)){a.c.strokeStyle=ASJRChartCore.paletteFor(prefs.theme,prefs.scheme).border;a.c.beginPath();a.c.moveTo(0,y(r.baseline));a.c.lineTo(scale.axis,y(r.baseline));a.c.stroke();}
   stroke(a.c,line,r,x,y,first,last);a.c.restore();
  }
 }
 return {open,setup,refresh,draw,cancelPick,key,studyList};
})();
