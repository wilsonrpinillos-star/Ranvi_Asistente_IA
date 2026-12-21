# -*- coding: utf-8 -*-
"""Festivos nacionales por país: cuentan como NO hábiles para Plazos, Mi día y los avisos. Solo biblioteca estándar.
Cada país es una función `anio -> set de fechas`. Para añadir uno: escribe su función, regístrala en PAISES y añade su prueba
en tests/test_festivos.py. Lo regional y lo propio de tu organización va en Ajustes → «Días no hábiles propios»."""
import datetime as dt


def pascua(anio: int) -> dt.date:
    """Domingo de Pascua (algoritmo gregoriano anónimo)."""
    a, b, c = anio % 19, anio // 100, anio % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes = (h + l - 7 * m + 114) // 31
    dia = (h + l - 7 * m + 114) % 31 + 1
    return dt.date(anio, mes, dia)


def lunes_siguiente(d: dt.date) -> dt.date:
    """El mismo día si es lunes; si no, el lunes que sigue (Ley Emiliani de Colombia)."""
    return d + dt.timedelta(days=(7 - d.weekday()) % 7)


def enesimo_dia(anio: int, mes: int, dia_semana: int, n: int) -> dt.date:
    """El n-ésimo `dia_semana` (0 = lunes) del mes; n = -1 es el último."""
    if n > 0:
        primero = dt.date(anio, mes, 1)
        return primero + dt.timedelta(days=(dia_semana - primero.weekday()) % 7 + 7 * (n - 1))
    ultimo = (dt.date(anio + (mes == 12), mes % 12 + 1, 1) - dt.timedelta(days=1))
    return ultimo - dt.timedelta(days=(ultimo.weekday() - dia_semana) % 7)


# ----------------------------------------------------------------------------- Colombia
def colombia(anio: int) -> set:
    fijos = [(1, 1), (5, 1), (7, 20), (8, 7), (12, 8), (12, 25)]
    emiliani = [(1, 6), (3, 19), (6, 29), (8, 15), (10, 12), (11, 1), (11, 11)]
    p = pascua(anio)
    s = {dt.date(anio, m, d) for m, d in fijos}
    s |= {lunes_siguiente(dt.date(anio, m, d)) for m, d in emiliani}
    s |= {p - dt.timedelta(days=3), p - dt.timedelta(days=2)}                     # jueves y viernes santo
    s |= {p + dt.timedelta(days=n) for n in (43, 64, 71)}                          # Ascensión, Corpus, Sagrado Corazón (lunes)
    return s


# ----------------------------------------------------------------------------- Estados Unidos (federales)
def _observado_eeuu(d: dt.date) -> dt.date:
    """Si cae en sábado se observa el viernes; si cae en domingo, el lunes."""
    return d - dt.timedelta(days=1) if d.weekday() == 5 else d + dt.timedelta(days=1) if d.weekday() == 6 else d


def estados_unidos(anio: int) -> set:
    s = {_observado_eeuu(dt.date(anio, 1, 1)), _observado_eeuu(dt.date(anio, 7, 4)), _observado_eeuu(dt.date(anio, 11, 11)),
         _observado_eeuu(dt.date(anio, 12, 25))}
    if anio >= 2021:
        s.add(_observado_eeuu(dt.date(anio, 6, 19)))                              # Juneteenth
    s |= {enesimo_dia(anio, 1, 0, 3), enesimo_dia(anio, 2, 0, 3), enesimo_dia(anio, 5, 0, -1), enesimo_dia(anio, 9, 0, 1),
          enesimo_dia(anio, 10, 0, 2), enesimo_dia(anio, 11, 3, 4)}
    return s


# ----------------------------------------------------------------------------- México (Ley Federal del Trabajo, art. 74)
def mexico(anio: int) -> set:
    s = {dt.date(anio, 1, 1), dt.date(anio, 5, 1), dt.date(anio, 9, 16), dt.date(anio, 12, 25),
         enesimo_dia(anio, 2, 0, 1), enesimo_dia(anio, 3, 0, 3), enesimo_dia(anio, 11, 0, 3)}
    if anio >= 2024 and (anio - 2024) % 6 == 0:
        s.add(dt.date(anio, 10, 1))                                               # transmisión del Poder Ejecutivo Federal
    return s


# ----------------------------------------------------------------------------- España (nacionales)
def espana(anio: int) -> set:
    p = pascua(anio)
    s = {dt.date(anio, m, d) for m, d in [(1, 1), (1, 6), (5, 1), (8, 15), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)]}
    s.add(p - dt.timedelta(days=2))                                               # Viernes Santo
    return s


def ninguno(anio: int) -> set:
    return set()


# código → (nombre, función, nota)
PAISES = {
    "CO": ("Colombia", colombia, "Incluye la Ley Emiliani y los festivos que dependen de la Pascua."),
    "US": ("Estados Unidos", estados_unidos, "Festivos federales. Los estatales, en «Días no hábiles propios»."),
    "MX": ("México", mexico, "Los de la Ley Federal del Trabajo. Los estatales, en «Días no hábiles propios»."),
    "ES": ("España", espana, "Solo los nacionales. Los de tu comunidad o ciudad, en «Días no hábiles propios»."),
    "ninguno": ("Sin festivos", ninguno, "Solo cuentan fines de semana y tus días no hábiles propios."),
}

_cache = {}


def festivos(pais: str, anio: int) -> set:
    clave = (pais, anio)
    if clave not in _cache:
        _cache[clave] = (PAISES.get(pais) or PAISES["ninguno"])[1](anio)
    return _cache[clave]
