"use strict";
// Read-only chart studies. No broker commands and no invented missing trades.
const ASJRIndicators=(()=>{
 const finite=Number.isFinite;
 const clamp=(n,a,b,d)=>Number.isFinite(Number(n))?Math.max(a,Math.min(b,Number(n))):d;
 const integer=(n,a,b,d)=>Math.round(clamp(n,a,b,d));
 const types={ma:"Moving Average",bb:"Bollinger Bands",avwap:"Anchored VWAP",rvol:"Relative Volume",rs:"Relative Strength",zigzag:"ZigZag",frvp:"Fixed Range Volume Profile",dpoc:"Developing POC",ribbon:"EMA Ribbon",pivot:"Pivot Points"};
 const defaults={ma:{method:"EMA",period:21},bb:{period:20,deviation:2},avwap:{},rvol:{period:20},rs:{period:20,benchmark:"SPY"},zigzag:{threshold:1,unit:"percent"},frvp:{bins:48},dpoc:{step:.25,scope:"session"},ribbon:{periods:"9,21,50,100,200"},pivot:{periodKind:"daily"}};
 const defaultColors={ma:"#e8c64d",bb:"#26a69a",avwap:"#d1b879",rvol:"#38b978",rs:"#4289e8",zigzag:"#a97be9",frvp:"#77868b",dpoc:"#e8cc55",ribbon:"#4289e8",pivot:"#b995ee"};
 function periods(v){return [...new Set(String(v??"").split(",").map(x=>Number(x.trim())).filter(n=>Number.isInteger(n)&&n>=1&&n<=500))].slice(0,10);}
 function normalize(o){
  if(!o||!Object.hasOwn(types,o.type))return null;
  const d=defaults[o.type],a={...d,...o};
  a.id=String(o.id||o.type).slice(0,100);a.enabled=o.enabled!==false;a.color=/^#[0-9a-f]{6}$/i.test(o.color||"")?o.color:defaultColors[o.type];
  a.width=integer(o.width,1,4,1);a.style=["solid","dashed","dotted"].includes(o.style)?o.style:"solid";
  if(d.period!=null)a.period=integer(o.period,1,500,d.period);
  if(o.type==="ma")a.method=["SMA","EMA","WMA","RMA"].includes(o.method)?o.method:"EMA";
  if(o.type==="bb")a.deviation=clamp(o.deviation,.1,10,2);
  if(o.type==="rs")a.benchmark=o.benchmark==="QQQ"?"QQQ":"SPY";
  if(o.type==="zigzag"){a.unit=o.unit==="price"?"price":"percent";a.threshold=clamp(o.threshold,.01,10000,1);}
  if(o.type==="frvp")a.bins=integer(o.bins,8,100,48);
  if(o.type==="dpoc"){a.step=clamp(o.step,.01,10000,.25);a.scope=o.scope==="range"?"range":"session";}
  if(o.type==="ribbon"){const ps=periods(o.periods);a.periods=(ps.length?ps:periods(d.periods)).join(",");}
  if(o.type==="pivot")a.periodKind=o.periodKind==="weekly"?"weekly":"daily";
  const anchors={};if(o.anchors&&typeof o.anchors==="object")for(const [key,v] of Object.entries(o.anchors).slice(-100))if(v&&finite(v.start))anchors[key]={start:v.start,end:finite(v.end)?v.end:null};
  a.anchors=anchors;return a;
 }
 function list(v){return Array.isArray(v)?v.map(normalize).filter(Boolean).slice(0,30):[];}
 function average(values,n,method="SMA"){
  const out=Array(values.length).fill(null);let run=0,weighted=0,count=0,previous=null;
  for(let i=0;i<values.length;i++){let v=values[i];if(!finite(v)){run=0;weighted=0;count=0;previous=null;continue;}
   count++;
   if(count<=n){run+=v;weighted+=count*v;if(count<n)continue;previous=run/n;}
   else if(method==="EMA"||method==="RMA")previous+= (v-previous)*(method==="EMA"?2/(n+1):1/n);
   else{weighted+=n*v-run;run+=v-values[i-n];previous=run/n;}
   out[i]=method==="WMA"?weighted/(n*(n+1)/2):previous;
  }return out;
 }
 function bollinger(values,n,m){
  const mid=average(values,n),upper=[],lower=[];
  // Stable centered variance; deliberately require all n observed values.
  for(let i=0;i<values.length;i++){if(!finite(mid[i])){upper.push(null);lower.push(null);continue;}
   let ss=0;for(let j=i-n+1;j<=i;j++)ss+=(values[j]-mid[i])**2;
   const sd=Math.sqrt(ss/n)*m;upper.push(mid[i]+sd);lower.push(mid[i]-sd);
  }return {mid,upper,lower};
 }
 function anchoredVwap(bars,start){let pv=0,v=0;return bars.map(b=>{if(!finite(start)||b.time<start||!finite(b.volume)||b.volume<0)return null;const q=b.volume;pv+=(b.high+b.low+b.close)/3*q;v+=q;return v>0?pv/v:null;});}
 function rvol(bars,n){const v=bars.map(b=>finite(b.volume)&&b.volume>=0?b.volume:null),avg=average(v,n);return v.map((x,i)=>finite(x)&&i>0&&finite(avg[i-1])&&avg[i-1]>0?x/avg[i-1]:null);}
 function strength(bars,bench,n){const map=new Map((bench||[]).filter(b=>finite(b.time)&&finite(b.close)&&b.close>0).map(b=>[b.time,b.close]));return bars.map((b,i)=>{if(i<n)return null;const a=bars[i-n],x=map.get(b.time),y=map.get(a.time);return b.close>0&&a.close>0&&x>0&&y>0?100*(b.close/a.close)/(x/y):null;});}
 function zigzag(bars,threshold,unit,cutoff,tf){
  const out=[];let pivot=null,edge=null,dir=0;
  const distance=p=>unit==="price"?threshold:Math.abs(p)*threshold/100;
  for(const b of bars){if(b.partial||!finite(b.close)||(finite(cutoff)&&b.time+tf*60>cutoff))continue;
   const q={time:b.time,value:b.close};if(!pivot){pivot=edge=q;continue;}
   if(dir===0){if(Math.abs(q.value-pivot.value)>=distance(pivot.value)){dir=q.value>pivot.value?1:-1;out.push(pivot);edge=q;}continue;}
   if((q.value-edge.value)*dir>=0){edge=q;continue;}
   if(Math.abs(q.value-edge.value)>=distance(edge.value)){out.push(edge);pivot=edge;edge=q;dir=-dir;}
  }return out;
 }
 function addVolume(bins,b,origin,step,maxBins=1024){
  if(!finite(b.volume)||b.volume<=0||!finite(b.low)||!finite(b.high)||b.high<b.low)return true;
  const first=Math.floor((b.low-origin)/step),last=Math.floor((b.high-origin)/step);
  if(last-first>maxBins)return false;
  if(first===last){bins.set(first,(bins.get(first)||0)+b.volume);return true;}
  const range=b.high-b.low;
  for(let i=first;i<=last;i++){let overlap=Math.max(0,Math.min(b.high,origin+(i+1)*step)-Math.max(b.low,origin+i*step));if(overlap>0)bins.set(i,(bins.get(i)||0)+b.volume*overlap/range);}
  return true;
 }
 function peak(bins){let k=null,v=0;for(const [i,q] of bins)if(q>v||(q===v&&i<k)){k=i;v=q;}return k;}
 function rangeProfile(bars,start,end,count){
  if(!finite(start)||!finite(end)||end<start)return null;const rows=bars.filter(b=>b.time>=start&&b.time<=end&&finite(b.volume)&&b.volume>0);
  if(!rows.length)return null;let low=Infinity,high=-Infinity;for(const b of rows){low=Math.min(low,b.low);high=Math.max(high,b.high);}
  const step=Math.max(.01,Math.ceil((high-low)/count/.01)*.01),origin=Math.floor(low/step)*step,bins=new Map();
  for(const b of rows)if(!addVolume(bins,b,origin,step,1000))return null;
  const p=peak(bins);if(p===null)return null;
  return {start,end,step,poc:origin+(p+.5)*step,bins:[...bins].map(([i,volume])=>({low:origin+i*step,high:origin+(i+1)*step,volume})).sort((a,b)=>a.low-b.low)};
 }
 function developing(bars,step,scope,start,end){let bins=new Map(),day=null,invalid=false;
  return bars.map(b=>{if(scope==="range"&&(!finite(start)||!finite(end)||b.time<start||b.time>end))return null;
   const d=b.period_day||new Date(b.time*1000).toISOString().slice(0,10);if(scope==="session"&&day!==d){day=d;bins=new Map();invalid=false;}
   if(!addVolume(bins,b,0,step,1024)||bins.size>10000)invalid=true;
   if(invalid)return null;const k=peak(bins);return k===null?null:(k+.5)*step;});
 }
 function week(day){const x=new Date(day+"T00:00:00Z");if(!finite(x.getTime()))return "";x.setUTCDate(x.getUTCDate()-(x.getUTCDay()+6)%7);return x.toISOString().slice(0,10);}
 function pivots(bars,daily,kind){
  const ds=(daily||[]).filter(b=>b.day&&finite(b.high)&&finite(b.low)&&finite(b.close)).sort((a,b)=>a.day.localeCompare(b.day));
  const cache=new Map(),values={P:[],R1:[],S1:[],R2:[],S2:[]};
  for(const b of bars){const d=b.period_day||new Date(b.time*1000).toISOString().slice(0,10);let p=cache.get(d);
   if(!cache.has(d)){let rows;if(kind==="weekly"){const w=new Date(week(d)+"T00:00:00Z");w.setUTCDate(w.getUTCDate()-7);const prev=w.toISOString().slice(0,10);rows=ds.filter(x=>week(x.day)===prev);}else rows=ds.filter(x=>x.day<d).slice(-1);
    if(rows.length){let h=Math.max(...rows.map(x=>x.high)),l=Math.min(...rows.map(x=>x.low)),c=rows.at(-1).close,q=(h+l+c)/3;p={P:q,R1:2*q-l,S1:2*q-h,R2:q+(h-l),S2:q-(h-l)};}else p=null;cache.set(d,p);
   }for(const k of Object.keys(values))values[k].push(p?.[k]??null);
  }return values;
 }
 function points(bars,values){return bars.map((b,i)=>({time:b.time,value:values[i]}));}
 function label(a){return a.type==="ma"?a.method+" "+a.period:a.type==="bb"?"BB "+a.period+", "+a.deviation:a.type==="ribbon"?"EMA Ribbon "+a.periods:a.type==="rs"?"RS / "+a.benchmark+" "+a.period:a.type==="rvol"?"RVOL "+a.period:types[a.type];}
 function compute(a,bars,context){
  const close=bars.map(b=>b.close),anchor=a.anchors[context.anchorKey]||{},result={id:a.id,label:label(a),type:a.type,color:a.color,width:a.width,style:a.style,lines:[],panel:false,note:""};
  const line=(name,v,color=a.color,options={})=>result.lines.push({name,color,points:points(bars,v),...options});
  switch(a.type){
   case "ma":line(result.label,average(close,a.period,a.method));break;
   case "bb":{const v=bollinger(close,a.period,a.deviation);line("Upper",v.upper);line("Middle",v.mid,a.color,{style:"dashed"});line("Lower",v.lower);break;}
   case "avwap":line(result.label,anchoredVwap(bars,anchor.start));result.note=finite(anchor.start)?"OHLCV estimate":"Select anchor candle";break;
   case "rvol":result.panel=true;line(result.label,rvol(bars,a.period));result.baseline=1;result.note="vs prior "+a.period+" bars";break;
   case "rs":result.panel=true;line(result.label,strength(bars,context.benchmarks?.[a.benchmark],a.period));result.baseline=100;result.note=context.benchmarks?.[a.benchmark]?.length?"Matched cached bars · 100 baseline":"N/A — load "+a.benchmark+" to fill its cache";break;
   case "zigzag":result.lines.push({name:result.label,color:a.color,points:zigzag(bars,a.threshold,a.unit,context.cutoff,context.tf),sparse:true});result.note="Confirmed close swings";break;
   case "frvp":result.profile=rangeProfile(bars,anchor.start,anchor.end,a.bins);result.note=result.profile?"Estimated OHLCV profile":"Select start and end candle";break;
   case "dpoc":line(result.label,developing(bars,a.step,a.scope,anchor.start,anchor.end));result.note="Estimated OHLCV "+a.scope;break;
   case "ribbon":for(const [i,n] of periods(a.periods).entries())line("EMA "+n,average(close,n,"EMA"),a.color,{opacity:Math.max(.35,1-i*.12)});break;
   case "pivot":{const v=pivots(bars,context.daily,a.periodKind);for(const k of Object.keys(v))line(k,v[k],a.color,{style:k==="P"?a.style:"dashed"});result.note="Previous cached RTH "+a.periodKind;break;}
  }
  return result;
 }
 return {types,normalize,list,periods,average,bollinger,anchoredVwap,rvol,strength,zigzag,rangeProfile,developing,pivots,compute,label};
})();
if(typeof module!=="undefined")module.exports=ASJRIndicators;
