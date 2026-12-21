"use strict";
/* ---------- Accesibilidad: tamaño del texto (se recuerda), grupo «Más herramientas» y foco ---------- */
const ZOOMS=[0.9,1,1.1,1.2,1.3];
const ZM={i:1};
function aplicarZoom(){
  document.body.style.zoom=ZOOMS[ZM.i]===1?"":String(ZOOMS[ZM.i]);
  $("#btnZm").disabled=ZM.i===0; $("#btnZp").disabled=ZM.i===ZOOMS.length-1;
}
function cambiarZoom(paso){
  const n=Math.max(0,Math.min(ZOOMS.length-1,ZM.i+paso)); if(n===ZM.i){aviso(paso>0?"Ya está en el tamaño máximo":"Ya está en el tamaño mínimo");return}
  ZM.i=n; aplicarZoom(); aviso("Texto al "+Math.round(ZOOMS[n]*100)+" %");
  api("/api/ui/guardar",{zoom:ZOOMS[n]});
}
$("#btnZm").onclick=()=>cambiarZoom(-1);
$("#btnZp").onclick=()=>cambiarZoom(1);
api("/api/ui",{}).then(r=>{if(r&&typeof r.zoom==="number"){const i=ZOOMS.indexOf(r.zoom); if(i>=0){ZM.i=i;aplicarZoom()}}});
aplicarZoom();
