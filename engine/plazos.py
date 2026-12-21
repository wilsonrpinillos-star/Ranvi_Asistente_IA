# -*- coding: utf-8 -*-
"""Plazos: qué hay que entregar o responder y para cuándo, según lo que dicen los documentos, el correo y el calendario.

  * Días hábiles de Colombia (sábados, domingos y festivos, con la Ley Emiliani y los que dependen de la Pascua).
  * Derechos de petición (Ley 1755 de 2015): 15 días hábiles; 10 si piden documentos o información; 30 si es una consulta.
    Se cuentan desde el día hábil siguiente a la llegada.
  * Fechas explícitas cerca de «a más tardar», «plazo», «fecha límite», «vence», «hasta el», «antes del»…
  * Plazos relativos: «dentro de los 10 días hábiles», «en un término de cinco (5) días»…

Todo ocurre en el Mac: lee el texto de los documentos y lo que la app le pasa del Calendario y de Mail; no usa Internet.
Solo biblioteca estándar (los PDF se leen con el extractor de la app, que usa PDFKit de macOS).
"""
from __future__ import annotations

import datetime as dt
import email
import email.policy
import hashlib
import json
import os
import re
import subprocess
import threading
import time
import zipfile

import almacen as al
import festivos as fv
import plataforma as pl
import ranvi_core as oc

# ----------------------------------------------------------------------------- días hábiles (festivos del país elegido)
_PAIS = "CO"                        # Ajustes → Tú y tu organización; lo fija configuracion.aplicar


def fijar_pais(codigo: str) -> None:
    global _PAIS
    _PAIS = codigo if codigo in fv.PAISES else "ninguno"


def pascua(anio: int) -> dt.date:
    return fv.pascua(anio)


def festivos(anio: int) -> set:
    return fv.festivos(_PAIS, anio)


_DIAS_PROPIOS: set = set()          # días no hábiles propios (Ajustes → Jornada y días); los fija configuracion.aplicar


def fijar_dias_propios(dias) -> None:
    global _DIAS_PROPIOS
    _DIAS_PROPIOS = set(dias)


def es_propio(d: dt.date) -> bool:
    return d in _DIAS_PROPIOS


def es_habil(d: dt.date) -> bool:
    return d.weekday() < 5 and d not in festivos(d.year) and d not in _DIAS_PROPIOS


def sumar_habiles(desde: dt.date, n: int) -> dt.date:
    """El n-ésimo día hábil DESPUÉS de «desde» (el día de llegada no cuenta)."""
    d, k = desde, 0
    while k < n:
        d += dt.timedelta(days=1)
        if es_habil(d):
            k += 1
    return d


def habiles_hasta(hoy: dt.date, fecha: dt.date) -> int:
    """Días hábiles que quedan (0 = vence hoy; negativo = vencido)."""
    if fecha == hoy:
        return 0
    paso = 1 if fecha > hoy else -1
    d, n = hoy, 0
    while d != fecha:
        d += dt.timedelta(days=paso)
        if es_habil(d) or d == fecha:
            n += paso
    return n


# ----------------------------------------------------------------------------- fechas y plazos en un texto
MESES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
         "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
         "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8, "sep": 9, "sept": 9,
         "oct": 10, "nov": 11, "dic": 12}
NUMEROS = {"un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8,
           "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15, "dieciseis": 16,
           "diecisiete": 17, "dieciocho": 18, "diecinueve": 19, "veinte": 20, "veinticinco": 25, "treinta": 30,
           "cuarenta": 40, "cuarenta y cinco": 45, "sesenta": 60, "noventa": 90}

_RX_FECHA = re.compile(
    r"(?P<d1>\d{1,2})\s*(?:de\s+)?(?P<mes>" + "|".join(sorted(MESES, key=len, reverse=True)) + r")\.?(?:\s*(?:de|del)?\s*(?P<a1>\d{4}))?\b"
    r"|(?P<d2>\d{1,2})[/\-.](?P<m2>\d{1,2})[/\-.](?P<a2>\d{2,4})\b"
    r"|\b(?P<a3>20\d{2})-(?P<m3>\d{1,2})-(?P<d3>\d{1,2})\b")

