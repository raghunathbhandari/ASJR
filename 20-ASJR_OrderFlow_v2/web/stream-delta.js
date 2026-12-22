"use strict";
// Connection-local sequence. Missed or invalid patches force a fresh socket snapshot.
const ASJRStream=(()=>{
 function apply(previous,message){
  if(!Number.isSafeInteger(message.revision)||message.revision<1)throw Error("Invalid revision");
  if(message.type==="snapshot"){
   if(!message.data||!Array.isArray(message.data.bars)||typeof message.data.symbol!=="string"||!Number.isInteger(message.data.timeframe))throw Error("Invalid snapshot");
   if(previous&&message.revision<=previous.revision)throw Error("Old snapshot");
   return {revision:message.revision,data:message.data};
  }
  if(message.type!=="patch"||!previous||message.base_revision!==previous.revision||message.revision!==previous.revision+1)throw Error("Resync required");
  if(!message.set||Array.isArray(message.set)||typeof message.set!=="object"||!Array.isArray(message.remove))throw Error("Invalid patch");
  const identity=["symbol","contract","day","timeframe","bars","__proto__","constructor","prototype"];
  if([...Object.keys(message.set),...message.remove].some(k=>typeof k!=="string"||identity.includes(k)))throw Error("Patch identity change");
  const data={...previous.data,...message.set};
  for(const k of message.remove)delete data[k];
  if(message.bars!==undefined){
   const {start,tail}=message.bars;
   if(!Number.isInteger(start)||start<0||start>previous.data.bars.length||!Array.isArray(tail))throw Error("Invalid bar patch");
   data.bars=previous.data.bars.slice(0,start).concat(tail);
  }
  return {revision:message.revision,data};
 }
 return {apply};
})();
if(typeof module!=="undefined")module.exports=ASJRStream;
