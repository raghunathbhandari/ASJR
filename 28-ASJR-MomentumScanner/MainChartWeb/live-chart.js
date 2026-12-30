"use strict";
// Exact-minute reconciliation: an authoritative completed historical minute replaces live OHLCV
// only for that minute. A later cached bar must never erase an uncovered earlier live minute.
const ASJRLiveChart=(()=>{
 function lowerBound(rows,t){let lo=0,hi=rows.length;while(lo<hi){const i=(lo+hi)>>>1;if(rows[i].time<t)lo=i+1;else hi=i;}return lo;}
 function merge(data,minuteBars,rows,rth){
  const bars=(data.bars||[]).map(b=>({...b})),byTime=new Map(bars.map(b=>[b.time,b]));
  const history=(minuteBars||[]).slice().sort((a,b)=>a.time-b.time),covered=new Set(history.map(b=>b.time));
  const tf=String(data.timeframe),seconds=Number(tf)*60,delta=new Map(),uncovered=new Map(),bucketTimes=new Set(byTime.keys());
  for(const row of rows||[]){
   if(rth&&!row.rth)continue;
   const t=row.buckets?.[tf];if(!Number.isFinite(t))continue;
   bucketTimes.add(t);
   const d=delta.get(t)||{buy:0,sell:0,unknown:0};d.buy+=row.buy;d.sell+=row.sell;d.unknown+=row.unknown;delta.set(t,d);
   if(covered.has(row.time)||byTime.get(t)?.source==="daily-cache")continue;
   if(!uncovered.has(t))uncovered.set(t,new Map());
   uncovered.get(t).set(row.time,row);
  }
  const times=[...bucketTimes].sort((a,b)=>a-b),next=new Map(times.map((t,i)=>[t,Math.min(t+seconds,times[i+1]??Infinity)]));
  for(const [t,live] of uncovered){
   // Existing history defines all completed portions. Rebuild only affected buckets
   // chronologically, respecting the next session-aligned bucket boundary.
   const end=next.get(t),start=lowerBound(history,t),parts=[];
   for(let i=start;i<history.length&&history[i].time<end;i++)parts.push(history[i]);
   const historicalCount=parts.length;
   for(const row of live.values())if(row.time>=t&&row.time<end)parts.push(row);
   parts.sort((a,b)=>a.time-b.time);
   if(!parts.length)continue;
   byTime.set(t,{time:t,open:parts[0].open,high:Math.max(...parts.map(x=>x.high)),low:Math.min(...parts.map(x=>x.low)),close:parts.at(-1).close,volume:parts.reduce((v,x)=>v+x.volume,0),period_day:parts[0].period_day,period_key:tf==="1440"?parts[0].period_day:undefined,source:historicalCount?"mixed":"live",partial:true});
  }
  const output=[...byTime.values()];
  for(const b of output){const d=delta.get(b.time);b.delta=d&&d.buy+d.sell>0?d.buy-d.sell:null;b.classified=d?d.buy+d.sell:0;b.unknown=d?.unknown??0;}
  return output.sort((a,b)=>a.time-b.time);
 }
 // Each marker is an actual observed trade print, not a candle total or inferred order.
 function tradeMarkers(prints,rows,tf,rth,min){
  const lookup=new Map(rows.map(r=>[r.time,r]));
  const out=[];
  for(const t of prints){
   if(!Number.isFinite(t.time)||!Number.isFinite(t.price)||t.price<=0||!Number.isFinite(t.size)||t.size<min)continue;
   const r=lookup.get(Math.floor(t.time/60)*60),bucket=r?.buckets?.[String(tf)];
   if(!r||(rth&&!r.rth)||!Number.isFinite(bucket))continue;
   out.push({...t,bucket});
  }
  return out;
 }
 function tradeRadius(size,min,maxRadius){
  return Math.min(maxRadius,Math.max(3,maxRadius*.45*Math.sqrt(size/Math.max(1,min))));
 }
 // Display only; no order command uses this value.
 function orderPnlText(d,price,mark,source){
  const basis=d.closePosition?(d.entryReference>0?d.entryReference:d.price):d.entryReference;
  const value=d.closePosition?mark:price;
  if(!Number.isFinite(value)||value<=0||!Number.isFinite(basis)||basis<=0||!Number.isFinite(d.quantity)||d.quantity<=0||![-1,1].includes(d.side))return null;
  const diff=d.side*(value-basis),amount=diff*d.quantity,pct=diff/basis*100;
  const signed=(v,prefix,suffix)=>(v<0?"−":"+")+prefix+Math.abs(v).toFixed(2)+suffix;
  return signed(amount,"$","")+" | "+signed(pct,"","%")+(d.closePosition&&["LAST","CLOSE"].includes(source)?" | "+source:"");
 }
 return {merge,tradeMarkers,tradeRadius,orderPnlText};
})();
if(typeof module!=="undefined")module.exports=ASJRLiveChart;
