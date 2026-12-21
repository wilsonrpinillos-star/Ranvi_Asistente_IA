"use strict";
/* ---------- Isla flotante de Ranvi (Windows y Linux) ----------
   Mismo contrato que el notch del Mac: pastilla con lo urgente, panel con las funciones, resumen de la elegida y
   «acciones rápidas» que NO necesitan abrir la ventana principal. El motor valida cada acción igual que los botones de la ventana.
   El anfitrión (ranvi_windows.py) solo aporta: cambiar el tamaño de esta ventana y abrir la ventana principal. */
const TOKEN=document.querySelector('meta[name="ranvi-token"]').content;
const $=s=>document.querySelector(s);
const esc=t=>String(t==null?"":t).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const SEG=1000, REFRESCO=60*SEG, AVISOS=5*60*SEG;

async function api(ruta,cuerpo){
  const o=cuerpo===undefined?{headers:{"X-Token":TOKEN}}:{method:"POST",headers:{"X-Token":TOKEN,"Content-Type":"application/json"},body:JSON.stringify(cuerpo)};
  try{const r=await fetch(ruta,o);let d={};try{d=await r.json()}catch(e){d={error:"respuesta no válida"}}
    if(!r.ok&&!d.error)d.error="error "+r.status;return d}catch(e){return{error:"Sin conexión con Ranvi"}}
}
const puente=()=>window.pywebview&&window.pywebview.api?window.pywebview.api:null;
function anfitrion(metodo,...a){const p=puente();if(p&&p[metodo])try{return p[metodo](...a)}catch(e){}}

/* ----- estado ----- */
const E={v:{},plazos:{},agenda:{},correos:{},esperando:{},ajustes:{},elegida:null,abierta:false,aviso:null,nota:false,notaId:null,
  vistos:new Set(),ultimoDoc:""};
const COLOR={organizar:"#FFC25C",plazos:"#FB923C",agenda:"#34D399",correos:"#60A5FA",esperando:"#2DD4BF",buscar:"#3B9EFF",recientes:"#22D3EE",resumen:"#F472B6",soltar:"#A78BFA"};

const cuando=h=>h<0?"vencido":h===0?"hoy":h===1?"mañana":"en "+h+" días hábiles";
function funciones(){
  const v=E.v,p=E.plazos,a=E.agenda,c=E.correos,e=E.esperando,u=(p.urgentes||[])[0];
  const prox=a.proximo,mas=c.mas_antiguo,esp=e.mas_antiguo;
  const horaProx=prox?((prox.estado==="ahora"?"ahora":prox.hora)+" "+prox.titulo):"";
  return[
    {id:"organizar",t:"Organizar",cifra:v.total||0,det:v.total?"esperando":"todo en orden",ctx:v.total?"Mueve solo lo seguro; se puede deshacer":"",
      r:v.total?[{t:"Organizar lo seguro",p:1,f:organizar}]:[]},
    {id:"plazos",t:"Plazos",cifra:p.vencidos>0?p.vencidos:(p.semana||0),det:p.vencidos>0?"vencidos":"para esta semana",
      color:p.vencidos>0?"#FF453A":(p.semana>0?"#FB923C":"#34D399"),ctx:u?"«"+u.titulo+"» · "+cuando(u.habiles):"",
      r:u?[{t:"Hecho",p:1,f:()=>rapida("/api/plazos/marcar",{id:u.id,accion:"hecho"},"Plazo marcado como hecho")},
          {t:"Ya lo atendí",f:()=>rapida("/api/plazos/marcar",{id:u.id,accion:"atendido"},"Plazo atendido")}]:[]},
    {id:"agenda",t:"Agenda",cifra:a.pendientes||0,det:horaProx||(a.total?"nada más hoy":"sin reuniones"),ctx:horaProx,
      r:prox?[{t:"Atendida",p:1,f:()=>rapida("/api/agenda/marcar",{id:prox.id,inicio:prox.inicio,accion:"atendido"},"Reunión marcada como atendida")},
              {t:"＋ Nota",f:abrirNota}]:[]},
    {id:"correos",t:"Correos",cifra:c.pendientes||0,det:c.pendientes?(mas?mas.remitente+", "+(mas.dias?mas.dias+" d":"hoy"):""):"al día",
      color:c.atrasados>0?"#FF6B6B":"#60A5FA",ctx:mas?"El que más espera: "+mas.asunto:"",
      r:mas?[{t:"Atendida",p:1,f:()=>rapida("/api/correos/marcar",{id:mas.id,accion:"atendido"},"Correo marcado como atendido")},
             {t:"No requiere respuesta",f:()=>rapida("/api/correos/marcar",{id:mas.id,accion:"no_requiere"},"Listo: no requiere respuesta")}]:[]},
    {id:"esperando",t:"Esperando",cifra:e.pendientes||0,det:e.pendientes?(e.largos>0?e.largos+" con "+(e.dias_largo||5)+"+ días":"respuesta de otros"):"nadie te debe",
      color:e.largos>0?"#FBBF24":"#2DD4BF",ctx:esp?"Lleva más tiempo: "+esp.asunto:"",
      r:esp?[{t:"Ya respondió",p:1,f:()=>rapida("/api/esperando/marcar",{id:esp.id,accion:"respondido"},"Marcado como respondido")},
             {t:"Ya no espero",f:()=>rapida("/api/esperando/marcar",{id:esp.id,accion:"no_espero"},"Listo: ya no lo esperas")}]:[]},
    {id:"buscar",t:"Buscar",det:"en Documentos",ctx:"Para buscar por nombre o contenido, abre el detalle",r:[{t:"Abrir el último documento",p:1,f:abrirUltimo}]},
    {id:"recientes",t:"Recientes",det:"lo último",r:[{t:"Abrir el último documento",p:1,f:abrirUltimo}]},
    {id:"resumen",t:"Resumen",det:"tu semana",ctx:"Lo guarda como borrador en Documentos",
      r:[{t:"Guardar borrador del informe",p:1,f:()=>rapida("/api/informe/guardar",{desplazamiento:0},"Borrador del informe guardado")}]},
    {id:"soltar",t:"Soltar",det:"arrastra aquí",ctx:"Abre la ventana y arrastra archivos para guardarlos con un clic",r:[{t:"＋ Nota",f:abrirNota}]},
  ];
}

