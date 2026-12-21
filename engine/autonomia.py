# -*- coding: utf-8 -*-
"""Autonomía gradual por regla: Ranvi ofrece organizar SOLO lo que una regla ya acertó varias veces seguidas.

- Oferta: una regla cuyos últimos 5 o más archivos (de al menos 3 tandas distintas) terminaron en su carpeta, sin que
  tú los movieras a otra. Se calcula con las tandas ya aplicadas; no se guarda nada nuevo para eso.
- Autorizar es una decisión tuya, por regla. Solo entonces Ranvi mueve, él solo, los archivos NUEVOS que esa regla
  reconoce (no versiones, no repetidos, no carpetas), con la misma validación de siempre (nunca borra ni sobrescribe)
  y los deja en una tanda «automatico» que se puede deshacer desde el aviso o desde «Historial de tandas».
- Si cambias el patrón o la carpeta de la regla, la autorización se pierde y hay que darla de nuevo.
- Con la vigilancia en pausa o «No molestar» no se mueve nada.
"""
from __future__ import annotations

import hashlib
import json
import os
import time

import almacen as al
import ranvi_core as oc

RACHA_MINIMA = 5
TANDAS_MINIMAS = 3
EDAD_MINIMA_SEG = 300


def _ruta(cfg):
    return os.path.join(os.path.dirname(cfg.ruta_estado), "autonomia.json")


def estado(cfg):
    e = al.leer(_ruta(cfg), {})
    if not isinstance(e, dict) or not isinstance(e.get("reglas"), dict):
        e = {"reglas": {}}
    return e


def _guardar(cfg, e):
    al.escribir(_ruta(cfg), e, indent=1)


def _reglas(cfg):
    return {r["nombre"]: r for r in cfg.data.get("reglas", []) if isinstance(r, dict) and r.get("nombre")}


def _huella(r):
    return hashlib.sha1(("%s|%s" % (r.get("patron", ""), r.get("destino", ""))).encode("utf8")).hexdigest()[:16]


def _lotes_revisados(cfg):
    """Tandas que tú revisaste (organizar y soltar), de la más antigua a la más reciente."""
    out = []
    if os.path.isdir(cfg.dir_registro):
        for f in sorted(os.listdir(cfg.dir_registro)):
            if f.startswith("lote_") and f.endswith(".json"):
                try:
                    with open(os.path.join(cfg.dir_registro, f), encoding="utf8") as fh:
                        d = json.load(fh)
                except (OSError, ValueError):
                    continue
                if d.get("tipo", "organizar") in ("organizar", "soltado") and d.get("estado") in ("aplicado", "parcial"):
                    out.append(d)
    return out


def rachas(cfg):
    """{regla: {"racha": n, "tandas": k}}: archivos seguidos, hasta hoy, que la regla reconoció y que quedaron en su carpeta."""
    resultados = {}                      # regla -> [(lote_id, acepto)]
    for lote in _lotes_revisados(cfg):
        for it in lote.get("items", []):
            r = oc._regla(cfg, os.path.basename(it.get("src", "")))
            if not r:
                continue
            real, err = oc.validar_destino(cfg, r[1])
            if err:
                continue
            carpeta = oc.norm(os.path.dirname(it.get("dst_rel", ""))).strip("/")
            destino = oc.norm(real).strip("/")
            resultados.setdefault(r[0], []).append((lote["id"], carpeta == destino or carpeta.startswith(destino + "/")))
    salida = {}
    for nombre, lista in resultados.items():
        n, tandas = 0, set()
        for lote_id, acepto in reversed(lista):
            if not acepto:
                break
            n += 1
            tandas.add(lote_id)
        salida[nombre] = {"racha": n, "tandas": len(tandas)}
    return salida


