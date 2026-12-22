"use strict";
/* ---------- Paleta de comandos (⌘K / Ctrl+K): ir a cualquier función o acción sin buscarla en el panel ---------- */
const PAL={items:[],vis:[],sel:0};
const palNorm=s=>String(s||"").normalize("NFD").replace(/[̀-ͯ]/g,"").toLowerCase();
function palComandos(){
  const grupo=k=>{if(k==="esperando")return "Hoy"; if(k==="recientes")return "Documentos"; const rq=document.querySelector(".rq[data-fx='"+k+"']"); if(!rq)return "Ir a"; if(rq.closest("#rqMas"))return "Más herramientas";
    let p=rq.previousElementSibling; while(p&&!p.classList.contains("rq-grupo"))p=p.previousElementSibling; return p?p.textContent:"Ir a"};
  const c=[{t:"Mi día",g:"Inicio",k:"inicio hoy resumen urgente",f:()=>irInicio()}];
  document.querySelectorAll(".rq[data-fx]").forEach(b=>{const k=b.dataset.fx; if(CTX[k])c.push({t:CTX[k].t,g:grupo(k),k:CTX[k].sub||"",f:()=>abrirFuncion(k)})});
  c.push({t:"Ajustes y reglas",g:"Ir a",k:"configuracion preferencias jornada seguridad reglas",f:()=>abrirFuncion("ajustes")});
  c.push({t:"Personalizar a Ranvi",g:"Ir a",k:"personaje cara avatar ranvi lab apariencia gafas barba cabello",f:()=>abrirFuncion("personalizar")});
  c.push(
    {t:"Nueva nota",g:"Acción",k:"apunte recordatorio tarea escribir",f:()=>{abrirFuncion("notas");setTimeout(()=>$("#notaTexto")&&$("#notaTexto").focus(),60)}},
    {t:"Revisar correo ahora",g:"Acción",k:"mail correos por responder plazos",f:()=>{abrirFuncion("correos");revisarCorreo()}},
    {t:"Revisar Descargas y Escritorio",g:"Acción",k:"organizar archivos escanear",f:()=>escanear("ambos")},
    {t:"Actualizar todo",g:"Acción",k:"calendario cifras refrescar",f:()=>actualizarTodo()},
    {t:"Preparar mi día con Claude",g:"Acción",k:"claude ordenar agenda",f:()=>{irInicio();prepararMiDia()}},
    {t:"Analizar Documentos (limpieza)",g:"Acción",k:"duplicados versiones espacio",f:()=>{abrirFuncion("limpieza");analizarLimpieza()}},
    {t:"Guardar borrador del informe semanal",g:"Acción",k:"resumen semana markdown documentos",f:()=>{abrirFuncion("resumen");informeLocal()}},
    {t:"Historial de tandas (deshacer)",g:"Acción",k:"deshacer devolver movidos organizar limpieza",f:()=>historialTandas()},
    {t:"Exportar plazos (CSV)",g:"Acción",k:"descargar excel hoja",f:()=>exportar("plazos","csv")},
    {t:"Exportar plazos a Calendario (.ics)",g:"Acción",k:"descargar calendario importar",f:()=>exportar("plazos","ics")},
    {t:"Texto más grande",g:"Vista",k:"zoom aumentar letra",f:()=>cambiarZoom(1)},
    {t:"Texto más pequeño",g:"Vista",k:"zoom reducir letra",f:()=>cambiarZoom(-1)});
  return c;
}
function palFiltrar(){
  const q=palNorm($("#palQ").value).split(/\s+/).filter(Boolean);
  PAL.vis=PAL.items.filter(x=>{const h=palNorm(x.t+" "+x.g+" "+x.k);return q.every(w=>h.includes(w))})
    .sort((a,b)=>{const na=palNorm(a.t),nb=palNorm(b.t),p=q[0]||"";return (nb.startsWith(p)-na.startsWith(p))||0}).slice(0,12);
  PAL.sel=0; palPintar();
}
function palPintar(){
  const ul=$("#palLista");
  ul.innerHTML=PAL.vis.length?PAL.vis.map((x,i)=>"<li role='option' id='pal-"+i+"' data-i='"+i+"' aria-selected='"+(i===PAL.sel)+"'><span class='pal-t'>"+esc(x.t)+"</span><span class='pal-g'>"+esc(x.g)+"</span></li>").join("")
    :"<li class='pal-nada' role='option' aria-disabled='true'>Nada coincide. Prueba con otra palabra.</li>";
  const q=$("#palQ"); if(PAL.vis.length)q.setAttribute("aria-activedescendant","pal-"+PAL.sel); else q.removeAttribute("aria-activedescendant");
  const s=ul.querySelector("[aria-selected='true']"); if(s)s.scrollIntoView({block:"nearest"});
}
function abrirPaleta(){
  const d=$("#paleta"); if(d.open)return;
  PAL.items=palComandos(); $("#palQ").value=""; palFiltrar(); d.showModal(); $("#palQ").focus();
}
function palElegir(i){
  const x=PAL.vis[i]; if(!x)return;
  $("#paleta").close(); setTimeout(()=>{try{x.f()}catch(e){aviso("No pude hacerlo: "+e.message)}},30);
}
$("#palQ").addEventListener("input",palFiltrar);
$("#palQ").addEventListener("keydown",e=>{
  if(e.key==="ArrowDown"){e.preventDefault();if(PAL.vis.length){PAL.sel=(PAL.sel+1)%PAL.vis.length;palPintar()}}
  else if(e.key==="ArrowUp"){e.preventDefault();if(PAL.vis.length){PAL.sel=(PAL.sel-1+PAL.vis.length)%PAL.vis.length;palPintar()}}
  else if(e.key==="Enter"){e.preventDefault();palElegir(PAL.sel)}
});
$("#palLista").addEventListener("click",e=>{const li=e.target.closest("li[data-i]"); if(li)palElegir(+li.dataset.i)});
$("#paleta").addEventListener("click",e=>{if(e.target===$("#paleta"))$("#paleta").close()});      // clic fuera
$("#btnPaleta").onclick=abrirPaleta;
document.addEventListener("keydown",e=>{
  if((e.metaKey||e.ctrlKey)&&!e.altKey&&!e.shiftKey&&e.key.toLowerCase()==="k"){e.preventDefault();$("#paleta").open?$("#paleta").close():abrirPaleta()}
});
