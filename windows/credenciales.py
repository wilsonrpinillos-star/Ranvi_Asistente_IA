# -*- coding: utf-8 -*-
"""Administrador de credenciales de Windows para la clave de Agentica (equivale al Llavero del Mac).
Solo ctypes (sin dependencias). La clave se guarda como credencial genérica del usuario y del equipo: no viaja a otros equipos
ni se escribe en archivos; el motor la recibe solo en memoria."""
import ctypes
import sys
from ctypes import wintypes

OBJETIVO = "Ranvi_Asistente_IA · Agentica"
CRED_TYPE_GENERIC = 1
CRED_PERSIST_LOCAL_MACHINE = 2


class _FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]


class _CREDENCIAL(ctypes.Structure):
    _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR),
                ("Comment", wintypes.LPWSTR), ("LastWritten", _FILETIME), ("CredentialBlobSize", wintypes.DWORD),
                ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)), ("Persist", wintypes.DWORD),
                ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p), ("TargetAlias", wintypes.LPWSTR),
                ("UserName", wintypes.LPWSTR)]


def _adv():
    if not sys.platform.startswith("win"):
        raise OSError("Solo en Windows")
    return ctypes.windll.advapi32


def guardar(origen: str, clave: str) -> bool:
    """Guarda (o reemplaza) la clave. El nombre de usuario de la credencial es la dirección de Agentica."""
    try:
        datos = clave.encode("utf-16-le")
        buf = (ctypes.c_ubyte * len(datos)).from_buffer_copy(datos)
        c = _CREDENCIAL()
        c.Type = CRED_TYPE_GENERIC
        c.TargetName = OBJETIVO
        c.CredentialBlobSize = len(datos)
        c.CredentialBlob = ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte))
        c.Persist = CRED_PERSIST_LOCAL_MACHINE
        c.UserName = origen
        return bool(_adv().CredWriteW(ctypes.byref(c), 0))
    except OSError:
        return False


def leer():
    """(origen, clave) o None si no hay conexión."""
    try:
        p = ctypes.POINTER(_CREDENCIAL)()
        if not _adv().CredReadW(OBJETIVO, CRED_TYPE_GENERIC, 0, ctypes.byref(p)):
            return None
        try:
            c = p.contents
            clave = bytes(bytearray(c.CredentialBlob[i] for i in range(c.CredentialBlobSize))).decode("utf-16-le")
            return (c.UserName or "", clave)
        finally:
            _adv().CredFree(p)
    except OSError:
        return None


def borrar() -> bool:
    try:
        _adv().CredDeleteW(OBJETIVO, CRED_TYPE_GENERIC, 0)       # si no existía, también está bien
        return True
    except OSError:
        return False
