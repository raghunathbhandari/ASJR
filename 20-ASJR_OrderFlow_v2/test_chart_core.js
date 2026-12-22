"use strict";
const assert=require("node:assert/strict");
const core=require("./web/chart-core.js");
const tests={
 "Historical scope uses matching trading date only"(){const t=Date.parse("2026-12-08T15:00:00Z")/1000,s={volume_unit:"contracts",reference_target_day:"2026-12-09",reference_levels:{pdh:222},session_levels:{"2026-12-08":{levels:{pdh:111},prior_day:"2026-12-07",provisional:["pdh"]},"2026-12-09":{levels:{pdh:222}}}};assert.deepEqual(core.levels(core.sessionScope(s,t)),{pdh:111});assert.deepEqual(core.levels(core.sessionScope(s,t-86400)),{});assert.deepEqual(core.levels(core.sessionScope(s,null)),{pdh:222});},
 "Grouped numeric displays and strict price parsing"(){assert.equal(core.formatPrice(7263.25),"7,263.25");assert.equal(core.formatPrice(999),"999.00");assert.equal(core.formatNumber(1234567),"1,234,567");assert.equal(core.formatNumber(-12500),"-12,500");for(const s of ["7,263.25","7263.25"])assert.equal(core.parsePrice(s),7263.25);for(const s of ["7,26.25","7,263x","1e3","1.234","","-100"])assert.ok(Number.isNaN(core.parsePrice(s)));},
 "V1 reference fallback and estimated labels"(){assert.deepEqual(core.levels({levels:{poc:100,vah:102,val:98},reference_levels:{pdh:110,pdl:90}}),{poc:100,vah:102,val:98,pdh:110,pdl:90});assert.deepEqual(core.levels({levels:{poc:1},reference_levels:{poc_est:100,vah_est:102,val_est:98,ovh:105}}),{vah_est:102,val_est:98,poc_est:100,ovh:105});assert.equal(core.referenceLabels({reference_levels:{rthh:110,poc_est:100}},core.paletteFor("dark","monk")).find(x=>x.name==="RTH H").price,110);},
 "All seven palettes, both themes"(){for(const t of ["light","dark"])for(const s of ["monk","green-red","white-blue","purple-green","grey-white","teal-red","orange-blue"]){const p=core.paletteFor(t,s);assert.ok(core.contrast(p.buyText,p.buyCell)>=4.5);assert.ok(core.contrast(p.sellText,p.sellCell)>=4.5);}assert.equal(core.paletteFor("dark","monk").up,"#e8c64d");},
 "Pending target session never falls back to an old captured profile"(){assert.deepEqual(core.levels({reference_target_day:"2026-12-09",reference_levels:{pdh:103},levels:{poc:99,vah:100,val:98}}),{pdh:103});},
 "Missing reference values never fabricated"(){assert.deepEqual(core.levels({reference_levels:{pdh:null,pdl:NaN,orh:10},levels:{poc:null}}),{orh:10});},
 "Latest mark and fresh countdown"(){const s={bars:[{time:120,close:100}],status:"RECEIVING",age:1,last_ts:122,timeframe:1};assert.deepEqual(core.mark(s,125),{price:100,fresh:true,label:"00:55"});assert.equal(core.mark({...s,status:"ERROR"},125).label,"STALE");assert.equal(core.mark(s,180).fresh,false);assert.equal(core.mark({bars:[]},125),null);},
 "Label collision packing"(){const a=core.labels.pack([{y:50},{y:50},{y:52}],10,100,18);assert.ok(a.every(x=>x.cy>=10&&x.cy<=100));assert.ok(a[1].cy-a[0].cy>=18&&a[2].cy-a[1].cy>=18);},
 "Captured VWAP resets at CME session boundary"(){const t=Date.parse("2026-12-07T22:59:00Z")/1000;const f=(cents,buy)=>[{cents,buy,sell:0,unknown:0}];const bars=[{time:t-60,close:100,footprint:f(10000,2)},{time:t,close:110,footprint:f(11000,1)},{time:t+60,close:120,footprint:f(12000,2)},{time:t+120,close:130,footprint:[]}];const p=core.capturedVWAP({volume_unit:"contracts",bars});assert.equal(p[0].vwap,100);assert.ok(Math.abs(p[1].vwap-103.33333333333333)<1e-8);assert.equal(p[2].vwap,120);assert.equal(p[3].vwap,120);assert.notEqual(p[1].day,p[2].day);assert.equal(core.capturedVWAP({bars:[{time:t,close:1}]}).at(-1).vwap,null);},
 "Captured footprint totals"(){const v=core.vp.totals({footprint:[{cents:10000,buy:9,sell:4,unknown:2}]});assert.equal(v.volume,15);assert.equal(v.delta,5);assert.equal(core.vp.totals({footprint:[]}),null);},
 "Adjacent levels and experimental nodes"(){assert.equal(core.vp.ranges({pdh:110,pdl:90,poc:100}).length,2);const bins=[1,1,4,1,1].map((volume,i)=>({price:100+i*.25,volume}));assert.equal(core.vp.nodes(bins,25)[0].kind,"HVN");},
 "Renko ignores incomplete source bars"(){const bars=[{time:0,close:100},{time:60,close:104},{time:120,close:110}];const b=core.modes.renko(bars,60,2,.25,150);assert.equal(b.at(-1).close,104);assert.ok(b.every(r=>r.sourceTime<=150));}
};
for(const [name,test] of Object.entries(tests)){test();console.log("PASS "+name);}

// Additional analysis fixtures (no broker/network).
{
 const a=core.analysis,bar={time:1765267200,open:100,high:100.75,low:100,close:100.75,volume:128,footprint:[{cents:10000,buy:10,sell:2,unknown:0},{cents:10025,buy:30,sell:3,unknown:0},{cents:10050,buy:30,sell:3,unknown:0},{cents:10075,buy:45,sell:5,unknown:0}]};
 assert.equal(a.stats(bar).delta,102);assert.equal(a.stats(bar).volume,128);assert.equal(a.stats({footprint:[]}),null);
 assert.equal(a.features(bar,25,10,true).stack.size,3);
 assert.equal(a.profileLevels([{price:100,volume:10},{price:101,volume:80},{price:102,volume:10}]).poc,101);
 const s={timeframe:1,volume_unit:"contracts",bars:[bar,{...bar,time:bar.time+60,footprint:[]},{...bar,time:bar.time+120}]};const cv=a.cvd(s);assert.equal(cv[0].value,102);assert.equal(cv[1].value,null);assert.equal(cv[2].value,204);assert.equal(cv[2].partial,true);
 console.log("PASS additional analysis observed-only fixtures");
}
