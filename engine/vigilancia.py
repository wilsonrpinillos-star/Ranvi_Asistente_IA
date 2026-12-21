# -*- coding: utf-8 -*-
"""Vigilancia de Descargas y Escritorio.

La app (la isla del notch) consulta esto al instante cuando cambia Descargas o el Escritorio (y cada 30 s por si acaso). Aquí se decide:
  * qué archivos cuentan como «pendientes» (los que la app proponía organizar y que nadie ha decidido);
  * desde cuándo están ahí (primera vez que se vieron; si ya estaban, se estima con la fecha de cambio de estado);
  * el nivel de aviso:  tranquilo | aviso (varios archivos) | pregunta (varios y ≥ N horas sin decidir) | pospuesto | desactivada;
  * qué hacer tras la aprobación: organizar lo que tiene carpeta clara en Documentos y dejar lo dudoso para revisar.

Nada se mueve aquí sin que el usuario haya aprobado explícitamente (organizar_seguros se llama solo desde el botón de aprobar).
Solo biblioteca estándar.
"""
from __future__ import annotations

import os
import time

import almacen as al
import ranvi_core as oc


# ----------------------------------------------------------------------------- estado persistente
def _estado_vacio():
    return {"version": 1, "vistos": {}, "descartados": {}, "posponer_hasta": 0}


def cargar_estado(cfg):
    d = al.leer(cfg.ruta_estado, None)
    if not isinstance(d, dict):
        return _estado_vacio()
    for k, val in _estado_vacio().items():
        d.setdefault(k, val)
    return d


def guardar_estado(cfg, est):
    al.escribir(cfg.ruta_estado, est, indent=1)    # si no se puede guardar queda en ranvi.log y la app sigue


# ----------------------------------------------------------------------------- candidatos (barato: sin leer contenido)
def _tiene_archivos(path, tope=4000):
    n = 0
    for r, d, f in os.walk(path):
        d[:] = [x for x in d if not x.startswith(".")]
        for x in f:
            if not x.startswith("."):
                return True
            n += 1
        if n > tope:
            break
    return False


def candidatos(cfg):
    """(lista, sin_permiso). Solo lista y consulta fechas; no calcula contenidos."""
    out, sin_permiso = [], []
    for clave, base in cfg.origenes.items():
        if not os.path.isdir(base):
            continue
        try:
            nombres = os.listdir(base)
        except PermissionError:
            sin_permiso.append(clave)
            continue
        except OSError:
            continue
        for nombre in nombres:
            if cfg.ignorar(nombre):
                continue
            p = os.path.join(base, nombre)
            try:
                st = os.lstat(p)
            except OSError:
                continue
            if os.path.islink(p):
                continue
            es_dir = os.path.isdir(p)
            if es_dir and not _tiene_archivos(p):
                continue
            out.append({"origen": clave, "nombre": nombre, "carpeta": es_dir, "ino": st.st_ino,
                        "ctime": st.st_ctime, "mtime": st.st_mtime})
    return out, sin_permiso


def _clave(c):
    return "%s/%s|%d" % (c["origen"], c["nombre"], c["ino"])


# ----------------------------------------------------------------------------- evaluación (función pura: se prueba con relojes falsos)
def evaluar(cfg, cands, est, ahora=None, sin_permiso=None):
    ahora = ahora if ahora is not None else time.time()
    v = cfg.vig
    vistos_prev, desc = est.get("vistos", {}), est.get("descartados", {})
    vistos, pend = {}, []
    for c in cands:
        k = _clave(c)
        primera = vistos_prev.get(k)
        if primera is None:
            primera = min(ahora, c["ctime"])      # ya estaba: se estima por su último cambio de estado
        vistos[k] = primera
        if k in desc:
            continue
        edad = ahora - primera
        # recién llegado: se da un respiro de 5 s; y si se modificó hace muy poco, puede seguir bajándose o copiándose
        if edad < 5 or (ahora - c["mtime"]) < cfg.edad_min * 60:
            continue
        pend.append({"clave": k, "origen": c["origen"], "nombre": c["nombre"], "edad_h": edad / 3600.0})
    est["vistos"] = vistos
    est["descartados"] = {k: t for k, t in desc.items() if k in vistos}

    n = len(pend)
    viejo = max([p["edad_h"] for p in pend], default=0.0)
    if not v["activa"]:
        nivel = "desactivada"
    elif n < v["min_archivos"]:
        nivel = "tranquilo"
    elif ahora < est.get("posponer_hasta", 0):
        nivel = "pospuesto"
    elif viejo >= v["horas_aviso"]:
        nivel = "pregunta"
    else:
        nivel = "aviso"
    por = {k: sum(1 for p in pend if p["origen"] == k) for k in cfg.origenes}
    return {"nivel": nivel, "total": n, "por_origen": por, "mas_antiguo_h": round(viejo, 2),
            "horas_aviso": v["horas_aviso"], "min_archivos": v["min_archivos"],
            "posponer_hasta": est.get("posponer_hasta", 0), "sin_permiso": sin_permiso or [],
            "personaje": v.get("personaje", "Ranvi"), "mostrar_siempre": bool(v.get("mostrar_siempre", True)), "revisar_cada_segundos": v["revisar_cada_segundos"],
            "recordar_minutos": v["recordar_minutos"], "pendientes": pend}


