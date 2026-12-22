"use strict";
/* ---------- panel de funciones de Ranvi ---------- */
const FX={actual:null,plazos:[],filtro:"pendientes",tBuscar:null};
/* Puente con la app: en Mac, WebKit; en Windows, pywebview (host/windows). Sin app (navegador), avisa. */
function nativo(m){
  try{window.webkit.messageHandlers.ranvi.postMessage(m);return true}catch(e){}
  try{if(window.pywebview&&window.pywebview.api&&window.pywebview.api.mensaje){window.pywebview.api.mensaje(m);return true}}catch(e){}
  aviso("Disponible dentro de la app");return false}
/* Cinco recuadros en el panel; las demás funciones son pestañas de su grupo (sus ids y su código no cambian). */
const GRUPOS={plazos:["plazos","agenda","resumen"],correos:["correos","esperando"],organizar:["organizar","buscar","soltar","limpieza"]};
const GRUPO_DE={};Object.keys(GRUPOS).forEach(g=>GRUPOS[g].forEach(k=>GRUPO_DE[k]=g));
function abrirFuncion(n){
  if(n==="inicio"){irInicio();return}
  if(n==="personalizar"){abrirAjustes("personalizar");return}      // «Personalizar a Ranvi» vive en Ajustes
  if(n==="recientes")n="buscar";                 // Recientes vive dentro de Buscar (lo que se ve antes de escribir)
  if(!["organizar","buscar","plazos","soltar","agenda","recientes","resumen","correos","esperando","limpieza","notas","equipo","salud","ajustes"].includes(n))return;
  document.body.classList.remove("panel-abierto");
  FX.actual=n;
  const resaltado=GRUPO_DE[n]||n;                          // las pestañas de un grupo se resaltan en el recuadro del grupo
  document.querySelectorAll(".rq").forEach(b=>b.setAttribute("aria-pressed",b.dataset.fx===resaltado?"true":"false"));
  document.querySelectorAll(".fx-tab").forEach(b=>b.setAttribute("aria-selected",b.dataset.ir===n?"true":"false"));
  document.querySelectorAll(".fx-sec").forEach(x=>x.hidden=x.id!=="fx-"+n);
  pintarCabecera(); mostrarZona();
  if(n==="buscar"){setTimeout(()=>$("#fxQ").focus(),30);if(!$("#fxQ").value.trim())cargarRecientes()}
  if(n==="plazos")cargarPlazos();
  if(n==="soltar")cargarSoltados();
  if(n==="organizar")actualizarRecuadros();
  if(n==="agenda")cargarAgenda();
  if(n==="resumen")cargarResumen();
  if(n==="correos")cargarCorreos();
  if(n==="esperando")cargarEsperando();
  if(n==="limpieza")cargarLimpieza();
  if(n==="notas"){cargarNotas();setTimeout(()=>$("#notaTexto").focus(),40)}
  if(n==="equipo")cargarEquipo();
  if(n==="ajustes")cargarAjustes();
  if(n==="salud")cargarSalud();
  const rqAbierto=document.querySelector(".rq[data-fx='"+n+"']"); if(rqAbierto&&!rqAbierto.hidden&&rqAbierto.closest("#rqMas"))$("#rqMas").open=true;     // la herramienta elegida no queda escondida
  $("#btnAjustes").setAttribute("aria-pressed",n==="ajustes"?"true":"false");
}
document.querySelectorAll(".rq").forEach(b=>b.onclick=()=>abrirFuncion(b.dataset.fx));
document.querySelectorAll(".fx-tab").forEach(b=>b.onclick=()=>abrirFuncion(b.dataset.ir));
/* Menú lateral contraíble: el estado se guarda en el motor (ui.json), porque el puerto cambia en cada arranque y localStorage no sobrevive. */
const MENU={contraido:false};
function nombreFuncion(b){const t=b.querySelector(".rq-t");return t&&t.firstChild?t.firstChild.textContent.trim():b.dataset.fx}
function ponerMenu(c,animar){
  MENU.contraido=!!c; if(!animar)document.body.classList.add("sin-anim");
  document.body.classList.toggle("panel-contraido",MENU.contraido);
  const t=$("#fxToggle"); t.setAttribute("aria-expanded",String(!MENU.contraido));
  t.setAttribute("aria-label",MENU.contraido?"Expandir el menú de funciones":"Contraer el menú de funciones"); t.title=MENU.contraido?"Expandir el menú (⌘B)":"Contraer el menú (⌘B)";
  document.querySelectorAll(".rq").forEach(b=>{b.setAttribute("aria-label",nombreFuncion(b));});
  ocultarTip(); if(!animar)requestAnimationFrame(()=>requestAnimationFrame(()=>document.body.classList.remove("sin-anim")));
}
$("#fxToggle").onclick=()=>{ponerMenu(!MENU.contraido,true);api("/api/ui/guardar",{panel_contraido:MENU.contraido})};
document.addEventListener("keydown",e=>{
  if((e.metaKey||e.ctrlKey)&&!e.shiftKey&&!e.altKey&&e.key.toLowerCase()==="b"&&!(e.target.closest&&e.target.closest("input,textarea,select,[contenteditable]"))&&window.matchMedia("(min-width:901px)").matches){
    e.preventDefault(); $("#fxToggle").click()}
});
function ocultarTip(){$("#fxTip").classList.remove("ver")}
function mostrarTip(b){
  if(!MENU.contraido)return; const tip=$("#fxTip"), r=b.getBoundingClientRect(), v=(b.querySelector(".rq-v")||{}).textContent||"", d=(b.querySelector(".rq-d")||{}).textContent||"";
  tip.textContent=nombreFuncion(b)+(v?" · "+v:"")+(d&&d!=="…"?" — "+d:""); tip.style.top=(r.top+r.height/2-tip.offsetHeight/2)+"px"; tip.style.right=(window.innerWidth-r.left+12)+"px"; tip.classList.add("ver");
  tip.style.top=(r.top+r.height/2-tip.offsetHeight/2)+"px";
}
$("#fxToggle").addEventListener("mouseenter",()=>{if(!MENU.contraido)return;const t=$("#fxTip"),r=$("#fxToggle").getBoundingClientRect();t.textContent="Expandir  ⌘B";t.style.right=(window.innerWidth-r.left+12)+"px";t.style.top=(r.top+r.height/2-t.offsetHeight/2)+"px";t.classList.add("ver")});
$("#fxToggle").addEventListener("mouseleave",ocultarTip);
document.querySelectorAll(".rq").forEach(b=>{b.addEventListener("mouseenter",()=>mostrarTip(b));b.addEventListener("focus",()=>{if(b.matches(":focus-visible"))mostrarTip(b)});b.addEventListener("mouseleave",ocultarTip);b.addEventListener("blur",ocultarTip)});
$("#funciones").addEventListener("scroll",ocultarTip);
api("/api/ui",{}).then(r=>{if(r&&!r.error&&r.panel_contraido)ponerMenu(true,false);if(r&&!r.error&&(r.personaje==="lab"||r.personaje==="clasico"))ranviVisual(r.personaje)});
$("#btnPanel").onclick=()=>document.body.classList.toggle("panel-abierto");
/* cajón de funciones (ventana estrecha): se cierra con Esc o tocando fuera */
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&document.body.classList.contains("panel-abierto")&&!document.querySelector("dialog[open]"))document.body.classList.remove("panel-abierto")});
$("#contenido").addEventListener("click",()=>document.body.classList.remove("panel-abierto"));
document.body.addEventListener("click",e=>{if(e.target===document.body)document.body.classList.remove("panel-abierto")});   // el velo detrás del cajón
document.querySelectorAll("[data-scan2]").forEach(b=>b.onclick=()=>escanear(b.dataset.scan2));
const ARCHIVO_ICO=n=>{const e=(n.split(".").pop()||"").toLowerCase();return e==="pdf"?"📕":["doc","docx"].includes(e)?"📘":["xls","xlsx","csv"].includes(e)?"📗":["ppt","pptx"].includes(e)?"📙":["png","jpg","jpeg","gif","heic"].includes(e)?"🖼️":"📄"};
const cuando=h=>h<0?"vencido hace "+(-h)+" día"+(h===-1?"":"s")+" hábil"+(h===-1?"":"es"):h===0?"vence hoy":h===1?"vence mañana":"en "+h+" días hábiles";
const urg=p=>p.hecho?"u-hecho":p.habiles<0?"u-vencido":p.habiles===0?"u-hoy":p.habiles<=3?"u-pronto":"u-ok";
const fechaLarga=f=>{const d=new Date(f+"T12:00:00");return d.toLocaleDateString("es-CO",{weekday:"short",day:"numeric",month:"short",year:"numeric"})};

