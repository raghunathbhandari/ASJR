"use strict";
const ASJROrderHandles=(()=>{
 const priceNumbers=new Intl.NumberFormat('en-GB',{minimumFractionDigits:2,maximumFractionDigits:8,useGrouping:true});
 const formatPrice=n=>Number.isFinite(n)?priceNumbers.format(n):'—';
 const count=n=>Number.isFinite(n)?n.toLocaleString('en-GB',{maximumFractionDigits:2,useGrouping:true}):'—';
 function snap(price,step,tiers=[]){if(!Number.isFinite(price)||!Number.isFinite(step)||step<=0||price<=0||price>=1e7)return null;const valid=Array.isArray(tiers)&&tiers.length&&tiers.every(t=>Number.isFinite(t.edge)&&Number.isFinite(t.step)&&t.step>0);if(!valid){const v=Number((Math.round(price/step)*step).toFixed(8));return v>0&&v<1e7?v:null;}let best=null;for(let i=0;i<tiers.length;i++){const t=tiers[i],upper=tiers[i+1]?.edge??1e7;if(price<t.edge&&i>0&&price<tiers[i-1].edge)continue;const candidate=Number((t.edge+Math.max(0,Math.round((price-t.edge)/t.step))*t.step).toFixed(8));if(candidate>=t.edge&&candidate<upper&&candidate>0&&candidate<1e7&&(best===null||Math.abs(price-candidate)<Math.abs(price-best)))best=candidate;}return best;}
 function orderLabel(row){return row.role==="POSITION"?(row.side||"")+" POSITION":row.role==="ENTRY"?(row.side||"")+" "+(row.kind==="LMT"?"LIMIT":row.kind==="MKT"?"MARKET":"ENTRY"):row.role;}
 function same(a,b){return !!a&&!!b&&a.key===b.key&&a.conId===b.conId&&a.price===b.price&&a.quantity===b.quantity&&a.role===b.role&&a.symbol===b.symbol;}
 function create(layer,adapter,onDrag){
  const nodes=new Map();let scale=null,drag=null,raised=null;
  function raise(key){raised=key;for(const [k,n] of nodes)n.line.style.zIndex=k===key?"100":"1";}
  const activity=(event,detail)=>{if(typeof ASJRLogs!=="undefined")ASJRLogs.log(event,detail);};
  function cancel(reason="cancelled"){if(!drag)return;const d=drag;drag=null;activity("DRAG "+reason.toUpperCase(),d.row.role+" "+formatPrice(d.row.price)+" → "+formatPrice(d.value));onDrag(false);}
  function paint(nextScale,rows){
   scale=nextScale;const keep=new Set();
   if(drag&&!rows.some(r=>r.editable&&same(r,drag.row)))cancel();
   for(const row of rows){
    // Keep broker labels visible even while an action is pending or read-only.
    keep.add(row.key);let node=nodes.get(row.key);
    if(!node){
     const line=document.createElement("div"),handle=document.createElement("button"),remove=document.createElement("button");
     line.className="working-order-line";handle.type=remove.type="button";remove.textContent="×";line.append(handle,remove);layer.append(line);node={line,handle,remove,row};nodes.set(row.key,node);
     line.addEventListener("pointerenter",()=>raise(node.row.key));line.addEventListener("focusin",()=>raise(node.row.key));
     handle.onpointerdown=e=>{
      raise(node.row.key);if(e.button!==0||drag||!node.row.editable||!scale)return;
      const origin={...node.row},start=e.clientY,price=scale.price,y=scale.y(origin.price);
      if(!Number.isFinite(y))return;
      e.stopPropagation();e.preventDefault();drag={row:origin,pointer:e.pointerId,start,y,price,value:origin.price};handle.setPointerCapture(e.pointerId);activity("DRAG START",origin.role+" "+formatPrice(origin.price));onDrag(true);
     };
     handle.onpointermove=e=>{if(!drag||drag.pointer!==e.pointerId||drag.row.key!==node.row.key)return;const value=snap(drag.price(drag.y+e.clientY-drag.start),drag.row.step,drag.row.tick_rules);if(value===null)return;drag.value=value;node.line.style.top=Math.max(5,Math.min(scale.floor-5,drag.y+e.clientY-drag.start))+"px";const a=adapter.previewAmount?.(drag.row,value);handle.textContent=drag.row.role+" → "+formatPrice(value)+(a?" | "+a:"")+" · proposed";};
     handle.onpointerup=e=>{if(!drag||drag.pointer!==e.pointerId||drag.row.key!==node.row.key)return;const d=drag;cancel("end");if(same(d.row,node.row)&&node.row.editable&&d.value!==d.row.price)adapter.amendLine(d.row,d.value);};
     handle.onpointercancel=()=>cancel();handle.onlostpointercapture=()=>cancel();
     remove.onclick=()=>{activity("CLICK",node.row.role==="POSITION"?"Close position":"Cancel "+node.row.role);if(!drag&&node.row.removable)adapter.removeLine(node.row);};
    }
    node.row=row;node.line.dataset.role=row.role;node.line.dataset.pending=String(["PendingSubmit","ApiPending","PendingCancel"].includes(row.status));node.line.style.zIndex=(drag?.row.key||raised)===row.key?"100":"1";node.line.dataset.pnl=row.pnlValue>0?'positive':row.pnlValue<0?'negative':'flat';const y=scale?.y(row.price);
    node.line.style.display=Number.isFinite(y)&&y>=5&&y<=scale.floor-5?"flex":"none";
    if(drag?.row.key!==row.key){node.line.style.top=y+"px";node.handle.textContent=orderLabel(row).trim()+" "+count(row.remaining??row.quantity)+" · "+formatPrice(row.price)+(row.amount?" | "+row.amount:"")+(row.unconfirmed?" · UNCONFIRMED":node.line.dataset.pending==="true"?" · PENDING":"")+(row.stale?" · LAST KNOWN":"");}
    const crowded=rows.some(other=>other.key!==row.key&&Number.isFinite(scale?.y(other.price))&&Math.abs(scale.y(other.price)-y)<24);
    node.line.style.justifyContent=crowded?(row.role==="TP"?"flex-start":row.role==="SL"?"flex-end":"center"):"center";node.line.style.width=Math.max(0,scale?.axis||0)+"px";node.handle.disabled=!row.editable;node.remove.hidden=!row.removable;node.remove.disabled=!!drag;node.remove.setAttribute("aria-label",row.role==="POSITION"?"Close position":"Cancel "+row.role);
   }
   for(const [key,node] of nodes)if(!keep.has(key)){node.line.remove();nodes.delete(key);}
  }
  return {paint,cancel};
 }
 // Local draft controls follow Institutional V1: direct DOM handles, pointer capture,
 // live field sync, tick snapping, cancel restores the original price. No broker adapter.
 function createDraft(layer,getDraft,canEdit,getMark,onChange,onDrag){
  const nodes=new Map(),fields=["entry","tp","sl"];let scale=null,active=null;
  function finish(e,commit){
   if(!active||(e&&e.pointerId!==active.pointer))return;
   const d=active;active=null;
   if((!commit||!canEdit())&&getDraft()===d.draft)d.draft[d.field]=d.original;
   if(d.node.line.hasPointerCapture?.(d.pointer))d.node.line.releasePointerCapture(d.pointer);
   if(typeof ASJRLogs!=="undefined")ASJRLogs.log("DRAFT DRAG "+(commit?"END":"CANCEL"),d.field.toUpperCase()+" "+formatPrice(d.original)+" → "+formatPrice(d.draft[d.field]));onDrag(false);onChange();
  }
  function cancel(){finish(null,false);}
  function paint(nextScale){
   scale=nextScale;const draft=getDraft();
   if(active&&(!scale||draft!==active.draft||!canEdit()))cancel();
   if(!draft||!scale){for(const n of nodes.values())n.line.remove();nodes.clear();return;}
   const step=draft.tick||(draft.symbol==="COHR"?.01:.25),multiplier=draft.multiplier||{MES:5,MNQ:2,COHR:1}[draft.symbol];
   const amounts=typeof ASJRTradeAmounts!=="undefined"?ASJRTradeAmounts:null;
   for(const field of fields){
    let node=nodes.get(field);
    if(!node){
     const line=document.createElement("div"),handle=document.createElement("button");
     line.className="draft-order-line";line.dataset.field=field;handle.type="button";handle.setAttribute("aria-label","Drag draft "+field.toUpperCase());line.append(handle);layer.append(line);node={line,handle};nodes.set(field,node);
     line.onpointerdown=e=>{
      const current=getDraft();
      if(e.button!==0||active||!current||!scale||!canEdit()||(field==="entry"&&current.kind==="MARKET"))return;
      const y=scale.y(current[field]);if(!Number.isFinite(y))return;
      e.preventDefault();e.stopPropagation();
      active={draft:current,field,original:current[field],pointer:e.pointerId,node,offset:e.clientY-layer.getBoundingClientRect().top-y};
      line.setPointerCapture(e.pointerId);if(typeof ASJRLogs!=="undefined")ASJRLogs.log("DRAFT DRAG START",field.toUpperCase()+" "+formatPrice(current[field]));onDrag(true);paint(scale);
     };
     line.onpointermove=e=>{
      if(!active||active.node!==node||active.pointer!==e.pointerId)return;
      if(getDraft()!==active.draft||!canEdit()||!scale){cancel();return;}
      const yy=Math.max(5,Math.min(scale.floor-5,e.clientY-layer.getBoundingClientRect().top-active.offset));
      const value=snap(scale.price(yy),step,getDraft().tick_rules);
      if(value!==null&&value!==active.draft[field]){active.draft[field]=value;onChange();paint(scale);}
     };
     line.onpointerup=e=>finish(e,true);line.onpointercancel=e=>finish(e,false);line.onlostpointercapture=e=>finish(e,false);
    }
    const y=scale.y(draft[field]),fixed=!canEdit()||(field==="entry"&&draft.kind==="MARKET");
    node.line.style.display=Number.isFinite(y)&&y>=0&&y<=scale.floor?"block":"none";
    node.line.style.top=y+"px";node.line.style.width=scale.axis+"px";
    // Use separate label lanes only when nearby price levels would overlap.
    const crowded=fields.some(other=>other!==field&&Number.isFinite(scale.y(draft[other]))&&Math.abs(scale.y(draft[other])-y)<24);
    node.handle.style.left=crowded?({entry:"50%",tp:"18%",sl:"82%"}[field]):"50%";
    node.line.dataset.active=String(active?.field===field);node.line.dataset.fixed=String(fixed);node.line.dataset.submitting=String(!!draft.submitting);node.line.dataset.uncertain=String(!!draft.uncertain);node.handle.disabled=fixed;
    const a=amounts?.amount(draft.side,draft.entry,field==="entry"?getMark():draft[field],draft.quantity,multiplier);
    node.handle.textContent=(field==="entry"?draft.side+" "+draft.kind+(draft.kind==="MARKET"?" REF":"")+": "+count(draft.quantity)+" - ":field.toUpperCase()+": ")+formatPrice(draft[field])+(Number.isFinite(a)?" | "+(field==="entry"?"Est. ":"")+amounts.text(a):"")+(draft.uncertain?" · UNCONFIRMED":draft.submitting?" · PENDING":"");
   }
  }
  return {paint,cancel};
 }
 return {create,createDraft,snap,same,orderLabel};
})();
if(typeof module!=="undefined")module.exports=ASJROrderHandles;
