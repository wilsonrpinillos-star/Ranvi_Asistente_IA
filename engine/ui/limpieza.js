"use strict";
/* ---------- limpieza de Documentos ---------- */
const LCAT={duplicados:["Duplicados exactos","i-identico"],versiones:["Versiones dispersas","i-version"],bandejas:["Bandejas olvidadas","i-baja"],nombres:["Nombres por ordenar","i-nuevo"],pesados:["Pesados sin uso","i-reciente"]};
const L={d:null,filtro:"todos",busca:"",cam:{},items:{},t:null,carpetas:false,esperando:false};
const accionable=i=>i.accion==="mover"||i.accion==="renombrar";
const lnorm=t=>String(t||"").normalize("NFD").replace(/[̀-ͯ]/g,"").toLowerCase();
const fechaCorta=iso=>{if(!iso)return"";const d=new Date(iso);return d.toLocaleDateString("es-CO",{day:"numeric",month:"short"})+", "+d.toLocaleTimeString("es-CO",{hour:"2-digit",minute:"2-digit"})};
const fechaDia=iso=>iso?new Date(iso).toLocaleDateString("es-CO",{day:"numeric",month:"short"}):"";
async function cargarLimpieza(){
  const d=await api("/api/limpieza",{carpetas:!L.carpetas});
  if(d.error){$("#limLado").innerHTML="<p class='fx-vacio'>"+esc(d.error)+"</p>";return}
  if(d.carpetas){L.carpetas=true;$("#carpetas").innerHTML=d.carpetas.map(c=>"<option value=\""+esc(c)+"\">").join("")}
  const cam={},items={};
  d.grupos.forEach(g=>g.items.forEach(i=>{items[i.id]=i;if(accionable(i))cam[i.id]=L.cam[i.id]||{marcado:i.marcado,destino:i.destino,nombre_final:i.nombre_final}}));
  L.cam=cam; L.items=items; L.d=d;
  if(L.esperando&&!d.en_curso){L.esperando=false;ranviBase("normal");
    if(d.fallo)aviso("El análisis falló: "+d.fallo);else{aviso("Análisis terminado: "+d.propuestas+" propuesta"+(d.propuestas===1?"":"s"));reaccion(d.propuestas?"sorpresa":"feliz",1400)}}
  pintarLimpiezaLado(); actualizarLimRecuadro(d);
  if(contexto()==="limpieza")mostrarZona();
  clearTimeout(L.t); if(d.en_curso)L.t=setTimeout(cargarLimpieza,1200);
}
function actualizarLimRecuadro(r){
  $("#vLim").textContent=r.propuestas||"";
  $("#dLim").textContent=r.en_curso?"analizando…":!r.fecha?"sin analizar":r.propuestas?(r.liberable?r.liberable_txt+" · ":"")+fechaDia(r.fecha):"todo en orden · "+fechaDia(r.fecha);
}
function pintarLimpiezaLado(){
  const d=L.d; let h="";
  if(d.en_curso){const p=d.progreso||{}, pct=p.total?Math.max(4,Math.round(100*p.hechos/p.total)):4;
    h+="<p class='fx-vacio'>Analizando… "+esc(p.fase||"")+(p.total?" ("+p.hechos+" de "+p.total+")":"")+"</p><div class='l-prog'><i style='width:"+pct+"%'></i></div>"}
  if(!d.fecha){if(!d.en_curso)h+="<p class='fx-vacio'>Aún no has analizado tu carpeta Documentos. El análisis solo mira: busca duplicados, versiones dispersas, bandejas olvidadas, archivos pesados sin uso y nombres por ordenar.</p>"}
  else{
    h+="<p class='fx-vacio'>Último análisis: "+esc(fechaCorta(d.fecha))+" · "+d.analizados+" archivos revisados.</p>";
    if(d.liberable)h+="<p class='fx-vacio'>Puedes liberar hasta <b>"+esc(d.liberable_txt)+"</b> (duplicados y archivos pesados sin uso).</p>";
    if(d.nube)h+="<p class='fx-vacio'>"+d.nube+" archivo(s) solo en la nube: no analizados (no se descargan).</p>";
    if(d.ignorados)h+="<p class='fx-vacio'>"+d.ignorados+" grupo(s) que pediste no volver a proponer · <button class='enlace' id='limReponer'>Volver a mostrarlos</button></p>";
  }
  h+="<div class='fx-acc' style='margin-bottom:8px'><button id='limAnalizar'"+(d.en_curso?" disabled":"")+">"+(d.fecha?"Volver a analizar":"Analizar Documentos")+"</button>"+(d.fecha?"<button id='limDeshacer'>Deshacer última tanda</button>":"")+"</div>";
  h+="<p class='fx-vacio'>Nada se borra: los duplicados se apartan en «_Duplicados_para_revisar» de su proceso y todo se puede deshacer. Ranvi analiza solo una vez por semana, con el cargador conectado.</p>";
  $("#limLado").innerHTML=h;
}
$("#limLado").addEventListener("click",async e=>{
  const c=e.target.closest("[data-lf]"); if(c){L.filtro=c.dataset.lf;pintarLimpiezaLado();if(!$("#limpia").hidden)renderLimpieza();return}
  if(e.target.id==="limAnalizar")analizarLimpieza();
  if(e.target.id==="limDeshacer")deshacerLimpieza();
  if(e.target.id==="limReponer"){await api("/api/limpieza/ignorar",{grupo:"*",quitar:true});cargarLimpieza()}
});
async function analizarLimpieza(){
  const d=await api("/api/limpieza/analizar",{}); if(d.error){aviso(d.error);return}
  aviso(d.iniciado?"Analizando Documentos… (solo lectura)":"El análisis ya está en curso"); ranviBase("pensando"); L.esperando=true; cargarLimpieza();
}
function limVisibles(){
  if(!L.d)return[]; const q=lnorm(L.busca);
  return L.d.grupos.filter(g=>(L.filtro==="todos"||g.categoria===L.filtro)&&(!q||lnorm(g.titulo).includes(q)||g.items.some(i=>lnorm(i.rel).includes(q))));
}
function renderLimpieza(){
  const d=L.d; if(!d)return;
  const n=c=>d.grupos.filter(g=>g.categoria===c).length;
  $("#limFiltros").innerHTML=[["todos","Todas",d.grupos.length]].concat(Object.keys(LCAT).map(k=>[k,LCAT[k][0],n(k)])).filter(x=>x[0]==="todos"||x[2]>0)
    .map(x=>"<button class='chip' data-lf='"+x[0]+"' aria-pressed='"+(L.filtro===x[0])+"'>"+esc(x[1])+"<span class='n'>"+x[2]+"</span></button>").join("");
  const marc=Object.values(L.cam).filter(c=>c.marcado).length;
  $("#limResumen").innerHTML="<span class='ficha'>"+d.propuestas+" propuesta"+(d.propuestas===1?"":"s")+"</span><span class='ficha'>"+marc+" marcada"+(marc===1?"":"s")+"</span>"
    +(d.liberable?"<span class='ficha'>Puedes liberar hasta "+esc(d.liberable_txt)+"</span>":"")+"<span class='ficha'>Análisis: "+esc(fechaCorta(d.fecha))+"</span>";
  const v=limVisibles();
  $("#limFilas").innerHTML=v.length?v.map(grupoL).join(""):"<div style='padding:28px;text-align:center;color:var(--suave)'>"+(d.grupos.length?"Ninguna propuesta coincide con este filtro.":"¡Todo en orden! No encontré nada que limpiar en Documentos.")+"</div>";
  const vis=v.flatMap(g=>g.items.filter(accionable)); $("#limTodos").checked=!!vis.length&&vis.every(i=>L.cam[i.id].marcado); $("#limTodos").disabled=!vis.length;
  $("#limNube").textContent=d.nube?d.nube+" archivo(s) están solo en la nube (iCloud u OneDrive) y no se analizaron para no descargarlos.":"";
  contadorL();
}
function grupoL(g){
  const c=LCAT[g.categoria]||["",""];
  return "<div class='l-grupo' data-g=\""+esc(g.id)+"\"><span class='insignia "+c[1]+"'>"+esc(c[0])+"</span><b>"+esc(g.titulo)+"</b><span class='gris'>"+esc(g.detalle)+"</span><span class='espacio'></span>"
   +(g.carpeta?"<button class='enlace' data-la='carpeta' data-r=\""+esc(g.carpeta)+"\">Abrir carpeta en Finder</button>":"")
   +"<button class='enlace' data-la='ignorar'>No volver a proponer</button></div>"+g.items.map(i=>filaL(g,i)).join("");
}
function filaL(g,i){
  const ac=accionable(i), c=ac?L.cam[i.id]:null, finder="<button class='enlace' data-la='finder'>Mostrar en Finder</button>";
  let prop, nom;
  if(i.accion==="conservar"){prop="<div class='l-fijo'>✓ Esta copia se queda donde está</div><div class='pie-campo'>"+finder+"</div>";nom="<div class='l-fijo'>"+esc(i.nombre)+"</div>"}
  else if(i.accion==="info"){prop="<div class='l-fijo'>Solo informativo: decides tú.</div><div class='pie-campo'>"+finder+"<button class='enlace' data-la='abrir'>Abrir</button></div>";nom="<div class='l-fijo'>"+esc(i.nombre)+"</div>"}
  else if(i.accion==="renombrar"){prop="<div class='l-fijo'>Cambiar el nombre, en la misma carpeta</div><div class='pie-campo'>"+finder+"</div>";
    nom="<input class='campo' data-la='nombre' value=\""+esc(c.nombre_final)+"\" aria-label='Nombre final' spellcheck='false'><div class='pie-campo'>"+(c.nombre_final!==i.nombre_final?"<button class='enlace' data-la='propuesto'>Volver al propuesto</button>":"")+"</div>"}
  else{prop="<input class='campo' list='carpetas' data-la='destino' value=\""+esc(c.destino)+"\" title=\""+esc(c.destino)+"\" aria-label='Carpeta de destino' spellcheck='false'><div class='pie-campo'>"+finder+"</div>";
    nom="<input class='campo' data-la='nombre' value=\""+esc(c.nombre_final)+"\" aria-label='Nombre final' spellcheck='false'>"}
  return "<div class='fila"+(ac&&!c.marcado?" apagada":"")+"' data-id=\""+esc(i.id)+"\" role='row'>"
   +"<div>"+(ac?"<input type='checkbox' data-la='marca' "+(c.marcado?"checked":"")+" aria-label='Aplicar la propuesta para "+esc(i.nombre)+"'>":"")+"</div>"
   +"<div class='arch'><div class='ico' aria-hidden='true'>"+ARCHIVO_ICO(i.nombre)+"</div><div style='min-width:0'><div class='nom'>"+esc(i.nombre)+"</div><div class='meta'>"+fmtB(i.tam)+" · "+esc(i.dir||"Documentos")+"</div><div class='motivo'>"+esc(i.motivo)+"</div></div></div>"
   +"<div>"+prop+"</div><div>"+nom+"</div></div>";
}
function contadorL(){
  const k=Object.values(L.cam).filter(c=>c.marcado).length; $("#contador").textContent=k?k+" seleccionada"+(k>1?"s":""):"Nada seleccionado";
  $("#btnAplicar").disabled=!k; $("#btnAplicar").textContent=k?"Aplicar ("+k+")…":"Aplicar…";
}
$("#limFiltros").onclick=e=>{const b=e.target.closest("[data-lf]");if(b){L.filtro=b.dataset.lf;renderLimpieza();pintarLimpiezaLado()}};
$("#limBuscar").oninput=e=>{L.busca=e.target.value;renderLimpieza()};
$("#limTodos").onchange=e=>{limVisibles().forEach(g=>g.items.filter(accionable).forEach(i=>L.cam[i.id].marcado=e.target.checked));renderLimpieza()};
$("#limFilas").addEventListener("change",e=>{
  const fl=e.target.closest(".fila"); if(!fl)return; const c=L.cam[fl.dataset.id], a=e.target.dataset.la; if(!c)return;
  if(a==="marca"){c.marcado=e.target.checked;fl.classList.toggle("apagada",!c.marcado);contadorL();renderLimpieza()}
  if(a==="destino"){c.destino=e.target.value.trim();c.marcado=true;renderLimpieza()}
  if(a==="nombre"){c.nombre_final=e.target.value.trim();c.marcado=true;renderLimpieza()}
});
$("#limFilas").addEventListener("click",async e=>{
  const b=e.target.closest("button[data-la]"); if(!b)return; const a=b.dataset.la;
  if(a==="ignorar"){await api("/api/limpieza/ignorar",{grupo:b.closest(".l-grupo").dataset.g});aviso("No se volverá a proponer");cargarLimpieza();return}
  if(a==="carpeta"){api("/api/mostrar",{ruta:b.dataset.r});return}
  const i=L.items[b.closest(".fila").dataset.id]; if(!i)return;
  if(a==="finder")api("/api/mostrar",{ruta:i.rel});
  if(a==="abrir")api("/api/abrir",{ruta:i.rel});
  if(a==="propuesto"){L.cam[i.id].nombre_final=i.nombre_final;renderLimpieza()}
});
function limRecomendado(){Object.keys(L.cam).forEach(id=>L.cam[id].marcado=!!L.items[id].marcado);renderLimpieza()}
async function aplicarLimpieza(){
  const sel=[]; L.d.grupos.forEach(g=>g.items.forEach(i=>{if(accionable(i)&&L.cam[i.id].marcado)sel.push([i,L.cam[i.id]])}));
  if(!sel.length)return;
  const ap=sel.filter(([i,c])=>/_Duplicados_para_revisar$/.test(c.destino)).length, ren=sel.filter(([i])=>i.accion==="renombrar").length;
  const lis=sel.slice(0,60).map(([i,c])=>"<li><b>"+esc(i.rel)+"</b>"+(i.accion==="renombrar"?"<br><span class='gris'>nuevo nombre:</span> <span class='ok'>"+esc(c.nombre_final)+"</span>":"<br><span class='gris'>a Documentos/"+esc(c.destino)+(c.nombre_final!==i.nombre?"/"+esc(c.nombre_final):"")+"</span>")+"</li>").join("");
  const r=await dialogo("Aplicar "+sel.length+" propuesta"+(sel.length>1?"s":"")+" de limpieza",
    "<p style='margin:0 0 6px'>"+(ap?ap+" duplicado(s) se apartarán para que los revises. ":"")+(ren?ren+" archivo(s) cambiarán de nombre. ":"")+"Nada se borra ni se sobrescribe, y podrás deshacerlo.</p><ul class='lista'>"+lis+"</ul>"+(sel.length>60?"<p class='gris'>…y "+(sel.length-60)+" más.</p>":""),
    [{t:"Cancelar",v:null},{t:"Aplicar ahora",v:"ok",primario:true}]);
  if(r!=="ok")return;
  $("#btnAplicar").disabled=true;
  const d=await api("/api/limpieza/aplicar",{items:sel.map(([i,c])=>({id:i.id,destino:c.destino,nombre_final:c.nombre_final}))});
  if(d.error){reaccion("molesto",2000);await dialogo("No se pudo aplicar","<p class='mal'>"+esc(d.error)+"</p>",[{t:"Cerrar",primario:true}]);contadorL();return}
  const mov=d.resultados.filter(x=>x.estado==="movido"), otros=d.resultados.filter(x=>x.estado!=="movido");
  reaccion(mov.length?"orgulloso":"molesto",2600);
  const h="<p class='ok' style='font-weight:600'>"+mov.length+" propuesta(s) aplicada(s).</p>"+(otros.length?"<p class='mal'>"+otros.length+" no se aplicaron (todo lo demás quedó intacto):</p>":"")
    +"<ul class='lista'>"+otros.map(x=>"<li><b>"+esc(x.rel||x.nombre)+"</b><br><span class='mal'>"+esc(x.detalle)+"</span></li>").join("")+mov.slice(0,40).map(x=>"<li>✓ "+esc(x.nombre)+"<br><span class='gris'>→ "+esc(x.destino)+"</span></li>").join("")+"</ul>";
  const acc=await dialogo("Listo",h,[{t:"Cerrar",v:null},{t:"Mostrar en Finder",v:"finder"},{t:"Deshacer esta tanda",v:"deshacer"}].filter(b=>mov.length||b.v===null));
  if(acc==="finder"&&mov.length)await api("/api/mostrar",{ruta:mov[0].destino});
  if(acc==="deshacer")await deshacer(d.lote);
  await cargarLimpieza();
}
async function deshacerLimpieza(){
  const e=await api("/api/lotes",{}); const ult=(e.lotes||[]).find(l=>l.tipo==="limpieza"&&(l.estado==="aplicado"||l.estado==="parcial"));
  if(!ult){await dialogo("Deshacer","<p>No hay ninguna tanda de limpieza que deshacer.</p>",[{t:"Cerrar",primario:true}]);return}
  const ok=await dialogo("Deshacer la última tanda de limpieza","<p>Los <b>"+ult.n+"</b> archivo(s) movidos o renombrados el <b>"+esc(ult.fecha)+"</b> vuelven a su carpeta y a su nombre anteriores. Si algo cambió desde entonces, se deja donde está.</p>",[{t:"Cancelar",v:null},{t:"Deshacer",v:"ok",primario:true}]);
  if(ok==="ok")await deshacer(ult.id);
}
