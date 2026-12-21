"use strict";
/* ---------- escaneo ---------- */
async function escanear(que){
  if(FX.actual!=="organizar")abrirFuncion("organizar");
  const origenes=que==="ambos"?["descargas","escritorio"]:[que]; S.origenes=origenes;
  aviso("Revisando… (solo lectura)"); ranviBase("pensando");
  document.querySelectorAll("[data-scan]").forEach(b=>b.disabled=true);
  const d=await api("/api/escanear",{origenes});
  document.querySelectorAll("[data-scan]").forEach(b=>b.disabled=false); ranviBase("normal");
  if(d.error){reaccion("molesto",2000);await dialogo("No se pudo revisar","<p class='mal'>"+esc(d.error)+"</p>",[{t:"Cerrar",primario:true}]);return}
  S.filas=d.filas; S.ign=d.ignorados; S.carpetas=d.carpetas; S.existentes=d.existentes||d.carpetas; S.filtro="todos"; S.busca=""; $("#buscar").value="";
  $("#carpetas").innerHTML=S.carpetas.map(c=>"<option value=\""+esc(c)+"\">").join("");
  S.cargado=true; mostrarZona(); render();
  aviso(S.filas.length?S.filas.length+" elemento(s) para revisar":"No hay nada por organizar");
  if(S.filas.length)reaccion("sorpresa",1300);else reaccion("feliz",1600);
}

/* ---------- pintura ---------- */
function icono(f){if(f.carpeta)return"📁";const e=(f.nombre.split(".").pop()||"").toLowerCase();
  if(["pdf"].includes(e))return"📕";if(["doc","docx","odt","rtf","txt","md"].includes(e))return"📄";if(["xls","xlsx","xlsm","csv","numbers"].includes(e))return"📊";
  if(["ppt","pptx","key"].includes(e))return"📽️";if(["png","jpg","jpeg","gif","heic","webp"].includes(e))return"🖼️";if(["zip","rar","7z"].includes(e))return"🗜️";if(["html","htm"].includes(e))return"🌐";return"📎"}
