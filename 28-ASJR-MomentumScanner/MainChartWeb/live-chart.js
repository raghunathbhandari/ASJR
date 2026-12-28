"use strict";
// Merge live trade aggregates with immutable completed OHLCV. Cached minute
// coverage is authoritative; never add live volume twice when history arrives.
const ASJRLiveChart=(()=>{
 function merge(data,minuteBars,rows,rth){
  const bars=(data.bars||[]).map(b=>({...b})),byTime=new Map(bars.map(b=>[b.time,b]));
  const cachedLast=(minuteBars||[]).at(-1)?.time??-Infinity;
  const tf=String(data.timeframe),delta=new Map();
  for(const row of rows||[]){
   if(rth&&!row.rth)continue;
   const t=row.buckets?.[tf];if(!Number.isFinite(t))continue;
   const d=delta.get(t)||{buy:0,sell:0,unknown:0};d.buy+=row.buy;d.sell+=row.sell;d.unknown+=row.unknown;delta.set(t,d);
   // History is authoritative for every minute through its latest completed
   // minute; skip stale or late live OHLC when historical data has caught up.
   if(row.time<=cachedLast)continue;
   let b=byTime.get(t);
   if(!b){b={time:t,open:row.open,high:row.high,low:row.low,close:row.close,volume:row.volume,period_day:row.period_day,source:"live",partial:true};bars.push(b);byTime.set(t,b);}
   else {b.high=Math.max(b.high,row.high);b.low=Math.min(b.low,row.low);b.close=row.close;b.volume+=row.volume;b.partial=true;b.source="mixed";}
  }
  for(const b of bars){const d=delta.get(b.time);b.delta=d&&d.buy+d.sell>0?d.buy-d.sell:null;b.classified=d?d.buy+d.sell:0;b.unknown=d?.unknown??0;}
  return bars.sort((a,b)=>a.time-b.time);
 }
 return {merge};
})();
if(typeof module!=="undefined")module.exports=ASJRLiveChart;
