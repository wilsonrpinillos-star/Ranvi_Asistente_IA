# -*- coding: utf-8 -*-
"""Limpieza de Documentos: el desorden que ya está DENTRO de Documentos, y cómo resolverlo.

Cinco categorías (cada una es un filtro de la tabla):
  · Duplicados exactos: mismo tamaño y mismo SHA-256. Se conserva una copia (primero la que está fuera de la bandeja y
    de las carpetas de duplicados, luego la de nombre estándar, luego la más antigua) y las demás se apartan en
    «_Duplicados_para_revisar» de su proceso. Nunca se borran ni van a la Papelera.
  · Versiones dispersas: el mismo documento (misma clave_base, nombres distintos) en carpetas distintas. Se propone
    llevar las anteriores a «_Versiones_anteriores» dentro de la carpeta de la más reciente, DESMARCADO.
  · Bandejas olvidadas: más de 30 días en Por_clasificar (se propone carpeta) o en _Duplicados_para_revisar (solo se
    informa: es para revisar a mano).
  · Pesados sin uso: más de 100 MB y sin abrir en 12 meses (dato de Spotlight, local). Solo se informa.
  · Nombres por ordenar: «copia de…», «(1)», «Sin título», «Documento1»… Se propone el nombre estándar (editable).

Quedan fuera las zonas protegidas, no_indexar (salvo la bandeja Por_clasificar), las carpetas de código, las de
paquetes (.app, .photoslibrary…) y la carpeta «Herramientas».

Los archivos que solo están en la nube (iCloud u OneDrive, indicador SF_DATALESS) no se abren ni se calcula su hash:
salen como «solo en la nube: no analizado». Los hashes se guardan en limpieza_hash.json (ruta → tamaño, fecha de
cambio, sha256): después del primer análisis solo se recalcula lo que cambió.

Mover y renombrar usa ranvi_core.aplicar_rutas (mismas garantías: valida zonas, no sobrescribe, queda registrado y se
puede deshacer). El lote queda marcado tipo «limpieza».
"""
from __future__ import annotations

import collections
import datetime as dt
import hashlib
import os
import re
import threading
import time

import plataforma as pl
import ranvi_core as oc

DEFECTO = {
    "dias_bandeja": 30,          # días en Por_clasificar o en _Duplicados_para_revisar para considerarla «olvidada»
    "mb_pesado": 100,            # desde qué tamaño un archivo es «pesado»
    "meses_sin_uso": 12,         # sin abrir en este tiempo
    "kb_min_duplicado": 1,       # los archivos más pequeños no cuentan como duplicados (iconos, vacíos…)
    "analisis_semanal": True,    # análisis automático, con el Mac en reposo y el cargador conectado
    "aviso_mensual_gb": 2,       # aviso en el notch una vez al mes si se puede liberar más que esto (0 = nunca)
    "excluir_carpetas": ["Herramientas"],
}
SF_DATALESS = 0x40000000
WIN_EN_LA_NUBE = 0x00400000 | 0x00040000      # RECALL_ON_DATA_ACCESS | RECALL_ON_OPEN
CARPETA_VERSIONES = "_Versiones_anteriores"
PAQUETES = (".app", ".photoslibrary", ".musiclibrary", ".fcpbundle", ".imovielibrary", ".tvlibrary", ".pages",
            ".numbers", ".key", ".rtfd", ".bundle", ".framework", ".lrdata", ".lrcat-data", ".xcodeproj",
            ".xcassets", ".band", ".logicx", ".photoslibrary", ".aplibrary")
EXT_DOC = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".xlsm", ".ppt", ".pptx", ".odt", ".ods", ".odp", ".rtf",
           ".txt", ".md", ".csv", ".pages", ".numbers", ".key", ".jpg", ".jpeg", ".png", ".heic", ".zip"}
RX_NOMBRE_FEO = re.compile(r"^(copia de |copy of )|\s\(\d{1,2}\)$|[ _-]copia$|\scopy( \d+)?$", re.I)  # «(2016)» es un año
RX_NOMBRE_VACIO = re.compile(r"^(sin t[ií]tulo|untitled|documento ?\d*|document ?\d*|libro ?\d*|book ?\d*|"
                             r"presentaci[oó]n ?\d*|nuevo documento|new document|image ?\d*|imagen ?\d*|scan ?\d*)"
                             r"(\s\(\d{1,2}\))?$", re.I)
