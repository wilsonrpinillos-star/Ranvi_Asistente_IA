"use strict";
/* ---------- fase 2: agenda, recientes y resumen semanal ---------- */
const AG={dia:0,filtro:"todo",datos:null}, RS={desp:0,datos:null};
const isoDia=off=>{const d=new Date();d.setDate(d.getDate()+off);return d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0")};
const diaLargo=iso=>new Date(iso+"T12:00:00").toLocaleDateString("es-CO",{weekday:"long",day:"numeric",month:"long"});
async function cargarAgenda(){
  const d=await api("/api/agenda",{dia:isoDia(AG.dia)}); if(d.error){$("#ageLista").innerHTML="<li class='fx-vacio'>"+esc(d.error)+"</li>";return}
  AG.datos=d; pintarAgenda(); if(FX.actual==="agenda")pintarCabecera();
}
function pintarAgenda(){
  const d=AG.datos;
  $("#ageTitulo").textContent=(AG.dia===0?"Hoy, ":"Mañana, ")+diaLargo(d.dia);
  const F=[["todo","Todo",d.activas],["trabajo",G("trabajo"),d.trabajo],["emprendimiento",G("emprendimiento"),d.emprendimiento]].concat(d.atendidas?[["atendidas","Atendidas",d.atendidas]]:[]);
  if(AG.filtro==="atendidas"&&!d.atendidas)AG.filtro="todo";
  $("#ageFiltros").innerHTML=F.map(([k,t,n])=>"<span class='chip' role='button' tabindex='0' data-af='"+k+"' aria-pressed='"+(AG.filtro===k)+"'>"+t+"<span class='n'>"+n+"</span></span>").join("")
    +"<button class='enlace' id='ageDia' style='margin-left:auto'>"+(AG.dia===0?"Ver mañana":"Ver hoy")+"</button>";
  const vis=d.eventos.filter(e=>AG.filtro==="atendidas"?e.atendido:!e.atendido&&(AG.filtro==="todo"||e.categoria===AG.filtro));
  $("#ageLista").innerHTML=vis.length?vis.map((e,i)=>"<li class='fx-item "+(e.atendido?"hecho":e.estado==="pasado"?"pasado":e.estado==="ahora"?"ahora":"")+" g-"+esc(e.categoria)+"' data-i='"+d.eventos.indexOf(e)+"'>"
    +"<div class='t'><span class='hora'>"+esc(e.hora)+(e.hora_fin?"–"+esc(e.hora_fin):"")+"</span>"+esc(e.titulo)+"<span class='grupo'>"+esc(e.grupo)+"</span></div>"
    +"<div class='m'>"+(e.estado==="ahora"?"<b style='color:#34D399'>Ahora</b> · ":e.estado==="proximo"&&e.minutos<120?"en "+e.minutos+" min · ":"")+esc(e.lugar||e.calendario)+"</div>"
    +(e.documento?"<div class='m'>📎 Relacionado: "+esc(e.documento.nombre)+"</div>":"")
    +(e.atendido?"<div class='m'><b>Atendida</b>: fuera de lo pendiente; Ranvi no avisa de ella.</div>":"")
    +"<div class='fx-acc'>"+(e.documento?"<button data-ae='doc'>Abrir documento</button>":"")+"<button data-ae='cal'>Calendario</button>"
    +(e.atendido?"<button data-ae='pendiente'>Volver a pendiente</button>"
      :"<button class='claude' data-ae='claude'>Preparar con Claude</button><button data-ae='atendido' title='Ya la atendiste: sale de lo pendiente y Ranvi no avisa de ella'>Atendida</button>")+"</div></li>").join("")
    :"<li class='fx-vacio'>"+(d.total?(AG.filtro==="todo"?"Todas las reuniones "+(AG.dia===0?"de hoy":"de mañana")+" están atendidas.":"Nada en este grupo."):"Sin reuniones "+(AG.dia===0?"hoy":"mañana")+". ")+"</li>";
}
$("#ageFiltros").addEventListener("click",e=>{if(e.target.id==="ageDia"){AG.dia=AG.dia?0:1;cargarAgenda();return}const c=e.target.closest("[data-af]");if(c){AG.filtro=c.dataset.af;pintarAgenda()}});
$("#ageLista").addEventListener("click",async e=>{const b=e.target.closest("button[data-ae]");if(!b)return;const ev=AG.datos.eventos[+b.closest("li").dataset.i];
  if(b.dataset.ae==="doc")await api("/api/abrir",{ruta:ev.documento.rel});
  if(b.dataset.ae==="cal")nativo({accion:"calendario"});
  if(b.dataset.ae==="atendido"||b.dataset.ae==="pendiente"){
    const r=await api("/api/agenda/marcar",{id:ev.id,inicio:ev.inicio,accion:b.dataset.ae});
    if(r.error){aviso(r.error);return}
    if(b.dataset.ae==="atendido")reaccion("guino",1200,null,"Reunión atendida.");
    await cargarAgenda(); actualizarAgendaRecuadro(); return}
  if(b.dataset.ae==="claude")prepararReunion(ev);});
function prepararReunion(ev){if(nativo({accion:"claude",archivo:ev.documento?ev.documento.rel:"",texto:"Prepárame para «"+ev.titulo+"» ("+diaLargo(ev.inicio.slice(0,10))+", "+ev.hora+(ev.lugar?", "+ev.lugar:"")+"; "+ev.grupo+")."+(ev.documento?" Te adjunto el documento relacionado «"+ev.documento.nombre+"».":"")+" Dame los puntos clave, preguntas que debería llevar y compromisos a revisar."}))
    aviso(ev.documento?"Claude abierto: pega (⌘V) para adjuntar el documento":"Claude abierto");}

async function cargarRecientes(){
  const d=await api("/api/recientes",{}); if(d.error)return;
  $("#recLista").innerHTML=d.por_proceso.map(g=>"<div class='proc-t'>"+esc(g.proceso)+"</div><ul class='fx-lista'>"+g.archivos.map(r=>"<li class='fx-item' data-rel=\""+esc(r.rel)+"\" data-n=\""+esc(r.nombre)+"\"><div class='t'>"+ARCHIVO_ICO(r.nombre)+" "+esc(r.nombre)+"</div><div class='m'>"+esc(r.dir||"Documentos")+" · "+esc(r.fecha)+"</div>"
    +"<div class='fx-acc'><button data-r='abrir'>Abrir</button><button data-r='finder'>Mostrar en Finder</button><button class='claude' data-r='claude'>Llevar a Claude</button></div></li>").join("")+"</ul>").join("");
  if(d.recientes[0])$("#dRec").textContent=d.recientes[0].nombre;
}
$("#recLista").addEventListener("click",async e=>{const b=e.target.closest("button[data-r]");if(!b)return;const li=b.closest("li"),rel=li.dataset.rel,n=li.dataset.n;
  if(b.dataset.r==="abrir")await api("/api/abrir",{ruta:rel});
  if(b.dataset.r==="finder")await api("/api/mostrar",{ruta:rel});
  if(b.dataset.r==="claude"&&nativo({accion:"claude",archivo:rel,texto:"Sigamos trabajando en «"+n+"» (adjunto). Recuérdame de qué trata y propón los siguientes pasos."}))aviso("Claude abierto: pega (⌘V) para adjuntar el documento");});

async function cargarResumen(){
  const r=await api("/api/resumen",{desplazamiento:RS.desp}); if(r.error){$("#resCuerpo").innerHTML="<p class='fx-vacio'>"+esc(r.error)+"</p>";return}
  const f=x=>new Date(x+"T12:00:00").toLocaleDateString("es-CO",{day:"numeric",month:"short"});
  $("#resTitulo").textContent="Semana del "+f(r.desde)+" al "+f(r.hasta);
  $("#resFiltros").innerHTML=[[-1,"Semana pasada"],[0,"Esta semana"],[1,"Próxima"]].map(([k,t])=>"<span class='chip' role='button' tabindex='0' data-rs='"+k+"' aria-pressed='"+(RS.desp===k)+"'>"+t+"</span>").join("");
  const grupo=(g,cls)=>"<div class='res-tarjeta "+cls+"'><h4><span><span class='grupo' style='margin:0 6px 0 0'>"+esc(g.nombre)+"</span></span></h4>"
    +"<div class='res-cifras'><div><b>"+g.eventos+"</b><span>reuniones / eventos</span></div><div><b>"+g.horas+" h</b><span>agendadas</span></div>"
    +(g.dia_mas_cargado?"<div><b>"+new Date(g.dia_mas_cargado.dia+"T12:00:00").toLocaleDateString("es-CO",{weekday:"short"})+"</b><span>día más cargado</span></div>":"")+"</div>"
    +(g.lista.length?"<ul class='res-lista'>"+g.lista.map(e=>"<li>"+esc(new Date(e.inicio).toLocaleDateString("es-CO",{weekday:"short",day:"numeric"}))+" · "+esc(e.hora)+" · "+esc(e.titulo)+"</li>").join("")+"</ul>":"<p class='fx-vacio' style='padding:0'>Sin eventos.</p>")+"</div>";
  const p=r.plazos;
  $("#resCuerpo").innerHTML=grupo(r.grupos.trabajo,"g-trabajo")+grupo(r.grupos.emprendimiento,"g-emprendimiento")
    +"<div class='res-tarjeta'><h4>Plazos</h4><div class='res-cifras'><div><b>"+p.total+"</b><span>en la semana</span></div><div><b>"+p.hechos+"</b><span>hechos o atendidos</span></div><div><b>"+p.pendientes+"</b><span>pendientes</span></div><div><b style='color:"+(p.vencidos?"#FF453A":"inherit")+"'>"+p.vencidos+"</b><span>vencidos</span></div></div>"
    +(p.lista.length?"<ul class='res-lista'>"+p.lista.map(x=>"<li><span class='punto "+(x.hecho?"u-hecho":x.habiles<0?"u-vencido":"u-ok")+"'></span>"+esc(f(x.fecha))+" · "+esc(x.titulo)+"</li>").join("")+"</ul>":"")+"</div>"
    +"<div class='res-tarjeta'><h4>Documentos</h4><div class='res-cifras'><div><b>"+r.organizados+"</b><span>organizados por Ranvi</span></div><div><b>"+r.documentos.total+"</b><span>trabajados</span></div></div>"
    +(r.documentos.por_proceso.length?"<ul class='res-lista'>"+r.documentos.por_proceso.map(x=>"<li>"+esc(x.proceso)+" · "+x.n+"</li>").join("")+"</ul>":"")+"</div>"
    +(r.limpieza&&r.limpieza.fecha?"<div class='res-tarjeta'><h4>Limpieza de Documentos</h4><div class='res-cifras'><div><b>"+r.limpieza.propuestas+"</b><span>propuestas</span></div><div><b>"+esc(r.limpieza.liberable_txt)+"</b><span>puedes liberar</span></div>"+(r.limpiados?"<div><b>"+r.limpiados+"</b><span>aplicadas esta semana</span></div>":"")+"</div>"
      +"<div class='fx-acc'><button id='resLimpieza'>Ver la limpieza</button></div></div>":"")
    +"<div class='fx-acc'><button class='claude' id='resClaude'>Redactar mi informe semanal con Claude</button></div>";
  RS.datos=r; if(FX.actual==="resumen")pintarCabecera();
  if($("#resLimpieza"))$("#resLimpieza").onclick=()=>abrirFuncion("limpieza");
  $("#resClaude").onclick=()=>{if(nativo({accion:"claude",texto:"Con estos datos, redáctame un informe semanal breve (logros, reuniones clave, plazos pendientes y prioridades para la próxima semana), separando trabajo institucional y emprendimiento:\n\n"+r.texto}))aviso("Claude abierto con tu resumen")};
  $("#dRes").textContent=r.grupos.trabajo.eventos+r.grupos.emprendimiento.eventos+" eventos · "+p.pendientes+" plazos";
}
$("#resFiltros").addEventListener("click",e=>{const c=e.target.closest("[data-rs]");if(c){RS.desp=+c.dataset.rs;cargarResumen()}});
async function actualizarAgendaRecuadro(){const d=await api("/api/agenda",{});if(d.error)return;$("#vAge").textContent=d.pendientes||"";
  $("#dAge").textContent=d.proximo?(d.proximo.estado==="ahora"?"ahora: ":d.proximo.hora+" ")+d.proximo.titulo:(d.total?"nada más hoy":"sin reuniones hoy")}
actualizarAgendaRecuadro(); setInterval(()=>{if(!document.hidden)actualizarAgendaRecuadro()},60000);
