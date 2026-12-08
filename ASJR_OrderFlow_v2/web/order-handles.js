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
    node.row=row;const y=scale?.y(row.price);
    node.line.style.display=Number.isFinite(y)&&y>=5&&y<=scale.floor-5?"flex":"none";
    if(drag?.row.key!==row.key){node.line.style.top=y+"px";node.handle.textContent=row.role+" "+row.quantity+" · "+row.price.toFixed(2)+(row.amount?" | "+row.amount:"");}
    node.line.style.width=Math.max(0,scale?.axis||0)+"px";node.handle.disabled=!row.editable;node.remove.hidden=!row.removable;node.remove.disabled=!!drag;node.remove.setAttribute("aria-label",row.role==="POSITION"?"Close position":"Cancel "+row.role);
   }
   for(const [key,node] of nodes)if(!keep.has(key)){node.line.remove();nodes.delete(key);}
  }
  return {paint,cancel};
 }
 return {create,snap,same};
})();
if(typeof module!=="undefined")module.exports=ASJROrderHandles;
