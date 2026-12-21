# -*- coding: utf-8 -*-
"""Agentica (fase 6): Ranvi ve las tareas del equipo, aprueba y devuelve entregas (6.3) y asigna desde Notas (6.4).

Conexión (decisión 0022 de Agentica):
  1. En Agentica → Mi panel → Ranvi, el administrador genera un código y pulsa «Copiar para Ranvi», que copia
     «<dirección de Agentica> <organización>.<CÓDIGO>».
  2. Lo pega en Ranvi (función «Equipo»). La APP lo manda aquí (`conectar`); el motor lo canjea por una clave.
  3. La app guarda la clave en el Llavero del Mac. El motor solo la tiene en memoria: nunca la escribe en disco ni la
     devuelve a la ventana. Al arrancar, la app se la vuelve a pasar (`fijar_clave`).

Privacidad («A + Agentica»): Ranvi habla solo con la dirección de Agentica que se configuró, por HTTPS (http solo
para localhost, en pruebas), y no sigue redirecciones. Lo descargado (tareas, categorías, nombres de gestores y
asesores) se guarda en agentica.json, en la carpeta de datos de la app. Mail, Documentos y Calendario no salen del Mac.
"""
from __future__ import annotations

import datetime as dt
import base64
import ipaddress
import json
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import os

import almacen as al
import configuracion as cf
import notas as nt
import plazos as pz
import ranvi_core as oc

TIEMPO_RED = 15                 # segundos por petición
CADA_SEGUNDOS = 300             # consulta periódica (D6: cada 5 minutos)
HORAS_POR_VENCER = 24           # igual que Agentica: «por vencer» = vence en las próximas 24 h
ABIERTAS = ("pendiente", "en_progreso")
ESTADOS = {"pendiente": "Pendiente", "en_progreso": "En progreso", "en_aprobacion": "Espera tu aprobación",
           "correcciones": "Devuelta", "completada": "Completada"}
PRIORIDADES = {"critica": 0, "alta": 1, "media": 2, "baja": 3}
MAX_MOTIVO = 2000               # Agentica guarda hasta 2000 caracteres del comentario
AVISADAS_MAX = 300              # tareas ya avisadas en el notch (una vez por tarea)
_RX_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
HORA_VENCE = "17:00"            # solo si falta la hora; el valor por defecto está en Ajustes → Notas y Equipo
MAX_TITULO = 200                # límites de Agentica (src/lib/tasks/validate.ts)
MAX_DESCRIPCION = 2000
NOMBRES_PRIORIDAD = {"baja": "Baja", "media": "Media", "alta": "Alta", "critica": "Crítica"}
# Archivo de apoyo de la tarea (decisión 0024 de Agentica): uno, hasta 4 MB, formatos de lista cerrada. Las mismas
# reglas que valida Agentica (src/lib/tasks/attachments.ts): así Ranvi avisa antes de enviar y no deja una tarea a medias.
MAX_ADJUNTO = 4 * 1024 * 1024
ADJUNTO_FIRMAS = {"pdf": "pdf", "docx": "zip", "xlsx": "zip", "pptx": "zip", "txt": "texto", "md": "texto",
                  "csv": "texto", "png": "png", "jpg": "jpg", "jpeg": "jpg", "webp": "webp"}
ADJUNTO_FORMATOS = "PDF, Word, Excel, PowerPoint, TXT, MD, CSV, PNG, JPG o WebP"
_RX_CODIGO = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}\.[A-Za-z0-9 -]{6,20}$")

_memoria = {"clave": None}      # la clave vive solo aquí (y en el Llavero, que maneja la app)
_lock = threading.Lock()


# ----------------------------------------------------------------------------- estado en disco (sin la clave)
def _ruta(cfg):
    return os.path.join(os.path.dirname(cfg.ruta_estado), "agentica.json")


def estado(cfg):
    e = pz._leer(_ruta(cfg), {})
    for k, v in (("origen", ""), ("cuenta", ""), ("organizacion", {}), ("conectado_desde", 0), ("vence", ""),
                 ("ultima", 0), ("error", ""), ("tareas", []), ("categorias", []), ("responsables", {}),
                ("ultimas_categorias", {})):
        e.setdefault(k, v)
    return e


def _guardar(cfg, e):
    pz._escribir(_ruta(cfg), e)


# ----------------------------------------------------------------------------- registro local de lo que sale hacia Agentica
MAX_AUDITORIA = 256 * 1024


def _auditar(cfg, evento, **datos):
    """Una línea por acción que sale del Mac hacia Agentica (aprobar, devolver, asignar, desconectar), en
    agentica_auditoria.log de la carpeta de datos. Sin la clave ni el texto del motivo (solo su largo). Nunca lanza."""
    try:
        ruta = os.path.join(os.path.dirname(cfg.ruta_estado), "agentica_auditoria.log")
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        if os.path.exists(ruta) and os.path.getsize(ruta) > MAX_AUDITORIA:
            os.replace(ruta, ruta + ".1")
        linea = dict({"cuando": dt.datetime.now().astimezone().isoformat(timespec="seconds"), "evento": evento}, **datos)
        with open(ruta, "a", encoding="utf8") as fh:
            fh.write(json.dumps(linea, ensure_ascii=False) + "\n")
    except OSError:
        pass


