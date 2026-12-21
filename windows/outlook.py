# -*- coding: utf-8 -*-
"""Outlook clásico de Windows (COM) para Ranvi: lee correos y calendario y los entrega al motor con el MISMO formato que la app del Mac
(Mail y Calendario). Solo lee: no envía, no borra, no responde. Marcar como leído y crear el evento de un plazo son las únicas escrituras,
y solo cuando tú las pides. Requiere Outlook de escritorio (no el «nuevo Outlook») y `pywin32`.
Las funciones `fila_*` son puras para poder probarlas sin Outlook."""
import datetime as dt

ID_BANDEJA, ID_ENVIADOS, ID_CALENDARIO = 6, 5, 9          # olFolderInbox, olFolderSentMail, olFolderCalendar
MARCA_PROPIA = "[Ranvi]"
PR_ULTIMA_ACCION = "http://schemas.microsoft.com/mapi/proptag/0x10810003"   # 102/103 = respondió, 104 = reenvió


def _iso(t) -> str:
    """Fecha de COM (con o sin zona) → ISO con zona local."""
    try:
        t = t.astimezone()                                      # sin zona = hora local; con zona, se pasa a la local
    except (AttributeError, ValueError, OSError):
        try:
            t = dt.datetime(t.year, t.month, t.day, t.hour, t.minute, t.second).astimezone()
        except (AttributeError, ValueError, OSError):
            return ""
    return t.isoformat(timespec="seconds")


def _txt(v, n=500) -> str:
    return " ".join(str(v or "").split())[:n]


def fila_bandeja(item, cuenta: str, buzon="Inbox"):
    """Un correo recibido en el formato de /api/correos/bandeja (pos = «1»: en Outlook se localiza por EntryID)."""
    respondido = "false"
    try:
        if int(item.PropertyAccessor.GetProperty(PR_ULTIMA_ACCION)) in (102, 103):
            respondido = "true"
    except Exception:       # propiedad ausente: no se sabe → no respondido
        pass
    return {"id": _txt(item.EntryID), "cuenta": _txt(cuenta), "buzon": buzon, "pos": "1", "fecha": _iso(item.ReceivedTime),
            "asunto": _txt(item.Subject), "de": _txt(getattr(item, "SenderName", "") or getattr(item, "SenderEmailAddress", "")),
            "respondido": respondido, "leido": "false" if getattr(item, "UnRead", False) else "true", "para": _txt(getattr(item, "To", ""), 2000)}


def fila_enviado(item, cuenta: str, buzon="Sent"):
    return {"id": _txt(item.EntryID), "buzon": buzon, "pos": "1", "cuenta": _txt(cuenta), "fecha": _iso(getattr(item, "SentOn", None) or item.CreationTime),
            "asunto": _txt(item.Subject), "para": _txt(getattr(item, "To", ""), 2000)}


def fila_evento(item, calendario: str, cuenta: str):
    return {"id": _txt(item.EntryID), "titulo": _txt(item.Subject, 300), "calendario": _txt(calendario), "cuenta": _txt(cuenta),
            "inicio": _iso(item.Start), "fin": _iso(item.End), "lugar": _txt(getattr(item, "Location", ""), 300),
            "todo_el_dia": "1" if getattr(item, "AllDayEvent", False) else "", "notas": str(getattr(item, "Body", "") or "")[:3000]}


def fila_texto(item) -> str:
    return " ".join(str(getattr(item, "Body", "") or "").split())[:3000]


def _filtro(campo: str, desde: dt.datetime, hasta: dt.datetime = None) -> str:
    f = "%m/%d/%Y %I:%M %p"                                    # formato que entiende Restrict en cualquier idioma de Windows
    s = "[%s] >= '%s'" % (campo, desde.strftime(f))
    return s + (" AND [%s] <= '%s'" % (campo, hasta.strftime(f)) if hasta else "")


