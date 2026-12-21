# -*- coding: utf-8 -*-
"""Editor de las reglas de Organizar (Ajustes y reglas, fase 3).

Cada regla de reglas.json: {"nombre", "patron", "destino", "origen": "base"|"usuario", "activa": false (opcional)}.
- Se buscan, crean, editan, activan/desactivan, ordenan y prueban desde Ranvi, sin tocar el JSON.
- Las reglas base no se borran: se desactivan. Las tuyas (origen «usuario») sí se pueden quitar.
- El orden importa: gana la primera regla activa que coincide con el nombre del archivo.
- Cada cambio guarda antes una copia en el historial (cfg.guardar) y se aplica al momento (cf.recargar).
- Un destino que aún no existe es válido (se crea al organizar), pero se marca para revisarlo.
"""
import difflib
import os
import re

import configuracion as cf
import ranvi_core as oc

MAX_NOMBRE = 80
MAX_PATRON = 400
_META = re.compile(r"[\\^$.|?*+()\[\]{}]")


def palabras_de(patron):
    """Si el patrón es solo «palabra|otra frase» (sin símbolos de patrón), devuelve las palabras; si no, None."""
    partes = [p for p in (patron or "").split("|")]
    if not partes or any(not p.strip() or _META.search(p) for p in partes):
        return None
    return [p.strip() for p in partes]


def patron_de(palabras):
    """«palabra, otra frase» → patrón que reconoce cualquiera (sin tildes, sin mayúsculas, _ y - como espacio)."""
    if isinstance(palabras, str):
        palabras = palabras.split(",")
    limpias = []
    for p in palabras:
        p = re.sub(r"\s+", " ", oc.norm(str(p)).replace("_", " ").replace("-", " ")).strip()
        if p and p not in limpias:
            limpias.append(p)
    if not limpias:
        raise ValueError("escribe al menos una palabra")
    if any(len(p) < 3 for p in limpias):
        raise ValueError("cada palabra debe tener al menos 3 letras")
    return "|".join(re.escape(p).replace(r"\ ", " ") for p in limpias)


def _validar_patron(patron):
    patron = (patron or "").strip()
    if not patron:
        raise ValueError("el patrón está vacío")
    if len(patron) > MAX_PATRON:
        raise ValueError("el patrón es demasiado largo")
    try:
        rx = re.compile(patron, re.I)
    except re.error as e:
        raise ValueError("el patrón no es válido (%s)" % e)
    if rx.search("") or rx.search("x") or rx.search("documento.pdf"):
        raise ValueError("el patrón reconocería casi cualquier archivo")
    return patron


def _existe(cfg, destino):
    return os.path.isdir(os.path.join(cfg.doc, oc.resolver_dir(cfg, destino)))


def _parecida(destino, carpetas):
    """Para un destino que no existe: una carpeta existente con nombre parecido (si la hay)."""
    if not carpetas:
        return None
    hoja = oc.norm(destino.rstrip("/").split("/")[-1]).replace("_", " ")
    por_hoja = {}
    for c in carpetas:
        por_hoja.setdefault(oc.norm(c.rstrip("/").split("/")[-1]).replace("_", " "), c)
    m = difflib.get_close_matches(hoja, list(por_hoja), n=1, cutoff=0.72)
    return por_hoja[m[0]] if m else None


def listar(cfg, carpetas=None):
    """Las reglas en su orden, con su estado: activa, de quién es, si el destino existe o no está permitido."""
    out = []
    for i, r in enumerate(cfg.data.get("reglas", [])):
        real, err = oc.validar_destino(cfg, r.get("destino", ""))
        try:
            re.compile(r.get("patron", ""), re.I)
            mal_patron = ""
        except re.error as e:
            mal_patron = str(e)
        existe = bool(real) and _existe(cfg, r["destino"])
        out.append({
            "pos": i, "nombre": r.get("nombre", ""), "patron": r.get("patron", ""), "palabras": palabras_de(r.get("patron")),
            "destino": r.get("destino", ""), "origen": r.get("origen", "base"), "activa": r.get("activa", True) is not False,
            "carpeta": real or "", "existe": existe, "error_destino": err or "", "error_patron": mal_patron,
            "parecida": None if existe or err else _parecida(r.get("destino", ""), carpetas),
        })
    return {
        "reglas": out,
        "resumen": {"total": len(out), "inactivas": sum(1 for x in out if not x["activa"]),
                    "sin_carpeta": sum(1 for x in out if not x["existe"] and not x["error_destino"]),
                    "con_error": sum(1 for x in out if x["error_destino"] or x["error_patron"]),
                    "tuyas": sum(1 for x in out if x["origen"] == "usuario")},
        "raiz": cfg.data.get("raiz_documentos", "~/Documents"),
        "origenes": cfg.data.get("origenes", {}),
        "sin_destino": cfg.sin_destino,
    }


def _buscar(cfg, nombre):
    for i, r in enumerate(cfg.data.get("reglas", [])):
        if r.get("nombre") == nombre:
            return i, r
    return None, None


def _guardar(cfg, motivo):
    cfg.guardar(motivo="Reglas: " + motivo[:150])
    cf.recargar(cfg, cfg.data)


