# -*- coding: utf-8 -*-
"""Esperando respuesta de otros: lo que TÚ pediste por correo y nadie ha contestado todavía.

Una conversación está «esperando» cuando cumple todo esto:
  1. El último mensaje es tuyo: está en Enviados y después no llegó nada con el mismo asunto de otra persona
     (se miran la bandeja de entrada reciente y los correos que Plazos ya leyó; los automáticos no cuentan).
  2. La iniciaste tú: el asunto no empieza por RE:/RV:/FW: (se puede cambiar con "incluir_respuestas").
  3. Va a personas: como mucho 5 destinatarios en «Para» (configurable), y no a ti mismo.
  4. No es un cierre («gracias», «recibido», «acuso recibo», «confirmo»…), ni una invitación o un aviso automático.
  5. Tiene antigüedad: 3 o más días hábiles desde el envío (configurable) y no más de 30 días naturales.

Los datos los manda la app (Mail del Mac) junto con la bandeja de «Correos por responder»: de cada correo enviado,
fecha, asunto, id, buzón, posición y destinatarios. Para saber si pediste algo, la app lee el texto de unos pocos
enviados (máximo 25 cada vez, solo los que siguen esperando). Todo se queda en el Mac.

Límite conocido: si una regla de Mail mueve la respuesta a otra carpeta, la app no la ve. Se resuelve con
«Ya me respondieron».
"""
from __future__ import annotations

import datetime as dt
import hashlib
import os
import re
import time

import agenda as ag
import plazos as pz
import posponer as pp
import ranvi_core as oc
import respuestas as rs

DEFECTO = {
    "dias_aviso": 3,             # desde cuántos días hábiles sin respuesta aparece en la lista
    "dias_largo": 5,             # «5+ días»: lo que ya merece un recordatorio (y lo que verá «Mi día»)
    "dias_ventana": 30,          # no se miran envíos más antiguos (días naturales)
    "max_destinatarios": 5,      # más destinatarios en «Para» = envío masivo o informativo
    "incluir_respuestas": False,  # True: también cuentan tus respuestas (RE:) a conversaciones de otros
    "ignorar_asuntos": [],
}
OLVIDAR_DIAS = 45
MAX_LEER = 25

# avisos que Mail guarda en Enviados aunque los generó otro sistema (SharePoint, Teams, Drive…)
_RX_NOTIF = re.compile(r"\b(comento en|commented on|te menciono|mentioned you|ha compartido|shared with you|"
                       r"te ha invitado|invited you)\b")
_RX_CIERRE = re.compile(
    r"^\s*((muchas|mil|muy amable,?)\s+)?gracias\b|^\s*(recibid[oa]s?|acuso recibo|acuse de recibo|recibo conforme|"
    r"listo|ok|okey|perfecto|de acuerdo|con gusto|enterad[oa]s?|confirmo)\b")


def config(cfg):
    c = dict(DEFECTO)
    for k, v in (cfg.data.get("esperando_respuesta") or {}).items():
        if k in c:
            c[k] = v
    return c


def _ruta(cfg):
    return os.path.join(os.path.dirname(cfg.ruta_estado), "esperando.json")


def estado(cfg):
    e = pz._leer(_ruta(cfg), {})
    if not isinstance(e, dict):
        e = {}
    for k in ("respondidos", "atendidos", "no_espero", "forzados", "pospuestos", "textos"):
        if not isinstance(e.get(k), dict):
            e[k] = {}
    return e


def _id(cuenta, base):
    return hashlib.sha1(("esp|%s|%s" % (cuenta, base)).encode("utf8")).hexdigest()[:14]


def es_respuesta(asunto: str) -> bool:
    return bool(rs._RX_PREFIJO.match(asunto or ""))


def es_cierre(asunto: str, texto: str = "") -> bool:
    """«Gracias», «Recibido», «Confirmo asistencia»…: no se espera nada después."""
    if _RX_CIERRE.search(rs.asunto_base(asunto)):
        return True
    t = re.sub(r"\s+", " ", oc.norm(texto or "")).strip()
    return bool(t and _RX_CIERRE.search(t) and not rs._RX_PIDE.search(t[:250]))