function insignia(f){
  const m={nuevo:["i-nuevo","Nuevo"],identico:["i-identico","Repetido"],version:["i-version","Nueva versión"],reciente:["i-reciente","Reciente"]}[f.estado]||["i-nuevo",f.estado];
  let h="<span class='insignia "+m[0]+"'>"+m[1]+"</span>";
  if(f.estado==="nuevo"&&f.confianza==="baja")h="<span class='insignia i-baja'>Sin destino claro</span>";
  else if(f.estado==="nuevo"&&f.confianza==="media")h="<span class='insignia i-nuevo'>Sugerido por parecido</span>";
  return h;
}
function visibles(){
  const q=S.busca.trim().toLowerCase();
  return S.filas.filter(f=>{
    if(q&&!f.nombre.toLowerCase().includes(q))return false;
    switch(S.filtro){case"descargas":return f.origen==="descargas";case"escritorio":return f.origen==="escritorio";
      case"identico":return f.estado==="identico";case"version":return f.estado==="version";
      case"pendiente":return f.estado==="nuevo"&&f.confianza==="baja";case"reciente":return f.estado==="reciente";default:return true}
  });
}
function render(){
  const r=S.filas, n=k=>r.filter(k).length;
  const filtros=[["todos","Todos",r.length],["descargas","Descargas",n(f=>f.origen==="descargas")],["escritorio","Escritorio",n(f=>f.origen==="escritorio")],
    ["identico","Repetidos",n(f=>f.estado==="identico")],["version","Nuevas versiones",n(f=>f.estado==="version")],
    ["pendiente","Sin destino claro",n(f=>f.estado==="nuevo"&&f.confianza==="baja")],["reciente","Recientes",n(f=>f.estado==="reciente")]];
  $("#filtros").innerHTML=filtros.filter(x=>x[0]==="todos"||x[2]>0).map(x=>"<button class='chip' data-f='"+x[0]+"' aria-pressed='"+(S.filtro===x[0])+"'>"+x[1]+"<span class='n'>"+x[2]+"</span></button>").join("");
  $("#resumen").innerHTML=r.length?"<span class='ficha'>"+r.length+" elementos</span><span class='ficha'>"+n(f=>f.marcado)+" listos para mover</span>":"";
  const v=visibles();
  $("#filas").innerHTML=v.length?v.map(fila).join(""):"<div style='padding:28px;text-align:center;color:var(--suave)'>"+(r.length?"Ningún elemento coincide con este filtro.":"¡Todo en orden! No hay nada por organizar en "+S.origenes.map(o=>ORIG[o]).join(" ni en ")+".")+"</div>";
  $("#ignResumen").textContent=S.ign.length?S.ign.length+" elemento(s) que la app no toca (instaladores, temporales, accesos directos…)":"";
  $("#ignorados").hidden=!S.ign.length;
  $("#ignLista").innerHTML=S.ign.map(i=>"<li>"+esc(i.nombre)+" <span class='gris'>— "+ORIG[i.origen]+": "+esc(i.motivo)+"</span></li>").join("");
  const todos=v.length&&v.every(f=>f.marcado); $("#todos").checked=!!todos;
  contador();
}
function fila(f){
  const i=S.filas.indexOf(f), nueva=f.destino&&!(S.existentes||[]).includes(f.destino);
  const meta=(f.carpeta?f.n_archivos+" archivos · ":"")+fmtB(f.tam)+" · "+ORIG[f.origen]+" · "+esc(f.mtime);
  return "<div class='fila"+(f.marcado?"":" apagada")+"' data-i='"+i+"' role='row'>"
   +"<div><input type='checkbox' data-a='marca' "+(f.marcado?"checked":"")+" aria-label='Conservar "+esc(f.nombre)+"'></div>"
   +"<div class='arch'><div class='ico' aria-hidden='true'>"+icono(f)+"</div><div style='min-width:0'><div class='nom'>"+esc(f.nombre)+"</div><div class='meta'>"+meta+"</div>"
   +"<div class='motivo'>"+insignia(f)+esc(f.motivo)+"</div></div></div>"
   +"<div><input class='campo"+(nueva?" nueva":"")+"' list='carpetas' data-a='destino' value=\""+esc(f.destino)+"\" title=\""+esc(f.destino)+"\" aria-label='Carpeta de destino' spellcheck='false'>"
   +"<div class='pie-campo'>"+(nueva?"<span style='color:var(--aviso)'>Carpeta nueva: se creará</span>":"")+"<button class='enlace' data-a='regla'>Recordar esta carpeta para archivos parecidos…</button></div></div>"
   +"<div><input class='campo' data-a='nombre' value=\""+esc(f.nombre_final)+"\" aria-label='Nombre final' spellcheck='false'>"
   +"<div class='pie-campo'>"+(f.carpeta?"":"<button class='enlace' data-a='estandar'>Usar nombre estándar</button>")+(f.nombre_final!==f.nombre?"<button class='enlace' data-a='original'>Volver al original</button>":"")+"</div></div></div>";
}
function contador(){
  const k=S.filas.filter(f=>f.marcado).length; $("#contador").textContent=k?k+" seleccionado"+(k>1?"s":""):"Nada seleccionado";
  $("#btnAplicar").disabled=!k; $("#btnAplicar").textContent=k?"Aplicar ("+k+")…":"Aplicar…";
}