def propuestas(cfg, pendientes, tope=4):
    """A qué carpeta de Documentos iría cada pendiente (misma lógica que la ventana: versiones, reglas, parecido)."""
    if not pendientes:
        return []
    res = oc.escanear(cfg, None)
    if "error" in res:
        return []
    claves = {(p["origen"], p["nombre"]) for p in pendientes}
    out = []
    for f in res["filas"]:
        if (f["origen"], f["nombre"]) not in claves:
            continue
        seguro = f["confianza"] in ("alta", "media") and f["marcado"]
        out.append({"nombre": f["nombre"], "destino": f["destino"], "confianza": f["confianza"], "seguro": seguro})
    out.sort(key=lambda x: (not x["seguro"], oc.norm(x["nombre"])))
    return out[:tope]


def resumen(cfg, ahora=None):
    est = cargar_estado(cfg)
    cands, sp = candidatos(cfg)
    r = evaluar(cfg, cands, est, ahora, sp)
    guardar_estado(cfg, est)
    try:
        r["propuestas"] = propuestas(cfg, r["pendientes"])
    except OSError:
        r["propuestas"] = []
    r.pop("pendientes", None)
    return r


# ----------------------------------------------------------------------------- acciones del usuario
def posponer(cfg, minutos=None, ahora=None):
    ahora = ahora if ahora is not None else time.time()
    m = int(minutos) if minutos else cfg.vig["recordar_minutos"]
    est = cargar_estado(cfg)
    est["posponer_hasta"] = ahora + max(1, min(1440, m)) * 60
    guardar_estado(cfg, est)
    return {"ok": True, "posponer_hasta": est["posponer_hasta"]}


def descartar(cfg, ahora=None):
    """«Dejar aquí»: estos archivos ya no cuentan para los avisos (siguen donde están)."""
    ahora = ahora if ahora is not None else time.time()
    est = cargar_estado(cfg)
    cands, sp = candidatos(cfg)
    r = evaluar(cfg, cands, est, ahora, sp)
    for p in r["pendientes"]:
        est["descartados"][p["clave"]] = ahora
    guardar_estado(cfg, est)
    return {"ok": True, "descartados": len(r["pendientes"])}


def reiniciar_descartados(cfg):
    est = cargar_estado(cfg)
    n = len(est.get("descartados", {}))
    est["descartados"] = {}
    est["posponer_hasta"] = 0
    guardar_estado(cfg, est)
    return {"ok": True, "reiniciados": n}


def organizar_seguros(cfg, ahora=None):
    """Se llama SOLO tras la aprobación del usuario. Mueve lo que tiene carpeta clara en Documentos (reglas, versiones,
    repetidos o parecido con lo ya organizado); lo dudoso (sin destino claro, recientes, descartados) se queda para revisar."""
    res = oc.escanear(cfg, None)
    if "error" in res:
        return res
    est = cargar_estado(cfg)
    desc = est.get("descartados", {})
    seguros, a_revisar, dejados = [], 0, 0
    for f in res["filas"]:
        ruta = os.path.join(cfg.origenes[f["origen"]], f["nombre"])
        try:
            st = os.lstat(ruta)
        except OSError:
            continue
        if "%s/%s|%d" % (f["origen"], f["nombre"], st.st_ino) in desc:
            dejados += 1
            continue
        if f["estado"] in ("nuevo", "identico", "version") and f["confianza"] in ("alta", "media") and f["marcado"]:
            seguros.append({"origen": f["origen"], "nombre": f["nombre"], "destino": f["destino"],
                            "nombre_final": f["nombre_final"]})
        else:
            a_revisar += 1
    if not seguros:
        return {"movidos": 0, "a_revisar": a_revisar, "dejados": dejados, "lote": None, "resultados": []}
    r = oc.aplicar(cfg, seguros)
    return {"movidos": r["movidos"], "a_revisar": a_revisar, "dejados": dejados, "lote": r["lote"],
            "resultados": [x for x in r["resultados"] if x["estado"] != "movido"]}
