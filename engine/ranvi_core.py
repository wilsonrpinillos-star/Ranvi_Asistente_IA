# -*- coding: utf-8 -*-
"""Motor de Ranvi_Asistente_IA: organizar Descargas y Escritorio en Documentos.

Reglas de oro (aprendidas organizando ~/Documents):
  * NUNCA borra y NUNCA sobrescribe: solo mueve (os.rename en el mismo volumen) y deja registro para deshacer.
  * Todo destino debe quedar DENTRO de la carpeta Documentos y fuera de las zonas protegidas.
  * Los nombres con tildes se comparan sin tildes (macOS guarda NFC o NFD indistintamente).
  * Todo ocurre en el equipo: sin red, sin IA externa.

Solo biblioteca estándar (Python 3.9+).
"""
from __future__ import annotations

import collections
import datetime
import fnmatch
import hashlib
import json
import math
import os
import re
import time
import unicodedata

import plataforma as pl

VERSION = "1.0"
CODE_DIRS = {"node_modules", ".git", ".next", "dist", "build", "__pycache__", "venv", ".venv", ".cache", ".tmp",
             ".local", ".wrangler", ".omc", ".claude", "graphify-out", ".pnpm-store", "pgdata", "salida", ".turbo"}
STOP = set("""de la el y en para del los las con por un una al a o se su sus es que este esta como mas
final vf copia version informe docx pdf xlsx pptx jpg jpeg png ult vs nuevo nueva archivo documento""".split())

NOMBRE_APP = "Ranvi_Asistente_IA"
REGISTRO_ANTERIOR = "Organizador"      # nombre del registro en versiones anteriores (solo para migrarlo)


# ----------------------------------------------------------------------------- utilidades de texto
def norm(s: str) -> str:
    """Minúsculas y sin tildes (comparación tolerante a NFC/NFD)."""
    s = unicodedata.normalize("NFD", s)
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower()


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def tokens(texto: str):
    out = []
    for w in re.split(r"[^a-z0-9]+", norm(texto)):
        if len(w) < 3 or w.isdigit() or w in STOP or re.fullmatch(r"v\d+", w):
            continue
        out.append(w)
    return out


def quitar_variantes(stem: str) -> str:
    """Quita marcas de copia/versión para reconocer 'el mismo documento'."""
    s = re.sub(r"^(ult_vs_|copia de )", "", stem, flags=re.I).strip()
    for _ in range(5):
        s2 = re.sub(r"\s*\(\d+\)\s*$", "", s)
        s2 = re.sub(r"\s*[-_ ]\s*copia\s*$", "", s2, flags=re.I)
        s2 = re.sub(r"[ _\-]?\(?(vf|final|firm|firmada?)\)?\s*$", "", s2, flags=re.I)
        s2 = re.sub(r"[ _\-]v\d+\s*$", "", s2, flags=re.I)
        s2 = re.sub(r"\s*-\d+\s*$", "", s2)
        if s2 == s:
            break
        s = s2.strip()
    return s


def clave_base(nombre: str) -> str:
    stem, ext = os.path.splitext(nombre)
    return norm(quitar_variantes(stem)) + ext.lower()


def sanear_nombre(nombre: str, limite: int = 200) -> str:
    n = nombre.replace("/", "-").replace(":", "-").replace("\x00", "").strip().lstrip(".")
    if len(n.encode("utf8")) > limite:
        stem, ext = os.path.splitext(n)
        while len((stem + ext).encode("utf8")) > limite and stem:
            stem = stem[:-1]
        n = stem + ext
    return n


def nombre_estandar(nombre: str, fecha: datetime.date, cfg: "Config") -> str:
    """AAAA-MM-DD_Tema_vN sin tildes ni espacios. Respeta códigos institucionales y nombres ya estandarizados."""
    if re.match(cfg.codigos_inst, nombre):
        return nombre
    stem, ext = os.path.splitext(nombre)
    if re.match(r"^\d{4}-\d{2}-\d{2}_", stem):
        return nombre
    s = re.sub(r"^(ult_vs_|copia de )", "", stem, flags=re.I)
    m = re.search(r"(?:^|[ _\-])v(\d+)\s*$", re.sub(r"\s*\(\d+\)\s*$", "", s), flags=re.I)
    ver = m.group(1) if m else "1"
    s = quitar_variantes(s)
    tema = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    tema = re.sub(r"[^A-Za-z0-9]+", "_", tema).strip("_")[:60].strip("_") or "documento"
    return f"{fecha.isoformat()}_{tema}_v{ver}{ext.lower()}"


