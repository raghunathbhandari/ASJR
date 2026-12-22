"use strict";
(()=>{for(const a of document.querySelectorAll("[data-workspace-link]")){
 a.addEventListener("click",()=>{const u=new URL(a.href);const current=new URL(location.href);for(const k of ["symbol","tf"]){const v=current.searchParams.get(k);if(v)u.searchParams.set(k,v);}a.href=u.href;});
}})();
