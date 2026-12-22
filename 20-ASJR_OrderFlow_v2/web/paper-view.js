"use strict";
// V1 trade amount helpers and explicitly gated manual paper controls.
const ASJRTradeAmounts=(()=>{
 const priceNumbers=new Intl.NumberFormat('en-GB',{minimumFractionDigits:2,maximumFractionDigits:2,useGrouping:true});
 // Instrument-specific gross price-based estimate.
 function amount(side,entry,target,quantity,multiplier){
  if(!["BUY","SELL"].includes(side)||![entry,target,quantity,multiplier].every(Number.isFinite)||entry<=0||target<=0||quantity<=0)return null;
  const v=(target-entry)*(side==="BUY"?1:-1)*quantity*multiplier;
  return Math.round((v+Number.EPSILON)*100)/100;
 }
 function text(v){
  if(v===null||!Number.isFinite(v))return "—";
  return (v>0?"+":v<0?"−":"")+"$"+priceNumbers.format(Math.abs(v));
 }
 function points(side,entry,target){
  if(!["BUY","SELL"].includes(side)||![entry,target].every(Number.isFinite)||entry<=0||target<=0)return null;
  return Math.round((target-entry)*(side==="BUY"?1:-1)*100)/100;
 }
 function riskText(v,p){
  if(v===null||p===null||!Number.isFinite(v)||!Number.isFinite(p))return "—";
  return text(v)+" ("+(p>0?"+":p<0?"−":"")+priceNumbers.format(Math.abs(p))+" pts)";
 }
 function color(v){return v>0?"var(--pos)":v<0?"var(--neg)":"var(--text)";}
 return {amount,text,color,points,riskText};
})();