/* recuadros: cifras vivas */
async function actualizarRecuadros(){
  const [v,pl,co,es]=await Promise.all([api("/api/vigilancia"),api("/api/plazos/resumen",{}),api("/api/correos/resumen",{}),api("/api/esperando/resumen",{})]);
  if(!es.error){$("#vEsp").textContent=es.pendientes||"";
    $("#dEsp").textContent=!es.actualizado?"aún sin revisar":es.pendientes?(es.largos?es.largos+" con "+es.dias_largo+"+ días":"respuesta de otros"):"nadie te debe respuesta";
    document.querySelectorAll(".tab-esp").forEach(x=>x.textContent=es.pendientes||"")}
  if(!co.error){$("#vCor").textContent=co.pendientes||"";
    document.querySelectorAll(".tab-cor").forEach(x=>x.textContent=co.pendientes||"")}
  if(!co.error||!es.error){            // un solo recuadro «Correos»: lo que debes responder y lo que esperas
    const sin=(co.error||!co.actualizado)&&(es.error||!es.actualizado), c=co.error?0:co.pendientes, e=es.error?0:es.pendientes;
    const t=sin?"aún sin revisar":(!c&&!e)?"al día":[c?c+" por responder"+(!e&&co.atrasados?" ("+co.atrasados+" con "+co.dias_aviso+"+ días)":""):"",e?e+" esperan":""].filter(Boolean).join(" · ");
    $("#dCor").textContent=t; $("#dCor").title=t}
  if(!v.error){$("#vOrg").textContent=v.total||"";$("#dOrg").textContent=v.total?(v.total===1?"archivo esperando":"archivos esperando"):"todo en orden";
    $("#orgTexto").textContent=v.total?("Hay "+v.total+" archivo(s) en Descargas o Escritorio que Ranvi sabe organizar. Revísalos y aplica."):"Descargas y Escritorio están en orden."}
  if(typeof cargarAutonomia==="function")cargarAutonomia();
  if(!pl.error){$("#vPla").textContent=pl.semana||"";
    $("#dPla").textContent=pl.vencidos?(pl.vencidos+" vencido"+(pl.vencidos>1?"s":"")):pl.proximo?("próximo: "+cuando(pl.proximo.habiles).replace("vence ","")):(pl.revisando?"revisando documentos…":"nada pendiente");
    $("#fxEstado").textContent=pl.revisando?("Revisando Documentos para plazos ("+pl.progreso[0]+" de "+pl.progreso[1]+")…"):"Todo ocurre en tu Mac."}
}
setInterval(()=>{if(!document.hidden)actualizarRecuadros()},30000);
function actualizarLimpiezaRecuadro(){api("/api/limpieza/resumen",{}).then(r=>{if(!r.error)actualizarLimRecuadro(r)})}
setInterval(()=>{if(!document.hidden)actualizarNotasRecuadro()},60000);
setInterval(()=>{if(!document.hidden&&FX.actual!=="limpieza")actualizarLimpiezaRecuadro()},60000);

/* buscar */
$("#fxQ").addEventListener("input",()=>{clearTimeout(FX.tBuscar);FX.tBuscar=setTimeout(buscarDocs,160)});
async function buscarDocs(){
  const q=$("#fxQ").value.trim(); const ul=$("#fxRes");
  $("#recBloque").hidden=!!q;                     // sin texto se ven los recientes; al escribir, los resultados
  if(!q){ul.innerHTML="";return}
  const d=await api("/api/buscar",{q});
  if(d.error){ul.innerHTML="<li class='fx-vacio'>"+esc(d.error)+"</li>";return}
  pintarBusqueda(q,d.resultados,[]);
}
/* nombre y carpeta primero; «Buscar dentro» consulta el contenido con Spotlight (local) y añade los fragmentos */
function pintarBusqueda(q,nombres,dentro,buscando){
  const ul=$("#fxRes"), todos=nombres.concat(dentro);
  const fila=(r,i)=>"<li class='fx-item' data-i='"+i+"'><div class='t'>"+(r.tipo==="carpeta"?"📁":ARCHIVO_ICO(r.nombre))+" "+esc(r.nombre)+"</div><div class='m'>"+esc(r.dir||"Documentos")+(r.mtime?" · "+esc(r.mtime):"")+"</div>"
    +(r.fragmento?"<div class='m frag'>"+esc(r.fragmento)+"</div>":"")
    +"<div class='fx-acc'><button data-b='abrir'>Abrir</button><button data-b='finder'>Mostrar en Finder</button>"+(r.tipo==="archivo"?"<button class='claude' data-b='claude'>Llevar a Claude</button>":"")+"</div></li>";
  let h="";
  if(!nombres.length&&!dentro.length&&!buscando)h+="<li class='fx-vacio'>No encuentro nada con «"+esc(q)+"» en los nombres.</li>";
  h+=nombres.map((r,i)=>fila(r,i)).join("");
  if(dentro.length)h+="<li class='fx-sub' role='presentation'>Dentro de los documentos</li>"+dentro.map((r,i)=>fila(r,nombres.length+i)).join("");
  else if(buscando)h+="<li class='fx-vacio'>Buscando dentro de los documentos…</li>";
  else if(dentro.encontrado===0)h+="<li class='fx-vacio'>Tampoco dentro de los documentos.</li>";
  if(!buscando&&!dentro.hecho)h+="<li class='fx-pie'><button class='enlace' data-b='contenido'>Buscar también dentro de los documentos</button> <span class='m'>Usa el índice de tu Mac; nada sale de él.</span></li>";
  ul.innerHTML=h;
  if(!nombres.length&&!dentro.length&&!buscando&&dentro.hecho)reaccion("pensando",1400,null," ");
  ul.onclick=async e=>{const b=e.target.closest("button[data-b]");if(!b)return;
    if(b.dataset.b==="contenido"){
      pintarBusqueda(q,nombres,[],true);
      const c=await api("/api/buscar",{q,contenido:true});
      const lista=(c.resultados||[]).filter(x=>!nombres.some(n=>n.rel===x.rel)); lista.hecho=true; lista.encontrado=lista.length;
      if(c.error)aviso(c.error); if($("#fxQ").value.trim()===q)pintarBusqueda(q,nombres,lista); return}
    const r=todos[+b.closest("li").dataset.i];
    if(b.dataset.b==="abrir")await api("/api/abrir",{ruta:r.rel});
    if(b.dataset.b==="finder")await api("/api/mostrar",{ruta:r.rel});
    if(b.dataset.b==="claude"&&nativo({accion:"claude",archivo:r.rel,texto:"Revisa el documento adjunto «"+r.nombre+"» (Documentos/"+r.dir+"). Dime de qué trata, qué decisiones o compromisos contiene y si tiene plazos o tareas para mí."}))aviso("Claude abierto: pega (⌘V) para adjuntar el documento");
  }
}

