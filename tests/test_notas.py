# -*- coding: utf-8 -*-
"""Pruebas de «Notas»: lectura de la nota, conversión, recordatorios que vuelven, correo y calendario, y «Mi día».
Solo carpetas temporales. Calendario de referencia: miércoles 2 de diciembre de 2026; el martes 8 es festivo."""
import datetime as dt
import os
import sys
import unittest
import urllib.parse

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "engine"))
sys.path.insert(0, AQUI)
import midia as md  # noqa: E402
import notas as nt  # noqa: E402
from test_agenda import h  # noqa: E402
from test_correos import BaseC, f, msj  # noqa: E402

HOY = dt.date(2026, 12, 2)
CONOCIDOS = {"ana@x.co": "Ana Pérez", "luis@x.co": "Luis Gómez"}


class TestLectura(unittest.TestCase):
    def s(self, texto):
        return nt.sugerir(texto, HOY, CONOCIDOS)

    def test_fechas(self):
        L = nt.leer_fecha
        self.assertEqual(L("mañana", HOY), dt.date(2026, 12, 3))
        self.assertEqual(L("mañana por la mañana", HOY), dt.date(2026, 12, 3))
        self.assertIsNone(L("por la mañana", HOY))
        self.assertEqual(L("pasado mañana", HOY), dt.date(2026, 12, 4))
        self.assertEqual(L("el viernes", HOY), dt.date(2026, 12, 4))
        self.assertEqual(L("el miércoles", HOY), dt.date(2026, 12, 9))          # hoy es miércoles: el siguiente
        self.assertEqual(L("el 15 de diciembre", HOY), dt.date(2026, 12, 15))
        self.assertEqual(L("el 3 de ene", HOY), dt.date(2027, 1, 3))            # ya pasó este año: el próximo
        self.assertEqual(L("9/12", HOY), dt.date(2026, 12, 9))
        self.assertEqual(L("en 3 días hábiles", HOY), dt.date(2026, 12, 7))
        self.assertEqual(L("la próxima semana", HOY), dt.date(2026, 12, 7))
        self.assertIsNone(L("idea para el tablero", HOY))

    def test_horas(self):
        self.assertEqual(nt.leer_hora("a las 3"), "15:00")
        self.assertEqual(nt.leer_hora("a las 10 y media"), "10:30")
        self.assertEqual(nt.leer_hora("10:30"), "10:30")
        self.assertEqual(nt.leer_hora("8am"), "08:00")
        self.assertEqual(nt.leer_hora("a las 12 pm"), "12:00")
        self.assertIsNone(nt.leer_hora("el 15 de diciembre"))

    def test_tipo_y_persona(self):
        r = self.s("Reunión con Luis Gómez el viernes a las 3")
        self.assertEqual((r["tipo"], r["fecha"], r["hora"], r["persona"]["correo"]), ("reunion", "2026-12-04", "15:00", "luis@x.co"))
        r = self.s("Pedirle a Ana el informe PROG para el 15 de diciembre")
        self.assertEqual((r["tipo"], r["fecha"], r["persona"]["nombre"]), ("tarea", "2026-12-15", "Ana Pérez"))
        r = self.s("Enviar correo a eva@x.co sobre el aval")
        self.assertEqual((r["tipo"], r["persona"]["correo"]), ("correo", "eva@x.co"))
        self.assertEqual(self.s("Revisar el acta")["fecha"], "2026-12-03")         # recordatorio: siguiente día hábil
        self.assertEqual(self.s("Revisar el acta el lunes")["fecha"], "2026-12-07")
        self.assertEqual(self.s("Idea: tablero de indicadores")["tipo"], "nota")
        self.assertEqual(self.s("Idea: tablero de indicadores para el consejo")["tipo"], "nota")
        self.assertEqual(self.s("Revisar el acta del comité")["tipo"], "recordatorio")
        self.assertEqual(self.s("Comité curricular el jueves a las 10")["tipo"], "reunion")
        r = self.s("Pedirle el informe a alguien")                                  # sin persona conocida: recordatorio
        self.assertEqual(r["tipo"], "recordatorio")

    def test_dos_personas_con_el_mismo_nombre(self):
        r = nt.leer_persona("pedirle a Ana el acta", {"ana@x.co": "Ana Pérez", "ana.r@x.co": "Ana Ruiz"})
        self.assertEqual(r, {"nombre": "Ana", "correo": ""})                       # que elija el usuario


