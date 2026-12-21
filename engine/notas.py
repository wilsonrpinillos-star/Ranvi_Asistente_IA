# -*- coding: utf-8 -*-
"""Notas: apuntes rápidos que se convierten en algo que se hace.

Una nota se escribe tal cual («pedirle a Ana el informe PROG el viernes», «reunión con Luis mañana a las 3») y Ranvi
propone en qué convertirla, sin IA: lee fechas, horas, personas conocidas y verbos.

  · Nota suelta: se queda en la lista hasta que la conviertas o la archives.
  · Recordatorio: vuelve el día elegido (por defecto, el siguiente día hábil) en Notas y en «Mi día». Ese día lo
    validas: Hecho (sale de la lista), Posponer o Atendida. Si no lo validas, sigue ahí («pendiente desde…»).
  · Tarea para alguien (solicitud a tu equipo): a quién y para cuándo. «Pedir por correo» abre un borrador en Mail
    (nunca se envía solo; una vez enviado, «Esperando respuesta» lo sigue). El día acordado vuelve para el
    seguimiento: «Ya lo entregó», Posponer o Atendida.
  · Reunión: fecha, hora y duración. «Crear en Calendario» abre el evento en la app Calendario, que pregunta en qué
    calendario guardarlo. No se invita a nadie automáticamente: los invitados los añades tú en Calendario.
  · Correo: «Abrir borrador en Mail» con el asunto y el texto de la nota.

Todo se guarda en notas.json, en la carpeta de datos de la app. Nada sale del Mac (salvo lo que tú envíes o lleves a
Claude). Se pueden editar (el texto) y archivar (se recuperan con «Reabrir») o eliminar (para siempre, con confirmación).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import os
import re
import time
import urllib.parse

import plataforma as pl
import plazos as pz
import posponer as pp
import ranvi_core as oc
import respuestas as rs

DEFECTO = {"dias_tarea": 3, "duracion_reunion": 60, "hora_reunion": "09:00"}
TIPOS = ("nota", "recordatorio", "tarea", "reunion", "correo")
ESTADOS = ("abierta", "hecha", "atendida", "archivada")
MAX_TEXTO = 4000
DIAS = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
MESES_CORTOS = {m[:3]: i + 1 for i, m in enumerate(MESES)}
MESES_CORTOS["sep"] = 9
MESES_CORTOS["set"] = 9

_RX_REUNION = re.compile(r"\b(reunion|reunirme|reunirnos|reunirse|cita|agendar|llamada con|videollamada|"
                         r"meet|teams|zoom|encuentro con)\b")
_RX_ORGANO = re.compile(r"\b(comite|consejo|claustro|junta)\b")     # solo es reunión si la nota trae una hora
_RX_CORREO = re.compile(r"\b((enviar|mandar|escribir|responder)(le)?\s+(un\s+)?(correo|email|mail)|correo a|email a|"
                        r"responder(le)? a)\b")
_RX_TAREA = re.compile(r"\b(pedir(le|les)?|solicitar(le|les)?|encargar(le|les)?|asignar(le|les)?|delegar|"
                       r"recordar(le|les)|que \w+ (envie|revise|prepare|haga|entregue|mande|actualice|suba))\b")
_RX_RECORDAR = re.compile(r"\b(recordar|recordarme|no olvidar|acordarme|llamar|revisar|pendiente|hacer|terminar|"
                          r"preparar|imprimir|firmar|radicar|pagar|comprar)\b")


# ----------------------------------------------------------------------------- estado
def config(cfg):
    c = dict(DEFECTO)
    c.update(cfg.data.get("notas", {}) or {})
    return c


def _ruta(cfg):
    return os.path.join(os.path.dirname(cfg.ruta_estado), "notas.json")


def estado(cfg):
    e = pz._leer(_ruta(cfg), {})
    e.setdefault("notas", [])
    e.setdefault("contactos", {})        # dirección → nombre, aprendidos de tus notas
    return e


def _guardar(cfg, e):
    pz._escribir(_ruta(cfg), e)


def abrir(destino: str):
    """Abre una URL (mailto:) o un archivo (.ics) con la app que el sistema tenga para eso. Las pruebas lo sustituyen."""
    pl.abrir(destino)


# ----------------------------------------------------------------------------- lectura de la nota (sin IA)
def _proximo_dia(hoy: dt.date, wd: int) -> dt.date:
    d = (wd - hoy.weekday()) % 7
    return hoy + dt.timedelta(days=d or 7)


def leer_fecha(texto: str, hoy: dt.date):
    """Primera fecha que se entiende en el texto (o None)."""
    t = oc.norm(texto)
    if re.search(r"\bpasado\s+manana\b", t):
        return hoy + dt.timedelta(days=2)
    if re.search(r"(?<!la )(?<!esta )\bmanana\b", t):          # «mañana», pero no «por la mañana»
        return hoy + dt.timedelta(days=1)
    if re.search(r"\bhoy\b", t):
        return hoy
    m = re.search(r"\ben\s+(\d{1,3})\s+dias?\s+habiles\b", t)
    if m:
        return pz.sumar_habiles(hoy, int(m.group(1)))
    m = re.search(r"\ben\s+(\d{1,3})\s+dias?\b", t)
    if m:
        return hoy + dt.timedelta(days=int(m.group(1)))
    if re.search(r"\b(la\s+)?(proxima|siguiente)\s+semana\b", t):
        return pp.proximo_lunes(hoy)
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", t)
    if m:
        try:
            return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            pass
    m = re.search(r"\b(\d{1,2})\s*(?:de\s+)?(%s)[a-z]*\.?(?:\s+(?:de\s+)?(\d{4}))?\b" % "|".join(MESES_CORTOS), t)
    if m:
        try:
            d = dt.date(int(m.group(3) or hoy.year), MESES_CORTOS[m.group(2)[:3]], int(m.group(1)))
            if d < hoy and not m.group(3):
                d = d.replace(year=d.year + 1)
            return d
        except ValueError:
            pass
    m = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", t)
    if m:
        try:
            y = int(m.group(3)) if m.group(3) else hoy.year
            y = y + 2000 if y < 100 else y
            d = dt.date(y, int(m.group(2)), int(m.group(1)))
            if d < hoy and not m.group(3):
                d = d.replace(year=d.year + 1)
            return d
        except ValueError:
            pass
    m = re.search(r"\b(%s)\b" % "|".join(DIAS), t)
    if m:
        return _proximo_dia(hoy, DIAS.index(m.group(1)))
    return None


def leer_hora(texto: str):
    """«a las 3», «3 pm», «10:30», «15h» → «HH:MM» (o None). De 1 a 6 sin am/pm se entiende de la tarde."""
    t = oc.norm(texto)
    m = (re.search(r"\b(?:a\s+las?|desde\s+las?)\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.\s?m\.?|p\.\s?m\.?|h)?", t)
         or re.search(r"\b(\d{1,2}):(\d{2})\s*(am|pm|a\.\s?m\.?|p\.\s?m\.?|h)?", t)
         or re.search(r"\b(\d{1,2})()\s*(am|pm|a\.\s?m\.?|p\.\s?m\.?)(?![a-z])", t))
    if not m:
        return None
    h, mi, suf = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").replace(".", "").replace(" ", "")
    if h > 23 or mi > 59:
        return None
    if suf.startswith("p") and h < 12:
        h += 12
    elif suf.startswith("a") and h == 12:
        h = 0
    elif not suf and 1 <= h <= 6:
        h += 12
    if re.search(r"\by\s+media\b", t[m.end():m.end() + 10]) and not m.group(2):
        mi = 30
    return "%02d:%02d" % (h, mi)


def contactos(cfg):
    """Personas conocidas: remitentes de la bandeja y de los correos leídos para Plazos, más las de tus notas.
    {dirección: nombre}. Solo datos que ya están en el Mac."""
    out = {}
    try:
        rse = rs.estado(cfg)
        mias = set(rse.get("direcciones", []))
        msjs = list(rse.get("bandeja", [])) + [m for m in pz.estado(cfg).get("correo", []) if isinstance(m, dict)]
        for m in msjs:
            de = m.get("de", "")
            d, n = rs.direccion(de), rs.nombre(de)
            if "@" in d and d not in mias and n and n != d and not rs.es_automatico(de, m.get("asunto", ""), None):
                out.setdefault(d, n)
    except Exception:  # noqa: BLE001 — sin datos de correo no hay contactos, y no pasa nada
        pass
    out.update(estado(cfg)["contactos"])
    return out


def equipo_agentica(cfg, conocidos: dict) -> dict:
    """Fase 6.4: con Ranvi conectado a Agentica, los gestores y asesores también se reconocen en las notas («Pedirle a
    Ana…» → tarea para Ana). Solo el nombre (Agentica no da su correo) y solo los que no están ya entre tus contactos
    con el mismo nombre, para no tomar a la misma persona por dos distintas."""
    try:
        import agentica as at                     # aquí: agentica importa este módulo
        e = at.estado(cfg)
        if not e["origen"]:
            return {}
        ya = {oc.norm(n) for n in conocidos.values()}
        return {"agentica:" + r["ref"]: r["nombre"] for r in at.para_asignar(e)
                if r["nombre"] and oc.norm(r["nombre"]) not in ya}
    except Exception:  # noqa: BLE001 — sin Agentica, las notas funcionan igual
        return {}


def leer_persona(texto: str, conocidos: dict):
    """Persona mencionada: una dirección escrita en la nota, o un nombre conocido («Ana», «Ana Pérez»)."""
    m = re.search(r"[\w.+\-]+@[\w\-]+(\.[\w\-]+)+", texto or "")
    if m:
        d = m.group(0).lower()
        return {"nombre": conocidos.get(d, d), "correo": d}
    t = " %s " % re.sub(r"[^a-z0-9@. ]+", " ", oc.norm(texto))
    mejor = None
    for d, n in conocidos.items():
        nn = re.sub(r"[^a-z0-9 ]+", " ", oc.norm(n)).split()
        if not nn:
            continue
        if len(nn) >= 2 and " %s %s " % (nn[0], nn[1]) in t:
            return {"nombre": n, "correo": d}
        if len(nn[0]) >= 3 and re.search(r"\b(a|con|para|de|le|que)\s+%s\b" % re.escape(nn[0]), t):
            if mejor is None:
                mejor = {"nombre": n, "correo": d}
            elif mejor["correo"] != d and oc.norm(mejor["nombre"]).split()[0] == nn[0]:
                mejor["ambiguo"] = True          # dos «Ana»: que lo elija el usuario
    if mejor and mejor.get("ambiguo"):
        return {"nombre": mejor["nombre"].split()[0], "correo": ""}
    return mejor


def sugerir(texto: str, hoy: dt.date, conocidos: dict = None, cfg_notas: dict = None):
    """En qué convertir la nota y con qué datos (todo editable)."""
    c = dict(DEFECTO, **(cfg_notas or {}))
    t = oc.norm(texto)
    fecha, hora = leer_fecha(texto, hoy), leer_hora(texto)
    persona = leer_persona(texto, conocidos or {})
    if persona and persona.get("correo", "").startswith("agentica:"):
        persona = {"nombre": persona["nombre"], "correo": ""}           # del equipo de Agentica: sin correo
    if _RX_REUNION.search(t) or (_RX_ORGANO.search(t) and hora):
        tipo = "reunion"
    elif _RX_CORREO.search(t):
        tipo = "correo"
    elif _RX_TAREA.search(t) and persona:
        tipo = "tarea"
    elif fecha or _RX_RECORDAR.search(t) or _RX_TAREA.search(t):     # pedir algo sin saber a quién: recordatorio
        tipo = "recordatorio"
    else:
        tipo = "nota"
    s = {"tipo": tipo, "fecha": "", "hora": "", "persona": persona}
    if tipo == "reunion":
        s["fecha"] = (fecha or pz.sumar_habiles(hoy, 1)).isoformat()
        s["hora"] = hora or c["hora_reunion"]
        s["duracion"] = int(c["duracion_reunion"])
    elif tipo == "tarea":
        s["fecha"] = (fecha or pz.sumar_habiles(hoy, int(c["dias_tarea"]))).isoformat()
    elif tipo == "recordatorio":
        s["fecha"] = (fecha or pz.sumar_habiles(hoy, 1)).isoformat()
        s["hora"] = hora or ""
    return s


def titulo_de(texto: str) -> str:
    linea = (texto or "").strip().split("\n")[0].strip()
    return linea if len(linea) <= 90 else linea[:87].rstrip() + "…"


# ----------------------------------------------------------------------------- crear, editar, convertir, marcar
def _nueva_id(texto, ahora):
    return "n" + hashlib.sha1(("%s|%f" % (texto, ahora)).encode("utf8")).hexdigest()[:11]


def _buscar(e, nid):
    return next((n for n in e["notas"] if n["id"] == nid), None)


def _fecha_valida(s):
    if not s:
        return ""
    try:
        return dt.date.fromisoformat(str(s)[:10]).isoformat()
    except ValueError:
        raise ValueError("Fecha no válida.")


def _hora_valida(s):
    if not s:
        return ""
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", str(s).strip())
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        raise ValueError("Hora no válida (usa HH:MM).")
    return "%02d:%02d" % (int(m.group(1)), int(m.group(2)))


def _persona_valida(p):
    if not p or not isinstance(p, dict):
        return None
    nombre = str(p.get("nombre", "")).strip()[:120]
    correo = str(p.get("correo", "")).strip().lower()[:200]
    if correo and not re.fullmatch(r"[\w.+\-]+@[\w\-]+(\.[\w\-]+)+", correo):
        raise ValueError("Correo no válido.")
    if not nombre and not correo:
        return None
    return {"nombre": nombre or correo, "correo": correo}


def _conocidos(cfg):
    c = contactos(cfg)
    c.update(equipo_agentica(cfg, c))
    return c


def crear(cfg, texto: str, hoy: dt.date = None, ahora: float = None):
    texto = (texto or "").strip()
    if not texto:
        return {"error": "La nota está vacía."}
    if len(texto) > MAX_TEXTO:
        return {"error": "La nota es demasiado larga (máximo %d caracteres)." % MAX_TEXTO}
    hoy, ahora = hoy or dt.date.today(), ahora or time.time()
    e = estado(cfg)
    n = {"id": _nueva_id(texto, ahora), "texto": texto, "titulo": titulo_de(texto), "tipo": "nota", "estado": "abierta",
         "creada": ahora, "fecha": "", "hora": "", "duracion": 0, "persona": None, "veces_pospuesta": 0,
         "sugerencia": sugerir(texto, hoy, _conocidos(cfg), config(cfg))}
    e["notas"].insert(0, n)
    _guardar(cfg, e)
    return {"ok": True, "nota": n, "sugerencia_texto": texto_sugerencia(n["sugerencia"])}


def texto_sugerencia(s) -> str:
    """La sugerencia en una frase (la usa el notch): «Recordatorio para el jueves 3 de diciembre»."""
    if not s or s.get("tipo") == "nota":
        return ""
    p = (s.get("persona") or {}).get("nombre", "")
    try:
        f = fecha_larga(dt.date.fromisoformat(s["fecha"])) if s.get("fecha") else ""
    except ValueError:
        f = ""
    t = s["tipo"]
    if t == "reunion":
        return "Reunión el %s a las %s%s" % (f, s.get("hora", ""), " con " + p if p else "")
    if t == "tarea":
        return "Tarea para %s, seguimiento el %s" % (p, f)
    if t == "correo":
        return "Correo" + (" a " + p if p else "")
    return "Recordatorio para el %s%s" % (f, " a las " + s["hora"] if s.get("hora") else "")


def aceptar(cfg, nid, hoy: dt.date = None):
    """Convierte la nota en lo que Ranvi sugirió (el botón «Aceptar» del notch)."""
    n = _buscar(estado(cfg), nid)
    if not n:
        return {"error": "No encuentro esa nota."}
    s = n.get("sugerencia") or {}
    if s.get("tipo", "nota") == "nota":
        return {"ok": True, "nota": n}
    return convertir(cfg, nid, s["tipo"], s, hoy)


def editar(cfg, nid, texto=None, hoy: dt.date = None):
    e = estado(cfg)
    n = _buscar(e, nid)
    if not n:
        return {"error": "No encuentro esa nota."}
    if texto is not None:
        texto = str(texto).strip()
        if not texto:
            return {"error": "La nota está vacía."}
        n["texto"], n["titulo"] = texto[:MAX_TEXTO], titulo_de(texto)
        if n.get("tipo") == "nota":          # una nota suelta cambió de contenido: la sugerencia se vuelve a pensar
            n["sugerencia"] = sugerir(n["texto"], hoy or dt.date.today(), _conocidos(cfg), config(cfg))
    _guardar(cfg, e)
    return {"ok": True, "nota": n}


def eliminar(cfg, nid):
    """Borra la nota para siempre (a diferencia de archivar, que se puede reabrir). Si tenía un evento .ics
    preparado para Calendario, también se quita ese archivo. Lo ya enviado o asignado fuera de Ranvi (borrador en
    Mail, tarea en Agentica) no se toca."""
    e = estado(cfg)
    n = _buscar(e, nid)
    if not n:
        return {"error": "No encuentro esa nota."}
    e["notas"] = [x for x in e["notas"] if x["id"] != nid]
    _guardar(cfg, e)
    ruta = os.path.join(os.path.dirname(cfg.ruta_estado), "notas_calendario", "Reunion_%s.ics" % n["id"])
    try:
        os.remove(ruta)
    except OSError:
        pass
    return {"ok": True, "id": nid}


def convertir(cfg, nid, tipo, campos=None, hoy: dt.date = None):
    """Cambia el tipo de la nota con los datos elegidos (fecha, hora, duración, persona). Se puede volver a «nota»."""
    hoy = hoy or dt.date.today()
    if tipo not in TIPOS:
        return {"error": "Tipo de nota no válido."}
    campos = campos or {}
    e = estado(cfg)
    n = _buscar(e, nid)
    if not n:
        return {"error": "No encuentro esa nota."}
    c = config(cfg)
    try:
        fecha = _fecha_valida(campos.get("fecha"))
        hora = _hora_valida(campos.get("hora"))
        persona = _persona_valida(campos.get("persona"))
    except ValueError as ex:
        return {"error": str(ex)}
    if tipo in ("recordatorio", "tarea", "reunion") and not fecha:
        fecha = (pz.sumar_habiles(hoy, int(c["dias_tarea"])) if tipo == "tarea" else pz.sumar_habiles(hoy, 1)).isoformat()
    if tipo == "tarea" and not persona:
        return {"error": "¿A quién se lo pides? Escribe un nombre o un correo."}
    if tipo == "reunion":
        hora = hora or c["hora_reunion"]
        try:
            dur = int(campos.get("duracion") or c["duracion_reunion"])
        except (TypeError, ValueError):
            return {"error": "Duración no válida."}
        n["duracion"] = max(5, min(dur, 600))
    if persona and persona["correo"] and persona["nombre"] != persona["correo"]:
        e["contactos"][persona["correo"]] = persona["nombre"]      # la próxima vez se reconoce
    n.update({"tipo": tipo, "fecha": fecha if tipo != "nota" else "", "hora": hora if tipo in ("recordatorio", "reunion") else "",
              "persona": persona if tipo in ("tarea", "reunion", "correo") else None, "estado": "abierta",
              "veces_pospuesta": 0 if n.get("tipo") != tipo else n.get("veces_pospuesta", 0)})
    if campos.get("texto"):
        n["texto"] = str(campos["texto"]).strip()[:MAX_TEXTO]
        n["titulo"] = titulo_de(n["texto"])
    n.pop("motivo", None)
    _guardar(cfg, e)
    return {"ok": True, "nota": n}


def nota(cfg, nid):
    """La nota tal como está guardada (o None)."""
    return _buscar(estado(cfg), str(nid or ""))


def enlazar_agentica(cfg, nid, tarea: dict, responsable: str, adjunto: str = "", ahora: float = None):
    """Fase 6.4 (D8): la nota asignada en Agentica queda enlazada a la tarea y se cierra; el seguimiento lo hace
    Agentica (función «Equipo»), no la nota."""
    ahora = ahora or time.time()
    e = estado(cfg)
    n = _buscar(e, nid)
    if not n:
        return {"error": "No encuentro esa nota."}
    n["agentica"] = {"id": str(tarea.get("id", ""))[:80], "titulo": str(tarea.get("titulo", ""))[:200],
                     "responsable": str(responsable or "")[:120], "cuando": ahora}
    if adjunto:
        n["agentica"]["adjunto"] = str(adjunto)[:200]
    if responsable:              # queda registrada en Ranvi como «Tarea para» esa persona (sin correo: lo tiene Agentica)
        n.update({"tipo": "tarea", "persona": {"nombre": str(responsable)[:120], "correo": ""}})
    n.update({"estado": "atendida", "cerrada": ahora,
              "motivo": "asignada en Agentica" + (" a %s" % responsable if responsable else "")
              + (" con el archivo «%s»" % adjunto if adjunto else "")})
    _guardar(cfg, e)
    return {"ok": True, "nota": n}


def marcar(cfg, nid, accion, opcion=None, hasta=None, hoy: dt.date = None, ahora: float = None):
    """hecha · atendida · archivar · reabrir · posponer (opcion: manana | 3habiles | lunes, o hasta=fecha)."""
    hoy, ahora = hoy or dt.date.today(), ahora or time.time()
    e = estado(cfg)
    n = _buscar(e, nid)
    if not n:
        return {"error": "No encuentro esa nota."}
    if accion in ("hecha", "atendida", "archivar"):
        n["estado"] = {"hecha": "hecha", "atendida": "atendida", "archivar": "archivada"}[accion]
        n["cerrada"] = ahora
    elif accion == "reabrir":
        n["estado"] = "abierta"
        n.pop("cerrada", None)
        n.pop("motivo", None)
    elif accion == "posponer":
        if n["tipo"] not in ("recordatorio", "tarea"):
            return {"error": "Solo se posponen recordatorios y tareas."}
        try:
            f, _ = pp.fecha_regreso(opcion, hasta, hoy)
        except ValueError as ex:
            return {"error": str(ex)}
        n["fecha"] = f.isoformat()
        n["veces_pospuesta"] = int(n.get("veces_pospuesta", 0)) + 1
        n["estado"] = "abierta"
    else:
        return {"error": "Acción no válida."}
    _guardar(cfg, e)
    return {"ok": True, "nota": n}


# ----------------------------------------------------------------------------- correo y calendario
def mailto(n, hoy: dt.date = None) -> str:
    hoy = hoy or dt.date.today()
    p = n.get("persona") or {}
    nombre = (p.get("nombre") or "").split()[0] if p.get("nombre") and p.get("nombre") != p.get("correo") else ""
    if n["tipo"] == "tarea":
        asunto = "Solicitud: " + n["titulo"]
        cuando = fecha_larga(dt.date.fromisoformat(n["fecha"])) if n.get("fecha") else ""
        cuerpo = ("Hola%s:\n\n%s\n\n%s\n\nGracias." % (" " + nombre if nombre else "", n["texto"],
                  ("¿Me lo puedes enviar a más tardar el %s?" % cuando) if cuando else "¿Me confirmas cuándo lo tendrías?"))
    else:
        asunto = n["titulo"]
        cuerpo = "Hola%s:\n\n%s\n" % (" " + nombre if nombre else "", n["texto"])
    q = urllib.parse.urlencode({"subject": asunto, "body": cuerpo}, quote_via=urllib.parse.quote)
    return "mailto:%s?%s" % (urllib.parse.quote(p.get("correo", ""), safe="@.+-_"), q)


def _ics_texto(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")


def _plegar(linea: str) -> str:
    b = linea.encode("utf8")
    if len(b) <= 75:
        return linea
    partes, actual = [], ""
    for ch in linea:
        if len((actual + ch).encode("utf8")) > (75 if not partes else 74):
            partes.append(actual)
            actual = ch
        else:
            actual += ch
    partes.append(actual)
    return "\r\n ".join(partes)


def ics(n, ahora: dt.datetime = None) -> str:
    """Evento de calendario (hora local del Mac). Sin invitados: los añade el usuario en Calendario."""
    ahora = ahora or dt.datetime.now(dt.timezone.utc)
    ini = dt.datetime.combine(dt.date.fromisoformat(n["fecha"]), dt.time.fromisoformat(n.get("hora") or "09:00"))
    fin = ini + dt.timedelta(minutes=int(n.get("duracion") or 60))
    p = n.get("persona") or {}
    desc = n["texto"] + (("\n\nCon: %s%s" % (p.get("nombre", ""), (" <%s>" % p["correo"]) if p.get("correo") else ""))
                         if p else "") + "\n\n(Creada desde una nota de Ranvi)"
    lineas = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Ranvi_Asistente_IA//Notas//ES", "CALSCALE:GREGORIAN",
              "BEGIN:VEVENT", "UID:%s@ranvi.local" % n["id"],
              "DTSTAMP:%s" % ahora.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
              "DTSTART:%s" % ini.strftime("%Y%m%dT%H%M%S"), "DTEND:%s" % fin.strftime("%Y%m%dT%H%M%S"),
              "SUMMARY:%s" % _ics_texto(n["titulo"]), "DESCRIPTION:%s" % _ics_texto(desc),
              "END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(_plegar(x) for x in lineas) + "\r\n"


def llevar(cfg, nid, a, hoy: dt.date = None, ahora: float = None):
    """a = «correo» (borrador en Mail) o «calendario» (evento en Calendario). Lo abre; el envío o el guardado los hace
    el usuario. La reunión y el correo se dan por hechos; una tarea sigue abierta para el seguimiento."""
    hoy, ahora = hoy or dt.date.today(), ahora or time.time()
    e = estado(cfg)
    n = _buscar(e, nid)
    if not n:
        return {"error": "No encuentro esa nota."}
    if a == "correo":
        if n["tipo"] not in ("tarea", "correo"):
            return {"error": "Convierte la nota en tarea o correo primero."}
        abrir(mailto(n, hoy))
        if n["tipo"] == "correo":
            n.update({"estado": "hecha", "cerrada": ahora, "motivo": "borrador abierto en Mail"})
        else:
            n["pedido"] = ahora
    elif a == "calendario":
        if n["tipo"] != "reunion":
            return {"error": "Convierte la nota en reunión primero."}
        carpeta = os.path.join(os.path.dirname(cfg.ruta_estado), "notas_calendario")
        os.makedirs(carpeta, exist_ok=True)
        ruta = os.path.join(carpeta, "Reunion_%s.ics" % n["id"])
        with open(ruta, "w", encoding="utf8", newline="") as fh:
            fh.write(ics(n))
        abrir(ruta)
        n.update({"estado": "hecha", "cerrada": ahora, "motivo": "abierta en Calendario"})
    else:
        return {"error": "Destino no válido."}
    _guardar(cfg, e)
    return {"ok": True, "nota": n}


# ----------------------------------------------------------------------------- listas
def fecha_larga(d: dt.date) -> str:
    return "%s %d de %s" % (DIAS[d.weekday()].replace("miercoles", "miércoles").replace("sabado", "sábado"),
                            d.day, MESES[d.month - 1])


def _enriquecer(n, hoy):
    x = dict(n)
    f = dt.date.fromisoformat(n["fecha"]) if n.get("fecha") else None
    x["vence"] = bool(f and f <= hoy and n["estado"] == "abierta" and n["tipo"] in ("recordatorio", "tarea"))
    x["atrasada"] = bool(x["vence"] and f < hoy)
    x["habiles_atraso"] = pz.habiles_hasta(f, hoy) if x["atrasada"] else 0
    x["fecha_larga"] = fecha_larga(f) if f else ""
    if x["atrasada"]:
        x["etiqueta"] = ("Seguimiento pendiente desde el %s" if n["tipo"] == "tarea" else "Pendiente desde el %s") % x["fecha_larga"]
    elif x["vence"]:
        x["etiqueta"] = "Seguimiento: hoy" if n["tipo"] == "tarea" else "Para hoy" + (" · %s" % n["hora"] if n.get("hora") else "")
    elif f:
        x["etiqueta"] = {"tarea": "Para el %s", "reunion": "Reunión el %s", "recordatorio": "Vuelve el %s"}.get(
            n["tipo"], "%s") % x["fecha_larga"] + (" · %s" % n["hora"] if n.get("hora") else "")
    else:
        x["etiqueta"] = ""
    x["sugerir_cerrar"] = int(n.get("veces_pospuesta", 0)) >= 3
    return x


def listar(cfg, hoy: dt.date = None, incluir_cerradas=False):
    hoy = hoy or dt.date.today()
    out = [_enriquecer(n, hoy) for n in estado(cfg)["notas"]
           if incluir_cerradas or n["estado"] == "abierta"]

    def orden(x):
        grupo = 0 if x["vence"] else 1 if x["estado"] == "abierta" and x.get("fecha") else 2 if x["estado"] == "abierta" else 3
        return (grupo, x.get("fecha") or "9999", x.get("hora") or "99", -x.get("creada", 0))
    out.sort(key=orden)
    return out


def resumen(cfg, hoy: dt.date = None):
    hoy = hoy or dt.date.today()
    ab = listar(cfg, hoy)
    return {"abiertas": len(ab), "hoy": sum(1 for x in ab if x["vence"] and not x["atrasada"]),
            "atrasadas": sum(1 for x in ab if x["atrasada"]), "para_hoy": sum(1 for x in ab if x["vence"]),
            "sueltas": sum(1 for x in ab if x["tipo"] == "nota"),
            "tareas": sum(1 for x in ab if x["tipo"] == "tarea")}


def texto_para_claude(notas) -> str:
    L = ["Estas son mis notas y apuntes pendientes. Ayúdame a ordenarlas: qué hago hoy, qué delego (y a quién), qué "
         "reuniones conviene agendar y qué puedo descartar. Redacta las solicitudes que haya que enviar.", ""]
    for x in notas:
        extra = []
        if x["tipo"] != "nota":
            extra.append({"recordatorio": "recordatorio", "tarea": "tarea para alguien", "reunion": "reunión",
                          "correo": "correo"}[x["tipo"]])
        if x.get("persona"):
            extra.append("con " + x["persona"]["nombre"])
        if x.get("etiqueta"):
            extra.append(x["etiqueta"].lower())
        L.append("- %s%s" % (x["texto"].replace("\n", " "), (" (%s)" % ", ".join(extra)) if extra else ""))
    return "\n".join(L)
