"use strict";
const TOKEN=document.querySelector('meta[name="ranvi-token"]').content;
const S={filas:[],ign:[],carpetas:[],existentes:[],filtro:"todos",busca:"",origenes:[],estado:null,cargado:false};
const $=s=>document.querySelector(s);
const esc=t=>String(t==null?"":t).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmtB=n=>n<1024?n+" B":n<1048576?(n/1024).toFixed(0)+" KB":n<1073741824?(n/1048576).toFixed(1)+" MB":(n/1073741824).toFixed(2)+" GB";
const ORIG={descargas:"Descargas",escritorio:"Escritorio"};

async function api(ruta,cuerpo){
  const o=cuerpo===undefined?{headers:{"X-Token":TOKEN}}:{method:"POST",headers:{"X-Token":TOKEN,"Content-Type":"application/json"},body:JSON.stringify(cuerpo)};
  const r=await fetch(ruta,o); let d={}; try{d=await r.json()}catch(e){d={error:"respuesta no válida"}}
  if(!r.ok&&!d.error)d.error="error "+r.status; return d;
}
let tMsg; function aviso(t){const m=$("#msg");m.textContent=t;m.classList.add("ver");clearTimeout(tMsg);tMsg=setTimeout(()=>m.classList.remove("ver"),3200)}

/* ---------- diálogo genérico ---------- */
function dialogo(titulo,html,botones){
  return new Promise(res=>{
    const d=$("#dlg"), previo=document.activeElement; $("#dlgT").textContent=titulo; $("#dlgC").innerHTML=html; const p=$("#dlgP"); p.innerHTML="";
    botones.forEach(b=>{const e=document.createElement("button");e.className="btn"+(b.primario?" primario":"");e.textContent=b.t;e.onclick=()=>{d.close();res(b.v)};p.appendChild(e)});
    d.oncancel=()=>res(null); d.addEventListener("close",()=>{if(previo&&previo.isConnected&&previo.focus)previo.focus()},{once:true}); d.showModal(); const f=p.querySelector(".primario")||p.lastChild; if(f)f.focus();
  });
}
