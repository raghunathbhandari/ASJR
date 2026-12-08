"use strict";
// V1 trade amount helpers and explicitly gated manual paper controls.
const ASJRTradeAmounts=(()=>{
 // Instrument-specific gross price-based estimate.
 function amount(side,entry,target,quantity,multiplier){
  if(!["BUY","SELL"].includes(side)||![entry,target,quantity,multiplier].every(Number.isFinite)||entry<=0||target<=0||quantity<=0)return null;
  const v=(target-entry)*(side==="BUY"?1:-1)*quantity*multiplier;
  return Math.round((v+Number.EPSILON)*100)/100;
 }
 function text(v){
  if(v===null||!Number.isFinite(v))return "—";
  return (v>0?"+":v<0?"−":"")+"$"+Math.abs(v).toFixed(2);
 }
 function points(side,entry,target){
  if(!["BUY","SELL"].includes(side)||![entry,target].every(Number.isFinite)||entry<=0||target<=0)return null;
  return Math.round((target-entry)*(side==="BUY"?1:-1)*100)/100;
 }
 function riskText(v,p){
  if(v===null||p===null||!Number.isFinite(v)||!Number.isFinite(p))return "—";
  return text(v)+" ("+(p>0?"+":p<0?"−":"")+Math.abs(p).toFixed(2)+" pts)";
 }
 function color(v){return v>0?"var(--asjr-trade-positive, #39ff88)":v<0?"var(--asjr-trade-negative, #ff476f)":"#c4cbd1";}
 return {amount,text,color,points,riskText};
})();