/* ---------- eventos ---------- */
$("#filtros").onclick=e=>{const b=e.target.closest("[data-f]");if(b){S.filtro=b.dataset.f;render()}};
$("#buscar").oninput=e=>{S.busca=e.target.value;render()};
$("#todos").onchange=e=>{visibles().forEach(f=>f.marcado=e.target.checked);render()};
$("#btnListos").onclick=()=>{if(contexto()==="limpieza"){limRecomendado();return}S.filas.forEach(f=>f.marcado=(f.estado!=="reciente"&&!(f.estado==="nuevo"&&f.confianza==="baja")&&!(f.estado==="identico"&&!f.marcado&&f.destino&&!f.destino.includes("Duplicados"))));render()};
$("#btnNinguno").onclick=()=>{if(contexto()==="limpieza"){Object.values(L.cam).forEach(c=>c.marcado=false);renderLimpieza();return}S.filas.forEach(f=>f.marcado=false);render()};
$("#filas").addEventListener("change",e=>{
  const fl=e.target.closest(".fila"); if(!fl)return; const f=S.filas[+fl.dataset.i], a=e.target.dataset.a;
  if(a==="marca"){f.marcado=e.target.checked;fl.classList.toggle("apagada",!f.marcado);contador();$("#todos").checked=visibles().every(x=>x.marcado)}
  if(a==="destino"){if(f.destino_prop===undefined)f.destino_prop=f.destino;f.destino=e.target.value.trim();f.marcado=true;render()}
  if(a==="nombre"){f.nombre_final=e.target.value}
});
$("#filas").addEventListener("click",async e=>{
  const b=e.target.closest("button[data-a]"); if(!b)return; const fl=b.closest(".fila"), f=S.filas[+fl.dataset.i], a=b.dataset.a;
  if(a==="estandar"){f.nombre_final=(f.estado==="version"&&!f.nombre_estandar.startsWith(S.estado.ajustes.prefijo)?S.estado.ajustes.prefijo:"")+f.nombre_estandar;render()}
  if(a==="original"){f.nombre_final=f.estado==="version"?S.estado.ajustes.prefijo+f.nombre:f.nombre;render()}
  if(a==="regla")recordar(f);
});

async function recordar(f){
  const pal=(f.nombre.replace(/\.[^.]+$/,"").normalize("NFD").replace(/[̀-ͯ]/g,"").split(/[^A-Za-z0-9]+/).filter(w=>w.length>3&&!/^\d+$/.test(w))).slice(0,2).join(" ");
  const r=await dialogo("Recordar esta carpeta",
    "<p>Cuando un archivo <b>contenga</b> estas palabras, la app propondrá:</p><p class='gris' style='margin:0 0 8px'>"+esc(f.destino)+"</p>"
    +"<input id='kw' class='campo' value=\""+esc(pal)+"\" spellcheck='false' aria-label='Palabras clave'><p class='gris' style='font-size:12px'>No distingue mayúsculas ni tildes. Puedes quitar la regla en «Ajustes y reglas».</p>",
    [{t:"Cancelar",v:null},{t:"Guardar regla",v:"ok",primario:true}]);
  if(r!=="ok")return; const kw=$("#kw")?$("#kw").value:pal;
  const d=await api("/api/reglas/agregar",{contiene:kw,destino:f.destino});
  if(d.error)await dialogo("No se pudo guardar la regla","<p class='mal'>"+esc(d.error)+"</p>",[{t:"Cerrar",primario:true}]); else{aviso("Regla guardada");reaccion("feliz",1400,null,"Lo recordaré.");await cargarEstado()}
}

