"use strict";
(()=>{
 const toggle=document.getElementById("toggleTradePane"),main=document.getElementById("fullMain");
 toggle.addEventListener("click",()=>{
  const hidden=main.classList.toggle("pane-hidden");
  toggle.setAttribute("aria-expanded",String(!hidden));
  toggle.textContent=hidden?"Show trade panel":"Trade panel";
 });
})();
