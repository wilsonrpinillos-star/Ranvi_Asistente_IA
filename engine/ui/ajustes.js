"use strict";
/* ---------- Ajustes y reglas (fase 2): pantalla central por secciones ----------
   El esquema viene del motor (/api/config): cada ajuste trae tipo, rango, valor y recomendado. Los cambios quedan
   pendientes (aunque cambies de sección o de función) hasta «Guardar cambios»; el motor valida y guarda copia. */
const AJ={d:null,sec:"general",cambios:{},errores:{}};
/* Engranaje de cada función (fase 4): abre Ajustes en su sección */
const AJ_DE={inicio:"agenda",organizar:"organizar",soltar:"organizar",plazos:"general",agenda:"agenda",resumen:"agenda",
  correos:"correo",esperando:"esperando",notas:"tareas",equipo:"tareas",limpieza:"limpieza",buscar:"seguridad"};
function abrirAjustes(sec){AJ.sec=sec;abrirFuncion("ajustes");$("main").scrollTop=0}
const AJ_DIAS=["lunes","martes","miercoles","jueves","viernes","sabado","domingo"],AJ_DC=["L","M","X","J","V","S","D"],
  AJ_DN=["Lunes","Martes","Miércoles","Jueves","Viernes","Sábado","Domingo"];
const AJ_OPC={apartar:"Apartarlos en «_Duplicados_para_revisar»",avisar:"Solo avisar y dejarlos donde están",CO:"Colombia",US:"Estados Unidos",MX:"México",ES:"España",ninguno:"Sin festivos (solo fines de semana)"};
const ajIgual=(x,y)=>JSON.stringify(x)===JSON.stringify(y);
function ajTodos(){return AJ.d?AJ.d.secciones.flatMap(s=>s.ajustes.map(a=>Object.assign({sec:s.id},a))):[]}
function ajDe(k){return ajTodos().find(a=>a.clave===k)}
function ajValor(a){return a.clave in AJ.cambios?AJ.cambios[a.clave]:a.valor}
function ajTexto(a,v){
  if(a.tipo==="bool")return v?"activado":"desactivado";
  if(a.tipo==="dias")return v.map(d=>AJ_DN[AJ_DIAS.indexOf(d)]||d).join(", ");
  if(a.tipo==="opcion")return AJ_OPC[v]||(AJ_DN[AJ_DIAS.indexOf(v)]||v);
  if(Array.isArray(v))return v.length?v.join(", "):"(vacío)";
  return String(v);
}
async function cargarAjustes(){
  const [d]=await Promise.all([api("/api/config",{}),cargarEstado()]);
  if(d.error){aviso(d.error);return}
  AJ.d=d; if(AJ.sec!=="personalizar"&&!d.secciones.some(s=>s.id===AJ.sec))AJ.sec=d.secciones[0].id; pintarAjustes();
}
function ajPoner(k,v){const a=ajDe(k);if(!a)return;
  if(ajIgual(v,a.valor))delete AJ.cambios[k];else AJ.cambios[k]=v;
  delete AJ.errores[k]; pintarAjustes();
}
function ajControl(a){
  const v=ajValor(a),k=esc(a.clave),id="aj_"+a.clave.replace(/\W/g,"_");
  if(a.tipo==="bool")return"<label class='aj-sw'><input type='checkbox' id='"+id+"' data-k='"+k+"' data-t='bool'"+(v?" checked":"")+"><span>"+(v?"Activado":"Desactivado")+"</span></label>";
  if(a.tipo==="entero"||a.tipo==="decimal")return"<input class='campo' id='"+id+"' type='number' data-k='"+k+"' data-t='num' value='"+esc(v)+"'"+(a.min!=null?" min='"+a.min+"'":"")+(a.max!=null?" max='"+a.max+"'":"")+" step='"+(a.tipo==="decimal"?"0.5":"1")+"'>";
  if(a.tipo==="hora")return"<input class='campo' id='"+id+"' type='time' data-k='"+k+"' data-t='txt' value='"+esc(v)+"'>";
  if(a.tipo==="texto"||a.tipo==="libre")return"<input class='campo' id='"+id+"' type='text' data-k='"+k+"' data-t='txt' value='"+esc(v)+"' spellcheck='false'>";
  if(a.tipo==="opcion")return"<select class='campo' id='"+id+"' data-k='"+k+"' data-t='txt'>"+a.opciones.map(o=>"<option value='"+esc(o)+"'"+(o===v?" selected":"")+">"+esc(AJ_OPC[o]||AJ_DN[AJ_DIAS.indexOf(o)]||o)+"</option>").join("")+"</select>";
  if(a.tipo==="dias")return"<div class='aj-dias' role='group' aria-label='"+esc(a.etiqueta)+"'>"+AJ_DIAS.map((d,i)=>"<button type='button' class='chip' data-k='"+k+"' data-dia='"+d+"' aria-pressed='"+(v.includes(d)?"true":"false")+"' title='"+AJ_DN[i]+"'>"+AJ_DC[i]+"</button>").join("")+"</div>";
  // listas y fechas: fichas con «×» y un campo para añadir
  const fichas="<div class='aj-fichas'>"+(v.length?v.map((x,i)=>"<span class='ficha'>"+esc(x)+"<button type='button' data-k='"+k+"' data-quitar='"+i+"' aria-label='Quitar "+esc(x)+"'>×</button></span>").join(""):"<span class='gris' style='font-size:12px'>Vacío</span>")+"</div>";
  const add=a.tipo==="fechas"
    ?"<div class='aj-add'><input class='campo' type='date' id='"+id+"_a' aria-label='Desde'><input class='campo' type='date' id='"+id+"_b' aria-label='Hasta (opcional)'><button type='button' class='btn' data-k='"+k+"' data-anadir='fechas'>Añadir</button></div>"
    :"<div class='aj-add'><input class='campo' type='text' id='"+id+"_n' data-k='"+k+"' data-nuevo='1' placeholder='Añadir…' spellcheck='false' aria-label='Añadir a "+esc(a.etiqueta)+"'><button type='button' class='btn' data-k='"+k+"' data-anadir='lista'>Añadir</button></div>";
  return fichas+add;
}
function pintarAjustes(){
  if(!AJ.d)return;
  const todos=ajTodos(), pend=Object.keys(AJ.cambios), sec=AJ.d.secciones.find(s=>s.id===AJ.sec);
  const marcaSec=id=>Object.keys(AJ.errores).some(k=>(todos.find(a=>a.clave===k)||{}).sec===id)?"<span class='pt mal' aria-label='con errores'></span>"
    :pend.some(k=>(todos.find(a=>a.clave===k)||{}).sec===id)?"<span class='pt' aria-label='con cambios sin guardar'></span>":"";
  $("#ajNav").innerHTML=AJ.d.secciones.map(s=>"<button type='button' data-sec='"+s.id+"' aria-current='"+(s.id===AJ.sec)+"'><span>"+esc(s.titulo)+"</span>"+marcaSec(s.id)+"</button>").join("")
    +"<button type='button' data-sec='personalizar' aria-current='"+(AJ.sec==="personalizar")+"'><span>Personalizar a Ranvi</span></button>";
  $("#ajAlerta").hidden=!AJ.d.error_reglas; $("#ajAlerta").textContent=AJ.d.error_reglas||"";
  $("#ajPend").hidden=!pend.length; $("#ajPendT").textContent=pend.length+" cambio"+(pend.length>1?"s":"")+" sin guardar";
  $("#btnAjustes").classList.toggle("pend",pend.length>0);
  if(AJ.sec==="personalizar"){pintarPersonalizar();pintarInfo();return}
  $("#ajTitulo").textContent=sec.titulo; $("#ajDesc").textContent=sec.descripcion;
  $("#ajCampos").innerHTML=sec.ajustes.map(a=>{
    const v=ajValor(a), cambiado=a.clave in AJ.cambios, err=AJ.errores[a.clave], id="aj_"+a.clave.replace(/\W/g,"_");
    const rec=!a.confirmar&&!ajIgual(v,a.defecto)?"<div class='rec'>Recomendado: "+esc(ajTexto(a,a.defecto))+" · <button type='button' class='enlace' data-k='"+esc(a.clave)+"' data-rec='1'>Usar el recomendado</button></div>":"";
    return"<div class='aj-campo"+(cambiado?" cambiado":"")+(err?" con-error":"")+(a.confirmar?" aj-seg":"")+"'><div><label class='et' for='"+id+"'>"+esc(a.etiqueta)+"</label>"
      +(a.ayuda?"<div class='ay'>"+esc(a.ayuda)+"</div>":"")+rec+(err?"<div class='err' role='alert'>"+esc(err)+"</div>":"")+"</div><div class='aj-ctrl'>"+ajControl(a)+"</div></div>";
  }).join("");
  pintarExtraAjustes(sec.id);
  pintarInfo();
}
/* ---------- Ajustes → Personalizar a Ranvi ----------
   Elige qué cara usa Ranvi en la ventana y en el notch. Se aplica al momento y se guarda en el motor (ui.json); no pasa por
   «Guardar cambios» porque no es una regla. */
