"use strict";
const assert=require("node:assert/strict");
const {totals,ranges,nodes}=require("../web/vp-review.js");
assert.equal(totals({footprint:[]}),null);
assert.equal(totals({footprint:[{cents:727825,buy:30,sell:50,unknown:5}]}).delta,-20);
assert.equal(totals({footprint:[{cents:727825,buy:30,sell:50,unknown:5}]}).volume,85);
const r=ranges({pdh:7290,pdl:7278.25,rthl:7278.25,val_est:7284.75});assert.equal(r.length,2);assert.equal(r[1].distance,6.5);assert.match(r[1].lower,/RTH L/);
const p=[100,100,10,100,100].map((volume,i)=>({price:100+i*.25,volume}));assert.equal(nodes(p,25)[0].kind,"LVN");assert.equal(nodes(p.filter((_,i)=>i!==1),25).length,0);
console.log("VP review tests passed");
