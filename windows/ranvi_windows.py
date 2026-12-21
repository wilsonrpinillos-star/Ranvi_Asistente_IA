# -*- coding: utf-8 -*-
"""Ranvi para Windows: ventana principal, isla flotante arriba al centro, icono en la bandeja, avisos de Windows,
Outlook (correo y calendario) y el Administrador de credenciales. Hace en Windows lo que la app nativa hace en el Mac;
la lógica (plazos, correos, reglas, ajustes) es el mismo motor Python.

ESTADO: beta sin validar. Se escribió y se probó la parte que no depende de Windows (formatos, acciones, protocolo con el motor) en macOS;
la ventana, la bandeja, Outlook por COM y las credenciales necesitan una prueba real en Windows 10/11.

Uso (desde el código fuente):  py -m pip install -r windows/requirements.txt  y luego  py windows/ranvi_windows.py
Modos internos: --motor (arranca solo el motor) y --extraer archivo.pdf (texto de un PDF)."""
import json
import os
import queue
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
CONGELADO = bool(getattr(sys, "frozen", False))
RAIZ = getattr(sys, "_MEIPASS", None) or os.path.dirname(AQUI)
MOTOR = os.path.join(RAIZ, "engine")
sys.path.insert(0, MOTOR)
sys.path.insert(0, AQUI)

NOMBRE = "Ranvi_Asistente_IA"
CLAVE_INICIO = r"Software\Microsoft\Windows\CurrentVersion\Run"

# ------------------------------------------------------------------------------------------------ modos internos
if "--extraer" in sys.argv:
    import extraer_texto
    sys.exit(extraer_texto.main([sys.argv[0]] + sys.argv[sys.argv.index("--extraer") + 1:]))
if "--motor" in sys.argv:
    import servidor
    servidor.main()
    sys.exit(0)

import plataforma as pl  # noqa: E402
import credenciales  # noqa: E402
import outlook as ol  # noqa: E402


def datos() -> str:
    d = pl.dir_datos()
    os.makedirs(d, exist_ok=True)
    return d


def registrar(texto: str) -> None:
    try:
        with open(os.path.join(datos(), "ranvi_windows.log"), "a", encoding="utf8") as fh:
            fh.write("%s %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S"), texto))
    except OSError:
        pass