const PZ_CARAS=[
  {id:"clasico",nombre:"Ranvi",texto:"El de siempre: la cara de la marca Ranvi Lab, con barba y pelo gris punteado."},
  {id:"lab",nombre:"Ranvi Lab",texto:"Una versión más joven: cabello negro, gafas redondas y una sonrisa tranquila. Sin barba."}];
const PZ_GESTOS=[["normal","Tranquilo"],["feliz","Contento"],["sorpresa","Sorpresa"],["amor","Cariño"],["guino","Guiño"],["durmiendo","Descanso"],
  ["pensando","Pensando"],["mareado","Mareado"],["orgulloso","Orgulloso"],["molesto","Molesto"]];
function pintarPersonalizar(){
  $("#ajTitulo").textContent="Personalizar a Ranvi";
  $("#ajDesc").textContent="Elige la cara de Ranvi. Cambia en esta ventana y en el notch, y conserva todos sus gestos y reacciones.";
  $("#ajCampos").innerHTML="<div class='pz'>"+PZ_CARAS.map(c=>{
    const uso=VISUAL.actual===c.id;
    return"<article class='pz-carta"+(uso?" en-uso":"")+"' aria-label='"+esc(c.nombre)+"'>"
      +"<div class='pz-cara' aria-hidden='true'>"+ranviDe(c.id,uso?R.base:"feliz")+"</div>"
      +"<h3>"+esc(c.nombre)+(uso?" <span class='pz-uso'>En uso</span>":"")+"</h3><p class='gris'>"+esc(c.texto)+"</p>"
      +"<div class='pz-gestos' aria-label='Gestos de "+esc(c.nombre)+"'>"+PZ_GESTOS.map(g=>"<figure><span class='pz-mini' aria-hidden='true'>"+ranviDe(c.id,g[0])+"</span><figcaption>"+g[1]+"</figcaption></figure>").join("")+"</div>"
      +"<button type='button' class='btn"+(uso?"":" primario")+"' data-pz='"+c.id+"'"+(uso?" disabled aria-disabled='true'":"")+">"+(uso?"Es el que usas ahora":"Usar a "+esc(c.nombre))+"</button></article>"}).join("")+"</div>";
  $("#ajExtra").innerHTML="<div class='aj-nota'><b>Solo cambia la cara.</b> Las funciones, los avisos y los datos de Ranvi siguen igual, y puedes volver a cambiar cuando quieras. El icono de la aplicación no cambia.</div>";
}
async function elegirCara(id){
  if(VISUAL.actual===id)return;
  ranviVisual(id);
  try{window.webkit.messageHandlers.ranvi.postMessage({accion:"personaje",valor:id})}catch(e){}
  const r=await api("/api/ui/guardar",{personaje:id}); if(r&&r.error){aviso(r.error);return}
  const nom=(PZ_CARAS.find(c=>c.id===id)||{}).nombre||"Ranvi";
  aviso("Listo: ahora es "+nom); reaccion("feliz",1800,null,id==="lab"?"¡Hola de nuevo! Soy Ranvi Lab.":"¡Hola otra vez! Soy Ranvi.");
  pintarAjustes();
}
document.addEventListener("click",e=>{const b=e.target.closest("[data-pz]");if(b&&!b.disabled)elegirCara(b.dataset.pz)});
function pintarExtraAjustes(id){
  const x=$("#ajExtra");
  if(id==="organizar"){pintarExtraOrganizar(x);return}
  if(id==="seguridad"){x.innerHTML="<div class='aj-nota'><b>Con cuidado.</b> Estas listas protegen tus carpetas. Al guardar un cambio aquí, Ranvi te pide confirmarlo; siempre queda copia en el historial.</div>";return}
  if(id==="general"){x.innerHTML="<div class='aj-nota'>Los festivos de Colombia ya cuentan como no hábiles. Los días que añadas aquí también los salta Plazos al contar días hábiles, y Ranvi no avisa esos días.</div>";return}
  x.innerHTML="";
}
function pintarInfoAjustes(box){
  const n=Object.keys(AJ.cambios).length, sec=AJ.d&&AJ.d.secciones.find(s=>s.id===AJ.sec);
  box.style.setProperty("--c","#8E939C");
  box.innerHTML="<h3>Ajustes y reglas</h3><p>"+esc(CTX.ajustes.sub)+"</p>"+(sec?"<p><b style='color:var(--texto)'>"+esc(sec.titulo)+":</b> "+esc(sec.descripcion)+"</p>":"")
    +"<div class='fx-cifra'><span class='et'>Estado</span>"+(n?"<b>"+n+"</b><span>cambio"+(n>1?"s":"")+" sin guardar</span>":"<span>todo guardado</span>")+"</div>";
  box.hidden=false;
}
function ajAnadir(k,tipo){
  const a=ajDe(k), id="aj_"+k.replace(/\W/g,"_"); if(!a)return;
  let nuevo;
  if(tipo==="fechas"){const d1=$("#"+id+"_a").value,d2=$("#"+id+"_b").value; if(!d1){aviso("Elige la fecha (o la fecha de inicio)");return}
    nuevo=d2&&d2!==d1?d1+" a "+d2:d1}
  else{nuevo=$("#"+id+"_n").value.trim(); if(!nuevo)return}
  const v=ajValor(a).slice(); if(v.includes(nuevo)){aviso("Ya está en la lista");return}
  v.push(nuevo); ajPoner(k,v); const n=$("#"+id+"_n"); if(n)n.focus();
}
$("#ajNav").onclick=e=>{const b=e.target.closest("[data-sec]");if(!b)return;AJ.sec=b.dataset.sec;pintarAjustes();$("main").scrollTop=0};
$("#ajCampos").addEventListener("change",e=>{const t=e.target;if(!t.dataset.k||t.dataset.nuevo)return;
  if(t.dataset.t==="bool")ajPoner(t.dataset.k,t.checked);
  else if(t.dataset.t==="num"){const a=ajDe(t.dataset.k),x=t.value.trim();ajPoner(t.dataset.k,x===""?x:(a.tipo==="entero"&&/^-?\d+$/.test(x)?parseInt(x,10):/^-?\d+([.,]\d+)?$/.test(x)?parseFloat(x.replace(",",".")):x))}
  else if(t.dataset.t==="txt")ajPoner(t.dataset.k,t.value)});