def _conversaciones(cfg, c, hoy):
    """Por (cuenta, asunto base): el último envío tuyo, si la iniciaste tú y cuántos envíos lleva."""
    e = rs.estado(cfg)
    limite = hoy - dt.timedelta(days=int(c["dias_ventana"]))
    hilos = {}
    for s in e["enviados"]:
        f = rs._fecha(s.get("fecha"))
        asunto = s.get("asunto", "")
        b = rs.asunto_base(asunto)
        if not f or not b or f.date() < limite or f.date() > hoy:
            continue
        h = hilos.setdefault((s.get("cuenta", ""), b), {"ultimo": None, "inicio": False, "envios": 0})
        h["envios"] += 1
        if not es_respuesta(asunto):
            h["inicio"] = True
        if h["ultimo"] is None or f > h["ultimo"][0]:
            h["ultimo"] = (f, s)
    return e, hilos


def _llegadas(cfg, rse, mias, c):
    """Asunto base → (fecha, nombre) del último correo de otra persona (bandeja reciente + correos leídos para Plazos).
    También devuelve dirección → nombre, para mostrar a quién se lo enviaste."""
    llegadas, nombres = {}, {}
    mensajes = list(rse["bandeja"]) + [m for m in pz.estado(cfg).get("correo", []) if isinstance(m, dict)]
    for m in mensajes:
        de = m.get("de", "")
        d = rs.direccion(de)
        n = rs.nombre(de)
        if d and "@" in d and n and n != d:
            nombres.setdefault(d, n)
        if not d or d in mias or rs.es_automatico(de, m.get("asunto", ""), None):
            continue
        f = rs._fecha(m.get("fecha"))
        b = rs.asunto_base(m.get("asunto", ""))
        if f and b and (b not in llegadas or f > llegadas[b][0]):
            llegadas[b] = (f, n or d)
    return llegadas, nombres