# ----------------------------------------------------------------------------- configuración
class Config:
    def __init__(self, data: dict, ruta: str = None):
        self.data = data
        self.ruta = ruta
        self.doc = os.path.realpath(os.path.expanduser(data.get("raiz_documentos") or pl.carpeta_documentos()))
        self.casa = os.path.realpath(os.path.expanduser(data.get("raiz_usuario", "~")))   # de dónde se aceptan archivos soltados
        por_defecto = {"descargas": pl.carpeta_usuario("Downloads"), "escritorio": pl.carpeta_escritorio()}
        origenes = {**por_defecto, **{k: v for k, v in (data.get("origenes") or {}).items() if v}}
        self.origenes = {k: os.path.expanduser(v) for k, v in origenes.items()}
        self.edad_min = int(data.get("edad_minima_minutos", 1))
        self.sin_destino = data.get("carpeta_sin_destino", "_Bandeja_de_entrada/Por_clasificar")
        self.carpeta_dup = data.get("carpeta_duplicados", "_Duplicados_para_revisar")
        self.prefijo = data.get("prefijo_version", "Ult_vs_")
        self.modo_dup = data.get("duplicados", "apartar")
        self.estandar = bool(data.get("nombre_estandar", False))
        self.carpeta_reg = data.get("carpeta_registros", "_Registros")
        self.codigos_inst = data.get("codigos_institucionales") or r"(?!)"       # vacío = ningún código propio (nunca coincide)
        self.contenedoras = [norm(p) for p in data.get("carpetas_contenedoras", [])]   # p. ej. «MiOrganizacion»: sus subcarpetas son procesos
        self.protegidas = [norm(p).strip("/") for p in data.get("zonas_protegidas", [])]
        self.permitidas = [norm(p).strip("/") for p in data.get("destinos_permitidos_en_zonas_protegidas", [])]
        self.no_indexar = [norm(p).strip("/") for p in data.get("no_indexar", [])]
        self.ign_nombres = data.get("ignorar_nombres", [])
        self.ign_ext = [e.lower() for e in data.get("ignorar_extensiones", [])]
        self.reglas = []
        for r in data.get("reglas", []):
            if r.get("activa", True) is False:     # desactivada desde Ajustes (las base no se borran)
                continue
            try:
                self.reglas.append((r["nombre"], re.compile(r["patron"], re.I), r["destino"], r.get("origen", "base")))
            except re.error:
                continue
        self.dir_registro = os.path.join(self.doc, self.carpeta_reg, NOMBRE_APP)
        self.log_txt = os.path.join(self.doc, self.carpeta_reg, "Registro_%s.txt" % NOMBRE_APP)
        # vigilancia de Descargas/Escritorio (avisos y permiso antes de organizar)
        self.vig = {"activa": True, "min_archivos": 1, "horas_aviso": 4.0, "recordar_minutos": 60,
                    "revisar_cada_segundos": 30, "personaje": "Ranvi", "mostrar_siempre": True}
        self.vig.update(data.get("vigilancia", {}))
        # carpeta de datos de la app (plataforma.dir_datos): quien ya tenía la app en macOS conserva su carpeta histórica
        self.ruta_estado = os.path.expanduser(data.get("estado_vigilancia") or os.path.join(pl.dir_datos(), "vigilancia.json"))
        # para recargar reglas.json si se edita a mano (Ajustes, fase 1)
        self.mtime = os.path.getmtime(ruta) if ruta and os.path.exists(ruta) else None
        self.error_reglas = ""

    # -- zonas
    def _en(self, r: str, pref: str) -> bool:
        return r == pref or r.startswith(pref + "/")

    def zona(self, rel: str) -> str:
        """'libre' | 'protegida' | 'ancestro' (carpeta protegida que contiene destinos permitidos)."""
        r = norm(rel).strip("/")
        if any(self._en(r, p) for p in self.permitidas):
            return "libre"
        if any(self._en(r, p) for p in self.protegidas):
            if any(p.startswith(r + "/") for p in self.permitidas):
                return "ancestro"
            return "protegida"
        return "libre"

    def ignorar(self, nombre: str):
        for pat in self.ign_nombres:
            if fnmatch.fnmatch(nombre, pat):
                return "archivo temporal o oculto"
        ext = os.path.splitext(nombre)[1].lower()
        if ext in self.ign_ext:
            return "instalador, script o acceso directo (no es un documento)"
        return None

    # -- guardado
    def guardar(self, motivo=""):
        if not self.ruta:
            return
        try:                                   # copia fechada antes de cambiar (Ajustes → historial)
            import configuracion as cf
            cf.guardar_copia(self, motivo)
        except OSError:
            pass
        tmp = self.ruta + ".tmp"
        if os.path.exists(self.ruta):
            try:
                import shutil
                shutil.copy2(self.ruta, self.ruta + ".bak")
            except OSError:
                pass
        with open(tmp, "w", encoding="utf8") as fh:
            json.dump(self.data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, self.ruta)
        self.mtime = os.path.getmtime(self.ruta)


def migrar_registros(cfg: Config):
    """Las versiones anteriores de la app guardaban su registro con otro nombre: se renombra una sola vez
    (misma carpeta _Registros, mismo volumen) para que «Deshacer» y el resumen semanal sigan viendo las tandas."""
    base = os.path.join(cfg.doc, cfg.carpeta_reg)
    hechos = []
    for viejo, nuevo in ((os.path.join(base, REGISTRO_ANTERIOR), cfg.dir_registro),
                         (os.path.join(base, "Registro_%s.txt" % REGISTRO_ANTERIOR), cfg.log_txt)):
        if os.path.exists(viejo) and not os.path.exists(nuevo):
            try:
                os.rename(viejo, nuevo)
                hechos.append(os.path.basename(nuevo))
            except OSError:
                pass
    return hechos


def cargar_config(ruta: str) -> Config:
    with open(ruta, encoding="utf8") as fh:
        return Config(json.load(fh), ruta)


