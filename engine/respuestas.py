# -*- coding: utf-8 -*-
"""Correos por responder: qué correos de tus bandejas de entrada siguen sin respuesta, de quién y desde hace cuánto.

  * La app le pasa, de la app Mail del Mac (Outlook institucional y Gmail), lo más reciente de cada bandeja de entrada
    (fecha, asunto, remitente y si Mail lo marca como respondido), lo que tú enviaste (fecha, asunto, id y destinatarios:
    también lo usa «Esperando respuesta», en esperando.py) y tus direcciones.
  * Un correo cuenta como respondido si Mail lo marca así o si enviaste después un correo con el mismo asunto
    («RE:», «RV:», «FW:»… no cuentan). Se agrupa por conversación: solo importa el último mensaje que te llegó.
  * No cuentan los automáticos (no-reply, notificaciones, boletines, invitaciones de calendario, respuestas automáticas)
    ni lo que tú mismo te enviaste. Lo que se cuele se quita con «No requiere respuesta»; lo que ya resolviste por otra
    vía, con «Atendida».
  * Los días de espera son días hábiles de Colombia (los mismos de Plazos).

Todo ocurre en el Mac: no usa Internet. «Llevar a Claude» solo ocurre cuando tú lo pulsas.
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

DEFECTO = {
    "dias_ventana": 30,          # no se miran correos más antiguos
    "dias_aviso": 3,             # desde cuántos días hábiles sin respuesta Ranvi avisa en el notch (una vez al día)
    "ignorar_remitentes": [],    # palabras del remitente que nunca piden respuesta (además de las de abajo)
    "ignorar_asuntos": [],
}

_RX_AUTO_REMITENTE = re.compile(
    r"no[\-_. ]?reply|do[\-_. ]?not[\-_. ]?reply|noresponder|no[\-_. ]?responder|mailer[\-_. ]?daemon|postmaster|"
    r"notificacion|notification|notify|alertas?@|alerts?@|newsletter|boletin|noticias|news@|marketing|promocion|"
    r"calendar-notification|invitations?@|bounce|soporte@.*ticket|facebookmail|linkedin|twitter|instagram|"
    r"accounts\.google|googlecommunityteam|microsoft365|office365|teams@|sharepoint|onedrive|zoom\.us|mercadolibre|"
    r"rappi|uber|bancolombia|davivienda|nequi|paypal|amazon|apple\.com|icloud\.com.*noreply|"
    r"te invita|te informa|te cuenta|comunicaciones|prensa|sistema institucional|mesa de servicio|statista|daily|digest|"
    r"medium|substack|coursera|udemy|canva|notion|hubspot|mailchimp")
_RX_AUTO_ASUNTO = re.compile(          # se aplica al asunto original: «RE: Invitación…» sí es de una persona
    r"^\s*(respuesta automatica|automatic reply|auto[\- ]?reply|fuera de (la )?oficina|out of office|"
    r"no entregado|undeliverable|entrega fallida|delivery status notification|mail delivery|"
    r"(invitacion|invitation|invitacion actualizada|updated invitation|aceptado|accepted|aceptada|rechazado|rechazada|"
    r"declined|tentativo|tentative|provisional|following|cancelado|cancelada|canceled|cancelled|evento cancelado|leido|read)\s*:)|"
    r"\b(boletin|newsletter|webinar|suscripcion|unsubscribe|factura electronica|extracto|codigo de verificacion|"
    r"verification code|tu pedido|your order|confirmacion de pago)\b")
_RX_PREFIJO = re.compile(r"^\s*(((re|rv|res|fw|fwd|enc|tr|aw|wg|sv|vs)\s*(\[\d+\])?\s*:|\[\d+\])\s*)+", re.I)
_RX_DIRECCION = re.compile(r"[\w.+\-]+@[\w\-]+(\.[\w\-]+)+")
_RX_PIDE = re.compile(r"\?|agradezco|agradeceria|quedo atent|quedamos atent|por favor|favor (de )?(enviar|remitir|confirmar|"
                      r"responder|diligenciar)|solicit|requerimos|requiero|necesitamos|necesito|confirmar|confirme|"
                      r"remitir|enviar|su respuesta|tu respuesta|pronunciamiento|concepto|aprobacion|visto bueno")


def config(cfg):
    c = dict(DEFECTO)
    for k, v in (cfg.data.get("correos_por_responder") or {}).items():
        if k in c:
            c[k] = v
    return c


def _ruta(cfg):
    return os.path.join(os.path.dirname(cfg.ruta_estado), "correos_por_responder.json")


def estado(cfg):
    e = pz._leer(_ruta(cfg), {})
    for k, v in (("bandeja", []), ("enviados", []), ("direcciones", []), ("respondidos", {}), ("atendidos", {}), ("no_requiere", {}), ("forzados", {}), ("pospuestos", {}),
                 ("no_requiere_de", {}), ("no_preguntar", {})):
        e.setdefault(k, v)
    return e


def asunto_base(asunto: str) -> str:
    """Asunto sin «RE:», «RV:», «FW:»…, sin tildes ni mayúsculas: identifica la conversación."""
    s = _RX_PREFIJO.sub("", asunto or "")
    return re.sub(r"\s+", " ", oc.norm(s)).strip()


def direccion(remitente: str) -> str:
    m = _RX_DIRECCION.search(remitente or "")
    return m.group(0).lower() if m else oc.norm(remitente or "")


def nombre(remitente: str) -> str:
    """«Ana Pérez <ana@x.co>» → «Ana Pérez»; si no hay nombre, la dirección."""
    r = (remitente or "").strip()
    n = re.sub(r"\s*<[^>]*>\s*", "", r).strip().strip('"').strip()
    return n or direccion(r) or "(sin remitente)"


def _fecha(s):
    try:
        f = dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return f if f.tzinfo else f.astimezone()
    except ValueError:
        return None


def _destinatarios(para: str) -> set:
    return {x.group(0).lower() for x in _RX_DIRECCION.finditer(para or "")}


def _id(cuenta, base, remitente):
    return hashlib.sha1(("%s|%s|%s" % (cuenta, base, direccion(remitente))).encode("utf8")).hexdigest()[:14]


def _emoji_al_inicio(asunto: str) -> bool:
    """Los envíos masivos suelen empezar el asunto con emoji (✨, 🚫…)."""
    for ch in (asunto or "").strip()[:3]:
        if ord(ch) >= 0x2600:
            return True
    return False


def es_automatico(remitente: str, asunto: str, c=None) -> bool:
    r, a = oc.norm(remitente or ""), oc.norm(asunto or "")
    if _RX_AUTO_REMITENTE.search(r) or _RX_AUTO_ASUNTO.search(a) or _emoji_al_inicio(asunto):
        return True
    if re.match(r"^\s*notificacion\b", a):
        return True
    c = c or DEFECTO
    return any(oc.norm(w) in r for w in c["ignorar_remitentes"] if w) or any(oc.norm(w) in a for w in c["ignorar_asuntos"] if w)


# ----------------------------------------------------------------------------- lo que manda la app
def inicio_ventana(hoy: dt.date = None, cfg=None) -> dt.date:
    """Desde qué día mira Ranvi en Mail: hoy; los lunes, los últimos 3 días (desde el viernes). Se ajusta en
    Ajustes → Correo; la app recibe el mismo valor del motor. Ranvi nunca le pide a Mail nada más antiguo."""
    hoy = hoy or dt.date.today()
    if cfg is not None:
        import configuracion as cf
        return hoy - dt.timedelta(days=cf.ventana_correo_dias(cfg, hoy))
    return hoy - dt.timedelta(days=3) if hoy.weekday() == 0 else hoy


def _unir(previos, nuevos, desde, limite):
    """La app solo relee la ventana (desde `desde`): lo de antes se conserva de lecturas anteriores (hasta `limite`)."""
    ids = {m.get("id") for m in nuevos if m.get("id")}
    viejos = [m for m in previos if m.get("id") not in ids
              and (lambda f: f is not None and limite <= f.date() and f < desde)(_fecha(m.get("fecha")))]
    return (nuevos + viejos)[:3000]


def recibir(cfg, datos):
    if not isinstance(datos, dict):
        return {"error": "datos no válidos"}
    e = estado(cfg)
    campos = ("id", "cuenta", "buzon", "pos", "fecha", "asunto", "de", "respondido", "leido", "para")
    e["bandeja"] = [{k: str(m.get(k, ""))[:2000 if k == "para" else 500] for k in campos} for m in (datos.get("bandeja") or [])[:3000] if isinstance(m, dict)]
    # de lo enviado: fecha y asunto (¿ya respondiste?) y, para «Esperando respuesta», id, buzón, posición y destinatarios
    e["enviados"] = [{k: str(m.get(k, ""))[:2000 if k == "para" else 500] for k in ("cuenta", "fecha", "asunto", "id", "buzon", "pos", "para")}
                     for m in (datos.get("enviados") or [])[:3000] if isinstance(m, dict)]
    desde = _fecha(datos.get("desde")) if datos.get("desde") else None
    if desde:                                   # lectura por ventana: se suma a lo que ya se sabía
        limite = dt.date.today() - dt.timedelta(days=int(config(cfg)["dias_ventana"]) + 15)
        previo = estado(cfg)
        e["bandeja"] = _unir(previo["bandeja"], e["bandeja"], desde, limite)
        e["enviados"] = _unir(previo["enviados"], e["enviados"], desde, limite)
    e["direcciones"] = sorted({str(d).strip().lower() for d in (datos.get("direcciones") or []) if "@" in str(d)})[:50]
    e["actualizado"] = time.time()
    # lo marcado a mano se olvida cuando la conversación sale de la ventana
    vigentes = {_id(m["cuenta"], asunto_base(m["asunto"]), m["de"]) for m in e["bandeja"]}
    for k in ("respondidos", "atendidos", "no_requiere", "forzados"):
        e[k] = {i: t for i, t in e[k].items() if i in vigentes or time.time() - t < 45 * 86400}
    pz._escribir(_ruta(cfg), e)
    return {"ok": True, "recibidos": len(e["bandeja"]), "enviados": len(e["enviados"])}


# ----------------------------------------------------------------------------- lista final
def listar(cfg, hoy: dt.date = None, incluir_resueltos=False):
    hoy = hoy or dt.date.today()
    c = config(cfg)
    e = estado(cfg)
    reglas = ag.reglas(cfg)
    mias = set(e["direcciones"])
    limite = hoy - dt.timedelta(days=int(c["dias_ventana"]))
    # último envío tuyo por conversación (asunto base)
    enviado = {}
    for s in e["enviados"]:
        f = _fecha(s.get("fecha"))
        b = asunto_base(s.get("asunto", ""))
        if f and b and (b not in enviado or f > enviado[b]):
            enviado[b] = f
    # ¿en qué cuentas sabemos reconocer tus direcciones en «Para»? (si en ninguna aparece, no se usa esa regla)
    para_ok = set()
    for m in e["bandeja"]:
        if mias & _destinatarios(m.get("para", "")):
            para_ok.add(m.get("cuenta", ""))
    # textos ya leídos para Plazos (sirven para saber si el correo pide algo)
    textos = {m.get("id"): m.get("texto", "") for m in pz.estado(cfg).get("correo", [])}
    # por conversación: el último mensaje que te llegó
    hilos = {}
    for m in e["bandeja"]:
        f = _fecha(m.get("fecha"))
        if not f or f.date() < limite:
            continue
        de = m.get("de", "")
        if direccion(de) in mias:
            continue
        b = asunto_base(m.get("asunto", "")) or "(sin asunto)"
        clave = (m.get("cuenta", ""), b)
        if clave not in hilos or f > hilos[clave][0]:
            hilos[clave] = (f, m, b)
    out = []
    for (cuenta, b), (f, m, _) in hilos.items():
        de = m.get("de", "")
        pid = _id(cuenta, b, de)
        resp_mail = m.get("respondido") in ("true", "1", "True")
        resp_env = b in enviado and enviado[b] >= f
        auto = es_automatico(de, m.get("asunto", ""), c)
        para = _destinatarios(m.get("para", ""))
        en_copia = cuenta in para_ok and bool(para) and not (mias & para)
        if pid in e["forzados"]:                 # lo devolviste a pendiente a mano: manda tu decisión
            auto = en_copia = False
        estado_ = ("respondido" if (resp_mail or resp_env or pid in e["respondidos"])
                   else "atendido" if pid in e["atendidos"]
                   else "no_requiere" if (pid in e["no_requiere"] or auto or en_copia)
                   else "pendiente")
        # pospuesto: oculto hasta su fecha, salvo que haya llegado un mensaje nuevo en la conversación
        pos = pp.info(e["pospuestos"].get(pid), hoy) if estado_ == "pendiente" else pp.info(None, hoy)
        ultimo = (e["pospuestos"].get(pid) or {}).get("ultimo", "")
        nuevo = bool(pos["pospuesto"] and ultimo and f.isoformat() > ultimo)
        if pos["pospuesto"] and not nuevo:
            estado_ = "pospuesto"
        else:
            pos["pospuesto"] = False
        if estado_ != "pendiente" and not incluir_resueltos:
            continue
        texto = textos.get(m.get("id"), "")
        grupo = "trabajo" if any(w in oc.norm(cuenta) for w in reglas["trabajo"]) else "emprendimiento"
        out.append({
            "id": pid, "ref": m.get("id", ""), "cuenta": cuenta, "buzon": m.get("buzon", ""), "pos": m.get("pos", ""),
            "grupo": grupo, "grupo_nombre": ag.NOMBRES[grupo], "asunto": m.get("asunto") or "(sin asunto)",
            "de": de, "remitente": nombre(de), "direccion": direccion(de), "fecha": f.isoformat(),
            "dias": max(0, -pz.habiles_hasta(hoy, f.date())), "dias_naturales": (hoy - f.date()).days,
            "leido": m.get("leido") in ("true", "1", "True"), "pide": bool(_RX_PIDE.search(oc.norm(texto + " " + m.get("asunto", "")))),
            "fragmento": re.sub(r"\s+", " ", texto).strip()[:600], "estado": estado_, "nuevo_mensaje": nuevo, **pos,
            "por_que": ("Mail lo marca como respondido" if resp_mail else "le respondiste después" if resp_env
                        else "lo marcaste como respondido" if pid in e["respondidos"]
                        else "lo marcaste como atendido" if pid in e["atendidos"]
                        else "lo marcaste como que no requiere respuesta" if pid in e["no_requiere"]
                        else "parece automático o masivo" if auto
                        else "estás en copia o va a una lista" if en_copia
                        else "lo pospusiste" if estado_ == "pospuesto" else ""),
        })
    # primero lo que más lleva esperando; a igual espera, lo que pide algo explícitamente
    out.sort(key=lambda x: (x["estado"] != "pendiente", -x["dias"], not x["pide"], x["fecha"]))
    return out


def resumen(cfg, hoy: dt.date = None):
    c = config(cfg)
    todos = listar(cfg, hoy, incluir_resueltos=True)
    lista = [x for x in todos if x["estado"] == "pendiente"]
    e = estado(cfg)
    por_remitente = {}
    for x in lista:
        por_remitente[x["remitente"]] = por_remitente.get(x["remitente"], 0) + 1
    atrasados = [x for x in lista if x["dias"] >= int(c["dias_aviso"])]
    return {
        "pendientes": len(lista), "atrasados": len(atrasados), "dias_aviso": int(c["dias_aviso"]),
        "pospuestos": sum(1 for x in todos if x["estado"] == "pospuesto"),
        "vuelven_hoy": sum(1 for x in lista if x["vuelve_hoy"]),
        "trabajo": sum(1 for x in lista if x["grupo"] == "trabajo"),
        "emprendimiento": sum(1 for x in lista if x["grupo"] == "emprendimiento"),
        "mas_antiguo": {k: lista[0][k] for k in ("id", "asunto", "remitente", "dias", "cuenta")} if lista else None,
        "remitentes": sorted(por_remitente.items(), key=lambda kv: -kv[1])[:5],
        "actualizado": e.get("actualizado"), "revisados": len(e["bandeja"]),
    }


def _por_leer(e, c, maximo=20, hoy: dt.date = None, cfg=None):
    """Mensajes sin leer de la conversación de `c` (los que te llegaron), para marcarlos como leídos en Mail. Solo los
    de la ventana (hoy; los lunes, 3 días): Mail no se recorre más atrás. Se marcan también aquí, para que la lista no
    siga diciendo «sin leer» hasta la próxima lectura de Mail."""
    desde = inicio_ventana(hoy, cfg)
    base = asunto_base(c["asunto"]) if c["asunto"] != "(sin asunto)" else ""
    mias = set(e["direcciones"])
    out = []
    for m in e["bandeja"]:
        if m.get("cuenta", "") != c["cuenta"] or asunto_base(m.get("asunto", "")) != base:
            continue
        if m.get("leido") in ("true", "1", "True") or direccion(m.get("de", "")) in mias:
            continue
        if not m.get("id") or not m.get("buzon"):
            continue
        f = _fecha(m.get("fecha"))
        if not f or f.date() < desde:
            continue
        out.append({k: str(m.get(k, "")) for k in ("cuenta", "buzon", "id", "pos")})
        m["leido"] = "true"
        if len(out) >= maximo:
            break
    return out


def _sugerir_ignorar(cfg, e, c):
    """Tras varias veces «No requiere respuesta» del mismo remitente, propone ignorarlo siempre (la app pregunta)."""
    import configuracion as cf
    d = c.get("direccion") or ""
    if not d or not cf.valor(cfg, "aprender.ignorar_remitentes") or d in e["no_preguntar"]:
        return None
    if any(oc.norm(w) == d or (w and oc.norm(w) in d and "@" in w) for w in config(cfg)["ignorar_remitentes"]):
        return None
    veces = e["no_requiere_de"].get(d, 0)
    if veces < cf.valor(cfg, "aprender.veces_remitente"):
        return None
    return {"direccion": d, "remitente": c.get("remitente") or d, "veces": veces}


def aprender_remitente(cfg, remitente, decision):
    """decision: «ignorar» (se añade a «Remitentes que nunca piden respuesta») o «no_preguntar» (no vuelve a preguntar)."""
    import configuracion as cf
    d = str(remitente or "").strip().lower()[:200]
    if not d:
        return {"error": "Falta el remitente."}
    e = estado(cfg)
    if decision == "ignorar":
        lista = list(cf.valor(cfg, "correos_por_responder.ignorar_remitentes"))
        if d not in [oc.norm(x) for x in lista]:
            lista.append(d)
        r = cf.cambiar(cfg, {"correos_por_responder.ignorar_remitentes": lista}, motivo="Aprendido de Correos")
        if r.get("error"):
            return r
        e["no_preguntar"][d] = time.time()
        pz._escribir(_ruta(cfg), e)
        return {"ok": True, "ignorados": len(lista)}
    if decision == "no_preguntar":
        e["no_preguntar"][d] = time.time()
        pz._escribir(_ruta(cfg), e)
        return {"ok": True}
    return {"error": "decisión no válida"}


def marcar(cfg, pid, accion, opcion=None, hasta=None, hoy: dt.date = None):
    """«Atendida» y «No requiere respuesta» devuelven en `leer` los mensajes que la app marca como leídos en Mail."""
    e = estado(cfg)
    pid = str(pid)[:40]
    resp = {"ok": True}
    if accion in ("atendido", "no_requiere"):
        c = next((x for x in listar(cfg, hoy or dt.date.today()) if x["id"] == pid), None)
        resp["leer"] = _por_leer(e, c, hoy=hoy, cfg=cfg) if c else []
    if accion == "posponer":
        hoy = hoy or dt.date.today()
        c = next((x for x in listar(cfg, hoy) if x["id"] == pid), None)
        if c is None:
            return {"error": "Ese correo ya no está pendiente."}
        try:
            fecha, _ = pp.fecha_regreso(opcion, hasta, hoy)
        except ValueError as err:
            return {"error": str(err)}
        ent = pp.posponer(e["pospuestos"], pid, fecha, ultimo=c["fecha"])
        resp.update({"hasta": fecha.isoformat(), "recortado": False, "veces": ent["veces"]})
    elif accion == "reanudar":
        pp.reanudar(e["pospuestos"], pid)
    elif accion == "respondido":
        e["respondidos"][pid] = time.time()
        e["forzados"].pop(pid, None)
        e["pospuestos"].pop(pid, None)
    elif accion == "atendido":                  # ya se resolvió por otra vía (llamada, en persona, otra persona…)
        e["atendidos"][pid] = time.time()
        e["forzados"].pop(pid, None)
        e["pospuestos"].pop(pid, None)
    elif accion == "no_requiere":
        e["no_requiere"][pid] = time.time()
        e["forzados"].pop(pid, None)
        e["pospuestos"].pop(pid, None)
        if c:                                   # aprender (fase 4): ¿este remitente nunca pide respuesta?
            d = c.get("direccion") or ""
            e["no_requiere_de"][d] = e["no_requiere_de"].get(d, 0) + 1
            s = _sugerir_ignorar(cfg, e, c)
            if s:
                resp["sugerir_ignorar"] = s
    elif accion == "pendiente":
        pp.reanudar(e["pospuestos"], pid)
        e["respondidos"].pop(pid, None)
        e["atendidos"].pop(pid, None)
        e["no_requiere"].pop(pid, None)
        e["forzados"][pid] = time.time()
    else:
        return {"error": "acción no válida"}
    pz._escribir(_ruta(cfg), e)
    return resp


def texto_para_claude(lista, maximo=25, detalle=False):
    """Para pedirle a Claude que priorice y redacte. Con `detalle` (los correos que tú eliges) cada uno lleva su contexto:
    cuenta, remitente, fecha, espera, si pide algo y un extracto más largo (600 caracteres si son pocos, 300 si son muchos)."""
    if not detalle:
        lineas = []
        for x in lista[:maximo]:
            lineas.append("- [%s · %s] %s — de %s (%s), hace %d día%s hábil%s%s" % (
                x["grupo_nombre"], x["cuenta"], x["asunto"], x["remitente"], x["direccion"], x["dias"],
                "" if x["dias"] == 1 else "s", "" if x["dias"] == 1 else "es", (": «%s»" % x["fragmento"][:220]) if x["fragmento"] else ""))
        return "\n".join(lineas)
    lista = lista[:maximo]
    largo = 600 if len(lista) <= 8 else 300
    bloques = []
    for n, x in enumerate(lista, 1):
        marcas = ["hace %d día%s hábil%s (%d naturales)" % (x["dias"], "" if x["dias"] == 1 else "s", "" if x["dias"] == 1 else "es",
                                                              x.get("dias_naturales", x["dias"])),
                  "sin leer" if not x.get("leido") else "ya leído"]
        if x.get("pide"):
            marcas.append("parece pedirte algo")
        b = ["%d. %s" % (n, x["asunto"]),
             "   Cuenta: %s · %s" % (x["grupo_nombre"], x["cuenta"]),
             "   De: %s <%s>" % (x["remitente"], x["direccion"]),
             "   Recibido: %s · %s" % (x["fecha"][:16].replace("T", " "), "; ".join(marcas))]
        if x["fragmento"]:
            b.append("   Extracto: «%s%s»" % (x["fragmento"][:largo], "…" if len(x["fragmento"]) > largo else ""))
        bloques.append("\n".join(b))
    return "\n\n".join(bloques)
