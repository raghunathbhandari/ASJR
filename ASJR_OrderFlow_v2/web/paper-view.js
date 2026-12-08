"use strict";
// V1 trade amount helpers; read-only paper state adapter.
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
 function init(getMarket,getDraft,getStale,log){
  const by=id=>document.getElementById(id);let state=null,controller=null,token=0,requestSymbol=null,timer=null,lastStatus=null;
  const text=(id,v)=>{const e=by(id);if(e.textContent!==v)e.textContent=v;};
  function invalidate(){token++;controller?.abort();controller=null;state=null;requestSymbol=null;paint();}
  function paint(){
   const market=getMarket(),draft=getDraft(),valid=match(market,state),d=risk(draft,market?.symbol),p=valid?pnl(market,state):null;
   text("draftRisk",d?ASJRTradeAmounts.text(d.loss):"—");text("draftReward",d?ASJRTradeAmounts.text(d.reward):"—");text("draftRR",d?.rr!=null?"1 : "+d.rr.toFixed(2):"—");
   const instrument=instruments[market?.symbol];text("instrumentMeta",instrument?"Tick "+instrument[0]+" · multiplier "+instrument[1]:"—");
   text("brokerStatus",!state?"Paper state unavailable":!valid?(state.message||"Broker or contract not confirmed"):(state.message||"Paper connected")+(state.uncertain?" · unresolved request":""));
   text("paperPnl",p?ASJRTradeAmounts.text(p.dollars)+" · "+p.points.toFixed(2)+" pts"+(getStale()?" · stale mark":""):valid&&!state.position?"Flat":"—");
   const body=by("paperRows"),data=[];if(valid){for(const x of state.positions||[])data.push(["Position",x.contract,x.side,Math.abs(x.quantity),x.entry,"Broker reported"]);for(const x of state.orders||[])data.push([x.role,x.contract,x.side,x.quantity,x.price??x.kind,x.status]);}
   const key=JSON.stringify([valid,data]);if(body.dataset.key!==key){body.dataset.key=key;body.replaceChildren();for(const values of data){const tr=document.createElement("tr");for(const value of values){const td=document.createElement("td");td.textContent=value??"—";tr.append(td);}body.append(tr);}}
   text("paperSummary",!valid?"Broker status unknown — not an empty account":data.length?"Broker-reported positions and orders":"No positions or orders reported");
  }
  async function poll(){
   const m=getMarket(),symbol=m?.symbol;if(document.hidden||!instruments[symbol]||controller)return;
   if(!by("blotter").open&&document.body.classList.contains("hide-trade"))return;
   if(requestSymbol!==symbol){state=null;requestSymbol=symbol;paint();}
   const own=++token,ctl=new AbortController(),timeout=setTimeout(()=>ctl.abort(),8000);controller=ctl;
   try{const r=await fetch("/api/visual/state?symbol="+encodeURIComponent(symbol),{cache:"no-store",signal:ctl.signal});if(!r.ok)throw Error("Trading API "+r.status);const next=await r.json();if(own!==token||getMarket()?.symbol!==symbol)return;state=next;const summary=[state.connected,state.contract,state.uncertain,state.pending,state.orders?.length,state.position?.quantity].join("/");if(summary!==lastStatus){lastStatus=summary;log("BROKER STATE",state.connected?"Paper state updated · "+(state.contract||symbol):"Paper connection unavailable");}paint();}
   catch(e){if(own===token){state=null;paint();if(lastStatus!=="unavailable"){lastStatus="unavailable";log("BROKER STATE","Paper state unavailable · "+e.name);}}}
   finally{clearTimeout(timeout);if(controller===ctl)controller=null;}
  }
  function update(){const symbol=getMarket()?.symbol;if(requestSymbol&&symbol!==requestSymbol)invalidate();paint();if(symbol&&requestSymbol!==symbol)poll();}
  timer=setInterval(poll,3000);by("blotter").addEventListener("toggle",poll);document.addEventListener("visibilitychange",()=>{if(document.hidden){invalidate();}else poll();});
  window.addEventListener("pagehide",()=>{clearInterval(timer);invalidate();});window.addEventListener("pageshow",e=>{if(e.persisted){clearInterval(timer);timer=setInterval(poll,3000);poll();}});
  return {update,invalidate};
 }
 return {init,match,pnl,risk,amount:ASJRTradeAmounts};
})();
if(typeof module!=="undefined")module.exports=ASJRPaperView;
