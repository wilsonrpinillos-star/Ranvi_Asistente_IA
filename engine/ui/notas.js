"use strict";
/* ---------- notas ---------- */
/* equipo (fase 6): tareas del equipo en Agentica (integración opcional). La clave la guarda la app en el Llavero; esta ventana nunca la ve */
const EQ={d:null,conectando:false,listo:false};
const esUrl=u=>/^https?:\/\//i.test(u||"");
const entregableUrl=t=>{const e=(t.entregables||[]).filter(x=>esUrl(x.donde));return e.length?e[e.length-1].donde:""};
function abrirEnlace(u){if(esUrl(u))location.href=u}          // la app lo abre en el navegador
async function cargarEquipo(){const d=await api("/api/agentica",{}); if(d.error){$("#equLado").innerHTML="<p class='fx-vacio'>"+esc(d.error)+"</p>";return}
  EQ.d=d; pintarEquipo(); actualizarEquRecuadro(d); if(FX.actual==="equipo")pintarCabecera()}
async function actualizarEquipo(){aviso("Consultando Agentica…");const r=await api("/api/agentica/consultar",{});if(r.aviso)aviso(r.aviso);else if(r.error)aviso(r.error);await cargarEquipo()}
function conectarEquipo(){const t=$("#equPegar")?$("#equPegar").value.trim():"";if(!t){aviso("Pega lo que copiaste en Agentica");return}
  if(nativo({accion:"agenticaConectar",texto:t})){EQ.conectando=true;pintarEquipo()}}
function desconectarEquipo(){nativo({accion:"agenticaDesconectar"})}
function agenticaResultado(r){EQ.conectando=false;
  if(!r.ok){aviso(r.error||"No se pudo conectar");reaccion("molesto",1400);pintarEquipo();return}
  if(r.desconectado){aviso(r.anulada?"Desconectado. La clave quedó anulada en Agentica.":"Desconectado de este Mac. Si Agentica no respondió, anula la conexión en Mi panel → Ranvi.")}
  else{aviso("Conectado como "+(r.cuenta||"administrador")+((r.organizacion&&r.organizacion.nombre)?" · "+r.organizacion.nombre:""));reaccion("feliz",1600,null,"¡Ya veo a tu equipo!")}
  cargarEquipo(); if(contexto()==="inicio")cargarMiDia()}
function itemEquipo(t){
  const u=entregableUrl(t), urgente=t.vencida?"u-vencido":t.estado==="en_aprobacion"?"u-hoy":"u-ok";
  return "<li class='fx-item'><div class='t'><span class='punto "+urgente+"'></span>"+esc(t.titulo)+"</div>"
    +"<div class='m'>"+esc(t.quien||"Sin responsable")+" · "+esc(t.categoria_nombre)+(t.prioridad&&t.prioridad!=="media"?" · prioridad "+esc(t.prioridad):"")+"</div>"
    +"<div class='m'>"+esc(t.estado_nombre)+(t.cuando?" · "+esc(t.cuando):"")+"</div>"
    +(t.nota_revision&&t.estado==="correcciones"?"<div class='f'>Corrección pedida: "+esc(t.nota_revision.slice(0,220))+"</div>":"")
    +(t.adjuntos&&t.adjuntos.length?"<div class='m'>📎 Archivo de apoyo: "+esc(t.adjuntos[0].nombre)+"</div>":"")
    +(t.entregables.length?"<div class='m'>Entregable: "+esc(t.entregables[t.entregables.length-1].titulo)+"</div>":"")
    +(EQ_ESPERA[t.estado]?"<div class='m'>"+EQ_ESPERA[t.estado]+"</div>":"")
    +((u||t.estado==="en_aprobacion")?"<div class='fx-acc'>"
      +(t.estado==="en_aprobacion"?"<button data-ea='aprobar' data-id='"+esc(t.id)+"' title='Pasa a completada en Agentica'>Aprobación ✓</button><button data-ea='devolver' data-id='"+esc(t.id)+"' title='Vuelve a quien la entregó, con lo que debe corregir'>Correcciones…</button>":"")
      +(u?"<button data-eu=\""+esc(u)+"\">Ver entregable</button>":"")+"</div>":"")+"</li>"}
/* Agentica solo deja aprobar o pedir correcciones de una entrega (tarea en aprobación, con entregable): las demás lo dicen. */
const EQ_ESPERA={pendiente:"Aprobación y correcciones: cuando la envíen a aprobación con su entregable.",en_progreso:"Aprobación y correcciones: cuando la envíen a aprobación con su entregable.",
  correcciones:"Esperando que la corrijan y la vuelvan a enviar a aprobación."};
/* aprobar y devolver (fase 6.3). Aprobar pide confirmación: en Agentica una tarea aprobada no se puede reabrir.
   Devolver exige el motivo. Si la tarea ya cambió en Agentica, el motor lo dice y no repite la acción. */
const tareaEquipo=id=>{const g=(EQ.d&&EQ.d.grupos)||{};
  return [].concat(g.aprobar||[],g.vencidas||[],g.por_vencer||[],g.devueltas||[],...(g.resto||[]).map(b=>b.tareas||[])).find(x=>x.id===id&&x.estado==="en_aprobacion")};
