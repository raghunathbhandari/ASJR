const assert=require("node:assert/strict");
const core=require("./chart-core.js");global.ASJRChartCore=core;
const panel=require("./chart-panel.js");
const bars=[{time:1,open:100,high:103,low:99,close:101}];
assert.equal(core.mark({scanner_workspace:true,bars,scanner_mark:102.5}).price,102.5);
assert.equal(core.mark({scanner_workspace:true,bars,scanner_mark:null}).price,101);
assert.equal(core.mark({scanner_workspace:true,bars,scanner_mark:null}).label,"CLOSE");
assert.equal(bars[0].close,101);
assert.equal(core.mark({bars}).price,101);
assert.equal(panel.seriesChange(bars,bars),"none");
assert.equal(panel.seriesChange(bars,[...bars,{time:2,open:101,high:104,low:101,close:103}]),"tail");
const l={name:"PMH*",price:103,color:"#619bf1",lineStyle:2,lineWidth:1};
assert.deepEqual(core.referenceLabels({scanner_workspace:true,session_summary:{scanner_levels:[l]}},core.paletteFor("dark","purple-green")),[l]);
console.log("PASS: Web V2 market marker, unmodified cached candle, tail update, scanner levels");
const live=require("./live-chart.js");
const completed=[{time:60,open:100,high:102,low:99,close:101,volume:100,period_day:"d"}];
const trades=[{time:60,open:100,high:105,low:98,close:104,volume:50,buy:30,sell:10,unknown:10,buckets:{"1":60,"5":0},rth:true,period_day:"d"},{time:120,open:101,high:105,low:100,close:104,volume:20,buy:0,sell:0,unknown:20,buckets:{"1":120,"5":0},rth:true,period_day:"d"}];
let merged=live.merge({timeframe:1,bars:completed},completed,trades,false);
assert.equal(merged[0].close,101);assert.equal(merged[0].volume,100);assert.equal(merged[0].delta,20);
assert.equal(merged[1].close,104);assert.equal(merged[1].volume,20);assert.equal(merged[1].delta,null);
assert.equal(completed[0].delta,undefined);
merged=live.merge({timeframe:5,bars:[{...completed[0],time:0}]},completed,trades,false);
assert.equal(merged[0].volume,120);assert.equal(merged[0].high,105);assert.equal(merged[0].close,104);
const history=[...completed,{...merged[0],time:120,volume:25,close:103}];
merged=live.merge({timeframe:1,bars:history},history,trades,false);
assert.equal(merged[1].volume,25);assert.equal(merged[1].close,103);
console.log("PASS: live merge, no historical OHLC overwrite/double count, unknown delta");

const prints=[{seq:1,time:61,price:100,size:500,side:1},{seq:2,time:62,price:101,size:2000,side:-1},{seq:3,time:122,price:104,size:1000,side:0},{seq:4,time:9999,price:100,size:9000,side:1}];
assert.deepEqual(live.tradeMarkers(prints,trades,1,false,1000).map(t=>[t.seq,t.bucket]),[[2,60],[3,120]]);
assert.deepEqual(live.tradeMarkers(prints,[trades[0],{...trades[1],rth:false}],5,true,1000).map(t=>[t.seq,t.bucket]),[[2,0]]);
assert.equal(live.tradeMarkers(prints,trades,1,false,3000).length,0);
assert.equal(live.tradeRadius(1000,1000,12),5.4);
assert.equal(live.tradeRadius(100000,1000,12),12);
console.log("PASS: actual trade print filter, session-aligned bucket, RTH and marker size");

const cohr={side:1,quantity:30,price:253.26,closePosition:true};
assert.equal(live.orderPnlText(cohr,253.26,251.29,"LIVE"),"−$59.10 | −0.78%");
assert.equal(live.orderPnlText(cohr,253.26,251.29,"LAST"),"−$59.10 | −0.78% | LAST");
assert.equal(live.orderPnlText(cohr,253.26,251.29,"CLOSE"),"−$59.10 | −0.78% | CLOSE");
assert.equal(live.orderPnlText({side:1,quantity:30,entryReference:253.26},255.35,null,null),"+$62.70 | +0.83%");
assert.equal(live.orderPnlText({side:-1,quantity:30,entryReference:253.26},251.29,null,null),"+$59.10 | +0.78%");
assert.equal(live.orderPnlText(cohr,253.26,null,null),null);
console.log("PASS: COHR position and exit P&L, stale price labels and short direction");

assert.equal(panel.readoutHoverAllowed({},false,true),true);
assert.equal(panel.readoutHoverAllowed({},false,false),false);
assert.equal(panel.readoutHoverAllowed(null,false,false),true);
assert.equal(panel.readoutHoverAllowed({},true,true),false);
console.log("PASS: workspace candle readout with order overlay; legacy and linked behavior preserved");

