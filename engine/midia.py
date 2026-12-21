# -*- coding: utf-8 -*-
"""Mi día: lo que importa hoy, de un vistazo. No tiene datos propios: reúne lo que ya calculan Plazos, Agenda,
Correos por responder, Esperando respuesta, Posponer y la vigilancia de Descargas y Escritorio.

«Lo primero» ordena por una puntuación simple y explicable (gana la más alta; a igualdad, lo que llegó antes):
    plazo vencido 100 · reunión en curso o en menos de 60 min 90 · plazo que vence hoy 80 ·
    tarea del equipo que espera tu aprobación en Agentica 65 (70 si lleva 2+ días esperando) ·
    correo por responder con 5+ días hábiles 60 · plazo que vence mañana 50 · lo pospuesto que vuelve hoy 45 ·
    correo con 3-4 días hábiles o que pide algo 40 · esperando respuesta con 5+ días hábiles 30 ·
    por organizar con 4+ horas sin decidir 20.
Lo hecho, lo atendido y lo pospuesto (hasta que vuelva) no entra.

También decide el saludo matutino del notch (un día hábil, desde la hora configurada y antes de las 18:00; la app
recuerda si ya salió).
Todo ocurre en el Mac. Claude solo entra con «Preparar mi día con Claude».
"""
from __future__ import annotations

import datetime as dt

import agenda as ag
import agentica as at
import esperando as es
import notas as nt
import plazos as pz
import respuestas as rs
import vigilancia as vg

DEFECTO = {"hora_aviso": "07:30", "hora_fin": "18:00", "max_lo_primero": 7, "solo_habiles": True, "aviso_notch": True,
           "hora_cierre": "17:30", "aviso_cierre": True}
DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre",
         "diciembre")


def config(cfg):
    c = dict(DEFECTO)
    for k, v in (cfg.data.get("mi_dia") or {}).items():
        if k in c:
            c[k] = v
    # el horario del saludo es la jornada (Ajustes → Jornada y días): un solo horario para todos los avisos
    import configuracion as cf
    c["hora_aviso"], c["hora_fin"] = cf.valor(cfg, "jornada.inicio"), cf.valor(cfg, "jornada.fin")
    return c


def saludo(ahora: dt.datetime) -> str:
    return "Buenos días" if ahora.hour < 12 else "Buenas tardes" if ahora.hour < 19 else "Buenas noches"


def fecha_larga(d: dt.date) -> str:
    return "%s %d de %s" % (DIAS[d.weekday()], d.day, MESES[d.month - 1])


def _dias(n):
    return "%d día%s hábil%s" % (n, "" if n == 1 else "s", "" if n == 1 else "es")


def _hora(c, clave, defecto):
    try:
        h, m = str(c[clave]).split(":")
        return dt.time(int(h), int(m))
    except (ValueError, TypeError):
        return defecto


