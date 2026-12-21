# -*- coding: utf-8 -*-
"""Lo que cambia de un sistema a otro (macOS, Windows, Linux): dónde viven los datos, cómo se abre o se muestra un
archivo, el índice de búsqueda, la energía y la inactividad. El resto del motor no pregunta en qué sistema está: llama aquí.
Solo biblioteca estándar. En macOS todo se comporta como antes."""
import ctypes
import os
import subprocess
import sys

NOMBRE_APP = "Ranvi_Asistente_IA"
# Nombre interno histórico de la carpeta de datos en macOS: quien ya tenía la app instalada la conserva sin migrar nada.
NOMBRE_DATOS_HISTORICO = "OrganizadorDocumentos"


def es_mac() -> bool:
    return sys.platform == "darwin"


def es_windows() -> bool:
    return sys.platform.startswith("win")


def sistema() -> str:
    return "mac" if es_mac() else "windows" if es_windows() else "linux"


# ----------------------------------------------------------------------------- dónde viven los datos
def dir_datos() -> str:
    """Carpeta de datos del usuario (configuración, notas, copias, registro). RANVI_DATOS la fija a mano."""
    fija = os.environ.get("RANVI_DATOS")
    if fija:
        return os.path.abspath(os.path.expanduser(fija))
    if es_mac():
        base = os.path.expanduser("~/Library/Application Support")
        historica = os.path.join(base, NOMBRE_DATOS_HISTORICO)
        return historica if os.path.isdir(historica) else os.path.join(base, NOMBRE_APP)
    if es_windows():
        return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~\\AppData\\Roaming"), NOMBRE_APP)
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), NOMBRE_APP)


def carpeta_documentos() -> str:
    """Carpeta «Documentos» del usuario (en Windows puede estar redirigida a OneDrive)."""
    if es_windows():
        try:
            buf = ctypes.create_unicode_buffer(260)
            # CSIDL_PERSONAL = 5: Mis documentos, con la redirección a OneDrive si existe
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
                return buf.value
        except (OSError, AttributeError):
            pass
    return os.path.expanduser("~/Documents")


def logica(rel: str) -> str:
    """Ruta relativa en el formato interno de Ranvi (siempre con «/», también en Windows): las reglas, las zonas protegidas y el
    historial hablan así. Al tocar el disco se vuelve a usar la ruta normal del sistema (os.path.join entiende «/» en Windows)."""
    return rel.replace(os.sep, "/") if os.sep != "/" else rel


def carpeta_escritorio() -> str:
    """Escritorio del usuario (en Windows puede estar redirigido a OneDrive)."""
    if es_windows():
        try:
            buf = ctypes.create_unicode_buffer(260)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf) == 0 and buf.value:    # CSIDL_DESKTOPDIRECTORY
                return buf.value
        except (OSError, AttributeError):
            pass
    return os.path.join(os.path.expanduser("~"), "Desktop")


def carpeta_usuario(nombre: str) -> str:
    """«Downloads» o «Desktop» del usuario."""
    return os.path.join(os.path.expanduser("~"), nombre)


# ----------------------------------------------------------------------------- abrir y mostrar
def abrir(destino: str):
    """Abre un archivo o una dirección (mailto:, .ics) con la aplicación que el sistema tenga para eso."""
    try:
        if es_mac():
            subprocess.run(["open", destino], check=False)
        elif es_windows():
            os.startfile(destino)                                   # noqa: S606  (el destino lo valida quien llama)
        else:
            subprocess.run(["xdg-open", destino], check=False)
    except OSError:
        pass


def revelar(ruta: str):
    """Muestra el archivo en el explorador de archivos (Finder, Explorador de Windows) sin abrirlo."""
    try:
        if es_mac():
            subprocess.run(["open", "-R", ruta], check=False)
        elif es_windows():
            subprocess.run(["explorer", "/select,", os.path.normpath(ruta)], check=False)
        else:
            subprocess.run(["xdg-open", os.path.dirname(ruta) or "."], check=False)
    except OSError:
        pass


# Tipos que «Abrir» nunca ejecuta: se muestran en el explorador. Evita lanzar un programa que haya quedado dentro de
# Documentos por error o de mala fe.
NO_SE_ABRE = {".app", ".command", ".sh", ".zsh", ".bash", ".csh", ".tcsh", ".pkg", ".mpkg", ".dmg", ".scpt", ".scptd",
              ".applescript", ".workflow", ".action", ".terminal", ".tool", ".jar", ".exe", ".bat", ".cmd", ".msi",
              ".vbs", ".ps1", ".py", ".pl", ".rb", ".js", ".jse", ".wsf", ".pyc", ".dylib", ".plugin", ".kext",
              ".webloc", ".inetloc", ".fileloc", ".url", ".prefpane", ".saver", ".service", ".xpc", ".appex",
              ".com", ".scr", ".pif", ".reg", ".hta", ".lnk", ".msc", ".cpl", ".dll", ".sys", ".vbe", ".wsh", ".gadget",
              ".msp", ".mst", ".appx", ".msix", ".application", ".desktop", ".run", ".appimage"}