async function decidirEquipo(t,accion){
  if(!t||!t.id)return;
  let motivo="";
  if(accion==="aprobar"){
    const ok=await dialogo("¿Aprobar esta entrega?","<p>«"+esc(t.titulo)+"» pasará a <b>completada</b> en Agentica y se le avisará a quien la entregó. Una tarea aprobada ya no se puede reabrir.</p>",
      [{t:"Cancelar",v:false},{t:"Aprobar",v:true,primario:true}]);
    if(!ok)return;
  }else{
    const p=dialogo("Pedir correcciones","<p>«"+esc(t.titulo)+"» vuelve a quien la entregó, con este motivo:</p><div class='eq-con'><textarea id='dlgMotivo' maxlength='2000' placeholder='Qué debe corregirse' aria-label='Qué debe corregirse'></textarea></div>",
      [{t:"Cancelar",v:false},{t:"Pedir correcciones",v:true,primario:true}]);
    setTimeout(()=>{const m=$("#dlgMotivo");if(m)m.focus()},0);
    if(!await p)return;
    motivo=($("#dlgMotivo")||{}).value||"";
    if(!motivo.trim()){aviso("Escribe qué debe corregirse; no devolví nada.");return}
  }
  aviso(accion==="aprobar"?"Aprobando en Agentica…":"Devolviendo en Agentica…");
  const r=await api("/api/agentica/decidir",{id:t.id,accion,motivo});
  if(r.error){aviso(r.error);reaccion(r.cambio?"pensando":"molesto",1400)}
  else{aviso(r.mensaje);reaccion(accion==="aprobar"?"orgulloso":"guino",1500,null,accion==="aprobar"?"¡Aprobada!":"Devuelta con tu comentario.")}
  await cargarEquipo(); if(contexto()==="inicio")cargarMiDia();
}
/* Aprobar varias entregas de una vez: eliges cuáles (ninguna viene marcada) y confirmas una sola vez. Cada una se envía y se valida
   por separado en Agentica; si alguna ya cambió, se dice y no se repite. Devolver sigue siendo una por una (cada una lleva su motivo). */