_CLAVES = (r"a\s+mas\s+tardar|fecha\s+(?:limite|maxima)|plazo(?:\s+maximo)?|vence(?:n|ra)?|vencimiento|hasta\s+el(?:\s+dia)?|"
           r"antes\s+del?(?:\s+dia)?|entrega(?:r)?\s+(?:el|a\s+mas)|cierre\s+(?:de\s+)?(?:la\s+)?(?:convocatoria|inscripciones|recepcion)|"
           r"radicar\s+(?:a\s+mas\s+tardar|el|antes)|deadline|due\s+date")
_RX_CLAVE = re.compile(_CLAVES)
_RX_RELATIVO = re.compile(
    r"(?:dentro\s+de\s+los|dentro\s+de|en\s+un\s+(?:termino|plazo)\s+(?:maximo\s+|no\s+mayor\s+a\s+|de\s+)?(?:de\s+)?|"
    r"en\s+los\s+(?:proximos|siguientes)|a\s+mas\s+tardar\s+en|plazo\s+de|termino\s+de)\s+"
    r"(?P<n>\d{1,3}|" + "|".join(sorted(NUMEROS, key=len, reverse=True)) + r")\s*(?:\(\s*\d{1,3}\s*\)\s*)?"
    r"dias?\s*(?P<tipo>habiles|calendario|corridos)?")
_RX_PETICION = re.compile(r"derecho\s+de\s+peticion|derecho\s+fundamental\s+de\s+peticion|ley\s+1755|articulo\s+23\s+de\s+la\s+constitucion")
_RX_PET_INFO = re.compile(r"(?:solicitud|peticion)\s+de\s+(?:informacion|documentos|copias?)|copia\s+de|expedicion\s+de\s+copias")
_RX_PET_CONSULTA = re.compile(r"\bconsulta\b|concepto\s+sobre|elevar\s+consulta")


def _norm(t: str) -> str:
    return oc.norm(t or "")


def fechas_en(texto_norm: str, base: dt.date):
    """[(inicio, fin, fecha)] de las fechas que aparecen en el texto (ya normalizado). Sin año: la próxima vez que ocurra."""
    out = []
    for m in _RX_FECHA.finditer(texto_norm):
        try:
            if m.group("mes"):
                d, mes = int(m.group("d1")), MESES[m.group("mes")]
                anio = int(m.group("a1")) if m.group("a1") else None
            elif m.group("m2"):
                d, mes, anio = int(m.group("d2")), int(m.group("m2")), int(m.group("a2"))
                anio = anio + 2000 if anio < 100 else anio
            else:
                d, mes, anio = int(m.group("d3")), int(m.group("m3")), int(m.group("a3"))
            if anio is None:
                anio = base.year
                if dt.date(anio, mes, d) < base - dt.timedelta(days=60):
                    anio += 1
            out.append((m.start(), m.end(), dt.date(anio, mes, d)))
        except (ValueError, KeyError):
            continue
    return out


def _frase(texto: str, i: int, j: int, margen=70) -> str:
    a, b = max(0, i - margen), min(len(texto), j + margen)
    s = re.sub(r"\s+", " ", texto[a:b]).strip()
    return ("…" if a else "") + s + ("…" if b < len(texto) else "")


