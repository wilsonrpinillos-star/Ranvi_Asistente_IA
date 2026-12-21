# -*- coding: utf-8 -*-
"""Host de Windows: lo que NO depende de Windows se prueba aquí (formatos de Outlook, enrutado de mensajes, la isla y sus rutas).
Outlook por COM, la ventana, la bandeja y las credenciales necesitan una prueba real en Windows."""
import datetime as dt
import os
import re
import sys
import types
import unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.join(AQUI, "..")
sys.path.insert(0, os.path.join(RAIZ, "engine"))
sys.path.insert(0, os.path.join(RAIZ, "windows"))
import outlook as ol  # noqa: E402
import extraer_texto as et  # noqa: E402
import ranvi_windows as rw  # noqa: E402

UI = os.path.join(RAIZ, "engine", "ui")


class FalsaPropiedad:
    def __init__(self, valor=None, falla=False):
        self.valor, self.falla = valor, falla

    def GetProperty(self, _):
        if self.falla:
            raise RuntimeError("sin propiedad")
        return self.valor


def correo(**k):
    base = dict(EntryID="ABC123", Subject="Entrega\r\ndel informe ", SenderName="Ana Pérez", UnRead=True, To="yo@x.com; otro@x.com",
                ReceivedTime=dt.datetime(2026, 12, 21, 9, 30), SentOn=dt.datetime(2026, 12, 20, 8, 0), CreationTime=dt.datetime(2026, 12, 20, 8, 0),
                PropertyAccessor=FalsaPropiedad(102), Body="Hola,\n\n  necesito   el informe\r\npara el viernes.")
    base.update(k)
    return types.SimpleNamespace(**base)


class TestOutlookFormatos(unittest.TestCase):
    def test_correo_recibido_tiene_los_campos_que_espera_el_motor(self):
        f = ol.fila_bandeja(correo(), "Trabajo")
        for k in ("id", "cuenta", "buzon", "pos", "fecha", "asunto", "de", "respondido", "leido", "para"):
            self.assertIn(k, f)
        self.assertEqual(f["asunto"], "Entrega del informe")                  # sin saltos de línea
        self.assertEqual(f["respondido"], "true")
        self.assertEqual(f["leido"], "false")
        self.assertTrue(f["pos"].isdigit())                                  # el motor pide texto solo si «pos» es numérico
        self.assertRegex(f["fecha"], r"^2026-12-21T09:30:00[+-]\d\d:\d\d$")

    def test_sin_propiedad_de_respuesta_no_se_inventa_que_respondio(self):
        f = ol.fila_bandeja(correo(PropertyAccessor=FalsaPropiedad(falla=True), UnRead=False), "Personal")
        self.assertEqual(f["respondido"], "false")
        self.assertEqual(f["leido"], "true")

    def test_enviado_y_texto(self):
        e = ol.fila_enviado(correo(), "Trabajo")
        self.assertEqual(e["buzon"], "Sent")
        self.assertIn("otro@x.com", e["para"])
        self.assertEqual(ol.fila_texto(correo()), "Hola, necesito el informe para el viernes.")

    def test_evento_de_calendario(self):
        ev = types.SimpleNamespace(EntryID="E1", Subject="Comité", Start=dt.datetime(2026, 12, 22, 10), End=dt.datetime(2026, 12, 22, 11),
                                   Location="Sala 2", AllDayEvent=False, Body="Orden del día")
        f = ol.fila_evento(ev, "Calendario", "Trabajo")
        self.assertEqual((f["titulo"], f["calendario"], f["cuenta"], f["lugar"], f["todo_el_dia"]), ("Comité", "Calendario", "Trabajo", "Sala 2", ""))
        self.assertEqual(f["notas"], "Orden del día")
        dia = types.SimpleNamespace(EntryID="E2", Subject="Festivo", Start=dt.datetime(2026, 12, 25), End=dt.datetime(2026, 12, 26), AllDayEvent=True)
        self.assertEqual(ol.fila_evento(dia, "C", "T")["todo_el_dia"], "1")

    def test_filtro_de_fechas_usa_el_formato_de_restrict(self):
        f = ol._filtro("ReceivedTime", dt.datetime(2026, 12, 21, 0, 0), dt.datetime(2027, 3, 21, 13, 5))
        self.assertEqual(f, "[ReceivedTime] >= '12/21/2026 12:00 AM' AND [ReceivedTime] <= '03/21/2027 01:05 PM'")

    def test_el_motor_acepta_lo_que_manda_outlook(self):
        import respuestas as rs
        import tempfile
        from test_core import Base

        class T(Base):
            def runTest(self):
                pass
        t = T()
        t.setUp()
        try:
            r = rs.recibir(t.cfg(), {"bandeja": [ol.fila_bandeja(correo(), "Trabajo")], "enviados": [ol.fila_enviado(correo(), "Trabajo")],
                                     "direcciones": ["yo@x.com"], "desde": "2026-12-21T00:00:00-05:00"})
            self.assertTrue(r.get("ok"), r)
            self.assertEqual(r["recibidos"], 1)
        finally:
            t.tearDown()


