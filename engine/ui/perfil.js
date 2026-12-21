"use strict";
/* ---------- Perfil de la persona: nombres de los grupos, tono de los correos, país y «Equipo» ----------
   Lo guarda el motor (Ajustes → Tú y tu organización). Aquí se carga una vez y se aplica a toda la ventana; la primera vez
   que se abre Ranvi, una bienvenida corta lo pregunta. */
const PERFIL={configurado:true,pais:"CO",organizacion:"",grupos:{trabajo:"Trabajo",emprendimiento:"Personal"},
  tono:{trabajo:"formal, cordial y concreto",personal:"cercano y profesional"},equipo_activo:true,paises:[]};
const G=g=>PERFIL.grupos[g]||g;
function aplicarPerfil(p){
  if(p&&!p.error)Object.assign(PERFIL,p);
  const on=!!PERFIL.equipo_activo;
  document.querySelectorAll('[data-fx="equipo"]').forEach(b=>{b.hidden=!on;
    const g=b.previousElementSibling; if(g&&g.classList.contains("rq-grupo"))g.hidden=!on});
  const s=document.getElementById("fx-equipo"); if(s&&!on)s.hidden=true;
  document.querySelectorAll("[data-grupo]").forEach(e=>{e.textContent=G(e.dataset.grupo)});
}
async function cargarPerfil(){
  const p=await api("/api/perfil",{}); aplicarPerfil(p); return p;
}
/* Frase para Claude: a quién se escribe y con qué tono (sin inventar nada de la organización si no la dijo). */
function tonoGrupo(g){
  const org=PERFIL.organizacion?" ("+PERFIL.organizacion+")":"";
  return g==="trabajo"?"Es un correo de "+G("trabajo")+org+": tono "+PERFIL.tono.trabajo+".":"Es un correo de "+G("emprendimiento")+": tono "+PERFIL.tono.personal+".";
}
function tonosParaClaude(){return " Tono para «"+G("trabajo")+"»: "+PERFIL.tono.trabajo+"; para «"+G("emprendimiento")+"»: "+PERFIL.tono.personal+"."}
async function bienvenida(){
  const p=await cargarPerfil(); if(!p||p.error||p.configurado)return;
  const opts=PERFIL.paises.map(x=>"<option value='"+esc(x.id)+"'"+(x.id===PERFIL.pais?" selected":"")+">"+esc(x.nombre)+"</option>").join("");
  const html="<p class='gris' style='margin-top:0'>Cuatro respuestas y listo. Todo se puede cambiar después en Ajustes → «Tú y tu organización». Nada de esto sale de tu equipo.</p>"
    +"<div class='bv-campo'><label for='bvPais'><b>¿En qué país trabajas?</b></label><select id='bvPais' class='campo'>"+opts+"</select><p class='gris' id='bvNota'></p></div>"
    +"<div class='bv-campo'><label for='bvOrg'><b>¿Cómo se llama tu organización?</b> <span class='gris'>(opcional)</span></label><input id='bvOrg' class='campo' type='text' maxlength='120' placeholder='Por ejemplo: Mi empresa' spellcheck='false'></div>"
    +"<div class='bv-campo'><b>¿Cómo quieres llamar a tus dos grupos de cuentas?</b><div class='bv-par'><input id='bvG1' class='campo' type='text' maxlength='40' value='Trabajo' aria-label='Primer grupo'><input id='bvG2' class='campo' type='text' maxlength='40' value='Personal' aria-label='Segundo grupo'></div>"
    +"<p class='gris'>Ranvi separa tus correos y reuniones en estos dos grupos según el nombre de la cuenta; luego puedes afinarlo en Ajustes → Cuentas y grupos.</p></div>"
    +"<div class='bv-campo'><b>¿Usas una aplicación para el seguimiento de tareas de tu equipo?</b>"
    +"<label class='bv-op'><input type='radio' name='bvEq' value='no' checked> No por ahora <span class='gris'>(no verás «Equipo»)</span></label>"
    +"<label class='bv-op'><input type='radio' name='bvEq' value='si'> Sí, quiero conectarla <span class='gris'>(Ranvi hoy se conecta con Agentica; verás «Equipo»)</span></label></div>";
  const v=await dialogo("Bienvenido a Ranvi",html,[{t:"Ahora no",v:"luego"},{t:"Empezar",v:"ok",primario:true}]);
  if(v==="luego")return;
  if(v!=="ok")return;
  const q=s=>document.querySelector(s);
  const cuerpo={"perfil.pais":q("#bvPais")?q("#bvPais").value:PERFIL.pais,"perfil.organizacion":q("#bvOrg")?q("#bvOrg").value:"",
    "grupos.trabajo":q("#bvG1")?q("#bvG1").value||"Trabajo":"Trabajo","grupos.emprendimiento":q("#bvG2")?q("#bvG2").value||"Personal":"Personal",
    "equipo.activo":!!(q("input[name=bvEq]:checked")&&q("input[name=bvEq]:checked").value==="si")};
  const r=await api("/api/perfil/guardar",cuerpo);
  if(r.error){aviso(r.error);return}
  aplicarPerfil(r); if(typeof recargarTodo==="function")recargarTodo();
  aviso("Listo. Ranvi ya está configurado a tu medida");
}
