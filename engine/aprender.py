# -*- coding: utf-8 -*-
"""Ajustes en contexto y aprender de tus acciones (Ajustes y reglas, fase 4).

- Uso de las reglas: se calcula con las tandas ya organizadas (lotes de _Registros), sin guardar nada nuevo. Una regla
  «se usó» cuando un archivo que reconoce terminó en su carpeta.
- Comprobación de reglas: destinos no permitidos, patrones rotos, palabras que siempre gana otra regla anterior,
  reglas que guardan en la misma carpeta, carpetas que aún no existen y reglas sin uso en N días.
- Propuestas: cuando eliges otra carpeta para un archivo, Ranvi propone una regla (tú decides si se crea).
Nada se cambia sin que lo confirmes en la ventana.
"""
import datetime as dt
import json
import os
import re

import configuracion as cf
import editor_reglas as er
import ranvi_core as oc

_VACIAS = {"de", "del", "la", "las", "el", "los", "y", "e", "en", "para", "por", "con", "al", "un", "una", "uno", "the",
           "and", "for", "final", "copia", "copy", "borrador", "nuevo", "nueva", "version", "ult", "vs", "documento",
           "archivo", "doc", "docx", "pdf", "xlsx", "img", "image", "imagen", "scan", "escaneo", "sin", "titulo"}


def _rx(patron):
    try:
        return re.compile(patron, re.I)
    except re.error:
        return None


def _coincide(rx, nombre):
    n = oc.norm(nombre)
    return bool(rx.search(n) or rx.search(re.sub(r"[_\-.]+", " ", n)))


# ----------------------------------------------------------------------------- uso de las reglas
def _lotes(cfg):
    if not os.path.isdir(cfg.dir_registro):
        return
    for f in sorted(os.listdir(cfg.dir_registro)):
        if not (f.startswith("lote_") and f.endswith(".json")):
            continue
        try:
            with open(os.path.join(cfg.dir_registro, f), encoding="utf8") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            continue
        if d.get("tipo", "organizar") in ("organizar", "soltado", "automatico") and d.get("estado") in ("aplicado", "parcial"):
            yield d


def uso_reglas(cfg):
    """{"desde": "AAAA-MM-DD" (la tanda más antigua) o None, "uso": {regla: {"n", "ultima"}}}."""
    reglas = [(r["nombre"], _rx(r.get("patron", "")), oc.norm(oc.resolver_dir(cfg, r.get("destino", "")) or "").strip("/"))
              for r in cfg.data.get("reglas", [])]
    reglas = [x for x in reglas if x[1] is not None]
    uso, desde = {}, None
    for lote in _lotes(cfg):
        dia = str(lote.get("fecha", ""))[:10]
        desde = min(desde or dia, dia)
        for it in lote.get("items", []):
            nombre = os.path.basename(it.get("src", ""))
            carpeta = oc.norm(os.path.dirname(it.get("dst_rel", ""))).strip("/")
            for nom, rx, dest in reglas:
                if dest and (carpeta == dest or carpeta.startswith(dest + "/")) and _coincide(rx, nombre):
                    u = uso.setdefault(nom, {"n": 0, "ultima": ""})
                    u["n"] += 1
                    u["ultima"] = max(u["ultima"], dia)
                    break
    return {"desde": desde, "uso": uso}