async function aprobarVarias(){
  const lista=((EQ.d&&EQ.d.grupos&&EQ.d.grupos.aprobar)||[]).filter(x=>x.estado==="en_aprobacion").slice(0,30);
  if(!lista.length){aviso("No hay entregas esperando tu aprobación.");return}
  const ok=await dialogo("Aprobar varias entregas",
    "<p>Marca las que apruebas. Pasan a <b>completada</b> en Agentica y se avisa a quien las entregó; una tarea aprobada ya no se puede reabrir.</p>"
    +"<div class='eq-con' id='dlgVarias'>"+lista.map(t=>"<label style='display:block;margin:6px 0'><input type='checkbox' data-id='"+esc(t.id)+"'> "+esc(t.titulo)
      +(t.responsable?" <span class='gris'>· "+esc(t.responsable)+"</span>":"")+"</label>").join("")+"</div>",
    [{t:"Cancelar",v:false},{t:"Aprobar las marcadas",v:true,primario:true}]);
  if(!ok)return;
  const ids=[...document.querySelectorAll("#dlgVarias input:checked")].map(x=>x.dataset.id);
  if(!ids.length){aviso("No marcaste ninguna; no aprobé nada.");return}
  let bien=0;const mal=[];
  for(const id of ids){
    aviso("Aprobando "+(bien+mal.length+1)+" de "+ids.length+"…");
    const r=await api("/api/agentica/decidir",{id,accion:"aprobar",motivo:""});
    if(r.error)mal.push(r.error);else bien++;
    if(r.error&&!r.cambio)break;                 // un error de conexión o de clave: no se insiste con las demás
  }
  aviso(bien+" aprobada"+(bien===1?"":"s")+(mal.length?". "+mal[0]:"."));
  reaccion(bien?"orgulloso":"molesto",1500,null,bien?"¡Aprobadas!":"");
  await cargarEquipo(); if(contexto()==="inicio")cargarMiDia();
}
/* «Devolver…» desde el notch: la app abre Equipo y llama aquí */
async function devolverTarea(id){if(!EQ.d)await cargarEquipo();const t=tareaEquipo(id);if(t)decidirEquipo(t,"devolver");else aviso("Esa entrega ya no espera tu aprobación.")}
function pintarEquipo(){
  const d=EQ.d, L=$("#equLado"); if(!d)return;
  if(!d.conectado){
    L.innerHTML="<p class='fx-vacio'>Conecta Ranvi con Agentica para ver aquí lo que espera tu aprobación, lo vencido y lo que está por vencer.</p>"
      +"<ol class='fx-vacio' style='padding-left:18px;margin:4px 0 8px'><li>En Agentica, abre <b>Mi panel → Ranvi</b> y pulsa «Generar código».</li><li>Pulsa «Copiar para Ranvi» y pégalo aquí.</li></ol>"
      +"<div class='eq-con'><textarea id='equPegar' placeholder='https://… organización.CÓDIGO' spellcheck='false' aria-label='Dirección y código de Agentica'></textarea>"
      +"<div class='fx-acc' style='margin:0'><button id='equConectar'"+(EQ.conectando?" disabled":"")+">"+(EQ.conectando?"Conectando…":"Conectar")+"</button></div>"
      +"<p class='fx-vacio' style='font-size:11.5px'>La clave queda en el Llavero de este Mac. Ranvi solo habla con esa dirección, por HTTPS. Mail, Documentos y Calendario no salen del Mac.</p></div>";
    $("#equConectar").onclick=conectarEquipo;
    $("#equPegar").addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();conectarEquipo()}});
    return}
  const g=d.grupos||{}, c=d.cifras||{};
  const estado=d.problema==="clave"?"<div class='eq-estado mal'>La conexión ya no vale (se desconectó, venció o cambiaste la contraseña). Desconecta y vuelve a conectar con un código nuevo.</div>"
    :!d.con_clave?"<div class='eq-estado mal'>Falta la clave en el Llavero. Desconecta y vuelve a conectar.</div>"
    :"<div class='eq-estado"+(d.problema?" mal":"")+"'>"+esc(d.cuenta||"")+(d.organizacion&&d.organizacion.nombre?" · "+esc(d.organizacion.nombre):"")+" · "+(d.ultima?"actualizado "+hace(d.ultima):"aún sin consultar")+(d.problema==="red"?" · sin conexión":d.problema==="servidor"?" · Agentica no respondió":"")+"</div>";
  const sec=(t,l,vacio)=>"<div class='eq-grupo'><span>"+t+"</span><span>"+l.length+"</span></div>"+(l.length?"<ul class='fx-lista'>"+l.map(itemEquipo).join("")+"</ul>":"<p class='fx-vacio'>"+vacio+"</p>");
  const varias=(g.aprobar||[]).filter(x=>x.estado==="en_aprobacion").length>1&&d.con_clave&&!d.problema
    ?"<div class='fx-acc'><button data-ea='varias' title='Revisa la lista y aprueba varias entregas de una vez'>Aprobar varias…</button></div>":"";
  L.innerHTML=estado+sec("Espera tu aprobación",g.aprobar||[],"Nada espera tu aprobación.")+varias
    +sec("Vencidas",g.vencidas||[],"Nada vencido.")+sec("Por vencer (24 h)",g.por_vencer||[],"Nada vence en las próximas 24 horas.")
    +sec("Devueltas con correcciones",g.devueltas||[],"Nada devuelto.")
    +(g.resto&&g.resto.length?g.resto.map(b=>sec("Abiertas · "+b.responsable,b.tareas,"")).join(""):"<div class='eq-grupo'><span>Resto abierto</span><span>0</span></div><p class='fx-vacio'>Nada más abierto.</p>");
  L.onclick=e=>{const b=e.target.closest("button[data-eu]");if(b){abrirEnlace(b.dataset.eu);return}
    const a=e.target.closest("button[data-ea]");if(a){if(a.dataset.ea==="varias")aprobarVarias();else decidirEquipo(tareaEquipo(a.dataset.id),a.dataset.ea)}};
}
function actualizarEquRecuadro(r){
  const c=r.cifras||{}, listo=!!(r.conectado&&r.con_clave&&r.problema!=="clave");
  if(listo!==EQ.listo){EQ.listo=listo;if(NT.d)pintarNotas()}      // «Asignar en Agentica» solo con la conexión lista
  $("#vEqu").textContent=r.conectado&&c.aprobar?c.aprobar:"";
  $("#dEqu").textContent=!r.conectado?"conectar con Agentica":r.problema==="clave"?"vuelve a conectar":c.aprobar?"por aprobar"+(c.vencidas?" · "+c.vencidas+" vencida"+(c.vencidas===1?"":"s"):""):c.vencidas?c.vencidas+" vencida"+(c.vencidas===1?"":"s"):"al día";
}
function actualizarEquipoRecuadro(){api("/api/agentica/resumen",{}).then(r=>{if(!r.error)actualizarEquRecuadro(r)})}
actualizarEquipoRecuadro(); setInterval(()=>{if(!document.hidden){if(FX.actual==="equipo")cargarEquipo();else actualizarEquipoRecuadro()}},60000);