$("#ajCampos").addEventListener("keydown",e=>{if(e.key==="Enter"&&e.target.dataset.nuevo){e.preventDefault();ajAnadir(e.target.dataset.k,"lista")}});
$("#ajCampos").onclick=e=>{const t=e.target.closest("button");if(!t||!t.dataset.k)return;const k=t.dataset.k,a=ajDe(k);
  if(t.dataset.dia){const v=ajValor(a).slice(),d=t.dataset.dia,i=v.indexOf(d);if(i>=0)v.splice(i,1);else v.push(d);ajPoner(k,AJ_DIAS.filter(x=>v.includes(x)));return}
  if(t.dataset.quitar!==undefined){const v=ajValor(a).slice();v.splice(+t.dataset.quitar,1);ajPoner(k,v);return}
  if(t.dataset.anadir){ajAnadir(k,t.dataset.anadir);return}
  if(t.dataset.rec){ajPoner(k,JSON.parse(JSON.stringify(a.defecto)));return}};
$("#ajGuardar2").onclick=()=>guardarAjustes(false);
$("#ajDescartar").onclick=async()=>{const n=Object.keys(AJ.cambios).length;
  const ok=await dialogo("Descartar cambios","<p>Se descartan "+n+" cambio"+(n>1?"s":"")+" sin guardar. Los ajustes guardados no cambian.</p>",[{t:"Cancelar",v:null},{t:"Descartar",v:"ok",primario:true}]);
  if(ok){AJ.cambios={};AJ.errores={};pintarAjustes()}};