def detectar(texto: str, base: dt.date, titulo: str = ""):
    """Plazos que se desprenden de un texto. base = fecha de llegada (del documento, del correo…)."""
    original = (titulo + "\n" + (texto or ""))[:250000]
    t = _norm(original)
    tit = re.sub(r"[_\-.]+", " ", _norm(titulo))          # «Ult_vs_Respuesta» → «ult vs respuesta»
    out = []
    # 1) derecho de petición: término de ley desde el día hábil siguiente a la llegada
    # (una RESPUESTA a un derecho de petición es lo que tú envías: no abre un plazo nuevo)
    es_respuesta = re.search(r"\brespuesta\b|\brta\b|comunicacion enviada|correspondencia de salida|\benviad[oa]\b", tit) or re.search(
        r"se\s+da\s+respuesta|damos\s+respuesta|en\s+respuesta\s+a|me\s+permito\s+dar\s+respuesta|atendiendo\s+su|\bre\s*:", t[:1500])
    # en respuestas, borradores y normativa los «dentro de los N días» citan la ley: no son plazos tuyos
    citan_terminos = es_respuesta or re.search(r"borrador|guia|acuerdo|resolucion|reglamento|lineamiento|politica|estatuto|"
                                               r"\bley\b|decreto|manual|instructivo|procedimiento|protocolo|\bf\d{3}\b|^r \d", tit)
    if not es_respuesta and (_RX_PETICION.search(tit) or _RX_PETICION.search(t[:6000])):
        n, tipo = 15, "Derecho de petición (15 días hábiles)"
        if _RX_PET_CONSULTA.search(t[:6000]):
            n, tipo = 30, "Derecho de petición: consulta (30 días hábiles)"
        elif _RX_PET_INFO.search(t[:6000]):
            n, tipo = 10, "Derecho de petición: documentos o información (10 días hábiles)"
        m = _RX_PETICION.search(t)
        out.append({"fecha": sumar_habiles(base, n), "tipo": "peticion", "motivo": tipo, "confianza": "alta",
                    "frase": _frase(original, m.start(), m.end()) if m else ""})
    # 2) fechas explícitas junto a una palabra de plazo
    fechas = fechas_en(t, base)
    for m in _RX_CLAVE.finditer(t):
        cerca = [f for f in fechas if m.end() - 5 <= f[0] <= m.end() + 90 or (f[1] <= m.start() and m.start() - f[1] <= 25)]
        if not cerca:
            continue
        ini, fin, fecha = min(cerca, key=lambda f: abs(f[0] - m.end()))
        if not (base - dt.timedelta(days=400) <= fecha <= base + dt.timedelta(days=550)):
            continue
        conf = "media" if m.group(0).startswith("hasta") else "alta"
        out.append({"fecha": fecha, "tipo": "explicito", "motivo": "Fecha límite en el texto", "confianza": conf,
                    "frase": _frase(original, min(m.start(), ini), max(m.end(), fin))})
    # 3) plazos relativos («dentro de los 10 días hábiles»)
    for m in ([] if citan_terminos else _RX_RELATIVO.finditer(t)):
        n = m.group("n")
        n = int(n) if n.isdigit() else NUMEROS.get(n, 0)
        if not 0 < n <= 120:
            continue
        if re.search(r"recurso|notificaci|se\s+publicar|publicad|ejecutoria", t[max(0, m.start() - 160):m.end() + 40]):
            continue                                      # términos para recursos o publicaciones, no tareas
        habiles = (m.group("tipo") or "habiles") == "habiles"
        fecha = sumar_habiles(base, n) if habiles else base + dt.timedelta(days=n)
        out.append({"fecha": fecha, "tipo": "relativo", "confianza": "media",
                    "motivo": "%d días %s desde la llegada" % (n, "hábiles" if habiles else "calendario"),
                    "frase": _frase(original, m.start(), m.end())})
    # sin repetidos: una entrada por fecha (la de más confianza)
    mejor = {}
    for p in out:
        k = p["fecha"]
        if k not in mejor or (p["confianza"] == "alta" and mejor[k]["confianza"] != "alta"):
            mejor[k] = p
    return sorted(mejor.values(), key=lambda p: p["fecha"])


# ----------------------------------------------------------------------------- texto de los documentos
EXT_TEXTO = {".txt", ".md", ".csv"}
EXT_DOCX = {".docx", ".pptx"}          # las hojas de cálculo son tablas de fechas históricas: dan falsos plazos
EXT_TEXTUTIL = {".doc", ".rtf", ".odt", ".rtfd"}
EXT_PDF = {".pdf"}
EXT_CORREO = {".eml"}
EXT_TODAS = EXT_TEXTO | EXT_DOCX | EXT_TEXTUTIL | EXT_PDF | EXT_CORREO
# Carpetas que escribe Ranvi en Documentos: sus informes repiten fechas y plazos y no deben contarse como plazos nuevos.
CARPETAS_PROPIAS = ("Informes semanales",)
VERSION_DETECTOR = 3          # si cambia la detección, la caché se recalcula