# Archivos del sistema que nunca cuentan como documentos
ARCHIVOS_DE_SISTEMA = {".DS_Store", ".localized", "Thumbs.db", "thumbs.db", "desktop.ini", "Desktop.ini"}


# ----------------------------------------------------------------------------- índice de búsqueda y último uso
def busca_con_indice_del_sistema() -> bool:
    """¿Hay un índice del sistema para buscar dentro de los documentos? (Spotlight en macOS.)"""
    return es_mac()


def buscar_en_indice(raiz: str, palabras, tiempo: int = 12):
    """Rutas de archivos de `raiz` cuyo contenido tiene todas las palabras, según el índice de Spotlight. [] si no hay índice."""
    if not es_mac():
        return []
    expr = " && ".join('kMDItemTextContent == "%s*"cd' % w for w in palabras)      # solo letras y números: sin comodines
    try:
        r = subprocess.run(["/usr/bin/mdfind", "-onlyin", raiz, expr], capture_output=True, timeout=tiempo)
    except (OSError, subprocess.SubprocessError):
        return []
    return [x.strip() for x in r.stdout.decode("utf8", "ignore").splitlines() if x.strip()]


def ultimo_uso_bruto(rutas):
    """Fecha de última apertura según Spotlight, en una sola llamada. Lista de textos alineada con `rutas`, o None si no se pudo.
    Solo macOS: en Windows la fecha de último acceso suele estar desactivada y daría datos falsos, así que no hay dato."""
    if not es_mac() or not rutas:
        return None
    try:
        r = subprocess.run(["mdls", "-raw", "-name", "kMDItemLastUsedDate", "-nullMarker", "-"] + list(rutas),
                           capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    vals = r.stdout.split("\x00")
    return vals if len(vals) >= len(rutas) else None


def convertir_a_texto(ruta: str, limite: int = 200000) -> str:
    """Texto de un .doc / .rtf (formatos que Python no lee solo). Solo macOS (textutil); en otros sistemas, vacío."""
    if not es_mac():
        return ""
    r = subprocess.run(["/usr/bin/textutil", "-convert", "txt", "-stdout", ruta], capture_output=True, timeout=20)
    return r.stdout.decode("utf8", "ignore")[:limite]


# ----------------------------------------------------------------------------- energía e inactividad
def con_cargador() -> bool:
    """¿El equipo está conectado a la corriente? (Un equipo de escritorio cuenta como conectado.)"""
    if es_mac():
        try:
            r = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return False
        return "AC Power" in r.stdout
    if es_windows():
        class _Energia(ctypes.Structure):
            _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte), ("BatteryLifePercent", ctypes.c_ubyte),
                        ("SystemStatusFlag", ctypes.c_ubyte), ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]
        try:
            e = _Energia()
            if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(e)):
                return False
            return e.ACLineStatus == 1 or e.BatteryFlag == 128         # conectado, o sin batería (escritorio)
        except (OSError, AttributeError):
            return False
    try:
        base = "/sys/class/power_supply"
        redes = [d for d in os.listdir(base) if d.startswith(("AC", "ADP"))]
        return any(open(os.path.join(base, d, "online")).read().strip() == "1" for d in redes) if redes else True
    except OSError:
        return True


def segundos_inactivo() -> float:
    """Segundos desde la última vez que se tocó el teclado o el ratón. 0 si no se puede saber."""
    if es_mac():
        import re
        try:
            r = subprocess.run(["ioreg", "-c", "IOHIDSystem", "-d", "4"], capture_output=True, text=True, timeout=10)
            m = re.search(r'"HIDIdleTime"\s*=\s*(\d+)', r.stdout)
            return int(m.group(1)) / 1e9 if m else 0.0
        except (OSError, subprocess.SubprocessError, ValueError):
            return 0.0
    if es_windows():
        class _UltimaEntrada(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
        try:
            u = _UltimaEntrada()
            u.cbSize = ctypes.sizeof(_UltimaEntrada)
            if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(u)):
                return 0.0
            return max(0.0, (ctypes.windll.kernel32.GetTickCount() - u.dwTime) / 1000.0)
        except (OSError, AttributeError):
            return 0.0
    return 0.0