const renkoSource=[100,100.5,100,99.5,99].map((close,i)=>({time:i*60,close}));
const renkoCloses=reversal=>core.modes.renko(renkoSource,60,.5,.01,9999,reversal).map(b=>[b.open,b.close]);
assert.deepEqual(renkoCloses(undefined),[[100,100.5],[100,99.5],[99.5,99]]);
assert.deepEqual(renkoCloses(2),renkoCloses(undefined));
assert.deepEqual(renkoCloses(1),[[100,100.5],[100.5,100],[100,99.5],[99.5,99]]);
assert.deepEqual(renkoCloses(3),renkoCloses(2));
assert.equal(core.modes.renko(renkoSource,60,.5,.01,240,3).length,1);
assert.equal(core.modes.renko(renkoSource,60,.5,.01,240,2).length,2);
assert.equal(core.modes.reversalBoxes(0),2);
assert.equal(core.modes.reversalBoxes(6),2);
console.log("PASS: configurable Renko reversal, unchanged default and completed source closes");

// Additional frames share the same exact-minute merge, with RTH daily cache authoritative.
{
 const row={time:120,open:99,high:105,low:98,close:104,volume:20,buy:10,sell:5,unknown:5,rth:true,period_day:"2026-12-30",buckets:{"240":0,"1440":0}};
 const four=live.merge({timeframe:240,bars:[]},[],[row],true);
 assert.equal(four[0].close,104);assert.equal(four[0].volume,20);
 const day=live.merge({timeframe:1440,bars:[]},[],[row],true);
 assert.equal(day[0].period_key,"2026-12-30");assert.equal(day[0].volume,20);
 const prior={time:0,open:90,high:110,low:80,close:100,volume:1000,source:"daily-cache"};
 const kept=live.merge({timeframe:1440,bars:[prior]},[],[row],true);
 assert.equal(kept[0].volume,1000);assert.equal(kept[0].close,100);
}
console.log("PASS: 4H and 1D live merge and authoritative daily cache");

const I=require("./indicators.js");
assert.deepEqual(I.average([1,2,3,4],2,"SMA"),[null,1.5,2.5,3.5]);
assert.deepEqual(I.average([1,2,3,4],2,"EMA"),[null,1.5,2.5,3.5]);
assert.deepEqual(I.average([1,2,3],2,"WMA"),[null,5/3,8/3]);
assert.deepEqual(I.average([1,2,3],2,"RMA"),[null,1.5,2.25]);
assert.deepEqual(I.average([1,2,null,4,5],2),[null,1.5,null,null,4.5]);
const bb=I.bollinger([1,2,3],3,2);assert.equal(bb.mid[2],2);assert.ok(Math.abs(bb.upper[2]-2-2*Math.sqrt(2/3))<1e-12);
const sample=[10,12,14,11,9,12].map((close,i)=>({time:i*60,open:close,high:close,low:close,close,volume:10*(i+1),period_day:"2026-12-30"}));
assert.equal(I.anchoredVwap(sample,60)[0],null);assert.equal(I.anchoredVwap(sample,60)[2],13.2);
assert.deepEqual(I.rvol(sample,2).slice(0,3),[null,null,2]);
assert.equal(I.strength(sample,sample,2)[2],100);assert.equal(I.strength(sample,[],2)[2],null);
assert.deepEqual(I.zigzag(sample,2,"price",360,1).map(p=>p.value),[10,14,9]);
assert.deepEqual(I.zigzag(sample,2,"price",300,1).map(p=>p.value),[10,14]);
const vp=I.rangeProfile(sample,0,300,20);assert.ok(Math.abs(vp.bins.reduce((n,b)=>n+b.volume,0)-210)<1e-8);
assert.equal(I.developing(sample,1,"session")[0],10.5);
assert.equal(I.pivots(sample,[{day:"2026-12-29",high:12,low:6,close:9},{day:"2026-12-30",high:100,low:100,close:100}],"daily").P[0],9);
assert.equal(I.pivots(sample,[{day:"2026-12-21",high:12,low:6,close:9},{day:"2026-12-29",high:100,low:100,close:100}],"weekly").P[0],9);
assert.equal(I.normalize({type:"ma",period:900}).period,500);
assert.deepEqual(I.periods("9,20,9,200,0,501"),[9,20,200]);
assert.equal(I.compute(I.normalize({type:"rs"}),sample,{anchorKey:"x",benchmarks:{}}).panel,true);
console.log("PASS: main-chart indicator calculations, missing data, valid periods, no future pivot/zigzag input");
