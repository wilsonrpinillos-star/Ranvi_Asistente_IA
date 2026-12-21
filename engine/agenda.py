# -*- coding: utf-8 -*-
"""Fase 2 del panel de Ranvi: agenda de hoy, documentos recientes y resumen semanal.

  * La agenda sale del Calendario del Mac (lo envía la app). Cada calendario se clasifica como «trabajo» o
    «emprendimiento» por su CUENTA (Outlook/Exchange → trabajo; Google/iCloud → emprendimiento); los festivos se ignoran.
    Las palabras que deciden cada grupo están en reglas.json → "agenda".
  * A cada reunión se le busca un documento relacionado en Documentos (por las palabras del título).
  * «Atendida»: la reunión ya se atendió (o no hace falta prepararla): sale de lo pendiente y Ranvi no avisa de ella.
    Sigue contando en el resumen semanal, porque ocurrió.
  * Recientes: lo último que cambió en Documentos, agrupado por proceso.
  * Resumen semanal (lunes a domingo): reuniones y horas por grupo, plazos, documentos organizados y trabajados.
Todo ocurre en el Mac. Solo biblioteca estándar.
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import math
import os
import time

import ranvi_core as oc
import plazos as pz

REGLAS_DEFECTO = {
    "trabajo": ["exchange", "outlook", "office", "microsoft", "institucional", "trabajo", "work"],
    "emprendimiento": ["google", "gmail", "icloud", "emprendimiento", "personal", "yahoo"],
    "ignorar": ["festivo", "holiday", "feriado", "cumpleanos", "birthday", "siri", "sugerencias"],
}
# Los dos grupos se llaman por dentro «trabajo» y «emprendimiento»; cada persona les pone el nombre que quiera
# (Ajustes → Tú y tu organización). configuracion.aplicar actualiza este diccionario.
NOMBRES = {"trabajo": "Trabajo", "emprendimiento": "Personal"}


def reglas(cfg):
    r = {k: list(v) for k, v in REGLAS_DEFECTO.items()}
    for k, v in (cfg.data.get("agenda") or {}).items():
        if k in r and isinstance(v, list):
            r[k] = [oc.norm(x) for x in v if isinstance(x, str)]
    return r


def categoria(cfg, ev, r=None):
    """'trabajo' | 'emprendimiento' | None (calendario ignorado, p. ej. festivos)."""
    r = r or reglas(cfg)
    cal, cta = oc.norm(ev.get("calendario", "")), oc.norm(ev.get("cuenta", ""))
    if any(w in cal or w in cta for w in r["ignorar"]):
        return None
    if any(w in cta for w in r["trabajo"]) or any(w in cal for w in r["trabajo"]):
        return "trabajo"
    return "emprendimiento"


def _dt(s):
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone()
    except (ValueError, AttributeError):
        return None


def eventos(cfg):
    """Eventos del Calendario ya clasificados (sin los calendarios ignorados)."""
    r = reglas(cfg)
    out = []
    for ev in pz.estado(cfg).get("calendario", []):
        cat = categoria(cfg, ev, r)
        ini = _dt(ev.get("inicio", ""))
        if cat is None or ini is None:
            continue
        fin = _dt(ev.get("fin", "")) or ini
        todo = bool(ev.get("todo_el_dia"))
        out.append({"id": ev.get("id", ""), "titulo": ev.get("titulo") or "(sin título)", "categoria": cat,
                    "grupo": NOMBRES[cat], "calendario": ev.get("calendario", ""), "cuenta": ev.get("cuenta", ""),
                    "lugar": ev.get("lugar", ""), "inicio": ini, "fin": fin, "todo_el_dia": todo,
                    "horas": 0.0 if todo else max(0.0, (fin - ini).total_seconds() / 3600)})
    out.sort(key=lambda e: (e["inicio"], e["titulo"]))
    return out


# ----------------------------------------------------------------------------- documento relacionado
def relacionado(idx, texto, minimo=2):
    """El documento de Documentos que más se parece al título de una reunión (o None)."""
    tk = set(oc.tokens(texto))
    if not tk:
        return None
    mejor = None
    for e in idx.archivos:
        if e["dup"]:
            continue
        nombre = set(oc.tokens(os.path.splitext(e["nombre"])[0]))
        carpeta = set(oc.tokens(os.path.basename(e["dir"]).replace("_", " ")))
        comunes = tk & (nombre | carpeta)
        raros = [t for t in comunes if idx.idf.get(t, 0) >= 0.6 * idx.idf_max]
        if len(comunes) < minimo and not (comunes and raros and len(tk) <= 2):
            continue
        puntos = sum(idx.idf.get(t, idx.idf_max) for t in comunes) + 0.5 * len(tk & nombre) + e["mtime"] / 1e10
        if not mejor or puntos > mejor[0]:
            mejor = (puntos, e)
    if not mejor:
        return None
    e = mejor[1]
    return {"nombre": oc.nfc(e["nombre"]), "rel": e["rel"], "dir": e["dir"]}


# ----------------------------------------------------------------------------- reuniones atendidas
def _ruta_atendidas(cfg):
    return os.path.join(os.path.dirname(cfg.ruta_estado), "agenda.json")


def atendidas(cfg):
    e = pz._leer(_ruta_atendidas(cfg), {})
    a = e.get("atendidas")
    return a if isinstance(a, dict) else {}


def clave(ev_id, inicio):
    """Un evento repetido comparte identificador en el Calendario: la clave lleva también su inicio."""
    return "%s|%s" % (str(ev_id)[:300], str(inicio)[:40])


def marcar(cfg, ev_id, inicio, accion):
    if not ev_id or not inicio:
        return {"error": "falta el evento"}
    a = atendidas(cfg)
    k = clave(ev_id, inicio)
    if accion == "atendido":
        a[k] = time.time()
    elif accion == "pendiente":
        a.pop(k, None)
    else:
        return {"error": "acción no válida"}
    a = {i: t for i, t in a.items() if time.time() - t < 60 * 86400}      # se olvida a los 60 días
    pz._escribir(_ruta_atendidas(cfg), {"atendidas": a})
    return {"ok": True}


def _ev_json(e, idx=None):
    d = {k: e[k] for k in ("id", "titulo", "categoria", "grupo", "calendario", "lugar", "todo_el_dia")}
    d["inicio"], d["fin"] = e["inicio"].isoformat(), e["fin"].isoformat()
    d["hora"] = "Todo el día" if e["todo_el_dia"] else e["inicio"].strftime("%H:%M")
    d["hora_fin"] = "" if e["todo_el_dia"] else e["fin"].strftime("%H:%M")
    d["horas"] = round(e["horas"], 2)
    if idx is not None:
        d["documento"] = relacionado(idx, e["titulo"])
    return d


# ----------------------------------------------------------------------------- agenda de hoy
def agenda(cfg, idx=None, dia: dt.date = None, ahora: dt.datetime = None):
    ahora = ahora or dt.datetime.now().astimezone()
    dia = dia or ahora.date()
    del_dia = [e for e in eventos(cfg) if e["inicio"].date() <= dia <= (e["fin"] - dt.timedelta(seconds=1)).date()]
    lista = [_ev_json(e, idx) for e in del_dia]
    hechas = atendidas(cfg)
    for d, e in zip(lista, del_dia):
        d["atendido"] = clave(d["id"], d["inicio"]) in hechas
        d["estado"] = "todo_el_dia" if e["todo_el_dia"] else ("pasado" if e["fin"] <= ahora else
                                                               "ahora" if e["inicio"] <= ahora else "proximo")
        d["minutos"] = int((e["inicio"] - ahora).total_seconds() // 60)
    activas = [d for d in lista if not d["atendido"]]
    prox = next((d for d in activas if d["estado"] in ("ahora", "proximo")), None)
    cuenta = collections.Counter(d["categoria"] for d in activas)
    return {"dia": dia.isoformat(), "eventos": lista, "proximo": prox, "total": len(lista),
            "activas": len(activas), "atendidas": len(lista) - len(activas),
            "trabajo": cuenta.get("trabajo", 0), "emprendimiento": cuenta.get("emprendimiento", 0),
            "pendientes": sum(1 for d in activas if d["estado"] in ("ahora", "proximo"))}


def proximo_aviso(cfg, idx=None, ahora: dt.datetime = None, minutos=10):
    """La reunión que empieza en los próximos `minutos` (para que Ranvi avise en el notch)."""
    ahora = ahora or dt.datetime.now().astimezone()
    hechas = atendidas(cfg)
    for e in eventos(cfg):
        if e["todo_el_dia"] or clave(e["id"], e["inicio"].isoformat()) in hechas:
            continue
        falta = (e["inicio"] - ahora).total_seconds() / 60
        if 0 <= falta <= minutos:
            d = _ev_json(e, idx)
            d["minutos"] = int(math.ceil(falta))
            return d
    return None


# ----------------------------------------------------------------------------- recientes
EXT_DOCUMENTO = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".csv", ".txt", ".rtf", ".odt", ".ods", ".odp",
                 ".pages", ".numbers", ".key", ".png", ".jpg", ".jpeg", ".heic", ".gif", ".mp4", ".mov", ".md", ".eml"}


def es_documento(e):
    """Documentos de trabajo (no código, configuraciones ni copias de seguridad de herramientas)."""
    return (not e["dup"] and os.path.splitext(e["nombre"])[1].lower() in EXT_DOCUMENTO
            and "/herramientas/" not in "/" + oc.norm(e["dir"]) + "/")


def recientes(idx, n=25):
    arch = sorted((e for e in idx.archivos if es_documento(e)), key=lambda e: -e["mtime"])[:n]
    out = []
    for e in arch:
        out.append({"nombre": oc.nfc(e["nombre"]), "rel": e["rel"], "dir": e["dir"],
                    "proceso": oc.proceso_de(e["dir"], idx.cfg) or "Documentos",
                    "fecha": dt.datetime.fromtimestamp(e["mtime"]).strftime("%Y-%m-%d %H:%M")})
    grupos = collections.OrderedDict()
    for r in out:
        grupos.setdefault(r["proceso"], []).append(r)
    return {"recientes": out, "por_proceso": [{"proceso": k, "archivos": v} for k, v in grupos.items()]}


# ----------------------------------------------------------------------------- resumen semanal
def semana(hoy: dt.date, desplazamiento=0):
    lunes = hoy - dt.timedelta(days=hoy.weekday()) + dt.timedelta(weeks=desplazamiento)
    return lunes, lunes + dt.timedelta(days=6)


def resumen_semanal(cfg, idx, escaner=None, desplazamiento=0, hoy: dt.date = None):
    hoy = hoy or dt.date.today()
    lunes, domingo = semana(hoy, desplazamiento)
    en_semana = lambda d: lunes <= d <= domingo
    # reuniones por grupo
    grupos = {}
    for cat in ("trabajo", "emprendimiento"):
        evs = [e for e in eventos(cfg) if e["categoria"] == cat and en_semana(e["inicio"].date())]
        por_dia = collections.Counter(e["inicio"].date() for e in evs)
        dia_max = max(por_dia.items(), key=lambda x: x[1]) if por_dia else None
        grupos[cat] = {"nombre": NOMBRES[cat], "eventos": len(evs), "horas": round(sum(e["horas"] for e in evs), 1),
                       "dia_mas_cargado": ({"dia": dia_max[0].isoformat(), "eventos": dia_max[1]} if dia_max else None),
                       "lista": [_ev_json(e) for e in evs][:12]}
    # plazos de la semana
    pls = [p for p in pz.listar(cfg, escaner, hoy, dias_vencidos=60, dias_futuro=60) if en_semana(dt.date.fromisoformat(p["fecha"]))]
    plazos = {"total": len(pls), "hechos": sum(1 for p in pls if p["hecho"]),
              "atendidos": sum(1 for p in pls if p.get("atendido")),
              "vencidos": sum(1 for p in pls if not p["hecho"] and p["dias"] < 0),
              "pendientes": sum(1 for p in pls if not p["hecho"] and p["dias"] >= 0),
              "por_fuente": dict(collections.Counter(p["fuente"] for p in pls)),
              "lista": [{k: p.get(k) for k in ("titulo", "fecha", "fuente", "hecho", "atendido", "habiles")} for p in pls][:12]}
    # documentos organizados por la app (lotes no deshechos) y documentos trabajados
    organizados = limpiados = 0          # «limpiados»: tandas de «Limpieza de Documentos» (se cuentan aparte)
    if os.path.isdir(cfg.dir_registro):
        for f in os.listdir(cfg.dir_registro):
            if not (f.startswith("lote_") and f.endswith(".json")):
                continue
            try:
                with open(os.path.join(cfg.dir_registro, f), encoding="utf8") as fh:
                    lote = json.load(fh)
                fecha = dt.datetime.strptime(lote["fecha"], "%Y-%m-%d %H:%M:%S").date()
            except (OSError, ValueError, KeyError):
                continue
            if en_semana(fecha):
                n = sum(1 for it in lote.get("items", []) if not it.get("deshecho"))
                if lote.get("tipo") == "limpieza":
                    limpiados += n
                else:
                    organizados += n
    trabajados = [e for e in idx.archivos if es_documento(e) and en_semana(dt.date.fromtimestamp(e["mtime"]))]
    por_proceso = collections.Counter(oc.proceso_de(e["dir"], cfg) or "Documentos" for e in trabajados)
    return {"desde": lunes.isoformat(), "hasta": domingo.isoformat(), "desplazamiento": desplazamiento,
            "grupos": grupos, "plazos": plazos, "organizados": organizados, "limpiados": limpiados,
            "documentos": {"total": len(trabajados), "por_proceso": [{"proceso": k, "n": v} for k, v in por_proceso.most_common(6)]}}


def texto_resumen(r):
    """El resumen en texto plano (para «Llevar a Claude»)."""
    L = ["Resumen de mi semana del %s al %s." % (r["desde"], r["hasta"])]
    for g in r["grupos"].values():
        L.append("%s: %d reuniones o eventos (%.1f h)." % (g["nombre"], g["eventos"], g["horas"]))
        for e in g["lista"]:
            L.append("  - %s %s · %s" % (e["inicio"][:10], e["hora"], e["titulo"]))
    p = r["plazos"]
    L.append("Plazos de la semana: %d (%d hechos o atendidos, %d pendientes, %d vencidos)." % (p["total"], p["hechos"], p["pendientes"], p["vencidos"]))
    for x in p["lista"]:
        L.append("  - %s · %s%s" % (x["fecha"], x["titulo"], " (atendido)" if x.get("atendido") else " (hecho)" if x["hecho"] else ""))
    L.append("Documentos organizados por Ranvi: %d. Documentos trabajados: %d." % (r["organizados"], r["documentos"]["total"]))
    for d in r["documentos"]["por_proceso"]:
        L.append("  - %s: %d" % (d["proceso"], d["n"]))
    return "\n".join(L)


# ----------------------------------------------------------------------------- informe semanal local (sin Claude)
CARPETA_INFORMES = "Informes semanales"
_DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
_MESES = ["", "ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def _f(iso):
    d = dt.date.fromisoformat(str(iso)[:10])
    return "%s %d %s" % (_DIAS[d.weekday()], d.day, _MESES[d.month])


def informe_markdown(r, siguiente=None):
    """Borrador del informe semanal en Markdown, con lo que Ranvi sabe. `siguiente` = el resumen de la semana que viene.
    Es un punto de partida para editar: no inventa logros ni interpreta; solo ordena los datos."""
    L = ["# Informe semanal: %s a %s" % (_f(r["desde"]), _f(r["hasta"])), "",
         "_Borrador generado por Ranvi con los datos de tu Mac (calendario, plazos y documentos). Edítalo antes de usarlo._", ""]
    p = r["plazos"]
    L += ["## Resumen", "",
          "- Reuniones y eventos: %s." % ", ".join("%d de %s (%.1f h)" % (g["eventos"], g["nombre"].lower(), g["horas"]) for g in r["grupos"].values()),
          "- Plazos de la semana: %d (%d cumplidos o atendidos, %d pendientes, %d vencidos)." % (p["total"], p["hechos"], p["pendientes"], p["vencidos"]),
          "- Documentos trabajados: %d; organizados por Ranvi: %d." % (r["documentos"]["total"], r["organizados"]), ""]
    L += ["## Logros", ""]
    hechos = [x for x in p["lista"] if x["hecho"]]
    L += ["- Plazo cumplido: %s (%s)." % (x["titulo"], _f(x["fecha"])) for x in hechos] or ["- (Escribe aquí los logros de la semana.)"]
    for d in r["documentos"]["por_proceso"]:
        L.append("- Documentos trabajados en %s: %d." % (d["proceso"], d["n"]))
    L.append("")
    for g in r["grupos"].values():
        L += ["## Reuniones: %s" % g["nombre"], ""]
        L += ["- %s · %s · %s" % (_f(e["inicio"]), e["hora"], e["titulo"]) for e in g["lista"]] or ["- Sin reuniones registradas."]
        L.append("")
    pend = [x for x in p["lista"] if not x["hecho"]]
    L += ["## Pendientes y vencidos", ""]
    L += ["- %s: %s (%s)." % (_f(x["fecha"]), x["titulo"], "vencido" if x["habiles"] is not None and x["habiles"] < 0 else "pendiente") for x in pend] or ["- Nada pendiente."]
    L.append("")
    if siguiente:
        sp = siguiente["plazos"]
        L += ["## Próxima semana (%s a %s)" % (_f(siguiente["desde"]), _f(siguiente["hasta"])), "",
              "- Reuniones y eventos: %s." % ", ".join("%d de %s" % (g["eventos"], g["nombre"].lower()) for g in siguiente["grupos"].values())]
        L += ["- Plazo: %s: %s." % (_f(x["fecha"]), x["titulo"]) for x in sp["lista"] if not x["hecho"]]
        L.append("")
    L += ["## Prioridades para la próxima semana", "", "- (Escribe aquí las prioridades.)", ""]
    return "\n".join(L)


def guardar_informe(cfg, texto, hoy: dt.date = None):
    """Guarda el informe en Documentos/Informes semanales sin sobrescribir nada. Devuelve la ruta relativa a Documentos."""
    hoy = hoy or dt.date.today()
    carpeta = os.path.join(cfg.doc, CARPETA_INFORMES)
    os.makedirs(carpeta, exist_ok=True)
    nombre = oc._unico(carpeta, "Informe_semanal_%s.md" % hoy.isoformat())
    with open(os.path.join(carpeta, nombre), "x", encoding="utf8") as fh:
        fh.write(texto)
    return os.path.join(CARPETA_INFORMES, nombre)