async function guardarAjustes(confirmado){
  if(!Object.keys(AJ.cambios).length){aviso("No hay cambios por guardar");return}
  const r=await api("/api/config/cambiar",{cambios:AJ.cambios,confirmado:!!confirmado});
  if(r.confirmar){
    const lista=r.confirmar.map(k=>{const a=ajDe(k);return"<li><b>"+esc(a?a.etiqueta:k)+"</b><br><span class='gris'>"+esc(a?ajTexto(a,AJ.cambios[k]):"")+"</span></li>"}).join("");
    const ok=await dialogo("Confirmar cambios de seguridad","<p>"+esc(r.mensaje)+"</p><ul class='lista'>"+lista+"</ul><p class='gris'>Queda copia en el historial: puedes volver atrás.</p>",
      [{t:"Cancelar",v:null},{t:"Confirmar y guardar",v:"ok",primario:true}]);
    if(ok)await guardarAjustes(true); return}
  if(r.errores){AJ.errores=r.errores;const k=Object.keys(r.errores)[0],a=ajDe(k);if(a)AJ.sec=a.sec;pintarAjustes();
    reaccion("molesto",1400);aviso("Revisa los valores marcados en rojo");return}
  if(r.error){aviso(r.error);return}
  AJ.cambios={};AJ.errores={};
  aviso(r.cambiados.length?"Ajustes guardados ("+r.cambiados.length+")":"No había nada distinto que guardar"); reaccion("guino",1100,null,"Guardado.");
  await cargarAjustes();
}
const ajMotivo=m=>{if(!m)return"un cambio";
  if(/^Antes de volver a /.test(m))return"volver a una versión anterior";
  if(/^Reglas: /.test(m))return"regla: "+m.slice(8);
  const r=/^Valores recomendados de (\w+)/.exec(m); if(r){const s=AJ.d&&AJ.d.secciones.find(x=>x.id===r[1]);return"usar lo recomendado en «"+(s?s.titulo:r[1])+"»"}
  const apr=/^Aprendido de /.test(m), t=m.replace(/^(Ajustes|Aprendido de \S+): /,"");
  return (apr?"aprendido: ":"")+t.split(/,\s*/).map(k=>{const a=ajDe(k.trim());return a?a.etiqueta:k}).join(" · ")};
const ajFecha=f=>{const d=new Date(f);return isNaN(d)?f:d.toLocaleString("es-CO",{weekday:"short",day:"numeric",month:"short",year:"numeric",hour:"2-digit",minute:"2-digit"})};
async function historialAjustes(){
  const h=await api("/api/config/historial",{}); if(h.error){aviso(h.error);return} const c=h.copias||[]; let elegida=null;
  const html=c.length?"<p class='gris'>Cada vez que se guardan los ajustes queda una copia de cómo estaban justo antes. Volver a una versión también guarda la actual, así que puedes deshacerlo.</p><ul class='lista'>"
    +c.slice(0,30).map(x=>"<li><b>"+esc(ajFecha(x.fecha))+"</b> <button class='enlace' data-copia='"+esc(x.id)+"'>Volver a esta versión</button><br><span class='gris'>Antes de: "+esc(ajMotivo(x.motivo))+"</span></li>").join("")+"</ul>"
    :"<p class='gris'>Aún no hay copias: se crean al guardar un cambio.</p>";
  $("#dlgC").onclick=e=>{const b=e.target.closest("[data-copia]");if(!b)return;elegida=b.dataset.copia;$("#dlgP button").click()};
  await dialogo("Historial de cambios",html,[{t:"Cerrar",v:null,primario:true}]); $("#dlgC").onclick=null;
  if(!elegida)return;
  const ok=await dialogo("Volver a una versión anterior","<p>Los ajustes y las reglas vuelven a como estaban el <b>"+esc(ajFecha((c.find(x=>x.id===elegida)||{}).fecha))+"</b>. La versión actual queda guardada en el historial.</p>"
    +(Object.keys(AJ.cambios).length?"<p class='gris'>Los cambios sin guardar se descartan.</p>":""),[{t:"Cancelar",v:null},{t:"Volver a esa versión",v:"ok",primario:true}]);
  if(!ok)return; const r=await api("/api/config/volver",{copia:elegida}); if(r.error){aviso(r.error);return}
  AJ.cambios={};AJ.errores={}; aviso("Listo: volviste a esa versión"); await cargarAjustes();
}
async function recomendadosAjustes(){
  const sec=AJ.d&&AJ.d.secciones.find(s=>s.id===AJ.sec); if(!sec)return;
  if(sec.id==="seguridad"){aviso("La sección Seguridad no tiene valores recomendados: se cambia a mano");return}
  const dist=sec.ajustes.filter(a=>!ajIgual(a.valor,a.defecto));
  if(!dist.length){aviso("«"+sec.titulo+"» ya usa los valores recomendados");return}
  const ok=await dialogo("Volver a lo recomendado","<p>En <b>"+esc(sec.titulo)+"</b>, estos ajustes vuelven a su valor recomendado:</p><ul class='lista'>"
    +dist.map(a=>"<li>"+esc(a.etiqueta)+"<br><span class='gris'>"+esc(ajTexto(a,a.valor))+" → "+esc(ajTexto(a,a.defecto))+"</span></li>").join("")+"</ul><p class='gris'>Queda copia en el historial.</p>",
    [{t:"Cancelar",v:null},{t:"Usar lo recomendado",v:"ok",primario:true}]);
  if(!ok)return; const r=await api("/api/config/recomendados",{seccion:sec.id}); if(r.error){aviso(r.error);return}
  sec.ajustes.forEach(a=>{delete AJ.cambios[a.clave];delete AJ.errores[a.clave]}); aviso("Listo: «"+sec.titulo+"» usa los valores recomendados"); await cargarAjustes();
}