class BaseN(BaseC):
    def nueva(self, cfg, texto):
        r = nt.crear(cfg, texto, hoy=HOY)
        self.assertTrue(r["ok"], r)
        return r["nota"]


class TestCiclo(BaseN):
    def test_crear_sugiere_con_contactos_de_mail(self):
        cfg = self.cargar([msj(1, "Datos SNIES", "Luis Gómez <luis@x.co>", f(2026, 11, 27))])
        n = self.nueva(cfg, "Reunión con Luis mañana a las 10")
        self.assertEqual(n["tipo"], "nota")                                        # se guarda como nota…
        self.assertEqual(n["sugerencia"]["tipo"], "reunion")                       # …con la propuesta lista
        self.assertEqual(n["sugerencia"]["persona"]["correo"], "luis@x.co")
        self.assertEqual(nt.crear(cfg, "   ")["error"], "La nota está vacía.")

    def test_recordatorio_vuelve_al_dia_siguiente_y_se_valida(self):
        cfg = self.cfgv()
        n = self.nueva(cfg, "Revisar el informe de pares")
        nt.convertir(cfg, n["id"], "recordatorio", {}, hoy=HOY)
        x = nt.listar(cfg, HOY)[0]
        self.assertEqual((x["fecha"], x["vence"]), ("2026-12-03", False))
        x = nt.listar(cfg, dt.date(2026, 12, 3))[0]
        self.assertEqual((x["vence"], x["etiqueta"]), (True, "Para hoy"))
        x = nt.listar(cfg, dt.date(2026, 12, 4))[0]                               # no lo validó: sigue, atrasado
        self.assertTrue(x["atrasada"])
        self.assertEqual(x["etiqueta"], "Pendiente desde el jueves 3 de diciembre")
        nt.marcar(cfg, n["id"], "posponer", opcion="manana", hoy=dt.date(2026, 12, 4))
        self.assertEqual(nt.listar(cfg, dt.date(2026, 12, 4))[0]["fecha"], "2026-12-07")   # el lunes (festivo el 8)
        nt.marcar(cfg, n["id"], "hecha")
        self.assertEqual(nt.listar(cfg, HOY), [])
        self.assertEqual(nt.listar(cfg, HOY, incluir_cerradas=True)[0]["estado"], "hecha")
        nt.marcar(cfg, n["id"], "reabrir")
        self.assertEqual(len(nt.listar(cfg, HOY)), 1)

    def test_a_la_tercera_sugiere_cerrar(self):
        cfg = self.cfgv()
        n = self.nueva(cfg, "Llamar al banco")
        nt.convertir(cfg, n["id"], "recordatorio", {"fecha": "2026-12-02"}, hoy=HOY)
        for _ in range(3):
            nt.marcar(cfg, n["id"], "posponer", opcion="manana", hoy=HOY)
        self.assertTrue(nt.listar(cfg, HOY)[0]["sugerir_cerrar"])

    def test_tarea_necesita_persona_y_aprende_el_contacto(self):
        cfg = self.cfgv()
        n = self.nueva(cfg, "Pedir el acta del comité")
        self.assertIn("A quién", nt.convertir(cfg, n["id"], "tarea", {}, hoy=HOY)["error"])
        r = nt.convertir(cfg, n["id"], "tarea", {"persona": {"nombre": "Marta Ríos", "correo": "marta@x.co"}}, hoy=HOY)
        self.assertEqual(r["nota"]["fecha"], "2026-12-07")                         # 3 días hábiles por defecto
        self.assertEqual(nt.contactos(cfg)["marta@x.co"], "Marta Ríos")
        self.assertEqual(nt.convertir(cfg, n["id"], "tarea", {"persona": {"correo": "no-es-correo"}})["error"], "Correo no válido.")

    def test_captura_desde_el_notch_texto_y_aceptar(self):
        cfg = self.cargar([msj(1, "Datos SNIES", "Luis Gómez <luis@x.co>", f(2026, 11, 27))])
        r = nt.crear(cfg, "Reunión con Luis mañana a las 3", hoy=HOY)
        self.assertEqual(r["sugerencia_texto"], "Reunión el jueves 3 de diciembre a las 15:00 con Luis Gómez")
        a = nt.aceptar(cfg, r["nota"]["id"], hoy=HOY)["nota"]
        self.assertEqual((a["tipo"], a["fecha"], a["hora"], a["duracion"]), ("reunion", "2026-12-03", "15:00", 60))
        r = nt.crear(cfg, "Revisar el informe de pares el viernes", hoy=HOY)
        self.assertEqual(r["sugerencia_texto"], "Recordatorio para el viernes 4 de diciembre")
        self.assertEqual(nt.aceptar(cfg, r["nota"]["id"], hoy=HOY)["nota"]["tipo"], "recordatorio")
        r = nt.crear(cfg, "Una idea suelta", hoy=HOY)
        self.assertEqual(r["sugerencia_texto"], "")
        self.assertEqual(nt.aceptar(cfg, r["nota"]["id"], hoy=HOY)["nota"]["tipo"], "nota")
        self.assertIn("error", nt.aceptar(cfg, "no-existe"))

    def test_validaciones(self):
        cfg = self.cfgv()
        n = self.nueva(cfg, "x")
        self.assertIn("error", nt.convertir(cfg, n["id"], "otro"))
        self.assertIn("error", nt.convertir(cfg, n["id"], "reunion", {"hora": "25:00"}))
        self.assertIn("error", nt.convertir(cfg, n["id"], "recordatorio", {"fecha": "ayer"}))
        self.assertIn("error", nt.marcar(cfg, n["id"], "posponer", opcion="manana"))   # una nota suelta no se pospone
        self.assertIn("error", nt.marcar(cfg, "no-existe", "hecha"))