class Outlook:
    """Acceso a Outlook. Se crea y se usa SIEMPRE en el mismo hilo (COM lo exige): llama a `iniciar()` desde ese hilo."""

    def __init__(self):
        self.app = None
        self.ns = None

    def iniciar(self) -> bool:
        try:
            import pythoncom
            import win32com.client
            pythoncom.CoInitialize()
            self.app = win32com.client.Dispatch("Outlook.Application")
            self.ns = self.app.GetNamespace("MAPI")
            return True
        except Exception:
            self.app = self.ns = None
            return False

    @property
    def listo(self) -> bool:
        return self.ns is not None

    def _tiendas(self):
        for tienda in self.ns.Stores:
            try:
                yield tienda, tienda.DisplayName
            except Exception:
                continue

    def _carpeta(self, tienda, id_):
        try:
            return tienda.GetDefaultFolder(id_)
        except Exception:        # p. ej. un archivo .pst sin bandeja
            return None

    def _items(self, carpeta, campo, desde, hasta=None, tope=3000, recurrencias=False):
        it = carpeta.Items
        if recurrencias:
            it.IncludeRecurrences = True
        it.Sort("[%s]" % campo)
        try:
            it = it.Restrict(_filtro(campo, desde, hasta))
        except Exception:
            return
        n = 0
        for x in it:
            yield x
            n += 1
            if n >= tope:
                return

    def leer_bandeja(self, desde: dt.datetime):
        """(bandeja, enviados, direcciones) desde esa fecha, de todas las cuentas de Outlook."""
        bandeja, enviados, direcciones = [], [], []
        for tienda, cuenta in self._tiendas():
            dir_ = ""
            try:
                dir_ = tienda.GetDefaultFolder(ID_BANDEJA).Parent.Name
            except Exception:
                pass
            if "@" in dir_:
                direcciones.append(dir_.lower())
            entrada, salida = self._carpeta(tienda, ID_BANDEJA), self._carpeta(tienda, ID_ENVIADOS)
            if entrada is not None:
                for m in self._items(entrada, "ReceivedTime", desde):
                    try:
                        bandeja.append(fila_bandeja(m, cuenta))
                    except Exception:
                        continue
            if salida is not None:
                for m in self._items(salida, "SentOn", desde):
                    try:
                        enviados.append(fila_enviado(m, cuenta))
                    except Exception:
                        continue
        return bandeja, enviados, direcciones

    def leer_calendario(self, desde: dt.datetime, hasta: dt.datetime):
        eventos = []
        for tienda, cuenta in self._tiendas():
            cal = self._carpeta(tienda, ID_CALENDARIO)
            if cal is None:
                continue
            for e in self._items(cal, "Start", desde, hasta, tope=600, recurrencias=True):
                try:
                    if str(getattr(e, "Body", "") or "").startswith(MARCA_PROPIA):
                        continue                    # lo que Ranvi creó para un plazo no se vuelve a leer
                    eventos.append(fila_evento(e, cal.Name, cuenta))
                except Exception:
                    continue
        return eventos[:600]

    def leer_textos(self, ids):
        """{id: texto} para esos EntryID (enviados o recibidos)."""
        salida = {}
        for i in ids:
            try:
                salida[i] = fila_texto(self.ns.GetItemFromID(i))
            except Exception:
                continue
        return salida

    def correos_con_texto(self, bandeja, maximo=150, cache=None):
        """Para «Plazos»: id, asunto, de, cuenta, fecha y texto de los correos recientes (con caché para no releer)."""
        cache = cache if cache is not None else {}
        items = []
        for m in bandeja[:maximo]:
            t = cache.get(m["id"])
            if t is None:
                try:
                    t = fila_texto(self.ns.GetItemFromID(m["id"]))
                except Exception:
                    t = ""
                cache[m["id"]] = t
            items.append({"id": m["id"], "asunto": m["asunto"], "de": m["de"], "cuenta": m["cuenta"], "fecha": m["fecha"], "texto": t})
        return items

    def marcar_leidos(self, mensajes):
        n = 0
        for m in mensajes[:40]:
            try:
                x = self.ns.GetItemFromID(str(m.get("id", "")))
                x.UnRead = False
                x.Save()
                n += 1
            except Exception:
                continue
        return n

    def abrir_correo(self, id_: str) -> bool:
        try:
            self.ns.GetItemFromID(id_).Display()
            return True
        except Exception:
            return False

    def crear_evento_plazo(self, titulo: str, fecha: str, detalle: str):
        """Evento de todo el día con aviso la tarde anterior. Devuelve (ok, mensaje)."""
        try:
            d = dt.date.fromisoformat(fecha)
        except ValueError:
            return False, "La fecha del plazo no es válida."
        try:
            e = self.app.CreateItem(1)                       # olAppointmentItem
            e.Subject = titulo[:200]
            e.Start = dt.datetime(d.year, d.month, d.day)
            e.AllDayEvent = True
            e.Body = MARCA_PROPIA + " " + detalle[:1500]
            e.ReminderSet = True
            e.ReminderMinutesBeforeStart = 480               # 16:00 del día anterior
            e.Save()
            return True, "Añadido a tu calendario de Outlook el %s, con aviso la tarde anterior." % d.strftime("%d/%m/%Y")
        except Exception as ex:
            return False, "No pude guardarlo en Outlook: %s" % str(ex)[:120]

    def abrir_calendario(self) -> None:
        try:
            self.app.ActiveExplorer().CurrentFolder = self.ns.GetDefaultFolder(ID_CALENDARIO)
            self.app.ActiveExplorer().Display()
        except Exception:
            try:
                import subprocess
                subprocess.Popen(["outlook.exe", "/select", "outlook:calendar"])
            except OSError:
                pass