/* plazos */
async function cargarPlazos(){
  const d=await api("/api/plazos",{}); if(d.error){$("#plaLista").innerHTML="<li class='fx-vacio'>"+esc(d.error)+"</li>";return}
  FX.plazos=d.plazos; pintarPlazos(d.resumen);
  if(d.resumen.vencidos)reaccion("sorpresa",1500,null,"Tienes "+d.resumen.vencidos+" plazo(s) vencido(s).");
}
function pintarPlazos(res){
  const F=[["pendientes","Pendientes"],["documento","Documentos"],["correo","Correo"],["calendario","Calendario"],["pospuestos","Pospuestos"],["hechos","Hechos"],["atendidos","Atendidos"]];
  const pasa=(p,k)=>k==="pospuestos"?p.pospuesto:k==="hechos"?p.estado==="hecho":k==="atendidos"?p.estado==="atendido":p.hecho||p.pospuesto?false:(k==="pendientes"||p.fuente===k);
  const n=k=>FX.plazos.filter(p=>pasa(p,k)).length;
  $("#plaFiltros").innerHTML=F.map(([k,t])=>"<span class='chip' role='button' tabindex='0' data-pf='"+k+"' aria-pressed='"+(FX.filtro===k)+"'>"+t+"<span class='n'>"+n(k)+"</span></span>").join("")
    +"<span class='chip' role='button' tabindex='0' data-pf='_proceso' aria-pressed='"+(!!FX.porProceso)+"' title='Agrupa los plazos por proceso o programa (PROG, Doctorado, Certificación…), según las reglas de Ranvi'>Por proceso</span>"
    +"<span style='margin-left:auto;display:flex;gap:10px'><button class='enlace' id='plaCorreo'>Revisar correo ahora</button><button class='enlace' id='plaAct'>Actualizar</button></span>";
  const vis=FX.plazos.filter(p=>pasa(p,FX.filtro));
  const FU={documento:"📄 Documento",correo:"✉️ Correo",calendario:"📅 Calendario"};
  if(FX.porProceso)vis.sort((a,b)=>(a.proceso?0:1)-(b.proceso?0:1)||(a.proceso||"").localeCompare(b.proceso||"","es"));   // estable: dentro de cada proceso queda el orden por fecha
  let procPrev=null;
  const cabeza=p=>{if(!FX.porProceso||p.proceso===procPrev)return"";procPrev=p.proceso;
    const n=vis.filter(x=>x.proceso===p.proceso).length;
    return "<li class='fx-vacio' style='list-style:none;font-weight:600;margin-top:10px'>"+esc(p.proceso||"Sin proceso")+" · "+n+"</li>"};
  $("#plaLista").innerHTML=vis.length?vis.map(p=>cabeza(p)+"<li class='fx-item"+(p.hecho?" hecho":"")+"' data-id='"+esc(p.id)+"'><div class='t'><span class='punto "+urg(p)+"'></span>"+esc(p.titulo)+"</div>"
    +"<div class='m'><b>"+esc(fechaLarga(p.fecha))+"</b> · "+esc(cuando(p.habiles))+"</div>"
    +"<div class='m'>"+FU[p.fuente]+(p.donde?" · "+esc(p.donde):"")+" · "+esc(p.motivo)+"</div>"
    +(p.frase?"<div class='f'>"+esc(p.frase.slice(0,220))+"</div>":"")
    +(p.atendido?"<div class='m'><b>Atendido</b>: fuera del análisis (no cuenta ni avisa).</div>":"")+etiquetasPosponer(p)
    +"<div class='fx-acc'><button data-pa='abrir'>Abrir</button>"+(p.hecho?"<button data-pa='pendiente'>Volver a pendiente</button>"
      :p.pospuesto?"<button data-pa='reanudar'>Que vuelva ya</button>"
      :"<button data-pa='hecho'>Hecho ✓</button><button data-pa='atendido' title='Ya se gestionó: sale del análisis y Ranvi no vuelve a avisar'>Atendida</button>"
        +(p.posponible?"<button data-pa='posponer' title='Que desaparezca y vuelva un día concreto'>Posponer…</button>":""))
    +(!p.hecho&&!p.pospuesto&&p.fuente!=="calendario"?"<button data-pa='calendario' title='Crea un evento de día completo en tu Calendario, sin invitados, con aviso la tarde anterior'>Añadir a Calendario</button>":"")
    +"<button data-pa='descartar' title='No es un plazo: no volver a mostrarlo'>No es un plazo</button><button class='claude' data-pa='claude'>Llevar a Claude</button></div></li>").join("")
    :"<li class='fx-vacio'>"+(FX.filtro==="hechos"?"Aún no has marcado plazos como hechos.":FX.filtro==="atendidos"?"Aún no has marcado plazos como atendidos.":FX.filtro==="pospuestos"?"No tienes plazos pospuestos.":"Nada por aquí. ")+"</li>";
  $("#plaNota").textContent=(res&&res.revisando?"Revisando Documentos ("+res.progreso[0]+" de "+res.progreso[1]+"); la lista se completará sola. ":"")
    +"Correo: "+(res&&res.correo_revisado?"revisado el "+new Date(res.correo_revisado*1000).toLocaleString("es-CO",{weekday:"long",day:"numeric",month:"short",hour:"2-digit",minute:"2-digit"})+" ("+res.correo_n+" correos)":"aún sin revisar")
    +". Se revisa solo los lunes (Outlook institucional: últimos 3 días; Gmail: 21 días) o cuando pulses «Revisar correo ahora». Documentos y Calendario se revisan solos. Derechos de petición: Ley 1755 de 2015, en días hábiles con festivos de Colombia.";
}
async function actualizarPlazos(){await api("/api/plazos/actualizar",{});nativo({accion:"actualizarFuentes"});aviso("Actualizando documentos y calendario…");setTimeout(cargarPlazos,4000)}
function revisarCorreo(){
  if(!nativo({accion:"revisarCorreo"}))return;
  aviso("Revisando el correo en Mail (puede tardar unos minutos)…");reaccion("pensando",2500,null,"Reviso tu correo…");
  if(FX.actual==="correos"){setTimeout(cargarCorreos,60000);setTimeout(cargarCorreos,180000)}
  else if(FX.actual==="esperando"){setTimeout(cargarEsperando,60000);setTimeout(cargarEsperando,180000)}else setTimeout(cargarPlazos,90000);
}
$("#plaFiltros").addEventListener("click",async e=>{
  if(e.target.id==="plaAct"){actualizarPlazos();return}
  if(e.target.id==="plaCorreo"){revisarCorreo();return}
  const c=e.target.closest("[data-pf]");if(c){if(c.dataset.pf==="_proceso")FX.porProceso=!FX.porProceso;else FX.filtro=c.dataset.pf;pintarPlazos()}});
$("#plaLista").addEventListener("click",async e=>{
  const b=e.target.closest("button[data-pa]");if(!b)return;const p=FX.plazos.find(x=>x.id===b.closest("li").dataset.id);if(!p)return;const a=b.dataset.pa;
  if(a==="abrir"){await abrirPlazo(p);return}
  if(a==="claude"){claudePlazo(p);return}
  if(a==="calendario"){nativo({accion:"plazoCalendario",id:p.id,titulo:p.titulo,fecha:p.fecha,detalle:[p.motivo,p.donde,p.frase].filter(Boolean).join(" · ")});return}
  let extra={};
  if(a==="posponer"){extra=await elegirRegreso(p.titulo,p.fecha);if(!extra)return}
  const r=await api("/api/plazos/marcar",Object.assign({id:p.id,accion:a},extra));
  if(r.error){aviso(r.error);reaccion("molesto",1200);return}
  if(a==="posponer")avisoPospuesto(r);
  if(a==="reanudar")reaccion("sorpresa",1000,null,"¡De vuelta!");
  if(!r.error){if(a==="hecho")reaccion("feliz",1400,null,"¡Uno menos!");if(a==="atendido")reaccion("guino",1200,null,"Atendido. Lo saco del análisis.");if(a==="descartar")reaccion("guino",1000,null,"Entendido, no es un plazo.");await cargarPlazos();actualizarRecuadros()}
});
function claudePlazo(p){
    const txt=p.fuente==="correo"
      ?"Ayúdame a responder este correo antes de su plazo.\nAsunto: "+p.titulo+"\nCuenta y remitente: "+p.donde+"\nPlazo: "+fechaLarga(p.fecha)+" ("+cuando(p.habiles)+"). "+p.motivo+"\nFragmento: "+p.frase
      :"Ayúdame con este "+(p.fuente==="documento"?"documento adjunto «"+p.titulo+"»":"compromiso del calendario «"+p.titulo+"»")+".\nPlazo: "+fechaLarga(p.fecha)+" ("+cuando(p.habiles)+"). "+p.motivo+"\nContexto: "+p.frase+"\nPrepárame la respuesta o el entregable.";
    if(nativo({accion:"claude",texto:txt,archivo:p.fuente==="documento"?p.ref:""}))aviso(p.fuente==="documento"?"Claude abierto: pega (⌘V) para adjuntar el documento":"Claude abierto con el correo");
}
async function abrirPlazo(p){if(p.fuente==="documento")await api("/api/plazos/abrir",{ruta:p.ref});else if(p.fuente==="correo")nativo({accion:"correo",id:p.ref});else nativo({accion:"calendario"})}