def guardar(cfg, datos, original=None):
    """Crea (original=None) o edita la regla «original». datos: nombre, destino y palabras (lista o texto con comas)
    o patron (avanzado). Devuelve {"ok", "regla"} o {"error", "errores": {campo: texto}}."""
    datos = datos if isinstance(datos, dict) else {}
    errores = {}
    nombre = re.sub(r"\s+", " ", str(datos.get("nombre", ""))).strip()
    if not nombre:
        errores["nombre"] = "ponle un nombre"
    elif len(nombre) > MAX_NOMBRE:
        errores["nombre"] = "máximo %d caracteres" % MAX_NOMBRE
    i_orig, r_orig = (None, None)
    if original is not None:
        i_orig, r_orig = _buscar(cfg, original)
        if r_orig is None:
            return {"error": "Esa regla ya no existe."}
    j, otra = _buscar(cfg, nombre)
    if otra is not None and j != i_orig:
        errores["nombre"] = "ya hay una regla con ese nombre"
    try:
        if datos.get("patron") not in (None, ""):
            patron = _validar_patron(str(datos["patron"]))
        else:
            patron = _validar_patron(patron_de(datos.get("palabras") or ""))
    except ValueError as e:
        errores["patron"] = str(e)
        patron = None
    real, err = oc.validar_destino(cfg, str(datos.get("destino", "")))
    if err:
        errores["destino"] = err
    if errores:
        return {"error": "Revisa los campos marcados.", "errores": errores}
    regla = {"nombre": nombre, "patron": patron, "destino": real, "origen": (r_orig or {}).get("origen", "usuario")}
    if datos.get("activa") is False or (r_orig is not None and datos.get("activa") is None and r_orig.get("activa") is False):
        regla["activa"] = False
    reglas = cfg.data.setdefault("reglas", [])
    if r_orig is None:
        pos = datos.get("posicion", 0)
        pos = max(0, min(len(reglas), int(pos))) if isinstance(pos, int) else 0
        reglas.insert(pos, regla)
        _guardar(cfg, "nueva «%s»" % nombre)
    else:
        if all(r_orig.get(k) == regla.get(k) for k in ("nombre", "patron", "destino", "activa")):
            return {"ok": True, "regla": regla, "sin_cambios": True}
        reglas[i_orig] = regla
        _guardar(cfg, "editar «%s»" % original)
    return {"ok": True, "regla": regla, "existe": _existe(cfg, real)}


def activar(cfg, nombre, activa):
    i, r = _buscar(cfg, nombre)
    if r is None:
        return {"error": "Esa regla ya no existe."}
    activa = bool(activa)
    if (r.get("activa", True) is not False) == activa:
        return {"ok": True}
    if activa:
        r.pop("activa", None)
    else:
        r["activa"] = False
    _guardar(cfg, ("activar «%s»" if activa else "desactivar «%s»") % nombre)
    return {"ok": True}


def mover(cfg, nombre, paso):
    """Sube (paso -1) o baja (+1) una regla: gana la primera que coincide."""
    i, r = _buscar(cfg, nombre)
    if r is None:
        return {"error": "Esa regla ya no existe."}
    reglas = cfg.data["reglas"]
    j = i + (-1 if int(paso) < 0 else 1)
    if not 0 <= j < len(reglas):
        return {"ok": True, "pos": i}
    reglas[i], reglas[j] = reglas[j], reglas[i]
    _guardar(cfg, ("subir «%s»" if j < i else "bajar «%s»") % nombre)
    return {"ok": True, "pos": j}


def quitar(cfg, nombre):
    """Solo las reglas tuyas; las base se desactivan."""
    i, r = _buscar(cfg, nombre)
    if r is None:
        return {"error": "Esa regla ya no existe."}
    if r.get("origen", "base") != "usuario":
        return {"error": "Las reglas base no se quitan: desactívala."}
    del cfg.data["reglas"][i]
    _guardar(cfg, "quitar «%s»" % nombre)
    return {"ok": True}


def probar(cfg, archivo, patron=None, palabras=None):
    """¿Qué regla organizaría un archivo con este nombre? Devuelve todas las que coinciden, en orden, y cuál gana.
    Con patron/palabras prueba también un borrador (la regla que estás escribiendo)."""
    archivo = os.path.basename(str(archivo or "").strip())[:255]
    if not archivo:
        return {"error": "Escribe el nombre de un archivo."}
    n = oc.norm(archivo)
    n2 = re.sub(r"[_\-.]+", " ", n)
    coinciden, gana = [], None
    for r in listar(cfg)["reglas"]:
        try:
            rx = re.compile(r["patron"], re.I)
        except re.error:
            continue
        if rx.search(n) or rx.search(n2):
            coinciden.append({"nombre": r["nombre"], "destino": r["destino"], "activa": r["activa"]})
            if gana is None and r["activa"]:
                gana = r["nombre"]
    borrador = None
    if patron or palabras:
        try:
            p = _validar_patron(patron) if patron else patron_de(palabras)
            rx = re.compile(p, re.I)
            borrador = bool(rx.search(n) or rx.search(n2))
        except ValueError as e:
            borrador = {"error": str(e)}
    return {"archivo": archivo, "coinciden": coinciden, "gana": gana, "borrador": borrador,
            "sin_regla": gana is None}