CATEGORIAS = [("duplicados", "Duplicados exactos"), ("versiones", "Versiones dispersas"),
              ("bandejas", "Bandejas olvidadas"), ("nombres", "Nombres por ordenar"), ("pesados", "Pesados sin uso")]


# ----------------------------------------------------------------------------- configuración y estado
def config(cfg):
    c = dict(DEFECTO)
    c.update(cfg.data.get("limpieza", {}) or {})
    return c


def _dir(cfg):
    return os.path.dirname(cfg.ruta_estado)


def _ruta_hash(cfg):
    return os.path.join(_dir(cfg), "limpieza_hash.json")


def _ruta_resultado(cfg):
    return os.path.join(_dir(cfg), "limpieza_resultado.json")


def _ruta_estado(cfg):
    return os.path.join(_dir(cfg), "limpieza.json")


_leer = None
_escribir = None


def _io():
    global _leer, _escribir
    if _leer is None:
        import plazos as pz
        _leer, _escribir = pz._leer, pz._escribir
    return _leer, _escribir


def estado(cfg):
    leer, _ = _io()
    e = leer(_ruta_estado(cfg), {})
    e.setdefault("ignorados", [])
    e.setdefault("ultimo_aviso_mes", "")
    return e


def _guardar_estado(cfg, e):
    _io()[1](_ruta_estado(cfg), e)


# ----------------------------------------------------------------------------- piezas que las pruebas pueden sustituir
def solo_en_nube(ruta, st) -> bool:
    """iCloud / OneDrive con «optimizar almacenamiento»: el archivo existe pero sus datos no están en el Mac."""
    if getattr(st, "st_flags", 0) & SF_DATALESS:                              # macOS (iCloud, OneDrive)
        return True
    return bool(getattr(st, "st_file_attributes", 0) & WIN_EN_LA_NUBE)       # Windows (OneDrive «archivos a petición»)


def calcular_hash(ruta) -> str:
    return oc.sha256(ruta)


def ultimo_uso(rutas):
    """Fecha de última apertura según Spotlight (kMDItemLastUsedDate), en una sola llamada. {ruta: timestamp}. Solo macOS:
    en otros sistemas no hay dato fiable y la lista de «pesados sin uso» queda vacía."""
    out = {}
    rutas = [r for r in rutas if os.path.exists(r)]       # si falta uno, mdls no devuelve nada de ninguno
    if not rutas or not pl.es_mac():
        return out

    def consultar(lst):
        return pl.ultimo_uso_bruto(lst)

    valores = consultar(rutas)
    if valores is None:                                   # respuesta incompleta: uno por uno
        valores = [(consultar([x]) or ["-"])[0] for x in rutas]
    for ruta, v in zip(rutas, valores):
        v = v.strip()
        if not v or v == "-":
            continue
        try:
            out[ruta] = dt.datetime.strptime(v[:25], "%Y-%m-%d %H:%M:%S %z").timestamp()
        except ValueError:
            continue
    return out


# ----------------------------------------------------------------------------- utilidades
def _id(*partes) -> str:
    return hashlib.sha1("|".join(partes).encode("utf8")).hexdigest()[:14]


def _en(r, pref):
    return r == pref or r.startswith(pref + "/")


def _estandar(cfg, nombre) -> bool:
    stem = os.path.splitext(nombre)[0]
    return bool(re.match(r"^\d{4}-\d{2}-\d{2}_", stem) or re.match(cfg.codigos_inst, nombre))


def _feo(nombre) -> bool:
    stem = os.path.splitext(nombre)[0].strip()
    return bool(RX_NOMBRE_FEO.search(stem) or RX_NOMBRE_VACIO.match(stem))


def clave_version(nombre) -> str:
    """Como clave_base, pero tolerante a separadores y a la fecha del nombre estándar: «2026-03-01_Informe_PROG_v2.docx»,
    «Informe PROG final.docx» e «Informe-PROG (1).docx» son el mismo documento."""
    stem, ext = os.path.splitext(nombre)
    stem = re.sub(r"^\d{4}-\d{2}-\d{2}[ _-]", "", stem)
    base = oc.clave_base(stem + ext)
    st, ex = os.path.splitext(base)
    return re.sub(r"[\s_\-.]+", " ", st).strip() + ex