const NT={d:null,filtro:"abiertas",todas:false};
const NTIPO={nota:["Nota","#A8A29E"],recordatorio:["Recordatorio","#FDE047"],tarea:["Tarea para alguien","#F472B6"],reunion:["Reunión","#34D399"],correo:["Correo","#60A5FA"]};
async function cargarNotas(){
  const d=await api("/api/notas",{todas:NT.filtro==="cerradas"});
  if(d.error){$("#notLista").innerHTML="<li class='fx-vacio'>"+esc(d.error)+"</li>";return}
  NT.d=d; $("#contactos").innerHTML=d.contactos.map(c=>"<option value=\""+esc(c.nombre+" <"+c.correo+">")+"\">").join("");
  actualizarNotRecuadro(d.resumen); pintarNotas(); pintarNotasLado();
}
function actualizarNotRecuadro(r){
  $("#vNot").textContent=r.para_hoy||"";
  $("#dNot").textContent=r.para_hoy?(r.atrasadas?r.atrasadas+" sin validar":r.para_hoy+" para hoy"):r.abiertas?r.abiertas+" abierta"+(r.abiertas===1?"":"s"):"apuntes y recordatorios";
}
function actualizarNotasRecuadro(){api("/api/notas/resumen",{}).then(r=>{if(!r.error)actualizarNotRecuadro(r)})}
function notasVisibles(){
  const l=NT.d?NT.d.notas:[], f=NT.filtro;
  if(f==="cerradas")return l.filter(x=>x.estado!=="abierta");
  const ab=l.filter(x=>x.estado==="abierta");
  if(f==="hoy")return ab.filter(x=>x.vence);
  if(f==="tareas")return ab.filter(x=>x.tipo==="tarea");
  if(f==="sueltas")return ab.filter(x=>x.tipo==="nota");
  if(f==="agendar")return ab.filter(x=>x.tipo==="reunion"||x.tipo==="correo");
  return ab;
}
function pintarNotas(){
  const l=NT.d.notas.filter(x=>x.estado==="abierta"), n=k=>l.filter(k).length;
  const fil=[["abiertas","Abiertas",l.length],["hoy","Para hoy",n(x=>x.vence)],["tareas","Tareas para alguien",n(x=>x.tipo==="tarea")],["agendar","Reuniones y correos",n(x=>x.tipo==="reunion"||x.tipo==="correo")],["sueltas","Sueltas",n(x=>x.tipo==="nota")],["cerradas","Hechas y archivadas",""]];
  $("#notFiltros").innerHTML=fil.map(x=>"<button class='chip' data-nf='"+x[0]+"' aria-pressed='"+(NT.filtro===x[0])+"'>"+x[1]+(x[2]!==""?"<span class='n'>"+x[2]+"</span>":"")+"</button>").join("");
  const v=notasVisibles();
  $("#notLista").innerHTML=v.length?v.map(notaHTML).join(""):"<li class='fx-vacio'>"+(NT.filtro==="abiertas"?"No tienes notas abiertas. Escribe arriba lo que no quieres olvidar.":NT.filtro==="hoy"?"Nada para hoy.":"No hay notas aquí.")+"</li>";
}
function sugTexto(s){
  if(!s||s.tipo==="nota")return"";
  const p=s.persona&&s.persona.nombre?(s.tipo==="tarea"?" para "+s.persona.nombre:" con "+s.persona.nombre):"";
  if(s.tipo==="reunion")return"Reunión el "+diaLargo2(s.fecha)+" a las "+s.hora+p;
  if(s.tipo==="tarea")return"Tarea"+p+", seguimiento el "+diaLargo2(s.fecha);
  if(s.tipo==="correo")return"Correo"+(s.persona?" a "+s.persona.nombre:"");
  return"Recordatorio para el "+diaLargo2(s.fecha)+(s.hora?" a las "+s.hora:"");
}
function notaHTML(x){
  const tp=NTIPO[x.tipo]||NTIPO.nota, B=(a,t,c)=>"<button data-na='"+a+"'"+(c?" class='claude'":"")+">"+t+"</button>";
  const quien=x.persona?(x.tipo==="tarea"?"Para: ":"Con: ")+x.persona.nombre+(x.persona.correo&&x.persona.correo!==x.persona.nombre?" <"+x.persona.correo+">":""):"";
  let acc="";
  if(x.estado!=="abierta")acc=(x.agentica?B("equipo","Ver en Equipo"):"")+B("reabrir","Reabrir");
  else if(x.tipo==="nota"){const st=sugTexto(x.sugerencia);
    acc=(st?B("aceptar","Aceptar sugerencia"):"")+(EQ.listo&&x.sugerencia&&x.sugerencia.tipo==="tarea"?B("agentica","Asignar en Agentica"):"")+B("c:recordatorio","Recordatorio")+B("c:tarea","Tarea para…")+B("c:reunion","Reunión")+B("c:correo","Correo")+B("archivar","Archivar")}
  else if(x.tipo==="recordatorio")acc=B("hecha","Hecho ✓")+B("posponer","Posponer…")+B("atendida","Atendida")+B("c:recordatorio","Cambiar")+B("c:nota","Volver a nota")+B("archivar","Archivar");
  else if(x.tipo==="tarea")acc=(EQ.listo&&!x.agentica?B("agentica","Asignar en Agentica"):"")+B("correo","Pedir por correo")+B("hecha","Ya lo entregó ✓")+B("posponer","Posponer…")+B("atendida","Atendida")+B("claude","Redactar con Claude",1)+B("c:tarea","Cambiar");
  else if(x.tipo==="reunion")acc=B("calendario","Crear en Calendario")+B("claude","Preparar con Claude",1)+B("c:reunion","Cambiar")+B("archivar","Archivar");
  else if(x.tipo==="correo")acc=B("correo","Abrir borrador en Mail")+B("claude","Redactar con Claude",1)+B("c:correo","Cambiar")+B("archivar","Archivar");
  acc+=B("editar","Editar")+B("eliminar","Eliminar");
  const st=x.tipo==="nota"&&x.estado==="abierta"?sugTexto(x.sugerencia):"";
  const cierre=x.estado!=="abierta"?({hecha:"Hecha",atendida:"Atendida",archivada:"Archivada"}[x.estado]+(x.motivo?" · "+x.motivo:"")):"";
  return "<li class='nz-item"+(x.estado!=="abierta"?" cerrada":"")+"' data-id='"+esc(x.id)+"' style='--c:"+tp[1]+"'>"
    +"<div class='eti'>"+esc(tp[0])+(x.etiqueta?" · "+esc(x.etiqueta):"")+(x.tipo==="reunion"&&x.duracion?" · "+x.duracion+" min":"")+"</div>"
    +"<div class='t'>"+esc(x.texto)+"</div>"
    +((quien||cierre||x.pedido)?"<div class='m'>"+esc([quien,x.pedido?"pedido por correo "+hace(x.pedido):"",cierre].filter(Boolean).join(" · "))+"</div>":"")
    +(x.sugerir_cerrar&&x.estado==="abierta"?"<div class='m tag-vuelve'>Ya lo pospusiste "+x.veces_pospuesta+" veces: ¿lo das por atendido o lo preparas con Claude?</div>":"")
    +(st?"<div class='nz-sug'>💡 Ranvi sugiere: <b>"+esc(st)+"</b></div>":"")
    +"<div class='fx-acc'>"+acc+"</div></li>";
}
function pintarNotasLado(){
  const r=NT.d.resumen;
  $("#notLado").innerHTML="<p class='fx-vacio'>"+(r.abiertas?r.abiertas+" nota(s) abiertas · "+r.para_hoy+" para hoy"+(r.atrasadas?" ("+r.atrasadas+" sin validar de días anteriores)":"")+" · "+r.tareas+" tarea(s) para otras personas.":"Aún no tienes notas.")+"</p>"
    +"<div class='fx-acc' style='margin-bottom:8px'><button id='notNueva'>Nueva nota</button><button class='claude' id='notClaude'>Organizar con Claude</button></div>"
    +"<p class='fx-vacio'>Un recordatorio vuelve el día que elijas (por defecto, el siguiente día hábil) aquí y en «Mi día»; ese día lo validas: Hecho, Posponer o Atendida. Las tareas para alguien vuelven el día acordado para el seguimiento. Todo se queda en tu Mac.</p>";
}
$("#notLado").addEventListener("click",e=>{if(e.target.id==="notNueva")$("#notaTexto").focus();if(e.target.id==="notClaude")notasClaude()});
function notasClaude(){if(!NT.d||!NT.d.notas.some(x=>x.estado==="abierta")){aviso("No tienes notas abiertas");return}if(nativo({accion:"claude",texto:NT.d.texto}))aviso("Claude abierto con tus notas")}
async function guardarNota(){
  const t=$("#notaTexto").value.trim(); if(!t){$("#notaTexto").focus();return}
  const r=await api("/api/notas/crear",{texto:t}); if(r.error){aviso(r.error);return}
  $("#notaTexto").value=""; if(NT.filtro==="cerradas")NT.filtro="abiertas";
  const st=sugTexto(r.nota.sugerencia); reaccion("feliz",1200,null,st?"Apuntado. ¿"+st.split(" el ")[0]+"?":"Apuntado.");
  await cargarNotas(); actualizarRecuadros();
}
$("#notaGuardar").onclick=guardarNota;
$("#notaTexto").addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey&&!e.isComposing){e.preventDefault();guardarNota()}});
$("#notFiltros").onclick=e=>{const b=e.target.closest("[data-nf]");if(!b)return;const antes=NT.filtro;NT.filtro=b.dataset.nf;if((antes==="cerradas")!==(NT.filtro==="cerradas"))cargarNotas();else pintarNotas()};
function personaDe(txt){
  const t=(txt||"").trim(); if(!t)return null;
  const m=t.match(/^(.*?)\s*<\s*([^>]+)\s*>$/); if(m)return{nombre:m[1].trim(),correo:m[2].trim()};
  if(/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(t))return{nombre:"",correo:t};
  const c=(NT.d&&NT.d.contactos||[]).find(c=>c.nombre.toLowerCase()===t.toLowerCase()); return c?{nombre:c.nombre,correo:c.correo}:{nombre:t,correo:""};
}
async function convertirNota(x,tipo,base){
  base=base||x; const p=base.persona, pv=p?(p.nombre&&p.correo&&p.nombre!==p.correo?p.nombre+" <"+p.correo+">":(p.correo||p.nombre)):"";
  if(tipo==="nota"){const r=await api("/api/notas/convertir",{id:x.id,tipo:"nota"});if(r.error)aviso(r.error);await cargarNotas();return}
  const f=base.fecha||"", h=base.hora||"", dur=x.duracion||base.duracion||60;
  const titulo={recordatorio:"Recordatorio",tarea:"Tarea para alguien",reunion:"Reunión",correo:"Correo"}[tipo];
  let campos="<div class='nz-campos'><label class='ancho'>Texto<textarea id='cvTexto'>"+esc(x.texto)+"</textarea></label>";
  if(tipo!=="correo")campos+="<label>"+(tipo==="tarea"?"Para cuándo (vuelve ese día para el seguimiento)":tipo==="reunion"?"Fecha":"Vuelve el")+"<input type='date' id='cvFecha' class='campo' value='"+esc(f)+"'></label>";
  if(tipo==="recordatorio"||tipo==="reunion")campos+="<label>Hora"+(tipo==="recordatorio"?" (opcional)":"")+"<input type='time' id='cvHora' class='campo' value='"+esc(h)+"'></label>";
  if(tipo==="reunion")campos+="<label>Duración<select id='cvDur' class='campo'>"+[30,45,60,90,120].map(m=>"<option value='"+m+"'"+(m==dur?" selected":"")+">"+m+" min</option>").join("")+"</select></label>";
  if(tipo!=="recordatorio")campos+="<label class='ancho'>"+(tipo==="tarea"?"A quién":tipo==="reunion"?"Con quién (opcional)":"Para")+"<input id='cvPersona' class='campo' list='contactos' value=\""+esc(pv)+"\" placeholder='Nombre <correo> o solo el correo'></label>";
  campos+="</div>"+(tipo==="reunion"?"<p class='gris' style='font-size:12px'>«Crear en Calendario» abre el evento en la app Calendario para que elijas el calendario. No se invita a nadie automáticamente.</p>":"")
    +(tipo==="tarea"?"<p class='gris' style='font-size:12px'>Con «Pedir por correo» se abre un borrador en Mail (tú lo envías). Cuando lo envíes, «Esperando respuesta» lo sigue.</p>":"");
  const r=await dialogo(titulo,campos,[{t:"Cancelar",v:null},{t:"Guardar",v:"ok",primario:true}]);
  if(r!=="ok")return;
  const c={texto:$("#cvTexto")?$("#cvTexto").value:"",fecha:$("#cvFecha")?$("#cvFecha").value:"",hora:$("#cvHora")?$("#cvHora").value:"",duracion:$("#cvDur")?$("#cvDur").value:"",persona:$("#cvPersona")?personaDe($("#cvPersona").value):null};
  const d=await api("/api/notas/convertir",{id:x.id,tipo,campos:c});
  if(d.error){await dialogo("No se pudo guardar","<p class='mal'>"+esc(d.error)+"</p>",[{t:"Cerrar",primario:true}]);return}
  reaccion("feliz",1200,null,{recordatorio:"Te lo recuerdo.",tarea:"Le haré seguimiento.",reunion:"Lista para el Calendario.",correo:"Listo para Mail."}[tipo]);
  await cargarNotas(); actualizarRecuadros();
}
/* «Asignar en Agentica» (fase 6.4, D8). Ranvi propone responsable, categoría, fecha y prioridad; tú confirmas en el
   diálogo y solo eso sale del Mac. Agentica crea la tarea y avisa a la persona; la nota queda enlazada y se cierra. */