class TestEditarYEliminar(BaseN):
    def test_editar_cambia_el_texto_y_repiensa_la_sugerencia(self):
        cfg = self.cfgv()
        n = self.nueva(cfg, "Una idea suelta")
        self.assertEqual(n["sugerencia"]["tipo"], "nota")
        r = nt.editar(cfg, n["id"], "  Reunión con Luis el viernes a las 10  ", hoy=HOY)
        self.assertEqual(r["nota"]["texto"], "Reunión con Luis el viernes a las 10")
        self.assertEqual(r["nota"]["titulo"], "Reunión con Luis el viernes a las 10")
        self.assertEqual(r["nota"]["sugerencia"]["tipo"], "reunion")
        self.assertEqual(nt.nota(cfg, n["id"])["texto"], "Reunión con Luis el viernes a las 10")      # quedó guardado
        self.assertEqual(len(nt.listar(cfg, HOY)), 1)                                                   # misma nota, no otra

    def test_editar_no_toca_el_tipo_ni_la_fecha_ni_el_estado(self):
        cfg = self.cfgv()
        n = self.nueva(cfg, "Revisar el informe")
        nt.convertir(cfg, n["id"], "recordatorio", {"fecha": "2026-12-10"}, hoy=HOY)
        nt.marcar(cfg, n["id"], "archivar")
        r = nt.editar(cfg, n["id"], "Revisar el informe de pares")["nota"]                              # también las cerradas
        self.assertEqual((r["tipo"], r["fecha"], r["estado"]), ("recordatorio", "2026-12-10", "archivada"))
        self.assertEqual(r["texto"], "Revisar el informe de pares")

    def test_editar_validaciones(self):
        cfg = self.cfgv()
        n = self.nueva(cfg, "algo")
        self.assertEqual(nt.editar(cfg, n["id"], "   ")["error"], "La nota está vacía.")
        self.assertEqual(nt.nota(cfg, n["id"])["texto"], "algo")
        self.assertIn("error", nt.editar(cfg, "no-existe", "x"))

    def test_eliminar_borra_para_siempre_y_el_resto_queda(self):
        cfg = self.cfgv()
        a, b = self.nueva(cfg, "Primera"), self.nueva(cfg, "Segunda")
        self.assertEqual(nt.eliminar(cfg, a["id"]), {"ok": True, "id": a["id"]})
        self.assertIsNone(nt.nota(cfg, a["id"]))
        self.assertEqual([x["id"] for x in nt.listar(cfg, HOY, incluir_cerradas=True)], [b["id"]])
        self.assertIn("error", nt.eliminar(cfg, a["id"]))                                              # ya no existe
        nt.marcar(cfg, b["id"], "hecha")                                                                # una cerrada también
        self.assertTrue(nt.eliminar(cfg, b["id"])["ok"])
        self.assertEqual(nt.listar(cfg, HOY, incluir_cerradas=True), [])

    def test_eliminar_reunion_quita_su_evento_ics(self):
        cfg = self.cfgv()
        n = self.nueva(cfg, "Reunión con Luis el viernes a las 10")
        nt.convertir(cfg, n["id"], "reunion", {"fecha": "2026-12-04", "hora": "10:00"}, hoy=HOY)
        carpeta = os.path.join(os.path.dirname(cfg.ruta_estado), "notas_calendario")
        os.makedirs(carpeta)
        ruta = os.path.join(carpeta, "Reunion_%s.ics" % n["id"])
        open(ruta, "w").close()
        nt.eliminar(cfg, n["id"])
        self.assertFalse(os.path.exists(ruta))