def extraer_texto(ruta: str, extractor: str = None, limite: int = 200000) -> str:
    ext = os.path.splitext(ruta)[1].lower()
    try:
        if ext in EXT_TEXTO:
            with open(ruta, "rb") as fh:
                return fh.read(limite).decode("utf8", "ignore")
        if ext in EXT_DOCX:
            partes = []
            with zipfile.ZipFile(ruta) as z:
                nombres = [n for n in z.namelist() if re.match(r"(word/document|word/footnotes|ppt/slides/slide\d+|xl/sharedStrings)\.xml$", n)]
                for n in sorted(nombres):
                    xml = z.read(n).decode("utf8", "ignore")
                    xml = re.sub(r"</w:p>|</a:p>|</si>", "\n", xml)
                    partes.append(re.sub(r"<[^>]+>", "", xml))
            import html
            return html.unescape("\n".join(partes))[:limite]
        if ext in EXT_TEXTUTIL:
            return pl.convertir_a_texto(ruta, limite)
        if ext in EXT_PDF and extractor and os.path.exists(extractor):
            r = subprocess.run([extractor, ruta], capture_output=True, timeout=25)
            return r.stdout.decode("utf8", "ignore")[:limite]
        if ext in EXT_CORREO:
            with open(ruta, "rb") as fh:
                msg = email.message_from_binary_file(fh, policy=email.policy.default)
            cuerpo = msg.get_body(preferencelist=("plain", "html"))
            txt = cuerpo.get_content() if cuerpo else ""
            return ("%s\n%s" % (msg.get("subject", ""), re.sub(r"<[^>]+>", " ", txt)))[:limite]
    except (OSError, zipfile.BadZipFile, subprocess.SubprocessError, ValueError, KeyError, LookupError):
        return ""
    return ""


def _fecha_llegada(st) -> dt.date:
    return dt.date.fromtimestamp(getattr(st, "st_birthtime", st.st_mtime))


# ----------------------------------------------------------------------------- estado (hecho / atendido / descartado / fuentes)
def _ruta_estado(cfg):
    return os.path.join(os.path.dirname(cfg.ruta_estado), "plazos.json")


def _ruta_cache(cfg):
    return os.path.join(os.path.dirname(cfg.ruta_estado), "plazos_documentos.json")


def _leer(ruta, defecto):
    return al.leer(ruta, defecto)


def _escribir(ruta, datos):
    al.escribir(ruta, datos)


def estado(cfg):
    e = _leer(_ruta_estado(cfg), {})
    for k in ("hechos", "atendidos", "descartados", "pospuestos", "correo", "correo_asunto", "calendario"):
        e.setdefault(k, {} if k in ("hechos", "atendidos", "descartados", "pospuestos") else [])
    return e


def _id(fuente, ref, fecha):
    return hashlib.sha1(("%s|%s|%s" % (fuente, ref, fecha)).encode("utf8")).hexdigest()[:14]


