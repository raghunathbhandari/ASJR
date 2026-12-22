"use strict";
const ASJRLabels=(()=>{
 function pack(items,top,bottom,gap=18){
  const a=items.slice().sort((a,b)=>a.y-b.y).map(v=>({...v,cy:v.y}));
  if(!a.length)return a;
  gap=Math.min(gap,(bottom-top)/Math.max(1,a.length-1));
  a[0].cy=Math.max(top,a[0].y);
  for(let i=1;i<a.length;i++)a[i].cy=Math.max(a[i].y,a[i-1].cy+gap);
  a[a.length-1].cy=Math.min(bottom,a[a.length-1].cy);
  for(let i=a.length-2;i>=0;i--)a[i].cy=Math.min(a[i].cy,a[i+1].cy-gap);
  return a;
 }
 function remaining(s,tf,now){
  const b=s.bars?.at(-1);
  if(!b||!["RECEIVING","WAITING / STALE","DEMO"].includes(s.status)||!Number.isFinite(s.age)||s.age>30||!s.last_ts)return null;
  const start=Math.floor(now/tf)*tf;
  if(b.time!==start||s.last_ts<start||s.last_ts>now+5)return null;
  const sec=Math.max(0,Math.ceil(start+tf-now));
  return String(Math.floor(sec/60)).padStart(2,"0")+":"+String(sec%60).padStart(2,"0");
 }
 function draw(ctx,chart,series,s,refs,right,bottom,tf){
  if(bottom<40||right<120)return;
  const b=s.bars?.at(-1),timer=remaining(s,tf,Date.now()/1000);
  const items=refs.map(r=>({...r,y:series.priceToCoordinate(r.price)}));
  const py=b?series.priceToCoordinate(b.close):null;
  if(py!=null&&py>=0&&py<=bottom)items.push({name:timer||"LAST",price:b.close,y:py,color:"#c4c8cc",current:true});
  const labels=pack(items.filter(r=>r.y!=null&&r.y>=0&&r.y<=bottom),10,bottom-10,19);
  ctx.save();ctx.globalAlpha=1;ctx.font="11px system-ui";ctx.textBaseline="middle";
  const edge=right-5;
  for(const r of labels){
   const text=r.name+"  "+r.price.toFixed(2);
   const width=ctx.measureText(text).width+10;
   const left=edge-width;
   ctx.strokeStyle=r.color;ctx.globalAlpha=.7;ctx.lineWidth=1;ctx.beginPath();
   ctx.moveTo(edge-4,r.y);ctx.lineTo(left-9,r.y);ctx.lineTo(left-3,r.cy);ctx.lineTo(left,r.cy);ctx.stroke();
   ctx.globalAlpha=1;ctx.fillStyle="#181b1e";ctx.fillRect(left,r.cy-8,width,16);
   ctx.fillStyle=r.color;ctx.textAlign="right";ctx.fillText(text,edge-5,r.cy);
  }
  ctx.restore();
 }
 return {pack,remaining,draw};
})();
