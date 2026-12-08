"use strict";
const ASJROrderHandles=(()=>{
 function snap(price,step){if(!Number.isFinite(price)||!Number.isFinite(step)||step<=0||price<=0||price>=1e7)return null;const v=Number((Math.round(price/step)*step).toFixed(2));return v>0&&v<1e7?v:null;}
 function same(a,b){return !!a&&!!b&&a.key===b.key&&a.conId===b.conId&&a.price===b.price&&a.quantity===b.quantity&&a.role===b.role&&a.symbol===b.symbol;}
 function create(layer,adapter,onDrag){
  const nodes=new Map();let scale=null,drag=null;
  function cancel(){if(!drag)return;drag=null;onDrag(false);}
  function paint(nextScale,rows){
   scale=nextScale;const keep=new Set();
   if(drag&&!rows.some(r=>r.editable&&same(r,drag.row)))cancel();
   for(const row of rows){
    if(!row.editable&&!row.removable)continue;
    keep.add(row.key);let node=nodes.get(row.key);
    if(!node){
     const line=document.createElement("div"),handle=document.createElement("button"),remove=document.createElement("button");
     line.className="working-order-line";handle.type=remove.type="button";remove.textContent="×";line.append(handle,remove);layer.append(line);node={line,handle,remove,row};nodes.set(row.key,node);
     handle.onpointerdown=e=>{
      if(e.button!==0||drag||!node.row.editable||!scale)return;
      const origin={...node.row},start=e.clientY,price=scale.price,y=scale.y(origin.price);
      if(!Number.isFinite(y))return;
      e.stopPropagation();e.preventDefault();drag={row:origin,pointer:e.pointerId,start,y,price,value:origin.price};handle.setPointerCapture(e.pointerId);onDrag(true);
     };
     handle.onpointermove=e=>{if(!drag||drag.pointer!==e.pointerId||drag.row.key!==node.row.key)return;const value=snap(drag.price(drag.y+e.clientY-drag.start),drag.row.step);if(value===null)return;drag.value=value;node.line.style.top=Math.max(5,Math.min(scale.floor-5,drag.y+e.clientY-drag.start))+"px";handle.textContent=drag.row.role+" → "+value.toFixed(2)+" · proposed";};
     handle.onpointerup=e=>{if(!drag||drag.pointer!==e.pointerId||drag.row.key!==node.row.key)return;const d=drag;cancel();if(same(d.row,node.row)&&node.row.editable&&d.value!==d.row.price)adapter.amendLine(d.row,d.value);};
     handle.onpointercancel=()=>cancel();handle.onlostpointercapture=()=>cancel();
     remove.onclick=()=>{if(!drag&&node.row.removable)adapter.removeLine(node.row);};
    }
    node.row=row;node.line.dataset.role=row.role;node.line.dataset.pnl=row.pnlValue>0?'positive':row.pnlValue<0?'negative':'flat';const y=scale?.y(row.price);
    node.line.style.display=Number.isFinite(y)&&y>=5&&y<=scale.floor-5?"flex":"none";
    if(drag?.row.key!==row.key){node.line.style.top=y+"px";node.handle.textContent=row.role+" "+row.quantity+" · "+row.price.toFixed(2)+(row.amount?" | "+row.amount:"");}
    node.line.style.width=Math.max(0,scale?.axis||0)+"px";node.handle.disabled=!row.editable;node.remove.hidden=!row.removable;node.remove.disabled=!!drag;node.remove.setAttribute("aria-label",row.role==="POSITION"?"Close position":"Cancel "+row.role);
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
   onDrag(false);onChange();
  }
  function cancel(){finish(null,false);}
  function paint(nextScale){
   scale=nextScale;const draft=getDraft();
   if(active&&(!scale||draft!==active.draft||!canEdit()))cancel();
   if(!draft||!scale){for(const n of nodes.values())n.line.remove();nodes.clear();return;}
   const step=draft.symbol==="COHR"?.01:.25,multiplier={MES:5,MNQ:2,COHR:1}[draft.symbol];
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
      line.setPointerCapture(e.pointerId);onDrag(true);paint(scale);
     };
     line.onpointermove=e=>{
      if(!active||active.node!==node||active.pointer!==e.pointerId)return;
      if(getDraft()!==active.draft||!canEdit()||!scale){cancel();return;}
      const yy=Math.max(5,Math.min(scale.floor-5,e.clientY-layer.getBoundingClientRect().top-active.offset));
      const value=snap(scale.price(yy),getDraft().symbol==="COHR"?.01:.25);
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
    node.line.dataset.active=String(active?.field===field);node.line.dataset.fixed=String(fixed);node.handle.disabled=fixed;
    const a=amounts?.amount(draft.side,draft.entry,field==="entry"?getMark():draft[field],draft.quantity,multiplier);
    node.handle.textContent=(field==="entry"?draft.side+" "+draft.kind+(draft.kind==="MARKET"?" REF":"")+": "+draft.quantity+" - ":field.toUpperCase()+": ")+draft[field].toFixed(2)+(Number.isFinite(a)?" | "+(field==="entry"?"Est. ":"")+amounts.text(a):"");
   }
  }
  return {paint,cancel};
 }
 return {create,createDraft,snap,same};
})();
if(typeof module!=="undefined")module.exports=ASJROrderHandles;