def tam_humano(n) -> str:
    n = float(n or 0)
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            if u in ("B", "KB"):
                return "%d %s" % (round(n), u)
            return ("%.1f %s" % (n, u)).replace(".", ",")
        n /= 1024
    return "%d B" % n


def nombre_propuesto(cfg, nombre, fecha) -> str:
    nuevo = oc.nombre_estandar(nombre, fecha, cfg)
    if nuevo == nombre:                         # ya tiene fecha o código institucional: solo quitar las marcas de copia
        stem, ext = os.path.splitext(nombre)
        s = re.sub(r"^(copia de |copy of )", "", stem, flags=re.I)
        s = re.sub(r"(\s\(\d{1,2}\)|[ _-]copia|\scopy( \d+)?)$", "", s, flags=re.I).strip()
        nuevo = (s or stem) + ext
    return oc.sanear_nombre(nuevo)


# ----------------------------------------------------------------------------- análisis
class Analizador:
    """Recorre Documentos en segundo plano. Patrón de plazos.Escaner: lock, progreso, en_curso y caché."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.lock = threading.Lock()
        self.en_curso = False
        self.progreso = (0, 0)
        self.fase = ""
        self.error = ""

    # -- arranque
    def iniciar(self, ahora: float = None):
        with self.lock:
            if self.en_curso:
                return False
            self.en_curso = True
        threading.Thread(target=self.analizar, kwargs={"ahora": ahora}, daemon=True).start()
        return True

    # -- recorrido
    def _archivos(self, c):
        cfg = self.cfg
        bandeja = oc.norm(cfg.sin_destino).strip("/")
        dupn = oc.norm(cfg.carpeta_dup)
        excl = {oc.norm(x) for x in c.get("excluir_carpetas", [])}

        def de_bandeja(r):       # la bandeja Por_clasificar y las carpetas de duplicados sí se miran (aunque no se indexen)
            return _en(bandeja, r) or _en(r, bandeja) or dupn in r.split("/")
        for root, dirs, files in os.walk(cfg.doc):
            rel = pl.logica(os.path.relpath(root, cfg.doc))
            rel = "" if rel == "." else oc.nfc(rel)
            permitidos = []
            for d in sorted(dirs):
                reld = oc.norm(os.path.join(rel, d) if rel else d)
                if (d in oc.CODE_DIRS or d.startswith(".") or d.lower().endswith(PAQUETES) or oc.norm(d) in excl
                        or cfg.zona(reld) == "protegida"):
                    continue
                if any(_en(reld, p) for p in cfg.no_indexar) and not de_bandeja(reld):
                    continue
                permitidos.append(d)
            dirs[:] = permitidos
            r_n = oc.norm(rel)
            if rel and cfg.zona(rel) != "libre":
                continue
            if any(_en(r_n, p) for p in cfg.no_indexar) and not (_en(r_n, bandeja) or dupn in r_n.split("/")):
                continue
            for f in files:
                if f.startswith(".") or f.startswith("~$") or f == "Icon\r":
                    continue
                p = os.path.join(root, f)
                try:
                    st = os.lstat(p)
                except OSError:
                    continue
                if not os.path.isfile(p) or os.path.islink(p):
                    continue
                yield {"path": p, "rel": oc.nfc(os.path.join(rel, f) if rel else f), "dir": rel, "nombre": oc.nfc(f),
                       "size": st.st_size, "mtime": st.st_mtime, "ctime": st.st_ctime,
                       "birth": getattr(st, "st_birthtime", st.st_mtime),
                       "bandeja": _en(r_n, bandeja), "dup": dupn in r_n.split("/"),
                       "nube": solo_en_nube(p, st)}

    def analizar(self, ahora: float = None):
        """Hace el análisis completo y lo guarda en limpieza_resultado.json. Devuelve el resultado."""
        cfg, leer, escribir = self.cfg, *_io()
        ahora = ahora or time.time()
        c = config(cfg)
        try:
            self.en_curso, self.error = True, ""
            self.fase, self.progreso = "recorriendo Documentos", (0, 0)
            archivos = list(self._archivos(c))
            locales = [e for e in archivos if not e["nube"]]
            # 1) duplicados exactos (hash solo de los que comparten tamaño)
            por_tam = collections.defaultdict(list)
            for e in locales:
                if e["size"] >= c["kb_min_duplicado"] * 1024 and not e["dup"]:
                    por_tam[e["size"]].append(e)
            a_hashear = [e for lst in por_tam.values() if len(lst) > 1 for e in lst]
            cache = leer(_ruta_hash(cfg), {})
            nueva = {}
            self.fase, self.progreso = "comparando contenidos", (0, len(a_hashear))
            for i, e in enumerate(a_hashear):
                self.progreso = (i, len(a_hashear))
                prev = cache.get(e["path"])
                if prev and prev[0] == e["size"] and abs(prev[1] - e["mtime"]) < 1e-3:
                    e["sha"] = prev[2]
                else:
                    try:
                        e["sha"] = calcular_hash(e["path"])
                    except OSError:
                        continue
                nueva[e["path"]] = [e["size"], e["mtime"], e["sha"]]
                if (i + 1) % 200 == 0:
                    escribir(_ruta_hash(cfg), {**cache, **nueva})
            escribir(_ruta_hash(cfg), nueva)
            self.fase = "preparando propuestas"
            usados = set()
            grupos = []
            grupos += self._duplicados(a_hashear, usados)
            grupos += self._bandejas(c, archivos, usados, ahora)
            grupos += self._versiones(locales, usados)
            grupos += self._nombres(locales, usados)
            grupos += self._pesados(c, locales, usados, ahora)
            res = {"fecha": dt.datetime.fromtimestamp(ahora).isoformat(timespec="seconds"),
                   "analizados": len(archivos), "nube": sum(1 for e in archivos if e["nube"]),
                   "nube_ejemplos": [e["rel"] for e in archivos if e["nube"]][:20],
                   "grupos": grupos}
            escribir(_ruta_resultado(cfg), res)
            return res
        except Exception as ex:   # noqa: BLE001 — un fallo no debe tumbar el servidor
            self.error = str(ex)
            raise
        finally:
            self.en_curso = False
            self.fase = ""
            self.progreso = (self.progreso[1], self.progreso[1])

    # -- categorías
    def _item(self, e, accion, destino="", nombre_final=None, marcado=True, motivo=""):
        return {"id": _id(accion, e["path"]), "ruta": e["path"], "rel": e["rel"], "nombre": e["nombre"],
                "dir": e["dir"], "tam": e["size"], "mtime": e["mtime"], "accion": accion, "destino": destino,
                "nombre_final": nombre_final or e["nombre"], "marcado": marcado, "motivo": motivo}

    def _duplicados(self, a_hashear, usados):
        cfg = self.cfg
        por_sha = collections.defaultdict(list)
        for e in a_hashear:
            if e.get("sha"):
                por_sha[(e["size"], e["sha"])].append(e)
        out = []
        for (size, sha), lst in por_sha.items():
            if len(lst) < 2:
                continue
            lst.sort(key=lambda e: (e["bandeja"], not _estandar(cfg, e["nombre"]), _feo(e["nombre"]), e["birth"],
                                    e["rel"]))
            keep, resto = lst[0], lst[1:]
            items = [self._item(keep, "conservar", keep["dir"], marcado=False, motivo="Esta copia se conserva.")]
            for e in resto:
                destino = (oc.proceso_de(e["dir"], cfg) or "_Bandeja_de_entrada") + "/" + cfg.carpeta_dup
                items.append(self._item(e, "mover", destino, motivo="Idéntico a «%s». Se aparta para revisarlo."
                                        % keep["rel"]))
                usados.add(e["path"])
            usados.add(keep["path"])
            out.append({"id": "dup|" + sha[:16], "categoria": "duplicados", "titulo": keep["nombre"],
                        "detalle": "%d copias idénticas · %s cada una" % (len(lst), tam_humano(size)),
                        "liberable": size * len(resto), "items": items})
        out.sort(key=lambda g: -g["liberable"])
        return out

    def _bandejas(self, c, archivos, usados, ahora):
        cfg = self.cfg
        limite = c["dias_bandeja"] * 86400
        viejos_band, viejos_dup = [], []
        for e in archivos:
            if e["path"] in usados:
                continue
            llegada = max(e["ctime"], e["mtime"])           # al moverlo cambia ctime: es «cuándo llegó ahí»
            if ahora - llegada < limite:
                continue
            e["dias"] = int((ahora - llegada) // 86400)
            if e["bandeja"] and not e["dup"]:
                viejos_band.append(e)
            elif e["dup"]:
                viejos_dup.append(e)
        out = []
        if viejos_band:
            props = {}
            locales = [e["path"] for e in viejos_band if not e["nube"]]
            if locales:
                try:
                    props = {p["ruta"]: p for p in oc.proponer_rutas(cfg, locales) if not p.get("error")}
                except Exception:  # noqa: BLE001
                    props = {}
            items = []
            sin = oc.norm(cfg.sin_destino).strip("/")
            for e in sorted(viejos_band, key=lambda e: -e["dias"]):
                p = props.get(os.path.realpath(e["path"]))
                usados.add(e["path"])
                if p and oc.norm(p["destino"]).strip("/") != sin and not p.get("ya_en_destino"):
                    items.append(self._item(e, "mover", p["destino"], p.get("nombre_final"), marcado=True,
                                            motivo="Lleva %d días en Por clasificar. %s" % (e["dias"], p["motivo"])))
                else:
                    items.append(self._item(e, "info", motivo="Lleva %d días en Por clasificar y no reconozco a qué "
                                            "carpeta va: elígela tú." % e["dias"], marcado=False))
            out.append({"id": "band|" + oc.norm(cfg.sin_destino), "categoria": "bandejas",
                        "titulo": "Por clasificar", "detalle": "%d archivos con más de %d días" % (len(items),
                                                                                               c["dias_bandeja"]),
                        "liberable": 0, "items": items})
        por_carpeta = collections.defaultdict(list)
        for e in viejos_dup:
            por_carpeta[e["dir"]].append(e)
        for d, lst in sorted(por_carpeta.items()):
            items = []
            for e in sorted(lst, key=lambda e: -e["dias"]):
                usados.add(e["path"])
                items.append(self._item(e, "info", marcado=False, motivo="Apartado hace %d días: revísalo y bórralo "
                                        "tú si sobra (la app nunca borra)." % e["dias"]))
            out.append({"id": "band|" + oc.norm(d), "categoria": "bandejas", "titulo": d,
                        "detalle": "%d archivos apartados hace más de %d días" % (len(items), c["dias_bandeja"]),
                        "liberable": sum(e["size"] for e in lst), "items": items, "carpeta": d})
        return out

    def _versiones(self, locales, usados):
        por_base = collections.defaultdict(list)
        for e in locales:
            if e["bandeja"] or e["dup"] or e["path"] in usados or not e["dir"]:
                continue
            if os.path.splitext(e["nombre"])[1].lower() not in EXT_DOC:
                continue
            if os.path.basename(e["dir"]) == CARPETA_VERSIONES:
                continue
            base = clave_version(e["nombre"])
            stem = os.path.splitext(base)[0]
            if len(stem) < 6 or len(stem.split()) < 2 and len(stem) < 10:
                continue                                       # nombres genéricos («acta.docx»): demasiado ruido
            por_base[base].append(e)
        out = []
        for base, lst in por_base.items():
            dirs = {e["dir"] for e in lst}
            nombres = {oc.norm(e["nombre"]) for e in lst}
            if len(dirs) < 2 or len(nombres) < 2 or len(lst) > 8:
                continue
            lst.sort(key=lambda e: e["mtime"])
            nueva = lst[-1]
            destino = nueva["dir"] + "/" + CARPETA_VERSIONES
            items = [self._item(nueva, "conservar", nueva["dir"], marcado=False,
                                motivo="Versión más reciente (%s)." % dt.date.fromtimestamp(nueva["mtime"]).isoformat())]
            for e in reversed(lst[:-1]):
                if e["dir"] == nueva["dir"]:
                    items.append(self._item(e, "info", marcado=False, motivo="Versión anterior, ya junto a la reciente."))
                else:
                    items.append(self._item(e, "mover", destino, marcado=False,
                                            motivo="Versión anterior de «%s» (%s). Opcional: llevarla junto a la "
                                                   "más reciente." % (nueva["rel"],
                                                                     dt.date.fromtimestamp(e["mtime"]).isoformat())))
                usados.add(e["path"])
            usados.add(nueva["path"])
            out.append({"id": "ver|" + base, "categoria": "versiones", "titulo": nueva["nombre"],
                        "detalle": "%d versiones en %d carpetas" % (len(lst), len(dirs)), "liberable": 0,
                        "items": items})
        return out

    def _nombres(self, locales, usados):
        cfg = self.cfg
        out = []
        for e in locales:
            if e["path"] in usados or e["bandeja"] or e["dup"] or not e["dir"]:
                continue
            if not _feo(e["nombre"]):
                continue
            nuevo = nombre_propuesto(cfg, e["nombre"], dt.date.fromtimestamp(e["mtime"]))
            if not nuevo or nuevo == e["nombre"]:
                continue
            vacio = bool(RX_NOMBRE_VACIO.match(os.path.splitext(e["nombre"])[0].strip()))
            motivo = ("Nombre sin contenido: escribe uno que diga qué es." if vacio
                      else "Nombre de copia: se propone el nombre estándar (edítalo si quieres).")
            usados.add(e["path"])
            out.append({"id": "nom|" + oc.norm(e["rel"]), "categoria": "nombres", "titulo": e["nombre"],
                        "detalle": e["dir"], "liberable": 0,
                        "items": [self._item(e, "renombrar", e["dir"], nuevo, marcado=False, motivo=motivo)]})
        return out

    def _pesados(self, c, locales, usados, ahora):
        minimo = c["mb_pesado"] * 1024 * 1024
        cands = [e for e in locales if e["size"] >= minimo and e["path"] not in usados]
        if not cands:
            return []
        limite = ahora - c["meses_sin_uso"] * 30.44 * 86400
        uso = ultimo_uso([e["path"] for e in cands])
        out = []
        for e in sorted(cands, key=lambda e: -e["size"]):
            visto = max(uso.get(e["path"], 0), e["mtime"])
            if visto > limite:
                continue
            usados.add(e["path"])
            meses = int((ahora - visto) // (30.44 * 86400))
            out.append({"id": "pes|" + oc.norm(e["rel"]), "categoria": "pesados", "titulo": e["nombre"],
                        "detalle": "%s · sin abrir hace %d meses" % (tam_humano(e["size"]), meses),
                        "liberable": e["size"],
                        "items": [self._item(e, "info", marcado=False,
                                             motivo="%s y sin abrir hace %d meses. Si ya no lo necesitas, guárdalo en "
                                                    "un disco externo o bórralo tú." % (tam_humano(e["size"]), meses))]})
        return out


# ----------------------------------------------------------------------------- resultado, aplicar, ignorar
def resultado(cfg, analizador: Analizador = None):
    leer, _ = _io()
    res = leer(_ruta_resultado(cfg), {})
    ign = set(estado(cfg)["ignorados"])
    grupos = []
    for g in res.get("grupos", []):
        if g["id"] in ign:
            continue
        items = [i for i in g["items"] if not i.get("hecho")]
        if not any(i["accion"] in ("mover", "renombrar", "info") for i in items):
            continue
        grupos.append({**g, "items": items})
    por_cat = collections.Counter(g["categoria"] for g in grupos)
    propuestas = sum(1 for g in grupos for i in g["items"] if i["accion"] in ("mover", "renombrar"))
    liberable = sum(g.get("liberable", 0) for g in grupos if g["categoria"] in ("duplicados", "pesados"))
    out = {"fecha": res.get("fecha"), "analizados": res.get("analizados", 0), "nube": res.get("nube", 0),
           "nube_ejemplos": res.get("nube_ejemplos", []), "grupos": grupos, "propuestas": propuestas,
           "ignorados": sum(1 for g in res.get("grupos", []) if g["id"] in ign),
           "liberable": liberable, "liberable_txt": tam_humano(liberable),
           "categorias": [{"id": k, "nombre": n, "grupos": por_cat.get(k, 0)} for k, n in CATEGORIAS],
           "en_curso": bool(analizador and analizador.en_curso), "fallo": analizador.error if analizador else ""}
    if analizador and analizador.en_curso:
        out["progreso"] = {"fase": analizador.fase, "hechos": analizador.progreso[0], "total": analizador.progreso[1]}
    return out


def resumen(cfg, analizador: Analizador = None):
    r = resultado(cfg, analizador)
    return {"fecha": r["fecha"], "propuestas": r["propuestas"], "liberable": r["liberable"],
            "liberable_txt": r["liberable_txt"], "grupos": len(r["grupos"]), "en_curso": r["en_curso"]}


def aplicar(cfg, cambios, ahora: dt.datetime = None):
    """cambios: [{id, destino?, nombre_final?}]. Solo se aceptan ids del último análisis: la ruta de origen la pone el
    servidor, nunca el cliente."""
    leer, escribir = _io()
    res = leer(_ruta_resultado(cfg), {})
    por_id = {i["id"]: i for g in res.get("grupos", []) for i in g["items"]
              if i["accion"] in ("mover", "renombrar") and not i.get("hecho")}
    items, ids = [], []
    for ch in cambios or []:
        it = por_id.get(ch.get("id"))
        if not it:
            continue
        items.append({"ruta": it["ruta"], "destino": (ch.get("destino") or it["destino"]).strip(),
                      "nombre_final": (ch.get("nombre_final") or it["nombre_final"]).strip()})
        ids.append(it["id"])
    if not items:
        return {"error": "no hay nada marcado (o el análisis cambió: vuelve a analizar)", "movidos": 0}
    r = oc.aplicar_rutas(cfg, items, ahora=ahora, tipo="limpieza")
    hechos = {i for i, x in zip(ids, r["resultados"]) if x["estado"] == "movido"}
    for g in res.get("grupos", []):
        for i in g["items"]:
            if i["id"] in hechos:
                i["hecho"] = r["lote"]
    escribir(_ruta_resultado(cfg), res)
    for x, it in zip(r["resultados"], items):
        x["rel"] = pl.logica(os.path.relpath(it["ruta"], cfg.doc))
    return r


def reabrir_deshechos(cfg, lote_id):
    """Tras «Deshacer» de una tanda de limpieza, sus propuestas vuelven a la tabla."""
    leer, escribir = _io()
    res = leer(_ruta_resultado(cfg), {})
    cambio = False
    for g in res.get("grupos", []):
        for i in g["items"]:
            if i.get("hecho") == lote_id:
                i.pop("hecho")
                cambio = True
    if cambio:
        escribir(_ruta_resultado(cfg), res)


def ignorar(cfg, grupo_id, quitar=False):
    e = estado(cfg)
    if quitar:
        e["ignorados"] = [] if grupo_id == "*" else [x for x in e["ignorados"] if x != grupo_id]
    elif grupo_id and grupo_id not in e["ignorados"]:
        e["ignorados"].append(grupo_id)
    _guardar_estado(cfg, e)
    return {"ok": True, "ignorados": len(e["ignorados"])}


# ----------------------------------------------------------------------------- análisis semanal y aviso mensual
def con_cargador() -> bool:
    return pl.con_cargador()


def segundos_inactivo() -> float:
    return pl.segundos_inactivo()


def toca_semanal(cfg, ahora: float = None, cargador=None, inactivo=None) -> bool:
    """¿Toca el análisis automático? Una vez por semana, con el cargador conectado y el Mac sin usar 10+ minutos."""
    c = config(cfg)
    if not c["analisis_semanal"]:
        return False
    ahora = ahora or time.time()
    fecha = _io()[0](_ruta_resultado(cfg), {}).get("fecha")
    if fecha:
        try:
            if ahora - dt.datetime.fromisoformat(fecha).timestamp() < 7 * 86400:
                return False
        except ValueError:
            pass
    cargador = con_cargador() if cargador is None else cargador
    if not cargador:
        return False
    inactivo = segundos_inactivo() if inactivo is None else inactivo
    return inactivo >= 600


def aviso_mensual(cfg, hoy: dt.date = None, marcar=False):
    """Un aviso al mes en el notch si se puede liberar más de «aviso_mensual_gb». marcar=True lo da por mostrado."""
    c = config(cfg)
    hoy = hoy or dt.date.today()
    r = resumen(cfg)
    e = estado(cfg)
    mes = hoy.strftime("%Y-%m")
    umbral = float(c.get("aviso_mensual_gb") or 0) * 1024 ** 3
    mostrar = bool(umbral) and r["liberable"] >= umbral and e["ultimo_aviso_mes"] != mes
    if mostrar and marcar:
        e["ultimo_aviso_mes"] = mes
        _guardar_estado(cfg, e)
    return {"mostrar": mostrar, "titulo": "Puedes liberar %s en Documentos" % r["liberable_txt"],
            "detalle": "%d propuestas de limpieza (duplicados y archivos pesados sin uso)." % r["propuestas"]}