# ----------------------------------------------------------------------------- documentos (en segundo plano, con caché)
class Escaner:
    """Recorre Documentos buscando plazos. La primera vez tarda (lee cada documento); después solo lee lo que cambió."""

    def __init__(self, cfg, extractor=None):
        self.cfg, self.extractor = cfg, extractor
        self.lock = threading.Lock()
        self.cache = _leer(_ruta_cache(cfg), {})
        self.en_curso = False
        self.progreso = (0, 0)
        self.ultimo = 0.0

    def iniciar(self):
        if self.en_curso:
            return False
        self.en_curso = True
        threading.Thread(target=self._recorrer, daemon=True).start()
        return True

    def _candidatos(self):
        cfg = self.cfg
        for root, dirs, files in os.walk(cfg.doc):
            rel = pl.logica(os.path.relpath(root, cfg.doc))
            rel = "" if rel == "." else rel
            dirs[:] = [d for d in dirs if d not in oc.CODE_DIRS and not d.startswith(".") and not d.endswith(".app")
                       and not (not rel and d in CARPETAS_PROPIAS)
                       and cfg.zona(os.path.join(rel, d) if rel else d) != "protegida"]
            if rel and (cfg.zona(rel) == "protegida" or any(oc.norm(rel) == p or oc.norm(rel).startswith(p + "/") for p in cfg.no_indexar)):
                continue
            for f in files:
                if f.startswith(".") or f.startswith("~$") or os.path.splitext(f)[1].lower() not in EXT_TODAS:
                    continue
                yield os.path.join(root, f), (os.path.join(rel, f) if rel else f)

    def _recorrer(self):
        try:
            cands = list(self._candidatos())
            nuevo, hechos = {}, 0
            self.progreso = (0, len(cands))
            for i, (ruta, rel) in enumerate(cands):
                self.progreso = (i, len(cands))
                try:
                    st = os.stat(ruta)
                except OSError:
                    continue
                if st.st_size > 40 * 1024 * 1024:
                    continue
                clave = "%d|%d|%d" % (VERSION_DETECTOR, int(st.st_mtime), st.st_size)
                prev = self.cache.get(ruta)
                if prev and prev.get("clave") == clave:
                    nuevo[ruta] = prev
                    continue
                base = _fecha_llegada(st)
                texto = extraer_texto(ruta, self.extractor)
                pl = detectar(texto, base, os.path.splitext(os.path.basename(ruta))[0]) if texto or "peticion" in oc.norm(rel) else []
                nuevo[ruta] = {"clave": clave, "rel": oc.nfc(rel), "llegada": base.isoformat(),
                               "plazos": [{**p, "fecha": p["fecha"].isoformat()} for p in pl]}
                hechos += 1
                if hechos % 40 == 0:
                    with self.lock:
                        self.cache = {**self.cache, **nuevo}
                    _escribir(_ruta_cache(self.cfg), self.cache)
            with self.lock:
                self.cache = nuevo
            _escribir(_ruta_cache(self.cfg), nuevo)
        finally:
            self.en_curso = False
            self.ultimo = time.time()
            self.progreso = (self.progreso[1], self.progreso[1])

    def plazos(self):
        with self.lock:
            items = list(self.cache.items())
        out = []
        for ruta, c in items:
            for p in c.get("plazos", []):
                out.append({"fuente": "documento", "ref": ruta, "titulo": os.path.basename(c["rel"]), "donde": os.path.dirname(c["rel"]),
                            "fecha": p["fecha"], "motivo": p["motivo"], "frase": p.get("frase", ""), "confianza": p["confianza"],
                            "tipo": p["tipo"], "llegada": c.get("llegada")})
        return out


# ----------------------------------------------------------------------------- correo y calendario (los manda la app)
_RX_TAREA = re.compile(r"entrega|entregar|plazo|vence|vencimiento|limite|radicar|radicacion|enviar|presentar|cierre|"
                       r"deadline|due|pendiente|responder|respuesta|informe|subir|cargar|reporte")


def recibir_fuentes(cfg, tipo, items):
    if tipo not in ("correo", "calendario") or not isinstance(items, list):
        return {"error": "fuente no válida"}
    e = estado(cfg)
    limpio = []
    for it in items[:600]:
        if not isinstance(it, dict):
            continue
        limpio.append({k: (str(v)[:6000] if v is not None else "") for k, v in it.items()
                       if k in ("id", "asunto", "de", "cuenta", "fecha", "texto", "titulo", "calendario", "inicio", "fin", "lugar",
                                "todo_el_dia", "notas")})
    e[tipo] = limpio
    e["actualizado_" + tipo] = time.time()
    _escribir(_ruta_estado(cfg), e)
    return {"ok": True, "recibidos": len(limpio)}


def _fecha_iso(s):
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone().date()
    except (ValueError, AttributeError):
        return None


# Plazos que se ven solo por el asunto (la bandeja se lee a diario sin abrir cuerpos): así un plazo que llega un martes
# no espera al lunes. Solo asuntos con una palabra de plazo; el cuerpo se lee el día de la revisión completa.
_RX_ASUNTO = re.compile(r"\bplazo|vence|vencimiento|fecha limite|limite de|radicar|radicacion|deadline|entrega|entregar|"
                        r"derecho de peticion|requerimiento|urgente")
_DIAS_ASUNTOS = 45