# ----------------------------------------------------------------------------- lo primero
def _candidatos(plazos, reuniones, correos, cfg_correos, esperando, org, notas=(), aprobar=(), ahora=None):
    out = []

    def poner(tipo, puntos, etiqueta, titulo, detalle, orden, datos, motivo=""):
        out.append({"tipo": tipo, "puntos": puntos, "etiqueta": etiqueta, "titulo": titulo, "detalle": detalle,
                    "orden": orden, "id": datos.get("id", ""), "motivo": motivo, "datos": datos})

    for p in plazos:
        if p["dias"] < 0:
            pts, et = 100, "Vencido hace %d día%s" % (-p["dias"], "" if p["dias"] == -1 else "s")
        elif p["dias"] == 0:
            pts, et = 80, "Vence HOY"
        elif p["habiles"] == 1:
            pts, et = 50, "Vence mañana"
        else:
            pts, et = 0, "Vence el %s" % p["fecha"]
        if p.get("vuelve_hoy") and pts < 45:
            pts, et = 45, "Volvió de posponer · " + et.lower()
        if pts:
            poner("plazo", pts, et, p["titulo"], ("%s · %s" % (p.get("motivo", ""), p.get("donde", ""))).strip(" ·"),
                  p.get("llegada") or p["fecha"], p)
    for e in reuniones:
        if e["atendido"] or e["todo_el_dia"]:
            continue
        if e["estado"] == "ahora":
            poner("reunion", 90, "Ahora · hasta las %s" % e["hora_fin"], e["titulo"], e.get("lugar", ""), e["inicio"], e)
        elif e["estado"] == "proximo" and e["minutos"] < 60:
            poner("reunion", 90, "%s · en %d min" % (e["hora"], max(0, e["minutos"])), e["titulo"], e.get("lugar", ""),
                  e["inicio"], e)
    aviso_c = int(cfg_correos["dias_aviso"])
    for c in correos:
        if c["dias"] >= 5:
            pts = 60
        elif c.get("vuelve_hoy"):
            pts = 45
        elif c["dias"] >= aviso_c or c["pide"]:
            pts = 40
        else:
            continue
        et = "%s espera respuesta hace %s" % (c["remitente"], _dias(c["dias"])) if c["dias"] else "%s pide algo" % c["remitente"]
        if c.get("vuelve_hoy") and pts == 45:
            et = "Volvió de posponer · " + et
        poner("correo", pts, et, c["asunto"], c["cuenta"], c["fecha"], c)
    for x in esperando:
        if x.get("vuelve_hoy"):
            pts = 45
        elif x["largo"]:
            pts = 30
        else:
            continue
        et = "Esperas respuesta de %s hace %s" % (x["destinatarios"] or "otros", _dias(x["dias"]))
        if pts == 45:
            et = "Volvió de posponer · " + et
        poner("esperando", pts, et, x["asunto"], x["cuenta"], x["fecha"], x)
    for x in notas:                       # recordatorios y seguimientos de tareas que tocan hoy (o se quedaron sin validar)
        if not x["vence"]:
            continue
        pts = 55 if x["atrasada"] else 45
        quien = (" · %s" % x["persona"]["nombre"]) if x.get("persona") else ""
        poner("nota", pts, x["etiqueta"] + quien, x["titulo"], "", x.get("fecha", "") + (x.get("hora") or ""), x)
    for x in aprobar:                     # Agentica: entregas del equipo que esperan tu visto bueno
        desde = at._fecha(x.get("desde")) if x.get("desde") else None
        dias = (ahora - desde).days if (desde and ahora) else 0
        et = "Espera tu aprobación" + (" hace %d días" % dias if dias >= 2 else "")
        poner("aprobar", 70 if dias >= 2 else 65, et + (" · %s" % x["principal"] if x.get("principal") else ""),
              x["titulo"], x.get("categoria_nombre", ""), x.get("desde") or x.get("vence", ""), x)
    if org.get("total") and org.get("mas_antiguo_h", 0) >= max(4, org.get("horas_aviso", 4)):
        n = org["total"]
        poner("organizar", 20, "Por organizar hace %d h" % int(org["mas_antiguo_h"]),
              "%d archivo%s en Descargas o Escritorio" % (n, "" if n == 1 else "s"), "", "9999", {"id": "organizar"})
    out.sort(key=lambda x: (-x["puntos"], x["orden"]))
    return out