/* ---------- Ajustes → Organizar: editor de reglas (fase 3) ----------
   Cada acción sobre una regla se guarda al momento en reglas.json (con copia en el historial) y Ranvi la aplica sin
   reiniciar. Las reglas base no se borran: se desactivan. Gana la primera regla activa que coincide. */
const RG={d:null,q:"",filtro:"todas",edit:undefined,avanzado:false};
const rgNorm=s=>String(s||"").normalize("NFD").replace(/[̀-ͯ]/g,"").toLowerCase();
async function cargarReglas(){const d=await api("/api/reglas/lista",{}); if(d.error){aviso(d.error);return} RG.d=d;
  $("#rgCarpetas").innerHTML=(d.carpetas||[]).map(c=>"<option value=\""+esc(c)+"\">").join(""); pintarReglas()}
function pintarExtraOrganizar(x){
  if(!$("#ajReglas")){
    x.innerHTML="<section id='ajReglas' class='rg' aria-label='Reglas de Organizar'>"
      +"<div class='rg-cab'><div><h3>Reglas de Organizar</h3><p class='gris' id='rgRes'>Cargando…</p></div><button class='btn primario' id='rgNueva'>Nueva regla</button></div>"
      +"<p class='gris rg-ayuda'>Ranvi lee el nombre de cada archivo y usa la <b>primera regla activa</b> que coincide (sin importar tildes, mayúsculas, guiones ni «_»). Cada cambio aquí se guarda al momento y queda copia en el historial. Las reglas base no se borran: se desactivan.</p>"
      +"<div id='rgComp'></div><div id='rgEd'></div>"
      +"<div class='rg-prueba'><label for='rgArchivo'><b>Probar con un archivo</b></label><div class='aj-add'><input class='campo' id='rgArchivo' placeholder='Ej.: Informe_PROG_2026.docx' spellcheck='false'><button class='btn' id='rgProbar'>Probar</button></div><div id='rgPruebaR' aria-live='polite'></div></div>"
      +"<div class='rg-filtros'><input class='campo' id='rgBuscar' type='search' placeholder='Buscar por nombre, palabra o carpeta' aria-label='Buscar reglas'>"
      +"<div class='rg-chips' role='group' aria-label='Mostrar'>"+[["todas","Todas"],["sin_carpeta","Carpeta nueva"],["inactivas","Desactivadas"],["tuyas","Tuyas"]].map(f=>"<button class='chip' data-rgf='"+f[0]+"' aria-pressed='false'>"+f[1]+"</button>").join("")+"</div></div>"
      +"<ol class='rg-lista' id='rgLista'></ol>"
      +"<div class='aj-nota' id='rgOrig'></div>"
      +"<datalist id='rgCarpetas'></datalist></section>";
    cargarReglas();
  }
  pintarReglas();
}
function rgFila(r,i,n){
  const pal=r.palabras?r.palabras.map(p=>"<span class='ficha'>"+esc(p)+"</span>").join(""):"<code class='rg-pat' title='Patrón avanzado'>"+esc(r.patron)+"</code>";
  let marca="";
  if(r.error_destino)marca="<div class='rg-alerta mal'>Destino no permitido: "+esc(r.error_destino)+". Esta regla no organiza nada hasta que elijas otra carpeta.</div>";
  else if(!r.existe)marca="<div class='rg-alerta'>La carpeta aún no existe: se creará la primera vez que se use."+(r.parecida?" ¿Querías decir «"+esc(r.parecida)+"»? <button class='enlace' data-rg-usar='"+esc(r.parecida)+"'>Usar esa carpeta</button>":"")+"</div>";
  if(r.error_patron)marca+="<div class='rg-alerta mal'>El patrón tiene un error y se ignora: "+esc(r.error_patron)+"</div>";
  return"<li class='rg-fila"+(r.activa?"":" apagada")+"' data-rg='"+esc(r.nombre)+"'>"
    +"<span class='rg-num' aria-hidden='true'>"+(i+1)+"</span>"
    +"<label class='aj-sw' title='"+(r.activa?"Activa":"Desactivada")+"'><input type='checkbox' data-rg-act"+(r.activa?" checked":"")+" aria-label='Regla activa: "+esc(r.nombre)+"'></label>"
    +"<div class='rg-txt'><div class='rg-nom'>"+esc(r.nombre)+(r.origen==="usuario"?" <span class='rg-et'>Tuya</span>":"")+(r.activa?"":" <span class='rg-et'>Desactivada</span>")+"</div>"
    +"<div class='rg-pal'>"+pal+"</div><div class='rg-dest'>→ "+esc(r.carpeta||r.destino)+"</div>"+rgUso(r.nombre)+marca+"</div>"
    +"<div class='rg-acc'><button class='btn suave' data-rg-sube"+(i===0?" disabled":"")+" aria-label='Subir (gana antes)'>↑</button><button class='btn suave' data-rg-baja"+(i===n-1?" disabled":"")+" aria-label='Bajar'>↓</button>"
    +"<button class='btn' data-rg-editar>Editar</button>"+(r.origen==="usuario"?"<button class='btn suave' data-rg-quitar>Quitar</button>":"")+"</div></li>";
}
const rgDia=f=>{const d=new Date(f+"T12:00:00");return isNaN(d)?f:d.toLocaleDateString("es-CO",{day:"numeric",month:"short",year:"numeric"})};
function rgUso(n){const c=RG.d&&RG.d.comprobacion; if(!c||!c.uso_desde)return""; const u=c.uso[n];
  return"<div class='rg-uso'>"+(u?"Usada "+u.n+" "+(u.n>1?"veces":"vez")+" · la última el "+esc(rgDia(u.ultima)):"Sin uso desde el "+esc(rgDia(c.uso_desde)))+"</div>"}