/* ----- pintado ----- */
function mensaje(t,ms){const m=$("#msg");m.textContent=t||"";clearTimeout(mensaje.t);if(t)mensaje.t=setTimeout(()=>{m.textContent="";ajustarTamano()},ms||3500);ajustarTamano()}
function pintarChips(){
  const v=E.v,p=E.plazos,c=E.correos,partes=[];
  if(p.vencidos>0)partes.push(["#FF453A",p.vencidos,p.vencidos===1?"vencido":"vencidos"]);
  else if(p.semana>0)partes.push(["#FB923C",p.semana,"esta semana"]);
  if(c.pendientes>0)partes.push([c.atrasados>0?"#FF6B6B":"#60A5FA",c.pendientes,"por responder"]);
  if(v.total>0)partes.push(["#FFC25C",v.total,v.total===1?"archivo":"archivos"]);
  $("#chips").innerHTML=partes.length?partes.slice(0,3).map(x=>"<span class='chip' style='--c:"+x[0]+"'><span class='p'></span><b>"+x[1]+"</b> "+esc(x[2])+"</span>").join(""):"<span class='chip'>Todo en orden</span>";
  const nivel=E.aviso?(E.aviso.urgente?"urgente":"aviso"):(p.vencidos>0?"urgente":(["aviso","pregunta"].includes(v.nivel)?"aviso":"reposo"));
  $("#isla").dataset.nivel=nivel;
}
function pintarRejilla(){
  const fs=funciones();
  $("#rejilla").innerHTML=fs.map(f=>{const c=f.color||COLOR[f.id];
    return"<button type='button' class='recuadro' role='tab' data-f='"+f.id+"' style='--c:"+c+"' aria-selected='"+(E.elegida===f.id)+"'><span class='n'>"+esc(f.t)+"</span>"
      +"<span class='c'>"+(f.cifra==null?"·":f.cifra)+"</span><span class='d'>"+esc(f.det||"")+"</span></button>"}).join("");
  const f=fs.find(x=>x.id===E.elegida), d=$("#detalle");
  if(!f||E.nota){d.hidden=true;return}
  d.hidden=false;
  d.innerHTML="<h4>"+esc(f.t)+(f.cifra!=null?" · "+f.cifra:"")+"</h4><p class='gris'>"+esc(f.ctx||f.det||"")+"</p><div class='fila'>"
    +f.r.map((b,i)=>"<button type='button' class='btn"+(b.p?" primario":"")+"' data-r='"+i+"'>"+esc(b.t)+"</button>").join("")
    +"<button type='button' class='btn' data-ver='"+f.id+"'>Ver detalle</button></div>";
}
function pintarAviso(){
  const a=E.aviso,box=$("#aviso");
  if(!a){box.hidden=true;box.innerHTML="";return}
  box.hidden=false;box.className="aviso"+(a.urgente?" urgente":"");
  box.innerHTML="<b>"+esc(a.titulo)+"</b><span class='gris'>"+esc(a.detalle||"")+"</span><div class='fila' style='margin-top:8px'>"
    +(a.botones||[]).map((b,i)=>"<button type='button' class='btn"+(b.p?" primario":"")+"' data-a='"+i+"'>"+esc(b.t)+"</button>").join("")+"</div>";
}
function pintar(){pintarChips();pintarAviso();pintarRejilla();ajustarTamano()}
function ajustarTamano(){
  const i=$("#isla");
  anfitrion("tamano",Math.ceil(i.offsetWidth),Math.ceil(i.offsetHeight));
}
function abrir(si){
  E.abierta=si;$("#panel").hidden=!si;$("#pastilla").setAttribute("aria-expanded",String(si));$("#isla").dataset.estado=si?"abierta":"reposo";
  if(!si){E.elegida=null;E.nota=false;$("#nota").hidden=true}
  pintar();
}