def recibir_asuntos(cfg, bandeja, hoy: dt.date = None):
    """Detecta plazos en los asuntos de la bandeja (sin cuerpo). Se suma a lo ya visto y se olvida a los 45 días."""
    hoy = hoy or dt.date.today()
    e = estado(cfg)
    previos = {c.get("id"): c for c in e["correo_asunto"] if c.get("id")}
    for m in bandeja or []:
        if not isinstance(m, dict) or not m.get("id") or not m.get("asunto"):
            continue
        if not _RX_ASUNTO.search(_norm(m["asunto"])):
            continue
        previos[m["id"]] = {k: str(m.get(k, ""))[:500] for k in ("id", "asunto", "cuenta")} | {"de": str(m.get("de", ""))[:500],
                                                                                           "fecha": str(m.get("fecha", ""))[:60]}
    limite = hoy - dt.timedelta(days=_DIAS_ASUNTOS)
    e["correo_asunto"] = [c for c in previos.values() if (_fecha_iso(c.get("fecha", "")) or hoy) >= limite][:600]
    _escribir(_ruta_estado(cfg), e)
    return {"ok": True, "con_plazo_en_asunto": len(e["correo_asunto"])}


def _plazos_correo(e):
    out = []
    completos = {c.get("id") for c in e.get("correo", [])}
    for c in e.get("correo", []) + [x for x in e.get("correo_asunto", []) if x.get("id") not in completos]:
        base = _fecha_iso(c.get("fecha", ""))
        if not base:
            continue
        for p in detectar(c.get("texto", ""), base, c.get("asunto", "")):
            out.append({"fuente": "correo", "ref": c.get("id", ""), "titulo": c.get("asunto") or "(sin asunto)",
                        "donde": "%s · %s" % (c.get("cuenta", ""), c.get("de", "")), "fecha": p["fecha"].isoformat(),
                        "motivo": p["motivo"], "frase": p.get("frase", ""), "confianza": p["confianza"], "tipo": p["tipo"],
                        "llegada": base.isoformat()})
    return out


def _plazos_calendario(e):
    out = []
    for ev in e.get("calendario", []):
        inicio = _fecha_iso(ev.get("inicio", ""))
        if not inicio:
            continue
        titulo = ev.get("titulo", "")
        cal = ev.get("calendario", "")
        if _RX_TAREA.search(_norm(titulo)) or re.search(r"tarea|plazo|entrega|pendiente", _norm(cal)):
            out.append({"fuente": "calendario", "ref": ev.get("id", ""), "titulo": titulo or "(sin título)", "donde": cal,
                        "fecha": inicio.isoformat(), "motivo": "Tarea en el calendario", "frase": ev.get("notas", "")[:200],
                        "confianza": "alta", "tipo": "evento", "llegada": inicio.isoformat()})
        for p in detectar(ev.get("notas", ""), inicio, ""):
            if p["tipo"] != "peticion":
                out.append({"fuente": "calendario", "ref": ev.get("id", ""), "titulo": titulo, "donde": cal,
                            "fecha": p["fecha"].isoformat(), "motivo": p["motivo"], "frase": p.get("frase", ""),
                            "confianza": p["confianza"], "tipo": p["tipo"], "llegada": inicio.isoformat()})
    return out


# ----------------------------------------------------------------------------- lista final
def proceso_de_texto(cfg, *textos):
    """A qué proceso o programa pertenece algo (PROG, Doctorado, Certificación…): la regla de Ranvi que reconoce su título o su
    contexto. Es el mismo criterio con que se organizan los documentos; si ninguna lo reconoce, queda sin proceso."""
    import ranvi_core as oc
    for t in textos:
        if t:
            r = oc._regla(cfg, str(t)[:300])
            if r:
                return r[0]
    return ""


def listar(cfg, escaner=None, hoy: dt.date = None, dias_vencidos=15, dias_futuro=365):
    import posponer as pp
    hoy = hoy or dt.date.today()
    e = estado(cfg)
    todos = (escaner.plazos() if escaner else []) + _plazos_correo(e) + _plazos_calendario(e)
    vistos, out = set(), []
    for p in todos:
        f = dt.date.fromisoformat(p["fecha"])
        if f < hoy - dt.timedelta(days=dias_vencidos) or f > hoy + dt.timedelta(days=dias_futuro):
            continue
        p["id"] = _id(p["fuente"], p["ref"], p["fecha"])
        if p["id"] in vistos or p["id"] in e["descartados"]:
            continue
        vistos.add(p["id"])
        # «Hecho»: lo cumpliste. «Atendido»: ya se gestionó de otra forma. Los dos salen del análisis (no cuentan ni avisan).
        p["atendido"] = p["id"] in e["atendidos"]
        p["hecho"] = p["atendido"] or p["id"] in e["hechos"]
        p["estado"] = "atendido" if p["atendido"] else "hecho" if p["hecho"] else "pendiente"
        p["habiles"] = habiles_hasta(hoy, f)
        p["dias"] = (f - hoy).days
        # pospuesto: fuera de la vista, de las cifras y de los avisos hasta su fecha
        p.update(pp.info(e["pospuestos"].get(p["id"]), hoy))
        if p["hecho"]:
            p["pospuesto"] = p["vuelve_hoy"] = False
        elif p["pospuesto"]:
            p["estado"] = "pospuesto"
        p["posponible"] = not p["hecho"] and pp.limite_plazo(f, hoy)[0] is not None
        p["proceso"] = proceso_de_texto(cfg, p.get("titulo"), p.get("frase"), p.get("donde"))
        out.append(p)
    # primero lo que viene (el más cercano arriba); después lo vencido (el más reciente arriba); al final lo hecho
    out.sort(key=lambda p: (p["hecho"], p["dias"] < 0, abs(p["dias"]), p["confianza"] != "alta"))
    return out


