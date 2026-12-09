"use strict";
const assert=require("node:assert/strict");
global.ASJRChartCore=require("./web/chart-core.js");
const panel=require("./web/chart-panel.js");
const a={time:1,open:1,high:3,low:1,close:2},b={...a,time:2},c={...a,time:3};
for(const [x,y,z] of [[[],[a],"reset"],[[a],[a],"none"],[[a],[{...a,close:3}],"tail"],[[a,b],[a,b,c],"tail"],[[a,b],[{...a,close:3},b],"reset"],[[a,b],[b],"reset"]])assert.equal(panel.seriesChange(x,y),z);
console.log("PASS 6 series update cases");

const core=global.ASJRChartCore,palette=core.paletteFor("dark","monk"),scope={reference_levels:{pdh:102,pdl:99}};
const mainOn=panel.referencePresentation(scope,palette,{showReferenceLines:true,labelsVisible:true});
const mainOff=panel.referencePresentation(scope,palette,{showReferenceLines:true,labelsVisible:false});
const linesOff=panel.referencePresentation(scope,palette,{showReferenceLines:false,labelsVisible:true});
assert.equal(linesOff.lines.length,0);assert.equal(linesOff.labels.length,0);
assert.equal(panel.referenceAxisOptions(linesOff,palette,true).length,0);
assert.equal(mainOn.lines.length,2);assert.deepEqual(mainOff.lines,mainOn.lines);assert.equal(mainOff.labels.length,0);
assert.equal(panel.referencePresentation(scope,palette,{showReferenceLines:false},false).lines.length,0);
const strokes=[],ctx={save(){},restore(){},setLineDash(){},beginPath(){},moveTo(x,y){strokes.push([x,y]);},lineTo(x,y){strokes.push([x,y]);},stroke(){}};
panel.drawReferenceStrokes(ctx,{priceToCoordinate:p=>p-90},mainOff.lines,300,100);
assert.equal(strokes.length,4);assert.deepEqual(strokes[1],[300,12]);
console.log("PASS main reference lines stay visible with labels off; subchart lines independent");

assert.equal(panel.referenceAxisOptions(mainOff,palette,true).length,0);
assert.equal(panel.referenceAxisOptions(mainOn,palette,true).length,2);
assert.ok(panel.referenceAxisOptions(mainOn,palette,true).every(o=>o.axisLabelVisible&&!o.lineVisible));
const subOff=panel.referencePresentation(scope,palette,{showReferenceLines:true,labelsVisible:false},false);
assert.ok(panel.referenceAxisOptions(subOff,palette,false).every(o=>!o.axisLabelVisible&&o.lineVisible));
console.log("PASS reference axis objects removed with main labels off");

// Price-level delta: sign-specific colour, proportional width and visible minimum.
assert.deepEqual(panel.footprintDeltaBar(100,100,22),{width:22,color:"#269b58"});
assert.deepEqual(panel.footprintDeltaBar(-50,100,22),{width:11,color:"#d64b55"});
assert.equal(panel.footprintDeltaBar(1,100,22).width,3);
assert.equal(panel.footprintDeltaBar(0,100,22),null);
assert.equal(panel.footprintDeltaBar(null,100,22),null);
assert.equal(panel.footprintDeltaBar(NaN,100,22),null);
console.log("PASS per-price footprint delta bar sign and width");