/* posponer («Recordármelo el…»): común a Plazos y Correos */
const diaCorto=f=>new Date(f+"T12:00:00").toLocaleDateString("es-CO",{weekday:"short",day:"numeric",month:"short"});
const diaLargo2=f=>new Date(f+"T12:00:00").toLocaleDateString("es-CO",{weekday:"long",day:"numeric",month:"long"});
async function elegirRegreso(titulo,vence){
  const o=await api("/api/posponer/opciones",vence?{vence}:{});
  if(o.error){aviso(o.error);return null}
  const nota=o.limite?"<p class='gris' style='font-size:12px'>Como es un plazo, volverá como muy tarde el "+esc(diaLargo2(o.limite))+" (un día hábil antes de que venza).</p>":"";
  const r=await dialogo("Posponer",
    "<p>¿Cuándo quieres que vuelva <b>"+esc(titulo)+"</b>? Hasta entonces no aparece en la lista, no cuenta en las cifras y Ranvi no avisa de él.</p>"+nota
    +"<label class='fila-ajuste'><span>Otra fecha: <input type='date' id='posF' class='campo' style='width:auto' min='"+esc(o.min)+"'"+(o.limite?" max='"+esc(o.limite)+"'":"")+"></span></label>",
    o.opciones.map(x=>({t:x.etiqueta+" · "+diaCorto(x.fecha),v:x.opcion})).concat([{t:"Usar la otra fecha",v:"fecha"},{t:"Cancelar",v:null}]));
  if(!r)return null;
  if(r==="fecha"){const f=$("#posF")?$("#posF").value:"";if(!f){aviso("Elige una fecha");return null}return{hasta:f}}
  return{opcion:r};
}
function avisoPospuesto(r){
  const t="Vuelve el "+diaLargo2(r.hasta)+(r.recortado?" (un día hábil antes de que venza)":"")+".";
  aviso(t); reaccion("durmiendo",1500,null,r.veces>=3?"Ya lo pospusiste "+r.veces+" veces…":"Te lo recuerdo el "+diaCorto(r.hasta)+".");
}
const etiquetasPosponer=x=>(x.vuelve_hoy?"<div class='m tag-vuelve'>⏰ Volvió de posponer"+(x.pospuesto_hasta?" ("+esc(diaCorto(x.pospuesto_hasta))+")":"")+"</div>":"")
  +(x.nuevo_mensaje?"<div class='m tag-vuelve'>✉️ Llegó un mensaje nuevo: vuelve antes de lo previsto.</div>":"")
  +(x.veces_pospuesto>=3&&!x.pospuesto?"<div class='m tag-veces'>Lo has pospuesto "+x.veces_pospuesto+" veces: ¿lo marcas como «Atendida» o lo preparas con Claude?</div>":"")
  +(x.pospuesto?"<div class='m tag-vuelve'>💤 Pospuesto: vuelve el "+esc(diaLargo2(x.pospuesto_hasta))+"</div>":"");

/* correos por responder (fase 3) */
const CO={lista:[],filtro:"todos",texto:"",res:null};
const espera=d=>d===0?"llegó hoy":"hace "+d+" día"+(d===1?"":"s")+" hábil"+(d===1?"":"es")+" sin respuesta";
const fl=f=>new Date(f).toLocaleDateString("es-CO",{weekday:"short",day:"numeric",month:"short"})+" "+new Date(f).toLocaleTimeString("es-CO",{hour:"2-digit",minute:"2-digit"});
const urgC=c=>c.estado!=="pendiente"?"u-hecho":c.dias>=10?"u-vencido":c.dias>=(CO.res?CO.res.dias_aviso:3)?"u-hoy":c.dias>=1?"u-pronto":"u-ok";
async function cargarCorreos(){
  const d=await api("/api/correos",{todos:CO.filtro==="resueltos"||CO.filtro==="pospuestos"}); if(d.error){$("#corLista").innerHTML="<li class='fx-vacio'>"+esc(d.error)+"</li>";return}
  CO.lista=d.correos; CO.texto=d.texto; CO.res=d.resumen; pintarCorreos();
  if(d.resumen.atrasados)reaccion("pensando",1600,null,d.resumen.atrasados+" correo(s) llevan días esperando.");
}
function pintarCorreos(){
  const r=CO.res||{}, pend=CO.lista.filter(c=>c.estado==="pendiente");
  const F=[["todos","Todos",pend.length],["trabajo",G("trabajo"),pend.filter(c=>c.grupo==="trabajo").length],["emprendimiento",G("emprendimiento"),pend.filter(c=>c.grupo==="emprendimiento").length],
    ["atrasados",(r.dias_aviso||3)+"+ días",pend.filter(c=>c.dias>=(r.dias_aviso||3)).length],["pospuestos","Pospuestos",r.pospuestos||null],["resueltos","Resueltos",null]];
  $("#corFiltros").innerHTML=F.map(([k,t,n])=>"<span class='chip' role='button' tabindex='0' data-cf='"+k+"' aria-pressed='"+(CO.filtro===k)+"'>"+t+(n==null?"":"<span class='n'>"+n+"</span>")+"</span>").join("");
  const vis=CO.filtro==="resueltos"?CO.lista.filter(c=>c.estado!=="pendiente"&&c.estado!=="pospuesto"):CO.filtro==="pospuestos"?CO.lista.filter(c=>c.estado==="pospuesto"):pend.filter(c=>CO.filtro==="todos"||(CO.filtro==="atrasados"?c.dias>=(r.dias_aviso||3):c.grupo===CO.filtro));
  $("#corLista").innerHTML=vis.length?vis.map(c=>"<li class='fx-item"+(c.estado!=="pendiente"?" hecho":"")+"' data-id='"+esc(c.id)+"'><div class='t'><span class='punto "+urgC(c)+"'></span>"+esc(c.asunto)+"</div>"
    +"<div class='m'><b>"+esc(c.remitente)+"</b>"+(c.direccion&&c.direccion!==c.remitente?" · "+esc(c.direccion):"")+"</div>"
    +"<div class='m'>"+esc(c.grupo_nombre)+" · "+esc(c.cuenta)+" · "+esc(fl(c.fecha))+" · <b>"+esc(c.estado==="pendiente"?espera(c.dias):c.por_que)+"</b>"+(c.leido?"":" · sin leer")+(c.pide&&c.estado==="pendiente"?" · pide algo":"")+"</div>"
    +(c.fragmento?"<div class='f'>"+esc(c.fragmento.slice(0,200))+"</div>":"")+etiquetasPosponer(c)
    +"<div class='fx-acc'><button data-ca='abrir'>Abrir en Mail</button>"
    +(c.estado==="pendiente"?"<button class='claude' data-ca='claude'>Responder con Claude</button><button data-ca='respondido'>Ya respondí ✓</button><button data-ca='atendido' title='Ya lo resolviste por otra vía: sale del análisis, Ranvi no vuelve a avisar y queda leído en Mail'>Atendida</button><button data-ca='posponer' title='Que desaparezca y vuelva un día concreto'>Posponer…</button><button data-ca='no_requiere' title='No volver a mostrarlo; queda leído en Mail'>No requiere respuesta</button>"
      :c.estado==="pospuesto"?"<button data-ca='reanudar'>Que vuelva ya</button>":"<button data-ca='pendiente'>Volver a pendiente</button>")+"</div></li>").join("")
    :"<li class='fx-vacio'>"+(!r.actualizado?"Aún no he revisado tu correo. Pulsa «Revisar correo ahora» (con Mail abierto).":CO.filtro==="resueltos"?"Nada resuelto en los últimos días.":CO.filtro==="pospuestos"?"No tienes correos pospuestos.":"¡Al día! No hay correos esperando respuesta.")+"</li>";
  $("#corClaude").hidden=!pend.length;
  $("#corNota").textContent="Revisado: "+(r.actualizado?new Date(r.actualizado*1000).toLocaleString("es-CO",{weekday:"long",day:"numeric",month:"short",hour:"2-digit",minute:"2-digit"})+" ("+r.revisados+" correos recientes de tus bandejas de entrada)":"aún no")
    +". Sale de la app Mail (Outlook institucional y Gmail) una vez al día o al pulsar «Revisar correo ahora». Cuenta como respondido lo que Mail marca así o lo que respondiste después con el mismo asunto; no cuentan los automáticos, los envíos masivos ni aquellos en los que solo estás en copia (míralos en «Resueltos» y devuélvelos a pendiente si hace falta). Días hábiles de Colombia.";
}
$("#corFiltros").addEventListener("click",e=>{const c=e.target.closest("[data-cf]");if(!c)return;const todos=k=>k==="resueltos"||k==="pospuestos";const antes=CO.filtro;CO.filtro=c.dataset.cf;todos(antes)!==todos(CO.filtro)?cargarCorreos():pintarCorreos()});
$("#corRevisar").onclick=()=>revisarCorreo();
/* «Priorizar y redactar con Claude»: primero eliges qué correos y qué quieres que haga Claude; cada correo viaja con su contexto
   (cuenta, remitente, fecha, espera, si pide algo y un extracto). Máximo 15 por vez para que Claude los pueda leer bien. */