function pintarComprobacion(){
  const c=RG.d.comprobacion, box=$("#rgComp"); if(!c||!box)return;
  const av=c.avisos, imp=av.filter(a=>a.nivel!=="info"), info=av.filter(a=>a.nivel==="info");
  const item=a=>"<li class='rg-av "+a.nivel+"'><span class='rg-nv'>"+({alto:"Revisar",medio:"Conflicto",info:"Sugerencia"}[a.nivel])+"</span><div><b>«"+esc(a.regla)+"»</b> "+esc(a.texto)
    +"<div class='rg-av-acc'><button class='enlace' data-rg-comp='ver' data-regla=\""+esc(a.regla)+"\">Ver</button><button class='enlace' data-rg-comp='editar' data-regla=\""+esc(a.regla)+"\">Editar</button>"
    +(a.tipo==="sin_uso"||a.tipo==="tapada"?"<button class='enlace' data-rg-comp='desactivar' data-regla=\""+esc(a.regla)+"\">Desactivar</button>":"")
    +(a.tipo==="sin_carpeta"&&a.carpeta?"<button class='enlace' data-rg-comp='usar' data-regla=\""+esc(a.regla)+"\" data-carpeta=\""+esc(a.carpeta)+"\">Usar «"+esc(a.carpeta)+"»</button>":"")
    +(a.otra?"<button class='enlace' data-rg-comp='ver' data-regla=\""+esc(a.otra)+"\">Ver «"+esc(a.otra)+"»</button>":"")+"</div></div></li>";
  box.innerHTML="<div class='rg-comp'><div class='rg-comp-cab'><b>Comprobación de reglas</b> <span class='gris'>"
    +(av.length?(imp.length?imp.length+" por revisar":"nada urgente")+(info.length?" · "+info.length+" sugerencia"+(info.length>1?"s":""):""):"✓ sin conflictos")+"</span></div>"
    +(imp.length?"<ul class='rg-avs'>"+imp.map(item).join("")+"</ul>":"")
    +(info.length?"<details"+(imp.length?"":" open")+"><summary>Sugerencias</summary><ul class='rg-avs'>"+info.map(item).join("")+"</ul></details>":"")
    +"<p class='gris' style='font-size:12px;margin:6px 0 0'>"+(c.uso_desde?"El uso se cuenta con lo que organizaste con Ranvi desde el "+esc(rgDia(c.uso_desde))+".":"Aún no hay nada organizado con Ranvi para medir el uso de las reglas.")
    +(c.dias_sin_uso?" Ranvi sugiere desactivar una regla tras "+c.dias_sin_uso+" días sin uso (se cambia arriba).":"")+"</p></div>";
}
function pintarReglas(){
  if(!RG.d||!$("#ajReglas"))return; const d=RG.d,s=d.resumen; pintarComprobacion();
  $("#rgRes").textContent=s.total+" reglas"+(s.inactivas?" · "+s.inactivas+" desactivada"+(s.inactivas>1?"s":""):"")
    +(s.sin_carpeta?" · "+s.sin_carpeta+" con carpeta nueva":"")+(s.con_error?" · "+s.con_error+" con error":"")+(s.tuyas?" · "+s.tuyas+" tuya"+(s.tuyas>1?"s":""):"");
  document.querySelectorAll("[data-rgf]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.rgf===RG.filtro)));
  const q=rgNorm(RG.q), todas=d.reglas;
  const vis=todas.filter(r=>(RG.filtro==="todas"||(RG.filtro==="sin_carpeta"&&(!r.existe||r.error_destino))||(RG.filtro==="inactivas"&&!r.activa)||(RG.filtro==="tuyas"&&r.origen==="usuario"))
    &&(!q||rgNorm(r.nombre+" "+r.patron+" "+r.destino+" "+(r.carpeta||"")).includes(q)));
  $("#rgLista").innerHTML=vis.length?vis.map(r=>rgFila(r,r.pos,todas.length)).join(""):"<li class='gris' style='padding:10px 0'>Ninguna regla con ese filtro.</li>";
  const o=d.origenes||{};
  $("#rgOrig").innerHTML="<b>De dónde y hacia dónde.</b> Revisa "+Object.keys(o).map(k=>esc(k.charAt(0).toUpperCase()+k.slice(1))+" <span class='gris'>("+esc(o[k])+")</span>").join(" y ")
    +" y organiza dentro de <b>"+esc(d.raiz)+"</b>. Lo que no reconoce ninguna regla ni se parece a nada va a «"+esc(d.sin_destino)+"»."
    +"<p style='margin:8px 0 0'><button class='enlace' id='ajOlvidar'>Olvidar los archivos que dejé en Descargas o Escritorio</button> <span class='gris'>(vuelven a contar para los avisos)</span></p>";
}
function rgAbrir(nombre){
  const r=nombre==null?null:RG.d.reglas.find(x=>x.nombre===nombre); RG.edit=r?r.nombre:null; RG.avanzado=!!(r&&!r.palabras);
  const v=r||{nombre:"",palabras:[],patron:"",destino:"",activa:true};
  $("#rgEd").innerHTML="<form class='rg-ed' id='rgForm' novalidate><h4>"+(r?"Editar regla":"Nueva regla")+"</h4>"
    +"<label class='et' for='rgNom'>Nombre</label><input class='campo' id='rgNom' maxlength='80' value='"+esc(v.nombre)+"'><div class='err' data-err='nombre'></div>"
    +"<div id='rgModo'></div><div class='err' data-err='patron'></div>"
    +"<label class='et' for='rgDest'>Carpeta de destino <span class='gris'>(dentro de Documentos)</span></label><input class='campo' id='rgDest' list='rgCarpetas' spellcheck='false' value='"+esc(v.destino)+"' placeholder='Ej.: Proyectos/Cliente_A/Contratos'><div class='ay' id='rgDestN'></div><div class='err' data-err='destino'></div>"
    +"<label class='aj-sw'><input type='checkbox' id='rgAct'"+(v.activa?" checked":"")+"><span>Activa</span></label>"
    +"<div class='rg-prueba'><label class='et' for='rgPrueba2'>Probar esta regla con un nombre de archivo</label><div class='aj-add'><input class='campo' id='rgPrueba2' spellcheck='false' placeholder='Ej.: Acta_de_grado_2026.pdf'><button type='button' class='btn' id='rgProbar2'>Probar</button></div><div id='rgPrueba2R' aria-live='polite'></div></div>"
    +"<div class='rg-ed-pie'><button type='button' class='btn suave' id='rgCancelar'>Cancelar</button><button type='submit' class='btn primario'>Guardar regla</button></div></form>";
  rgModo(v); rgDestNota(); $("#rgNom").focus(); $("#rgEd").scrollIntoView({block:"nearest"});
}
function rgModo(v){
  const pal=v?(v.palabras||[]).join(", "):($("#rgPal")?$("#rgPal").value:""), pat=v?v.patron:($("#rgPat")?$("#rgPat").value:"");
  $("#rgModo").innerHTML=RG.avanzado
    ?"<label class='et' for='rgPat'>Patrón avanzado <span class='gris'>(expresión regular sobre el nombre sin tildes y en minúsculas)</span></label><textarea class='campo' id='rgPat' rows='2' spellcheck='false'>"+esc(pat)+"</textarea><div class='ay'><button type='button' class='enlace' id='rgSimple'>Volver a palabras</button></div>"
    :"<label class='et' for='rgPal'>Reconoce archivos cuyo nombre contenga</label><input class='campo' id='rgPal' spellcheck='false' value='"+esc(pal)+"' placeholder='Ej.: acta de grado, actas grado'><div class='ay'>Separa con comas; basta con que aparezca una. <button type='button' class='enlace' id='rgAvz'>Usar patrón avanzado</button></div>";
}
function rgDestNota(){const n=$("#rgDest");if(!n)return; const v=rgNorm(n.value.trim().replace(/\/+$/,"")), c=(RG.d.carpetas||[]).some(x=>rgNorm(x)===v);
  $("#rgDestN").textContent=!v?"":c?"Carpeta existente.":"Carpeta nueva: se creará la primera vez que se use."}
function rgDatos(){const d={nombre:$("#rgNom").value,destino:$("#rgDest").value,activa:$("#rgAct").checked};
  if(RG.avanzado)d.patron=$("#rgPat").value;else d.palabras=$("#rgPal").value; return d}
async function rgGuardar(){
  const r=await api("/api/reglas/guardar",{regla:rgDatos(),original:RG.edit});
  document.querySelectorAll("#rgForm [data-err]").forEach(e=>e.textContent="");
  if(r.errores){Object.entries(r.errores).forEach(([k,m])=>{const e=document.querySelector("#rgForm [data-err='"+k+"']");if(e)e.textContent=m});reaccion("molesto",1200);return}
  if(r.error){aviso(r.error);return}
  $("#rgEd").innerHTML=""; RG.edit=undefined;
  aviso(r.sin_cambios?"No había nada distinto que guardar":"Regla guardada"+(r.existe===false?" (la carpeta se creará la primera vez que se use)":"")); reaccion("guino",1000,null,"Guardado.");
  await cargarReglas(); cargarEstado();
}
function rgResultado(p,borrador){
  if(p.error)return"<p class='mal'>"+esc(p.error)+"</p>";
  let h="";
  if(borrador!==undefined){h+=p.borrador&&p.borrador.error?"<p class='mal'>"+esc(p.borrador.error)+"</p>":p.borrador?"<p class='ok'>✓ Esta regla reconoce «"+esc(p.archivo)+"».</p>":"<p class='mal'>✗ Esta regla no reconoce «"+esc(p.archivo)+"».</p>"}
  if(p.gana){const g=p.coinciden.find(x=>x.nombre===p.gana);h+="<p>"+(borrador!==undefined?"Hoy lo organiza":"Lo organiza")+" <b>«"+esc(p.gana)+"»</b> → "+esc(g.destino)+"</p>"}
  else h+="<p class='gris'>"+(borrador!==undefined?"Hoy ninguna":"Ninguna")+" regla activa lo reconoce: Ranvi lo ubicaría por parecido con tus carpetas o lo dejaría en pendientes.</p>";
  const otras=p.coinciden.filter(x=>x.nombre!==p.gana);
  if(otras.length)h+="<p class='gris'>También coinciden (no ganan): "+otras.map(x=>"«"+esc(x.nombre)+"»"+(x.activa?"":" (desactivada)")).join(", ")+".</p>";
  return h;
}
async function rgAccion(li,t){
  const nombre=li.dataset.rg;
  if(t.matches("[data-rg-act]")){const r=await api("/api/reglas/activar",{nombre,activa:t.checked}); if(r.error)aviso(r.error);else aviso(t.checked?"Regla activada":"Regla desactivada: ya no organiza archivos"); await cargarReglas(); return}
  if(t.matches("[data-rg-sube],[data-rg-baja]")){const r=await api("/api/reglas/mover",{nombre,paso:t.matches("[data-rg-sube]")?-1:1}); if(r.error)aviso(r.error); await cargarReglas();
    const b=document.querySelector("[data-rg='"+CSS.escape(nombre)+"'] "+(t.matches("[data-rg-sube]")?"[data-rg-sube]":"[data-rg-baja]")); if(b&&!b.disabled)b.focus(); return}
  if(t.matches("[data-rg-editar]")){rgAbrir(nombre);return}
  if(t.matches("[data-rg-usar]")){const r=RG.d.reglas.find(x=>x.nombre===nombre);
    const ok=await dialogo("Cambiar carpeta","<p>La regla «"+esc(nombre)+"» guardará en <b>"+esc(t.dataset.rgUsar)+"</b> en lugar de «"+esc(r.destino)+"».</p>",[{t:"Cancelar",v:null},{t:"Usar esa carpeta",v:"ok",primario:true}]);
    if(!ok)return; const g=await api("/api/reglas/guardar",{regla:{nombre,destino:t.dataset.rgUsar,patron:r.patron,activa:r.activa},original:nombre}); aviso(g.error||"Carpeta cambiada"); await cargarReglas(); return}
  if(t.matches("[data-rg-quitar]")){
    const ok=await dialogo("Quitar regla","<p>¿Quitar la regla «"+esc(nombre)+"»? Los archivos ya organizados no se mueven. Queda copia en el historial.</p>",[{t:"Cancelar",v:null},{t:"Quitar",v:"ok",primario:true}]);
    if(!ok)return; const r=await api("/api/reglas/quitar",{nombre}); aviso(r.error||"Regla quitada"); await cargarReglas(); cargarEstado()}
}
$("#ajExtra").addEventListener("click",async e=>{
  const t=e.target;
  if(t.id==="ajOlvidar"){const d=await api("/api/vigilancia/reiniciar",{});aviso(d.error||("Listo: "+d.reiniciados+" archivo(s) vuelven a contar para los avisos"));return}
  if(t.id==="rgNueva"){rgAbrir(null);return}
  if(t.id==="rgCancelar"){$("#rgEd").innerHTML="";RG.edit=undefined;return}
  if(t.id==="rgAvz"||t.id==="rgSimple"){
    if(t.id==="rgAvz"&&$("#rgPal").value.trim()){const p=await api("/api/reglas/probar",{archivo:"x",palabras:$("#rgPal").value});
      RG.avanzado=true; rgModo(null); if(!(p.borrador&&p.borrador.error))$("#rgPat").value=$("#rgPal").value.split(",").map(x=>rgNorm(x).replace(/[_-]/g," ").trim().replace(/[.*+?^${}()|[\]\\]/g,"\\$&")).filter(Boolean).join("|");}
    else{RG.avanzado=t.id==="rgAvz"; rgModo(null)}
    return}
  if(t.id==="rgProbar"){const a=$("#rgArchivo").value; $("#rgPruebaR").innerHTML=rgResultado(await api("/api/reglas/probar",{archivo:a})); return}
  if(t.id==="rgProbar2"){const d=rgDatos(); $("#rgPrueba2R").innerHTML=rgResultado(await api("/api/reglas/probar",{archivo:$("#rgPrueba2").value,patron:d.patron,palabras:d.palabras}),true); return}
  const f=t.closest("[data-rgf]"); if(f){RG.filtro=f.dataset.rgf;pintarReglas();return}
  const cp=t.closest("[data-rg-comp]");
  if(cp){const n=cp.dataset.regla, a=cp.dataset.rgComp;
    if(a==="ver"){RG.filtro="todas";RG.q=n;$("#rgBuscar").value=n;pintarReglas();const li=document.querySelector("[data-rg='"+CSS.escape(n)+"']");if(li){li.scrollIntoView({block:"center"});li.classList.add("rg-luz");setTimeout(()=>li.classList.remove("rg-luz"),1600)}return}
    if(a==="editar"){rgAbrir(n);return}
    if(a==="desactivar"){const r=await api("/api/reglas/activar",{nombre:n,activa:false});aviso(r.error||"Regla desactivada: ya no organiza archivos");await cargarReglas();return}
    if(a==="usar"){RG.filtro="todas";RG.q="";$("#rgBuscar").value="";pintarReglas();const li=document.querySelector("[data-rg='"+CSS.escape(n)+"']");const b=li&&li.querySelector("[data-rg-usar]");if(b)await rgAccion(li,b);return}}
  const li=t.closest("[data-rg]"); const b=t.closest("button,input[type=checkbox]"); if(li&&b&&!b.disabled)await rgAccion(li,b);
});
$("#ajExtra").addEventListener("input",e=>{if(e.target.id==="rgBuscar"){RG.q=e.target.value;pintarReglas()} if(e.target.id==="rgDest")rgDestNota()});
$("#ajExtra").addEventListener("submit",e=>{if(e.target.id==="rgForm"){e.preventDefault();rgGuardar()}});
$("#ajExtra").addEventListener("keydown",e=>{if(e.key!=="Enter")return; if(e.target.id==="rgArchivo"){e.preventDefault();$("#rgProbar").click()} if(e.target.id==="rgPrueba2"){e.preventDefault();$("#rgProbar2").click()}});