def decidir(cfg, tarea_id, accion, motivo=""):
    r = _decidir(cfg, tarea_id, accion, motivo)
    _auditar(cfg, "decidir", accion=str(accion), tarea=str(tarea_id or "")[:80], motivo_largo=len(str(motivo or "")),
             resultado="ok" if r.get("ok") else "error", detalle="" if r.get("ok") else str(r.get("error", ""))[:200])
    return r


def asignar(cfg, nota, campos, ahora: dt.datetime = None):
    r = _asignar(cfg, nota, campos, ahora)
    _auditar(cfg, "asignar", nota=str((nota or {}).get("id", ""))[:80], tarea=str((r.get("tarea") or {}).get("id", ""))[:80],
             responsable=str(r.get("responsable", ""))[:80], adjunto=bool(r.get("adjunto")),
             resultado="ok" if r.get("ok") else "error", detalle="" if r.get("ok") else str(r.get("error", ""))[:200])
    return r


def desconectar(cfg):
    r = _desconectar(cfg)
    _auditar(cfg, "desconectar", anulada=bool(r.get("anulada")))
    return r


def tiene_clave() -> bool:
    return bool(_memoria["clave"])


def fijar_clave(cfg, origen, clave) -> dict:
    """La app pasa la clave del Llavero al arrancar. Solo vale para la dirección con la que se conectó."""
    o = origen_valido(origen)
    e = estado(cfg)
    if not o or not e["origen"] or o != e["origen"]:
        return {"error": "Esa clave no corresponde a la conexión guardada."}
    if not _forma_clave(clave):
        return {"error": "La clave no tiene la forma esperada."}
    _memoria["clave"] = clave
    return {"ok": True}


def _forma_clave(clave) -> bool:
    return isinstance(clave, str) and re.fullmatch(r"rnv1\.[a-z0-9-]+\.[a-f0-9]{12}\.[a-f0-9]{64}", clave) is not None