def resumen(cfg, escaner=None, hoy: dt.date = None):
    hoy = hoy or dt.date.today()
    todos = listar(cfg, escaner, hoy)
    lista = [p for p in todos if not p["hecho"] and not p["pospuesto"]]
    vencidos = [p for p in lista if p["dias"] < 0]
    hoy_ = [p for p in lista if p["dias"] == 0]
    semana = [p for p in lista if 0 <= p["habiles"] <= 5]
    prox = next((p for p in lista if p["dias"] >= 0), None)
    r = {"pendientes": len(lista), "vencidos": len(vencidos), "hoy": len(hoy_), "semana": len(semana),
         "pospuestos": sum(1 for p in todos if p["pospuesto"]),
         "vuelven_hoy": sum(1 for p in lista if p["vuelve_hoy"]),
         "proximo": {k: prox[k] for k in ("id", "titulo", "fecha", "habiles", "dias", "fuente")} if prox else None,
         "urgentes": [{k: p[k] for k in ("id", "titulo", "fecha", "habiles", "dias", "fuente")} for p in lista if p["dias"] <= 1][:5]}
    e = estado(cfg)
    r["correo_revisado"] = e.get("actualizado_correo")
    r["correo_n"] = len(e.get("correo", []))
    if escaner is not None:
        r["revisando"] = escaner.en_curso
        r["progreso"] = list(escaner.progreso)
    return r


def marcar(cfg, pid, accion, escaner=None, opcion=None, hasta=None, hoy: dt.date = None):
    import posponer as pp
    hoy = hoy or dt.date.today()
    e = estado(cfg)
    resp = {"ok": True}
    if accion == "posponer":
        p = next((x for x in listar(cfg, escaner, hoy) if x["id"] == pid), None)
        if p is None:
            return {"error": "No encuentro ese plazo."}
        if p["hecho"]:
            return {"error": "Ese plazo ya está hecho o atendido."}
        limite, motivo = pp.limite_plazo(dt.date.fromisoformat(p["fecha"]), hoy)
        if limite is None:
            return {"error": motivo}
        try:
            fecha, recortado = pp.fecha_regreso(opcion, hasta, hoy, limite)
        except ValueError as err:
            return {"error": str(err)}
        ent = pp.posponer(e["pospuestos"], pid, fecha)
        resp.update({"hasta": fecha.isoformat(), "recortado": recortado, "veces": ent["veces"]})
    elif accion == "reanudar":
        pp.reanudar(e["pospuestos"], pid)
    elif accion == "hecho":
        e["hechos"][pid] = time.time()
        e["atendidos"].pop(pid, None)
        e["pospuestos"].pop(pid, None)
    elif accion == "atendido":
        e["atendidos"][pid] = time.time()
        e["hechos"].pop(pid, None)
        e["pospuestos"].pop(pid, None)
    elif accion == "pendiente":
        e["hechos"].pop(pid, None)
        e["atendidos"].pop(pid, None)
        pp.reanudar(e["pospuestos"], pid)
    elif accion == "descartar":
        e["descartados"][pid] = time.time()
        e["pospuestos"].pop(pid, None)
    else:
        return {"error": "acción no válida"}
    _escribir(_ruta_estado(cfg), e)
    return resp