/* ----- acciones ----- */
async function rapida(ruta,cuerpo,ok){
  const r=await api(ruta,cuerpo);
  if(r.error){mensaje("No pude hacerlo: "+r.error);return}
  if(r.aviso)mensaje(r.aviso);else mensaje(ok);
  refrescar();
}
async function organizar(){
  mensaje("Organizando lo seguro…",20000);
  const r=await api("/api/vigilancia/organizar",{});
  if(r.error){mensaje("No pude organizar: "+r.error);return}
  const n=r.movidos!=null?r.movidos:null;
  mensaje(n==null?"Listo: organicé lo seguro":"Organicé "+n+(n===1?" archivo":" archivos")+". Se puede deshacer desde la ventana");
  refrescar();
}
async function abrirUltimo(){
  const r=await api("/api/recientes",{}),x=(r.recientes||[])[0];
  if(!x){mensaje("Aún no hay documentos recientes");return}
  const a=await api("/api/abrir",{ruta:x.ruta});
  mensaje(a.error?"No pude abrirlo: "+a.error:(a.aviso||"Abrí «"+(x.nombre||"el último documento")+"»"));
}
function abrirNota(){E.nota=true;$("#nota").hidden=false;$("#detalle").hidden=true;$("#notaTexto").value="";$("#notaSug").textContent="";E.notaId=null;
  $("#notaGuardar").textContent="Guardar";ajustarTamano();setTimeout(()=>{$("#notaTexto").focus()},30);anfitrion("enfocar")}
function cerrarNota(){E.nota=false;$("#nota").hidden=true;pintar()}
$("#nota").addEventListener("submit",async e=>{
  e.preventDefault();
  if(E.notaId){const r=await api("/api/notas/aceptar",{id:E.notaId});cerrarNota();mensaje(r.error?"No pude aceptar la sugerencia: "+r.error:"Sugerencia aplicada");return}
  const t=$("#notaTexto").value.trim();if(!t)return;
  const r=await api("/api/notas/crear",{texto:t});
  if(r.error||!r.nota){mensaje(r.error||"No pude guardar la nota.");return}
  if(r.sugerencia_texto){E.notaId=r.nota.id;$("#notaSug").textContent="Guardada. "+r.sugerencia_texto;$("#notaGuardar").textContent="Aceptar sugerencia";$("#notaTexto").value="";ajustarTamano();return}
  cerrarNota();mensaje("Nota guardada");
});
$("#notaCancelar").onclick=cerrarNota;
$("#notaTexto").addEventListener("keydown",e=>{if(e.key==="Escape")cerrarNota()});

$("#pastilla").onclick=()=>abrir(!E.abierta);
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&E.abierta&&!E.nota)abrir(false)});
$("#rejilla").addEventListener("click",e=>{const b=e.target.closest("[data-f]");if(!b)return;E.elegida=E.elegida===b.dataset.f?null:b.dataset.f;E.nota=false;$("#nota").hidden=true;pintar()});
$("#detalle").addEventListener("click",e=>{
  const v=e.target.closest("[data-ver]");if(v){anfitrion("abrir_funcion",v.dataset.ver);return}
  const b=e.target.closest("[data-r]");if(!b)return;
  const f=funciones().find(x=>x.id===E.elegida);if(f&&f.r[b.dataset.r])f.r[b.dataset.r].f();
});
$("#aviso").addEventListener("click",e=>{const b=e.target.closest("[data-a]");if(b&&E.aviso&&E.aviso.botones[b.dataset.a])E.aviso.botones[b.dataset.a].f()});

