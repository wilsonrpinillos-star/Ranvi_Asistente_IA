# -*- coding: utf-8 -*-
"""Ajustes y reglas: un solo esquema para toda la configuración de Ranvi (fase «Ajustes», 1).

Cada ajuste se declara UNA vez aquí: dónde vive en reglas.json (ruta con puntos), sección, tipo, rango, valor por
defecto y texto de ayuda. De aquí salen la pantalla de Ajustes, la validación y los valores que usa la app (Swift).
Los valores por defecto de las funciones que ya tenían los suyos (Correos, Esperando, Mi día, Notas, Limpieza, grupos
de Agenda) se leen de su propio módulo, para no repetirlos.

Guardar siempre deja copia: reglas.json.bak (como antes) y una copia fechada en historial_reglas, junto a
reglas.json, con las 50 más recientes. Desde el historial se puede volver a una versión anterior.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import time

import plazos as pz

DIAS = ("lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo")
MAX_HISTORIAL = 50

SECCIONES = (
    ("perfil", "Tú y tu organización", "Tu país (festivos y días hábiles), cómo se llaman tus dos grupos de cuentas, el tono de los correos y si usas seguimiento de tareas del equipo."),
    ("general", "Jornada y días", "Horario y días en que Ranvi avisa desde el notch, y tus días no hábiles."),
    ("cuentas", "Cuentas y grupos", "Qué cuentas y calendarios son de trabajo y cuáles son personales, y cuáles no se miran."),
    ("correo", "Correo", "Qué lee Ranvi en Mail y cuándo, «Correos por responder» y qué ignorar."),
    ("agenda", "Agenda y Mi día", "Avisos de reuniones, resumen de la semana y el saludo de «Mi día»."),
    ("esperando", "Esperando respuesta", "Cuándo un correo que enviaste cuenta como «esperando respuesta»."),
    ("tareas", "Notas y Equipo", "Fechas y horas por defecto al convertir una nota en tarea o reunión, también en Agentica."),
    ("limpieza", "Limpieza de Documentos", "Qué se considera olvidado, pesado o sin uso, y cuándo avisar."),
    ("organizar", "Organizar y vigilancia", "Cómo se organizan Descargas y Escritorio y cuándo avisa Ranvi."),
    ("seguridad", "Seguridad", "Carpetas donde Ranvi nunca mueve nada y archivos que no toca. Cambiarlas pide confirmación."),
)


def _ajuste(clave, seccion, tipo, etiqueta, defecto=None, ayuda="", minimo=None, maximo=None, opciones=None,
            confirmar=False, de=None):
    return {"clave": clave, "seccion": seccion, "tipo": tipo, "etiqueta": etiqueta, "ayuda": ayuda,
            "defecto": defecto, "min": minimo, "max": maximo, "opciones": opciones, "confirmar": confirmar, "de": de}


_ESQ = None


def esquema():
    """La lista de ajustes (se arma una vez). Los defectos de los módulos se leen aquí con import tardío."""
    global _ESQ
    if _ESQ is None:
        _ESQ = _armar()
    return _ESQ


def _armar():
    import agenda as ag
    import esperando as es
    import limpieza as lim
    import midia as md
    import notas as nt
    import respuestas as rs
    A = _ajuste
    import festivos as fv
    return [
        # --- tú y tu organización
        A("perfil.pais", "perfil", "opcion", "País (festivos)", "CO",
          "Decide qué días no cuentan como hábiles en Plazos y en los avisos. Los regionales, en «Días no hábiles propios».",
          opciones=list(fv.PAISES)),
        A("perfil.organizacion", "perfil", "libre", "Nombre de tu organización", "",
          "Opcional. Se usa en el tono de los correos que Claude redacta por ti. Ranvi no lo envía a nadie."),
        A("grupos.trabajo", "perfil", "libre", "Nombre del primer grupo de cuentas", "Trabajo",
          "Cómo se llaman en pantalla tus cuentas de trabajo."),
        A("grupos.emprendimiento", "perfil", "libre", "Nombre del segundo grupo de cuentas", "Personal",
          "Cómo se llaman tus demás cuentas: personales, un emprendimiento…"),
        A("perfil.tono_trabajo", "perfil", "libre", "Tono de los correos del primer grupo", "formal, cordial y concreto"),
        A("perfil.tono_personal", "perfil", "libre", "Tono de los correos del segundo grupo", "cercano y profesional"),
        A("equipo.activo", "perfil", "bool", "Seguimiento de tareas del equipo (Equipo)", False,
          "Muestra «Equipo» para conectar una aplicación de seguimiento de tareas. Si la desactivas, deja de verse; no borra nada."),
        # --- jornada y días
        A("jornada.inicio", "general", "hora", "Inicio de la jornada", "07:30",
          "Desde esta hora Ranvi saluda con «Mi día» y puede avisar desde el notch."),
        A("jornada.fin", "general", "hora", "Fin de la jornada", "18:00", "Después de esta hora no hay avisos del día."),
        A("jornada.dias", "general", "dias", "Días de la jornada", list(DIAS[:5]),
          "Días en que Ranvi avisa. Los festivos de tu país y tus días no hábiles nunca cuentan."),
        A("jornada.dias_no_habiles", "general", "fechas", "Días no hábiles propios", [],
          "Receso, vacaciones colectivas… Una fecha (AAAA-MM-DD) o un rango (AAAA-MM-DD a AAAA-MM-DD). "
          "Plazos no los cuenta como hábiles y Ranvi no avisa esos días."),
        A("vigilancia.mostrar_siempre", "general", "bool", "Mostrar a Ranvi siempre en el notch", True,
          "Si lo desactivas, solo aparece cuando tiene algo que decir."),
        # --- cuentas y grupos (una sola lista para Agenda, Correos, Esperando, Plazos y Mi día)
        A("agenda.trabajo", "cuentas", "lista", "Palabras de las cuentas de trabajo", ag.REGLAS_DEFECTO["trabajo"],
          "Si el nombre de la cuenta o del calendario contiene alguna, es del primer grupo (el de trabajo)."),
        A("agenda.emprendimiento", "cuentas", "lista", "Palabras de las demás cuentas (personales, emprendimiento)",
          ag.REGLAS_DEFECTO["emprendimiento"]),
        A("agenda.ignorar", "cuentas", "lista", "Calendarios que no se miran", ag.REGLAS_DEFECTO["ignorar"],
          "Festivos, cumpleaños, sugerencias…"),
        # --- correo
        A("correo.ventana_dias", "correo", "entero", "Entre semana, días hacia atrás que se leen en Mail", 0,
          "0 = solo los correos de hoy. Leer más hace que Mail tarde más en responder mientras Ranvi lee.", 0, 7),
        A("correo.ventana_lunes_dias", "correo", "entero", "Los lunes, días hacia atrás que se leen en Mail", 3,
          "3 = desde el viernes.", 0, 7),
        A("correo.dia_plazos", "correo", "opcion", "Día en que Ranvi lee el texto de los correos para Plazos",
          "lunes", "Una vez ese día, con Mail abierto (o cuando pulsas «Revisar correo ahora»).", opciones=list(DIAS[:5])),
        A("correo.recordar_dias", "correo", "entero", "Días que Plazos recuerda lo leído del correo", 21, "", 3, 60),
        A("correos_por_responder.dias_aviso", "correo", "entero", "Avisar de un correo sin responder desde (días hábiles)",
          de=(rs.DEFECTO, "dias_aviso"), minimo=1, maximo=30),
        A("correos_por_responder.dias_ventana", "correo", "entero", "Correos por responder: días que se conservan",
          de=(rs.DEFECTO, "dias_ventana"), minimo=7, maximo=120),
        A("correos_por_responder.ignorar_remitentes", "correo", "lista", "Remitentes que nunca piden respuesta",
          ayuda="Palabras del remitente (además de no-reply, boletines…).", de=(rs.DEFECTO, "ignorar_remitentes")),
        A("correos_por_responder.ignorar_asuntos", "correo", "lista", "Asuntos que nunca piden respuesta",
          de=(rs.DEFECTO, "ignorar_asuntos")),
        # --- agenda y mi día
        A("agenda_avisos.minutos_antes", "agenda", "entero", "Avisar antes de cada reunión (minutos)", 10,
          "0 = no avisar.", 0, 120),
        A("agenda_avisos.resumen_lunes", "agenda", "bool", "Resumen de la semana los lunes", True,
          "Si «Mi día» está activo, su saludo del lunes lo sustituye."),
        A("mi_dia.aviso_notch", "agenda", "bool", "Saludo de «Mi día» en el notch", de=(md.DEFECTO, "aviso_notch")),
        A("mi_dia.max_lo_primero", "agenda", "entero", "Máximo de cosas en «Lo primero»", de=(md.DEFECTO, "max_lo_primero"),
          minimo=1, maximo=20),
        # --- esperando respuesta
        A("esperando_respuesta.dias_aviso", "esperando", "entero", "Aparece en la lista desde (días hábiles)",
          de=(es.DEFECTO, "dias_aviso"), minimo=1, maximo=30),
        A("esperando_respuesta.dias_largo", "esperando", "entero", "«Lleva mucho» desde (días hábiles)",
          de=(es.DEFECTO, "dias_largo"), minimo=1, maximo=60),
        A("esperando_respuesta.dias_ventana", "esperando", "entero", "Días que se conservan los envíos",
          de=(es.DEFECTO, "dias_ventana"), minimo=7, maximo=120),
        A("esperando_respuesta.max_destinatarios", "esperando", "entero", "Más destinatarios que esto = envío masivo",
          de=(es.DEFECTO, "max_destinatarios"), minimo=1, maximo=50),
        A("esperando_respuesta.incluir_respuestas", "esperando", "bool", "Contar también tus respuestas (RE:)",
          de=(es.DEFECTO, "incluir_respuestas")),
        A("esperando_respuesta.ignorar_asuntos", "esperando", "lista", "Asuntos que no esperan respuesta",
          de=(es.DEFECTO, "ignorar_asuntos")),
        # --- notas y equipo: un solo plazo por defecto para tareas (Notas y Agentica)
        A("notas.dias_tarea", "tareas", "entero", "Plazo por defecto de una tarea (días hábiles)",
          de=(nt.DEFECTO, "dias_tarea"), ayuda="Para Notas y para asignar en Agentica.", minimo=1, maximo=30),
        A("notas.hora_vence", "tareas", "hora", "Hora de vencimiento por defecto", "17:00"),
        A("notas.hora_reunion", "tareas", "hora", "Hora por defecto de una reunión", de=(nt.DEFECTO, "hora_reunion")),
        A("notas.duracion_reunion", "tareas", "entero", "Duración por defecto de una reunión (minutos)",
          de=(nt.DEFECTO, "duracion_reunion"), minimo=15, maximo=480),
        # --- limpieza
        A("limpieza.dias_bandeja", "limpieza", "entero", "Días en Por_clasificar para considerarlo olvidado",
          de=(lim.DEFECTO, "dias_bandeja"), minimo=7, maximo=365),
        A("limpieza.mb_pesado", "limpieza", "entero", "Archivo pesado desde (MB)", de=(lim.DEFECTO, "mb_pesado"),
          minimo=10, maximo=10000),
        A("limpieza.meses_sin_uso", "limpieza", "entero", "Sin uso desde (meses sin abrir)", de=(lim.DEFECTO, "meses_sin_uso"),
          minimo=1, maximo=120),
        A("limpieza.kb_min_duplicado", "limpieza", "entero", "Duplicados: ignorar archivos de menos de (KB)",
          de=(lim.DEFECTO, "kb_min_duplicado"), minimo=0, maximo=10240),
        A("limpieza.analisis_semanal", "limpieza", "bool", "Análisis semanal automático (en reposo y con cargador)",
          de=(lim.DEFECTO, "analisis_semanal")),
        A("limpieza.aviso_mensual_gb", "limpieza", "decimal", "Avisar una vez al mes si se pueden liberar más de (GB)",
          de=(lim.DEFECTO, "aviso_mensual_gb"), ayuda="0 = nunca.", minimo=0, maximo=500),
        A("limpieza.excluir_carpetas", "limpieza", "lista", "Carpetas que la limpieza no revisa",
          de=(lim.DEFECTO, "excluir_carpetas")),
        # --- organizar y vigilancia
        A("nombre_estandar", "organizar", "bool", "Proponer el nombre estándar (AAAA-MM-DD_Tema_vN)", False),
        A("duplicados", "organizar", "opcion", "Archivos repetidos", "apartar",
          "apartar = a «_Duplicados_para_revisar»; avisar = dejarlos donde están.", opciones=["apartar", "avisar"]),
        A("edad_minima_minutos", "organizar", "entero", "Ignorar archivos modificados hace menos de (minutos)", 1,
          "Por si siguen descargándose.", 0, 1440),
        A("vigilancia.activa", "organizar", "bool", "Vigilar Descargas y Escritorio", True),
        A("vigilancia.min_archivos", "organizar", "entero", "Avisar desde (archivos)", 1, "", 1, 500),
        A("vigilancia.horas_aviso", "organizar", "decimal", "Pedir permiso si llevan más de (horas)", 4.0, "", 0, 240),
        A("vigilancia.recordar_minutos", "organizar", "entero", "«Más tarde» recuerda en (minutos)", 60, "", 1, 1440),
        A("codigos_institucionales", "organizar", "texto", "Códigos institucionales que se conservan en el nombre",
          "", "Expresión regular, p. ej. ^(ABC|XYZ). Vacío = ninguno."),
        A("carpetas_contenedoras", "organizar", "lista", "Carpetas contenedoras (sus subcarpetas son procesos)", [],
          "Por ejemplo el nombre de tu organización: dentro de ella, cada subcarpeta cuenta como un proceso."),
        # --- aprender de tus acciones (fase 4): Ranvi siempre pregunta antes de cambiar algo
        A("aprender.proponer_reglas", "organizar", "bool", "Ofrecer crear una regla cuando cambias la carpeta propuesta", True,
          "Al terminar de organizar, si elegiste otra carpeta, Ranvi pregunta si debe recordarla."),
        A("aprender.dias_sin_uso", "organizar", "entero", "Sugerir desactivar reglas sin uso durante (días)", 90,
          "Solo cuenta lo organizado con Ranvi. 0 = no sugerir nunca.", 0, 730),
        A("aprender.ignorar_remitentes", "correo", "bool", "Ofrecer ignorar a un remitente que nunca pide respuesta", True,
          "Tras marcar sus correos como «No requiere respuesta», Ranvi pregunta si debe ignorarlo siempre."),
        A("aprender.veces_remitente", "correo", "entero", "Preguntar desde la vez número", 2,
          "Cuántas veces marcas «No requiere respuesta» a un mismo remitente antes de que Ranvi pregunte.", 1, 10),
        # --- seguridad (cambiar pide confirmación)
        A("zonas_protegidas", "seguridad", "lista", "Zonas protegidas (Ranvi nunca mueve nada aquí)", [], confirmar=True),
        A("destinos_permitidos_en_zonas_protegidas", "seguridad", "lista", "Excepciones: destinos permitidos", [],
          confirmar=True),
        A("ignorar_nombres", "seguridad", "lista", "Nombres de archivo que nunca se tocan", [], confirmar=True),
        A("ignorar_extensiones", "seguridad", "lista", "Extensiones que nunca se tocan", [], confirmar=True),
        A("no_indexar", "seguridad", "lista", "Carpetas que no se indexan", [], confirmar=True),
    ]


def _defecto(a):
    if a["de"]:
        d, k = a["de"]
        v = d[k]
        return list(v) if isinstance(v, list) else v
    return list(a["defecto"]) if isinstance(a["defecto"], list) else a["defecto"]


def _leer(data, clave):
    o = data
    for p in clave.split("."):
        if not isinstance(o, dict) or p not in o:
            return None, False
        o = o[p]
    return o, True


def _escribir(data, clave, valor):
    partes = clave.split(".")
    o = data
    for p in partes[:-1]:
        if not isinstance(o.get(p), dict):
            o[p] = {}
        o = o[p]
    o[partes[-1]] = valor


def valor(cfg, clave):
    """Valor efectivo de un ajuste (el de reglas.json o, si no está, el recomendado)."""
    a = next((x for x in esquema() if x["clave"] == clave), None)
    v, hay = _leer(cfg.data, clave)
    if a is None:
        return v
    if hay:
        try:
            return validar(a, v)
        except ValueError:
            pass
    return _defecto(a)


def valores(cfg):
    return {a["clave"]: valor(cfg, a["clave"]) for a in esquema()}


# ----------------------------------------------------------------------------- validación
_RX_HORA = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
_RX_FECHA = r"\d{4}-\d{2}-\d{2}"


def _fecha_o_rango(t):
    t = str(t).strip()
    m = re.fullmatch(r"(%s)(?:\s*(?:a|-|/|hasta)\s*(%s))?" % (_RX_FECHA, _RX_FECHA), t)
    if not m:
        raise ValueError("«%s» no es una fecha (AAAA-MM-DD) ni un rango (AAAA-MM-DD a AAAA-MM-DD)" % t[:40])
    a = dt.date.fromisoformat(m.group(1))
    b = dt.date.fromisoformat(m.group(2)) if m.group(2) else a
    if b < a:
        raise ValueError("el rango «%s» termina antes de empezar" % t[:40])
    if (b - a).days > 366:
        raise ValueError("el rango «%s» es de más de un año" % t[:40])
    return a.isoformat() if a == b else "%s a %s" % (a.isoformat(), b.isoformat())


def validar(a, v):
    t = a["tipo"]
    if t == "bool":
        if isinstance(v, bool):
            return v
        if str(v).lower() in ("true", "1", "si", "sí"):
            return True
        if str(v).lower() in ("false", "0", "no"):
            return False
        raise ValueError("debe ser sí o no")
    if t in ("entero", "decimal"):
        try:
            if isinstance(v, bool):
                raise ValueError
            f = float(str(v).replace(",", "."))
            if t == "entero" and f != int(f):
                raise ValueError
        except (TypeError, ValueError):
            raise ValueError("debe ser un número" + (" entero" if t == "entero" else ""))
        n = int(f) if t == "entero" else f
        if a["min"] is not None and n < a["min"] or a["max"] is not None and n > a["max"]:
            raise ValueError("debe estar entre %s y %s" % (a["min"], a["max"]))
        return n
    if t == "hora":
        m = _RX_HORA.match(str(v).strip())
        if not m:
            raise ValueError("hora no válida (usa HH:MM)")
        return "%02d:%s" % (int(m.group(1)), m.group(2))
    if t == "opcion":
        if str(v) not in a["opciones"]:
            raise ValueError("opción no válida")
        return str(v)
    if t == "libre":                                         # texto corto sin más: nombres, tonos
        s = " ".join(str(v).split())
        if len(s) > 120:
            raise ValueError("máximo 120 caracteres")
        if a["clave"].startswith("grupos.") and not s:
            raise ValueError("no puede quedar vacío")
        return s
    if t == "texto":                                         # expresión regular; vacío = ninguna
        s = str(v).strip()
        if len(s) > 500:
            raise ValueError("demasiado largo")
        if not s:
            return s
        try:
            re.compile(s)
        except re.error:
            raise ValueError("no es una expresión válida")
        return s
    if t in ("lista", "dias", "fechas"):
        if isinstance(v, str):
            v = [x for x in re.split(r"[\n,;]", v)]
        if not isinstance(v, list):
            raise ValueError("debe ser una lista")
        out = []
        for x in v:
            s = str(x).strip()
            if not s:
                continue
            if t == "dias":
                s = s.lower().replace("é", "e").replace("á", "a")
                if s not in DIAS:
                    raise ValueError("«%s» no es un día de la semana" % s[:20])
            elif t == "fechas":
                s = _fecha_o_rango(s)
            elif len(s) > 300:
                raise ValueError("un elemento es demasiado largo")
            if s not in out:
                out.append(s)
        if len(out) > 500:
            raise ValueError("demasiados elementos")
        if t == "dias":
            if not out:
                raise ValueError("elige al menos un día")
            out = [d for d in DIAS if d in out]
        return out
    raise ValueError("tipo desconocido")


# ----------------------------------------------------------------------------- cambiar, historial, deshacer
def _dir_historial(cfg):
    """Junto a reglas.json (donde ya está reglas.json.bak): cada archivo de reglas lleva su propio historial."""
    return os.path.join(os.path.dirname(os.path.abspath(cfg.ruta)), "historial_reglas")


def guardar_copia(cfg, motivo=""):
    """Copia fechada de reglas.json ANTES de cambiarlo (la llama Config.guardar)."""
    if not cfg.ruta or not os.path.exists(cfg.ruta):
        return
    d = _dir_historial(cfg)
    os.makedirs(d, exist_ok=True)
    base = time.strftime("reglas_%Y%m%d-%H%M%S")
    destino, n = os.path.join(d, base + ".json"), 1
    while os.path.exists(destino):
        n += 1
        destino = os.path.join(d, "%s_%d.json" % (base, n))
    shutil.copy2(cfg.ruta, destino)
    if motivo:
        with open(destino + ".motivo", "w", encoding="utf8") as fh:
            fh.write(motivo[:200])
    copias = sorted(f for f in os.listdir(d) if f.startswith("reglas_") and f.endswith(".json"))
    for f in copias[:-MAX_HISTORIAL]:                # solo las copias propias más antiguas
        for x in (f, f + ".motivo"):
            try:
                os.remove(os.path.join(d, x))
            except OSError:
                pass


def historial(cfg):
    d = _dir_historial(cfg)
    if not os.path.isdir(d):
        return {"copias": []}
    out = []
    for f in sorted((f for f in os.listdir(d) if f.startswith("reglas_") and f.endswith(".json")), reverse=True):
        m = re.match(r"reglas_(\d{8})-(\d{6})", f)
        motivo = ""
        try:
            with open(os.path.join(d, f + ".motivo"), encoding="utf8") as fh:
                motivo = fh.read()
        except OSError:
            pass
        out.append({"id": f, "fecha": "%s-%s-%sT%s:%s:%s" % (m.group(1)[:4], m.group(1)[4:6], m.group(1)[6:],
                                                               m.group(2)[:2], m.group(2)[2:4], m.group(2)[4:]) if m else "",
                    "motivo": motivo})
    return {"copias": out}


def cambiar(cfg, cambios, confirmado=False, motivo="Ajustes"):
    """Valida y guarda varios ajustes juntos. Nada se guarda si alguno no es válido. Los de «Seguridad» piden
    confirmación: sin ella se devuelve qué falta confirmar."""
    if not isinstance(cambios, dict) or not cambios:
        return {"error": "No hay cambios."}
    por_clave = {a["clave"]: a for a in esquema()}
    limpios, errores, por_confirmar = {}, {}, []
    for k, v in cambios.items():
        a = por_clave.get(k)
        if not a:
            errores[k] = "ajuste desconocido"
            continue
        try:
            limpios[k] = validar(a, v)
        except ValueError as e:
            errores[k] = str(e)
            continue
        if a["confirmar"] and limpios[k] != valor(cfg, k):
            por_confirmar.append(k)
    if errores:
        return {"error": "Hay valores no válidos.", "errores": errores}
    if por_confirmar and not confirmado:
        return {"confirmar": por_confirmar, "mensaje": "Estos ajustes protegen tus carpetas: confirma el cambio."}
    if "jornada.inicio" in limpios or "jornada.fin" in limpios:
        ini = limpios.get("jornada.inicio", valor(cfg, "jornada.inicio"))
        fin = limpios.get("jornada.fin", valor(cfg, "jornada.fin"))
        if fin <= ini:
            return {"error": "Hay valores no válidos.", "errores": {"jornada.fin": "debe ser después del inicio"}}
    reales = {k: v for k, v in limpios.items() if v != valor(cfg, k) or _leer(cfg.data, k)[1] is False}
    if not reales:
        return {"ok": True, "cambiados": []}
    for k, v in reales.items():
        _escribir(cfg.data, k, v)
    cfg.guardar(motivo=motivo + ": " + ", ".join(sorted(reales))[:150])
    recargar(cfg, cfg.data)
    return {"ok": True, "cambiados": sorted(reales)}


def restaurar_seccion(cfg, seccion):
    """«Volver a lo recomendado» en una sección (no toca las reglas de Organizar)."""
    cambios = {a["clave"]: _defecto(a) for a in esquema() if a["seccion"] == seccion and not a["confirmar"]}
    if not cambios:
        return {"error": "Sección desconocida."}
    return cambiar(cfg, cambios, motivo="Valores recomendados de " + seccion)


def volver_a(cfg, copia):
    """Vuelve a una copia del historial (antes guarda la versión actual, así también se puede deshacer)."""
    if not re.fullmatch(r"reglas_\d{8}-\d{6}(_\d+)?\.json", str(copia or "")):
        return {"error": "Copia no válida."}
    ruta = os.path.join(_dir_historial(cfg), copia)
    try:
        with open(ruta, encoding="utf8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict) or "origenes" not in data:
            raise ValueError
    except (OSError, ValueError):
        return {"error": "No puedo leer esa copia."}
    cfg.data.clear()
    cfg.data.update(data)
    cfg.guardar(motivo="Antes de volver a " + copia)
    recargar(cfg, cfg.data)
    return {"ok": True}


# ----------------------------------------------------------------------------- recargar sin reiniciar
def recargar(cfg, data=None):
    """Vuelve a calcular todo lo que depende de reglas.json, en el mismo objeto (quien lo tenga ve lo nuevo)."""
    if data is None:
        with open(cfg.ruta, encoding="utf8") as fh:
            data = json.load(fh)
    cfg.__init__(data, cfg.ruta)
    aplicar(cfg)


def recargar_si_cambio(cfg):
    """Si alguien editó reglas.json a mano, lo carga. Si el archivo tiene un error, sigue con lo anterior y lo dice."""
    if not cfg.ruta or not os.path.exists(cfg.ruta):
        return None
    m = os.path.getmtime(cfg.ruta)
    if m == cfg.mtime:
        return None
    try:
        recargar(cfg)
        cfg.error_reglas = ""
        return True
    except (OSError, ValueError, KeyError) as e:
        cfg.mtime = m
        cfg.error_reglas = "reglas.json tiene un error y sigo con la versión anterior: %s" % str(e)[:200]
        return False


def aplicar(cfg):
    """Lo que vive fuera de cfg.data: los días no hábiles propios (Plazos los usa al contar días hábiles)."""
    dias = set()
    for t in valor(cfg, "jornada.dias_no_habiles"):
        partes = t.split(" a ")
        a = dt.date.fromisoformat(partes[0])
        b = dt.date.fromisoformat(partes[-1])
        while a <= b:
            dias.add(a)
            a += dt.timedelta(days=1)
    pz.fijar_dias_propios(dias)
    import agenda as ag
    pz.fijar_pais(valor(cfg, "perfil.pais"))
    for g in ("trabajo", "emprendimiento"):
        nombre = str(valor(cfg, "grupos." + g) or "").strip()
        ag.NOMBRES[g] = nombre[:40] or {"trabajo": "Trabajo", "emprendimiento": "Personal"}[g]


# ----------------------------------------------------------------------------- lo que usan las funciones y la app
def _min(h):
    a, b = h.split(":")
    return int(a) * 60 + int(b)


def dia_de_jornada(cfg, d: dt.date) -> bool:
    """¿Ranvi avisa ese día? Día de la jornada y no festivo ni día no hábil propio."""
    return DIAS[d.weekday()] in valor(cfg, "jornada.dias") and d not in pz.festivos(d.year) and not pz.es_propio(d)


def en_jornada(cfg, ahora: dt.datetime = None) -> bool:
    ahora = ahora or dt.datetime.now()
    m = ahora.hour * 60 + ahora.minute
    return dia_de_jornada(cfg, ahora.date()) and _min(valor(cfg, "jornada.inicio")) <= m < _min(valor(cfg, "jornada.fin"))


def ventana_correo_dias(cfg, hoy: dt.date = None) -> int:
    """Días hacia atrás (además de hoy) que Ranvi lee en Mail hoy."""
    hoy = hoy or dt.date.today()
    return int(valor(cfg, "correo.ventana_lunes_dias" if hoy.weekday() == 0 else "correo.ventana_dias"))


def para_app(cfg, ahora: dt.datetime = None):
    """Lo que la app (Swift) necesita, ya calculado: así no repite reglas."""
    ahora = ahora or dt.datetime.now()
    v = valores(cfg)
    return {
        "jornada_inicio_min": _min(v["jornada.inicio"]), "jornada_fin_min": _min(v["jornada.fin"]),
        "hoy_laborable": dia_de_jornada(cfg, ahora.date()), "en_jornada": en_jornada(cfg, ahora),
        "correo_ventana_dias": ventana_correo_dias(cfg, ahora.date()),
        "correo_dia_plazos": DIAS.index(v["correo.dia_plazos"]) + 2,      # como Calendar.weekday de Swift (lunes = 2)
        "correo_recordar_dias": v["correo.recordar_dias"],
        "aviso_reunion_min": v["agenda_avisos.minutos_antes"], "resumen_lunes": v["agenda_avisos.resumen_lunes"],
        "equipo_activo": bool(v["equipo.activo"]),
    }


CLAVES_PERFIL = ("perfil.pais", "perfil.organizacion", "grupos.trabajo", "grupos.emprendimiento", "perfil.tono_trabajo",
                 "perfil.tono_personal", "equipo.activo")


def perfil(cfg):
    """Quién eres para Ranvi: lo que la bienvenida pregunta y lo que la ventana usa para nombrar y redactar."""
    import festivos as fv
    v = {k: valor(cfg, k) for k in CLAVES_PERFIL}
    return {"configurado": bool((cfg.data.get("perfil") or {}).get("configurado")),
            "pais": v["perfil.pais"], "organizacion": v["perfil.organizacion"],
            "grupos": {"trabajo": v["grupos.trabajo"], "emprendimiento": v["grupos.emprendimiento"]},
            "tono": {"trabajo": v["perfil.tono_trabajo"], "personal": v["perfil.tono_personal"]},
            "equipo_activo": bool(v["equipo.activo"]),
            "paises": [{"id": k, "nombre": n[0], "nota": n[2]} for k, n in fv.PAISES.items()]}


def guardar_perfil(cfg, d):
    """Guarda lo que respondió la bienvenida (o la sección «Tú y tu organización») y la da por hecha."""
    cambios = {k: d[k] for k in CLAVES_PERFIL if k in d}
    if cambios:
        r = cambiar(cfg, cambios, motivo="Perfil")
        if r.get("error"):
            return r
    if not (cfg.data.get("perfil") or {}).get("configurado"):
        cfg.data.setdefault("perfil", {})["configurado"] = True
        cfg.guardar(motivo="Bienvenida terminada")
        recargar(cfg, cfg.data)
    return {"ok": True, **perfil(cfg)}


def pantalla(cfg):
    """Esquema + valores, por sección (para la pantalla de Ajustes)."""
    v = valores(cfg)
    secciones = []
    for sid, titulo, desc in SECCIONES:
        ajustes = [dict({k: a[k] for k in ("clave", "tipo", "etiqueta", "ayuda", "min", "max", "opciones", "confirmar")},
                        valor=v[a["clave"]], defecto=_defecto(a)) for a in esquema() if a["seccion"] == sid]
        secciones.append({"id": sid, "titulo": titulo, "descripcion": desc, "ajustes": ajustes})
    return {"secciones": secciones, "error_reglas": getattr(cfg, "error_reglas", ""), "ruta": cfg.ruta or ""}
