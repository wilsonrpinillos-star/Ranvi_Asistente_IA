"use strict";
/* ---------- Tema claro / oscuro ----------
   Sin elección guardada, la ventana sigue la apariencia del Mac. Al elegir con el botón sol/luna se guarda en el motor (ui.json),
   porque el puerto cambia en cada arranque y localStorage no sobrevive. La ventana nativa también cambia (barra de título y fondo). */
(function(){
  const raiz=document.documentElement, mq=window.matchMedia("(prefers-color-scheme: light)");
  let elegido=null;                                  // "claro" | "oscuro" | null = el del Mac
  const efectivo=()=>elegido||(mq.matches?"claro":"oscuro");
  function aplicar(animar){
    const t=efectivo();
    if(animar&&document.body){document.body.classList.add("cambia-tema");setTimeout(()=>document.body.classList.remove("cambia-tema"),400)}
    if(t==="claro")raiz.setAttribute("data-tema","claro"); else raiz.removeAttribute("data-tema");
    const b=document.getElementById("btnTema");
    if(b){b.setAttribute("aria-pressed",t==="claro"?"true":"false");
      b.setAttribute("aria-label",t==="claro"?"Cambiar a modo oscuro":"Cambiar a modo claro");b.title=t==="claro"?"Modo oscuro":"Modo claro"}
    try{window.webkit.messageHandlers.ranvi.postMessage({accion:"tema",valor:t})}catch(e){
      try{window.pywebview.api.mensaje({accion:"tema",valor:t})}catch(e2){}}
  }
  aplicar(false);
  mq.addEventListener&&mq.addEventListener("change",()=>{if(!elegido)aplicar(true)});
  document.addEventListener("DOMContentLoaded",()=>{
    aplicar(false);
    const b=document.getElementById("btnTema"); if(!b)return;
    b.onclick=()=>{elegido=efectivo()==="claro"?"oscuro":"claro";aplicar(true);
      fetch("/api/ui/guardar",{method:"POST",headers:{"X-Token":document.querySelector('meta[name="ranvi-token"]').content,"Content-Type":"application/json"},body:JSON.stringify({tema:elegido})}).catch(()=>{});
      if(typeof aviso==="function")aviso(elegido==="claro"?"Modo claro":"Modo oscuro")};
    fetch("/api/ui",{method:"POST",headers:{"X-Token":document.querySelector('meta[name="ranvi-token"]').content,"Content-Type":"application/json"},body:"{}"})
      .then(r=>r.json()).then(r=>{if(r&&(r.tema==="claro"||r.tema==="oscuro")){elegido=r.tema;aplicar(false)}}).catch(()=>{});
  });
})();
