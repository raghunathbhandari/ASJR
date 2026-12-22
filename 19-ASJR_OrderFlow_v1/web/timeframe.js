"use strict";
(()=>{
 const tf=document.getElementById("tf");
 const buttons=[...document.querySelectorAll(".timeframe-control button[data-tf]")];
 function paint(){for(const b of buttons)b.setAttribute("aria-pressed",String(b.dataset.tf===tf.value));}
 for(const b of buttons)b.addEventListener("click",()=>{
  if(tf.value===b.dataset.tf)return;
  tf.value=b.dataset.tf;
  paint();
  tf.dispatchEvent(new Event("change",{bubbles:true}));
 });
 paint();
})();
