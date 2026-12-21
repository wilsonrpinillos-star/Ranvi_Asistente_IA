# -*- coding: utf-8 -*-
"""Almacén de estado de Ranvi_Asistente_IA: lectura y escritura segura de los JSON de la carpeta de datos.

Garantías:
  * Escritura atómica y durable: archivo temporal + fsync + os.replace, y la versión anterior queda en «.bak».
  * Un archivo dañado NUNCA se descarta en silencio: se aparta como «.corrupto-<fecha>», se intenta recuperar desde «.bak»
    y el hecho queda en el registro de la app (ranvi.log) y en `problemas()` para que la ventana lo avise.
  * Un fallo al escribir queda registrado (antes se ignoraba).
  * Copia diaria rotativa de los JSON (por defecto 7 días) en la subcarpeta «copias» de la carpeta de datos (local: no se sincroniza con ninguna nube, por la privacidad «A»).
  * Registro de la app con rotación (ranvi.log), para diagnosticar sin abrir nada más.
"""
import datetime
import json
import os
import shutil
import threading
import time

_lock = threading.Lock()
_problemas = []               # lo último que salió mal (máx. 20): lo lee la ventana
_dir_log = {"ruta": None}
MAX_LOG = 512 * 1024
COPIAS_DIAS = 7


def configurar(dir_datos):
    """El servidor indica la carpeta de datos (donde vive ranvi.log)."""
    _dir_log["ruta"] = dir_datos


def registrar(texto, nivel="INFO"):
    """Línea en ranvi.log (con rotación a ranvi.log.1). Nunca lanza."""
    d = _dir_log["ruta"]
    if not d:
        return
    try:
        os.makedirs(d, exist_ok=True)
        ruta = os.path.join(d, "ranvi.log")
        with _lock:
            if os.path.exists(ruta) and os.path.getsize(ruta) > MAX_LOG:
                os.replace(ruta, ruta + ".1")
            with open(ruta, "a", encoding="utf8") as fh:
                fh.write("%s %s %s\n" % (datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), nivel, texto))
    except OSError:
        pass


def _avisar(texto):
    with _lock:
        _problemas.append({"cuando": time.time(), "texto": texto})
        del _problemas[:-20]
    registrar(texto, "ERROR")


def problemas():
    """Problemas de almacenamiento recientes (para el panel de salud)."""
    with _lock:
        return list(_problemas)


def leer(ruta, defecto):
    """JSON de `ruta`; `defecto` si no existe. Si está dañado lo aparta y recupera el «.bak» cuando sirve."""
    try:
        with open(ruta, encoding="utf8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return defecto
    except (ValueError, UnicodeDecodeError):
        return _recuperar(ruta, defecto)
    except OSError as e:
        _avisar("No pude leer %s: %s" % (os.path.basename(ruta), e))
        return defecto


def _recuperar(ruta, defecto):
    sello = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    apartado = "%s.corrupto-%s" % (ruta, sello)
    try:
        os.replace(ruta, apartado)
    except OSError:
        apartado = "(no se pudo apartar)"
    try:
        with open(ruta + ".bak", encoding="utf8") as fh:
            datos = json.load(fh)
        _avisar("%s estaba dañado: se apartó (%s) y se recuperó la copia anterior." % (os.path.basename(ruta), apartado))
        try:
            shutil.copy2(ruta + ".bak", ruta)
        except OSError:
            pass
        return datos
    except (OSError, ValueError, UnicodeDecodeError):
        _avisar("%s estaba dañado y no hay copia anterior: se apartó (%s)." % (os.path.basename(ruta), apartado))
        return defecto


def escribir(ruta, datos, indent=None):
    """Escritura atómica con fsync y copia «.bak» del contenido anterior. Devuelve True si quedó guardado."""
    tmp = ruta + ".tmp"
    try:
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(tmp, "w", encoding="utf8") as fh:
            json.dump(datos, fh, ensure_ascii=False, indent=indent)
            fh.flush()
            os.fsync(fh.fileno())
        if os.path.exists(ruta):
            try:
                shutil.copy2(ruta, ruta + ".bak")
            except OSError:
                pass
        os.replace(tmp, ruta)
        return True
    except (OSError, TypeError, ValueError) as e:
        _avisar("No pude guardar %s: %s" % (os.path.basename(ruta), e))
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False


# ----------------------------------------------------------------------------- copia diaria rotativa
def copia_diaria(dir_datos, dir_copias, hoy=None, dias=COPIAS_DIAS):
    """Copia los .json de `dir_datos` en `dir_copias/AAAA-MM-DD` una vez al día y conserva solo `dias` carpetas.
    Devuelve la carpeta creada, o None si ya había copia de hoy o no se pudo."""
    hoy = hoy or datetime.date.today()
    destino = os.path.join(dir_copias, hoy.isoformat())
    try:
        if os.path.isdir(destino) or not os.path.isdir(dir_datos):
            return None
        tmp = destino + ".parcial"
        shutil.rmtree(tmp, ignore_errors=True)
        os.makedirs(tmp)
        n = 0
        for f in sorted(os.listdir(dir_datos)):
            if f.endswith(".json") and os.path.isfile(os.path.join(dir_datos, f)):
                shutil.copy2(os.path.join(dir_datos, f), os.path.join(tmp, f))
                n += 1
        os.replace(tmp, destino)
        viejas = sorted(d for d in os.listdir(dir_copias)
                        if len(d) == 10 and os.path.isdir(os.path.join(dir_copias, d)))
        for d in viejas[:-dias]:
            shutil.rmtree(os.path.join(dir_copias, d), ignore_errors=True)
        registrar("Copia diaria de datos: %d archivos en %s" % (n, destino))
        return destino
    except OSError as e:
        _avisar("No pude hacer la copia diaria de datos: %s" % e)
        return None
