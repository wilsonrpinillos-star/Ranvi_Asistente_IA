# -*- coding: utf-8 -*-
"""Posponer («Recordármelo el…»): un elemento sale de la vista, de las cifras y de los avisos hasta una fecha y luego
vuelve solo. Lo usan Plazos y Correos por responder (y más adelante «Esperando respuesta»).

  * Opciones: mañana (siguiente día hábil), en 3 días hábiles, el próximo lunes (o el siguiente hábil) o una fecha.
  * Un plazo nunca vuelve más tarde que el día hábil anterior a su vencimiento (la fecha se recorta y se avisa).
    Un plazo que vence hoy o mañana no se pospone; uno vencido, como mucho 3 días hábiles.
  * Cada elemento guarda cuántas veces se pospuso: a la tercera, Ranvi sugiere resolverlo.

Cada función guarda sus pospuestos en su propio archivo de estado: {id: {"hasta", "desde", "veces", "ultimo"}}.
Solo biblioteca estándar; los días hábiles son los de Colombia (plazos.py).
"""
from __future__ import annotations

import datetime as dt
import time

import plazos as pz

OPCIONES = (("manana", "Mañana"), ("3habiles", "En 3 días hábiles"), ("lunes", "El próximo lunes"))
MAX_DIAS = 366                 # no se pospone más de un año
DIAS_VUELVE = 3                # durante cuántos días se muestra «volvió de posponer»
OLVIDAR_DIAS = 90              # las entradas viejas sin fecha pendiente se olvidan


def anterior_habil(d: dt.date) -> dt.date:
    d -= dt.timedelta(days=1)
    while not pz.es_habil(d):
        d -= dt.timedelta(days=1)
    return d


def proximo_lunes(hoy: dt.date) -> dt.date:
    lunes = hoy + dt.timedelta(days=7 - hoy.weekday())
    return lunes if pz.es_habil(lunes) else pz.sumar_habiles(lunes, 1)


def limite_plazo(vence: dt.date, hoy: dt.date):
    """(fecha máxima de regreso, motivo si no se puede posponer)."""
    if vence == hoy:
        return None, "Vence hoy: no se puede posponer."
    if vence < hoy:
        return pz.sumar_habiles(hoy, 3), None
    lim = anterior_habil(vence)
    if lim <= hoy:
        return None, "Vence el próximo día hábil: no se puede posponer."
    return lim, None


def _fecha(s):
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def fecha_regreso(opcion=None, hasta=None, hoy: dt.date = None, limite: dt.date = None):
    """Devuelve (fecha, recortado). Lanza ValueError con un mensaje claro si no es válida."""
    hoy = hoy or dt.date.today()
    if hasta:
        f = _fecha(hasta)
        if f is None:
            raise ValueError("Fecha no válida.")
    elif opcion == "manana":
        f = pz.sumar_habiles(hoy, 1)
    elif opcion == "3habiles":
        f = pz.sumar_habiles(hoy, 3)
    elif opcion == "lunes":
        f = proximo_lunes(hoy)
    else:
        raise ValueError("Opción para posponer no válida.")
    if f <= hoy:
        raise ValueError("Elige una fecha posterior a hoy.")
    if f > hoy + dt.timedelta(days=MAX_DIAS):
        raise ValueError("No se puede posponer más de un año.")
    if limite is not None and f > limite:
        return limite, True
    return f, False


def opciones(hoy: dt.date = None, limite: dt.date = None):
    hoy = hoy or dt.date.today()
    out = []
    for k, t in OPCIONES:
        f, rec = fecha_regreso(k, None, hoy, limite)
        out.append({"opcion": k, "etiqueta": t, "fecha": f.isoformat(), "recortado": rec})
    return out


def posponer(entradas: dict, pid: str, fecha: dt.date, ultimo: str = "", ahora: float = None) -> dict:
    """Guarda (en el diccionario de la función) que `pid` vuelve el día `fecha`."""
    ahora = ahora or time.time()
    previa = entradas.get(pid) or {}
    e = {"hasta": fecha.isoformat(), "desde": ahora, "veces": int(previa.get("veces", 0)) + 1}
    if ultimo:
        e["ultimo"] = ultimo
    entradas[pid] = e
    olvidar(entradas, ahora)
    return e


def reanudar(entradas: dict, pid: str):
    """Vuelve ya: se quita la fecha y se conserva cuántas veces se pospuso."""
    e = entradas.get(pid)
    if e:
        entradas[pid] = {"veces": e.get("veces", 0), "desde": e.get("desde", time.time())}


def olvidar(entradas: dict, ahora: float = None):
    ahora = ahora or time.time()
    for k in [k for k, e in entradas.items()
              if not isinstance(e, dict) or (not e.get("hasta") and ahora - e.get("desde", 0) > OLVIDAR_DIAS * 86400)]:
        entradas.pop(k, None)


def vigente(e, hoy: dt.date) -> bool:
    """¿Sigue oculto hoy?"""
    f = _fecha(e.get("hasta")) if isinstance(e, dict) and e.get("hasta") else None
    return bool(f and hoy < f)


def info(e, hoy: dt.date) -> dict:
    """Campos que se añaden a cada elemento de la lista."""
    if not isinstance(e, dict):
        return {"pospuesto": False, "pospuesto_hasta": "", "vuelve_hoy": False, "veces_pospuesto": 0}
    f = _fecha(e.get("hasta")) if e.get("hasta") else None
    return {"pospuesto": vigente(e, hoy), "pospuesto_hasta": f.isoformat() if f else "",
            "vuelve_hoy": bool(f and f <= hoy and (hoy - f).days <= DIAS_VUELVE),
            "veces_pospuesto": int(e.get("veces", 0))}