/* ----- avisos (los mismos que da el notch) ----- */
function ponerAviso(a){E.aviso=a;if(a&&!E.abierta)abrir(true);else pintar();anfitrion("avisar",a?a.titulo:"",a?a.detalle:"")}
function quitarAviso(){E.aviso=null;pintar()}
async function revisarVigilancia(v){
  if(v.nivel==="aviso"||v.nivel==="pregunta"){
    if(E.vistos.has("vig:"+v.nivel+":"+v.total))return;
    ponerAviso({urgente:v.nivel==="pregunta",titulo:v.total+(v.total===1?" archivo espera":" archivos esperan")+" en Descargas o Escritorio",
      detalle:v.mas_antiguo_h>=1?"El más antiguo lleva "+Math.round(v.mas_antiguo_h)+" h. No muevo nada sin tu permiso.":"No muevo nada sin tu permiso.",
      botones:[{t:"Organizar lo seguro",p:1,f:async()=>{quitarAviso();await organizar()}},
               {t:"Más tarde",f:async()=>{await api("/api/vigilancia/posponer",{});E.vistos.add("vig:"+v.nivel+":"+v.total);quitarAviso()}},
               {t:"Dejar aquí",f:async()=>{await api("/api/vigilancia/descartar",{});quitarAviso();refrescar()}}]});
  }
}
async function revisarAvisos(){
  if(E.aviso)return;
  const hoy=new Date().toISOString().slice(0,10);
  const dia=await api("/api/hoy/aviso",{});
  if(dia.mostrar&&!E.vistos.has("hoy:"+hoy)){E.vistos.add("hoy:"+hoy);
    return ponerAviso({titulo:dia.titulo||"Tu día",detalle:dia.detalle||dia.resumen||"",botones:[{t:"Ver mi día",p:1,f:()=>{quitarAviso();anfitrion("abrir_funcion","inicio")}},{t:"Cerrar",f:quitarAviso}]})}
  const cie=await api("/api/cierre",{});
  if(cie.mostrar&&!E.vistos.has("cierre:"+hoy)){E.vistos.add("cierre:"+hoy);
    const b=[{t:"Ver plazos",p:1,f:()=>{quitarAviso();anfitrion("abrir_funcion","plazos")}},{t:"Cerrar",f:quitarAviso}];
    if(cie.posponibles)b.splice(1,0,{t:"Pasar notas a mañana",f:async()=>{await api("/api/cierre/posponer",{});quitarAviso();mensaje("Notas pasadas al siguiente día hábil")}});
    return ponerAviso({titulo:cie.titulo||"Cierre del día",detalle:cie.detalle||"",botones:b})}
  const lim=await api("/api/limpieza/aviso",{});
  if(lim.mostrar){await api("/api/limpieza/aviso",{marcar:true});
    return ponerAviso({titulo:lim.titulo,detalle:lim.detalle,botones:[{t:"Revisar",p:1,f:()=>{quitarAviso();anfitrion("abrir_funcion","limpieza")}},{t:"Más tarde",f:quitarAviso}]})}
  if(E.ajustes.equipo_activo){
    const eq=await api("/api/agentica/aviso",{});
    if(eq&&eq.mostrar&&eq.id&&!E.vistos.has("eq:"+eq.id)){E.vistos.add("eq:"+eq.id);api("/api/agentica/aviso",{marcar:eq.id});
      return ponerAviso({titulo:eq.titulo||"Entrega lista para aprobar",detalle:eq.detalle||"",botones:[{t:"Ver equipo",p:1,f:()=>{quitarAviso();anfitrion("abrir_funcion","equipo")}},{t:"Cerrar",f:quitarAviso}]})}
  }
}

/* ----- ciclo ----- */
async function refrescar(){
  const [v,p,a,c,e]=await Promise.all([api("/api/vigilancia"),api("/api/plazos/resumen",{}),api("/api/agenda",{}),api("/api/correos/resumen",{}),api("/api/esperando/resumen",{})]);
  if(!v.error){E.v=v;E.ajustes=v.ajustes_app||E.ajustes;revisarVigilancia(v)}
  if(!p.error)E.plazos=p; if(!a.error)E.agenda=a; if(!c.error)E.correos=c; if(!e.error)E.esperando=e;
  pintar();
}
refrescar();setInterval(refrescar,REFRESCO);
setTimeout(revisarAvisos,4*SEG);setInterval(revisarAvisos,AVISOS);
window.addEventListener("focus",refrescar);