# ----------------------------------------------------------------------------- tablero
def hoy(cfg, escaner=None, idx=None, ahora: dt.datetime = None, org=None):
    """Todo lo de hoy: saludo, «Lo primero», bloques resumen y el texto para «Preparar mi día con Claude».
    `org` (resumen de la vigilancia) se puede pasar ya calculado; si no, se calcula."""
    ahora = ahora or dt.datetime.now().astimezone()
    d = ahora.date()
    c = config(cfg)
    pze = pz.estado(cfg)
    plazos = [p for p in pz.listar(cfg, escaner, d) if not p["hecho"] and not p["pospuesto"]]
    agenda = ag.agenda(cfg, idx, d, ahora)
    rse = rs.estado(cfg)
    correos = rs.listar(cfg, d)
    esperando = es.listar(cfg, d)
    if org is None:
        try:
            org = vg.resumen(cfg)
        except OSError:
            org = {}
    notas = nt.listar(cfg, d)
    equipo = at.para_mi_dia(cfg, ahora)
    cands = _candidatos(plazos, agenda["eventos"], correos, rs.config(cfg), esperando, org, notas, equipo["aprobar"], ahora)
    lo_primero = cands[:max(1, int(c["max_lo_primero"]))]
    for x in lo_primero:
        x.pop("orden", None)
    vencidos = sum(1 for p in plazos if p["dias"] < 0)
    hoy_ = sum(1 for p in plazos if p["dias"] == 0)
    manana = sum(1 for p in plazos if p["dias"] > 0 and p["habiles"] == 1)
    activas = [e for e in agenda["eventos"] if not e["atendido"] and not e["todo_el_dia"]]     # reuniones, no tareas
    prox = agenda["proximo"]
    vuelven = ([("plazo", p["titulo"]) for p in plazos if p.get("vuelve_hoy")]
               + [("correo", x["asunto"]) for x in correos if x.get("vuelve_hoy")]
               + [("esperando", x["asunto"]) for x in esperando if x.get("vuelve_hoy")])
    correo_rev = rse.get("actualizado")
    bloques = {
        "reuniones": {"total": len(activas), "pendientes": agenda["pendientes"], "atendidas": agenda["atendidas"],
                      "proximo": ("%s %s" % ("ahora" if prox["estado"] == "ahora" else prox["hora"], prox["titulo"])) if prox else "",
                      "sin_datos": not pze.get("actualizado_calendario") and not pze.get("calendario")},
        "plazos": {"vencidos": vencidos, "hoy": hoy_, "manana": manana, "pendientes": len(plazos)},
        "correos": {"pendientes": len(correos), "atrasados": sum(1 for x in correos if x["dias"] >= int(rs.config(cfg)["dias_aviso"])),
                    "sin_datos": not correo_rev},
        "esperando": {"pendientes": len(esperando), "largos": sum(1 for x in esperando if x["largo"]),
                      "dias_largo": int(es.config(cfg)["dias_largo"]), "sin_datos": not correo_rev},
        "vuelven_hoy": {"total": len(vuelven), "titulos": [t for _, t in vuelven][:5]},
        "organizar": {"total": int(org.get("total", 0) or 0), "horas": round(float(org.get("mas_antiguo_h", 0) or 0), 1)},
        "notas": {"para_hoy": sum(1 for x in notas if x["vence"]), "atrasadas": sum(1 for x in notas if x["atrasada"]),
                  "abiertas": len(notas)},
        "equipo": dict(equipo["cifras"], conectado=equipo["conectado"], problema=equipo.get("problema", "")),
    }
    r = {"saludo": saludo(ahora), "fecha": d.isoformat(), "fecha_larga": fecha_larga(d), "habil": pz.es_habil(d),
         "lo_primero": lo_primero, "mas": max(0, len(cands) - len(lo_primero)), "bloques": bloques,
         "correo_revisado": correo_rev,
         "correo_hoy": bool(correo_rev and dt.datetime.fromtimestamp(correo_rev).astimezone().date() == d)}
    r["texto_claude"] = texto_para_claude(r, activas)
    if equipo["conectado"]:
        r["texto_claude"] += "\n" + at.texto_para_claude(equipo)
    return r