# ------------------------------------------------------------------------------------------------ el motor
class Motor:
    """Arranca el motor como proceso hijo y habla con él por HTTP local con los dos tokens (ventana y app)."""

    def __init__(self):
        self.proc = None
        self.url = ""
        self.token = ""
        self.token_app = ""

    def extractor(self) -> str:
        """Pequeño .cmd que el motor llama como «extractor» (recibe la ruta del PDF y devuelve su texto)."""
        ruta = os.path.join(datos(), "extraer_texto.cmd")
        orden = ('@"%s" --extraer %%*' % sys.executable) if CONGELADO else ('@"%s" "%s" %%*' % (sys.executable, os.path.join(AQUI, "extraer_texto.py")))
        try:
            with open(ruta, "w", encoding="utf8") as fh:
                fh.write(orden + "\r\n")
        except OSError:
            return ""
        return ruta

    def arrancar(self) -> bool:
        env = dict(os.environ, RANVI_VIGILAR="1", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", RANVI_BUILD=os.environ.get("RANVI_BUILD", "windows"))
        ext = self.extractor()
        if ext:
            env["RANVI_EXTRACTOR"] = ext
        orden = [sys.executable, "--motor"] if CONGELADO else [sys.executable, "-B", os.path.join(AQUI, "ranvi_windows.py"), "--motor"]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self.proc = subprocess.Popen(orden, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                                     creationflags=flags, text=True, encoding="utf8", errors="replace")
        limite = time.time() + 40
        while time.time() < limite:
            linea = self.proc.stdout.readline()
            if not linea:
                break
            linea = linea.strip()
            if linea.startswith("TOKEN="):
                self.token = linea[6:]
            elif linea.startswith("TOKEN_APP="):
                self.token_app = linea[10:]
            elif linea.startswith("URL="):
                self.url = linea[4:]
            if self.url and self.token and self.token_app:
                threading.Thread(target=self._drenar, daemon=True).start()       # que la tubería nunca se llene
                return True
        registrar("El motor no arrancó")
        return False

    def _drenar(self):
        try:
            for linea in self.proc.stdout:
                registrar("motor: " + linea.rstrip()[:300])
        except (OSError, ValueError):
            pass

    def llamar(self, ruta: str, cuerpo=None, tiempo=20):
        """(dict | None, error | None). Con cuerpo es POST. Nunca lanza."""
        try:
            datos_ = None if cuerpo is None else json.dumps(cuerpo).encode("utf8")
            req = urllib.request.Request(self.url.rstrip("/") + ruta, data=datos_,
                                         headers={"X-Token": self.token, "X-Token-App": self.token_app, "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=tiempo) as r:
                return json.loads(r.read().decode("utf8") or "{}"), None
        except urllib.error.HTTPError as e:
            try:
                return None, json.loads(e.read().decode("utf8")).get("error", "error %d" % e.code)
            except (ValueError, OSError):
                return None, "error %d" % e.code
        except (urllib.error.URLError, OSError, ValueError) as e:
            return None, str(e)

    def cerrar(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.stdin.close()          # el motor se cierra solo cuando se cierra su entrada
                self.proc.wait(timeout=3)
            except (OSError, subprocess.TimeoutExpired):
                self.proc.terminate()


# ------------------------------------------------------------------------------------------------ utilidades de Windows
def copiar_al_portapapeles(texto: str) -> bool:
    import ctypes
    from ctypes import wintypes
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    k.GlobalAlloc.restype = wintypes.HGLOBAL
    k.GlobalLock.restype = ctypes.c_void_p
    u.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    datos_ = (texto + "\0").encode("utf-16-le")
    if not u.OpenClipboard(None):
        return False
    try:
        u.EmptyClipboard()
        h = k.GlobalAlloc(0x0002, len(datos_))            # GMEM_MOVEABLE
        p = k.GlobalLock(h)
        ctypes.memmove(p, datos_, len(datos_))
        k.GlobalUnlock(h)
        return bool(u.SetClipboardData(13, h))             # CF_UNICODETEXT
    finally:
        u.CloseClipboard()


def llevar_a_claude(texto: str, archivo: str = None) -> None:
    """Copia el texto, abre Claude (app de escritorio si está; si no, la web) y, si hay archivo, lo muestra para arrastrarlo."""
    import webbrowser
    copiar_al_portapapeles(texto)
    q = urllib.parse.quote(texto, safe="")
    if archivo and os.path.exists(archivo):
        pl.revelar(archivo)
    # ShellExecute no admite direcciones muy largas: con textos largos se abre Claude vacío y el texto queda copiado para pegarlo
    corto = len(q) <= 1800
    try:
        os.startfile("claude://claude.ai/new" + ("?q=" + q if corto else ""))
        return
    except OSError:
        pass
    webbrowser.open("https://claude.ai/new" + ("?q=" + q if corto else ""))


def inicio_sesion_activo() -> bool:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLAVE_INICIO) as k:
            winreg.QueryValueEx(k, NOMBRE)
            return True
    except OSError:
        return False


def alternar_inicio_sesion() -> bool:
    import winreg
    activo = inicio_sesion_activo()
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLAVE_INICIO, 0, winreg.KEY_SET_VALUE) as k:
        if activo:
            winreg.DeleteValue(k, NOMBRE)
        else:
            cmd = '"%s"' % sys.executable if CONGELADO else '"%s" "%s"' % (sys.executable.replace("python.exe", "pythonw.exe"), os.path.join(AQUI, "ranvi_windows.py"))
            winreg.SetValueEx(k, NOMBRE, 0, winreg.REG_SZ, cmd)
    return not activo


def confirmar(titulo: str, texto: str) -> bool:
    import ctypes
    return ctypes.windll.user32.MessageBoxW(None, texto, titulo, 0x00000001 | 0x00000020) == 1      # OK/Cancelar + signo de pregunta


# ------------------------------------------------------------------------------------------------ la aplicación
class App:
    def __init__(self):
        self.motor = Motor()
        self.ventana = None
        self.isla = None
        self.bandeja = None
        self.cola_outlook = queue.Queue()
        self.despertar = threading.Event()
        self.pedir_calendario = threading.Event()
        self.pedir_correo = threading.Event()
        self.outlook_listo = False
        self.salir = threading.Event()
        self.isla_visible = True
        self.ancho_isla = 260

    # -- ventana principal
    def js(self, codigo: str):
        if self.ventana:
            try:
                self.ventana.evaluate_js(codigo)
            except Exception:       # noqa: BLE001 — la página puede estar recargándose
                pass

    def abrir_funcion(self, nombre: str):
        nombre = "".join(c for c in nombre if c.isalpha())
        self.mostrar_ventana()
        self.js("abrirFuncion('%s')" % nombre)

    def mostrar_ventana(self):
        if self.ventana:
            try:
                self.ventana.show()
                self.ventana.restore()
            except Exception:       # noqa: BLE001
                pass

    # -- isla flotante
    def tamano_isla(self, ancho: int, alto: int):
        if not self.isla:
            return
        try:
            import webview
            pantalla = webview.screens[0].width if webview.screens else 1920
            ancho, alto = max(120, min(int(ancho), 700)) + 2, max(24, min(int(alto), 900))
            self.isla.resize(ancho, alto)
            self.isla.move(max(0, (pantalla - ancho) // 2), 0)
            self.ancho_isla = ancho
        except Exception as e:      # noqa: BLE001
            registrar("tamano isla: %r" % e)

    def alternar_isla(self):
        if not self.isla:
            return
        self.isla_visible = not self.isla_visible
        (self.isla.show if self.isla_visible else self.isla.hide)()

    # -- avisos de Windows (cuando la isla está oculta o el aviso es importante)
    def aviso(self, titulo: str, detalle: str = ""):
        try:
            if self.bandeja and titulo:
                self.bandeja.notify(detalle or " ", titulo)
        except Exception:           # noqa: BLE001
            pass

    # -- mensajes de la página (equivalen a los de WebKit en el Mac)
    def mensaje(self, d: dict):
        if not isinstance(d, dict):
            return
        a = d.get("accion")
        try:
            if a == "claude":
                archivo = None
                docs = pl.carpeta_documentos()
                if d.get("archivo"):
                    ruta = os.path.realpath(d["archivo"] if os.path.isabs(d["archivo"]) else os.path.join(docs, d["archivo"]))
                    if ruta.startswith(os.path.realpath(docs) + os.sep):
                        archivo = ruta
                llevar_a_claude(str(d.get("texto", ""))[:10000], archivo)
            elif a == "correo":
                self.cola_outlook.put(lambda o: o.abrir_correo(str(d.get("id", ""))))
            elif a == "claudeCorreo":
                self._claude_correo(d)
            elif a == "salud":
                self.enviar_salud()
            elif a == "plazoCalendario":
                self.cola_outlook.put(lambda o: self._plazo_calendario(o, d))
            elif a == "permiso":
                if d.get("cual") == "inicio":
                    alternar_inicio_sesion()
                self.enviar_salud()
            elif a == "calendario":
                self.cola_outlook.put(lambda o: o.abrir_calendario())
            elif a == "actualizarFuentes":
                self.pedir_calendario.set()
                self.despertar.set()
            elif a == "revisarCorreo":
                self.pedir_correo.set()
                self.despertar.set()
            elif a == "leerCorreos":
                lista = [m for m in (d.get("mensajes") or []) if isinstance(m, dict)]
                self.cola_outlook.put(lambda o: o.marcar_leidos(lista))
            elif a == "agenticaConectar":
                threading.Thread(target=self.conectar_agentica, args=(str(d.get("texto", ""))[:600],), daemon=True).start()
            elif a == "agenticaDesconectar":
                threading.Thread(target=self.desconectar_agentica, daemon=True).start()
        except Exception as e:      # noqa: BLE001
            registrar("mensaje %s: %r" % (a, e))

    def _claude_correo(self, d):
        peticion = str(d.get("texto", ""))[:6000]
        ident = str(d.get("id", ""))

        def leer(o):
            t = o.leer_textos([ident]).get(ident, "")
            llevar_a_claude((peticion + "\n\n" if peticion else "") + ("Texto del correo:\n" + t if t else "(No pude leer el texto del correo.)"))
        self.cola_outlook.put(leer)

    def _plazo_calendario(self, o, d):
        ok, msg = o.crear_evento_plazo(str(d.get("titulo", "")), str(d.get("fecha", "")), str(d.get("detalle", "")))
        r = {"id": str(d.get("id", ""))[:40], "ok": ok, "mensaje": msg}
        self.js("if(typeof plazoEnCalendario==='function'){plazoEnCalendario(%s)}" % json.dumps(r, ensure_ascii=False))

    def enviar_salud(self):
        casa = os.path.expanduser("~")

        def puede(r):
            try:
                os.listdir(os.path.join(casa, r))
                return True
            except OSError:
                return False
        d = {"calendario": "autorizado" if self.outlook_listo else "sin_decidir", "documentos": puede("Documents"),
             "descargas": puede("Downloads"), "escritorio": puede("Desktop"), "mail_abierto": self.outlook_listo,
             "inicio_sesion": inicio_sesion_activo(), "no_molestar": False}
        self.js("if(typeof saludNativa==='function'){saludNativa(%s)}" % json.dumps(d))

    # -- Agentica (equipo): la clave vive en el Administrador de credenciales; el motor la recibe solo en memoria
    def pasar_clave_agentica(self):
        k = credenciales.leer()
        if k:
            self.motor.llamar("/api/agentica/clave", {"origen": k[0], "clave": k[1], "consultar": True}, 90)

    def _resultado_agentica(self, d):
        self.js("if(typeof agenticaResultado==='function'){agenticaResultado(%s)}" % json.dumps(d, ensure_ascii=False))

    def conectar_agentica(self, texto):
        import socket
        r, e = self.motor.llamar("/api/agentica/conectar", {"texto": texto, "equipo": socket.gethostname()}, 90)
        if e or not r or not r.get("clave"):
            return self._resultado_agentica({"ok": False, "error": e or "No se pudo conectar."})
        if not credenciales.guardar(r["origen"], r["clave"]):
            self.motor.llamar("/api/agentica/desconectar", {})
            return self._resultado_agentica({"ok": False, "error": "No pude guardar la clave en el Administrador de credenciales."})
        self._resultado_agentica({"ok": True, "cuenta": r.get("cuenta", ""), "organizacion": r.get("organizacion", {})})

    def desconectar_agentica(self):
        if not confirmar("¿Desconectar Ranvi de Agentica?", "Ranvi dejará de ver las tareas del equipo. La clave se anula en Agentica y se borra de este equipo."):
            return
        r, _ = self.motor.llamar("/api/agentica/desconectar", {}, 30)
        credenciales.borrar()
        self._resultado_agentica({"ok": True, "desconectado": True, "anulada": bool((r or {}).get("anulada"))})

    # -- Outlook: un solo hilo (COM lo exige). Lee a ritmos distintos y atiende las órdenes de la ventana.
    def hilo_outlook(self):
        import datetime as dt
        o = ol.Outlook()
        if not o.iniciar():
            registrar("Outlook no disponible (¿está instalado el Outlook clásico y pywin32?)")
            return
        self.outlook_listo = True
        caches = {}
        ultimo = {"bandeja": 0.0, "calendario": 0.0, "correo": 0.0}
        while not self.salir.is_set():
            ahora = time.time()
            try:
                while True:                                                   # órdenes de la ventana
                    self.cola_outlook.get_nowait()(o)
            except queue.Empty:
                pass
            except Exception as e:      # noqa: BLE001
                registrar("orden de Outlook: %r" % e)
            try:
                if self.pedir_correo.is_set() or ahora - ultimo["bandeja"] > 300:
                    self.pedir_correo.clear()
                    ultimo["bandeja"] = ahora
                    self._leer_correo(o, dt, caches, completo=(ahora - ultimo["correo"] > 3600))
                    if ahora - ultimo["correo"] > 3600:
                        ultimo["correo"] = ahora
                if self.pedir_calendario.is_set() or ahora - ultimo["calendario"] > 900:
                    self.pedir_calendario.clear()
                    ultimo["calendario"] = ahora
                    hoy = dt.datetime.combine(dt.date.today(), dt.time())
                    ev = o.leer_calendario(hoy - dt.timedelta(days=7), hoy + dt.timedelta(days=90))
                    self.motor.llamar("/api/plazos/fuentes", {"tipo": "calendario", "items": ev}, 60)
                    registrar("calendario eventos=%d" % len(ev))
            except Exception as e:      # noqa: BLE001
                registrar("lectura de Outlook: %r" % e)
            self.despertar.wait(2)
            self.despertar.clear()

    def _leer_correo(self, o, dt, caches, completo):
        aj, _ = self.motor.llamar("/api/vigilancia")
        dias = int(((aj or {}).get("ajustes_app") or {}).get("correo_ventana_dias", 3))
        desde = dt.datetime.combine(dt.date.today() - dt.timedelta(days=max(0, dias)), dt.time()).astimezone()
        bandeja, enviados, direcciones = o.leer_bandeja(desde)
        r, e = self.motor.llamar("/api/correos/bandeja", {"bandeja": bandeja, "enviados": enviados, "direcciones": direcciones,
                                                          "desde": desde.isoformat(timespec="seconds")}, 60)
        registrar("bandeja recibidos=%d enviados=%d error=%s" % (len(bandeja), len(enviados), e))
        pedidos = (r or {}).get("leer_enviados") or []
        if pedidos:
            textos = o.leer_textos([str(p.get("id", "")) for p in pedidos])
            if textos:
                self.motor.llamar("/api/esperando/textos", {"textos": textos}, 60)
        if completo:                                                          # el texto de los recientes, para encontrar plazos
            self.motor.llamar("/api/plazos/fuentes", {"tipo": "correo", "items": o.correos_con_texto(bandeja, 150, caches.setdefault("texto", {}))}, 60)


# ------------------------------------------------------------------------------------------------ puentes JS (uno por ventana)
class PuenteVentana:
    def __init__(self, app):
        self._app = app

    def mensaje(self, d):
        self._app.mensaje(d)


class PuenteIsla:
    def __init__(self, app):
        self._app = app

    def tamano(self, ancho, alto):
        self._app.tamano_isla(ancho, alto)

    def abrir_funcion(self, nombre):
        self._app.abrir_funcion(str(nombre))

    def avisar(self, titulo, detalle):
        if not self._app.isla_visible:
            self._app.aviso(str(titulo), str(detalle))

    def enfocar(self):
        pass


def imagen_icono():
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((4, 4, 60, 60), fill=(20, 20, 24, 255))
    d.ellipse((14, 14, 50, 50), fill=(255, 255, 255, 255))
    d.rounded_rectangle((24, 26, 28, 36), 2, fill=(0, 0, 0, 255))
    d.rounded_rectangle((36, 26, 40, 36), 2, fill=(0, 0, 0, 255))
    return im


def crear_bandeja(app):
    import pystray
    menu = pystray.Menu(
        pystray.MenuItem("Abrir Ranvi", lambda: app.mostrar_ventana(), default=True),
        pystray.MenuItem("Mostrar u ocultar la isla", lambda: app.alternar_isla()),
        pystray.MenuItem("Revisar el correo ahora", lambda: (app.pedir_correo.set(), app.despertar.set())),
        pystray.MenuItem("Abrir al iniciar sesión", lambda: alternar_inicio_sesion(), checked=lambda _: inicio_sesion_activo()),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Salir", lambda: salir(app)),
    )
    icono = pystray.Icon(NOMBRE, imagen_icono(), "Ranvi", menu)
    icono.run_detached()
    return icono


def salir(app):
    app.salir.set()
    try:
        if app.bandeja:
            app.bandeja.stop()
    except Exception:       # noqa: BLE001
        pass
    app.motor.cerrar()
    try:
        import webview
        for w in list(webview.windows):
            w.destroy()
    except Exception:       # noqa: BLE001
        pass


def main():
    if not sys.platform.startswith("win"):
        sys.stderr.write("Este programa es para Windows. En Mac usa la app nativa (construir_app.sh).\n")
        return 2
    try:
        import webview
    except ImportError:
        sys.stderr.write("Falta pywebview. Instala las dependencias: py -m pip install -r windows/requirements.txt\n")
        return 2
    app = App()
    if not app.motor.arrancar():
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, "No pude arrancar el motor de Ranvi. Mira ranvi_windows.log en la carpeta de datos.", "Ranvi", 0x10)
        return 1
    registrar("Motor listo en " + app.motor.url)
    app.ventana = webview.create_window("Ranvi_Asistente_IA", app.motor.url, js_api=PuenteVentana(app), width=1180, height=820, min_size=(720, 520))
    app.isla = webview.create_window("Ranvi · isla", app.motor.url.rstrip("/") + "/isla", js_api=PuenteIsla(app), width=262, height=36,
                                     x=0, y=0, frameless=True, on_top=True, transparent=True, resizable=False, focus=False,
                                     easy_drag=False, shadow=False)
    def al_cerrar():                      # cerrar la ventana principal no cierra Ranvi: queda la isla y la bandeja («Salir» cierra todo)
        if app.salir.is_set():
            return True
        app.ventana.hide()
        return False
    app.ventana.events.closing += al_cerrar
    app.bandeja = crear_bandeja(app)
    threading.Thread(target=app.hilo_outlook, daemon=True).start()
    threading.Thread(target=app.pasar_clave_agentica, daemon=True).start()
    webview.start(private_mode=False, storage_path=os.path.join(datos(), "webview"))
    salir(app)
    return 0


if __name__ == "__main__":
    sys.exit(main())