/* ---------- aplicar ---------- */
$("#btnAplicar").onclick=async()=>{
  if(contexto()==="limpieza")return aplicarLimpieza();
  const sel=S.filas.filter(f=>f.marcado); if(!sel.length)return;
  const dup=sel.filter(f=>f.estado==="identico").length, ver=sel.filter(f=>f.estado==="version").length, pend=sel.filter(f=>f.estado==="nuevo"&&f.confianza==="baja").length;
  const lis=sel.slice(0,60).map(f=>"<li><b>"+esc(f.nombre)+"</b>"+(f.nombre_final!==f.nombre?" → <span class='ok'>"+esc(f.nombre_final)+"</span>":"")+"<br><span class='gris'>a Documentos/"+esc(f.destino)+"</span></li>").join("");
  const r=await dialogo("Mover "+sel.length+" elemento"+(sel.length>1?"s":"")+" a Documentos",
    "<p style='margin:0 0 6px'>"+(dup?dup+" repetido(s) irán a la carpeta de duplicados. ":"")+(ver?ver+" nueva(s) versión(es) llevarán el prefijo. ":"")+(pend?pend+" van a la carpeta de pendientes. ":"")+"Nada se borra ni se sobrescribe, y podrás deshacerlo.</p><ul class='lista'>"+lis+"</ul>"+(sel.length>60?"<p class='gris'>…y "+(sel.length-60)+" más.</p>":""),
    [{t:"Cancelar",v:null},{t:"Mover ahora",v:"ok",primario:true}]);
  if(r!=="ok")return;
  const items=sel.map(f=>({origen:f.origen,nombre:f.nombre,destino:f.destino,nombre_final:f.nombre_final}));
  $("#btnAplicar").disabled=true; const d=await api("/api/aplicar",{items});
  if(d.error){reaccion("molesto",2000);await dialogo("No se pudo aplicar","<p class='mal'>"+esc(d.error)+"</p>",[{t:"Cerrar",primario:true}]);contador();return}
  const mov=d.resultados.filter(x=>x.estado==="movido"), otros=d.resultados.filter(x=>x.estado!=="movido");
  reaccion(mov.length?"orgulloso":"molesto",2600);
  const h="<p class='ok' style='font-weight:600'>"+mov.length+" elemento(s) movido(s).</p>"+(otros.length?"<p class='mal'>"+otros.length+" no se movieron (todo lo demás quedó intacto):</p>":"")
    +"<ul class='lista'>"+otros.map(x=>"<li><b>"+esc(x.nombre)+"</b><br><span class='mal'>"+esc(x.detalle)+"</span></li>").join("")+mov.slice(0,40).map(x=>"<li>✓ "+esc(x.nombre)+"<br><span class='gris'>→ "+esc(x.destino)+"</span></li>").join("")+"</ul>";
  const acc=await dialogo("Listo",h,[{t:"Cerrar",v:null},{t:"Mostrar en Finder",v:"finder"},{t:"Deshacer esta tanda",v:"deshacer"}].filter(b=>mov.length||b.v===null));
  if(acc==="finder"&&mov.length)await api("/api/mostrar",{ruta:mov[0].destino});
  if(acc==="deshacer")await deshacer(d.lote);
  else await ofrecerReglas(sel.filter(f=>f.destino_prop!==undefined&&f.destino!==f.destino_prop&&f.estado==="nuevo"&&mov.some(x=>x.nombre===f.nombre)));
  await cargarEstado(); if(S.origenes.length)await escanear(S.origenes.length===2?"ambos":S.origenes[0]);
};

