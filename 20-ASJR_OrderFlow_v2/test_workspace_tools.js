"use strict";
const assert=require("node:assert/strict"),tools=require("./web/workspace-tools.js"),core=require("./web/chart-core.js");
const s={symbol:"MES",volume_unit:"contracts",bars:[{close:100}],tape:{quote:{bid:99.75,ask:100.25,bid_size:5,ask_size:8}},levels:{poc:100,pdh:110},profile:[],bin_cents:25};
const l=tools.ladder(s);assert.equal(l.length,25);assert.equal(l.filter(x=>x.bid!==null).length,1);assert.equal(l.filter(x=>x.ask!==null).length,1);assert.equal(l.find(x=>x.bid===5).price,99.75);assert.equal(l.find(x=>x.ask===8).price,100.25);assert.equal(l.find(x=>x.mark).price,100);assert.equal(tools.ladder({}).length,0);assert.ok(tools.ladder({bars:[{close:100}]}).every(x=>x.bid===null&&x.ask===null));
const b={footprint:[{cents:10000,sell:2,buy:3,unknown:1}]};assert.equal(tools.review(s,b,false,core).totals.delta,1);assert.equal(tools.review(s,b,true,core).totals,null);assert.equal(tools.review(s,{},false,core).totals,null);console.log("Workspace tools: 11 assertions passed");

assert.ok(tools.ladder({...s,tape:{quote:{bid:101,ask:100,bid_size:5,ask_size:8}}}).every(r=>r.bid===null&&r.ask===null));