class TestCorreoYCalendario(BaseN):
    def setUp(self):
        super().setUp()
        self.abiertos = []
        self._abrir = nt.abrir
        nt.abrir = self.abiertos.append

    def tearDown(self):
        nt.abrir = self._abrir
        super().tearDown()

    def test_tarea_abre_borrador_y_sigue_abierta(self):
        cfg = self.cfgv()
        n = self.nueva(cfg, "Enviar el informe PROG consolidado")
        nt.convertir(cfg, n["id"], "tarea", {"persona": {"nombre": "Ana Pérez", "correo": "ana@x.co"}, "fecha": "2026-12-04"})
        r = nt.llevar(cfg, n["id"], "correo", hoy=HOY)
        self.assertEqual(r["nota"]["estado"], "abierta")                           # queda para el seguimiento
        url = self.abiertos[0]
        self.assertTrue(url.startswith("mailto:ana@x.co?"))
        q = urllib.parse.parse_qs(url.split("?", 1)[1])
        self.assertEqual(q["subject"], ["Solicitud: Enviar el informe PROG consolidado"])
        self.assertIn("Hola Ana:", q["body"][0])
        self.assertIn("a más tardar el viernes 4 de diciembre", q["body"][0])

    def test_reunion_crea_evento_sin_invitados(self):
        cfg = self.cfgv()
        n = self.nueva(cfg, "Comité curricular, revisar malla; llevar actas")
        nt.convertir(cfg, n["id"], "reunion", {"fecha": "2026-12-09", "hora": "10:30", "duracion": 90,
                                                "persona": {"nombre": "Luis Gómez", "correo": "luis@x.co"}})
        r = nt.llevar(cfg, n["id"], "calendario")
        self.assertEqual((r["nota"]["estado"], r["nota"]["motivo"]), ("hecha", "abierta en Calendario"))
        ruta = self.abiertos[0]
        self.assertTrue(ruta.endswith(".ics"))
        with open(ruta, encoding="utf8", newline="") as fh:
            t = fh.read()
        self.assertIn("DTSTART:20261209T103000", t)
        self.assertIn("DTEND:20261209T120000", t)
        self.assertIn("SUMMARY:Comité curricular\\, revisar malla\\; llevar actas", t)
        self.assertNotIn("ATTENDEE", t)                                            # nadie recibe invitación sola
        self.assertIn("Con: Luis Gómez <luis@x.co>", t.replace("\r\n ", ""))

    def test_solo_el_tipo_correcto(self):
        cfg = self.cfgv()
        n = self.nueva(cfg, "algo")
        self.assertIn("error", nt.llevar(cfg, n["id"], "calendario"))
        self.assertIn("error", nt.llevar(cfg, n["id"], "correo"))
        self.assertEqual(self.abiertos, [])