def texto_para_claude(r, reuniones):
    b = r["bloques"]
    lineas = ["Hoy es %s." % r["fecha_larga"], "", "Lo primero (ya ordenado por urgencia):"]
    lineas += ["- %s: %s%s" % (x["etiqueta"], x["titulo"], (" (%s)" % x["detalle"]) if x["detalle"] else "")
               for x in r["lo_primero"]] or ["- Nada urgente."]
    lineas += ["", "Reuniones de hoy (%d):" % len(reuniones)]
    lineas += ["- %s%s · %s%s" % (e["hora"], ("–" + e["hora_fin"]) if e["hora_fin"] else "", e["titulo"],
                                   (" (%s)" % e["lugar"]) if e.get("lugar") else "") for e in reuniones] or ["- Ninguna."]
    p = b["plazos"]
    lineas += ["", "Plazos: %d vencidos, %d para hoy, %d para mañana (%d pendientes en total)." % (
        p["vencidos"], p["hoy"], p["manana"], p["pendientes"])]
    co, ep = b["correos"], b["esperando"]
    lineas.append("Correos por responder: %s." % ("aún sin revisar" if co["sin_datos"] else
                                                  "%d (%d con días esperando)" % (co["pendientes"], co["atrasados"])))
    lineas.append("Esperando respuesta de otros: %s." % ("aún sin revisar" if ep["sin_datos"] else
                                                         "%d (%d con %d+ días)" % (ep["pendientes"], ep["largos"], ep["dias_largo"])))
    if b["vuelven_hoy"]["total"]:
        lineas.append("Vuelve hoy (lo había pospuesto): %s." % "; ".join(b["vuelven_hoy"]["titulos"]))
    nb = b.get("notas") or {}
    if nb.get("para_hoy"):
        lineas.append("Recordatorios y seguimientos de mis notas para hoy: %d (%d sin validar de días anteriores)." % (
            nb["para_hoy"], nb["atrasadas"]))
    if b["organizar"]["total"]:
        lineas.append("Archivos por organizar en Descargas o Escritorio: %d." % b["organizar"]["total"])
    return "\n".join(lineas)


# ----------------------------------------------------------------------------- saludo del notch
def aviso(cfg, escaner=None, ahora: dt.datetime = None, org=None):
    """¿Toca el saludo matutino? La app recuerda si ya salió hoy; aquí solo se mira el día, la hora y la configuración."""
    ahora = ahora or dt.datetime.now().astimezone()
    c = config(cfg)
    d = ahora.date()
    base = {"activo": bool(c["aviso_notch"]), "mostrar": False, "fecha": d.isoformat(), "lunes": d.weekday() == 0}
    if not c["aviso_notch"]:
        return base
    import configuracion as cf
    if c["solo_habiles"] and not cf.dia_de_jornada(cfg, d):
        return base
    if not _hora(c, "hora_aviso", dt.time(7, 30)) <= ahora.time() < _hora(c, "hora_fin", dt.time(18, 0)):
        return base                              # antes de la hora o ya de tarde: ese día no saluda
    r = hoy(cfg, escaner, None, ahora, org=org)
    b = r["bloques"]
    partes = []
    p = b["plazos"]
    if p["vencidos"]:
        partes.append("%d plazo%s vencido%s" % (p["vencidos"], "" if p["vencidos"] == 1 else "s", "" if p["vencidos"] == 1 else "s"))
    if p["hoy"]:
        partes.append("%d plazo%s para hoy" % (p["hoy"], "" if p["hoy"] == 1 else "s"))
    reu = b["reuniones"]
    if reu["pendientes"]:
        primera = next((e for e in ag.agenda(cfg, None, d, ahora)["eventos"]
                        if not e["atendido"] and e["estado"] in ("ahora", "proximo") and not e["todo_el_dia"]), None)
        partes.append("%d reuni%s%s" % (reu["pendientes"], "ón" if reu["pendientes"] == 1 else "ones",
                                         (" (la primera a las %s)" % primera["hora"]) if primera else ""))
    co = b["correos"]
    if co["atrasados"]:
        partes.append("%d correo%s que lleva%s días esperando" % (co["atrasados"], "" if co["atrasados"] == 1 else "s",
                                                                  "" if co["atrasados"] == 1 else "n"))
    eq = b.get("equipo") or {}
    if eq.get("aprobar"):
        partes.append("%d entrega%s del equipo por aprobar" % (eq["aprobar"], "" if eq["aprobar"] == 1 else "s"))
    nb = b["notas"]
    if nb["para_hoy"]:
        partes.append("%d recordatorio%s de tus notas" % (nb["para_hoy"], "" if nb["para_hoy"] == 1 else "s"))
    ep = b["esperando"]
    if ep["largos"]:
        partes.append("%d respuesta%s que esperas hace %d+ días" % (ep["largos"], "" if ep["largos"] == 1 else "s", ep["dias_largo"]))
    if len(partes) > 1:
        texto = ", ".join(partes[:-1]) + " y " + partes[-1]
    else:
        texto = partes[0] if partes else "hoy no tienes nada urgente"
    base.update({"mostrar": True, "titulo": "%s: %s" % (r["saludo"], fecha_larga(d)),
                 "detalle": texto[0].upper() + texto[1:] + ".", "lo_primero": len(r["lo_primero"])})
    return base


