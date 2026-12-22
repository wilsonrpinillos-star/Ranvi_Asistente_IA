#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Servidor local de Ranvi_Asistente_IA.

Seguridad: solo escucha en 127.0.0.1, puerto aleatorio; cada llamada exige un token secreto y la cabecera Host correcta
(evita que otras páginas o programas lo usen). Lo único que sale a Internet es la conexión con Agentica (integración opcional), si el
usuario la configura (agentica.py): solo a esa dirección, por HTTPS.
Hay dos tokens: el de la ventana y el de la app. Las rutas que tocan la clave de Agentica exigen el de la app, que la
ventana no conoce: la clave nunca llega a la página.
Lo lanza la app (Ranvi_Asistente_IA.app), que muestra la interfaz en una ventana.
"""
import json
import os
import secrets
import sys
import threading
import http.server
from urllib.parse import urlparse

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import plataforma as pl  # noqa: E402
import ranvi_core as oc  # noqa: E402
import vigilancia as vg  # noqa: E402
import plazos as pz  # noqa: E402
import agenda as ag  # noqa: E402
import respuestas as rs  # noqa: E402
import exportar as ex  # noqa: E402
import autonomia as au  # noqa: E402
import posponer as pp  # noqa: E402
import esperando as es  # noqa: E402
import midia as md  # noqa: E402
import limpieza as lim  # noqa: E402
import notas as nt  # noqa: E402
import agentica as at  # noqa: E402
import configuracion as cf  # noqa: E402
import editor_reglas as er  # noqa: E402
import aprender as apr  # noqa: E402
import almacen as al  # noqa: E402
import time  # noqa: E402

if sys.version_info < (3, 9):
    sys.stderr.write("Ranvi necesita Python 3.9 o superior (hay %s).\n" % sys.version.split()[0])
    sys.exit(3)

# Tipos de archivo que «Abrir» nunca ejecuta: se muestran en el explorador (el usuario decide). Lista en plataforma.py.
NO_SE_ABRE = pl.NO_SE_ABRE
MAX_CUERPO = 8 * 1024 * 1024        # un archivo de apoyo de 4 MB en base64 pesa ~5,4 MB (Asignar en Agentica)


def entorno(nombre):
    """Variable RANVI_<nombre> que pasa la app. Acepta también el prefijo de las versiones anteriores de la app,
    para que el motor siga funcionando con una app instalada antes del cambio de nombre."""
    return os.environ.get("RANVI_" + nombre) or os.environ.get("ORGANIZABCR_" + nombre)


def abrir_seguro(ruta):
    """Abre un documento con su app; lo ejecutable solo se muestra en Finder. Devuelve (ok, mensaje)."""
    ext = os.path.splitext(ruta)[1].lower()
    if ext in NO_SE_ABRE or (os.path.isfile(ruta) and os.access(ruta, os.X_OK) and not ext):
        pl.revelar(ruta)
        return True, "Es un programa o script: no lo abro; lo mostré en el explorador de archivos."
    pl.abrir(ruta)
    return True, ""


def ruta_reglas():
    """Dónde vive la configuración de ESTA persona: nunca dentro del programa, siempre en su carpeta de datos.
    1) RANVI_REGLAS (desarrollo o pruebas) · 2) reglas.json de la carpeta de datos · 3) primer arranque: se crea desde la
    plantilla neutra, o se copia (una sola vez) la configuración de una versión anterior que indique la app."""
    r = entorno("REGLAS")
    if r and os.path.exists(r):
        return r
    destino = os.path.join(pl.dir_datos(), "reglas.json")
    if os.path.exists(destino):
        return destino
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    antigua = entorno("REGLAS_ANTIGUAS")
    if antigua and os.path.isfile(antigua):
        with open(antigua, encoding="utf8") as fh:
            data = json.load(fh)
        data.setdefault("perfil", {})["configurado"] = True        # quien ya usaba Ranvi no vuelve a ver la bienvenida
        data.setdefault("equipo", {}).setdefault("activo", True)   # y conserva «Equipo» tal como lo tenía
        origen = "copiada de " + antigua
    else:
        with open(os.path.join(AQUI, "defaults", "reglas.base.json"), encoding="utf8") as fh:
            data = json.load(fh)
        origen = "creada desde la plantilla"
    tmp = destino + ".tmp"
    with open(tmp, "w", encoding="utf8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, destino)
    sys.stderr.write("Configuración %s → %s\n" % (origen, destino))
    return destino


class Estado:
    def __init__(self):
        self.cfg = oc.cargar_config(ruta_reglas())
        cf.aplicar(self.cfg)                          # días no hábiles propios (Ajustes → Jornada y días)
        oc.migrar_registros(self.cfg)
        self.token = secrets.token_urlsafe(18)
        self.token_app = secrets.token_urlsafe(18)     # solo la app (para la clave de Agentica)
        self.lock = threading.Lock()
        self.lock_pesado = threading.Lock()          # escanear y buscar: no frenan al resto de la ventana
        self.lock_indice = threading.Lock()
        self.puerto = 0
        self.build = entorno("BUILD") or "desarrollo"
        self.dir_datos = os.path.dirname(self.cfg.ruta_estado)
        al.configurar(self.dir_datos)
        al.registrar("Motor iniciado (versión %s, compilación %s, Python %s)" % (
            oc.VERSION, self.build, sys.version.split()[0]))
        self.estaticos = {}                            # la interfaz (HTML, CSS y los módulos JS): se lee una vez
        tipos = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}
        for nombre in sorted(os.listdir(os.path.join(AQUI, "ui"))):
            tipo = tipos.get(os.path.splitext(nombre)[1])
            if tipo and not nombre.startswith("."):
                with open(os.path.join(AQUI, "ui", nombre), encoding="utf8") as fh:
                    self.estaticos[nombre] = (fh.read(), tipo)
        self.html = self.estaticos["index.html"][0]
        # plazos: revisa Documentos en segundo plano (la primera vez tarda unos minutos; luego solo lo que cambió)
        self.escaner = pz.Escaner(self.cfg, entorno("EXTRACTOR"))
        self.limpieza = lim.Analizador(self.cfg)      # «Limpieza de Documentos»: a petición y una vez por semana
        self._indice, self._indice_t = None, 0.0
        self.soltados = []          # lo último que se soltó sobre Ranvi (para elegir otra carpeta desde la ventana)

    def indice(self):
        """Índice de Documentos reutilizado 2 minutos (buscar escribe letra a letra)."""
        with self.lock_indice:
            if self._indice is None or time.time() - self._indice_t > 120:
                self._indice, self._indice_t = oc.Indice(self.cfg), time.time()
            return self._indice

    def olvidar_indice(self):
        self._indice = None

    def resumen(self):
        c = self.cfg
        return {
            "version": oc.VERSION, "documentos": c.doc,
            "origenes": {k: {"ruta": v, "existe": os.path.isdir(v)} for k, v in c.origenes.items()},
            "ajustes": {"nombre_estandar": c.estandar, "duplicados": c.modo_dup, "edad_minima_minutos": c.edad_min,
                        "prefijo": c.prefijo, "vigilancia_activa": c.vig["activa"], "min_archivos": c.vig["min_archivos"],
                        "horas_aviso": c.vig["horas_aviso"], "recordar_minutos": c.vig["recordar_minutos"],
                        "personaje": c.vig.get("personaje", "Ranvi"), "mostrar_siempre": c.vig.get("mostrar_siempre", True)},
            "reglas_propias": [{"nombre": r["nombre"], "destino": r["destino"]} for r in c.data.get("reglas", [])
                               if r.get("origen") == "usuario"],
            "n_reglas": len(c.data.get("reglas", [])), "lotes": oc.listar_lotes(c)[:15],
        }


ST = None
RUTAS_PESADAS = ("/api/escanear", "/api/buscar", "/api/soltar/proponer", "/api/limpieza/analizar", "/api/autonomia/ejecutar")


def _ultima_copia():
    d = os.path.join(ST.dir_datos, "copias")
    try:
        dias = sorted(x for x in os.listdir(d) if len(x) == 10 and os.path.isdir(os.path.join(d, x)))
        return dias[-1] if dias else ""
    except OSError:
        return ""


def salud():
    """Estado del motor para el panel «Salud de Ranvi»: versión, compilación, Python, cuándo se leyó cada fuente por
    última vez (0 = nunca) y los problemas recientes de almacenamiento."""
    c = ST.cfg
    pl = pz.estado(c)
    ultima_limpieza = ""
    try:
        ultima_limpieza = lim.resumen(c, ST.limpieza).get("fecha") or ""
    except Exception:    # noqa: BLE001 — el panel de salud nunca debe fallar por una fuente
        pass
    ag_e = at.estado(c)
    fuentes = [
        {"id": "documentos", "nombre": "Documentos (plazos)", "cuando": ST.escaner.ultimo, "en_curso": ST.escaner.en_curso,
         "progreso": list(ST.escaner.progreso)},
        {"id": "calendario", "nombre": "Calendario", "cuando": pl.get("actualizado_calendario") or 0},
        {"id": "correo_plazos", "nombre": "Correo (plazos)", "cuando": pl.get("actualizado_correo") or 0},
        {"id": "correo", "nombre": "Correos por responder", "cuando": rs.estado(c).get("actualizado") or 0},
        {"id": "agentica", "nombre": "Agentica (Equipo)", "cuando": ag_e.get("ultima") or 0, "conectada": bool(ag_e.get("origen")),
         "error": ag_e.get("error") or ""},
        {"id": "limpieza", "nombre": "Limpieza de Documentos", "texto": ultima_limpieza},
    ]
    return {"version": oc.VERSION, "build": ST.build, "python": sys.version.split()[0],
            "datos": ST.dir_datos, "copias": os.path.join(ST.dir_datos, "copias"), "ultima_copia": _ultima_copia(),
            "fuentes": fuentes, "ahora": time.time(),
            "problemas": [{"cuando": p["cuando"], "texto": p["texto"]} for p in al.problemas()],
            "agentica_conectada": at.tiene_clave(), "error_reglas": c.error_reglas or ""}


class Manejador(http.server.BaseHTTPRequestHandler):
    server_version = "Ranvi"
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    # -- utilidades
    def _host_ok(self):
        return self.headers.get("Host", "") in ("127.0.0.1:%d" % ST.puerto, "localhost:%d" % ST.puerto)

    def _enviar(self, codigo, cuerpo, tipo="application/json; charset=utf-8"):
        datos = cuerpo if isinstance(cuerpo, bytes) else cuerpo.encode("utf8")
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(datos)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        # Sin scripts en línea: un texto externo (asunto de un correo, nombre de archivo) que llegara a la página sin
        # escapar no podría ejecutarse. Los estilos en línea se mantienen (la interfaz los usa); no ejecutan código.
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; "
                         "frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(datos)

    def _json(self, codigo, obj):
        self._enviar(codigo, json.dumps(obj, ensure_ascii=False))

    def _autorizado(self):
        return self._host_ok() and secrets.compare_digest(self.headers.get("X-Token", ""), ST.token)

    def _es_app(self):
        return secrets.compare_digest(self.headers.get("X-Token-App", ""), ST.token_app)

    # -- GET
    def do_GET(self):
        if not self._host_ok():
            return self._enviar(403, "acceso no permitido", "text/plain; charset=utf-8")
        ruta = urlparse(self.path).path
        if ruta == "/":
            return self._enviar(200, ST.html.replace("__TOKEN__", ST.token), "text/html; charset=utf-8")
        if ruta == "/isla" and "isla.html" in ST.estaticos:          # la isla flotante de Windows y Linux (en Mac la hace el notch)
            return self._enviar(200, ST.estaticos["isla.html"][0].replace("__TOKEN__", ST.token), "text/html; charset=utf-8")
        if ruta.startswith("/ui/") and ruta[4:] not in ("index.html", "isla.html") and ruta[4:] in ST.estaticos:     # solo lo que se cargó al arrancar
            cuerpo, tipo = ST.estaticos[ruta[4:]]
            return self._enviar(200, cuerpo, tipo)
        if ruta == "/api/salud":
            if not self._autorizado():
                return self._json(403, {"error": "no autorizado"})
            return self._json(200, salud())
        if ruta == "/api/estado":
            if not self._autorizado():
                return self._json(403, {"error": "no autorizado"})
            with ST.lock:
                return self._json(200, ST.resumen())
        if ruta == "/api/vigilancia":
            if not self._autorizado():
                return self._json(403, {"error": "no autorizado"})
            with ST.lock:
                cf.recargar_si_cambio(ST.cfg)         # reglas.json editado a mano: se aplica sin reiniciar
                return self._json(200, dict(vg.resumen(ST.cfg), ajustes_app=dict(cf.para_app(ST.cfg), personaje_visual=_personaje_visual(ST.cfg))))
        return self._enviar(404, "no existe", "text/plain; charset=utf-8")

    # -- POST
    def do_POST(self):
        if not self._autorizado():
            return self._json(403, {"error": "no autorizado"})
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self._json(400, {"error": "petición no válida"})
        if n < 0:                                     # un valor negativo dejaría el hilo esperando datos para siempre
            return self._json(400, {"error": "petición no válida"})
        if n > MAX_CUERPO:
            return self._json(413, {"error": "petición demasiado grande"})
        try:
            cuerpo = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(cuerpo, dict):
                raise ValueError
        except ValueError:
            return self._json(400, {"error": "JSON no válido"})
        ruta = urlparse(self.path).path
        try:
            if ruta.startswith("/api/agentica"):      # usa la red: sin el candado, para no frenar la ventana
                resp = self._agentica(ruta, cuerpo)
            elif ruta in RUTAS_PESADAS:               # recorren carpetas: un candado aparte, el resto de la ventana sigue
                with ST.lock_pesado:
                    resp = self._despachar(ruta, cuerpo)
            else:
                with ST.lock:
                    cf.recargar_si_cambio(ST.cfg)
                    resp = self._despachar(ruta, cuerpo)
        except Exception as e:  # nunca tumbar el servidor por un error de una petición
            al.registrar("Error en %s: %r" % (ruta, e), "ERROR")
            return self._json(500, {"error": "error interno: %s" % e})
        self._json(200 if "error" not in resp else 400, resp)

    def _agentica(self, ruta, d):
        """Agentica (fase 6). Conectar, pasar la clave y desconectar: solo la app (token de la app)."""
        cfg = ST.cfg
        if not cf.valor(cfg, "equipo.activo"):
            return {} if ruta == "/api/agentica/aviso" else {"error": "El seguimiento de equipo está desactivado (Ajustes → Tú y tu organización)."}
        if ruta in ("/api/agentica/conectar", "/api/agentica/clave", "/api/agentica/desconectar"):
            if not self._es_app():
                return {"error": "Esto solo lo hace la app (función Equipo)."}
            if ruta == "/api/agentica/conectar":
                r = at.conectar(cfg, str(d.get("texto", "")), str(d.get("equipo", "Mac")))
                if r.get("ok"):
                    at.consultar(cfg)
                return r
            if ruta == "/api/agentica/clave":
                r = at.fijar_clave(cfg, str(d.get("origen", "")), str(d.get("clave", "")))
                if r.get("ok") and d.get("consultar"):
                    at.consultar(cfg)
                return r
            return at.desconectar(cfg)
        if ruta == "/api/agentica":
            return at.equipo(cfg)
        if ruta == "/api/agentica/resumen":
            return at.resumen(cfg)
        if ruta == "/api/agentica/decidir":           # aprobar o devolver (fase 6.3): ventana y notch
            return at.decidir(cfg, d.get("id"), str(d.get("accion", "")), str(d.get("motivo", "")))
        if ruta == "/api/agentica/aviso":             # aviso del notch «Lista para aprobar» (uno por tarea)
            return at.aviso_aprobacion(cfg, marcar=d.get("marcar"))
        if ruta in ("/api/agentica/proponer", "/api/agentica/asignar"):     # asignar desde Notas (fase 6.4)
            nid = str(d.get("id", ""))
            with ST.lock:
                n = nt.nota(cfg, nid)
            if not n:
                return {"error": "No encuentro esa nota."}
            if ruta == "/api/agentica/proponer":
                return at.proponer(cfg, n)
            r = at.asignar(cfg, n, d.get("campos"))
            if r.get("ok"):
                with ST.lock:
                    nt.enlazar_agentica(cfg, nid, r["tarea"], r["responsable"], r.get("adjunto", ""))
            return r
        if ruta == "/api/agentica/consultar":         # «Actualizar» y al despertar el Mac
            r = at.consultar(cfg)
            return r if r.get("ok") else dict(at.resumen(cfg), aviso=r["error"])
        return {"error": "operación desconocida"}

    def _despachar(self, ruta, d):
        cfg = ST.cfg
        if ruta == "/api/escanear":
            origenes = [o for o in d.get("origenes", []) if o in cfg.origenes] or None
            return oc.escanear(cfg, origenes)
        if ruta == "/api/aplicar":
            items = d.get("items", [])
            if not isinstance(items, list) or not items:
                return {"error": "no hay nada seleccionado"}
            if len(items) > 3000:
                return {"error": "demasiados elementos en una sola tanda"}
            items = [{k: (v if isinstance(v, str) else "") for k, v in it.items()} for it in items if isinstance(it, dict)]
            return oc.aplicar(cfg, items)
        if ruta == "/api/deshacer":
            r = oc.deshacer(cfg, d.get("lote") or None)
            if str(r.get("lote", "")).endswith("_l"):
                lim.reabrir_deshechos(cfg, r["lote"])     # lo deshecho vuelve a la tabla de Limpieza
                ST.olvidar_indice()
            return r
        if ruta == "/api/autonomia":                # reglas que Ranvi ofrece organizar solas, y las que ya autorizaste
            return au.panel(cfg)
        if ruta == "/api/autonomia/decidir":
            return au.decidir(cfg, str(d.get("regla", ""))[:200], d.get("decision"))
        if ruta == "/api/autonomia/ejecutar":       # lo pide la app cada pocos minutos (no hace nada sin reglas autorizadas)
            r = au.ejecutar(cfg, activa=bool(d.get("activa", True)))
            if r["movidos"]:
                ST.olvidar_indice()
            return r
        if ruta == "/api/lotes":
            return {"lotes": oc.listar_lotes(cfg)[:min(100, int(d["max"]) if str(d.get("max", "")).isdigit() else 30)]}
        if ruta == "/api/reglas/agregar":
            return oc.agregar_regla(cfg, d.get("contiene", ""), d.get("destino", ""))
        if ruta == "/api/reglas/quitar":
            return er.quitar(cfg, str(d.get("nombre", "")))
        # --- Ajustes y reglas (fase 3): editor de las reglas de Organizar
        if ruta == "/api/reglas/lista":
            carpetas = ST.indice().carpetas
            return dict(er.listar(cfg, carpetas), carpetas=carpetas, comprobacion=apr.comprobar(cfg, carpetas))
        # --- aprender de tus acciones (fase 4): Ranvi propone, tú decides
        if ruta == "/api/aprender/proponer":
            return apr.proponer(cfg, d.get("items"))
        if ruta == "/api/aprender/crear":
            return apr.crear(cfg, d.get("reglas"))
        if ruta == "/api/aprender/remitente":
            return rs.aprender_remitente(cfg, d.get("direccion"), d.get("decision"))
        if ruta == "/api/reglas/guardar":
            return er.guardar(cfg, d.get("regla"), d.get("original"))
        if ruta == "/api/reglas/activar":
            return er.activar(cfg, str(d.get("nombre", "")), d.get("activa"))
        if ruta == "/api/reglas/mover":
            return er.mover(cfg, str(d.get("nombre", "")), d.get("paso", 1))
        if ruta == "/api/reglas/probar":
            return er.probar(cfg, d.get("archivo"), d.get("patron"), d.get("palabras"))
        if ruta == "/api/ajustes":
            return oc.ajustes(cfg, d)
        # --- Ajustes y reglas (fase 1): esquema único, cambios validados, historial
        if ruta == "/api/perfil":
            return cf.perfil(cfg)
        if ruta == "/api/perfil/guardar":
            return cf.guardar_perfil(cfg, d)
        if ruta == "/api/config":
            return cf.pantalla(cfg)
        if ruta == "/api/config/app":
            return cf.para_app(cfg)
        if ruta == "/api/config/cambiar":
            return cf.cambiar(cfg, d.get("cambios"), confirmado=bool(d.get("confirmado")))
        if ruta == "/api/config/recomendados":
            return cf.restaurar_seccion(cfg, str(d.get("seccion", "")))
        if ruta == "/api/config/historial":
            return cf.historial(cfg)
        if ruta == "/api/config/volver":
            return cf.volver_a(cfg, d.get("copia"))
        if ruta == "/api/estado":
            return ST.resumen()
        if ruta == "/api/vigilancia/posponer":
            return vg.posponer(cfg, d.get("minutos"))
        if ruta == "/api/vigilancia/descartar":
            return vg.descartar(cfg)
        if ruta == "/api/vigilancia/reiniciar":
            return vg.reiniciar_descartados(cfg)
        if ruta == "/api/vigilancia/organizar":     # solo desde el botón de aprobación de la isla
            return vg.organizar_seguros(cfg)
        # --- buscar
        if ruta == "/api/buscar":
            if d.get("contenido"):                   # dentro de los documentos (Spotlight, local)
                ext = ST.escaner.extractor if ST.escaner else None
                return {"resultados": oc.buscar_contenido(cfg, str(d.get("q", ""))[:200],
                                                          lambda r: pz.extraer_texto(r, ext, 60000))}
            return {"resultados": oc.buscar(ST.indice(), str(d.get("q", ""))[:200])}
        if ruta == "/api/abrir":
            ab = os.path.realpath(os.path.join(cfg.doc, str(d.get("ruta", ""))))
            if not ab.startswith(cfg.doc + os.sep) or not os.path.exists(ab):
                return {"error": "esa ruta no está dentro de Documentos"}
            _, aviso = abrir_seguro(ab)
            return dict({"ok": True}, **({"aviso": aviso} if aviso else {}))
        # --- plazos
        if ruta == "/api/plazos":
            return {"plazos": pz.listar(cfg, ST.escaner), "resumen": pz.resumen(cfg, ST.escaner)}
        if ruta == "/api/plazos/resumen":
            return pz.resumen(cfg, ST.escaner)
        if ruta == "/api/plazos/marcar":
            return pz.marcar(cfg, str(d.get("id", "")), d.get("accion"), ST.escaner, d.get("opcion"), d.get("hasta"))
        if ruta == "/api/plazos/fuentes":
            return pz.recibir_fuentes(cfg, d.get("tipo"), d.get("items"))
        if ruta == "/api/plazos/actualizar":
            return {"ok": True, "iniciado": ST.escaner.iniciar()}
        if ruta == "/api/plazos/abrir":
            ab = os.path.realpath(str(d.get("ruta", "")))
            if not ab.startswith(cfg.doc + os.sep) or not os.path.exists(ab):
                return {"error": "ese documento no está dentro de Documentos"}
            _, aviso = abrir_seguro(ab)
            return dict({"ok": True}, **({"aviso": aviso} if aviso else {}))
        # --- agenda, recientes y resumen semanal
        if ruta == "/api/agenda":
            import datetime as _dt
            dia = None
            try:
                dia = _dt.date.fromisoformat(str(d.get("dia"))) if d.get("dia") else None
            except ValueError:
                dia = None
            return ag.agenda(cfg, ST.indice(), dia)
        if ruta == "/api/exportar":                # Plazos o Agenda a CSV / .ics (carpeta de datos + Finder)
            import datetime as _dt
            que, fmt = d.get("que"), d.get("formato")
            if que == "plazos" and fmt in ("csv", "ics"):
                lista = ex.plazos_para_exportar(pz.listar(cfg, ST.escaner))
                if not lista:
                    return {"error": "No hay plazos pendientes que exportar."}
                filas = [dict(p, habiles=p.get("habiles", ""), fuente={"documento": "Documento", "correo": "Correo", "calendario": "Calendario"}.get(p["fuente"], p["fuente"])) for p in lista]
                ruta_f = ex.guardar(cfg, "Ranvi_plazos", fmt, ex.csv_de(ex.COL_PLAZOS, filas) if fmt == "csv" else ex.ics_de_plazos(lista))
                n = len(lista)
            elif que == "agenda" and fmt == "csv":
                try:
                    dia = _dt.date.fromisoformat(str(d.get("dia"))) if d.get("dia") else None
                except ValueError:
                    dia = None
                a_ = ag.agenda(cfg, None, dia)
                if not a_["eventos"]:
                    return {"error": "No hay eventos ese día."}
                filas = [dict(e, dia=a_["dia"], atendido="sí" if e.get("atendido") else "") for e in a_["eventos"]]
                ruta_f = ex.guardar(cfg, "Ranvi_agenda_" + a_["dia"], "csv", ex.csv_de(ex.COL_AGENDA, filas))
                n = len(filas)
            else:
                return {"error": "No sé exportar eso."}
            pl.revelar(ruta_f)
            return {"ok": True, "n": n, "archivo": os.path.basename(ruta_f)}
        if ruta == "/api/agenda/marcar":
            return ag.marcar(cfg, str(d.get("id", "")), str(d.get("inicio", "")), d.get("accion"))
        if ruta == "/api/agenda/proximo":
            return {"evento": ag.proximo_aviso(cfg, ST.indice(), minutos=int(d.get("minutos", 10)))}
        if ruta == "/api/recientes":
            r = ag.recientes(ST.indice())
            for x in r["recientes"]:                      # ruta completa: el notch abre el último documento
                x["ruta"] = os.path.join(cfg.doc, x["rel"])
            return r
        if ruta == "/api/informe/guardar":           # borrador local del informe semanal (Markdown en Documentos)
            desp = max(-8, min(2, int(d.get("desplazamiento", 0))))
            r = ag.resumen_semanal(cfg, ST.indice(), ST.escaner, desp)
            sig = ag.resumen_semanal(cfg, ST.indice(), ST.escaner, desp + 1) if desp < 1 else None
            rel = ag.guardar_informe(cfg, ag.informe_markdown(r, sig))
            ST.olvidar_indice()
            pl.revelar(os.path.join(cfg.doc, rel))
            return {"ok": True, "ruta": rel}
        if ruta == "/api/resumen":
            r = ag.resumen_semanal(cfg, ST.indice(), ST.escaner, max(-8, min(2, int(d.get("desplazamiento", 0)))))
            r["limpieza"] = lim.resumen(cfg, ST.limpieza)
            r["texto"] = ag.texto_resumen(r)
            if r["limpiados"]:
                r["texto"] += "\nLimpieza de Documentos: %d archivos apartados, movidos o renombrados." % r["limpiados"]
            if r["limpieza"]["fecha"] and r["limpieza"]["propuestas"]:
                r["texto"] += "\nLimpieza de Documentos pendiente: %d propuestas; puedes liberar hasta %s." % (
                    r["limpieza"]["propuestas"], r["limpieza"]["liberable_txt"])
            return r
        # --- correos por responder (fase 3)
        if ruta == "/api/correos":
            lista = rs.listar(cfg, incluir_resueltos=bool(d.get("todos")))
            return {"correos": lista, "resumen": rs.resumen(cfg),
                    "texto": rs.texto_para_claude([x for x in lista if x["estado"] == "pendiente"])}
        if ruta == "/api/correos/texto":            # los correos que el usuario eligió para llevar a Claude, con su contexto
            ids = d.get("ids")
            if not isinstance(ids, list) or not ids:
                return {"error": "elige al menos un correo"}
            pedidos = {str(i) for i in ids[:40]}
            elegidos = [x for x in rs.listar(cfg) if x["estado"] == "pendiente" and x["id"] in pedidos]
            if not elegidos:
                return {"error": "esos correos ya no están pendientes"}
            return {"texto": rs.texto_para_claude(elegidos, maximo=15, detalle=True), "n": min(len(elegidos), 15),
                    "de": len(elegidos)}
        if ruta == "/api/correos/resumen":
            return rs.resumen(cfg)
        if ruta == "/api/correos/bandeja":          # lo manda la app (Mail del Mac)
            r = rs.recibir(cfg, d)
            if r.get("ok"):                          # «Esperando respuesta»: poda y pide el texto de algunos enviados
                try:
                    pz.recibir_asuntos(cfg, d.get("bandeja"))      # plazos que se ven ya en el asunto, sin esperar al lunes
                except Exception as exc:                           # nunca debe impedir guardar la bandeja
                    al.registrar("plazos por asunto: %s" % exc, "ERROR")
                es.podar(cfg)
                r["leer_enviados"] = es.por_leer(cfg)
            return r
        if ruta == "/api/correos/marcar":
            return rs.marcar(cfg, str(d.get("id", "")), d.get("accion"), d.get("opcion"), d.get("hasta"))
        # --- mi día (fase 4): reúne todas las funciones
        if ruta == "/api/hoy":
            return md.hoy(cfg, ST.escaner, ST.indice())
        if ruta == "/api/cierre":                    # ¿toca el cierre del día (17:30)? la app recuerda si ya salió
            return md.cierre(cfg, ST.escaner)
        if ruta == "/api/cierre/posponer":
            return md.posponer_notas_de_hoy(cfg)
        if ruta == "/api/hoy/aviso":                 # ¿toca el saludo matutino del notch? (la app recuerda si ya salió)
            return md.aviso(cfg, ST.escaner)
        # --- esperando respuesta de otros (fase 4)
        if ruta == "/api/esperando":
            lista = es.listar(cfg, incluir_resueltos=bool(d.get("todos")))
            return {"esperando": lista, "resumen": es.resumen(cfg),
                    "texto": es.texto_para_claude([x for x in lista if x["estado"] == "pendiente"])}
        if ruta == "/api/esperando/resumen":
            return es.resumen(cfg)
        if ruta == "/api/esperando/textos":         # lo manda la app: texto de unos pocos enviados
            return es.recibir_textos(cfg, d.get("textos"))
        if ruta == "/api/esperando/marcar":
            return es.marcar(cfg, str(d.get("id", "")), d.get("accion"), d.get("opcion"), d.get("hasta"))
        if ruta == "/api/posponer/opciones":       # fechas de «Posponer» (con el límite del plazo, si lo hay)
            import datetime as _dt
            hoy, limite = _dt.date.today(), None
            if d.get("vence"):
                try:
                    limite, motivo = pp.limite_plazo(_dt.date.fromisoformat(str(d["vence"])[:10]), hoy)
                except ValueError:
                    return {"error": "fecha no válida"}
                if limite is None:
                    return {"error": motivo}
            return {"opciones": pp.opciones(hoy, limite), "min": (hoy + _dt.timedelta(days=1)).isoformat(),
                    "limite": limite.isoformat() if limite else ""}
        # --- notas (fase 5): apuntes que se convierten en recordatorios, tareas, reuniones o correos
        if ruta == "/api/notas":
            lista = nt.listar(cfg, incluir_cerradas=bool(d.get("todas")))
            return {"notas": lista, "resumen": nt.resumen(cfg), "texto": nt.texto_para_claude(
                [x for x in lista if x["estado"] == "abierta"]),
                    "contactos": [{"correo": k, "nombre": v} for k, v in sorted(nt.contactos(cfg).items(),
                                                                                key=lambda kv: oc.norm(kv[1]))][:400]}
        if ruta == "/api/ui":                      # preferencias de la ventana: menú lateral contraído y tamaño del texto
            e = pz._leer(_ruta_ui(cfg), {})
            return {"panel_contraido": bool(e.get("panel_contraido")), "zoom": e.get("zoom", 1.0), "tema": e.get("tema"),
                    "personaje": _personaje_visual(cfg)}
        if ruta == "/api/ui/guardar":
            e = pz._leer(_ruta_ui(cfg), {})
            if "panel_contraido" in d:
                e["panel_contraido"] = bool(d.get("panel_contraido"))
            if "zoom" in d:
                try:
                    e["zoom"] = min(1.3, max(0.9, round(float(d.get("zoom")), 2)))
                except (TypeError, ValueError):
                    return {"error": "tamaño no válido"}
            if "tema" in d:
                if d.get("tema") not in ("claro", "oscuro", None):
                    return {"error": "tema no válido"}
                e["tema"] = d.get("tema")
            if "personaje" in d:                   # «Personalizar a Ranvi»: qué cara usan la ventana y el notch
                if d.get("personaje") not in PERSONAJES_VISUALES:
                    return {"error": "personaje no válido"}
                e["personaje"] = d.get("personaje")
            pz._escribir(_ruta_ui(cfg), e)
            return {"ok": True, "panel_contraido": bool(e.get("panel_contraido")), "zoom": e.get("zoom", 1.0), "tema": e.get("tema"),
                    "personaje": _personaje_visual(cfg)}
        if ruta == "/api/notas/resumen":
            return nt.resumen(cfg)
        if ruta == "/api/notas/crear":
            return nt.crear(cfg, str(d.get("texto", "")))
        if ruta == "/api/notas/aceptar":
            return nt.aceptar(cfg, str(d.get("id", "")))
        if ruta == "/api/notas/editar":
            return nt.editar(cfg, str(d.get("id", "")), d.get("texto"))
        if ruta == "/api/notas/eliminar":
            return nt.eliminar(cfg, str(d.get("id", "")))
        if ruta == "/api/notas/convertir":
            campos = d.get("campos") if isinstance(d.get("campos"), dict) else {}
            return nt.convertir(cfg, str(d.get("id", "")), str(d.get("tipo", "")), campos)
        if ruta == "/api/notas/marcar":
            return nt.marcar(cfg, str(d.get("id", "")), d.get("accion"), d.get("opcion"), d.get("hasta"))
        if ruta == "/api/notas/llevar":              # borrador en Mail o evento en Calendario (lo guarda o envía el usuario)
            return nt.llevar(cfg, str(d.get("id", "")), str(d.get("a", "")))
        # --- limpieza de Documentos (fase 4)
        if ruta == "/api/limpieza":
            r = lim.resultado(cfg, ST.limpieza)
            if d.get("carpetas"):                     # para el desplegable de destinos (una vez por sesión)
                r["carpetas"] = ST.indice().carpetas
            return r
        if ruta == "/api/limpieza/resumen":
            return lim.resumen(cfg, ST.limpieza)
        if ruta == "/api/limpieza/analizar":
            return {"ok": True, "iniciado": ST.limpieza.iniciar()}
        if ruta == "/api/limpieza/aplicar":
            cambios = [{k: str(v) for k, v in it.items()} for it in d.get("items", []) if isinstance(it, dict)]
            if len(cambios) > 3000:
                return {"error": "demasiados elementos en una sola tanda"}
            r = lim.aplicar(cfg, cambios)
            ST.olvidar_indice()
            return r
        if ruta == "/api/limpieza/ignorar":
            return lim.ignorar(cfg, str(d.get("grupo", "")), bool(d.get("quitar")))
        if ruta == "/api/limpieza/aviso":            # aviso mensual del notch (más de X GB que se pueden liberar)
            return lim.aviso_mensual(cfg, marcar=bool(d.get("marcar")))
        # --- soltar en Ranvi
        if ruta == "/api/soltar/proponer":
            rutas = [r for r in d.get("rutas", []) if isinstance(r, str)]
            ST.soltados = oc.proponer_rutas(cfg, rutas, ST.indice())
            return {"propuestas": ST.soltados, "carpetas": ST.indice().carpetas}
        if ruta == "/api/soltar/pendientes":
            return {"propuestas": [p for p in ST.soltados if not p.get("error") and os.path.exists(p["ruta"])],
                    "carpetas": ST.indice().carpetas}
        if ruta == "/api/soltar/guardar":
            items = [it for it in d.get("items", []) if isinstance(it, dict)]
            r = oc.aplicar_rutas(cfg, [{k: str(v) for k, v in it.items()} for it in items[:50]])
            movidas = {it.get("ruta") for x, it in zip(r["resultados"], items) if x["estado"] == "movido"}
            ST.soltados = [p for p in ST.soltados if p.get("ruta") not in movidas]
            ST.olvidar_indice()
            return r
        if ruta == "/api/mostrar":
            rel = d.get("ruta", "")
            ab = os.path.realpath(os.path.join(cfg.doc, rel))
            if not (ab == cfg.doc or ab.startswith(cfg.doc + os.sep)) or not os.path.exists(ab):
                return {"error": "esa ruta no está dentro de Documentos"}
            pl.revelar(ab)
            return {"ok": True}
        return {"error": "operación desconocida"}


def _ruta_ui(cfg):
    return os.path.join(os.path.dirname(cfg.ruta_estado), "ui.json")


PERSONAJES_VISUALES = ("clasico", "lab")      # «Ranvi» (el de siempre) y «Ranvi Lab»


def _personaje_visual(cfg):
    v = pz._leer(_ruta_ui(cfg), {}).get("personaje")
    return v if v in PERSONAJES_VISUALES else "clasico"


def vigilar_padre():
    """Si la app se cierra (stdin se cierra), el servidor termina solo."""
    try:
        sys.stdin.read()
    finally:
        os._exit(0)


def main():
    global ST
    ST = Estado()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
    ST.puerto = srv.server_address[1]
    sys.stdout.write("TOKEN=%s\n" % ST.token)
    sys.stdout.write("TOKEN_APP=%s\n" % ST.token_app)     # solo lo lee la app que me lanzó (por la tubería), nunca va a la red
    sys.stdout.write("URL=http://127.0.0.1:%d/\n" % ST.puerto)
    sys.stdout.flush()
    if entorno("VIGILAR") == "1":
        threading.Thread(target=vigilar_padre, daemon=True).start()

    def revisar_plazos():        # al arrancar y cada 30 minutos
        while True:
            ST.escaner.iniciar()
            time.sleep(1800)
    threading.Thread(target=revisar_plazos, daemon=True).start()

    def limpieza_semanal():      # una vez por semana, con cargador y el Mac en reposo (se comprueba cada 30 min)
        time.sleep(600)
        while True:
            try:
                if not ST.limpieza.en_curso and lim.toca_semanal(ST.cfg):
                    ST.limpieza.iniciar()
            except Exception:    # noqa: BLE001
                pass
            time.sleep(1800)
    threading.Thread(target=limpieza_semanal, daemon=True).start()
    def copias_de_datos():       # una vez al día (se comprueba cada hora): los JSON de la carpeta de datos, 7 días
        time.sleep(120)
        while True:
            try:
                al.copia_diaria(ST.dir_datos, os.path.join(ST.dir_datos, "copias"))
            except Exception as e:   # noqa: BLE001
                al.registrar("Copia diaria: %r" % e, "ERROR")
            time.sleep(3600)
    threading.Thread(target=copias_de_datos, daemon=True).start()
    at.iniciar_consulta_periodica(lambda: ST.cfg)          # Agentica: cada 5 minutos, si está conectado
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