class TestMiDia(BaseN):
    def test_recordatorios_en_lo_primero_y_en_el_saludo(self):
        cfg = self.cfgv()
        a = self.nueva(cfg, "Firmar la resolución")
        nt.convertir(cfg, a["id"], "recordatorio", {"fecha": "2026-12-01"})        # de ayer, sin validar → 55
        b = self.nueva(cfg, "Seguimiento acta")
        nt.convertir(cfg, b["id"], "tarea", {"fecha": "2026-12-02", "persona": {"nombre": "Ana Pérez", "correo": "ana@x.co"}})
        c = self.nueva(cfg, "Idea suelta")                                         # no entra
        r = md.hoy(cfg, ahora=h(2026, 12, 2, 9, 30), org={})
        notas = [(x["puntos"], x["etiqueta"]) for x in r["lo_primero"] if x["tipo"] == "nota"]
        self.assertEqual(notas, [(55, "Pendiente desde el martes 1 de diciembre"), (45, "Seguimiento: hoy · Ana Pérez")])
        self.assertEqual(r["bloques"]["notas"], {"para_hoy": 2, "atrasadas": 1, "abiertas": 3})
        self.assertIn("Recordatorios y seguimientos de mis notas para hoy: 2", r["texto_claude"])
        a2 = md.aviso(cfg, ahora=h(2026, 12, 2, 8), org={})
        self.assertEqual(a2["detalle"], "2 recordatorios de tus notas.")
        self.assertTrue(c["id"])

    def test_cierre_del_dia(self):
        cfg = self.cfgv()
        a = self.nueva(cfg, "Firmar la resolución")
        nt.convertir(cfg, a["id"], "recordatorio", {"fecha": "2026-12-01"})
        b = self.nueva(cfg, "Seguimiento acta")
        nt.convertir(cfg, b["id"], "tarea", {"fecha": "2026-12-02", "persona": {"nombre": "Ana Pérez", "correo": "ana@x.co"}})
        self.assertFalse(md.cierre(cfg, None, h(2026, 12, 2, 16, 59))["mostrar"])        # antes de la hora
        self.assertFalse(md.cierre(cfg, None, h(2026, 12, 2, 19, 45))["mostrar"])        # ya muy tarde
        self.assertFalse(md.cierre(cfg, None, h(2026, 12, 5, 17, 45))["mostrar"])        # sábado
        c = md.cierre(cfg, None, h(2026, 12, 2, 17, 45))
        self.assertTrue(c["mostrar"])
        self.assertEqual(c["posponibles"], 2)
        self.assertIn("2 recordatorios de tus notas", c["detalle"])
        r = md.posponer_notas_de_hoy(cfg, dt.date(2026, 12, 2))
        self.assertEqual(r["pospuestas"], 2)
        self.assertEqual({x["fecha"] for x in nt.listar(cfg, dt.date(2026, 12, 2))}, {"2026-12-03"})
        self.assertFalse(md.cierre(cfg, None, h(2026, 12, 2, 17, 45))["mostrar"])        # ya nada quedó pendiente


if __name__ == "__main__":
    unittest.main(verbosity=2)
