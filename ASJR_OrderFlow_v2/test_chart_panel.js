"use strict";
const assert=require("node:assert/strict");
global.ASJRChartCore=require("./web/chart-core.js");
const panel=require("./web/chart-panel.js");
const a={time:1,open:1,high:3,low:1,close:2},b={...a,time:2},c={...a,time:3};
for(const [x,y,z] of [[[],[a],"reset"],[[a],[a],"none"],[[a],[{...a,close:3}],"tail"],[[a,b],[a,b,c],"tail"],[[a,b],[{...a,close:3},b],"reset"],[[a,b],[b],"reset"]])assert.equal(panel.seriesChange(x,y),z);
console.log("PASS 6 series update cases");
