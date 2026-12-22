"use strict";
const ASJRChartModes=(()=>{
 const modes=["normal","footprint","balloon","line","renko"];
 const defaultBrick=s=>s==="MES"?2:s==="MNQ"?10:.5;
 function brickTicks(value,tick){
  const n=Number(value);
  return Number.isFinite(n)&&n>=tick&&n<=10000?Math.max(1,Math.round(n/tick)):Math.round(2/tick);
 }
 // Traditional two-box reversal, derived ONLY from completed source closes.
 // Display indices are deliberately separate from exchange timestamps.
 function renko(bars,tf,brick,tick,now){
  const size=brickTicks(brick,tick),out=[];
  let level=null,direction=0,sequence=0;
  const push=(o,c,sourceTime)=>{
   out.push({time:1000000000+sequence++,sourceTime,open:o*tick,close:c*tick,high:Math.max(o,c)*tick,low:Math.min(o,c)*tick});
   if(out.length>8000)out.splice(0,4000);
  };
  for(const b of bars||[]){
   if(!Number.isFinite(b.time)||!Number.isFinite(b.close)||b.time+tf>now)continue;
   const p=Math.round(b.close/tick);
   if(level===null){level=Math.floor(p/size)*size;continue;}
   // Limit pathological data or extremely small brick settings.
   if(Math.abs(p-level)>size*4000){level=Math.floor(p/size)*size;direction=0;out.length=0;continue;}
   if(direction<=0&&p>=level+(direction<0?2:1)*size){
    const o=level+(direction<0?size:0);
    push(o,o+size,b.time+tf);level=o+size;direction=1;
   }else if(direction>=0&&p<=level-(direction>0?2:1)*size){
    const o=level-(direction>0?size:0);
    push(o,o-size,b.time+tf);level=o-size;direction=-1;
   }
   while(direction>0&&p>=level+size){push(level,level+size,b.time+tf);level+=size;}
   while(direction<0&&p<=level-size){push(level,level-size,b.time+tf);level-=size;}
  }
  return out.slice(-4000);
 }
 return {modes,defaultBrick,brickTicks,renko};
})();
