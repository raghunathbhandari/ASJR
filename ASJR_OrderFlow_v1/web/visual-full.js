"use strict";
(()=>{
 const by=id=>document.getElementById(id);
 const toggle=by("toggleTradePane"),main=by("fullMain"),scroll=by("chartScroll"),labels=by("toggleLevelLabels");
 toggle.addEventListener("click",()=>{
  const hidden=main.classList.toggle("pane-hidden");
  toggle.setAttribute("aria-expanded",String(!hidden));
  toggle.textContent=hidden?"Show trade panel":"Trade panel";
 });
 const fmt=new Intl.DateTimeFormat("en-GB",{timeZone:"Europe/London",day:"2-digit",month:"2-digit",year:"numeric",hour:"2-digit",minute:"2-digit",second:"2-digit",hourCycle:"h23"});
 function clock(){const now=new Date(),out=by("fullClock");out.textContent=fmt.format(now).replace(",","");out.dateTime=now.toISOString();}
 clock();setInterval(clock,1000);
 const mainMenu=by("fullMenu"),mainTrigger=by("fullMenuToggle"),chartMenu=by("fullChartMenu");
 const nav=mainMenu.querySelector("nav");
 function positionMain(){
  if(mainMenu.hidden)return;
  const r=mainTrigger.getBoundingClientRect();
  mainMenu.style.top=(r.bottom+6)+"px";
  mainMenu.style.left=Math.max(4,Math.min(r.left,window.innerWidth-mainMenu.offsetWidth-4))+"px";
  nav.style.maxHeight=Math.max(100,window.innerHeight-r.bottom-14)+"px";
 }
 function setMain(open){
  mainMenu.hidden=!open;mainMenu.toggleAttribute("open",open);mainTrigger.setAttribute("aria-expanded",String(open));
  if(open){chartMenu.open=false;positionMain();}
 }
 mainTrigger.addEventListener("click",()=>setMain(mainMenu.hidden));
 const groups=[...mainMenu.querySelectorAll("details.asjr-submenu")];
 for(const group of groups)group.addEventListener("toggle",()=>{
  if(group.open)for(const other of groups)if(other!==group)other.open=false;
  positionMain();
 });
 const menus=[chartMenu];
 // Main menu is a body-level portal; no native nested details or header clipping.
 const modes=[...mainMenu.querySelectorAll("[data-menu-mode]")];
 const syncModes=()=>{for(const b of modes){const source=document.querySelector('[data-chart-mode="'+b.dataset.menuMode+'"]');b.setAttribute("aria-pressed",String(source?.getAttribute("aria-pressed")==="true"));}};
 for(const b of modes)b.addEventListener("click",()=>{document.querySelector('[data-chart-mode="'+b.dataset.menuMode+'"]')?.click();syncModes();});
 mainTrigger.addEventListener("click",syncModes);
 for(const source of document.querySelectorAll("[data-chart-mode]"))source.addEventListener("click",()=>queueMicrotask(syncModes));
 function position(menu){if(!menu.open)return;const nav=menu.querySelector("nav"),r=menu.querySelector("summary").getBoundingClientRect();nav.style.top=(r.bottom+6)+"px";nav.style.maxHeight=Math.max(100,window.innerHeight-r.bottom-14)+"px";nav.style.left=Math.max(4,Math.min(r.left,window.innerWidth-nav.offsetWidth-4))+"px";}
 for(const menu of menus){
  menu.addEventListener("toggle",()=>{if(menu.open){for(const other of menus)if(other!==menu)other.open=false;position(menu);}});
  menu.querySelector("nav").addEventListener("click",e=>{if(e.target.closest("button:not(:disabled),a"))menu.open=false;});
 }
 nav.addEventListener("click",e=>{
  const item=e.target.closest("button:not(:disabled),a");
  if(item){if(item.matches("a.asjr-page-link")){const url=new URL(item.href,location.origin);url.searchParams.set("return",location.pathname+location.search);item.href=url.href;}requestAnimationFrame(()=>setMain(false));}
 });
 chartMenu.addEventListener("toggle",()=>{if(chartMenu.open)setMain(false);});
 document.addEventListener("pointerdown",e=>{if(!mainMenu.hidden&&!mainMenu.contains(e.target)&&!mainTrigger.contains(e.target))setMain(false);for(const menu of menus)if(menu.open&&!menu.contains(e.target))menu.open=false;});
 document.addEventListener("keydown",e=>{if(e.key==="Escape"){if(!mainMenu.hidden){setMain(false);mainTrigger.focus();}for(const menu of menus)if(menu.open){menu.open=false;menu.querySelector("summary").focus();}}});
 window.addEventListener("resize",()=>{positionMain();menus.forEach(position);});
 function updateLabels(){const visible=scroll.scrollLeft>2;labels.setAttribute("aria-pressed",String(visible));labels.textContent=visible?"Hide market labels":"Show market labels";}
 scroll.scrollLeft=0;updateLabels();
 scroll.addEventListener("scroll",updateLabels,{passive:true});
 labels.addEventListener("click",()=>{scroll.scrollLeft=scroll.scrollLeft>2?0:scroll.scrollWidth-scroll.clientWidth;updateLabels();});
})();