# ----------------------------------------------------------------------------- índice de Documentos
def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for c in iter(lambda: fh.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


class Indice:
    """Foto de los documentos ya organizados: sirve para detectar repetidos, versiones y sugerir carpeta."""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.archivos = []
        self.carpetas = []      # destinos que se ofrecen en el desplegable
        self.existentes = []    # todas las carpetas que ya existen (incluye las de duplicados)
        self._hash = {}
        self.por_tam = collections.defaultdict(list)
        self.por_base = collections.defaultdict(list)
        self._construir()
        self._similitud()

    def _construir(self):
        cfg = self.cfg
        for root, dirs, files in os.walk(cfg.doc):
            rel_root = pl.logica(os.path.relpath(root, cfg.doc))
            rel_root = "" if rel_root == "." else rel_root
            permitidos = []
            for d in sorted(dirs):
                if d in CODE_DIRS or d.startswith(".") or d.endswith(".app"):
                    continue
                reld = rel_root + "/" + d if rel_root else d       # siempre «/» (os.path.join mezclaba «/» y «\\» en Windows)
                z = cfg.zona(reld)
                if z == "protegida":
                    continue
                permitidos.append(d)
                if z == "libre" and reld.count("/") <= 5:
                    self.existentes.append(nfc(reld))
                    if d != cfg.carpeta_dup:
                        self.carpetas.append(nfc(reld))
            dirs[:] = permitidos
            if rel_root and cfg.zona(rel_root) != "libre":
                continue
            r_n = norm(rel_root)
            if any(self._en(r_n, p) for p in cfg.no_indexar):
                continue
            for f in files:
                if f.startswith(".") or f.startswith("~$"):
                    continue
                p = os.path.join(root, f)
                try:
                    st = os.lstat(p)
                except OSError:
                    continue
                if os.path.islink(p):
                    continue
                e = {"path": p, "rel": nfc(os.path.join(rel_root, f) if rel_root else f), "dir": nfc(rel_root),
                     "nombre": f, "size": st.st_size, "mtime": st.st_mtime,
                     "birth": getattr(st, "st_birthtime", st.st_mtime),
                     "dup": os.path.basename(root) == cfg.carpeta_dup}
                self.archivos.append(e)
                if st.st_size > 0:
                    self.por_tam[st.st_size].append(e)
                self.por_base[clave_base(f)].append(e)
        self.carpetas = sorted(set(self.carpetas), key=lambda x: norm(x))

    @staticmethod
    def _en(r, pref):
        return r == pref or r.startswith(pref + "/")

    def hash(self, e) -> str:
        p = e["path"]
        if p not in self._hash:
            self._hash[p] = sha256(p)
        return self._hash[p]

    # -- búsquedas
    def identicos(self, path: str, size: int):
        if size <= 0 or size not in self.por_tam:
            return []
        h = sha256(path)
        return [e for e in self.por_tam[size] if self.hash(e) == h]

    def versiones(self, nombre: str):
        return [e for e in self.por_base.get(clave_base(nombre), []) if not e["dup"]]

    # -- similitud por palabras (sin IA externa)
    def _similitud(self):
        tc = collections.defaultdict(collections.Counter)
        for e in self.archivos:
            if e["dup"] or not e["dir"]:
                continue
            for t in set(tokens(os.path.splitext(e["nombre"])[0])):
                tc[e["dir"]][t] += 1
        for d in self.carpetas:
            for part in d.split(os.sep)[-2:]:
                for t in tokens(part.replace("_", " ")):
                    tc[d][t] += 2
        df = collections.Counter()
        for c in tc.values():
            for t in c:
                df[t] += 1
        n = max(1, len(tc))
        self.tok_carpeta = tc
        self.idf = {t: math.log((n + 1) / (df[t] + 0.5)) for t in df}
        self.idf_max = max(self.idf.values()) if self.idf else 1.0

    def parecido(self, nombre: str):
        tk = set(tokens(os.path.splitext(nombre)[0]))
        if not tk:
            return None
        den = sum(self.idf.get(t, self.idf_max) for t in tk) or 1.0
        mejor = None
        for d, c in self.tok_carpeta.items():
            compartidos = [t for t in tk if t in c]
            if not compartidos:
                continue
            score = sum(self.idf[t] for t in compartidos) / den
            raros = [t for t in compartidos if self.idf[t] >= 0.7 * self.idf_max]
            if score >= 0.45 and (len(compartidos) >= 2 or raros):
                if not mejor or score > mejor[1]:
                    mejor = (d, score, compartidos)
        return mejor


# ----------------------------------------------------------------------------- resolución de carpetas
def resolver_dir(cfg: Config, rel: str) -> str:
    """Reutiliza carpetas existentes aunque difieran en tildes/mayúsculas; el resto se crea tal cual."""
    cur, out = cfg.doc, []
    for comp in [c for c in rel.split("/") if c]:
        hit = None
        if os.path.isdir(cur):
            for e in os.listdir(cur):
                if norm(e) == norm(comp) and os.path.isdir(os.path.join(cur, e)):
                    hit = e
                    break
        out.append(nfc(hit) if hit else comp)
        cur = os.path.join(cur, hit or comp)
    return "/".join(out)


def proceso_de(rel_dir: str, cfg: "Config" = None) -> str:
    """El «proceso» de una carpeta: su primer nivel, o los dos primeros si el primero es una carpeta contenedora
    (Ajustes → carpetas_contenedoras: p. ej. el nombre de tu organización)."""
    p = [x for x in rel_dir.split("/") if x]
    if not p:
        return ""
    if cfg is not None and norm(p[0]) in cfg.contenedoras and len(p) >= 2:
        return p[0] + "/" + p[1]
    return p[0]


def validar_destino(cfg: Config, rel: str):
    """Devuelve (rel_real, error). Garantiza que el destino quede dentro de Documentos y fuera de zonas protegidas."""
    rel = (rel or "").strip()
    if rel.startswith("/") or rel.startswith("~"):
        return None, "ruta de destino no válida (debe ser relativa a Documentos)"
    rel = rel.rstrip("/")
    if not rel:
        return None, "destino vacío"
    partes = rel.split("/")
    if any(p in ("", ".", "..") or p.startswith(".") for p in partes):
        return None, "ruta de destino no válida"
    if "\x00" in rel:
        return None, "ruta de destino no válida"
    real = resolver_dir(cfg, rel)
    if cfg.zona(real) in ("protegida", "ancestro"):
        return None, "esa carpeta está protegida (proyectos de código o zonas en uso)"
    ab = os.path.realpath(os.path.join(cfg.doc, real))
    if not (ab == cfg.doc or ab.startswith(cfg.doc + os.sep)):
        return None, "el destino queda fuera de Documentos"
    return real, None


# ----------------------------------------------------------------------------- escaneo y clasificación
def _regla(cfg: Config, nombre: str):
    """Prueba cada regla con el nombre tal cual y con «_», «-» y «.» como espacios: así «\\bprog\\b» reconoce
    «Resolucion_PROG_2026.docx» (el guion bajo cuenta como letra para \\b) y «plan_de_mejoramiento» sigue valiendo."""
    n = norm(nombre)
    n2 = re.sub(r"[_\-.]+", " ", n)
    for nom, rx, dest, origen in cfg.reglas:
        if rx.search(n) or rx.search(n2):
            return nom, dest, origen
    return None


def _contar_carpeta(path: str, tope: int = 50000):
    n = tam = 0
    ultimo = 0.0
    for r, d, f in os.walk(path):
        d[:] = [x for x in d if not x.startswith(".")]
        for x in f:
            if x.startswith("."):
                continue
            try:
                st = os.lstat(os.path.join(r, x))
            except OSError:
                continue
            n += 1
            tam += st.st_size
            ultimo = max(ultimo, st.st_mtime)
            if n >= tope:
                return n, tam, ultimo
    return n, tam, ultimo


def escanear(cfg: Config, origenes=None, indice: Indice = None, ahora: float = None):
    ahora = ahora or time.time()
    # ¿macOS dejó a la app leer las carpetas? (la primera vez pregunta; si se negó, lo explicamos con claridad)
    for etiqueta, ruta in [("Documentos", cfg.doc)] + [(k.capitalize(), p) for k, p in cfg.origenes.items() if os.path.isdir(p)]:
        try:
            os.listdir(ruta)
        except PermissionError:
            return {"error": "macOS no ha dado permiso a la app para leer la carpeta «%s». Abre Ajustes del Sistema → "
                             "Privacidad y seguridad → Archivos y carpetas (o Acceso total al disco), activa «Ranvi_Asistente_IA» "
                             "y vuelve a intentarlo." % etiqueta}
    idx = indice or Indice(cfg)
    filas, ignorados = [], []
    for clave in (origenes or list(cfg.origenes.keys())):
        base = cfg.origenes.get(clave)
        if not base or not os.path.isdir(base):
            continue
        for nombre in sorted(os.listdir(base), key=lambda x: norm(x)):
            p = os.path.join(base, nombre)
            mot = cfg.ignorar(nombre) or ("archivo del sistema" if nombre in pl.ARCHIVOS_DE_SISTEMA else None)
            try:
                st = os.lstat(p)
            except OSError:
                continue
            if mot is None and os.path.islink(p):
                mot = "acceso directo / enlace"
            if mot:
                if nombre not in pl.ARCHIVOS_DE_SISTEMA:
                    ignorados.append({"origen": clave, "nombre": nombre, "motivo": mot})
                continue
            es_dir = os.path.isdir(p)
            fila = {"id": f"{clave}/{nombre}", "origen": clave, "nombre": nombre, "carpeta": es_dir,
                    "mtime": datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M"),
                    "n_archivos": 0, "tam": st.st_size, "estado": "nuevo", "destino": "", "motivo": "",
                    "coincide": None, "nombre_final": nombre, "nombre_estandar": nombre, "marcado": True,
                    "confianza": "baja"}
            mt = st.st_mtime
            if es_dir:
                n, tam, ult = _contar_carpeta(p)
                fila["n_archivos"], fila["tam"] = n, tam
                mt = max(mt, ult)
                if n == 0:
                    ignorados.append({"origen": clave, "nombre": nombre, "motivo": "carpeta vacía"})
                    continue
            _clasificar(cfg, idx, fila, p, nombre, es_dir, st, mt, ahora)
            filas.append(fila)
    resumen = {"total": len(filas), "marcados": sum(1 for f in filas if f["marcado"]),
               "identicos": sum(1 for f in filas if f["estado"] == "identico"),
               "versiones": sum(1 for f in filas if f["estado"] == "version"),
               "sin_destino": sum(1 for f in filas if f["confianza"] == "baja" and f["estado"] == "nuevo"),
               "recientes": sum(1 for f in filas if f["estado"] == "reciente"), "ignorados": len(ignorados)}
    return {"filas": filas, "ignorados": ignorados, "resumen": resumen, "carpetas": idx.carpetas,
            "existentes": sorted(set(idx.existentes))}


def _clasificar(cfg, idx, fila, path, nombre, es_dir, st, mtime, ahora):
    fecha = datetime.date.fromtimestamp(st.st_mtime)
    fila["nombre_estandar"] = nombre if es_dir else nombre_estandar(nombre, fecha, cfg)
    estado, destino, motivo, coincide, confianza = "nuevo", None, "", None, "baja"

    if not es_dir:
        # 1) idéntico a algo que ya tienes
        ig = idx.identicos(path, st.st_size)
        if ig:
            orig = sorted([e for e in ig if not e["dup"]] or ig, key=lambda e: e["birth"])[0]
            estado, coincide, confianza = "identico", orig["rel"], "alta"
            if cfg.modo_dup == "apartar":
                destino = (proceso_de(orig["dir"], cfg) or "_Bandeja_de_entrada") + "/" + cfg.carpeta_dup
                motivo = "Idéntico a «%s». Se aparta en la carpeta de duplicados de ese proceso." % orig["rel"]
            else:
                destino = orig["dir"]
                motivo = "Idéntico a «%s» (ya lo tienes). Desmarcado: se queda donde está." % orig["rel"]
                fila["marcado"] = False
        else:
            # 2) otra versión de un documento existente
            ver = idx.versiones(nombre)
            if ver:
                ref = sorted(ver, key=lambda e: e["mtime"])[-1]
                estado, coincide, confianza = "version", ref["rel"], "alta"
                destino = ref["dir"]
                motivo = "Parece una nueva versión de «%s»: se guarda junto a ella con el prefijo %s." % (ref["rel"], cfg.prefijo)
    # 3) reglas
    if destino is None:
        r = _regla(cfg, nombre)
        if r:
            destino, motivo, confianza = r[1], "Regla: %s" % r[0] + (" (tuya)" if r[2] == "usuario" else ""), "alta"
    # 4) parecido con lo que ya hay
    if destino is None and not es_dir:
        pa = idx.parecido(nombre)
        if pa:
            destino, confianza = pa[0], "media"
            motivo = "Se parece a documentos de esa carpeta (palabras: %s)." % ", ".join(pa[2][:4])
    # 5) sin destino claro
    if destino is None:
        destino = cfg.sin_destino
        motivo = "No reconozco este documento: va a la carpeta de pendientes."
        fila["marcado"] = False if estado == "nuevo" else fila["marcado"]

    real, err = validar_destino(cfg, destino)
    if err:
        real = resolver_dir(cfg, cfg.sin_destino)
        motivo += " (destino sugerido no permitido: %s)" % err
        confianza, fila["marcado"] = "baja", False
    fila["destino"] = nfc(real)
    fila["estado"], fila["coincide"], fila["confianza"], fila["motivo"] = estado, coincide, confianza, motivo

    # nombre final
    final = fila["nombre_estandar"] if (cfg.estandar and not es_dir) else nombre
    if estado == "version" and not final.startswith(cfg.prefijo):
        final = cfg.prefijo + final
    fila["nombre_final"] = final

    # archivos recientes: puede que sigan descargándose
    if (ahora - mtime) < cfg.edad_min * 60:
        fila["estado_previo"], fila["estado"] = estado, "reciente"
        fila["marcado"] = False
        fila["motivo"] = "Modificado hace menos de %d minutos (¿sigue descargándose?). " % cfg.edad_min + fila["motivo"]


# ----------------------------------------------------------------------------- aplicar y deshacer
def _log(cfg, linea):
    os.makedirs(os.path.dirname(cfg.log_txt), exist_ok=True)
    with open(cfg.log_txt, "a", encoding="utf8") as fh:
        fh.write(linea + "\n")


def _unico(dir_abs: str, nombre: str) -> str:
    stem, ext = os.path.splitext(nombre)
    cand, i = nombre, 2
    while os.path.lexists(os.path.join(dir_abs, cand)):
        cand = "%s_dup%d%s" % (stem, i, ext)
        i += 1
    return cand


def aplicar(cfg: Config, items, ahora: datetime.datetime = None, tipo: str = None):
    """items: [{'origen','nombre','destino','nombre_final'}]. Revalida todo contra el disco; nunca confía en rutas del cliente."""
    ahora = ahora or datetime.datetime.now()
    lote_id = ahora.strftime("%Y%m%d_%H%M%S")
    lote = {"id": lote_id, "fecha": ahora.strftime("%Y-%m-%d %H:%M:%S"), "estado": "aplicado", "items": []}
    if tipo:
        lote["tipo"] = tipo                  # p. ej. «automatico»: lo organizó Ranvi solo, con una regla autorizada
    resultados = []
    _log(cfg, "\n=== Lote %s (%s) ===" % (lote_id, lote["fecha"]))
    for it in items:
        res = {"nombre": it.get("nombre", ""), "estado": "error", "detalle": ""}
        try:
            origen = it.get("origen")
            nombre = it.get("nombre", "")
            base = cfg.origenes.get(origen)
            if not base or not nombre or "/" in nombre or nombre in (".", "..") or "\x00" in nombre:
                res["detalle"] = "origen o nombre no válido"
                resultados.append(res)
                continue
            src = os.path.join(base, nombre)
            if not os.path.lexists(src):
                res["detalle"] = "ya no está en el origen"
                resultados.append(res)
                continue
            if os.path.islink(src):
                res["detalle"] = "es un enlace: no se mueve"
                resultados.append(res)
                continue
            if cfg.ignorar(nombre):
                res["detalle"] = "tipo de archivo que la app no mueve"
                resultados.append(res)
                continue
            real, err = validar_destino(cfg, it.get("destino"))
            if err:
                res["detalle"] = err
                resultados.append(res)
                continue
            dest_abs = os.path.join(cfg.doc, real)
            final = sanear_nombre(it.get("nombre_final") or nombre)
            if not final or final in (".", ".."):
                res["detalle"] = "nombre final no válido"
                resultados.append(res)
                continue
            if os.stat(base).st_dev != os.stat(cfg.doc).st_dev:
                res["detalle"] = "Documentos y el origen están en volúmenes distintos: no se mueve"
                resultados.append(res)
                continue
            os.makedirs(dest_abs, exist_ok=True)
            if os.path.basename(dest_abs) == cfg.carpeta_dup:
                final = _unico(dest_abs, final)
            dst = os.path.join(dest_abs, final)
            if os.path.lexists(dst):
                res["estado"], res["detalle"] = "omitido", "ya existe «%s» en el destino: no se sobrescribe" % final
                _log(cfg, "OMITIDO | %s/%s | %s/%s (ya existe)" % (origen, nombre, real, final))
                resultados.append(res)
                continue
            st = os.lstat(src)
            os.rename(src, dst)
            lote["items"].append({"origen": origen, "src": src, "dst": dst, "dst_rel": nfc(os.path.join(real, final)),
                                  "carpeta": os.path.isdir(dst), "size": st.st_size, "mtime_ns": st.st_mtime_ns})
            res.update({"estado": "movido", "detalle": "", "destino": nfc(os.path.join(real, final))})
            _log(cfg, "MOVIDO | %s/%s | %s" % (origen, nombre, nfc(os.path.join(real, final))))
        except OSError as e:
            res["detalle"] = "error del sistema: %s" % e
            _log(cfg, "ERROR | %s | %s" % (it.get("nombre"), e))
        resultados.append(res)
    if lote["items"]:
        os.makedirs(cfg.dir_registro, exist_ok=True)
        _guardar_lote(cfg, lote)
    return {"lote": lote_id if lote["items"] else None, "resultados": resultados,
            "movidos": sum(1 for r in resultados if r["estado"] == "movido")}


def _ruta_lote(cfg, lote_id):
    return os.path.join(cfg.dir_registro, "lote_%s.json" % lote_id)


def _guardar_lote(cfg, lote):
    p = _ruta_lote(cfg, lote["id"])
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf8") as fh:
        json.dump(lote, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def listar_lotes(cfg: Config):
    out = []
    if os.path.isdir(cfg.dir_registro):
        for f in sorted(os.listdir(cfg.dir_registro), reverse=True):
            if f.startswith("lote_") and f.endswith(".json"):
                try:
                    with open(os.path.join(cfg.dir_registro, f), encoding="utf8") as fh:
                        d = json.load(fh)
                    out.append({"id": d["id"], "fecha": d["fecha"], "estado": d["estado"], "n": len(d["items"]),
                                "tipo": d.get("tipo", "organizar"), "pendientes": sum(1 for i in d["items"] if not i.get("deshecho")),
                                "ejemplos": [nfc(os.path.basename(i.get("dst") or i.get("src") or "")) for i in d["items"][:3]]})
                except (OSError, ValueError, KeyError):
                    continue
    return out


def deshacer(cfg: Config, lote_id: str = None):
    lotes = [l for l in listar_lotes(cfg) if l["estado"] in ("aplicado", "parcial")]
    if lote_id is None:
        if not lotes:
            return {"error": "no hay ninguna tanda que deshacer"}
        lote_id = lotes[0]["id"]
    p = _ruta_lote(cfg, lote_id)
    if not os.path.exists(p):
        return {"error": "no encuentro esa tanda"}
    with open(p, encoding="utf8") as fh:
        lote = json.load(fh)
    res, pendientes = [], 0
    _log(cfg, "\n=== Deshacer lote %s (%s) ===" % (lote_id, datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    for it in reversed(lote["items"]):
        if it.get("deshecho"):
            continue
        r = {"nombre": os.path.basename(it["src"]), "estado": "error", "detalle": ""}
        dst, src = it["dst"], it["src"]
        try:
            if not os.path.lexists(dst):
                r["detalle"] = "ya no está en el destino (¿lo moviste o renombraste?)"
            elif os.path.lexists(src):
                r["detalle"] = "ya hay algo con ese nombre en el origen: no se sobrescribe"
            elif not os.path.isdir(os.path.dirname(src)):
                r["detalle"] = "la carpeta de origen ya no existe"
            else:
                st = os.lstat(dst)
                if not it.get("carpeta") and (st.st_size != it["size"] or st.st_mtime_ns != it["mtime_ns"]):
                    r["detalle"] = "el archivo cambió desde que se movió: se deja donde está"
                else:
                    os.rename(dst, src)
                    it["deshecho"] = True
                    r.update({"estado": "devuelto", "detalle": ""})
                    _log(cfg, "DEVUELTO | %s | %s" % (it["dst_rel"], src))
        except OSError as e:
            r["detalle"] = "error del sistema: %s" % e
        if r["estado"] != "devuelto":
            pendientes += 1
        res.append(r)
    lote["estado"] = "deshecho" if pendientes == 0 else "parcial"
    _guardar_lote(cfg, lote)
    return {"lote": lote_id, "resultados": res, "devueltos": sum(1 for r in res if r["estado"] == "devuelto"),
            "pendientes": pendientes}


# ----------------------------------------------------------------------------- reglas y ajustes
def agregar_regla(cfg: Config, contiene: str, destino: str, nombre: str = None):
    contiene = (contiene or "").strip()
    if len(contiene) < 3:
        return {"error": "escribe al menos 3 letras para la palabra clave"}
    real, err = validar_destino(cfg, destino)
    if err:
        return {"error": err}
    regla = {"nombre": nombre or ("Tu regla: " + contiene), "patron": re.escape(norm(contiene)), "destino": real,
             "origen": "usuario"}
    cfg.data.setdefault("reglas", []).insert(0, regla)
    cfg.guardar()
    cfg.reglas.insert(0, (regla["nombre"], re.compile(regla["patron"], re.I), regla["destino"], "usuario"))
    return {"ok": True, "regla": regla}


def quitar_regla(cfg: Config, nombre: str):
    antes = len(cfg.data.get("reglas", []))
    cfg.data["reglas"] = [r for r in cfg.data.get("reglas", []) if not (r["nombre"] == nombre and r.get("origen") == "usuario")]
    if len(cfg.data["reglas"]) == antes:
        return {"error": "solo se pueden quitar las reglas creadas por ti"}
    cfg.guardar()
    cfg.reglas = [x for x in cfg.reglas if not (x[0] == nombre and x[3] == "usuario")]
    return {"ok": True}


def ajustes(cfg: Config, cambios: dict):
    if "nombre_estandar" in cambios:
        cfg.data["nombre_estandar"] = cfg.estandar = bool(cambios["nombre_estandar"])
    if cambios.get("duplicados") in ("apartar", "avisar"):
        cfg.data["duplicados"] = cfg.modo_dup = cambios["duplicados"]
    if "edad_minima_minutos" in cambios:
        v = max(0, min(1440, int(cambios["edad_minima_minutos"])))
        cfg.data["edad_minima_minutos"] = cfg.edad_min = v
    vig = cfg.data.setdefault("vigilancia", {})
    if "vigilancia_activa" in cambios:
        vig["activa"] = cfg.vig["activa"] = bool(cambios["vigilancia_activa"])
    if "mostrar_siempre" in cambios:
        vig["mostrar_siempre"] = cfg.vig["mostrar_siempre"] = bool(cambios["mostrar_siempre"])
    if "min_archivos" in cambios:
        vig["min_archivos"] = cfg.vig["min_archivos"] = max(1, min(500, int(cambios["min_archivos"])))
    if "horas_aviso" in cambios:
        vig["horas_aviso"] = cfg.vig["horas_aviso"] = max(0.0, min(240.0, float(cambios["horas_aviso"])))
    if "recordar_minutos" in cambios:
        vig["recordar_minutos"] = cfg.vig["recordar_minutos"] = max(1, min(1440, int(cambios["recordar_minutos"])))
    cfg.guardar()
    return {"ok": True}


# ----------------------------------------------------------------------------- buscar en Documentos
def buscar(idx: Indice, consulta: str, tope: int = 40):
    """Busca por nombre y carpeta (sin tildes, por prefijo de palabra). Primero lo que coincide en el nombre y lo más reciente."""
    palabras = [w for w in re.split(r"[^a-z0-9]+", norm(consulta)) if w]
    if not palabras:
        return []
    ahora = time.time()
    res = []

    def puntuar(nombre, rel):
        n, r = norm(nombre), norm(rel)
        nw = re.split(r"[^a-z0-9]+", n)
        total = 0
        for w in palabras:
            if any(x.startswith(w) for x in nw):
                total += 3
            elif w in n:
                total += 2
            elif w in r:
                total += 1
            else:
                return 0
        return total

    for e in idx.archivos:
        if e["dup"]:
            continue
        p = puntuar(e["nombre"], e["rel"])
        if p:
            edad_dias = max(0.0, (ahora - e["mtime"]) / 86400)
            res.append((p + max(0.0, 1.5 - edad_dias / 120), {"tipo": "archivo", "nombre": nfc(e["nombre"]), "rel": e["rel"],
                        "dir": e["dir"], "mtime": datetime.datetime.fromtimestamp(e["mtime"]).strftime("%Y-%m-%d"), "tam": e["size"]}))
    for c in idx.carpetas:
        p = puntuar(os.path.basename(c), c)
        if p:
            res.append((p + 0.5, {"tipo": "carpeta", "nombre": nfc(os.path.basename(c)), "rel": c, "dir": nfc(os.path.dirname(c)),
                                  "mtime": "", "tam": 0}))
    res.sort(key=lambda x: -x[0])
    return [r for _, r in res[:tope]]


def _fragmento(texto: str, palabras, ancho: int = 70) -> str:
    """Un trozo del texto alrededor de la primera palabra encontrada (sin tildes ni mayúsculas para comparar)."""
    plano = norm(texto)
    if len(plano) != len(texto):                   # la normalización cambió la longitud: no se puede ubicar
        plano = texto.lower()
    pos = [plano.find(w) for w in palabras if plano.find(w) >= 0]
    if not pos:
        return ""
    i = min(pos)
    a, b = max(0, i - ancho), min(len(texto), i + ancho)
    return ("…" if a else "") + re.sub(r"\s+", " ", texto[a:b]).strip() + ("…" if b < len(texto) else "")


EXT_BUSCABLES = {".txt", ".md", ".csv", ".docx", ".xlsx", ".pptx", ".pdf", ".rtf", ".eml", ".html", ".htm", ".json", ".xml"}


def _buscar_leyendo(cfg: Config, palabras, leer_texto, tiempo: float = 10.0, max_archivos: int = 4000):
    """Búsqueda por contenido cuando el sistema no trae índice (Windows, Linux): lee los documentos de texto más recientes
    con un tope de tiempo y de archivos. Todo queda local."""
    if not leer_texto:
        return []
    limite = time.time() + tiempo
    vistos, hallados = 0, []
    for raiz, dirs, archivos in os.walk(cfg.doc):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in CODE_DIRS]
        for f in archivos:
            if os.path.splitext(f)[1].lower() not in EXT_BUSCABLES or f.startswith(("~$", ".")):
                continue
            vistos += 1
            if vistos > max_archivos or time.time() > limite:
                return hallados
            ruta = os.path.join(raiz, f)
            try:
                t = norm(leer_texto(ruta) or "")
            except Exception:
                continue
            if all(w in t for w in palabras):
                hallados.append(ruta)
    return hallados


def buscar_contenido(cfg: Config, consulta: str, leer_texto=None, tope: int = 12):
    """Busca DENTRO de los documentos con el índice de Spotlight de tu Mac (mdfind): todo queda local. Solo devuelve
    archivos de Documentos; los fragmentos se sacan de los primeros resultados."""
    palabras = [w for w in re.split(r"[^a-z0-9]+", norm(consulta)) if len(w) >= 2][:6]
    if not palabras or not os.path.isdir(cfg.doc):
        return []
    if pl.busca_con_indice_del_sistema():
        candidatas = pl.buscar_en_indice(cfg.doc, palabras)
    else:                                                  # sin índice del sistema: se leen los documentos de texto, con tiempo tope
        candidatas = _buscar_leyendo(cfg, palabras, leer_texto)
    raiz = os.path.realpath(cfg.doc)
    res = []
    for linea in candidatas:
        ruta = os.path.realpath(linea.strip())
        if not ruta.startswith(raiz + os.sep) or not os.path.isfile(ruta):
            continue
        rel = nfc(pl.logica(os.path.relpath(ruta, raiz)))
        partes = rel.split(os.sep)
        if any(p.startswith(".") or p.startswith("~$") or p in CODE_DIRS or p.endswith(".app") for p in partes):
            continue
        try:
            mt = os.path.getmtime(ruta)
        except OSError:
            continue
        res.append((mt, ruta, rel))
    res.sort(reverse=True)                                              # lo más reciente primero
    out = []
    for i, (mt, ruta, rel) in enumerate(res[:tope]):
        frag = ""
        if leer_texto and i < 8:
            try:
                frag = _fragmento(leer_texto(ruta) or "", palabras)
            except Exception:
                frag = ""
        out.append({"tipo": "archivo", "nombre": nfc(os.path.basename(ruta)), "rel": rel, "dir": nfc(os.path.dirname(rel)),
                    "mtime": datetime.datetime.fromtimestamp(mt).strftime("%Y-%m-%d"), "tam": 0, "fragmento": frag})
    return out


# ----------------------------------------------------------------------------- soltar archivos (desde cualquier carpeta)
def _ruta_soltable(cfg: Config, ruta: str):
    """Devuelve (ruta_real, error). Solo archivos o carpetas del usuario; nada del sistema, de la app ni de zonas protegidas."""
    if not ruta or not os.path.isabs(ruta) or "\x00" in ruta:
        return None, "ruta no válida"
    if os.path.islink(ruta):
        return None, "es un enlace: no se mueve"
    real = os.path.realpath(ruta)
    casa = cfg.casa
    privadas = [os.path.join(casa, x) + os.sep for x in ("Library", "AppData")]      # datos de programas: macOS y Windows
    if not real.startswith(casa + os.sep) or any(real.startswith(x) for x in privadas):
        return None, "solo se guardan archivos de tus carpetas"
    if not os.path.exists(real):
        return None, "ya no existe"
    if real == cfg.doc or real.endswith(".app"):
        return None, "eso no se puede mover"
    if cfg.ignorar(os.path.basename(real)):
        return None, "tipo de archivo que la app no mueve"
    if real.startswith(cfg.doc + os.sep):
        rel = pl.logica(os.path.relpath(real, cfg.doc))
        if cfg.zona(rel) != "libre":
            return None, "está en una zona protegida de Documentos"
    return real, None


def proponer_rutas(cfg: Config, rutas, indice: Indice = None, ahora: float = None):
    """Para «Soltar en Ranvi»: a qué carpeta de Documentos iría cada archivo (misma lógica que Descargas/Escritorio)."""
    idx = indice or Indice(cfg)
    ahora = ahora or time.time()
    out = []
    for ruta in rutas[:50]:
        real, err = _ruta_soltable(cfg, ruta)
        nombre = os.path.basename(ruta or "")
        if err:
            out.append({"ruta": ruta, "nombre": nombre, "error": err})
            continue
        st = os.lstat(real)
        es_dir = os.path.isdir(real)
        if real.startswith(cfg.doc + os.sep):            # ya está en Documentos: que no se vea a sí mismo como repetido
            for lista in list(idx.por_tam.values()) + list(idx.por_base.values()):
                lista[:] = [e for e in lista if os.path.realpath(e["path"]) != real]
        fila = {"id": real, "origen": "soltado", "nombre": nombre, "carpeta": es_dir, "n_archivos": 0, "tam": st.st_size,
                "estado": "nuevo", "destino": "", "motivo": "", "coincide": None, "nombre_final": nombre,
                "nombre_estandar": nombre, "marcado": True, "confianza": "baja"}
        _clasificar(cfg, idx, fila, real, nombre, es_dir, st, st.st_mtime, ahora + cfg.edad_min * 60 + 1)  # soltado = ya listo
        fila["ruta"] = real
        fila["ya_en_destino"] = os.path.dirname(real) == os.path.join(cfg.doc, fila["destino"])
        out.append(fila)
    return out


TIPOS_LOTE = {"soltado": ("_s", "soltado en Ranvi"), "limpieza": ("_l", "limpieza de Documentos")}


def aplicar_rutas(cfg: Config, items, ahora: datetime.datetime = None, tipo: str = "soltado"):
    """Mueve archivos soltados (ruta absoluta) a su carpeta de Documentos. Mismas garantías que aplicar(): no borra, no
    sobrescribe, queda registrado y se puede deshacer. «Limpieza» lo usa también para mover o renombrar dentro de
    Documentos (tipo="limpieza": el lote queda marcado así)."""
    ahora = ahora or datetime.datetime.now()
    sufijo, texto = TIPOS_LOTE.get(tipo, TIPOS_LOTE["soltado"])
    lote_id = ahora.strftime("%Y%m%d_%H%M%S") + sufijo
    lote = {"id": lote_id, "fecha": ahora.strftime("%Y-%m-%d %H:%M:%S"), "estado": "aplicado", "tipo": tipo, "items": []}
    resultados = []
    _log(cfg, "\n=== Lote %s (%s, %s) ===" % (lote_id, lote["fecha"], texto))
    for it in items:
        res = {"nombre": os.path.basename(it.get("ruta", "")), "estado": "error", "detalle": ""}
        try:
            src, err = _ruta_soltable(cfg, it.get("ruta", ""))
            if not err:
                real, err = validar_destino(cfg, it.get("destino"))
            if err:
                res["detalle"] = err
                resultados.append(res)
                continue
            dest_abs = os.path.join(cfg.doc, real)
            final = sanear_nombre(it.get("nombre_final") or os.path.basename(src))
            if os.stat(os.path.dirname(src)).st_dev != os.stat(cfg.doc).st_dev:
                res["detalle"] = "está en otro disco: no se mueve"
                resultados.append(res)
                continue
            os.makedirs(dest_abs, exist_ok=True)
            if os.path.basename(dest_abs) == cfg.carpeta_dup:
                final = _unico(dest_abs, final)
            dst = os.path.join(dest_abs, final)
            if os.path.lexists(dst):
                res["estado"], res["detalle"] = "omitido", "ya existe «%s» en el destino: no se sobrescribe" % final
                resultados.append(res)
                continue
            st = os.lstat(src)
            os.rename(src, dst)
            lote["items"].append({"origen": tipo, "src": src, "dst": dst, "dst_rel": nfc(os.path.join(real, final)),
                                  "carpeta": os.path.isdir(dst), "size": st.st_size, "mtime_ns": st.st_mtime_ns})
            res.update({"estado": "movido", "destino": nfc(os.path.join(real, final))})
            _log(cfg, "MOVIDO | %s | %s" % (src, nfc(os.path.join(real, final))))
        except OSError as e:
            res["detalle"] = "error del sistema: %s" % e
        resultados.append(res)
    if lote["items"]:
        os.makedirs(cfg.dir_registro, exist_ok=True)
        _guardar_lote(cfg, lote)
    return {"lote": lote_id if lote["items"] else None, "resultados": resultados,
            "movidos": sum(1 for r in resultados if r["estado"] == "movido")}