# ----------------------------------------------------------------------------- dirección y código
def _es_local(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def origen_valido(texto) -> str | None:
    """«https://agentica.midominio.edu.co[/…]» → «https://agentica.midominio.edu.co». http solo para localhost."""
    try:
        u = urllib.parse.urlsplit(str(texto or "").strip())
    except ValueError:
        return None
    host = (u.hostname or "").lower()
    if not host or u.username or u.password:
        return None
    if u.scheme != "https" and not (u.scheme == "http" and _es_local(host)):
        return None
    try:
        puerto = u.port
    except ValueError:
        return None
    return "%s://%s%s" % (u.scheme, host, (":%d" % puerto) if puerto else "")


def leer_pegado(texto):
    """Lo que copia «Copiar para Ranvi»: «<dirección> <organización>.<CÓDIGO>». Devuelve (origen, código) o un error."""
    partes = str(texto or "").strip().split(None, 1)
    if len(partes) != 2:
        return None, None, "Pega lo que copia «Copiar para Ranvi» en Agentica: la dirección y el código."
    origen = origen_valido(partes[0])
    if not origen:
        return None, None, "La dirección de Agentica debe empezar por https://."
    codigo = partes[1].strip()
    if not _RX_CODIGO.match(codigo):
        return None, None, "El código no tiene la forma «organización.CÓDIGO»."
    return origen, codigo, ""


# ----------------------------------------------------------------------------- red
class _SinRedirecciones(urllib.request.HTTPRedirectHandler):
    """Una redirección podría llevar la clave a otro sitio: no se sigue."""

    def redirect_request(self, *a, **k):
        return None


_abridor = urllib.request.build_opener(_SinRedirecciones)


def pedir(origen, ruta, metodo="GET", cuerpo=None, clave=None, binario=None, tiempo=None):
    """(código HTTP, objeto JSON). Código 0 = sin conexión. Nunca lanza. `binario`: el cuerpo es un archivo tal cual."""
    datos = binario if binario is not None else (None if cuerpo is None else json.dumps(cuerpo).encode("utf8"))
    req = urllib.request.Request(origen + ruta, data=datos, method=metodo)
    req.add_header("Accept", "application/json")
    req.add_header("User-Agent", "Ranvi")
    if datos is not None:
        req.add_header("Content-Type", "application/octet-stream" if binario is not None else "application/json")
    if clave:
        req.add_header("Authorization", "Bearer " + clave)
    try:
        with _abridor.open(req, timeout=tiempo or TIEMPO_RED) as r:
            return r.status, _json(r.read())
    except urllib.error.HTTPError as err:
        try:
            return err.code, _json(err.read())
        finally:
            err.close()
    except (urllib.error.URLError, socket.timeout, TimeoutError, OSError, ValueError):
        return 0, {}


def _json(b):
    try:
        v = json.loads(b.decode("utf8") or "{}")
        return v if isinstance(v, dict) else {}
    except (ValueError, UnicodeDecodeError):
        return {}


# ----------------------------------------------------------------------------- conectar y desconectar
def conectar(cfg, texto, equipo="Mac", ahora=None):
    """Canjea el código. Devuelve la clave SOLO a la app (que la guarda en el Llavero); la ventana nunca la ve."""
    origen, codigo, error = leer_pegado(texto)
    if error:
        return {"error": error}
    st, d = pedir(origen, "/api/ranvi/canjear", "POST", {"codigo": codigo, "equipo": str(equipo or "Mac")[:60]})
    if st == 0:
        return {"error": "No pude llegar a %s. Revisa la dirección y tu conexión a Internet." % origen}
    if st == 429:
        return {"error": d.get("error") or "Demasiados intentos. Espera unos minutos."}
    clave = d.get("clave")
    if st != 200 or not _forma_clave(clave):
        return {"error": d.get("error") or "Agentica no aceptó el código (%d)." % st}
    with _lock:
        _memoria["clave"] = clave
        e = {"origen": origen, "cuenta": str((d.get("cuenta") or {}).get("displayName", ""))[:80],
             "organizacion": {"id": str((d.get("organizacion") or {}).get("id", ""))[:63],
                              "nombre": str((d.get("organizacion") or {}).get("nombre", ""))[:120]},
             "conectado_desde": ahora or time.time(), "vence": str(d.get("expiresAt", ""))[:40]}
        _guardar(cfg, e)
    return {"ok": True, "clave": clave, "origen": origen, "cuenta": e["cuenta"], "organizacion": e["organizacion"]}


def _desconectar(cfg):
    """Anula la clave en Agentica (si se puede) y olvida la conexión. La app borra la clave del Llavero."""
    e = estado(cfg)
    anulada = False
    with _lock:
        clave, _memoria["clave"] = _memoria["clave"], None
    if clave and e["origen"]:
        st, _ = pedir(e["origen"], "/api/ranvi/yo", "DELETE", clave=clave)
        anulada = st == 200
    _guardar(cfg, {})
    return {"ok": True, "anulada": anulada, "origen": e["origen"]}


# ----------------------------------------------------------------------------- consultar
def consultar(cfg, ahora=None):
    """Descarga tareas y catálogos. Guarda lo descargado; si falla, conserva lo anterior y anota el error."""
    e = estado(cfg)
    clave = _memoria["clave"]
    if not e["origen"]:
        return {"error": "Ranvi no está conectado a Agentica."}
    if not clave:
        return {"error": "Falta la clave de Agentica. Vuelve a abrir Ranvi o conéctalo otra vez."}
    ahora = ahora or time.time()
    r = {}
    for nombre, ruta in (("tareas", "/api/tasks"), ("categorias", "/api/categories"), ("agentes", "/api/agents"),
                         ("asesores", "/api/advisors")):
        st, d = pedir(e["origen"], ruta, clave=clave)
        if st == 401:
            e["error"] = "clave"
            _guardar(cfg, e)
            return {"error": "La conexión con Agentica ya no vale (se desconectó, venció o cambiaste la contraseña). "
                             "Vuelve a conectar Ranvi."}
        if st != 200:
            e["error"] = "red" if st == 0 else "servidor"
            _guardar(cfg, e)
            return {"error": "No pude consultar Agentica (%s). Muestro lo último que descargué." %
                    ("sin conexión" if st == 0 else "error %d" % st)}
        r[nombre] = d
    e["tareas"] = [_tarea(t) for t in (r["tareas"].get("tasks") or []) if isinstance(t, dict)][:2000]
    e["categorias"] = [{"id": str(c.get("id", "")), "nombre": str(c.get("name", ""))[:120],
                        "activa": c.get("active", True) is not False}
                       for c in (r["categorias"].get("categories") or []) if isinstance(c, dict)]
    responsables = {}
    for tipo, lista in (("agent", r["agentes"].get("agents")), ("advisor", r["asesores"].get("advisors"))):
        for x in lista or []:
            if isinstance(x, dict) and x.get("id"):
                responsables["%s:%s" % (tipo, x["id"])] = {"nombre": str(x.get("name", ""))[:80],
                                                          "area": str(x.get("area", ""))[:40],
                                                          "clase": "gestor" if tipo == "agent" else "asesor",
                                                          "activo": x.get("active", True) is not False
                                                          and x.get("status") != "inactivo",     # gestores: status
                                                          "categorias": [str(c)[:60] for c in (x.get("categories") or [])
                                                                         if isinstance(c, str)][:50]}
    e["responsables"] = responsables
    e["ultima"], e["error"] = ahora, ""
    _guardar(cfg, e)
    return {"ok": True, "tareas": len(e["tareas"])}


def _tarea(t):
    """Solo lo que Ranvi muestra (sin bitácora completa)."""
    hist = [h for h in (t.get("history") or []) if isinstance(h, dict)]
    entrada = next((h.get("at") for h in reversed(hist) if h.get("status") == t.get("status")), "")
    return {
        "id": str(t.get("id", "")), "titulo": str(t.get("title", ""))[:300], "categoria": str(t.get("category", "")),
        "prioridad": str(t.get("priority", "media")), "estado": str(t.get("status", "")),
        "vence": str(t.get("dueAt", "")), "descripcion": str(t.get("description", ""))[:2000],
        "responsables": ["%s:%s" % (a.get("kind"), a.get("id")) for a in (t.get("assignees") or [])
                         if isinstance(a, dict)][:5],
        "entregables": [{"titulo": str(x.get("title", ""))[:200], "tipo": str(x.get("type", "")),
                         "donde": str(x.get("location", ""))[:1000]}
                        for x in (t.get("deliverables") or []) if isinstance(x, dict)][:20],
        "adjuntos": [{"nombre": str(x.get("name", ""))[:200], "tamano": int(x.get("size") or 0)}
                     for x in (t.get("attachments") or []) if isinstance(x, dict)][:3],
        "nota_revision": str(t.get("reviewNote", ""))[:2000], "desde": str(entrada or ""),
    }


def iniciar_consulta_periodica(cfg_fn, cada=CADA_SEGUNDOS):
    """Hilo que consulta cada 5 minutos mientras haya conexión. `cfg_fn` devuelve la configuración vigente."""
    def bucle():
        time.sleep(20)
        while True:
            try:
                cfg = cfg_fn()
                if tiene_clave() and estado(cfg)["origen"]:
                    consultar(cfg)
            except Exception:    # noqa: BLE001 — un fallo de red no debe tumbar el motor
                pass
            time.sleep(cada)
    t = threading.Thread(target=bucle, daemon=True)
    t.start()
    return t


# ----------------------------------------------------------------------------- equipo
def _fecha(iso):
    try:
        return dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone()
    except ValueError:
        return None


def _cuando(v, ahora):
    if not v:
        return ""
    horas = (v - ahora).total_seconds() / 3600
    if horas < 0:
        dias = int(-horas // 24)
        return "venció hace %s" % ("%d día%s" % (dias, "" if dias == 1 else "s") if dias else "unas horas")
    if v.date() == ahora.date():
        return "vence hoy a las %s" % v.strftime("%H:%M")
    if v.date() == ahora.date() + dt.timedelta(days=1):
        return "vence mañana a las %s" % v.strftime("%H:%M")
    return "vence el %s" % v.strftime("%d/%m")


def _enriquecer(t, e, ahora):
    v = _fecha(t["vence"])
    cats = {c["id"]: c["nombre"] for c in e["categorias"]}
    cats.update({c["nombre"]: c["nombre"] for c in e["categorias"]})       # Agentica guarda la categoría por nombre
    nombres = []
    for k in t["responsables"]:
        r = e["responsables"].get(k)
        nombres.append("%s (%s)" % (r["nombre"], r["clase"]) if r else "Alguien que ya no está")
    x = dict(t)
    x.update({"categoria_nombre": cats.get(t["categoria"], t["categoria"]), "quien": ", ".join(nombres),
              "principal": nombres[0] if nombres else "", "estado_nombre": ESTADOS.get(t["estado"], t["estado"]),
              "cuando": _cuando(v, ahora), "vencida": bool(v and v < ahora and t["estado"] in ABIERTAS),
              "vence_local": v.strftime("%Y-%m-%d %H:%M") if v else ""})
    return x


def equipo(cfg, ahora: dt.datetime = None):
    """La función «Equipo»: lo que espera tu aprobación, lo vencido, lo por vencer, lo devuelto y el resto abierto."""
    ahora = ahora or dt.datetime.now().astimezone()
    e = estado(cfg)
    base = {"conectado": bool(e["origen"]), "con_clave": tiene_clave(), "origen": e["origen"], "cuenta": e["cuenta"],
            "organizacion": e["organizacion"], "ultima": e["ultima"], "problema": e["error"], "vence_clave": e["vence"]}
    if not e["origen"]:
        return dict(base, grupos={}, cifras={})
    limite = ahora + dt.timedelta(hours=HORAS_POR_VENCER)
    aprobar, vencidas, por_vencer, devueltas, resto = [], [], [], [], {}
    for t in e["tareas"]:
        x = _enriquecer(t, e, ahora)
        v = _fecha(t["vence"])
        if t["estado"] == "en_aprobacion":
            aprobar.append(x)
        elif t["estado"] == "correcciones":
            devueltas.append(x)
        elif t["estado"] in ABIERTAS and v and v < ahora:
            vencidas.append(x)
        elif t["estado"] in ABIERTAS and v and v <= limite:
            por_vencer.append(x)
        elif t["estado"] in ABIERTAS:
            resto.setdefault(x["principal"] or "Sin responsable", []).append(x)

    def orden(x):
        return (x["vence"], PRIORIDADES.get(x["prioridad"], 9))
    for lista in (aprobar, vencidas, por_vencer, devueltas):
        lista.sort(key=orden)
    aprobar.sort(key=lambda x: x["desde"])               # lo que lleva más tiempo esperando, primero
    grupos = {"aprobar": aprobar, "vencidas": vencidas, "por_vencer": por_vencer, "devueltas": devueltas,
              "resto": [{"responsable": k, "tareas": sorted(v, key=orden)} for k, v in sorted(resto.items())]}
    cifras = {"aprobar": len(aprobar), "vencidas": len(vencidas), "por_vencer": len(por_vencer),
              "devueltas": len(devueltas), "abiertas": sum(len(v) for v in resto.values()) + len(vencidas) + len(por_vencer)}
    return dict(base, grupos=grupos, cifras=cifras)


def resumen(cfg, ahora: dt.datetime = None):
    """Cifras para el recuadro y para Mi día (sin las tareas). Ojo: nunca una clave «error» en lo que se devuelve
    sin fallo, porque el servidor responde 400 a todo lo que la trae."""
    r = equipo(cfg, ahora)
    return {k: r[k] for k in ("conectado", "con_clave", "problema", "ultima", "cifras")}


def para_mi_dia(cfg, ahora: dt.datetime = None):
    """Las tareas que esperan tu aprobación (entran en «Lo primero») y las cifras del bloque «Equipo»."""
    r = equipo(cfg, ahora)
    if not r["conectado"]:
        return {"conectado": False, "aprobar": [], "cifras": {}}
    return {"conectado": True, "aprobar": r["grupos"]["aprobar"], "cifras": r["cifras"], "problema": r["problema"]}


# ----------------------------------------------------------------------------- aprobar y devolver (fase 6.3)
def es_url(v) -> bool:
    return bool(re.match(r"^https?://\S+$", str(v or ""), re.I))


def _tarea_local(e, tid):
    return next((t for t in e["tareas"] if t.get("id") == tid), None)


def _decidir(cfg, tarea_id, accion, motivo=""):
    """Aprueba o devuelve una entrega en Agentica. Solo lo que tú decides sale del Mac: la acción y, al devolver, el
    motivo. Agentica vuelve a validar: si la tarea ya cambió, responde 409 y aquí no se repite nada."""
    if accion not in ("aprobar", "devolver"):
        return {"error": "Acción desconocida."}
    e = estado(cfg)
    clave = _memoria["clave"]
    if not e["origen"]:
        return {"error": "Ranvi no está conectado a Agentica."}
    if not clave:
        return {"error": "Falta la clave de Agentica. Vuelve a abrir Ranvi o conéctalo otra vez."}
    tid = str(tarea_id or "")
    if not _RX_ID.match(tid):
        return {"error": "No reconozco esa tarea."}
    local = _tarea_local(e, tid)
    titulo = local["titulo"] if local else "La tarea"
    motivo = str(motivo or "").strip()[:MAX_MOTIVO]
    if accion == "devolver" and not motivo:
        return {"error": "Escribe qué debe corregirse."}
    cuerpo = {"to": "completada"} if accion == "aprobar" else {"to": "correcciones", "note": motivo}
    st, d = pedir(e["origen"], "/api/tasks/%s/transition" % urllib.parse.quote(tid, safe=""), "POST", cuerpo, clave=clave)
    if st == 200 and isinstance(d.get("task"), dict):
        nueva = _tarea(d["task"])
        with _lock:
            e = estado(cfg)
            if _tarea_local(e, tid):
                e["tareas"] = [nueva if t.get("id") == tid else t for t in e["tareas"]]
            else:
                e["tareas"].append(nueva)
            _guardar(cfg, e)
        msg = ("Aprobada: «%s». Agentica la marcó como completada." % nueva["titulo"] if accion == "aprobar"
               else "Devuelta: «%s». Agentica avisa a quien la entregó." % nueva["titulo"])
        return {"ok": True, "accion": accion, "mensaje": msg,
                "tarea": {"id": tid, "titulo": nueva["titulo"], "estado": nueva["estado"]}}
    if st == 401:
        e["error"] = "clave"
        _guardar(cfg, e)
        return {"error": "La conexión con Agentica ya no vale (se desconectó, venció o cambiaste la contraseña). "
                         "Vuelve a conectar Ranvi."}
    if st == 0:
        return {"error": "No pude llegar a Agentica. Revisa tu conexión e inténtalo de nuevo."}
    if st in (404, 409):
        consultar(cfg)                                    # trae el estado real para no volver a ofrecer la acción
        ahora_t = _tarea_local(estado(cfg), tid)
        if st == 404 or not ahora_t:
            return {"error": "«%s» ya no existe en Agentica." % titulo, "cambio": True}
        return {"error": "«%s» ya cambió en Agentica (ahora: %s). No repetí la acción." %
                         (titulo, ESTADOS.get(ahora_t["estado"], ahora_t["estado"]).lower()), "cambio": True}
    return {"error": d.get("error") or "Agentica no aceptó la acción (error %d)." % st}


def aviso_aprobacion(cfg, marcar=None, ahora: dt.datetime = None):
    """Para el notch (D6): la entrega en aprobación que lleva más tiempo esperando y aún no se avisó. Un aviso por tarea.
    La primera vez (o al reconectar) lo que ya esperaba se da por visto: se avisa lo que ENTRA en aprobación."""
    if marcar:
        tid = str(marcar)
        if not _RX_ID.match(tid):
            return {"error": "No reconozco esa tarea."}
        with _lock:
            e = estado(cfg)
            e["avisadas"] = ([x for x in e.get("avisadas") or [] if x != tid] + [tid])[-AVISADAS_MAX:]
            _guardar(cfg, e)
        return {"ok": True}
    e = estado(cfg)
    if not e["origen"] or not tiene_clave() or not e["ultima"]:
        return {"mostrar": False}
    r = equipo(cfg, ahora)
    aprobar = r["grupos"].get("aprobar", [])
    if "avisadas" not in e:
        with _lock:
            e = estado(cfg)
            e["avisadas"] = [x["id"] for x in aprobar][-AVISADAS_MAX:]
            _guardar(cfg, e)
        return {"mostrar": False}
    pendientes = [x for x in aprobar if x["id"] not in e["avisadas"]]
    if not pendientes:
        return {"mostrar": False}
    x = pendientes[0]
    partes = [x["quien"] or "Sin responsable"]
    if x["categoria_nombre"]:
        partes.append(x["categoria_nombre"])
    if len(pendientes) > 1:
        partes.append("y %d más esperan" % (len(pendientes) - 1))
    entregable = next((g["donde"] for g in x["entregables"] if es_url(g["donde"])), "")
    return {"mostrar": True, "id": x["id"], "tarea": x["titulo"], "titulo": "Lista para aprobar: %s" % x["titulo"],
            "detalle": " · ".join(partes), "entregable": entregable}


def texto_para_claude(r) -> str:
    if not r.get("conectado"):
        return ""
    c = r["cifras"]
    return ("Equipo en Agentica: %d tarea(s) esperan mi aprobación, %d vencida(s), %d por vencer en 24 h y %d devuelta(s) "
            "con correcciones." % (c.get("aprobar", 0), c.get("vencidas", 0), c.get("por_vencer", 0), c.get("devueltas", 0)))


# ----------------------------------------------------------------------------- asignar desde Notas (fase 6.4, D8)
_asignando = set()               # notas que se están enviando: un doble clic no crea dos tareas


def para_asignar(e):
    """Quién puede recibir una tarea: gestores y asesores activos, con sus categorías activas (Agentica exige que el
    responsable tenga la categoría). Primero los gestores."""
    activas = {c["nombre"] for c in e["categorias"] if c.get("activa") and c.get("nombre")}
    ultimas = e.get("ultimas_categorias") or {}
    out = []
    for ref, r in (e["responsables"] or {}).items():
        cats = [c for c in r.get("categorias", []) if c in activas]
        if not r.get("activo", True) or not cats:
            continue
        ult = ultimas.get(ref)
        out.append({"ref": ref, "nombre": r.get("nombre", ""), "clase": r.get("clase", ""), "area": r.get("area", ""),
                    "categorias": cats, "ultima": ult if ult in cats else ""})
    out.sort(key=lambda x: (x["clase"] != "gestor", oc.norm(x["nombre"])))
    return out


def _proponer_responsable(nota, lista):
    """D8: el responsable por el nombre de la nota («Tarea para Ana…») o por la persona que ya tiene. Si hay dos
    con el mismo nombre, no se propone a nadie: lo eliges tú."""
    conocidos = {r["ref"]: r["nombre"] for r in lista if r["nombre"]}
    refs = set(conocidos)
    persona = (nota.get("persona") or {}).get("nombre", "")
    for texto in (nota.get("texto", ""), "para " + persona if persona else ""):
        if not texto:
            continue
        p = nt.leer_persona(texto, conocidos)
        if p and p.get("correo") in refs:
            return p["correo"], False
        if p and not p.get("correo"):
            return "", True                      # ambiguo
    return "", False


def _conexion_lista(e):
    if not e["origen"]:
        return "Ranvi no está conectado a Agentica. Conéctalo en la función «Equipo»."
    if not _memoria["clave"]:
        return "Falta la clave de Agentica. Vuelve a abrir Ranvi o conéctalo otra vez."
    if e["error"] == "clave":
        return "La conexión con Agentica ya no vale. Vuelve a conectar Ranvi en «Equipo»."
    return ""


def proponer(cfg, nota, hoy: dt.date = None):
    """Lo que Ranvi propone para «Asignar en Agentica»: responsable, categoría (la última usada con esa persona),
    fecha (la de la nota o 3 días hábiles, a las 17:00) y prioridad media. Todo se puede cambiar en el diálogo."""
    hoy = hoy or dt.date.today()
    e = estado(cfg)
    falta = _conexion_lista(e)
    if falta:
        return {"error": falta}
    if nota.get("agentica"):
        return {"error": "Esta nota ya está asignada en Agentica («%s»)." % nota["agentica"].get("titulo", "")}
    lista = para_asignar(e)
    if not lista:
        return {"error": "Agentica no tiene gestores ni asesores con categorías activas. Revísalo en Agentica "
                         "(Mi panel → Agentes / Asesores) y pulsa «Actualizar» en «Equipo»."}
    ref, ambiguo = _proponer_responsable(nota, lista)
    categoria = ""
    if ref:
        r = next(x for x in lista if x["ref"] == ref)
        categoria = r["ultima"] or (r["categorias"][0] if len(r["categorias"]) == 1 else "")
    fecha = ""
    try:
        f = dt.date.fromisoformat(str(nota.get("fecha") or "")[:10])
        fecha = f.isoformat() if f >= hoy else ""
    except ValueError:
        pass
    return {"ok": True, "responsables": lista, "propuesto": ref, "ambiguo": ambiguo, "categoria": categoria,
            "titulo": str(nota.get("titulo") or nota.get("texto") or "")[:MAX_TITULO],
            "descripcion": str(nota.get("texto") or "")[:MAX_DESCRIPCION],
            "fecha": fecha or pz.sumar_habiles(hoy, int(cf.valor(cfg, "notas.dias_tarea"))).isoformat(),
            "hora": cf.valor(cfg, "notas.hora_vence"),
            "prioridad": "media", "prioridades": [{"id": k, "nombre": v} for k, v in NOMBRES_PRIORIDAD.items()]}


def nombre_adjunto(nombre) -> str:
    """Solo el nombre del archivo: sin carpetas ni caracteres de control, de hasta 120 caracteres."""
    base = re.split(r"[\\/]", str(nombre or ""))[-1]
    limpio = " ".join(re.sub(r'[\x00-\x1f\x7f"<>|:*?]', "", base).split())
    if len(limpio) <= 120:
        return limpio
    ext = limpio.rsplit(".", 1)[-1].lower() if "." in limpio else ""
    punto = "." + ext if ext else ""
    return limpio[:120 - len(punto)].rstrip() + punto


def _firma_ok(tipo, d: bytes) -> bool:
    if tipo == "pdf":
        return d.startswith(b"%PDF-")
    if tipo == "zip":
        return d.startswith(b"PK\x03\x04")
    if tipo == "texto":
        return b"\x00" not in d[:8192]
    if tipo == "png":
        return d.startswith(b"\x89PNG\r\n\x1a\n")
    if tipo == "jpg":
        return d.startswith(b"\xff\xd8\xff")
    return len(d) >= 12 and d[:4] == b"RIFF" and d[8:12] == b"WEBP"


def leer_adjunto(campos):
    """(adjunto, error). `adjunto` = {nombre, datos(bytes)} o None si no se eligió archivo. Las reglas son las de
    Agentica; así un archivo que no vale se avisa ANTES de crear la tarea."""
    a = campos.get("adjunto") if isinstance(campos, dict) else None
    if not a:
        return None, ""
    if not isinstance(a, dict):
        return None, "El archivo adjunto no es válido."
    nombre = nombre_adjunto(a.get("nombre"))
    if not nombre:
        return None, "El archivo necesita un nombre."
    try:
        datos = base64.b64decode(str(a.get("datos") or ""), validate=True)
    except (ValueError, TypeError):
        return None, "No pude leer el archivo «%s»." % nombre
    ext = nombre.rsplit(".", 1)[-1].lower() if "." in nombre else ""
    if ext not in ADJUNTO_FIRMAS:
        return None, "«%s»: formato no admitido. Usa %s." % (nombre, ADJUNTO_FORMATOS)
    if not datos:
        return None, "«%s» está vacío." % nombre
    if len(datos) > MAX_ADJUNTO:
        return None, "«%s» pesa más de 4 MB." % nombre
    if not _firma_ok(ADJUNTO_FIRMAS[ext], datos):
        return None, "«%s» no parece ser un archivo %s válido." % (nombre, ext.upper())
    return {"nombre": nombre, "datos": datos}, ""


def _subir_adjunto(e, tarea_id, adj):
    """Sube el archivo a la tarea ya creada. (nombre subido, motivo si no se pudo)."""
    st, d = pedir(e["origen"], "/api/tasks/%s/attachments?nombre=%s" % (urllib.parse.quote(tarea_id, safe=""),
                                                                         urllib.parse.quote(adj["nombre"], safe="")),
                  "POST", clave=_memoria["clave"], binario=adj["datos"], tiempo=60)
    if st in (200, 201):
        return adj["nombre"], ""
    if st == 0:
        return "", "no pude llegar a Agentica"
    if st == 401:
        return "", "la conexión con Agentica ya no vale"
    if st in (404, 405):
        return "", "esta versión de Agentica todavía no recibe archivos"
    return "", d.get("error") or "Agentica no lo aceptó (error %d)" % st


def _vence(fecha, hora, ahora: dt.datetime, defecto=HORA_VENCE):
    try:
        f = dt.date.fromisoformat(str(fecha or "")[:10])
    except ValueError:
        raise ValueError("Elige una fecha de vencimiento.")
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", str(hora or defecto).strip())
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        raise ValueError("Hora no válida (usa HH:MM).")
    v = dt.datetime(f.year, f.month, f.day, int(m.group(1)), int(m.group(2))).astimezone()
    if v <= ahora:
        raise ValueError("La fecha de vencimiento ya pasó.")
    return v


def _asignar(cfg, nota, campos, ahora: dt.datetime = None):
    """Crea la tarea en Agentica con lo que confirmaste en el diálogo (solo eso sale del Mac). Agentica vuelve a validar
    la categoría y el responsable. Si la red falla a mitad, se mira en Agentica si la tarea llegó antes de dar error,
    para no crearla dos veces."""
    ahora = ahora or dt.datetime.now().astimezone()
    campos = campos if isinstance(campos, dict) else {}
    e = estado(cfg)
    falta = _conexion_lista(e)
    if falta:
        return {"error": falta}
    if nota.get("agentica"):
        return {"error": "Esta nota ya está asignada en Agentica («%s»)." % nota["agentica"].get("titulo", "")}
    lista = {r["ref"]: r for r in para_asignar(e)}
    ref = str(campos.get("responsable") or "")
    if ref not in lista:
        return {"error": "Elige a quién se le asigna."}
    r = lista[ref]
    categoria = str(campos.get("categoria") or "")
    if categoria not in r["categorias"]:
        return {"error": "Elige una de las categorías de %s." % r["nombre"]}
    titulo = " ".join(str(campos.get("titulo") or "").split())
    if not titulo:
        return {"error": "Escribe el nombre de la tarea."}
    if len(titulo) > MAX_TITULO:
        return {"error": "El nombre no puede superar %d caracteres." % MAX_TITULO}
    descripcion = str(campos.get("descripcion") or "").strip()
    if len(descripcion) > MAX_DESCRIPCION:
        return {"error": "La descripción no puede superar %d caracteres." % MAX_DESCRIPCION}
    prioridad = str(campos.get("prioridad") or "media")
    if prioridad not in NOMBRES_PRIORIDAD:
        return {"error": "Prioridad no válida."}
    try:
        vence = _vence(campos.get("fecha"), campos.get("hora"), ahora, cf.valor(cfg, "notas.hora_vence"))
    except ValueError as ex:
        return {"error": str(ex)}
    adj, error_adj = leer_adjunto(campos)           # antes de crear nada: un archivo que no vale no deja la tarea a medias
    if error_adj:
        return {"error": error_adj}
    nid = str(nota.get("id") or "")
    with _lock:
        if nid in _asignando:
            return {"error": "Ya la estoy enviando a Agentica."}
        _asignando.add(nid)
    try:
        kind, rid = ref.split(":", 1)
        cuerpo = {"title": titulo, "description": descripcion, "category": categoria, "priority": prioridad,
                  "assignees": [{"kind": kind, "id": rid}],
                  "dueAt": vence.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")}
        antes = {t["id"] for t in e["tareas"]}
        st, d = pedir(e["origen"], "/api/tasks", "POST", cuerpo, clave=_memoria["clave"])
        nueva = _tarea(d["task"]) if st in (200, 201) and isinstance(d.get("task"), dict) else None
        if st == 0:
            if consultar(cfg).get("ok"):          # ¿llegó antes de cortarse? se busca antes de decir que no
                nueva = next((t for t in estado(cfg)["tareas"] if t["id"] not in antes and t["titulo"] == titulo
                              and ref in t["responsables"]), None)
            if not nueva:
                return {"error": "No pude llegar a Agentica. Antes de volver a intentarlo, revisa en «Equipo» si la "
                                 "tarea quedó creada."}
        elif st == 401:
            with _lock:
                e = estado(cfg)
                e["error"] = "clave"
                _guardar(cfg, e)
            return {"error": "La conexión con Agentica ya no vale (se desconectó, venció o cambiaste la contraseña). "
                             "Vuelve a conectar Ranvi."}
        elif st == 403:
            return {"error": "Agentica solo deja asignar tareas a un administrador."}
        elif not nueva:
            return {"error": d.get("error") or "Agentica no aceptó la tarea (error %d)." % st}
        with _lock:
            e = estado(cfg)
            if not _tarea_local(e, nueva["id"]):
                e["tareas"].append(nueva)
            ult = dict(e.get("ultimas_categorias") or {})
            ult[ref] = categoria
            e["ultimas_categorias"] = dict(list(ult.items())[-200:])
            _guardar(cfg, e)
        subido, motivo = _subir_adjunto(e, nueva["id"], adj) if adj else ("", "")
        mensaje = "Asignada a %s en Agentica: «%s»." % (r["nombre"], nueva["titulo"])
        if subido:
            mensaje += " Con el archivo «%s»." % subido
        elif motivo:
            mensaje += (" La tarea se creó, pero el archivo «%s» no se pudo subir: %s. Adjúntalo desde el detalle de la "
                        "tarea en Agentica." % (adj["nombre"], motivo))
        return {"ok": True, "tarea": {"id": nueva["id"], "titulo": nueva["titulo"]}, "responsable": r["nombre"],
                "adjunto": subido, "adjunto_error": motivo,
                "mensaje": mensaje + " El seguimiento sigue en «Equipo»."}
    finally:
        with _lock:
            _asignando.discard(nid)