def listar(cfg, hoy: dt.date = None, incluir_resueltos=False, _todo=False):
    """Conversaciones que esperan respuesta. Con incluir_resueltos, también las resueltas, pospuestas y descartadas
    (no las tuyas que son respuestas a otros, salvo que "incluir_respuestas" esté activo)."""
    hoy = hoy or dt.date.today()
    c = config(cfg)
    e = estado(cfg)
    rse, hilos = _conversaciones(cfg, c, hoy)
    mias = set(rse["direcciones"])
    llegadas, nombres = _llegadas(cfg, rse, mias, c)
    reglas = ag.reglas(cfg)
    filtro_auto = {"ignorar_remitentes": [], "ignorar_asuntos": list(c["ignorar_asuntos"] or [])}
    out = []
    for (cuenta, b), h in hilos.items():
        f, s = h["ultimo"]
        pid = _id(cuenta, b)
        if not h["inicio"] and not c["incluir_respuestas"] and pid not in e["forzados"]:
            continue                                     # tu respuesta a una conversación de otro: no es un pedido tuyo
        ts = f.timestamp()
        forzado = float(e["forzados"].get(pid, 0) or 0)
        ref = s.get("id", "")
        texto = ((e["textos"].get(ref) or {}).get("t", "")) if ref else ""
        todos_para = rs._destinatarios(s.get("para", ""))
        para = sorted(todos_para - mias)
        # ¿llegó respuesta? (después de tu último envío y, si lo devolviste a pendiente, después de eso)
        lleg = llegadas.get(b)
        resp = bool(lleg and lleg[0].timestamp() > max(ts, forzado))
        no_aplica = ""
        if todos_para and not para:
            no_aplica = "te lo enviaste a ti mismo"
        elif len(para) > int(c["max_destinatarios"]):
            no_aplica = "va a %d destinatarios" % len(para)
        elif rs.es_automatico("", s.get("asunto", ""), filtro_auto) or _RX_NOTIF.search(oc.norm(s.get("asunto", ""))):
            no_aplica = "parece una invitación o un aviso automático"
        elif es_cierre(s.get("asunto", ""), texto):
            no_aplica = "es un cierre («gracias», «recibido»…)"
        if forzado:
            no_aplica = ""
        dias = max(0, -pz.habiles_hasta(hoy, f.date()))
        if resp:
            estado_, por_que = "respondido", "respondió %s" % lleg[1]
        elif float(e["respondidos"].get(pid, 0) or 0) >= ts:
            estado_, por_que = "respondido", "lo marcaste como respondido"
        elif float(e["atendidos"].get(pid, 0) or 0) >= ts:
            estado_, por_que = "atendido", "lo marcaste como atendido"
        elif pid in e["no_espero"]:
            estado_, por_que = "no_espero", "no esperas respuesta"
        elif no_aplica:
            estado_, por_que = "no_aplica", no_aplica
        elif dias < int(c["dias_aviso"]) and not forzado:
            estado_, por_que = "reciente", "aún es pronto (menos de %d días hábiles)" % int(c["dias_aviso"])
        else:
            estado_, por_que = "pendiente", ""
        pos = pp.info(e["pospuestos"].get(pid), hoy) if estado_ == "pendiente" else pp.info(None, hoy)
        ultimo = (e["pospuestos"].get(pid) or {}).get("ultimo", "")
        nuevo = bool(pos["pospuesto"] and ultimo and f.isoformat() > ultimo)
        if pos["pospuesto"] and not nuevo:
            estado_, por_que = "pospuesto", "lo pospusiste"
        else:
            pos["pospuesto"] = False
        if not _todo and estado_ != "pendiente" and (not incluir_resueltos or estado_ == "reciente"):
            continue
        grupo = "trabajo" if any(w in oc.norm(cuenta) for w in reglas["trabajo"]) else "emprendimiento"
        out.append({
            "id": pid, "ref": ref, "cuenta": cuenta, "buzon": s.get("buzon", ""), "pos": s.get("pos", ""),
            "grupo": grupo, "grupo_nombre": ag.NOMBRES[grupo], "asunto": s.get("asunto") or "(sin asunto)",
            "para": para, "destinatarios": ", ".join(nombres.get(d, d) for d in para[:3]) + (" y %d más" % (len(para) - 3) if len(para) > 3 else ""),
            "fecha": f.isoformat(), "dias": dias, "dias_naturales": (hoy - f.date()).days, "envios": h["envios"],
            "pide": bool(rs._RX_PIDE.search(oc.norm(texto + " " + s.get("asunto", "")))), "texto_leido": bool(texto),
            "fragmento": re.sub(r"\s+", " ", texto).strip()[:600], "estado": estado_, "por_que": por_que,
            "largo": dias >= int(c["dias_largo"]), "nuevo_mensaje": nuevo, **pos,
        })
    out.sort(key=lambda x: (x["estado"] != "pendiente", -x["dias"], not x["pide"], x["fecha"]))
    return out


def resumen(cfg, hoy: dt.date = None):
    c = config(cfg)
    todos = listar(cfg, hoy, _todo=True)
    lista = [x for x in todos if x["estado"] == "pendiente"]
    rse = rs.estado(cfg)
    return {
        "pendientes": len(lista), "largos": sum(1 for x in lista if x["largo"]),
        "dias_largo": int(c["dias_largo"]), "dias_aviso": int(c["dias_aviso"]),
        "recientes": sum(1 for x in todos if x["estado"] == "reciente"),
        "pospuestos": sum(1 for x in todos if x["estado"] == "pospuesto"),
        "vuelven_hoy": sum(1 for x in lista if x["vuelve_hoy"]),
        "trabajo": sum(1 for x in lista if x["grupo"] == "trabajo"),
        "emprendimiento": sum(1 for x in lista if x["grupo"] == "emprendimiento"),
        "mas_antiguo": {k: lista[0][k] for k in ("id", "asunto", "destinatarios", "dias", "cuenta")} if lista else None,
        "actualizado": rse.get("actualizado"), "revisados": len(rse["enviados"]),
    }


# ----------------------------------------------------------------------------- lo que manda la app
def por_leer(cfg, hoy: dt.date = None, maximo=MAX_LEER):
    """Enviados cuyo texto conviene leer (para «pediste algo» y para descartar cierres): los que esperan o van a
    esperar, sin texto aún y enviados dentro de la ventana (hoy; los lunes, 3 días). La app los lee de Mail y los devuelve con recibir_textos."""
    e = estado(cfg)
    desde = rs.inicio_ventana(hoy, cfg).isoformat()          # solo enviados de la ventana: Mail no se recorre más atrás
    cands = [x for x in listar(cfg, hoy, _todo=True)
             if x["estado"] in ("pendiente", "reciente", "pospuesto") and x["ref"] and x["buzon"]
             and str(x["pos"]).isdigit() and x["ref"] not in e["textos"] and x["fecha"][:10] >= desde]
    cands.sort(key=lambda x: -x["dias"])
    return [{"cuenta": x["cuenta"], "buzon": x["buzon"], "id": x["ref"], "pos": str(x["pos"])} for x in cands[:maximo]]