def panel(cfg):
    e, reglas, rach = estado(cfg), _reglas(cfg), rachas(cfg)
    ofertas, autorizadas = [], []
    for nombre, r in reglas.items():
        x = e["reglas"].get(nombre, {})
        if x.get("autorizada"):
            autorizadas.append({"regla": nombre, "destino": r.get("destino", ""), "desde": x["autorizada"],
                                "vigente": x.get("huella") == _huella(r)})
        elif not x.get("rechazada"):
            k = rach.get(nombre, {})
            if k.get("racha", 0) >= RACHA_MINIMA and k.get("tandas", 0) >= TANDAS_MINIMAS:
                ofertas.append({"regla": nombre, "destino": r.get("destino", ""), "racha": k["racha"]})
    return {"ofertas": ofertas, "autorizadas": autorizadas, "racha_minima": RACHA_MINIMA}


def decidir(cfg, regla, decision, ahora=None):
    ahora = ahora if ahora is not None else time.time()
    reglas = _reglas(cfg)
    if regla not in reglas:
        return {"error": "No encuentro esa regla."}
    e = estado(cfg)
    x = e["reglas"].setdefault(regla, {})
    if decision == "si":
        if not any(o["regla"] == regla for o in panel(cfg)["ofertas"]) and not x.get("autorizada"):
            return {"error": "Esa regla aún no tiene suficientes aciertos seguidos."}
        x.update({"autorizada": ahora, "huella": _huella(reglas[regla]), "rechazada": None})
    elif decision == "no":
        x.update({"rechazada": ahora, "autorizada": None})
    elif decision == "quitar":
        x.update({"autorizada": None, "rechazada": ahora})
    else:
        return {"error": "Decisión no válida."}
    _guardar(cfg, e)
    return {"ok": True}


def ejecutar(cfg, ahora=None, activa=True):
    """Organiza solo, con las reglas autorizadas y vigentes, los archivos nuevos de Descargas y Escritorio."""
    ahora = ahora if ahora is not None else time.time()
    vacio = {"movidos": 0, "lote": None, "reglas": {}}
    if not activa or not cfg.vig.get("activa", True):
        return vacio
    e, reglas = estado(cfg), _reglas(cfg)
    vigentes = {n for n, x in e["reglas"].items() if x.get("autorizada") and n in reglas and x.get("huella") == _huella(reglas[n])}
    if not vigentes:
        return vacio
    res = oc.escanear(cfg, None)
    if "error" in res:
        return vacio
    import vigilancia as vg
    descartados = vg.cargar_estado(cfg).get("descartados", {})
    items, por_regla = [], {}
    for f in res["filas"]:
        if f["estado"] != "nuevo" or f["confianza"] != "alta" or not f["marcado"]:
            continue
        r = oc._regla(cfg, f["nombre"])
        if not r or r[0] not in vigentes:
            continue
        real, err = oc.validar_destino(cfg, r[1])
        if err or oc.nfc(real) != f["destino"]:
            continue                                         # otra regla o paso decidió la carpeta: no es de esta regla
        ruta = os.path.join(cfg.origenes[f["origen"]], f["nombre"])
        try:
            st = os.lstat(ruta)
        except OSError:
            continue
        if os.path.isdir(ruta) or os.path.islink(ruta) or ahora - st.st_mtime < max(EDAD_MINIMA_SEG, cfg.edad_min * 60):
            continue                                         # solo archivos que ya no se están bajando ni copiando
        if "%s/%s|%d" % (f["origen"], f["nombre"], st.st_ino) in descartados:
            continue                                         # «Dejar aquí»: respetado
        items.append({"origen": f["origen"], "nombre": f["nombre"], "destino": f["destino"], "nombre_final": f["nombre_final"]})
        por_regla[r[0]] = por_regla.get(r[0], 0) + 1
    if not items:
        return vacio
    r = oc.aplicar(cfg, items, tipo="automatico")
    movidos = r["movidos"]
    return {"movidos": movidos, "lote": r["lote"], "reglas": por_regla if movidos else {}}
