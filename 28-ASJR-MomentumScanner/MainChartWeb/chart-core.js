"use strict";
// Stateless chart primitives extracted from Institutional V1 at 7e71f4ef7411039d54d81e42d96465dde498b367.
// Browser and Node compatible; no network, DOM state, chart timers or broker actions.
const ASJRChartCore=(()=>{
const priceNumbers=new Intl.NumberFormat('en-GB',{minimumFractionDigits:2,maximumFractionDigits:2,useGrouping:true});
const precisePriceNumbers=new Intl.NumberFormat('en-GB',{minimumFractionDigits:2,maximumFractionDigits:8,useGrouping:true});
const formatPrice=(n,precise=false)=>Number.isFinite(n)?(precise===true?precisePriceNumbers:priceNumbers).format(n):'—';
const countNumbers=new Intl.NumberFormat('en-GB',{maximumFractionDigits:2,useGrouping:true});
const formatNumber=n=>Number.isFinite(n)?countNumbers.format(n):'—';
// Accept plain or correctly grouped decimal prices only; never parse a partial string.
function parsePrice(s,precise=false){s=String(s).trim();const pattern=precise===true?/^(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{1,8})?$/:/^(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{1,2})?$/;return pattern.test(s)?Number(s.replace(/,/g,'')):NaN;}
const PALETTES={
 dark:{bg:"#111315",text:"#c8d0d7",border:"#343b42",profile:"#77868b",profileBuy:"#35c77b",profileSell:"#ef6676",up:"#52c58b",down:"#e66a78",sellCell:"#38252c",buyCell:"#203a2d",neutral:"#1c2328",sellText:"#f0a0aa",buyText:"#95e0ae",pos:"#62d994",neg:"#ff8495",posBar:"#259d56",negBar:"#bd4056",unknown:"#a3abb1",outline:"#a8b4b9",historic:"#d1b879",strip:"#20262a",missing:"#353e44",missingText:"#aeb9c0",close:"#c8d6df",vwap:"#d1b879",pdh:"#e56b78",ov:"#ad86e8",va:"#619bf1",poc:"#e8cc55",rth:"#70b69a",dailyMajor:"#a855f7",dailyOvernight:"#a78bfa",dailyOpening:"#c4b5fd",weekMajor:"#eab308",weekDeveloping:"#facc15",weekLight:"#fde68a",tagText:"#111315"},
 light:{bg:"#ffffff",text:"#34424a",border:"#c6cdd1",profile:"#bdc7c6",profileBuy:"#238b50",profileSell:"#b64d55",up:"#267d48",down:"#993a45",sellCell:"#f8e4e3",buyCell:"#e0f0df",neutral:"#f3f5f4",sellText:"#8d3541",buyText:"#246b36",pos:"#146d34",neg:"#a51d31",posBar:"#219a4a",negBar:"#bc2738",unknown:"#7d8588",outline:"#7d8588",historic:"#a98435",strip:"#eef1f2",missing:"#d6dcdf",missingText:"#566168",close:"#273842",vwap:"#b28a25",pdh:"#b44b57",ov:"#8959b6",va:"#4079bd",poc:"#ac861c",rth:"#508875",dailyMajor:"#7130b5",dailyOvernight:"#8555ba",dailyOpening:"#9271c3",weekMajor:"#8c6800",weekDeveloping:"#a47c00",weekLight:"#b18c25",tagText:"#ffffff"}
};
const CANDLE_SCHEMES={
 "green-red":null, // Original theme-aware green/red.
 "white-blue":["#f2f4f5","#4289e8"],
 "purple-green":["#38b978","#a97be9"], // Legacy saved key; green bullish, purple bearish.
 "grey-white":["#8a969f","#f2f4f5"],
 "monk":["#e8c64d","#db4b51"],
 "teal-red":["#26a69a","#ef5350"],
 "orange-blue":["#f39b38","#4389db"]
};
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
function directionalColors(mode,candleScheme){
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

// Reference hierarchy is independent of candle colour schemes.
function fullLevelStyle(k,palette){
 if(["pdh","pdl"].includes(k))return {color:palette.dailyMajor,lineWidth:3,lineStyle:0};
 if(k==="poc")return {color:palette.dailyMajor,lineWidth:2,lineStyle:2,dashDot:true};
 if(["vah","val"].includes(k))return {color:palette.dailyMajor,lineWidth:1,lineStyle:2};
 if(["ovh","ovl"].includes(k))return {color:palette.dailyOvernight,lineWidth:2,lineStyle:2};
 if(["orh","orl"].includes(k))return {color:palette.dailyOpening,lineWidth:1,lineStyle:1};
 return {color:palette.dailyOvernight,lineWidth:1,lineStyle:2};
}
function weeklyLevelStyle(k,palette,previous){
 const color=previous?palette.weekMajor:palette.weekDeveloping;
 if(k==="high"||k==="low")return {color,lineWidth:previous?3:2,lineStyle:0};
 if(k==="poc_est"||k==="poc")return {color,lineWidth:2,lineStyle:2,dashDot:true};
 return {color:previous?palette.weekMajor:palette.weekLight,lineWidth:1,lineStyle:previous?2:1};
}

const nyDay=new Intl.DateTimeFormat("en-CA",{timeZone:"America/New_York",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",hourCycle:"h23"});
function sessionKey(t,future){
 const parts=Object.fromEntries(nyDay.formatToParts(new Date(t*1000)).map(p=>[p.type,p.value]));
 const today=new Date(Date.UTC(+parts.year,+parts.month-1,+parts.day));const next=new Date(Date.UTC(+parts.year,+parts.month-1,+parts.day+1));
 const boundary=future||today.getUTCDay()===0?18:20;
 return (+parts.hour>=boundary?next:today).toISOString().slice(0,10);
}

const ASJRSessionProfiles=(()=>{
 function lane(right){return Math.min(150,Math.max(34,right*.16));}
 function profiles(ctx,series,s,right,floor,colors={}){
  if(right<100||floor<40)return;
  const width=lane(right),previous=s.previous_session_profile,current=s.current_session_profile;
  const neutral=colors.profile||"#84949a";
  ctx.save();ctx.beginPath();ctx.rect(0,0,right,floor);ctx.clip();
  if(s.scanner_workspace){
   const rows=[];
   if(previous?.step>0)for(let i=0;i<(previous.rows||[]).length;i++)rows.push({left:true,low:previous.bottom+i*previous.step,step:previous.step,volume:previous.rows[i]});
   if(current?.step>0)for(const r of current.rows||[])rows.push({left:false,low:r.price-current.step/2,step:current.step,volume:r.volume});
   const peak=Math.max(1,...rows.map(r=>r.volume||0));
   for(const r of rows){if(!(r.volume>0))continue;const y0=series.priceToCoordinate(r.low),y1=series.priceToCoordinate(r.low+r.step);if(y0==null||y1==null)continue;
    const w=(width-6)*r.volume/peak;ctx.globalAlpha=.48;ctx.fillStyle=r.left?"#e8c64d":"#619bf1";ctx.fillRect(r.left?2:right-2-w,Math.min(y0,y1),w,Math.max(1,Math.abs(y0-y1)-.5));}
   ctx.restore();return;
  }
  if(previous?.rows?.length&&previous.step>0){
   const max=previous.rows.reduce((a,v)=>Math.max(a,v),1);
   for(let i=0;i<previous.rows.length;i++){
    const v=previous.rows[i];if(!(v>0))continue;
    const lo=previous.bottom+i*previous.step,hi=lo+previous.step;
    const y0=series.priceToCoordinate(lo),y1=series.priceToCoordinate(hi);
    if(y0==null||y1==null)continue;
    const h=Math.abs(y0-y1),w=(width-6)*v/max;
    ctx.globalAlpha=.66;ctx.fillStyle=neutral;ctx.fillRect(2,Math.min(y0,y1),w,Math.max(1,h-.5));
   }
  }
  const rows=current?.rows||[],bins=new Map();
  // Merge screen-neighbouring price rows when zoomed out; preserve observed volume.
  for(const r of rows){
   const y=series.priceToCoordinate(r.price);
   if(y==null||!Number.isFinite(y))continue;
   const k=Math.floor(y/5),b=bins.get(k)||{volume:0,delta:0};
   b.volume+=Number(r.volume)||0;b.delta+=Number(r.delta)||0;bins.set(k,b);
  }
  const peak=[...bins.values()].reduce((m,r)=>Math.max(m,r.volume),1);
  for(const [k,r] of bins){
   if(r.volume<=0)continue;
   const w=(width-6)*r.volume/peak;
   ctx.globalAlpha=.82;ctx.fillStyle=neutral;ctx.fillRect(right-2-w,k*5,w,4.5);
   if(r.delta){ctx.globalAlpha=1;ctx.fillStyle=r.delta>0?(colors.profileBuy||"#52b88c"):(colors.profileSell||"#d16a7a");ctx.fillRect(right-3,k*5,2,4.5);}
  }
  // Bars only: session dates and provenance belong in coverage, not the plot.
  ctx.restore();
 }
 function delta(ctx,chart,bars,right,bottom,colors={}){
  if(bottom<40||right<40)return;
  const h=24,y=bottom-h,spacing=chart.timeScale().options().barSpacing||12;
  ctx.save();ctx.beginPath();ctx.rect(0,y,right,h);ctx.clip();ctx.fillStyle=colors.strip||"#20262a";ctx.fillRect(0,y,right,h);
  const visible=[];
  for(const b of bars||[]){const x=chart.timeScale().timeToCoordinate(b.time);if(x!=null&&x>=0&&x<=right)visible.push({x,b});}
  const max=visible.reduce((m,v)=>Math.max(m,Math.abs(v.b.delta||0)),1),w=Math.max(1,Math.min(70,spacing-2));
  for(const {x,b} of visible){
   const v=b.delta;
   if(v==null){ctx.fillStyle=colors.missing||"#353e44";ctx.fillRect(x-w/2,y+3,w,18);continue;}
   const bh=Math.max(1,Math.abs(v)/max*10);
   ctx.fillStyle=v>=0?(colors.posBar||"#35a678"):(colors.negBar||"#bb526e");
   ctx.fillRect(x-w/2,y+12-(v>=0?bh:0),w,bh);
   if(w>=34){ctx.font="9px system-ui";ctx.textAlign="center";ctx.textBaseline="top";ctx.fillStyle=colors.text||"#c8d0d7";ctx.fillText((v>0?"+":"")+formatNumber(Math.round(v)),x,y+2,w-2);}
  }
  ctx.restore();
 }
 return {lane,profiles,delta};
})();

const ASJRLabels=(()=>{
 function pack(items,top,bottom,gap=18){
  const a=items.slice().sort((a,b)=>a.y-b.y).map(v=>({...v,cy:v.y}));
  if(!a.length)return a;
  gap=Math.min(gap,(bottom-top)/Math.max(1,a.length-1));
  a[0].cy=Math.max(top,a[0].y);
  for(let i=1;i<a.length;i++)a[i].cy=Math.max(a[i].y,a[i-1].cy+gap);
  a[a.length-1].cy=Math.min(bottom,a[a.length-1].cy);
  for(let i=a.length-2;i>=0;i--)a[i].cy=Math.min(a[i].cy,a[i+1].cy-gap);
  return a;
 }
 function remaining(s,tf,now){
  if(s.timeframe>=1440)return null;
  const b=s.bars?.at(-1);
  if(!b||!["RECEIVING","WAITING / STALE","DEMO"].includes(s.status)||!Number.isFinite(s.age)||s.age>30||!s.last_ts)return null;
  const start=Math.floor(now/tf)*tf;
  if(b.time!==start||s.last_ts<start||s.last_ts>now+5)return null;
  const sec=Math.max(0,Math.ceil(start+tf-now));
  return String(Math.floor(sec/60)).padStart(2,"0")+":"+String(sec%60).padStart(2,"0");
 }
 function draw(ctx,chart,series,s,refs,right,bottom,tf){
  if(bottom<40||right<120)return;
  const b=s.bars?.at(-1),timer=remaining(s,tf,Date.now()/1000);
  const items=refs.map(r=>({...r,y:series.priceToCoordinate(r.price)}));
  const markPrice=s.scanner_workspace&&Number.isFinite(s.scanner_mark)?s.scanner_mark:b?.close;
  const py=Number.isFinite(markPrice)?series.priceToCoordinate(markPrice):null;
  if(!s.scanner_workspace&&py!=null&&py>=0&&py<=bottom)items.push({name:timer||"LAST",price:markPrice,y:py,color:"#c4c8cc",current:true});
  const labels=pack(items.filter(r=>r.y!=null&&r.y>=0&&r.y<=bottom),10,bottom-10,19);
  ctx.save();ctx.globalAlpha=1;ctx.font="11px system-ui";ctx.textBaseline="middle";
  const edge=right-5;
  for(const r of labels){
   const text=r.current?r.name+"  "+formatPrice(r.price):r.name;
   const width=ctx.measureText(text).width+10;
   const left=edge-width;
   ctx.strokeStyle=r.color;ctx.globalAlpha=.7;ctx.lineWidth=1;ctx.beginPath();
   ctx.moveTo(edge-4,r.y);ctx.lineTo(left-9,r.y);ctx.lineTo(left-3,r.cy);ctx.lineTo(left,r.cy);ctx.stroke();
   ctx.globalAlpha=1;ctx.fillStyle="#181b1e";ctx.fillRect(left,r.cy-8,width,16);
   ctx.fillStyle=r.color;ctx.textAlign="right";ctx.fillText(text,edge-5,r.cy);
  }
  ctx.restore();
 }
 return {pack,remaining,draw};
})();

const ASJRChartModes=(()=>{
 const modes=["normal","footprint","balloon","line","renko"];
 const defaultBrick=s=>s==="MES"?2:s==="MNQ"?10:.5;
 function brickTicks(value,tick){
  const n=Number(value);
  return Number.isFinite(n)&&n>=tick&&n<=10000?Math.max(1,Math.round(n/tick)):Math.round(2/tick);
 }
 function reversalBoxes(value){const n=Number(value);return Number.isInteger(n)&&n>=1&&n<=5?n:2;}
 // Configurable reversal threshold (traditional two-box by default), derived ONLY from completed source closes.
 // Display indices are deliberately separate from exchange timestamps.
 function renko(bars,tf,brick,tick,now,reversal=2){
  const size=brickTicks(brick,tick),boxes=reversalBoxes(reversal),out=[];
  let level=null,direction=0,sequence=0;
  const push=(o,c,sourceTime)=>{
   out.push({time:1000000000+sequence++,sourceTime,open:o*tick,close:c*tick,high:Math.max(o,c)*tick,low:Math.min(o,c)*tick});
   if(out.length>8000)out.splice(0,4000);
  };
  for(const b of bars||[]){
   if(!Number.isFinite(b.time)||!Number.isFinite(b.close)||b.time+tf>now)continue;
   const p=Math.round(b.close/tick);
   if(level===null){level=Math.floor(p/size)*size;continue;}
   // Limit pathological data or extremely small brick settings.
   if(Math.abs(p-level)>size*4000){level=Math.floor(p/size)*size;direction=0;out.length=0;continue;}
   if(direction<=0&&p>=level+(direction<0?boxes:1)*size){
    const o=level+(direction<0&&boxes>1?size:0);
    push(o,o+size,b.time+tf);level=o+size;direction=1;
   }else if(direction>=0&&p<=level-(direction>0?boxes:1)*size){
    const o=level-(direction>0&&boxes>1?size:0);
    push(o,o-size,b.time+tf);level=o-size;direction=-1;
   }
   while(direction>0&&p>=level+size){push(level,level+size,b.time+tf);level+=size;}
   while(direction<0&&p<=level-size){push(level,level-size,b.time+tf);level-=size;}
  }
  return out.slice(-4000);
 }
 return {modes,defaultBrick,brickTicks,reversalBoxes,renko};
})();

const ASJRVP=(()=>{
 const qty=n=>Number.isFinite(n)?n.toLocaleString("en-GB",{maximumFractionDigits:2}):"—";
 const price=formatPrice;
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
 return {totals,ranges,nodes};
})();

// Optional analysis: observed footprint bins only, no additional feeds or fabricated volume.
const analysis=(()=>{
 const finite=Number.isFinite,keys=["tickVP","imbalance","cvd","nodes","splitVP","stats","candidates","largeTrades"],barMemo=new WeakMap(),statsMemo=new WeakMap(),stateMemo=new WeakMap();
 function stats(b){
  if(!b||typeof b!=="object")return null;
  if(statsMemo.has(b))return statsMemo.get(b);
  const t=ASJRVP.totals(b);if(!t||t.volume<=0){statsMemo.set(b,null);return null;}
  const known=t.buy+t.sell;
  const value={...t,deltaPct:known?100*t.delta/known:null,ratio:t.sell>0?t.buy/t.sell:null,oneSided:t.sell===0&&t.buy>0,coverage:finite(b.volume)&&b.volume>0?100*t.volume/b.volume:null};
  statsMemo.set(b,value);return value;
 }
 function features(b,bin,min,closed){
  const old=barMemo.get(b),key=bin+"/"+min+"/"+closed;if(old?.key===key)return old.result;
  const t=stats(b),out={stack:new Map(),candidate:[],stats:t};
  if(t&&Number.isInteger(bin)&&bin>0){
   const rows=[...t.rows].sort((a,b)=>a.cents-b.cents),map=new Map(rows.map(r=>[r.cents,r]));
   for(const side of ["buy","sell"]){
    let run=[],prev=null;
    const flush=()=>{if(run.length>=3)for(const n of run)out.stack.set(n,side);run=[];};
    for(const r of rows){
     const other=map.get(r.cents+(side==="buy"?-bin:bin)),opp=side==="buy"?"sell":"buy";
     // Require observed adjacent level and nonzero opposing volume; absent is not zero.
     if(prev!==null&&r.cents!==prev+bin)flush();
     if(other&&other[opp]>0&&r[side]>=min&&r[side]>=3*other[opp]&&r.unknown===0&&other.unknown===0)run.push(r.cents);else flush();
     prev=r.cents;
    }flush();
   }
   // Conservative closed-bar candidates, never trade instructions. Require near-complete captured volume.
   const range=b.high-b.low,lo=rows[0],hi=rows.at(-1),nearLow=lo&&Math.abs(lo.cents/100-b.low)<=bin/100,nearHigh=hi&&Math.abs(hi.cents/100-b.high)<=bin/100;
   if(closed&&range>0&&t.coverage>=99&&t.coverage<=101&&t.unknown===0&&rows.length>=3){
    if(nearLow&&lo.sell>=min&&lo.sell>=3*Math.max(1,lo.buy)&&(b.close-b.low)/range>=.65)out.candidate.push("Abs? low");
    if(nearHigh&&hi.buy>=min&&hi.buy>=3*Math.max(1,hi.sell)&&(b.high-b.close)/range>=.65)out.candidate.push("Abs? high");
    const vol=r=>r.buy+r.sell+r.unknown;
    if(nearLow&&rows[1].cents===lo.cents+bin&&vol(rows[1])>=min&&vol(lo)>0&&vol(lo)<=.25*vol(rows[1])&&(b.close-b.low)/range>=.65)out.candidate.push("Exh? low");
    if(nearHigh&&rows.at(-2).cents===hi.cents-bin&&vol(rows.at(-2))>=min&&vol(hi)>0&&vol(hi)<=.25*vol(rows.at(-2))&&(b.high-b.close)/range>=.65)out.candidate.push("Exh? high");
   }
  }
  barMemo.set(b,{key,result:out});return out;
 }
 function profileLevels(rows){
  const sorted=rows.filter(r=>finite(r.price)&&finite(r.volume)&&r.volume>0).sort((a,b)=>a.price-b.price);
  if(!sorted.length)return null;
  const total=sorted.reduce((s,r)=>s+r.volume,0);
  let p=0;for(let i=1;i<sorted.length;i++)if(sorted[i].volume>sorted[p].volume)p=i;
  let l=p,h=p,sum=sorted[p].volume;
  while(sum<.7*total&&(l>0||h<sorted.length-1)){
   if(h===sorted.length-1||(l>0&&sorted[l-1].volume>=sorted[h+1].volume))sum+=sorted[--l].volume;else sum+=sorted[++h].volume;
  }
  return {poc:sorted[p].price,val:sorted[l].price,vah:sorted[h].price,total};
 }
 function loadedProfile(s,day){
  const session=s.session_levels?.[day],start=session?.start,end=session?.asof??session?.end;
  if(!finite(start)||!finite(end))return null;
  const bins=new Map();let count=0,expectedVolume=0,capturedVolume=0;
  const secs=Number(s.timeframe)*60;
  for(const b of s.bars||[]){
   // Never attribute a bar crossing a session boundary to the wrong date.
   if(!finite(b.time)||b.time<start||b.time>=end||b.time+secs>session.end)continue;
   if(finite(b.volume)&&b.volume>=0)expectedVolume+=b.volume;
   const t=stats(b);if(!t)continue;count++;capturedVolume+=t.volume;
   for(const r of t.rows){const v=bins.get(r.cents)||{price:r.cents/100,buy:0,sell:0,unknown:0};for(const k of ["buy","sell","unknown"])v[k]+=r[k];bins.set(r.cents,v);}
  }
  const rows=[...bins.values()].map(r=>({...r,volume:r.buy+r.sell+r.unknown,delta:r.buy-r.sell})).sort((a,b)=>a.price-b.price);
  return {day,rows,levels:profileLevels(rows),coverage:"loaded captured bins; partial",count,expectedVolume,capturedVolume};
 }
 function profiles(s,day){
  let cache=stateMemo.get(s);if(!cache){cache={profiles:new Map()};stateMemo.set(s,cache);}
  if(cache.profiles.has(day))return cache.profiles.get(day);
  const prior=s.session_levels?.[day]?.prior_day|| (day===s.reference_target_day?s.reference_day:null);
  const raw=s.current_session_profile;
  const current=raw?.day===day&&Array.isArray(raw.rows)?{...raw,levels:profileLevels(raw.rows),coverage:"captured/recovered bins; not certified"}:loadedProfile(s,day);
  const result={current,prior:prior?loadedProfile(s,prior):null};
  if(cache.profiles.size>=4)cache.profiles.clear();cache.profiles.set(day,result);return result;
 }
 function cvd(s){
  let cache=stateMemo.get(s);if(!cache){cache={profiles:new Map()};stateMemo.set(s,cache);}if(cache.cvd)return cache.cvd;
  let day=null,sum=0,partial=false,last=null;const out=[];
  for(const b of s.bars||[]){
   if(!finite(b.time))continue;
   const d=sessionKey(b.time,s.volume_unit==="contracts");if(d!==day){day=d;sum=0;partial=false;last=null;}
   const session=s.session_levels?.[d],seconds=Number(s.timeframe)*60;
   const crosses=session&&finite(session.end)&&b.time+seconds>session.end;
   const t=crosses?null:stats(b);const gap=last!==null&&b.time-last>seconds;last=b.time;
   if(gap||!t||t.coverage===null||Math.abs(t.coverage-100)>1||t.unknown>0)partial=true;
   if(t)sum+=t.delta;
   out.push({time:b.time,day,value:t?sum:null,partial,break:gap||!t});
  }cache.cvd=out;return out;
 }
 return {keys,stats,features,profileLevels,loadedProfile,profiles,cvd};
})();
 function paletteFor(theme,scheme){
  return directionalColors(Object.hasOwn(PALETTES,theme)?theme:"dark",Object.hasOwn(CANDLE_SCHEMES,scheme)?scheme:"green-red");
 }
 function levels(s){
  const refs=s.reference_levels||{};if(s.session_levels)return Object.fromEntries(Object.entries(refs).filter(([,v])=>Number.isFinite(v)));const fixed=Number.isFinite(refs.poc_est);
  const result=fixed?{vah_est:refs.vah_est,val_est:refs.val_est,poc_est:refs.poc_est}:s.reference_target_day?{}:{...(s.levels||{})};
  for(const k of ["pdh","pdl","ovh","ovl","orh","orl","rthh","rthl"])if(Number.isFinite(refs[k]))result[k]=refs[k];
  return Object.fromEntries(Object.entries(result).filter(([,v])=>Number.isFinite(v)));
 }
 function weekKey(day){
  if(typeof day!=="string"||!/^\d{4}-\d{2}-\d{2}$/.test(day))return null;
  const d=new Date(day+"T00:00:00Z");if(!Number.isFinite(d.getTime()))return null;
  d.setUTCDate(d.getUTCDate()-(d.getUTCDay()+6)%7);return d.toISOString().slice(0,10);
 }
 function sessionScope(s,t){
  if(!s?.session_levels)return s;
  const day=typeof t==="string"?t:Number.isFinite(t)?sessionKey(t,s.volume_unit==="contracts"):s.reference_target_day;
  const set=s.session_levels[day];
  return {...s,reference_target_day:day,reference_day:set?.prior_day,reference_levels:set?.levels||{},reference_provisional:set?.provisional||[],session_summary:set||null,opening_range_minutes:set?.opening_range_minutes||15};
 }
 function referenceLabels(s,palette){
  // Daily = one session reference set. Developing D0 profile remains in data
  // for review/optional analysis, but is not a second default reference overlay.
  if(s.scanner_workspace)return (s.session_summary?.scanner_levels||[]).filter(r=>Number.isFinite(r.price));
  const daily=new Set(["pdh","pdl","ovh","ovl","orh","orl","d1_poc_est","d1_vah_est","d1_val_est","poc_est","vah_est","val_est","poc","vah","val","rthh","rthl"]);
  const all=levels(s),sessionProfile=Object.keys(all).some(k=>/^d1_(poc|vah|val)_est$/.test(k));
  return Object.entries(all).filter(([label])=>daily.has(label)&&(!sessionProfile||! /^(poc|vah|val)(_est)?$/.test(label))).map(([label,price])=>{
   const key=label.replace("_est","").replace(/^d[01]_/,""),prefix=label.startsWith("d1_")?"D-1 ":label.startsWith("d0_")?"D0 ":"",name=key==="rthh"?"RTH H":key==="rthl"?"RTH L":(key==='orh'||key==='orl')&&s.opening_range_minutes?key.toUpperCase()+' '+s.opening_range_minutes+'m':label.endsWith("_est")?key.toUpperCase()+" ~":key.toUpperCase();
   return {price,name:prefix+name+((s.reference_provisional||[]).includes(label)?" *":""),...fullLevelStyle(key,palette)};
  });
 }
 function weeklyLabels(s,palette){
  const w=s.weekly_levels?.[weekKey(s.reference_target_day)];
  if(!w)return [];
  const out=[];
  for(const [prefix,group] of [["W0",w.current],["W-1",w.previous]]){
   for(const [k,price] of Object.entries(group?.levels||{})){
    if(!Number.isFinite(price))continue;
    const name=prefix+" "+k.replace("_est","").toUpperCase()+(k.endsWith("_est")?" ~":"")+(group.provisional?" *":"");
    out.push({price,name,...weeklyLevelStyle(k,palette,prefix==="W-1")});
   }
  }
  return out;
 }
 function capturedVWAP(s){
  if(s.timeframe>=1440)return [];
  if(Array.isArray(s.vwap_points))return s.vwap_points.filter(p=>Number.isFinite(p.time)&&Number.isFinite(p.vwap));
  let day=null,pv=0,vol=0,mean=0,m2=0;
  return (s.bars||[]).filter(b=>Number.isFinite(b.time)).map(b=>{
   const key=sessionKey(b.time,s.volume_unit==="contracts");
   if(key!==day){day=key;pv=0;vol=0;mean=0;m2=0;}
   for(const r of b.footprint||[]){const size=(Number(r.buy)||0)+(Number(r.sell)||0)+(Number(r.unknown)||0);if(size>0&&Number.isFinite(size)&&Number.isFinite(r.cents)){const price=r.cents/100,d=price-mean;vol+=size;pv+=price*size;mean+=d*size/vol;m2+=size*d*(price-mean);}}
   const vwap=vol?pv/vol:null,sigma=vol?Math.sqrt(Math.max(0,m2/vol)):null;return {time:b.time,close:b.close,vwap,day,sigma,upper1:vol?vwap+sigma:null,lower1:vol?vwap-sigma:null,upper2:vol?vwap+2*sigma:null,lower2:vol?vwap-2*sigma:null};
  });
 }
 function mark(s,now=Date.now()/1000){
  const price=s.scanner_workspace&&Number.isFinite(s.scanner_mark)?s.scanner_mark:s.bars?.at(-1)?.close;
  if(!Number.isFinite(price))return null;
  const fresh=s.status==="RECEIVING"&&!s.demo&&Number.isFinite(s.age)&&s.age<=30&&Number.isFinite(s.last_ts)&&now-s.last_ts<=30&&s.last_ts<=now+5;
  if(s.scanner_workspace)return {price,fresh:Number.isFinite(s.scanner_mark),label:Number.isFinite(s.scanner_mark)?"L1":"CLOSE"};
  return {price,fresh,label:fresh?ASJRLabels.remaining(s,Number(s.timeframe||s.chart_tf||5)*60,now)||"LAST":"STALE"};
 }
 return {formatPrice,formatNumber,parsePrice,paletteFor,levels,referenceLabels,weeklyLabels,weekKey,sessionScope,capturedVWAP,mark,contrast,sessionKey,profiles:ASJRSessionProfiles,labels:ASJRLabels,modes:ASJRChartModes,vp:ASJRVP,analysis};
})();
if(typeof module!=="undefined")module.exports=ASJRChartCore;

