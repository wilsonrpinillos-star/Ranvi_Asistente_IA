"use strict";
/* ---------- cabecera según la función activa ---------- */
/* Los botones bajo el nombre de la app cambian con la función elegida en el panel de la derecha. */
/* borrador local: Ranvi ordena los datos de la semana en un Markdown dentro de Documentos/Informes semanales (sin Claude) */
async function informeLocal(){
  const r=await api("/api/informe/guardar",{desplazamiento:RS.desp}); if(r.error){aviso(r.error);return}
  aviso("Borrador guardado en Documentos/"+r.ruta+". Edítalo, o pulirlo con Claude.");
}
function informeSemanal(){const r=RS.datos;if(!r){abrirFuncion("resumen");return}
  if(nativo({accion:"claude",texto:"Con estos datos, redáctame un informe semanal breve (logros, reuniones clave, plazos pendientes y prioridades para la próxima semana), separando trabajo institucional y emprendimiento:\n\n"+r.texto}))aviso("Claude abierto con tu resumen")}
function prepararDia(){const d=AG.datos;if(!d){abrirFuncion("agenda");return}
  const evs=d.eventos.filter(e=>!e.atendido);
  if(!evs.length){aviso("No hay reuniones pendientes "+(AG.dia===0?"hoy":"mañana"));return}
  const lista=evs.map(e=>"- "+e.hora+(e.hora_fin?"–"+e.hora_fin:"")+" · "+e.titulo+" ("+e.grupo+(e.lugar?", "+e.lugar:"")+")"+(e.documento?" · documento relacionado: "+e.documento.nombre:"")).join("\n");
  if(nativo({accion:"claude",texto:"Ayúdame a preparar mi agenda de "+(AG.dia===0?"hoy":"mañana")+", "+diaLargo(d.dia)+". Ordena las prioridades, dime qué preparar para cada reunión y qué tiempo libre me queda para trabajo de fondo:\n\n"+lista}))aviso("Claude abierto con tu agenda")}
