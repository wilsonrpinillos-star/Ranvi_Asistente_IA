"use strict";
/* ---------- Salud de Ranvi: qué funciona, qué no y desde cuándo ----------
   Une lo que sabe el motor (/api/salud: fuentes, problemas, copias) con lo que solo sabe la app nativa (permisos de
   Calendario y carpetas, Mail abierto, abrir al iniciar sesión), que llega por saludNativa(). */
const SA={d:null,nativo:null};
CTX.salud={t:"Salud",c:"#5EEAD4",sub:"Si algo deja de avisarte, aquí se ve: permisos, cuándo se leyó cada fuente por última vez y los problemas recientes.",
  vacio:["Salud de Ranvi","Revisando…"],g:["Solo lee: no cambia nada","Nada sale de tu Mac","Puedes copiar el diagnóstico"],
  b:()=>[{t:"Actualizar",f:cargarSalud,p:1},{t:"Copiar diagnóstico",f:copiarDiagnostico}]};
/* Qué tan reciente debe ser cada lectura para considerarla al día (segundos). Sin umbral: solo se informa. */
const SA_UMBRAL={documentos:3*3600,calendario:3600,correo:30*3600,agentica:20*60};
function saCuando(ts,ahora){
  if(!ts)return"Aún sin revisar";
  const m=Math.max(0,Math.round((ahora-ts)/60));
  return m<1?"hace un momento":m<60?"hace "+m+" min":m<1440?"hace "+Math.round(m/60)+" h":"hace "+Math.round(m/1440)+" día(s)";
}
async function cargarSalud(){
  const d=await api("/api/salud");
  if(d.error){$("#saludCuerpo").innerHTML="<p class='fx-vacio mal'>"+esc(d.error)+"</p>";return}
  SA.d=d; nativo({accion:"salud"}); pintarSalud();
}
function saludNativa(n){SA.nativo=n; if(FX.actual==="salud")pintarSalud()}
/* Cada fila: [estado, título, detalle]; estado = ok | aviso | mal | gris */
function saFilas(){
  const d=SA.d, n=SA.nativo, f=[];
  d.fuentes.forEach(x=>{
    if(x.id==="limpieza"){f.push(["gris",x.nombre,x.texto?"Último análisis: "+x.texto:"Aún sin analizar"]);return}
    if(x.id==="agentica"&&!x.conectada){f.push(["gris",x.nombre,"No conectada (opcional)"]);return}
    let est="gris";
    if(x.cuando&&SA_UMBRAL[x.id])est=(d.ahora-x.cuando)<=SA_UMBRAL[x.id]?"ok":"aviso"; else if(x.cuando)est="ok";
    let det=saCuando(x.cuando,d.ahora);
    if(x.en_curso)det="Revisando"+(x.progreso&&x.progreso[1]?" ("+x.progreso[0]+" de "+x.progreso[1]+")":"")+"…";
    if(x.error)est="mal", det=(x.error==="clave"?"La conexión ya no vale: vuelve a conectar":x.error);
    if(x.id==="correo_plazos"&&x.cuando===0)det="Aún sin revisar (se revisa los lunes o con «Revisar correo ahora»)";
    f.push([est,x.nombre,det]);
  });
  if(n){
    const cal={autorizado:["ok","Permitido"],denegado:["mal","Sin permiso: Ajustes del Sistema → Privacidad y seguridad → Calendarios"],
      sin_decidir:["aviso","macOS aún no te lo ha preguntado"],restringido:["mal","Restringido por tu organización"]}[n.calendario]||["gris","Desconocido"];
    f.push([cal[0],"Permiso de Calendario",cal[1],cal[0]==="ok"?"":"calendario",n.calendario==="sin_decidir"?"Dar permiso":"Abrir Ajustes"]);
    f.push([n.mail_abierto?"ok":"gris","Mail",n.mail_abierto?"Abierto: Ranvi puede leer los correos":"Cerrado: Ranvi lo abre cuando lo pides. La primera vez, macOS pregunta si Ranvi puede controlar Mail: acepta (si dijiste que no: Ajustes del Sistema → Privacidad y seguridad → Automatización)","mail","Probar acceso a Mail"]);
    [["documentos","Documentos"],["descargas","Descargas"],["escritorio","Escritorio"]].forEach(([k,t])=>
      f.push([n[k]?"ok":"mal","Acceso a "+t,n[k]?"Permitido":"Sin permiso: Ajustes del Sistema → Privacidad y seguridad → Archivos y carpetas",n[k]?"":"carpetas","Abrir Ajustes"]));
    f.push([n.inicio_sesion?"ok":"gris","Abrir al iniciar sesión",n.inicio_sesion?"Activado":"Desactivado: si cierras la sesión, Ranvi no vigila hasta que lo abras","inicio",n.inicio_sesion?"Desactivar":"Activar"]);
  }
  f.push([d.ultima_copia?"ok":"aviso","Copia diaria de tus datos",d.ultima_copia?"Última: "+d.ultima_copia+" (se conservan 7 días)":"Aún sin copia (se hace una vez al día)"]);
  if(d.error_reglas)f.push(["mal","reglas.json","Tiene un error y Ranvi usa la versión anterior: "+d.error_reglas]);
  return f;
}
function pintarSalud(){
  const d=SA.d; if(!d)return;
  const filas=saFilas(), mal=filas.filter(x=>x[0]==="mal").length, av=filas.filter(x=>x[0]==="aviso").length;
  const titulo=mal?mal+" cosa"+(mal>1?"s":"")+" por arreglar":av?"Todo funciona; "+av+" por revisar":"Todo en orden";
  const ico={ok:"●",aviso:"●",mal:"●",gris:"○"};
  let h="<div class='sa-res sa-"+(mal?"mal":av?"aviso":"ok")+"' role='status'><b>"+esc(titulo)+"</b><span>Ranvi "+esc(d.version)+" · compilación "+esc(d.build)+" · Python "+esc(d.python)+"</span></div>";
  h+="<ul class='fx-lista'>"+filas.map(x=>"<li class='fx-item sa-fila'><span class='sa-p sa-"+x[0]+"' aria-hidden='true'>"+ico[x[0]]+"</span><div><div class='t'>"+esc(x[1])+"</div><div class='m'>"+esc(x[2])+"</div></div>"
    +(x[3]?"<button class='enlace' data-perm='"+esc(x[3])+"'>"+esc(x[4]||"Abrir")+"</button>":"<span class='sa-et'>"+({ok:"Bien",aviso:"Revisar",mal:"Falla",gris:"—"}[x[0]])+"</span>")+"</li>").join("")+"</ul>";
  if(d.problemas.length)h+="<h3 style='margin-top:16px'>Problemas recientes</h3><ul class='fx-lista'>"+d.problemas.slice().reverse().map(p=>
    "<li class='fx-item'><div class='t'>"+esc(p.texto)+"</div><div class='m'>"+esc(saCuando(p.cuando,d.ahora))+"</div></li>").join("")+"</ul>";
  h+="<p class='fx-vacio'>Tus datos y el registro (ranvi.log) están en «"+esc(d.datos)+"».</p>";
  $("#saludCuerpo").innerHTML=h;
  $("#saludCuerpo").onclick=e=>{const b=e.target.closest("[data-perm]"); if(b){nativo({accion:"permiso",cual:b.dataset.perm});aviso("Listo: te llevo a donde se concede")}};
  const falta=filas.some(x=>x[0]==="mal"); $("#rqMas").classList.toggle("tiene-mal",falta);
  const rq=$("#vSalud"); if(rq){rq.textContent=mal?mal:""; rq.style.color=mal?"var(--peligro)":""} const dd=$("#dSalud"); if(dd)dd.textContent=mal?"requiere atención":"todo en orden";
}
function copiarDiagnostico(){
  if(!SA.d){aviso("Aún no hay datos");return}
  const t="Ranvi_Asistente_IA "+SA.d.version+" (compilación "+SA.d.build+", Python "+SA.d.python+")\n"+saFilas().map(x=>"["+x[0]+"] "+x[1]+": "+x[2]).join("\n")
    +(SA.d.problemas.length?"\nProblemas:\n"+SA.d.problemas.map(p=>"- "+p.texto).join("\n"):"");
  const listo=()=>aviso("Diagnóstico copiado");
  if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(t).then(listo,()=>aviso("No pude copiarlo"));return}
  const a=document.createElement("textarea");a.value=t;document.body.appendChild(a);a.select();try{document.execCommand("copy");listo()}catch(e){aviso("No pude copiarlo")}a.remove();
}

/* El punto rojo de «Más herramientas» avisa, sin abrir nada, de que falta un permiso o algo falla. */
setTimeout(cargarSalud,3000); setInterval(()=>{if(!document.hidden&&FX.actual!=="salud")cargarSalud()},10*60*1000);