/* Aprender (fase 4): si elegiste otra carpeta, Ranvi propone recordarla con una regla; tú decides cuáles se crean. */
async function ofrecerReglas(cambiadas){
  if(!cambiadas.length)return;
  const p=await api("/api/aprender/proponer",{items:cambiadas.map(f=>({nombre:f.nombre,destino:f.destino}))});
  const ps=(p&&p.propuestas)||[]; if(!ps.length)return;
  const html="<p>Elegiste otra carpeta para "+(ps.length>1?"estos archivos":"este archivo")+". ¿Quieres que Ranvi lo recuerde la próxima vez?</p><ul class='lista'>"
    +ps.map((x,i)=>"<li><label class='aj-sw'><input type='checkbox' id='apS"+i+"' checked><span><b>"+esc(x.archivo)+"</b></span></label>"
      +"<div class='aj-add' style='margin-top:6px'><input class='campo' id='apP"+i+"' value=\""+esc(x.palabras)+"\" spellcheck='false' aria-label='Palabras que debe contener el nombre'></div>"
      +"<span class='gris'>→ "+esc(x.destino)+(x.gana_hoy?" · hoy lo manda «"+esc(x.gana_hoy)+"» a otra carpeta":"")+"</span></li>").join("")
    +"</ul><p class='gris' style='font-size:12px'>Cuando el nombre de un archivo contenga esas palabras (sin importar tildes ni mayúsculas), Ranvi propondrá esa carpeta. Separa con comas si son varias. La nueva regla queda primera y puedes cambiarla en Ajustes → Organizar y vigilancia.</p>";
  const v=await dialogo("¿Recordar estas carpetas?",html,[{t:"No, gracias",v:null},{t:"Crear reglas",v:"ok",primario:true}]);
  if(v!=="ok")return;
  const reglas=ps.map((x,i)=>({sel:$("#apS"+i).checked,palabras:$("#apP"+i).value.trim(),destino:x.destino})).filter(x=>x.sel&&x.palabras);
  if(!reglas.length)return;
  const r=await api("/api/aprender/crear",{reglas});
  if(r.errores&&r.errores.length)await dialogo("Algunas reglas no se crearon","<ul class='lista'>"+r.errores.map(x=>"<li><b>"+esc(x.palabras)+"</b><br><span class='mal'>"+esc(x.error)+"</span></li>").join("")+"</ul>",[{t:"Cerrar",primario:true}]);
  if(r.creadas&&r.creadas.length){aviso(r.creadas.length+" regla"+(r.creadas.length>1?"s creadas":" creada"));reaccion("feliz",1400,null,"Lo recordaré.")}
}
async function deshacer(lote){
  const e=await api("/api/estado"); const ult=(e.lotes||[]).find(l=>l.estado==="aplicado"||l.estado==="parcial");
  if(!lote&&!ult){await dialogo("Deshacer","<p>No hay ninguna tanda aplicada que deshacer.</p>",[{t:"Cerrar",primario:true}]);return}
  if(!lote){const ok=await dialogo("Deshacer la última tanda","<p>Se devolverán a "+(ult.tipo==="limpieza"?"su carpeta y nombre anteriores":ult.tipo==="soltado"?"su carpeta de origen":"Descargas/Escritorio")+" los <b>"+ult.n+"</b> elemento(s) movidos el <b>"+esc(ult.fecha)+"</b>. Si algo cambió desde entonces, se deja donde está.</p>",[{t:"Cancelar",v:null},{t:"Deshacer",v:"ok",primario:true}]);if(ok!=="ok")return}
  const d=await api("/api/deshacer",{lote:lote||null});
  if(d.error){await dialogo("No se pudo deshacer","<p class='mal'>"+esc(d.error)+"</p>",[{t:"Cerrar",primario:true}]);return}
  const bad=d.resultados.filter(x=>x.estado!=="devuelto"); reaccion(d.devueltos?"guino":"molesto",1600);
  await dialogo("Deshacer",
    "<p class='ok' style='font-weight:600'>"+d.devueltos+" elemento(s) devuelto(s).</p>"+(bad.length?"<p class='mal'>"+bad.length+" no se pudieron devolver:</p><ul class='lista'>"+bad.map(x=>"<li><b>"+esc(x.nombre)+"</b><br>"+esc(x.detalle)+"</li>").join("")+"</ul>":""),
    [{t:"Cerrar",primario:true}]);
  await cargarEstado();
  if(contexto()==="limpieza")await cargarLimpieza(); else if(S.origenes.length)await escanear(S.origenes.length===2?"ambos":S.origenes[0]);
}

/* ---------- ajustes: «Ajustes y reglas» abre su pantalla en el centro (ver «Ajustes y reglas (fase 2)») ---------- */
$("#btnAjustes").onclick=()=>abrirFuncion("ajustes");
async function cargarEstado(){S.estado=await api("/api/estado")}
cargarEstado();