# ----------------------------------------------------------------------------- comprobación
def comprobar(cfg, carpetas=None, hoy=None):
    """Lista de avisos sobre las reglas, del más importante al menos. Cada aviso: tipo, nivel (alto|medio|info),
    regla, texto y, si aplica, otra (la regla con la que choca) o carpeta (una carpeta parecida que ya existe)."""
    hoy = hoy or dt.date.today()
    lista = er.listar(cfg, carpetas)["reglas"]
    avisos = []
    activas = [r for r in lista if r["activa"]]
    for r in lista:
        if r["error_destino"]:
            avisos.append({"tipo": "destino", "nivel": "alto", "regla": r["nombre"],
                           "texto": "Su carpeta no está permitida (%s): no organiza nada." % r["error_destino"]})
        if r["error_patron"]:
            avisos.append({"tipo": "patron", "nivel": "alto", "regla": r["nombre"],
                           "texto": "Su patrón tiene un error y se ignora."})
    # palabras que siempre gana una regla anterior (solo reglas por palabras)
    for i, r in enumerate(activas):
        if not r["palabras"]:
            continue
        tapadas = {}
        for p in r["palabras"]:
            for a in activas[:i]:
                rx = _rx(a["patron"])
                if rx and rx.search("zz " + p + " zz"):
                    tapadas[p] = a["nombre"]
                    break
        if not tapadas:
            continue
        otras = sorted(set(tapadas.values()))
        if len(tapadas) == len(r["palabras"]):
            avisos.append({"tipo": "tapada", "nivel": "medio", "regla": r["nombre"], "otra": otras[0],
                           "texto": "Nunca gana: todo lo que reconoce lo reconoce antes «%s». Súbela o cambia sus palabras."
                           % "», «".join(otras)})
        else:
            avisos.append({"tipo": "palabra", "nivel": "info", "regla": r["nombre"], "otra": otras[0],
                           "texto": "Con %s gana antes «%s»." % (", ".join("«%s»" % p for p in tapadas), "», «".join(otras))})
    # misma carpeta
    por_carpeta = {}
    for r in activas:
        if r["carpeta"]:
            por_carpeta.setdefault(oc.norm(r["carpeta"]), []).append(r["nombre"])
    for nombres in por_carpeta.values():
        if len(nombres) > 1:
            avisos.append({"tipo": "misma_carpeta", "nivel": "info", "regla": nombres[0], "otra": nombres[1],
                           "texto": "Guarda en la misma carpeta que %s. Puedes unirlas en una sola regla."
                           % ", ".join("«%s»" % n for n in nombres[1:])})
    # carpetas que aún no existen
    for r in activas:
        if not r["existe"] and not r["error_destino"]:
            avisos.append({"tipo": "sin_carpeta", "nivel": "info", "regla": r["nombre"], "carpeta": r["parecida"],
                           "texto": "Su carpeta aún no existe: se creará la primera vez que se use."
                           + (" ¿Querías decir «%s»?" % r["parecida"] if r["parecida"] else "")})
    # reglas sin uso
    dias = cf.valor(cfg, "aprender.dias_sin_uso")
    u = uso_reglas(cfg)
    if dias and u["desde"]:
        inicio = dt.date.fromisoformat(u["desde"])
        if (hoy - inicio).days >= dias:
            limite = (hoy - dt.timedelta(days=dias)).isoformat()
            for r in activas:
                ult = u["uso"].get(r["nombre"], {}).get("ultima", "")
                if ult < limite:
                    avisos.append({"tipo": "sin_uso", "nivel": "info", "regla": r["nombre"],
                                   "texto": ("Sin uso en los últimos %d días" % dias)
                                   + (" (la última vez: %s)." % ult if ult else ".") + " ¿Desactivarla?"})
    orden = {"alto": 0, "medio": 1, "info": 2}
    avisos.sort(key=lambda a: orden[a["nivel"]])
    return {"avisos": avisos, "uso": u["uso"], "uso_desde": u["desde"], "dias_sin_uso": dias,
            "resumen": {n: sum(1 for a in avisos if a["nivel"] == n) for n in orden}}


# ----------------------------------------------------------------------------- proponer reglas
def palabras_sugeridas(nombre):
    """Frase con las 2 primeras palabras con sentido del nombre y los conectores entre ellas («acta de grado»),
    sin fechas, números, versiones ni palabras vacías."""
    toks = [w for w in re.split(r"[^a-z0-9]+", oc.norm(os.path.splitext(nombre)[0])) if w]
    util = lambda w: not (len(w) < 4 or w.isdigit() or w in _VACIAS or re.fullmatch(r"v\d+|\d+[a-z]{0,2}|[a-z]\d+", w))
    idx = [i for i, w in enumerate(toks) if util(w)][:2]
    if not idx:
        return ""
    if len(idx) == 2 and idx[1] - idx[0] <= 2:
        return " ".join(toks[idx[0]:idx[1] + 1])
    return " ".join(toks[i] for i in idx)


def proponer(cfg, items):
    """items: [{"nombre", "destino"}] (archivos a los que elegiste otra carpeta). Devuelve las reglas que podrían
    crearse, sin las que ya existen (otra regla activa ya los manda ahí)."""
    if not cf.valor(cfg, "aprender.proponer_reglas"):
        return {"propuestas": []}
    out, vistos = [], set()
    for it in (items or [])[:30]:
        nombre, destino = str(it.get("nombre", ""))[:255], str(it.get("destino", ""))
        real, err = oc.validar_destino(cfg, destino)
        if err or not nombre:
            continue
        r = oc._regla(cfg, nombre)
        if r and oc.norm(oc.resolver_dir(cfg, r[1])) == oc.norm(real):
            continue                                  # una regla ya lo manda a esa carpeta
        pal = palabras_sugeridas(nombre)
        if not pal or (pal, oc.norm(real)) in vistos:
            continue
        vistos.add((pal, oc.norm(real)))
        out.append({"archivo": nombre, "destino": real, "palabras": pal, "gana_hoy": r[0] if r else None})
    return {"propuestas": out}


def crear(cfg, reglas):
    """Crea las reglas que aceptaste (cada una con copia en el historial)."""
    hechas, errores = [], []
    existentes = {r["nombre"] for r in cfg.data.get("reglas", [])}
    for p in (reglas or [])[:30]:
        base = "Tu regla: " + str(p.get("palabras", "")).split(",")[0].strip()[:60]
        nombre, i = base, 2
        while nombre in existentes:
            nombre, i = "%s (%d)" % (base, i), i + 1
        r = er.guardar(cfg, {"nombre": nombre, "palabras": p.get("palabras", ""), "destino": p.get("destino", "")})
        if r.get("ok"):
            hechas.append(nombre)
            existentes.add(nombre)
        else:
            errores.append({"palabras": p.get("palabras", ""), "error": "; ".join((r.get("errores") or {}).values()) or r.get("error")})
    return {"ok": not errores, "creadas": hechas, "errores": errores}