const CTX={
  inicio:{t:"Mi día",c:"#FB923C",sub:"Tu asistente en el Mac: organiza tus documentos y te avisa de plazos, reuniones, correos pendientes y respuestas que esperas.",
    vacio:["¿En qué te ayudo hoy?","Elige una función en el panel de la derecha o usa los botones de arriba. Nada se mueve, se marca ni se envía sin que tú lo decidas."],
    b:()=>[{t:"Preparar mi día con Claude",f:prepararMiDia,p:1},{t:"Actualizar todo",f:actualizarTodo},{t:"Revisar Descargas y Escritorio",f:()=>escanear("ambos")},
      {t:"Ver mi semana",f:()=>abrirFuncion("resumen")}]},
  organizar:{t:"Por organizar",sub:"Revisa Descargas y Escritorio y guarda lo que quieras conservar en tu carpeta Documentos.",
    vacio:["¿Qué quieres revisar?","Pulsa «Revisar Descargas», «Revisar Escritorio» o «Revisar ambos». La app solo mira: te propone una carpeta para cada archivo y tú decides qué conservar."],
    g:["Nada se mueve hasta que pulses «Aplicar»","Nunca borra ni sobrescribe","Se puede deshacer"],
    b:()=>[{t:"Revisar Descargas",f:()=>escanear("descargas"),p:1,scan:1},{t:"Revisar Escritorio",f:()=>escanear("escritorio"),p:1,scan:1},
      {t:"Revisar ambos",f:()=>escanear("ambos"),scan:1},{t:"Deshacer última tanda",f:()=>deshacer(null),s:1},{t:"Historial de tandas",f:historialTandas,s:1}]},
  plazos:{t:"Plazos",sub:"Lo que hay que entregar o responder y para cuándo, en días hábiles de Colombia (documentos, correo y calendario).",
    b:()=>[{t:"Actualizar documentos y calendario",f:actualizarPlazos,p:1},{t:"Revisar correo ahora",f:revisarCorreo},{t:"Abrir Calendario",f:()=>nativo({accion:"calendario"})},{t:"Exportar…",f:exportarPlazos,s:1}]},
  agenda:{t:"Agenda",sub:"Tus reuniones de hoy o de mañana, separadas en tus dos grupos de cuentas, con el documento relacionado.",
    b:()=>[{t:AG.dia===0?"Ver mañana":"Ver hoy",f:()=>{AG.dia=AG.dia?0:1;cargarAgenda()}},{t:"Preparar mi día con Claude",f:prepararDia,p:1},
      {t:"Actualizar calendario",f:()=>{nativo({accion:"actualizarFuentes"});aviso("Actualizando el calendario…");setTimeout(cargarAgenda,3000)}},{t:"Abrir Calendario",f:()=>nativo({accion:"calendario"})},{t:"Exportar el día (CSV)",f:()=>exportar("agenda","csv",isoDia(AG.dia)),s:1}]},
  correos:{t:"Correos",sub:"Lo que debes responder (correos sin contestar) y, en la otra pestaña, lo que esperas que otros contesten.",
    b:()=>[{t:"Revisar correo ahora",f:revisarCorreo,p:1},{t:"Priorizar y redactar con Claude",f:priorizarCorreos}]},
  esperando:{t:"Esperando respuesta",sub:"Lo que tú pediste por correo y nadie ha contestado: a quién, desde hace cuántos días hábiles y si pediste algo.",
    b:()=>[{t:"Revisar correo ahora",f:revisarCorreo,p:1},{t:"Redactar recordatorios con Claude",f:recordatoriosClaude}]},
  buscar:{t:"Buscar",sub:"Encuentra un documento de Documentos por su nombre o carpeta, o por lo que dice dentro. Antes de escribir, verás lo último que cambió.",
    b:()=>[{t:"Buscar en Documentos",f:()=>$("#fxQ").focus(),p:1}]},
  recientes:{t:"Recientes",sub:"Los últimos documentos que cambiaron en tu carpeta Documentos, agrupados por proceso.",
    b:()=>[{t:"Actualizar",f:cargarRecientes,p:1}]},
  resumen:{t:"Resumen semanal",sub:"Tu semana de lunes a domingo: reuniones, plazos y documentos trabajados.",
    b:()=>[{t:"Guardar borrador del informe",f:informeLocal,p:1},{t:"Pulir el informe con Claude",f:informeSemanal},{t:"Semana pasada",f:()=>{RS.desp=-1;cargarResumen()},on:RS.desp===-1},
      {t:"Esta semana",f:()=>{RS.desp=0;cargarResumen()},on:RS.desp===0},{t:"Próxima semana",f:()=>{RS.desp=1;cargarResumen()},on:RS.desp===1}]},
  notas:{t:"Notas",sub:"Apunta lo que no quieres olvidar y conviértelo en un recordatorio, una tarea para alguien de tu equipo, una reunión o un correo.",
    b:()=>[{t:"Nueva nota",f:()=>$("#notaTexto").focus(),p:1},{t:"Organizar mis notas con Claude",f:notasClaude}]},
  equipo:{t:"Equipo",sub:"Las tareas de tu equipo en tu aplicación de seguimiento (hoy, Agentica): lo que espera tu aprobación, lo vencido, lo que está por vencer y lo devuelto.",
    g:["Solo habla con tu Agentica, por HTTPS","La clave está en el Llavero del Mac","Mail, Documentos y Calendario no salen del Mac"],
    b:()=>EQ.d&&EQ.d.conectado?[{t:"Actualizar",f:actualizarEquipo,p:1},{t:"Abrir Agentica",f:()=>abrirEnlace(EQ.d.origen)},{t:"Desconectar",f:desconectarEquipo,s:1}]:[]},
  limpieza:{t:"Limpieza",sub:"El desorden que ya está dentro de Documentos: duplicados, versiones dispersas, bandejas olvidadas, archivos pesados sin uso y nombres por ordenar.",
    vacio:["Analiza tu carpeta Documentos","Pulsa «Analizar Documentos». La app solo mira: te propone qué apartar, mover o renombrar y tú decides. Nada se borra nunca."],
    g:["Nada se mueve hasta que pulses «Aplicar»","Nunca borra ni sobrescribe","Se puede deshacer"],
    b:()=>[{t:"Analizar Documentos",f:analizarLimpieza,p:1},{t:"Deshacer última tanda",f:deshacerLimpieza,s:1},{t:"Historial de tandas",f:historialTandas,s:1}]},
  ajustes:{t:"Ajustes y reglas",c:"#8E939C",sub:"Cómo trabaja Ranvi: tu jornada, qué lee del correo, cuándo avisa y qué carpetas protege. Cada cambio queda en el historial.",
    b:()=>[{t:"Guardar cambios",f:()=>guardarAjustes(false),p:1},{t:"Historial de cambios",f:historialAjustes},{t:"Volver a lo recomendado",f:recomendadosAjustes,s:1}]},
  soltar:{t:"Soltar",sub:"Arrastra archivos sobre Ranvi en el notch: te propone su carpeta de Documentos y lo guardas con un clic.",
    b:()=>[{t:"Deshacer última tanda",f:()=>deshacer(null)},{t:"Historial de tandas",f:historialTandas}]},
};
const GARANTIAS=["Todo ocurre en tu Mac","Nada se mueve ni se marca sin tu permiso","Claude solo cuando tú lo pides"];
function contexto(){return FX.actual&&CTX[FX.actual]?FX.actual:"inicio"}
function pintarCabecera(){
  const k=contexto(), c=CTX[k], rq=document.querySelector(".rq[data-fx='"+k+"']");
  const n=$("#ctxNombre"); n.textContent=c.t; n.style.setProperty("--c",rq?rq.style.getPropertyValue("--c"):c.c);
  $("#ctxSub").textContent=c.sub;
  const cont=$("#ctxAcciones"); cont.innerHTML="";
  c.b().forEach(b=>{const e=document.createElement("button");e.className="btn"+(b.p?" primario":"")+(b.s?" suave":"");e.textContent=b.t;
    if(b.on!==undefined)e.setAttribute("aria-pressed",b.on?"true":"false"); if(b.on)e.style.borderColor="var(--acento)";
    if(b.scan)e.dataset.scan="1"; e.onclick=b.f; cont.appendChild(e)});
  if(AJ_DE[k]){const g=document.createElement("button");g.className="btn suave fx-engranaje";g.textContent="⚙ Ajustes";
    g.title="Ajustes de "+c.t;g.setAttribute("aria-label","Ajustes de "+c.t);g.onclick=()=>abrirAjustes(AJ_DE[k]);cont.appendChild(g)}
  document.body.classList.toggle("ctx-organizar",k==="organizar");
  pintarPestanas(k);
  pintarInfo();
}
/* Pestañas del grupo (Plazos · Agenda · Resumen; Documentos: Por organizar · Buscar · Soltar · Limpieza). Correos trae las suyas. */
const ETQ_PESTANA={organizar:"Por organizar",plazos:"Plazos",agenda:"Agenda",resumen:"Resumen semanal",buscar:"Buscar",soltar:"Soltar",limpieza:"Limpieza"};
function pintarPestanas(k){
  const g=GRUPO_DE[k], caja=$("#ctxTabs"); caja.innerHTML="";
  if(!g||g==="correos"){caja.hidden=true;return}
  GRUPOS[g].forEach(x=>{const b=document.createElement("button");b.className="fx-tab";b.type="button";b.setAttribute("role","tab");
    b.setAttribute("aria-selected",x===k?"true":"false");b.textContent=ETQ_PESTANA[x]||x;b.onclick=()=>abrirFuncion(x);caja.appendChild(b)});
  caja.hidden=false;
}
/* Panel derecho: solo qué permite la función y su cifra general (la misma del recuadro, siempre al día). */
function pintarInfo(){
  const k=FX.actual, box=$("#fxInfo"), rq=k&&document.querySelector(".rq[data-fx='"+k+"']");
  if(k==="ajustes"){pintarInfoAjustes(box);return}
  if(!rq||!CTX[k]){box.hidden=true;return}
  const v=(rq.querySelector(".rq-v")||{}).textContent||"", d=(rq.querySelector(".rq-d")||{}).textContent||"";
  box.style.setProperty("--c",rq.style.getPropertyValue("--c"));
  box.innerHTML="<h3>"+esc(CTX[k].t)+"</h3><p>"+esc(CTX[k].sub)+"</p><div class='fx-cifra'><span class='et'>Estado</span>"+(v?"<b>"+esc(v)+"</b>":"")+"<span>"+esc(d)+"</span></div>";
  box.hidden=false;
}
new MutationObserver(pintarInfo).observe($(".recuadros"),{subtree:true,childList:true,characterData:true});
function mostrarZona(){
  const k=contexto(), c=CTX[k], orgT=k==="organizar"&&S.cargado, limT=k==="limpieza"&&!!(L.d&&L.d.fecha), tabla=orgT||limT, notT=k==="notas";
  const ajT=k==="ajustes";
  $("#panel").hidden=!orgT; $("#limpia").hidden=!limT; $("#notasZona").hidden=!notT; $("#ajustesZona").hidden=!ajT; document.body.classList.toggle("con-tabla",tabla);
  // El detalle y las acciones de cada función van aquí, en el centro; el panel derecho solo describe y da la cifra.
  $("#fxCentro").hidden=k==="inicio"||notT||orgT||ajT;
  $("#vacio").hidden=!(k==="inicio"||(k==="organizar"&&!orgT)||(k==="limpieza"&&!limT));
  $("#btnListos").textContent=limT?"Marcar lo recomendado":"Marcar los listos";
  if(limT)renderLimpieza(); else if(orgT)contador();
  const v=c.vacio||["",""];
  $("#vacioT").textContent=v[0]; $("#vacioD").textContent=v[1];
  $("#vacioG").innerHTML=(c.g||GARANTIAS).map(x=>"<span class='ficha'>"+esc(x)+"</span>").join("");
  const dia=k==="inicio"; $("#miDia").hidden=!dia; $("#vacio").classList.toggle("con-dia",dia);
  if(dia){if(MD.d)pintarMiDia();cargarMiDia()}
}
function irInicio(){FX.actual=null;document.querySelectorAll(".rq").forEach(b=>b.setAttribute("aria-pressed","false"));$("#btnAjustes").setAttribute("aria-pressed","false");
  document.querySelectorAll(".fx-sec").forEach(x=>x.hidden=true);pintarCabecera();mostrarZona()}
$("h1").title="Volver al inicio"; $("h1").style.cursor="pointer"; $("h1").onclick=irInicio;
pintarCabecera(); mostrarZona();
bienvenida();
/* arranque de los recuadros: aquí, al final, porque llaman a funciones de módulos que se cargan después de funciones.js */
actualizarNotasRecuadro(); actualizarLimpiezaRecuadro();