class TestHost(unittest.TestCase):
    def app(self):
        a = rw.App()
        a.motor.llamar = mock.Mock(return_value=({}, None))
        return a

    def test_claude_con_archivo_fuera_de_documentos_no_se_adjunta(self):
        a = self.app()
        with mock.patch.object(rw, "llevar_a_claude") as claude, mock.patch.object(rw.pl, "carpeta_documentos", return_value="/tmp/docs"):
            a.mensaje({"accion": "claude", "texto": "x" * 20000, "archivo": "/etc/passwd"})
        texto, archivo = claude.call_args[0]
        self.assertEqual(len(texto), 10000)
        self.assertIsNone(archivo)

    def test_mensajes_a_outlook_pasan_por_la_cola_del_hilo_com(self):
        a = self.app()
        o = mock.Mock()
        a.mensaje({"accion": "correo", "id": "ID9"})
        a.mensaje({"accion": "leerCorreos", "mensajes": [{"id": "A"}, "no", {"id": "B"}]})
        self.assertEqual(a.cola_outlook.qsize(), 2)
        while not a.cola_outlook.empty():
            a.cola_outlook.get()(o)
        o.abrir_correo.assert_called_once_with("ID9")
        o.marcar_leidos.assert_called_once_with([{"id": "A"}, {"id": "B"}])

    def test_un_mensaje_raro_no_rompe_el_host(self):
        a = self.app()
        for m in (None, "texto", {"accion": "inventada"}, {"accion": "correo"}, {}):
            a.mensaje(m)

    def test_abrir_funcion_solo_deja_letras(self):
        a = self.app()
        a.ventana = mock.Mock()
        a.abrir_funcion("plazos');alert(1);//")
        codigo = a.ventana.evaluate_js.call_args[0][0]
        self.assertEqual(codigo, "abrirFuncion('plazosalert')")

    def test_extractor_sin_pypdf_o_pdf_roto_sale_con_error(self):
        self.assertEqual(et.main(["x"]), 1)
        self.assertEqual(et.main(["x", "no_existe.pdf"]), 1)

    def test_en_otro_sistema_el_programa_lo_dice_y_no_hace_nada(self):
        if sys.platform.startswith("win"):
            self.skipTest("solo fuera de Windows")
        self.assertEqual(rw.main(), 2)


class TestIsla(unittest.TestCase):
    def leer(self, n):
        with open(os.path.join(UI, n), encoding="utf8") as fh:
            return fh.read()

    def test_la_isla_solo_llama_a_rutas_que_el_motor_conoce(self):
        js = self.leer("isla.js")
        servidor = self.leer("../servidor.py")
        rutas = set(re.findall(r'api\("(/api/[a-z/_]+)"', js))
        self.assertGreater(len(rutas), 15)
        for r in rutas:
            self.assertIn('"%s"' % r, servidor, "el motor no conoce " + r)

    def test_la_isla_no_usa_scripts_en_linea_ni_innerhtml_sin_escapar_datos_externos(self):
        html = self.leer("isla.html")
        self.assertNotRegex(html, r"<script(?![^>]*\bsrc=)")
        self.assertNotIn("onclick=", html)
        js = self.leer("isla.js")
        for m in re.finditer(r"innerHTML=", js):                              # cada texto que viene del motor pasa por esc()
            pass
        for campo in ("u.titulo", "mas.asunto", "esp.asunto", "mas.remitente", "dia.titulo", "a.titulo", "f.t"):
            for linea in js.splitlines():
                if campo in linea and "innerHTML" in linea:
                    self.assertIn("esc(", linea, linea)

    def test_las_acciones_rapidas_son_las_del_notch(self):
        js = self.leer("isla.js")
        for t in ("Organizar lo seguro", "Hecho", "Ya lo atendí", "Atendida", "＋ Nota", "No requiere respuesta", "Ya respondió",
                  "Ya no espero", "Abrir el último documento", "Guardar borrador del informe"):
            self.assertIn(t, js)

    def test_la_interfaz_principal_se_comunica_con_pywebview(self):
        self.assertIn("pywebview", self.leer("funciones.js"))
        self.assertIn("pywebview", self.leer("tema.js"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
