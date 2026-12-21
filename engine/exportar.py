# -*- coding: utf-8 -*-
"""Exportar Plazos y Agenda a CSV (se abre en Excel o Numbers) o a .ics (se importa en Calendario).
Los archivos se guardan en la carpeta de datos de Ranvi (exportaciones/) y se muestran en Finder: de ahí los llevas adonde
quieras. Nada sale del Mac."""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import os

CONSERVAR = 20


def _celda(v) -> str:
    """Una celda de CSV segura: si empieza por = + - @ una hoja de cálculo la tomaría por una fórmula."""
    t = "" if v is None else str(v).replace("\r", " ").replace("\n", " ").strip()
    return "'" + t if t[:1] in ("=", "+", "-", "@", "\t") else t


def csv_de(columnas, filas) -> str:
    sal = io.StringIO()
    w = csv.writer(sal, lineterminator="\r\n")
    w.writerow([c for c, _ in columnas])
    for f in filas:
        w.writerow([_celda(f.get(k)) for _, k in columnas])
    return "\ufeff" + sal.getvalue()           # con marca de orden: Excel respeta las tildes


COL_PLAZOS = [("Fecha", "fecha"), ("Días hábiles", "habiles"), ("Qué", "titulo"), ("Fuente", "fuente"), ("Dónde", "donde"),
              ("Motivo", "motivo"), ("Confianza", "confianza"), ("Estado", "estado")]
COL_AGENDA = [("Día", "dia"), ("Hora", "hora"), ("Hasta", "hora_fin"), ("Evento", "titulo"), ("Calendario", "calendario"),
              ("Lugar", "lugar"), ("Categoría", "categoria"), ("Atendido", "atendido")]


def _ics_texto(t) -> str:
    t = "" if t is None else str(t)
    return t.replace("\\", "\\\\").replace(";", "\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")


def _plegar(linea: str) -> str:
    """Las líneas de un .ics miden como máximo 75 bytes; lo que sobra continúa en otra línea con un espacio."""
    b, partes = linea.encode("utf8"), []
    while len(b) > 75:
        corte = 75
        while corte > 0 and (b[corte] & 0xC0) == 0x80:      # no partir un carácter a la mitad
            corte -= 1
        partes.append(b[:corte].decode("utf8"))
        b = b" " + b[corte:]
    partes.append(b.decode("utf8"))
    return "\r\n".join(partes)


def ics_de_plazos(plazos, ahora: dt.datetime = None) -> str:
    """Un evento de día completo por plazo, con un aviso la tarde anterior. Sin invitados."""
    ahora = ahora or dt.datetime.utcnow()
    sello = ahora.strftime("%Y%m%dT%H%M%SZ")
    L = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Ranvi_Asistente_IA//Plazos//ES", "CALSCALE:GREGORIAN", "METHOD:PUBLISH"]
    for p in plazos:
        f = dt.date.fromisoformat(p["fecha"])
        uid = hashlib.sha1(("ranvi-plazo|" + str(p.get("id", p["titulo"] + p["fecha"]))).encode("utf8")).hexdigest()[:20] + "@ranvi.local"
        desc = " · ".join(x for x in (p.get("motivo"), p.get("donde"), p.get("frase")) if x)
        L += ["BEGIN:VEVENT", "UID:" + uid, "DTSTAMP:" + sello,
              "DTSTART;VALUE=DATE:" + f.strftime("%Y%m%d"), "DTEND;VALUE=DATE:" + (f + dt.timedelta(days=1)).strftime("%Y%m%d"),
              "SUMMARY:" + _ics_texto("Plazo: " + p["titulo"]), "DESCRIPTION:" + _ics_texto(desc), "TRANSP:TRANSPARENT",
              "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:" + _ics_texto("Mañana vence: " + p["titulo"]), "TRIGGER:-PT9H", "END:VALARM",
              "END:VEVENT"]
    L.append("END:VCALENDAR")
    return "\r\n".join(_plegar(x) for x in L) + "\r\n"


def plazos_para_exportar(lista):
    """Solo lo pendiente (no hecho, atendido ni pospuesto): es lo que tiene sentido llevar a un calendario."""
    return [p for p in lista if p.get("estado") == "pendiente"]


def guardar(cfg, nombre_base: str, ext: str, contenido: str, ahora: dt.datetime = None):
    carpeta = os.path.join(os.path.dirname(cfg.ruta_estado), "exportaciones")
    os.makedirs(carpeta, exist_ok=True)
    ahora = ahora or dt.datetime.now()
    ruta = os.path.join(carpeta, "%s_%s.%s" % (nombre_base, ahora.strftime("%Y%m%d_%H%M%S"), ext))
    with open(ruta, "w", encoding="utf8", newline="") as fh:
        fh.write(contenido)
    viejos = sorted(f for f in os.listdir(carpeta) if f.startswith("Ranvi_"))
    for f in viejos[:-CONSERVAR]:                          # solo se guardan las últimas
        try:
            os.remove(os.path.join(carpeta, f))
        except OSError:
            pass
    return ruta