/* Desde «Tarea para…» (conRanvi): además de asignarla en Agentica, se puede dejar solo en Ranvi (seguimiento por correo). */
const AG_EXT=["pdf","docx","xlsx","pptx","txt","md","csv","png","jpg","jpeg","webp"], AG_ACEPTA=AG_EXT.map(e=>"."+e).join(","), AG_MAX=4*1024*1024;
const kb=b=>b>=1048576?(b/1048576).toFixed(1)+" MB":Math.max(1,Math.round(b/1024))+" KB";
function leerArchivo(f){return new Promise((ok,mal)=>{const r=new FileReader();r.onload=()=>ok(String(r.result).split(",")[1]||"");r.onerror=()=>mal(r.error);r.readAsDataURL(f)})}
async function asignarNota(x,previo,error,conRanvi){
  const p=await api("/api/agentica/proponer",{id:x.id});
  if(p.error){if(conRanvi){aviso(p.error+" La dejo como tarea en Ranvi.");return convertirNota(x,"tarea")}aviso(p.error);reaccion("pensando",1200);return}
  const v=Object.assign({responsable:p.propuesto,categoria:p.categoria,titulo:p.titulo,descripcion:p.descripcion,fecha:p.fecha,hora:p.hora,prioridad:p.prioridad},previo||{});
  const R=p.responsables, opR=cl=>R.filter(r=>r.clase===cl).map(r=>"<option value=\""+esc(r.ref)+"\""+(r.ref===v.responsable?" selected":"")+">"+esc(r.nombre)+(r.area?" · "+esc(r.area):"")+"</option>").join("");
  const grupo=(t,cl)=>{const o=opR(cl);return o?"<optgroup label='"+t+"'>"+o+"</optgroup>":""};
  const html=(error?"<p class='mal'>"+esc(error)+"</p>":"")
    +(p.ambiguo&&!previo?"<p class='gris' style='font-size:12px'>Hay más de una persona con ese nombre: elige a quién.</p>":"")
    +"<div class='nz-campos'><label class='ancho'>A quién<select id='agResp' class='campo'><option value=''>Elige…</option>"+grupo("Gestores","gestor")+grupo("Asesores","asesor")+"</select></label>"
    +"<label class='ancho'>Categoría<select id='agCat' class='campo'></select></label>"
    +"<label class='ancho'>Nombre de la tarea<input id='agTit' class='campo' maxlength='200' value=\""+esc(v.titulo)+"\"></label>"
    +"<label class='ancho'>Descripción<textarea id='agDesc' maxlength='2000'>"+esc(v.descripcion)+"</textarea></label>"
    +"<label>Vence<input type='date' id='agFecha' class='campo' value='"+esc(v.fecha)+"'></label>"
    +"<label>Hora<input type='time' id='agHora' class='campo' value='"+esc(v.hora)+"'></label>"
    +"<label>Prioridad<select id='agPri' class='campo'>"+p.prioridades.map(o=>"<option value='"+esc(o.id)+"'"+(o.id===v.prioridad?" selected":"")+">"+esc(o.nombre)+"</option>").join("")+"</select></label>"
    +"<label class='ancho'>Archivo de apoyo (opcional)<input type='file' id='agArch' class='campo' accept='"+AG_ACEPTA+"'></label>"
    +"<p class='gris ancho' style='font-size:12px;margin:0' id='agArchInfo'></p></div>"
    +"<p class='gris' style='font-size:12px'>Un archivo de hasta 4 MB (PDF, Word, Excel, PowerPoint, TXT, MD, CSV, PNG, JPG o WebP) que ayude a desarrollar la tarea. <b>Sale de tu Mac hacia Agentica</b> junto con la tarea y lo podrán descargar sus responsables.</p>"
    +"<p class='gris' style='font-size:12px'>Solo se envía a Agentica lo que ves aquí. Agentica crea la tarea y le avisa a la persona. La nota queda en Ranvi como tarea para esa persona, enlazada y cerrada: el seguimiento sigue en «Equipo».</p>"
    +(conRanvi?"<p class='gris' style='font-size:12px'>¿Es para alguien fuera del equipo de Agentica? Pulsa «Solo en Ranvi» y la sigues por correo.</p>":"");
  const pr=dialogo(conRanvi?"Tarea para alguien del equipo":"Asignar en Agentica",html,
    [{t:"Cancelar",v:null}].concat(conRanvi?[{t:"Solo en Ranvi",v:"ranvi"}]:[]).concat([{t:"Asignar en Agentica",v:"ok",primario:true}]));
  const cats=()=>{const r=R.find(r=>r.ref===$("#agResp").value), sel=$("#agCat");
    if(!r){sel.innerHTML="<option value=''>Primero elige a quién</option>";return}
    const pre=r.ref===v.responsable&&r.categorias.includes(v.categoria)?v.categoria:r.ultima||(r.categorias.length===1?r.categorias[0]:"");
    sel.innerHTML=(pre?"":"<option value=''>Elige…</option>")+r.categorias.map(c=>"<option value=\""+esc(c)+"\""+(c===pre?" selected":"")+">"+esc(c)+"</option>").join("")};
  let adj=(previo&&previo.adjunto)||null;                 // {nombre, datos(base64), tamano}: se conserva si hay que reintentar
  const infoArch=(m,mal)=>{const i=$("#agArchInfo");if(i){i.className="ancho "+(mal?"mal":"gris");i.textContent=m}};
  const pintaArch=()=>infoArch(adj?"Se enviará: "+adj.nombre+" ("+kb(adj.tamano)+"). Elige otro archivo para cambiarlo.":"");
  setTimeout(()=>{cats();$("#agResp").onchange=cats;if(!$("#agResp").value)$("#agResp").focus();pintaArch();
    $("#agArch").onchange=async()=>{const f=$("#agArch").files[0];if(!f)return;
      const ext=(f.name.split(".").pop()||"").toLowerCase();
      if(!AG_EXT.includes(ext)){$("#agArch").value="";infoArch("«"+f.name+"»: formato no admitido.",true);return}
      if(!f.size){$("#agArch").value="";infoArch("«"+f.name+"» está vacío.",true);return}
      if(f.size>AG_MAX){$("#agArch").value="";infoArch("«"+f.name+"» pesa más de 4 MB ("+kb(f.size)+").",true);return}
      try{adj={nombre:f.name,datos:await leerArchivo(f),tamano:f.size};pintaArch()}catch(e){adj=null;infoArch("No pude leer «"+f.name+"».",true)}}},0);
  const elegido=await pr;
  if(elegido==="ranvi")return convertirNota(x,"tarea");
  if(elegido!=="ok")return;
  const c={responsable:$("#agResp").value,categoria:$("#agCat").value,titulo:$("#agTit").value,descripcion:$("#agDesc").value,fecha:$("#agFecha").value,hora:$("#agHora").value,prioridad:$("#agPri").value};
  if(adj)c.adjunto=adj;
  aviso(adj?"Asignando en Agentica y subiendo el archivo…":"Asignando en Agentica…");
  const r=await api("/api/agentica/asignar",{id:x.id,campos:c});
  if(r.error){reaccion("molesto",1200);
    if(/ya está asignada|No pude llegar|ya no vale|Falta la clave|no está conectado|Ya la estoy/.test(r.error)){aviso(r.error);await cargarNotas();return}
    return asignarNota(x,c,r.error,conRanvi)}
  if(r.adjunto_error){reaccion("sorpresa",1500,null,"Asignada, pero sin el archivo");await dialogo("Tarea asignada, archivo pendiente","<p>"+esc(r.mensaje)+"</p>",[{t:"Entendido",primario:true}])}
  else{aviso(r.mensaje); reaccion("orgulloso",1500,null,"¡Asignada en Agentica!")}
  await cargarNotas(); actualizarRecuadros(); cargarEquipo();
}
/* Editar el texto de una nota (abierta o cerrada). Una nota suelta vuelve a recibir sugerencia con el texto nuevo. */
async function editarNota(x){
  const r=await dialogo("Editar nota","<div class='nz-campos'><label class='ancho'>Texto<textarea id='edTexto' maxlength='4000' rows='6'>"+esc(x.texto)+"</textarea></label></div>"
    +"<p class='gris' style='font-size:12px'>Para cambiar la fecha, la hora o la persona usa «Cambiar» en la nota.</p>",[{t:"Cancelar",v:null},{t:"Guardar",v:"ok",primario:true}]);
  if(r!=="ok")return;
  const t=$("#edTexto")?$("#edTexto").value.trim():"";
  if(t===x.texto.trim())return;
  const d=await api("/api/notas/editar",{id:x.id,texto:t});
  if(d.error){await dialogo("No se pudo guardar","<p class='mal'>"+esc(d.error)+"</p>",[{t:"Cerrar",primario:true}]);return}
  aviso("Nota actualizada"); await cargarNotas(); actualizarRecuadros();
}
/* Eliminar: para siempre y solo después de confirmar. «Archivar» sí se puede deshacer con «Reabrir». */
async function eliminarNota(x){
  const extra=(x.agentica?"<p class='gris' style='font-size:12px'>La tarea ya creada en Agentica no se borra: sigue en «Equipo».</p>":"")
    +(x.pedido?"<p class='gris' style='font-size:12px'>El borrador o correo que abriste en Mail no se toca.</p>":"");
  const r=await dialogo("¿Eliminar esta nota?","<p style='white-space:pre-wrap;word-break:break-word'>"+esc(x.texto.length>300?x.texto.slice(0,297)+"…":x.texto)+"</p>"
    +"<p>Se borra para siempre y no se puede deshacer. Si solo quieres sacarla de la lista, usa «Archivar».</p>"+extra,
    [{t:"Cancelar",v:null,primario:true},{t:"Eliminar",v:"ok"}]);
  if(r!=="ok")return;
  const d=await api("/api/notas/eliminar",{id:x.id});
  if(d.error){aviso(d.error);reaccion("molesto",1200);return}
  aviso("Nota eliminada"); await cargarNotas(); actualizarRecuadros();
}
function claudeNota(x){
  const p=x.persona?x.persona.nombre:"";
  const t=x.tipo==="tarea"?"Redáctame un correo breve y cordial para pedirle a "+(p||"esta persona")+" lo siguiente"+(x.fecha?", con fecha límite el "+diaLargo2(x.fecha):"")+":\n\n"+x.texto
    :x.tipo==="reunion"?"Ayúdame a preparar esta reunión"+(x.fecha?" del "+diaLargo2(x.fecha)+(x.hora?" a las "+x.hora:""):"")+(p?" con "+p:"")+": objetivo, agenda breve y qué llevar.\n\n"+x.texto
    :"Redáctame este correo"+(p?" para "+p:"")+", breve y claro:\n\n"+x.texto;
  if(nativo({accion:"claude",texto:t}))aviso("Claude abierto");
}
$("#notLista").addEventListener("click",async e=>{
  const b=e.target.closest("button[data-na]"); if(!b)return; const id=b.closest("[data-id]").dataset.id;
  const x=NT.d.notas.find(n=>n.id===id); if(!x)return; const a=b.dataset.na;
  if(a==="c:tarea"&&x.tipo==="nota"&&EQ.listo&&!x.agentica){await asignarNota(x,null,null,true);return}
  if(a.startsWith("c:")){await convertirNota(x,a.slice(2));return}
  if(a==="aceptar"){await convertirNota(x,x.sugerencia.tipo,x.sugerencia);return}
  if(a==="editar"){await editarNota(x);return}
  if(a==="eliminar"){await eliminarNota(x);return}
  if(a==="claude"){claudeNota(x);return}
  if(a==="agentica"){await asignarNota(x);return}
  if(a==="equipo"){abrirFuncion("equipo");return}
  if(a==="correo"||a==="calendario"){const r=await api("/api/notas/llevar",{id,a});if(r.error){aviso(r.error);return}
    aviso(a==="correo"?"Borrador abierto en Mail: revísalo y envíalo tú":"Evento abierto en Calendario: elige el calendario y guárdalo");await cargarNotas();return}
  let extra={}; if(a==="posponer"){extra=await elegirRegreso(x.titulo,"");if(!extra)return}
  const r=await api("/api/notas/marcar",Object.assign({id,accion:a},extra));
  if(r.error){aviso(r.error);reaccion("molesto",1200);return}
  if(a==="posponer")avisoPospuesto({hasta:r.nota.fecha,veces:r.nota.veces_pospuesta});
  else if(a==="hecha")reaccion("feliz",1400,null,"¡Uno menos!"); else if(a==="atendida")reaccion("guino",1200,null,"Atendida.");
  await cargarNotas(); actualizarRecuadros();
});