const ASJRPaperView=(()=>{
 const instruments={MES:[.25,5],MNQ:[.25,2],COHR:[.01,1]};
 function match(market,broker){return !!(market&&broker&&broker.connected&&broker.mode==="PAPER"&&market.symbol===broker.symbol&&Number.isInteger(broker.conId)&&broker.conId>0&&instruments[market.symbol]&&(market.symbol==="COHR"?market.volume_unit==="shares":market.volume_unit==="contracts"&&market.contract&&market.contract===broker.contract));}
 function pnl(market,broker){const p=broker?.position;if(!match(market,broker)||!p||p.conId!==broker.conId)return null;const m=market.bars?.at(-1)?.close,[step,multiplier]=instruments[market.symbol];const dollars=ASJRTradeAmounts.amount(p.side,p.entry,m,Math.abs(p.quantity),multiplier),points=ASJRTradeAmounts.points(p.side,p.entry,m);return dollars===null||points===null?null:{dollars,points,ticks:points/step};}
 function risk(d,symbol,quantity=1){if(!d||!instruments[symbol])return null;const [step,multiplier]=instruments[symbol];if(symbol==="MES"&&quantity!==1)return null;const loss=ASJRTradeAmounts.amount(d.side,d.entry,d.sl,quantity,multiplier),reward=ASJRTradeAmounts.amount(d.side,d.entry,d.tp,quantity,multiplier);return {step,multiplier,loss,reward,rr:loss<0&&reward>0?reward/-loss:null};}
 if(typeof document==="undefined")return {match,pnl,risk,amount:ASJRTradeAmounts};
 function init(getMarket,getDraft,getStale,log,onChange){
  const by=id=>document.getElementById(id);let state=null,controller=null,token=0,requestSymbol=null,timer=null,lastStatus=null,busy=false,capability=false,uncertain=false,received=0,dragging=false,settingsBusy=false,historyBusy=false;
  const text=(id,v)=>{const e=by(id);if(e.textContent!==v)e.textContent=v;};
  function invalidate(){token++;controller?.abort();controller=null;state=null;requestSymbol=null;received=0;by('paperArm').checked=false;paint();}
  function paint(){
   const market=getMarket(),draft=getDraft(),valid=match(market,state),d=risk(draft,market?.symbol,draft?.quantity??1),p=valid?pnl(market,state):null;
   text("draftRisk",d?ASJRTradeAmounts.text(d.loss):"—");text("draftReward",d?ASJRTradeAmounts.text(d.reward):"—");text("draftRR",d?.rr!=null?"1 : "+d.rr.toFixed(2):"—");
   const instrument=instruments[market?.symbol];text("instrumentMeta",instrument?"Tick "+instrument[0]+" · multiplier "+instrument[1]:"—");
   text("brokerStatus",!state?"Paper state unavailable":!valid?(state.message||"Broker or contract not confirmed"):(state.message||"Paper connected")+(state.uncertain?" · unresolved request":""));
   text("paperPnl",p?ASJRTradeAmounts.text(p.dollars)+" · "+p.points.toFixed(2)+" pts"+(getStale()?" · stale mark":""):valid&&!state.position?"Flat":"—");
   const body=by("paperRows"),data=[],armed=available();
   by("paperArm").disabled=!capability||busy||historyBusy||uncertain||!valid;
   by("clearPending").disabled=!armed||!!draft||!state?.can_clear;
   by("okDraft").textContent=by("paperArm").checked?"OK · PAPER":"Test OK";
   if(valid){
    for(const x of state.positions||[])data.push({cells:["Position",x.contract,x.side,Math.abs(x.quantity),x.entry,"Broker reported"],position:x});
    for(const x of state.orders||[])data.push({cells:[x.role,x.contract,x.side,x.quantity,x.price??x.kind,x.status],order:x});
   }
   const key=JSON.stringify([valid,data,armed,state?.can_manage,!!draft,state?.conId]);if(body.dataset.key!==key){
    body.dataset.key=key;body.replaceChildren();
    for(const r of data){const tr=document.createElement("tr");for(const v of r.cells){const td=document.createElement("td");td.textContent=v??"—";tr.append(td);}
     const actions=document.createElement("td");tr.append(actions);
     const button=(name,run)=>{const b=document.createElement("button");b.type="button";b.textContent=name;b.onclick=run;actions.append(b);};
     if(armed&&!draft&&state.can_manage&&r.position?.conId===state.conId)button("Close",()=>closePosition(r.position));
     const o=r.order;
     if(armed&&!draft&&state.can_manage&&o?.conId===state.conId&&o.owned){
      if(o.editable&&Number.isFinite(o.price))button("Amend",()=>{const v=prompt("New "+o.role+" price (current "+o.price+")",String(o.price));if(v===null||!v.trim())return;const price=Number(v);if(!Number.isFinite(price)||price<=0||price===o.price)return;modify(o,price);});
      if(o.cancellable)button("Cancel",()=>cancelOrder(o));
     }
     body.append(tr);
    }
   }
   text("paperSummary",!valid?"Broker status unknown — not an empty account":data.length?"Broker-reported positions and orders":"No positions or orders reported");
  }
  function available(){return !!(capability&&by("paperArm").checked&&!busy&&!settingsBusy&&!historyBusy&&!uncertain&&Date.now()-received<=12000&&match(getMarket(),state));}
  function canOpen(){return available()&&!getStale()&&state.can_open&&!state.pending&&!state.uncertain;}
  async function capabilityCheck(){
   try{const r=await fetch("/api/v2/paper/capability",{cache:"no-store",signal:AbortSignal.timeout(8000)}),d=await r.json();capability=r.ok&&d.enabled===true&&d.mode==="PAPER"&&d.mes_quantity===1;}
   catch{capability=false;}
   if(!capability)by("paperArm").checked=false;
   text("paperCapability",capability?"Paper route available · manual confirmation required":"Execution disabled by server");paint();
  }
  function message(v){text("paperActionStatus",v);log("PAPER ACTION",v);}
  async function send(payload,question){
   if(!available()||(payload.action==="open"&&!canOpen())){message("Blocked: fresh confirmed paper state required");return false;}
   const market=getMarket(),broker=state;
   if(!confirm(question+"\nPAPER account only. Confirm?"))return false;
   if(!available()||state!==broker||getMarket()?.symbol!==market.symbol)return false;
   const request={...payload,symbol:market.symbol,conId:broker.conId,confirmed:true,request_id:crypto.randomUUID()};
   busy=true;token++;controller?.abort();controller=null;paint();onChange?.();
   message("Sending "+request.action+" · "+request.request_id);
   try{
    const r=await fetch("/api/v2/paper/order",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(request),signal:AbortSignal.timeout(60000)});
    const d=await r.json();log("API RESPONSE","HTTP "+r.status+" · "+(d.outcome||"No confirmed outcome"));
    if(!r.ok||!["acknowledged","pending"].includes(d.outcome))throw Error("No confirmed response");
    state=d.state||null;received=Date.now();message(d.outcome==="pending"?"Pending broker acknowledgement — do not resend":"Broker request acknowledged");return true;
   }catch(e){
    uncertain=true;state=null;received=0;by("paperArm").checked=false;
    message("Result not confirmed. Inspect IBKR and reconcile; no automatic resend. Further V2 actions locked for this page.");
    return false;
   }finally{busy=false;paint();onChange?.();poll();}
  }
  function submit(d){
   if(!d||!canOpen()||d.symbol!==getMarket()?.symbol||d.contract!==getMarket()?.contract)return Promise.resolve(false);
   return send({action:"open",side:d.side,kind:d.kind,quantity:d.quantity,entry:d.entry,tp:d.tp,sl:d.sl},"Submit "+d.side+" "+d.quantity+" "+d.symbol+" "+d.kind+" entry "+d.entry+" TP "+d.tp+" SL "+d.sl+"? Market execution price may differ.");
  }
  function modify(o,price){if(getDraft()||!state?.can_manage||!state.orders.some(x=>x.id===o.id&&x.conId===state.conId&&x.owned&&x.editable&&x.price===o.price))return;return send({action:"modify",order_id:o.id,price,expected_price:o.price},"Amend "+o.role+" "+o.price+" → "+price+"?");}
  function cancelOrder(o){if(getDraft()||!state?.can_manage||!state.orders.some(x=>x.id===o.id&&x.conId===state.conId&&x.owned&&x.cancellable&&x.role===o.role))return;return send({action:"cancel",order_id:o.id,expected_role:o.role},"Cancel "+o.role+" order?"+(o.role==="SL"?" This may remove stop protection.":o.role==="ENTRY"?" Attached exit orders may also be cancelled.":""));}
  function closePosition(p){if(getDraft()||!state?.can_manage||state.position?.conId!==p.conId||state.position?.quantity!==p.quantity)return;return send({action:"close",expected_quantity:p.quantity},"Close "+p.contract+" "+p.side+" "+Math.abs(p.quantity)+" at market? Attached orders will be cancelled first.");}
  function lines(){if(!match(getMarket(),state)||Date.now()-received>12000)return [];const market=getMarket(),manage=available()&&!getDraft()&&state.can_manage,step=instruments[market.symbol][0],multiplier=instruments[market.symbol][1],mark=market.bars?.at(-1)?.close,p=state.position,entry=(state.orders||[]).filter(o=>o.conId===state.conId&&o.role==="ENTRY"&&o.owned),parent=entry.length===1?entry[0]:null;
   const identity={conId:state.conId,symbol:market.symbol,step};
   const out=(state.orders||[]).filter(o=>o.conId===state.conId&&Number.isFinite(o.price)&&o.status!=="PendingCancel").map(o=>{
    let a=null,prefix="";
    if(o.role==="ENTRY"){a=ASJRTradeAmounts.amount(o.side,o.price,mark,o.quantity,multiplier);prefix="Est. ";}
    else if(o.role==="TP"||o.role==="SL"){const base=p?.conId===state.conId?p:!p&&parent&&o.owned?parent:null;if(base&&base.side!==o.side)a=ASJRTradeAmounts.amount(base.side,base.entry??base.price,o.price,Math.min(Math.abs(base.quantity),o.quantity),multiplier);}
    return {...identity,key:"order:"+o.id,id:o.id,price:o.price,role:o.role,quantity:o.quantity,status:o.status,amount:a===null?"":prefix+ASJRTradeAmounts.text(a)+(o.role==="ENTRY"&&getStale()?" stale":""),editable:!!(manage&&o.owned&&o.editable),removable:!!(manage&&o.owned&&o.cancellable)};
   });
   if(p?.conId===state.conId){const a=pnl(market,state);out.push({...identity,key:"position:"+p.conId,price:p.entry,role:"POSITION",quantity:Math.abs(p.quantity),signedQuantity:p.quantity,status:"Broker position",amount:a?ASJRTradeAmounts.text(a.dollars)+(getStale()?" stale":""):"",editable:false,removable:!!manage});}return out;}
  function amendLine(r,price){if(!available()||getDraft()||r.symbol!==getMarket()?.symbol||r.conId!==state?.conId)return;const o=state.orders.find(x=>x.id===r.id&&x.conId===r.conId&&x.price===r.price&&x.quantity===r.quantity&&x.role===r.role);if(o)return modify(o,price);}
  function removeLine(r){if(!available()||getDraft()||r.symbol!==getMarket()?.symbol||r.conId!==state?.conId)return;if(r.role==="POSITION"){const p=state.position;if(p?.quantity===r.signedQuantity&&p.entry===r.price)return closePosition(p);}else{const o=state.orders.find(x=>x.id===r.id&&x.conId===r.conId&&x.role===r.role&&x.price===r.price&&x.quantity===r.quantity);if(o)return cancelOrder(o);}}
  function setDragging(v){dragging=!!v;if(!v)onChange?.();}
  const settings=by("settingsDialog"),keys={multipleTrades:"multiple_trades",multiplePendingOrders:"multiple_pending_orders"};
  function lockSettings(v){settingsBusy=v;by("saveSettings").disabled=v;for(const id of Object.keys(keys))by(id).disabled=v;paint();onChange?.();}
  async function settingsRequest(body){const r=await fetch("/api/visual/settings",body?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body),signal:AbortSignal.timeout(10000)}:{cache:"no-store",signal:AbortSignal.timeout(8000)});const d=await r.json();if(!r.ok||Object.values(keys).some(k=>typeof d[k]!=="boolean"))throw Error("Settings unavailable");return d;}
  by("tradeSettings").onclick=async()=>{if(busy||dragging||settingsBusy||historyBusy)return;settings.showModal();lockSettings(true);text("settingsMessage","Loading existing V1 settings…");try{const d=await settingsRequest();for(const [id,k] of Object.entries(keys))by(id).checked=d[k];text("settingsMessage","Shared with V1. Existing orders are unchanged.");lockSettings(false);}catch(e){lockSettings(false);by("saveSettings").disabled=true;text("settingsMessage",String(e));}};
  by("closeSettings").onclick=by("cancelSettings").onclick=()=>{if(!settingsBusy)settings.close();};
  settings.addEventListener("cancel",e=>{if(settingsBusy)e.preventDefault();});
  by("saveSettings").onclick=async()=>{if(busy||settingsBusy||!confirm("Save shared paper settings? These also apply to V1."))return;const d=Object.fromEntries(Object.entries(keys).map(([id,k])=>[k,by(id).checked]));lockSettings(true);try{const saved=await settingsRequest(d);if(Object.keys(d).some(k=>saved[k]!==d[k]))throw Error("Settings response not confirmed");log("SETTINGS","Shared paper settings saved");invalidate();settings.close();}catch(e){invalidate();text("settingsMessage","Result not confirmed. Reopen settings before retrying.");}finally{lockSettings(false);if(settings.open)by("saveSettings").disabled=true;poll();}};
  by("paperArm").onchange=()=>{if(by("paperArm").checked&&!confirm("Enable manual PAPER order actions for this workspace? Each action still requires confirmation."))by("paperArm").checked=false;paint();onChange?.();};
  by("clearPending").onclick=()=>{if(!getDraft()&&state?.can_clear&&Array.isArray(state.clear_ids))send({action:"clear_pending",expected_ids:state.clear_ids},"Clear all ASJR pending paper orders across supported tickers? No filled position will be closed.");};
  by("paperRefresh").onclick=()=>{capabilityCheck();poll();};
  capabilityCheck();
  async function poll(){
   const m=getMarket(),symbol=m?.symbol;if(document.hidden||!instruments[symbol]||controller||busy||dragging||settingsBusy||historyBusy)return;
   if(!by("blotter").open&&document.body.classList.contains("hide-trade"))return;
   if(requestSymbol!==symbol){state=null;requestSymbol=symbol;paint();}
   const own=++token,ctl=new AbortController(),timeout=setTimeout(()=>ctl.abort(),8000);controller=ctl;
   try{const r=await fetch("/api/visual/state?symbol="+encodeURIComponent(symbol),{cache:"no-store",signal:ctl.signal});if(!r.ok)throw Error("Trading API "+r.status);const next=await r.json();if(own!==token||getMarket()?.symbol!==symbol)return;state=next;received=Date.now();const summary=[state.connected,state.contract,state.uncertain,state.pending,state.orders?.length,state.position?.quantity].join("/");if(summary!==lastStatus){lastStatus=summary;log("BROKER STATE",state.connected?"Paper state updated · "+(state.contract||symbol):"Paper connection unavailable");}paint();}
   catch(e){if(own===token){state=null;received=0;by('paperArm').checked=false;paint();if(lastStatus!=="unavailable"){lastStatus="unavailable";log("BROKER STATE","Paper state unavailable · "+e.name);}}}
   finally{clearTimeout(timeout);if(controller===ctl)controller=null;onChange?.();}
  }
  function update(){const symbol=getMarket()?.symbol;if(requestSymbol&&symbol!==requestSymbol)invalidate();paint();if(symbol&&requestSymbol!==symbol)poll();}
  timer=setInterval(poll,3000);by("blotter").addEventListener("toggle",poll);document.addEventListener("visibilitychange",()=>{if(document.hidden){invalidate();}else poll();});
  window.addEventListener("pagehide",()=>{clearInterval(timer);invalidate();});window.addEventListener("pageshow",e=>{if(e.persisted){clearInterval(timer);timer=setInterval(poll,3000);poll();}});
  return {update,invalidate,submit,canOpen,lines,amendLine,removeLine,setDragging,setHistoryBusy(v){historyBusy=!!v;paint();onChange?.();if(!v)poll();},get busy(){return busy||dragging||settingsBusy||historyBusy;}};
 }
 return {init,match,pnl,risk,amount:ASJRTradeAmounts};
})();
if(typeof module!=="undefined")module.exports=ASJRPaperView;