const ASJRPaperView=(()=>{
 const instruments={MES:[.25,5],MNQ:[.25,2],COHR:[.01,1]};
 function spec(symbol,meta){const base=instruments[symbol];return meta&&Number.isFinite(meta.tick)&&meta.tick>0&&Number.isFinite(meta.multiplier)&&meta.multiplier>0?[meta.tick,meta.multiplier]:base;}
 function match(market,broker){return !!(market&&broker&&broker.connected&&broker.mode==="PAPER"&&market.symbol===broker.symbol&&Number.isInteger(broker.conId)&&broker.conId>0&&(market.data_mode==="candles"?market.volume_unit==="shares"&&market.con_id===broker.conId&&broker.contract===market.contract&&!!spec(market.symbol,broker):instruments[market.symbol]&&(market.symbol==="COHR"?market.volume_unit==="shares":market.volume_unit==="contracts"&&market.contract&&market.contract===broker.contract)));}
 function pnl(market,broker){const p=broker?.position;if(!match(market,broker)||!p||p.conId!==broker.conId)return null;const m=market.bars?.at(-1)?.close,[step,multiplier]=spec(market.symbol,broker);const dollars=ASJRTradeAmounts.amount(p.side,p.entry,m,Math.abs(p.quantity),multiplier),points=ASJRTradeAmounts.points(p.side,p.entry,m);return dollars===null||points===null?null:{dollars,points,ticks:points/step};}
 function risk(d,symbol,quantity=1,meta=null){const instrument=spec(symbol,meta||d);if(!d||!instrument)return null;const [step,multiplier]=instrument;if(symbol==="MES"&&quantity!==1)return null;const loss=ASJRTradeAmounts.amount(d.side,d.entry,d.sl,quantity,multiplier),reward=ASJRTradeAmounts.amount(d.side,d.entry,d.tp,quantity,multiplier);return {step,multiplier,loss,reward,rr:loss<0&&reward>0?reward/-loss:null};}
 if(typeof document==="undefined")return {match,pnl,risk,amount:ASJRTradeAmounts};
 function init(getMarket,getDraft,getStale,log,onChange){
  const by=id=>document.getElementById(id),fmt=n=>ASJRChartCore.formatPrice(n,getMarket()?.data_mode==='candles'),count=ASJRChartCore.formatNumber;let state=null,requestSymbol=null,lastStatus=null,lastEpoch=-1,lastRevision=-1,minEpoch=-1,busy=false,capability=false,uncertain=false,received=0,dragging=false,settingsBusy=false,historyBusy=false,pendingPreview=null,pendingAmend=null;
  const text=(id,v)=>{const e=by(id);if(e.textContent!==v)e.textContent=v;};
  let audio=null;
  function prepareSound(){try{const A=window.AudioContext||window.webkitAudioContext;if(!A)return;if(!audio)audio=new A();if(audio.state==="suspended")audio.resume().catch(()=>{});}catch{}}
  function beep(ok){try{if(!audio||audio.state!=="running")return;const o=audio.createOscillator(),g=audio.createGain(),n=audio.currentTime;o.frequency.value=ok?880:440;g.gain.setValueAtTime(.08,n);g.gain.exponentialRampToValueAtTime(.001,n+.16);o.connect(g);g.connect(audio.destination);o.start(n);o.stop(n+.17);}catch{}}
  function ticketLog(kind,detail){const el=by("ticketOrderLog");if(!el)return;el.querySelector(".ticket-log-empty")?.remove();const row=document.createElement("p");row.dataset.result=kind;row.textContent=new Date().toLocaleTimeString("en-GB",{timeZone:"Europe/London"})+" | "+detail;el.prepend(row);while(el.children.length>30)el.lastElementChild.remove();}
  function openLogBlocked(reason){ticketLog("blocked",reason);log("PAPER BLOCKED",reason);}
  function invalidate(resetEpoch=false){pendingPreview=null;pendingAmend=null;state=null;requestSymbol=null;received=0;lastRevision=-1;if(resetEpoch){lastEpoch=-1;minEpoch=-1;}paint();}
  function paint(){
   const market=getMarket(),draft=getDraft(),valid=match(market,state),p=valid?pnl(market,state):null;
   const selected=valid?(state.orders||[]).filter(o=>o.conId===state.conId):[],position=valid?state.position:null;
   const entries=selected.filter(o=>o.role==="ENTRY"),stops=selected.filter(o=>o.role==="SL"),targets=selected.filter(o=>o.role==="TP"),entry=entries.length===1?entries[0]:null;
   const base=position||entry,ambiguous=entries.length>1||stops.length>1||targets.length>1||(position&&entry);
   const brokerValues=base&&!ambiguous?{side:base.side,quantity:Math.abs(base.quantity),entry:base.entry??base.price,sl:stops.length===1?stops[0].price:null,tp:targets.length===1?targets[0].price:null}:null;
   const values=draft||brokerValues,d=risk(values,market?.symbol,values?.quantity??1,valid?state:null);
   if(!draft)for(const k of ["entry","sl","tp"]){const input=by(k);input.disabled=true;input.value=Number.isFinite(brokerValues?.[k])?fmt(brokerValues[k]):"";}
   text("draftRisk",d?ASJRTradeAmounts.riskText(d.loss,ASJRTradeAmounts.points(values.side,values.entry,values.sl)):"—");text("draftReward",d?ASJRTradeAmounts.riskText(d.reward,ASJRTradeAmounts.points(values.side,values.entry,values.tp)):"—");text("draftRR",d?.rr!=null?"1 : "+fmt(d.rr):"—");
   const instrument=spec(market?.symbol,valid?state:null);text("instrumentMeta",instrument?"Tick "+instrument[0]+" · multiplier "+instrument[1]:"—");
   text("brokerStatus",!state?"Paper state unavailable":!valid?(state.message||"Broker or contract not confirmed"):(state.message||"Paper connected")+(state.uncertain?" · unresolved request":""));
   text("paperPnl",p?ASJRTradeAmounts.text(p.dollars)+" · "+fmt(p.points)+" pts · "+count(p.ticks)+" ticks"+(getStale()?" · stale mark":""):valid&&!state.position?"Flat":"—");by("paperPnl").style.color=ASJRTradeAmounts.color(p?.dollars);
   by("okDraft").textContent="OK";
  }
  function available(){return !!(capability&&!busy&&!settingsBusy&&!historyBusy&&!uncertain&&Date.now()-received<=12000&&match(getMarket(),state));}
  function draftMeta(){const m=getMarket();return available()&&m?.data_mode==="candles"&&state.tick_rules?.length&&state.can_open?{tick:state.tick,multiplier:state.multiplier,tick_rules:state.tick_rules}:null;}
  function canOpen(){return available()&&!getStale()&&state.can_open&&!state.pending&&!state.uncertain;}
  function openBlockReason(){const reason=!capability?"Paper execution disabled by server":uncertain?"Broker outcome unresolved; reconcile in IBKR":getStale()?"Market data stale":state?.message||"Fresh confirmed paper account or opening permission unavailable";return reason+" — no order sent. Draft retained.";}
  function acceptAccount(m){
   if(document.hidden||busy||!Number.isInteger(m.epoch)||!Number.isInteger(m.revision)||m.epoch<minEpoch||m.epoch<lastEpoch||m.symbol!==getMarket()?.symbol)return;
   capability=m.capability===true;
   text("paperCapability",capability?"Paper route available · manual confirmation required":"Execution disabled by server");
   if(m.epoch>lastEpoch){lastEpoch=m.epoch;lastRevision=-1;}
   if(!m.state||!Number.isFinite(m.age)||m.age<0||m.age>10){state=null;received=0;}
   else if(m.revision>=lastRevision){
    lastRevision=m.revision;state=m.state;received=Date.now()-m.age*1000;requestSymbol=m.symbol;
    if(pendingPreview&&!state.pending)pendingPreview=null;
    if(pendingAmend&&!state.pending&&!state.uncertain)pendingAmend=null;
    const summary=[state.connected,state.contract,state.uncertain,state.pending,state.orders?.length,state.position?.quantity].join("/");
    if(summary!==lastStatus){lastStatus=summary;log("BROKER STATE",state.connected?"Paper state updated · "+(state.contract||m.symbol):"Paper connection unavailable");}
   }
   paint();onChange?.();
  }
  function message(v){text("paperActionStatus",v);by("paperActionStatus").hidden=false;log("PAPER ACTION",v);}
  async function send(payload,question){
   if(!available()||(payload.action==="open"&&!canOpen())){message("Blocked: fresh confirmed paper state required");return false;}
   const market=getMarket(),broker=state;
   if(payload.action!=="open"&&!(payload.action==="modify"&&["TP","SL"].includes(payload.role))&&!confirm(question+"\nPAPER account only. Confirm?"))return false;
   prepareSound();
   if(!available()||state!==broker||getMarket()?.symbol!==market.symbol)return false;
   const {role:localRole,...wirePayload}=payload;
   const request={...wirePayload,symbol:market.symbol,conId:broker.conId,confirmed:true,request_id:crypto.randomUUID()};
   const submittedDraft=request.action==="open"?getDraft():null;
   if(request.action==="modify"){const row=lines().find(r=>r.id===request.order_id);if(!row)return false;pendingAmend={id:request.order_id,price:request.price,conId:broker.conId,symbol:market.symbol,contract:market.contract,row,uncertain:false};}
   if(submittedDraft)submittedDraft.submitting=true;
   busy=true;by("okDraft").disabled=true;by("cancelDraft").disabled=true;for(const k of ["entry","sl","tp","buyDraft","sellDraft","limitDraft","marketDraft"])by(k).disabled=true;paint();onChange?.();
   const started=performance.now(),elapsed=()=>Math.round(performance.now()-started)+" ms";
   const summary=request.action==="open"?request.side+" "+count(request.quantity)+" "+request.symbol+" "+request.kind+" ENTRY "+fmt(request.entry)+" TP "+fmt(request.tp)+" SL "+fmt(request.sl):request.action+" "+request.symbol+(request.order_id!=null?" order "+request.order_id:"")+(request.price!=null?" "+fmt(request.expected_price)+" → "+fmt(request.price):"")+(request.expected_quantity!=null?" qty "+count(request.expected_quantity):"");log("API POST",summary+" | "+request.request_id);
   ticketLog("pending","SENT TO SERVER "+summary+" | "+request.request_id);
   if(request.action==="open")text("draftStatus","Sending PAPER order — waiting for response…");
   message("Sending "+request.action+" · "+request.request_id);
   const feedback=typeof ASJRActionFeedback!=="undefined"?ASJRActionFeedback:null,actionName=market.symbol+" · "+(localRole||request.expected_role||request.action).toUpperCase();
   const actionToken=feedback?.begin(actionName+" · Sending to broker…");
   try{
    const r=await fetch("/api/v2/paper/order",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(request),signal:AbortSignal.timeout(60000)});
    const d=await r.json();log("API RESPONSE","HTTP "+r.status+" · "+(d.outcome||"No confirmed outcome")+" · "+elapsed());ticketLog(r.ok?"pending":"blocked","HTTP "+r.status+" | "+(d.outcome||d.detail||"No confirmed outcome")+" | "+elapsed()+" | "+request.request_id);
    if(r.status===409&&d.not_sent===true){if(request.action==="modify")pendingAmend=null;message(d.detail||"Order not sent; adjust and confirm again.");feedback?.update(actionToken,actionName+" · Not sent: "+(d.detail||"Preflight rejected")+" · "+elapsed(),"warning");ticketLog("blocked","NOT SENT — "+(d.detail||"Preflight rejected"));return false;}
    if(!r.ok||!["acknowledged","pending"].includes(d.outcome))throw Error("No confirmed response");
    if(Number.isInteger(d.account_epoch))minEpoch=Math.max(minEpoch,d.account_epoch);state=d.state||null;received=Date.now();if(request.action==="modify"&&d.outcome==="acknowledged")pendingAmend=null;if(submittedDraft)submittedDraft.handoff=true;pendingPreview=d.outcome==="pending"&&submittedDraft?{...submittedDraft,submitting:true}:null;const result=d.outcome==="pending"?"Pending broker acknowledgement — do not resend":d.close_working?"Outside RTH close order working — position not yet closed":"Broker request acknowledged — not a fill confirmation";message(result);feedback?.update(actionToken,actionName+" · "+result+" · "+elapsed(),d.outcome==="pending"?"pending":"success");ticketLog(d.outcome==="pending"?"pending":"ack",result+" | "+request.request_id);beep(d.outcome==="acknowledged");return true;
   }catch(e){
    uncertain=true;if(submittedDraft)submittedDraft.uncertain=true;pendingPreview=null;if(pendingAmend&&request.action==="modify"){pendingAmend.uncertain=true;state=broker;}else{state=null;received=0;}
    message("Result not confirmed. Inspect IBKR and reconcile; no automatic resend. Further V2 actions locked for this page.");feedback?.update(actionToken,actionName+" · UNCONFIRMED — inspect IBKR; do not resend · "+elapsed(),"warning");ticketLog("uncertain","UNCERTAIN — inspect IBKR | "+elapsed()+" | "+request.request_id);beep(false);
    return false;
   }finally{if(submittedDraft)submittedDraft.submitting=false;busy=false;paint();onChange?.();}
  }
  function pendingDraft(){
   const m=getMarket();
   // Only a submitted, unresolved draft preview; never represent it as a fill.
   if(!pendingPreview||uncertain||!state?.pending||Date.now()-received>12000||
      pendingPreview.symbol!==m?.symbol||pendingPreview.contract!==m?.contract||lines().length)return null;
   return pendingPreview;
  }
  function submit(d){
   if(!d||!canOpen()||d.symbol!==getMarket()?.symbol||d.contract!==getMarket()?.contract)return Promise.resolve(false);
   return send({action:"open",side:d.side,kind:d.kind,quantity:d.quantity,entry:d.entry,tp:d.tp,sl:d.sl},"Submit "+d.side+" "+count(d.quantity)+" "+d.symbol+" "+d.kind+" entry "+fmt(d.entry)+" TP "+fmt(d.tp)+" SL "+fmt(d.sl)+"? Market execution price may differ.");
  }
  function modify(o,price){if(getDraft()||!state?.can_manage||!state.orders.some(x=>x.id===o.id&&x.conId===state.conId&&x.owned&&x.editable&&x.price===o.price))return;return send({action:"modify",role:o.role,order_id:o.id,price,expected_price:o.price},"Amend "+o.role+" "+fmt(o.price)+" → "+fmt(price)+"?");}
  function cancelOrder(o){
   if(getDraft()||!state?.can_manage||!state.orders.some(x=>x.id===o.id&&x.conId===state.conId&&x.owned&&x.cancellable&&x.role===o.role))return;
   const opposite=o.role==="TP"?"SL":o.role==="SL"?"TP":null;
   const sibling=opposite&&state.orders.some(x=>x.conId===o.conId&&x.owned&&x.role===opposite);
   if(sibling&&(!state.position||state.orders.some(x=>x.conId===o.conId&&x.role==="ENTRY"))){
    message("Linked exits on a pending or partial entry cannot be cancelled independently. Edit prices or cancel entry.");return;
   }
   const detail=sibling?" IBKR may cancel both linked exits. Restore "+opposite+" at its existing price and quantity only if the position is unchanged. There may be a brief period without protection.":o.role==="ENTRY"?" Attached exit orders may also be cancelled.":"";
   return send({action:"cancel",order_id:o.id,expected_role:o.role,...(sibling?{retain_other_exit:true}:{})},"Cancel "+o.role+" order?"+detail+(o.role==="SL"?" Stop protection will be removed.":""));
  }
  function closePosition(p){
   if(getDraft()||!state?.can_manage||state.position?.conId!==p.conId||state.position?.quantity!==p.quantity)return;
   const market=getMarket(),payload={action:"close",expected_quantity:p.quantity};
   let method="at market";
   if(!["MES","MNQ"].includes(market.symbol)){
    const mark=market.bars?.at(-1)?.close;
    const raw=prompt("Close "+p.contract+" — "+(p.quantity>0?"SELL":"BUY")+" limit price (Outside RTH enabled). Leave blank for regular-hours Market close.",Number.isFinite(mark)?String(Number(mark.toFixed(4))):"");
    if(raw===null)return;
    if(raw.trim()){const price=Number(raw);if(!Number.isFinite(price)||price<=0){message("Invalid closing limit price — no order sent");return;}payload.limit_price=price;method="at LIMIT "+price+" · Outside RTH enabled; may remain unfilled";}
   }
   return send(payload,"Close "+p.contract+" "+count(Math.abs(p.quantity))+" "+method+"? Attached orders will be cancelled first.");
  }
  function amendmentFallback(){
   const m=getMarket(),a=pendingAmend;
   if(!a||m?.symbol!==a.symbol||m?.contract!==a.contract)return [];
   const r=a.row;
   return [{...r,price:a.price,amount:previewAmount(r,a.price),status:"PendingSubmit",unconfirmed:a.uncertain,stale:true,editable:false,removable:false}];
  }
  function lines(){if(!match(getMarket(),state)||(!busy&&!pendingAmend&&Date.now()-received>12000))return amendmentFallback();const market=getMarket(),manage=available()&&!getDraft()&&state.can_manage,step=spec(market.symbol,state)[0],multiplier=spec(market.symbol,state)[1],mark=market.bars?.at(-1)?.close,p=state.position,entry=(state.orders||[]).filter(o=>o.conId===state.conId&&o.role==="ENTRY"&&o.owned),parent=entry.length===1?entry[0]:null;
   const identity={conId:state.conId,symbol:market.symbol,step,tick_rules:state.tick_rules||[]};
   const out=(state.orders||[]).filter(o=>o.conId===state.conId&&Number.isFinite(o.price)).map(o=>{
    let a=null,prefix="",preview=null;const remaining=Math.max(0,o.quantity-(Number.isFinite(o.filled)?o.filled:0));
    if(o.role==="ENTRY"){a=ASJRTradeAmounts.amount(o.side,o.price,mark,remaining,multiplier);prefix="Est. ";preview={side:o.side,mark,quantity:remaining,multiplier};}
    else if(o.role==="TP"||o.role==="SL"){const base=p?.conId===state.conId?p:!p&&parent&&o.owned?parent:null;if(base&&base.side!==o.side){const qty=Math.min(Math.abs(base.quantity),remaining);a=ASJRTradeAmounts.amount(base.side,base.entry??base.price,o.price,qty,multiplier);preview={side:base.side,entry:base.entry??base.price,quantity:qty,multiplier};}}
    const amendment=pendingAmend?.id===o.id&&pendingAmend.conId===o.conId&&pendingAmend.symbol===market.symbol?pendingAmend:null;
    const displayPrice=amendment?.price??o.price;
    if(amendment&&preview)a=ASJRTradeAmounts.amount(preview.side,preview.entry??displayPrice,preview.mark??displayPrice,preview.quantity,preview.multiplier);
    return {...identity,key:"order:"+o.id,id:o.id,price:displayPrice,role:o.role,side:o.side,kind:o.kind,quantity:o.quantity,remaining,filled:o.filled,status:amendment?"PendingSubmit":o.status,unconfirmed:!!amendment?.uncertain,stale:Date.now()-received>12000,preview,pnlValue:a,amount:a===null?"":prefix+ASJRTradeAmounts.text(a)+(o.role==="ENTRY"&&getStale()?" stale":""),editable:!!(!amendment&&manage&&o.status!=="PendingCancel"&&o.owned&&o.editable),removable:!!(!amendment&&manage&&o.status!=="PendingCancel"&&o.owned&&o.cancellable)};
   });
   if(p?.conId===state.conId){const a=pnl(market,state);out.push({...identity,key:"position:"+p.conId,price:p.entry,role:"POSITION",side:p.side,quantity:Math.abs(p.quantity),signedQuantity:p.quantity,status:"Broker position",stale:Date.now()-received>12000,pnlValue:a?.dollars??null,amount:a?ASJRTradeAmounts.text(a.dollars)+(getStale()?" stale":""):"",editable:false,removable:!!manage});}if(pendingAmend&&!out.some(r=>r.id===pendingAmend.id))out.push(...amendmentFallback());return out;}
  function previewAmount(r,price){const p=r.preview;if(!p)return "";const a=r.role==="ENTRY"?ASJRTradeAmounts.amount(p.side,price,p.mark,p.quantity,p.multiplier):ASJRTradeAmounts.amount(p.side,p.entry,price,p.quantity,p.multiplier);return a===null?"":(r.role==="ENTRY"?"Est. ":"")+ASJRTradeAmounts.text(a);}
  function amendLine(r,price){if(!available()||getDraft()||r.symbol!==getMarket()?.symbol||r.conId!==state?.conId)return;const o=state.orders.find(x=>x.id===r.id&&x.conId===r.conId&&x.price===r.price&&x.quantity===r.quantity&&x.role===r.role);if(o)return modify(o,price);}
  function removeLine(r){if(!available()||getDraft()||r.symbol!==getMarket()?.symbol||r.conId!==state?.conId)return;if(r.role==="POSITION"){const p=state.position;if(p?.quantity===r.signedQuantity&&p.entry===r.price)return closePosition(p);}else{const o=state.orders.find(x=>x.id===r.id&&x.conId===r.conId&&x.role===r.role&&x.price===r.price&&x.quantity===r.quantity);if(o)return cancelOrder(o);}}
  function setDragging(v){dragging=!!v;if(!v)onChange?.();}
  const settings=by("settingsDialog"),keys={multipleTrades:"multiple_trades",multiplePendingOrders:"multiple_pending_orders"};
  function lockSettings(v){settingsBusy=v;by("saveSettings").disabled=v;for(const id of Object.keys(keys))by(id).disabled=v;paint();onChange?.();}
  async function settingsRequest(body){const r=await fetch("/api/visual/settings",body?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body),signal:AbortSignal.timeout(10000)}:{cache:"no-store",signal:AbortSignal.timeout(8000)});const d=await r.json();if(!r.ok||Object.values(keys).some(k=>typeof d[k]!=="boolean"))throw Error("Settings unavailable");return d;}
  by("tradeSettings").onclick=async()=>{if(busy||dragging||settingsBusy||historyBusy)return;settings.showModal();lockSettings(true);text("settingsMessage","Loading existing V1 settings…");try{const d=await settingsRequest();for(const [id,k] of Object.entries(keys))by(id).checked=d[k];text("settingsMessage","Shared with V1. Existing orders are unchanged.");lockSettings(false);}catch(e){lockSettings(false);by("saveSettings").disabled=true;text("settingsMessage",String(e));}};
  by("closeSettings").onclick=by("cancelSettings").onclick=()=>{if(!settingsBusy)settings.close();};
  settings.addEventListener("cancel",e=>{if(settingsBusy)e.preventDefault();});
  by("saveSettings").onclick=async()=>{if(busy||settingsBusy||!confirm("Save shared paper settings? These also apply to V1."))return;const d=Object.fromEntries(Object.entries(keys).map(([id,k])=>[k,by(id).checked]));lockSettings(true);try{const saved=await settingsRequest(d);if(Object.keys(d).some(k=>saved[k]!==d[k]))throw Error("Settings response not confirmed");log("SETTINGS","Shared paper settings saved");if(typeof ASJRActionFeedback!=="undefined"){const token=ASJRActionFeedback.begin("Paper settings");ASJRActionFeedback.update(token,"Paper settings · Server confirmed saved","success");}invalidate();settings.close();}catch(e){invalidate();text("settingsMessage","Result not confirmed. Reopen settings before retrying.");}finally{lockSettings(false);if(settings.open)by("saveSettings").disabled=true;}};
  function update(){const symbol=getMarket()?.symbol;if(requestSymbol&&symbol!==requestSymbol)invalidate();paint();}
  document.addEventListener("visibilitychange",()=>{if(document.hidden)invalidate();});
  window.addEventListener("pagehide",()=>invalidate());
  return {update,invalidate,acceptAccount,submit,pendingDraft,canOpen,draftMeta,openBlockReason,openLogBlocked,lines,previewAmount,amendLine,removeLine,setDragging,setHistoryBusy(v){historyBusy=!!v;paint();onChange?.();},get busy(){return busy||dragging||settingsBusy||historyBusy;}};
 }
 return {init,match,pnl,risk,amount:ASJRTradeAmounts};
})();
if(typeof module!=="undefined")module.exports=ASJRPaperView;