const MAX_CLAUDE=15;
const PEDIDOS_CLAUDE={
  priorizar:"Prioriza cuáles debo responder primero y por qué, indica cuáles puedo resolver con una respuesta breve y propón un borrador corto para los tres más urgentes.",
  solo:"Solo prioriza: dime en qué orden debo responderlos y por qué, y qué necesito tener a la mano para cada uno. No redactes nada todavía.",
  todos:"Prioriza y redacta un borrador de respuesta para cada uno, del más urgente al menos urgente."};
async function priorizarCorreos(){
  const pend=CO.lista.filter(c=>c.estado==="pendiente");
  if(!pend.length){aviso("No hay correos pendientes que llevar a Claude");return}
  const dias=(CO.res&&CO.res.dias_aviso)||3, sel=new Set(pend.filter(c=>c.dias>=dias||c.pide).slice(0,MAX_CLAUDE).map(c=>c.id));
  if(!sel.size)pend.slice(0,10).forEach(c=>sel.add(c.id));
  const filas=pend.map(c=>"<label class='sel-fila'><input type='checkbox' data-id='"+esc(c.id)+"'"+(sel.has(c.id)?" checked":"")+" aria-label='"+esc(c.asunto)+"'>"
    +"<span class='punto "+urgC(c)+"'></span><span class='sel-t'><b>"+esc(c.asunto)+"</b><span class='gris'>"+esc(c.remitente)+" · "+esc(c.grupo_nombre)+" · "+esc(espera(c.dias))
    +(c.pide?" · pide algo":"")+(c.leido?"":" · sin leer")+"</span></span></label>").join("");
  const html="<p class='gris' style='margin-top:0'>Elige los correos que quieres llevar a Claude (máximo "+MAX_CLAUDE+"). Cada uno viaja con su remitente, fecha, espera y un extracto del texto.</p>"
    +"<div class='sel-atajos'><button type='button' class='chip' data-q='todos'>Todos</button><button type='button' class='chip' data-q='ninguno'>Ninguno</button>"
    +"<button type='button' class='chip' data-q='atrasados'>"+dias+"+ días</button><button type='button' class='chip' data-q='pide'>Piden algo</button>"
    +"<button type='button' class='chip' data-q='trabajo'>"+esc(G("trabajo"))+"</button><button type='button' class='chip' data-q='emprendimiento'>"+esc(G("emprendimiento"))+"</button></div>"
    +"<div class='sel-lista' role='group' aria-label='Correos pendientes'>"+filas+"</div>"
    +"<label class='sel-modo'>Qué quieres que haga Claude <select id='selModo' class='campo'><option value='priorizar'>Priorizar y proponer borradores para los más urgentes</option>"
    +"<option value='solo'>Solo priorizar</option><option value='todos'>Priorizar y redactar una respuesta para cada uno</option></select></label>"
    +"<p class='gris sel-cuenta' id='selCuenta' aria-live='polite'></p>";
  const p=dialogo("Correos para Claude",html,[{t:"Cancelar",v:null},{t:"Llevar a Claude",v:"ok",primario:true}]);
  const cajas=()=>[...document.querySelectorAll("#dlgC .sel-fila input")], ok=$("#dlgP .primario");
  const contar=()=>{const n=cajas().filter(x=>x.checked).length;
    $("#selCuenta").textContent=n+" de "+pend.length+" seleccionados"+(n>MAX_CLAUDE?" · quita "+(n-MAX_CLAUDE)+" para llegar al máximo de "+MAX_CLAUDE:"");
    ok.disabled=n===0||n>MAX_CLAUDE; ok.textContent=n?"Llevar a Claude ("+n+")":"Llevar a Claude"};
  const poner=f=>{cajas().forEach(x=>{const c=pend.find(y=>y.id===x.dataset.id);x.checked=!!c&&f(c)});contar()};
  $("#dlgC").onchange=contar;
  $("#dlgC").onclick=e=>{const q=e.target.closest("[data-q]");if(!q)return;
    ({todos:()=>poner(()=>true),ninguno:()=>poner(()=>false),atrasados:()=>poner(c=>c.dias>=dias),pide:()=>poner(c=>c.pide),
      trabajo:()=>poner(c=>c.grupo==="trabajo"),emprendimiento:()=>poner(c=>c.grupo==="emprendimiento")})[q.dataset.q]()};
  contar();
  const v=await p; if(v!=="ok")return;
  const ids=cajas().filter(x=>x.checked).map(x=>x.dataset.id), modo=($("#selModo")||{}).value||"priorizar";
  $("#dlgC").onchange=null;$("#dlgC").onclick=null;
  if(!ids.length||ids.length>MAX_CLAUDE)return;
  const r=await api("/api/correos/texto",{ids}); if(r.error){aviso(r.error);return}
  const txt="Estos son "+r.n+" correos que tengo sin responder (de más antiguo a más reciente). "+PEDIDOS_CLAUDE[modo]
    +tonosParaClaude()+" Si para responder alguno te falta información o una decisión mía, dímelo antes del borrador."
    +" Solo ves un extracto de cada correo: si necesitas el texto completo, pídemelo.\n\n"+r.texto;
  if(nativo({accion:"claude",texto:txt}))aviso("Claude abierto con "+r.n+" correo"+(r.n===1?"":"s"));
}
$("#corClaude").onclick=priorizarCorreos;
$("#corLista").addEventListener("click",async e=>{
  const b=e.target.closest("button[data-ca]");if(!b)return;const c=CO.lista.find(x=>x.id===b.closest("li").dataset.id);if(!c)return;const a=b.dataset.ca;
  if(a==="abrir"){nativo({accion:"correo",id:c.ref});return}
  if(a==="claude"){responderConClaude(c);return}
  let extra={};
  if(a==="posponer"){extra=await elegirRegreso(c.asunto,"");if(!extra)return}
  const r=await api("/api/correos/marcar",Object.assign({id:c.id,accion:a},extra));
  if(r.error){aviso(r.error);reaccion("molesto",1200);return}
  if(a==="posponer")avisoPospuesto(r);
  if(a==="reanudar")reaccion("sorpresa",1000,null,"¡De vuelta!");
  leerEnMail(r);
  if(r.sugerir_ignorar)await preguntarIgnorar(r.sugerir_ignorar);
  if(!r.error){if(a==="respondido")reaccion("feliz",1400,null,"¡Uno menos!");if(a==="no_requiere")reaccion("guino",1000,null,"Entendido, no lo vuelvo a mostrar.");if(a==="atendido")reaccion("guino",1200,null,"Atendido. Lo saco del análisis.");await cargarCorreos();actualizarRecuadros()}
});
/* «Atendida» y «No requiere respuesta»: la app marca esa conversación como leída en Mail (si Mail está cerrado, al abrirlo). */
async function preguntarIgnorar(s){
  const v=await dialogo("¿Ignorar a este remitente?","<p>Ya van <b>"+s.veces+"</b> veces que marcas que los correos de <b>"+esc(s.remitente)+"</b> <span class='gris'>("+esc(s.direccion)+")</span> no requieren respuesta.</p><p>¿Quieres que Ranvi no vuelva a mostrar sus correos en «Correos por responder»? Puedes deshacerlo en Ajustes → Correo.</p>",
    [{t:"Ahora no",v:null},{t:"No volver a preguntar",v:"no_preguntar"},{t:"Ignorar siempre",v:"ignorar",primario:true}]);
  if(!v)return; const r=await api("/api/aprender/remitente",{direccion:s.direccion,decision:v});
  if(r.error){aviso(r.error);return}
  aviso(v==="ignorar"?"Listo: Ranvi ya no mostrará los correos de "+s.remitente:"Entendido: no vuelvo a preguntar por "+s.remitente);
  if(v==="ignorar")reaccion("guino",1100,null,"Aprendido.");
}
function leerEnMail(r){if(r&&r.leer&&r.leer.length)nativo({accion:"leerCorreos",mensajes:r.leer})}
function tonoCorreo(c){
  return tonoGrupo(c.grupo);
}
function responderConClaude(c){
    const tono=tonoCorreo(c);
    const txt="Redáctame la respuesta a este correo, en español. "+tono+" Responde a cada punto que plantea y, si conviene, ofréceme una versión corta y otra más completa. Si para responder me falta información o una decisión, dímelo antes del borrador."
      +"\nCuenta: "+c.grupo_nombre+" · "+c.cuenta+"\nRemitente: "+c.remitente+" <"+c.direccion+">\nAsunto: "+c.asunto+"\nLlegó: "+fl(c.fecha)+" ("+espera(c.dias)+")"
      +(c.pide?"\nParece pedirme algo concreto: revisa qué y respóndelo de frente.":"")+(c.leido?"":"\nAún no lo he leído.")
      +(c.fragmento?"\nExtracto guardado por Ranvi: «"+c.fragmento+"»":"")+"\nSi el texto completo de abajo trae más hilo, tenlo en cuenta.";
    if(nativo({accion:"claudeCorreo",id:c.ref,cuenta:c.cuenta,buzon:c.buzon,pos:String(c.pos),texto:txt}))aviso("Leo el correo en Mail y abro Claude con él…");
}
/* esperando respuesta de otros (fase 4) */
const ES={lista:[],filtro:"todos",texto:"",res:null};
const enviadoHace=d=>"enviado hace "+d+" día"+(d===1?"":"s")+" hábil"+(d===1?"":"es");
const urgE=c=>c.estado!=="pendiente"?"u-hecho":c.dias>=10?"u-vencido":c.largo?"u-hoy":"u-pronto";
async function cargarEsperando(){
  const d=await api("/api/esperando",{todos:ES.filtro==="resueltos"||ES.filtro==="pospuestos"}); if(d.error){$("#espLista").innerHTML="<li class='fx-vacio'>"+esc(d.error)+"</li>";return}
  ES.lista=d.esperando; ES.texto=d.texto; ES.res=d.resumen; pintarEsperando();
  if(d.resumen.largos)reaccion("pensando",1600,null,d.resumen.largos+" conversación(es) llevan "+d.resumen.dias_largo+"+ días sin respuesta.");
}
function pintarEsperando(){
  const r=ES.res||{}, pend=ES.lista.filter(c=>c.estado==="pendiente");
  const F=[["todos","Todos",pend.length],["trabajo",G("trabajo"),pend.filter(c=>c.grupo==="trabajo").length],["emprendimiento",G("emprendimiento"),pend.filter(c=>c.grupo==="emprendimiento").length],
    ["largos",(r.dias_largo||5)+"+ días",pend.filter(c=>c.largo).length],["pospuestos","Pospuestos",r.pospuestos||null],["resueltos","Resueltos",null]];
  $("#espFiltros").innerHTML=F.map(([k,t,n])=>"<span class='chip' role='button' tabindex='0' data-ef='"+k+"' aria-pressed='"+(ES.filtro===k)+"'>"+t+(n==null?"":"<span class='n'>"+n+"</span>")+"</span>").join("");
  const vis=ES.filtro==="resueltos"?ES.lista.filter(c=>c.estado!=="pendiente"&&c.estado!=="pospuesto"):ES.filtro==="pospuestos"?ES.lista.filter(c=>c.estado==="pospuesto"):pend.filter(c=>ES.filtro==="todos"||(ES.filtro==="largos"?c.largo:c.grupo===ES.filtro));
  $("#espLista").innerHTML=vis.length?vis.map(c=>"<li class='fx-item"+(c.estado!=="pendiente"?" hecho":"")+"' data-id='"+esc(c.id)+"'><div class='t'><span class='punto "+urgE(c)+"'></span>"+esc(c.asunto)+"</div>"
    +"<div class='m'>Para <b>"+esc(c.destinatarios||"(sin destinatarios)")+"</b>"+(c.envios>1?" · "+c.envios+" envíos en la conversación":"")+"</div>"
    +"<div class='m'>"+esc(c.grupo_nombre)+" · "+esc(c.cuenta)+" · "+esc(fl(c.fecha))+" · <b>"+esc(c.estado==="pendiente"?enviadoHace(c.dias)+" sin respuesta":c.por_que)+"</b>"+(c.pide&&c.estado==="pendiente"?" · pediste algo":"")+"</div>"
    +(c.fragmento?"<div class='f'>"+esc(c.fragmento.slice(0,200))+"</div>":"")+etiquetasPosponer(c)
    +"<div class='fx-acc'>"+(c.ref?"<button data-ea='abrir'>Abrir en Mail</button>":"")
    +(c.estado==="pendiente"?"<button class='claude' data-ea='claude'>Recordar con Claude</button><button data-ea='respondido'>Ya me respondieron ✓</button><button data-ea='atendido' title='Ya se resolvió por otra vía: sale del análisis'>Atendida</button><button data-ea='posponer' title='Que desaparezca y vuelva un día concreto'>Posponer…</button><button data-ea='no_espero' title='No volver a mostrarlo'>No espero respuesta</button>"
      :c.estado==="pospuesto"?"<button data-ea='reanudar'>Que vuelva ya</button>":"<button data-ea='pendiente'>Volver a esperando</button>")+"</div></li>").join("")
    :"<li class='fx-vacio'>"+(!r.actualizado?"Aún no he revisado tu correo. Pulsa «Revisar correo ahora» (con Mail abierto).":ES.filtro==="resueltos"?"Nada resuelto en los últimos días.":ES.filtro==="pospuestos"?"No tienes conversaciones pospuestas.":"Nadie te debe respuesta"+(r.recientes?" por ahora ("+r.recientes+" envío(s) reciente(s) aún dentro de los "+r.dias_aviso+" días hábiles de espera).":"."))+"</li>";
  $("#espClaude").hidden=!pend.length;
  $("#espNota").textContent="Revisado: "+(r.actualizado?new Date(r.actualizado*1000).toLocaleString("es-CO",{weekday:"long",day:"numeric",month:"short",hour:"2-digit",minute:"2-digit"})+" ("+r.revisados+" correos enviados recientes)":"aún no")
    +". Son conversaciones que iniciaste tú (no tus respuestas), a 5 personas o menos, con "+(r.dias_aviso||3)+" o más días hábiles sin que nadie conteste con el mismo asunto. No cuentan los «gracias», «recibido», las invitaciones ni los automáticos (míralos en «Resueltos»). Si una regla de Mail mueve la respuesta a otra carpeta, Ranvi no la ve: usa «Ya me respondieron».";
}
$("#espFiltros").addEventListener("click",e=>{const c=e.target.closest("[data-ef]");if(!c)return;const todos=k=>k==="resueltos"||k==="pospuestos";const antes=ES.filtro;ES.filtro=c.dataset.ef;todos(antes)!==todos(ES.filtro)?cargarEsperando():pintarEsperando()});
$("#espRevisar").onclick=()=>revisarCorreo();
function recordatoriosClaude(){if(!ES.texto){aviso("No hay conversaciones esperando respuesta que llevar a Claude");return}if(nativo({accion:"claude",texto:"Estas son conversaciones que inicié yo y que siguen sin respuesta (de la que más espera a la más reciente). Dime a quién debo recordar primero y por qué, y redacta un recordatorio breve y cordial para cada una de las tres más importantes ("+tonosParaClaude().trim()+") Si alguna parece que ya no necesita seguimiento, dímelo:\n\n"+ES.texto}))aviso("Claude abierto con tu lista de pendientes de otros")}
$("#espClaude").onclick=recordatoriosClaude;
$("#espLista").addEventListener("click",async e=>{
  const b=e.target.closest("button[data-ea]");if(!b)return;const c=ES.lista.find(x=>x.id===b.closest("li").dataset.id);if(!c)return;const a=b.dataset.ea;
  if(a==="abrir"){nativo({accion:"correo",id:c.ref});return}
  if(a==="claude"){recordarConClaude(c);return}
  let extra={};
  if(a==="posponer"){extra=await elegirRegreso(c.asunto,"");if(!extra)return}
  const r=await api("/api/esperando/marcar",Object.assign({id:c.id,accion:a},extra));
  if(r.error){aviso(r.error);reaccion("molesto",1200);return}
  if(a==="posponer")avisoPospuesto(r);
  if(a==="reanudar")reaccion("sorpresa",1000,null,"¡De vuelta!");
  if(a==="respondido")reaccion("feliz",1400,null,"¡Por fin!");
  if(a==="no_espero")reaccion("guino",1000,null,"Entendido, no lo vuelvo a mostrar.");
  if(a==="atendido")reaccion("guino",1200,null,"Atendido. Lo saco del análisis.");
  await cargarEsperando();actualizarRecuadros();
});
function recordarConClaude(c){
    const tono=tonoCorreo(c);
    const txt="Redáctame un recordatorio breve y cordial, en español, para este correo que envié y que sigue sin respuesta. "+tono+" Recuerda con tacto lo que pedí y, si tiene sentido, propone una fecha para la respuesta.\nPara: "+(c.destinatarios||c.para.join(", "))+"\nAsunto: "+c.asunto+"\nEnviado: "+fl(c.fecha)+" ("+enviadoHace(c.dias)+")."+(c.fragmento?"\nLo que escribí: "+c.fragmento:"");
    if(c.ref&&c.buzon&&String(c.pos)){if(nativo({accion:"claudeCorreo",enviado:true,id:c.ref,cuenta:c.cuenta,buzon:c.buzon,pos:String(c.pos),texto:txt}))aviso("Leo el correo en Mail y abro Claude con él…")}
    else if(nativo({accion:"claude",texto:txt}))aviso("Claude abierto con el recordatorio");
}
/* mi día (fase 4): el inicio como tablero */
const MD={d:null};
const COLOR_MD={plazo:"#FB923C",reunion:"#34D399",correo:"#60A5FA",esperando:"#2DD4BF",organizar:"#FFC25C",nota:"#FDE047",aprobar:"#C084FC"};
const hace=t=>{const m=Math.round((Date.now()/1000-t)/60);return m<1?"hace un momento":m<60?"hace "+m+" min":m<1440?"hace "+Math.round(m/60)+" h":"hace "+Math.round(m/1440)+" día(s)"};
async function cargarMiDia(){
  const d=await api("/api/hoy",{}); if(d.error){$("#miDia").innerHTML="<p class='fx-vacio'>"+esc(d.error)+"</p>";return}
  MD.d=d; if(contexto()==="inicio")pintarMiDia();
}
function accionesMD(x){
  const t=x.tipo,o=x.datos,B=(a,txt,c)=>"<button data-ma='"+a+"'"+(c?" class='claude'":"")+">"+txt+"</button>";
  if(t==="plazo")return B("abrir","Abrir")+B("hecho","Hecho ✓")+B("atendido","Atendida")+(o.posponible?B("posponer","Posponer…"):"")+B("claude","Claude",1);
  if(t==="reunion")return (o.documento?B("doc","Abrir documento"):"")+B("claude","Preparar con Claude",1)+B("atendido","Atendida");
  if(t==="correo")return B("abrir","Abrir en Mail")+B("claude","Responder con Claude",1)+B("respondido","Ya respondí")+B("atendido","Atendida")+B("posponer","Posponer…");
  if(t==="esperando")return (o.ref?B("abrir","Abrir en Mail"):"")+B("claude","Recordar con Claude",1)+B("respondido","Ya me respondieron")+B("posponer","Posponer…");
  if(t==="aprobar")return (entregableUrl(o)?B("entregable","Ver entregable"):"")+B("aprobar","Aprobar")+B("devolver","Devolver…")+B("ver","Ver en Equipo");
  if(t==="nota")return B("hecha",o.tipo==="tarea"?"Ya lo entregó ✓":"Hecho ✓")+B("posponer","Posponer…")+B("atendida","Atendida")+B("ver","Ver nota");
  return B("revisar","Revisar ahora");
}
function pintarMiDia(){
  const d=MD.d; if(!d)return; const b=d.bloques;
  $("#vacioT").textContent=d.saludo+" · "+d.fecha_larga;
  $("#vacioD").textContent=d.lo_primero.length?"Esto es lo primero, ya ordenado por urgencia."+(d.mas?" (Hay "+d.mas+" cosa(s) más en cada función.)":""):"Nada urgente por ahora. Abajo tienes el resumen de cada función.";
  const pl=b.plazos,co=b.correos,ep=b.esperando,re=b.reuniones;
  const bloq=[["agenda","Reuniones de hoy",COLOR_MD.reunion,re.sin_datos?"Aún sin revisar":re.total?re.total+" · "+(re.proximo?"próxima: "+re.proximo:"ninguna más hoy"):re.atendidas?"Todas atendidas":"Sin reuniones"],
    ["plazos","Plazos",COLOR_MD.plazo,pl.hoy+" hoy · "+pl.manana+" mañana · "+pl.vencidos+" vencido"+(pl.vencidos===1?"":"s")],
    ["correos","Correos",COLOR_MD.correo,co.sin_datos?"Aún sin revisar":co.pendientes+" por responder"+(co.atrasados?" · "+co.atrasados+" con días":"")],
    ["esperando","Esperando respuesta",COLOR_MD.esperando,ep.sin_datos?"Aún sin revisar":ep.pendientes+" esperando"+(ep.largos?" · "+ep.largos+" con "+ep.dias_largo+"+ días":"")],
    ["plazos","Vuelven hoy","#F7B32B",b.vuelven_hoy.total?b.vuelven_hoy.total+": "+b.vuelven_hoy.titulos.slice(0,2).join(" · "):"Nada pospuesto vuelve hoy"],
    ["notas","Notas",COLOR_MD.nota,b.notas.para_hoy?b.notas.para_hoy+" para hoy"+(b.notas.atrasadas?" · "+b.notas.atrasadas+" sin validar":""):b.notas.abiertas?b.notas.abiertas+" abierta"+(b.notas.abiertas===1?"":"s"):"Sin notas pendientes"],
    ...(b.equipo&&b.equipo.conectado?[["equipo","Equipo",COLOR_MD.aprobar,(b.equipo.aprobar?b.equipo.aprobar+" por aprobar":"Nada por aprobar")+(b.equipo.vencidas?" · "+b.equipo.vencidas+" vencida"+(b.equipo.vencidas===1?"":"s"):"")]]:[]),
    ["organizar","Por organizar",COLOR_MD.organizar,b.organizar.total?b.organizar.total+" archivo"+(b.organizar.total===1?"":"s")+" en Descargas o Escritorio":"Todo en orden"]];
  $("#miDia").innerHTML=(d.lo_primero.length?"<div class='md-tit'>Lo primero</div><ul class='md-lista'>"+d.lo_primero.map((x,i)=>"<li class='fx-item' data-i='"+i+"' style='--c:"+COLOR_MD[x.tipo]+"'><div><div class='md-et'><span class='punto' style='background:"+COLOR_MD[x.tipo]+"'></span>"+esc(x.etiqueta)+"</div><div class='t'>"+esc(x.titulo)+"</div>"+(x.detalle?"<div class='m'>"+esc(x.detalle)+"</div>":"")+"</div><div class='fx-acc'>"+accionesMD(x)+"</div></li>").join("")+"</ul>":"")
    +"<div class='md-tit'>Tu día</div><div class='md-bloques'>"+bloq.map(([f,t,c,v])=>"<button class='md-b' data-mf='"+f+"' style='--c:"+c+"'><b>"+esc(t)+"</b><span>"+esc(v)+"</span></button>").join("")+"</div>"
    +(!d.correo_hoy?"<div class='md-aviso'>✉️ Correo revisado "+(d.correo_revisado?hace(d.correo_revisado):"nunca")+": las listas de correo pueden no estar al día. <button class='enlace' id='mdCorreo'>Revisar ahora</button></div>":"");
}
$("#miDia").addEventListener("click",async e=>{
  if(e.target.id==="mdCorreo"){revisarCorreo();return}
  const bl=e.target.closest("[data-mf]"); if(bl){abrirFuncion(bl.dataset.mf);return}
  const b=e.target.closest("button[data-ma]"); if(!b)return; const x=MD.d.lo_primero[+b.closest("li").dataset.i]; if(!x)return;
  const a=b.dataset.ma,o=x.datos,t=x.tipo;
  if(a==="revisar"){escanear("ambos");return}
  if(t==="aprobar"){if(a==="entregable")abrirEnlace(entregableUrl(o));else if(a==="aprobar"||a==="devolver")decidirEquipo(o,a);else abrirFuncion("equipo");return}
  if(t==="nota"){if(a==="ver"){abrirFuncion("notas");return}
    let ex={}; if(a==="posponer"){ex=await elegirRegreso(o.titulo,"");if(!ex)return}
    const r=await api("/api/notas/marcar",Object.assign({id:o.id,accion:a},ex)); if(r.error){aviso(r.error);return}
    if(a==="posponer")avisoPospuesto({hasta:r.nota.fecha,veces:r.nota.veces_pospuesta});else reaccion("feliz",1400,null,"¡Uno menos!");
    await cargarMiDia(); actualizarRecuadros(); actualizarNotasRecuadro(); return}
  if(a==="doc"){await api("/api/abrir",{ruta:o.documento.rel});return}
  if(a==="abrir"){if(t==="plazo")await abrirPlazo(o);else nativo({accion:"correo",id:o.ref});return}
  if(a==="claude"){({plazo:claudePlazo,reunion:prepararReunion,correo:responderConClaude,esperando:recordarConClaude})[t](o);return}
  let extra={};
  if(a==="posponer"){extra=await elegirRegreso(o.titulo||o.asunto,t==="plazo"?o.fecha:"");if(!extra)return}
  const ruta={plazo:"/api/plazos/marcar",correo:"/api/correos/marcar",esperando:"/api/esperando/marcar",reunion:"/api/agenda/marcar"}[t];
  const r=await api(ruta,Object.assign({id:o.id,accion:a},t==="reunion"?{inicio:o.inicio}:{},extra));
  if(r.error){aviso(r.error);reaccion("molesto",1200);return}
  if(t==="correo")leerEnMail(r);
  if(a==="posponer")avisoPospuesto(r); else if(a==="atendido")reaccion("guino",1200,null,"Atendido. Lo saco del análisis."); else reaccion("feliz",1400,null,"¡Uno menos!");
  await cargarMiDia(); actualizarRecuadros();
});
function prepararMiDia(){if(!MD.d){aviso("Aún estoy reuniendo tu día…");return}if(nativo({accion:"claude",texto:"Ayúdame a organizar mi día. Con esta información, dime en qué orden hacer las cosas, qué puedo resolver rápido, qué preparar para cada reunión y qué tiempo libre me queda para trabajo de fondo (separa lo institucional de lo de emprendimiento):\n\n"+MD.d.texto_claude}))aviso("Claude abierto con tu día")}
function actualizarTodo(){nativo({accion:"actualizarFuentes"});actualizarRecuadros();aviso("Actualizando calendario y cifras…");setTimeout(cargarMiDia,2500)}
setInterval(()=>{if(!document.hidden&&contexto()==="inicio")cargarMiDia()},60000);
/* soltar: elegir otra carpeta */
async function cargarSoltados(){
  const d=await api("/api/soltar/pendientes",{}); const ul=$("#solLista");
  if(d.error||!d.propuestas.length){ul.innerHTML="<li class='fx-vacio'>No hay nada soltado pendiente.</li>";$("#vSol").textContent="";return}
  $("#carpetas").innerHTML=d.carpetas.map(c=>"<option value=\""+esc(c)+"\">").join("");
  $("#vSol").textContent=d.propuestas.length;
  ul.innerHTML=d.propuestas.map((p,i)=>"<li class='fx-item' data-i='"+i+"'><div class='t'>"+ARCHIVO_ICO(p.nombre)+" "+esc(p.nombre)+"</div><div class='m'>"+esc(p.motivo)+"</div>"
    +"<input class='fx-buscar' list='carpetas' value=\""+esc(p.destino)+"\" aria-label='Carpeta de destino' style='margin:7px 0 0'>"
    +"<div class='fx-acc'><button data-s='guardar'>Guardar aquí</button></div></li>").join("");
  ul.onclick=async e=>{const b=e.target.closest("button[data-s]");if(!b)return;const li=b.closest("li"),p=d.propuestas[+li.dataset.i];
    const r=await api("/api/soltar/guardar",{items:[{ruta:p.ruta,destino:li.querySelector("input").value.trim(),nombre_final:p.nombre_final}]});
    const x=r.resultados&&r.resultados[0];
    if(r.error||!x||x.estado!=="movido"){reaccion("molesto",1600);aviso((x&&x.detalle)||r.error||"No se pudo guardar");return}
    reaccion("orgulloso",2000,null,"Guardado en "+x.destino.split("/").slice(-2).join("/"));aviso("Guardado. Puedes deshacerlo con «Deshacer última tanda».");cargarSoltados()};
}
actualizarRecuadros();

/* exportar: el motor deja el archivo en su carpeta de datos y lo muestra en Finder (nada sale del Mac) */
async function exportar(que,formato,dia){
  const r=await api("/api/exportar",{que,formato,dia}); if(r.error){aviso(r.error);return}
  aviso(r.n+" elemento(s) exportado(s): lo mostré en Finder"+(formato==="ics"?". Doble clic para añadirlos a Calendario.":"."));
}
async function exportarPlazos(){
  const f=await dialogo("Exportar plazos pendientes","<p>Se exportan los plazos <b>pendientes</b> (no los hechos, atendidos ni pospuestos).</p>"
    +"<p class='gris'><b>CSV</b>: una tabla para Excel o Numbers.<br><b>Calendario (.ics)</b>: un evento de día completo por plazo, con aviso la tarde anterior y sin invitados; lo importas tú con doble clic.</p>",
    [{t:"Cancelar",v:null},{t:"CSV",v:"csv"},{t:"Calendario (.ics)",v:"ics",primario:true}]);
  if(f)await exportar("plazos",f);
}
/* respuesta de la app al «Añadir a Calendario» de un plazo */
function plazoEnCalendario(r){aviso(r.mensaje);reaccion(r.ok?"feliz":"molesto",1400)}