# ----------------------------------------------------------------------------- cierre del día
def cierre(cfg, escaner=None, ahora: dt.datetime = None):
    """¿Toca el cierre del día (17:30 por defecto, hasta 2 h después, días hábiles)? Qué quedó sin hacer y qué viene.
    Solo informa: lo único que se puede mover con un clic son las notas con recordatorio de hoy (pasan al siguiente día hábil)."""
    ahora = ahora or dt.datetime.now().astimezone()
    c = config(cfg)
    d = ahora.date()
    base = {"mostrar": False, "fecha": d.isoformat(), "posponibles": 0}
    if not c.get("aviso_cierre", True):
        return base
    import configuracion as cf
    if c["solo_habiles"] and not cf.dia_de_jornada(cfg, d):
        return base
    ini = _hora(c, "hora_cierre", dt.time(17, 30))
    if not ini <= ahora.time() < (dt.datetime.combine(d, ini) + dt.timedelta(hours=2)).time():
        return base
    plazos = [p for p in pz.listar(cfg, escaner, d) if p["estado"] == "pendiente"]
    hoy_p = [p for p in plazos if p["dias"] == 0]
    vencidos = [p for p in plazos if p["dias"] < 0]
    notas = [x for x in nt.listar(cfg, d) if x["vence"] and x["tipo"] in ("recordatorio", "tarea")]
    if not (hoy_p or vencidos or notas):
        return base                              # nada quedó pendiente: no se interrumpe
    sig = pz.sumar_habiles(d, 1)
    manana_p = [p for p in plazos if p["fecha"] == sig.isoformat()]
    reuniones = ag.agenda(cfg, None, sig, ahora)["activas"]
    quedo = []
    if hoy_p:
        quedo.append("%d plazo%s que vencía%s hoy" % (len(hoy_p), "" if len(hoy_p) == 1 else "s", "" if len(hoy_p) == 1 else "n"))
    if vencidos:
        quedo.append("%d vencido%s" % (len(vencidos), "" if len(vencidos) == 1 else "s"))
    if notas:
        quedo.append("%d recordatorio%s de tus notas" % (len(notas), "" if len(notas) == 1 else "s"))
    viene = []
    if manana_p:
        viene.append("%d plazo%s" % (len(manana_p), "" if len(manana_p) == 1 else "s"))
    if reuniones:
        viene.append("%d reuni%s" % (reuniones, "ón" if reuniones == 1 else "ones"))
    detalle = "Quedó sin hacer: " + ", ".join(quedo) + "."
    detalle += " Para %s: %s." % ("mañana" if (sig - d).days == 1 else "el siguiente día hábil", " y ".join(viene)) if viene else ""
    base.update({"mostrar": True, "titulo": "Cierre del día", "detalle": detalle, "posponibles": len(notas)})
    return base


def posponer_notas_de_hoy(cfg, hoy: dt.date = None):
    """«Pasar a mañana»: las notas con recordatorio de hoy (o atrasadas) pasan al siguiente día hábil. Nada más cambia."""
    hoy = hoy or dt.date.today()
    n = 0
    for x in nt.listar(cfg, hoy):
        if x["vence"] and x["tipo"] in ("recordatorio", "tarea") and "ok" in nt.marcar(cfg, x["id"], "posponer", "manana", None, hoy):
            n += 1
    return {"ok": True, "pospuestas": n}