/* historial de tandas: todas las que Ranvi ha movido, y deshacer cualquiera (cada archivo se devuelve solo si sigue intacto) */
const TANDA_TIPO={organizar:"Descargas y Escritorio",soltado:"Soltados en el notch",limpieza:"Limpieza de Documentos"};
const TANDA_EST={aplicado:"Aplicada",parcial:"Deshecha en parte",deshecho:"Deshecha"};
async function historialTandas(){
  const h=await api("/api/lotes",{max:60}); if(h.error){aviso(h.error);return} const L=h.lotes||[]; let elegida=null;
  const html=L.length?"<p class='gris'>Cada vez que Ranvi mueve archivos queda una tanda. Puedes devolver cualquiera: lo que ya no esté donde lo dejó, o haya cambiado, se deja quieto.</p><ul class='lista'>"
    +L.map(x=>"<li><b>"+esc(x.fecha)+"</b> · "+esc(TANDA_TIPO[x.tipo]||x.tipo)+" · "+x.n+" elemento(s) · <span class='gris'>"+esc(TANDA_EST[x.estado]||x.estado)+"</span>"
      +((x.estado==="aplicado"||x.estado==="parcial")?" <button class='enlace' data-tanda='"+esc(x.id)+"'>Deshacer</button>":"")
      +(x.ejemplos&&x.ejemplos.length?"<br><span class='gris'>"+x.ejemplos.map(esc).join(", ")+(x.n>x.ejemplos.length?"…":"")+"</span>":"")+"</li>").join("")+"</ul>"
    :"<p class='gris'>Aún no hay tandas: se crean cuando aplicas una organización, sueltas archivos o aplicas una limpieza.</p>";
  $("#dlgC").onclick=e=>{const b=e.target.closest("[data-tanda]");if(!b)return;elegida=b.dataset.tanda;$("#dlgP button").click()};
  await dialogo("Historial de tandas",html,[{t:"Cerrar",v:null,primario:true}]); $("#dlgC").onclick=null;
  if(!elegida)return; const t=L.find(x=>x.id===elegida)||{};
  const ok=await dialogo("Deshacer esta tanda","<p>Se devolverán a su lugar anterior los elementos movidos el <b>"+esc(t.fecha||"")+"</b> ("+esc(TANDA_TIPO[t.tipo]||"")+"): <b>"+(t.pendientes==null?t.n:t.pendientes)+"</b> por devolver.</p>"
    +"<p class='gris'>Nada se sobrescribe: si algo ya no está o cambió, se queda donde está y te lo digo.</p>",[{t:"Cancelar",v:null},{t:"Deshacer",v:"ok",primario:true}]);
  if(ok==="ok")await deshacer(elegida);
}

/* Autonomía por regla: ofertas tras varios aciertos seguidos y reglas ya autorizadas */
async function cargarAutonomia(){
  const r=await api("/api/autonomia",{});if(r.error)return;
  const of=r.ofertas||[],au=r.autorizadas||[];
  $("#autoBloque").hidden=!of.length&&!au.length;
  $("#autoLista").innerHTML=of.map(o=>"<li data-regla='"+esc(o.regla)+"'><div class='t'>"+esc(o.regla)+"</div><div class='m'>Acertó "+esc(o.racha)+" veces seguidas hacia «"+esc(o.destino)+"». ¿Que lo organice sola?</div>"
      +"<div class='fx-acc'><button data-au='si'>Sí, organizar sola</button><button data-au='no'>No, gracias</button></div></li>").join("")
    +au.map(o=>"<li data-regla='"+esc(o.regla)+"'><div class='t'>"+esc(o.regla)+" · organiza sola</div><div class='m'>"+(o.vigente?"Hacia «"+esc(o.destino)+"». Cada tanda se puede deshacer.":"La regla cambió: vuelve a autorizarla (aún no organiza).")+"</div>"
      +"<div class='fx-acc'><button data-au='quitar'>Dejar de hacerlo sola</button></div></li>").join("");
}
$("#autoLista").addEventListener("click",async e=>{
  const b=e.target.closest("button[data-au]");if(!b)return;
  const r=await api("/api/autonomia/decidir",{regla:b.closest("li").dataset.regla,decision:b.dataset.au});
  if(r.error){aviso(r.error);return}
  aviso(b.dataset.au==="si"?"Listo: organizará sola esa regla.":b.dataset.au==="quitar"?"Ya no lo hará sola.":"De acuerdo, no se lo propondré.");
  cargarAutonomia()});