// Independent weekly and daily controls; missing week is not replaced by older levels.
const ws={reference_target_day:"2026-12-09",reference_levels:{pdh:102},weekly_levels:{"2026-12-07":{current:{levels:{high:110,poc_est:105},provisional:true},previous:{levels:{low:90}}}}};
assert.equal(core.weekKey("2026-12-09"),"2026-12-07");
assert.equal(panel.referencePresentation(ws,palette,{showReferenceLines:false,showWeeklyLines:true}).lines.length,3);
assert.equal(panel.referencePresentation(ws,palette,{showReferenceLines:true,showWeeklyLines:false}).lines.length,1);
assert.equal(panel.referencePresentation(ws,palette,{showReferenceLines:false,showWeeklyLines:false}).lines.length,0);
assert.equal(panel.referencePresentation(ws,palette,{showWeeklyLines:true,labelsVisible:false}).labels.length,0);
assert.equal(core.weeklyLabels({...ws,reference_target_day:"2026-12-16"},palette).length,0);
assert.ok(core.weeklyLabels(ws,palette).some(r=>r.name==="W0 POC ~ *"));

 // Daily references keep the six session boundaries and just the prior profile.
 const dailyScope={reference_target_day:"2026-12-09",session_levels:{},reference_levels:{pdh:110,pdl:90,ovh:108,ovl:95,orh:109,orl:98,d1_poc_est:101,d1_vah_est:105,d1_val_est:97,d0_poc_est:104,d0_vah_est:107,d0_val_est:99}};
 const dailyOnly=panel.referencePresentation(dailyScope,palette,{showReferenceLines:true,showWeeklyLines:false});
 assert.equal(dailyOnly.lines.length,9);
 assert.ok(dailyOnly.lines.every(r=>!r.name.startsWith("D0 ")));
 assert.equal(core.referenceLabels({...dailyScope,reference_levels:{d0_poc_est:104}},palette).length,0);
 const weeklyOnly=panel.referencePresentation({...dailyScope,weekly_levels:ws.weekly_levels},palette,{showReferenceLines:false,showWeeklyLines:true});
 assert.equal(weeklyOnly.lines.length,3);
 for(const theme of ["dark","light"]){
   const p=core.paletteFor(theme,"monk"),refs=core.weeklyLabels(ws,p);
   assert.notEqual(refs.find(r=>r.name.startsWith("W0 ")).color,refs.find(r=>r.name.startsWith("W-1 ")).color);
   assert.ok(refs.every(r=>!core.referenceLabels(dailyScope,p).some(d=>d.color===r.color)));
 }
 console.log("PASS daily prior-session-only profile; separate weekly colours in both themes");

 // Approved time hierarchy: consistent colours and dash-dot POC in all panels.
 for(const theme of ["dark","light"]){
   const p=core.paletteFor(theme,"monk"),daily=core.referenceLabels(dailyScope,p);
   const find=n=>daily.find(r=>r.name.startsWith(n));
   assert.equal(find("PDH").color,find("D-1 POC").color);
   assert.equal(find("PDH").lineWidth,3);assert.equal(find("PDH").lineStyle,0);
   assert.equal(find("D-1 POC").dashDot,true);
   assert.equal(find("D-1 VAH").lineStyle,2);
   assert.equal(find("OVH").lineWidth,2);assert.equal(find("ORH").lineStyle,1);
   assert.equal(find("ORH").lineWidth,1);
   const poc=find("D-1 POC");
   const native=panel.referenceAxisOptions({lines:[poc],labels:[poc]},p,false)[0];
   assert.equal(native.lineVisible,false);assert.equal(native.axisLabelVisible,true);
   let dash;
   panel.drawReferenceStrokes({...ctx,setLineDash(v){dash=v;}},{priceToCoordinate:()=>10},[poc],300,100);
   assert.deepEqual(dash,[12,4,2,4]);
   const weekly=core.weeklyLabels({reference_target_day:"2026-12-09",weekly_levels:{"2026-12-07":{current:{levels:{high:112,poc_est:105,vah_est:108}},previous:{levels:{high:115,poc_est:100,vah_est:104}}}}},p);
   const w=n=>weekly.find(r=>r.name.startsWith(n));
   assert.equal(w("W-1 HIGH").color,w("W-1 POC").color);
   assert.equal(w("W-1 HIGH").lineWidth,3);assert.equal(w("W0 HIGH").lineWidth,2);
   assert.equal(w("W-1 POC").dashDot,true);assert.equal(w("W0 POC").dashDot,true);
   assert.equal(w("W-1 VAH").lineStyle,2);assert.equal(w("W0 VAH").lineStyle,1);
 }
 console.log("PASS approved daily/weekly hierarchy and POC dash-dot rendering");