def recibir_textos(cfg, textos):
    if not isinstance(textos, dict):
        return {"error": "datos no válidos"}
    e = estado(cfg)
    ahora = time.time()
    n = 0
    for k, v in list(textos.items())[:MAX_LEER * 2]:
        if isinstance(k, str) and k and isinstance(v, str):
            e["textos"][k[:300]] = {"t": v[:3000], "ts": ahora}
            n += 1
    pz._escribir(_ruta(cfg), e)
    return {"ok": True, "guardados": n}


def podar(cfg, hoy: dt.date = None):
    """Tras cada lectura de Mail: lo marcado a mano y los textos se olvidan cuando la conversación sale de la ventana."""
    e = estado(cfg)
    ahora = time.time()
    vivos = listar(cfg, hoy, _todo=True)
    ids = {x["id"] for x in vivos}
    refs = {s.get("id") for s in rs.estado(cfg)["enviados"] if s.get("id")}
    for k in ("respondidos", "atendidos", "no_espero", "forzados"):
        e[k] = {i: t for i, t in e[k].items() if i in ids or ahora - float(t or 0) < OLVIDAR_DIAS * 86400}
    e["textos"] = {r: v for r, v in e["textos"].items()
                   if isinstance(v, dict) and (r in refs or ahora - float(v.get("ts", 0)) < OLVIDAR_DIAS * 86400)}
    pp.olvidar(e["pospuestos"], ahora)
    pz._escribir(_ruta(cfg), e)


def marcar(cfg, pid, accion, opcion=None, hasta=None, hoy: dt.date = None):
    e = estado(cfg)
    pid = str(pid)[:40]
    resp = {"ok": True}
    ahora = time.time()
    if accion == "posponer":
        hoy = hoy or dt.date.today()
        c = next((x for x in listar(cfg, hoy) if x["id"] == pid), None)
        if c is None:
            return {"error": "Esa conversación ya no está esperando respuesta."}
        try:
            fecha, _ = pp.fecha_regreso(opcion, hasta, hoy)
        except ValueError as err:
            return {"error": str(err)}
        ent = pp.posponer(e["pospuestos"], pid, fecha, ultimo=c["fecha"])
        resp.update({"hasta": fecha.isoformat(), "recortado": False, "veces": ent["veces"]})
    elif accion == "reanudar":
        pp.reanudar(e["pospuestos"], pid)
    elif accion in ("respondido", "atendido", "no_espero"):
        e[{"respondido": "respondidos", "atendido": "atendidos", "no_espero": "no_espero"}[accion]][pid] = ahora
        e["forzados"].pop(pid, None)
        e["pospuestos"].pop(pid, None)
    elif accion == "pendiente":
        pp.reanudar(e["pospuestos"], pid)
        for k in ("respondidos", "atendidos", "no_espero"):
            e[k].pop(pid, None)
        e["forzados"][pid] = ahora
    else:
        return {"error": "acción no válida"}
    pz._escribir(_ruta(cfg), e)
    return resp


def texto_para_claude(lista, maximo=25):
    """Lista breve para pedirle a Claude que priorice y redacte los recordatorios."""
    lineas = []
    for x in lista[:maximo]:
        lineas.append("- [%s · %s] %s — enviado a %s, hace %d día%s hábil%s%s%s" % (
            x["grupo_nombre"], x["cuenta"], x["asunto"], x["destinatarios"] or "(sin destinatarios)", x["dias"],
            "" if x["dias"] == 1 else "s", "" if x["dias"] == 1 else "es", " (pediste algo)" if x["pide"] else "",
            (": «%s»" % x["fragmento"][:220]) if x["fragmento"] else ""))
    return "\n".join(lineas)
