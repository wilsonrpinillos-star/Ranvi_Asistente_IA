# -*- coding: utf-8 -*-
"""Pruebas de «Mi día»: orden de «Lo primero», exclusiones, saludo del notch y texto para Claude. Solo carpetas temporales.
Calendario de referencia: miércoles 2 de diciembre de 2026, 9:30; el martes 8 de diciembre es festivo."""
import datetime as dt
import os
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "engine"))
sys.path.insert(0, AQUI)
import midia as md  # noqa: E402
import plazos as pz  # noqa: E402
import respuestas as rs  # noqa: E402
from test_agenda import h  # noqa: E402
from test_correos import BaseC, f, msj  # noqa: E402

AHORA = h(2026, 12, 2, 9, 30)
ORG = {"total": 3, "mas_antiguo_h": 5.0, "horas_aviso": 4}


def todo_el_dia(i, titulo, y, m, d):
    return {"id": "p%d" % i, "titulo": titulo, "calendario": "Calendario", "cuenta": "Exchange", "todo_el_dia": "1",
            "inicio": h(y, m, d, 0).isoformat(), "fin": (h(y, m, d, 0) + dt.timedelta(days=1)).isoformat()}


class BaseM(BaseC):
    def preparar(self):
        cfg = self.cargar(
            [msj(1, "Solicitud concepto", "Ana Pérez <ana@x.co>", f(2026, 11, 24)),       # 6 días hábiles → 60
             msj(2, "Datos SNIES", "Luis Gómez <luis@x.co>", f(2026, 11, 27))],            # 3 días hábiles → 40
            enviados=[{"cuenta": "Exchange", "fecha": f(2026, 11, 24), "asunto": "Aval presupuestal", "id": "<e1@x>",
                       "buzon": "Enviados", "pos": "1", "para": "eva@x.co"}])                  # esperando 6 días → 30
        pz.recibir_fuentes(cfg, "calendario", [
            todo_el_dia(1, "Entrega informe de autoevaluación", 2026, 11, 30),                  # vencido → 100
            todo_el_dia(2, "Entrega acta del comité", 2026, 12, 2),                             # hoy → 80
            todo_el_dia(3, "Entrega datos de egresados", 2026, 12, 3),                          # mañana → 50
            {"id": "r1", "titulo": "Comité curricular", "calendario": "Calendario", "cuenta": "Exchange",
             "inicio": h(2026, 12, 2, 10).isoformat(), "fin": h(2026, 12, 2, 11).isoformat()},  # en 30 min → 90
            {"id": "r2", "titulo": "Reunión socios", "calendario": "Calendario", "cuenta": "Google",
             "inicio": h(2026, 12, 2, 17).isoformat(), "fin": h(2026, 12, 2, 18).isoformat()}])
        return cfg


class TestLoPrimero(BaseM):
    def test_orden_con_datos_mixtos(self):
        cfg = self.preparar()
        r = md.hoy(cfg, ahora=AHORA, org=ORG)
        self.assertEqual([(x["tipo"], x["puntos"]) for x in r["lo_primero"]],
                         [("plazo", 100), ("reunion", 90), ("plazo", 80), ("correo", 60), ("plazo", 50),
                          ("correo", 40), ("esperando", 30)])
        self.assertEqual(r["mas"], 1)                                     # «por organizar» (20) queda fuera de los 7
        self.assertEqual(r["lo_primero"][1]["etiqueta"], "10:00 · en 30 min")
        self.assertEqual(r["lo_primero"][3]["etiqueta"], "Ana Pérez espera respuesta hace 6 días hábiles")
        b = r["bloques"]
        self.assertEqual((b["plazos"]["vencidos"], b["plazos"]["hoy"], b["plazos"]["manana"]), (1, 1, 1))
        self.assertEqual((b["correos"]["pendientes"], b["esperando"]["largos"], b["organizar"]["total"]), (2, 1, 3))
        self.assertEqual(r["fecha_larga"], "miércoles 2 de diciembre")
        self.assertEqual(r["saludo"], "Buenos días")
        cfg.data["mi_dia"] = {"max_lo_primero": 10}
        self.assertEqual(md.hoy(cfg, ahora=AHORA, org=ORG)["lo_primero"][-1]["tipo"], "organizar")

    def test_excluye_lo_atendido_y_lo_pospuesto(self):
        cfg = self.preparar()
        r = md.hoy(cfg, ahora=AHORA, org={})
        vencido = r["lo_primero"][0]
        correo60 = next(x for x in r["lo_primero"] if x["puntos"] == 60)
        pz.marcar(cfg, vencido["id"], "atendido")
        rs.marcar(cfg, correo60["id"], "posponer", opcion="manana", hoy=dt.date(2026, 12, 2))
        tipos = [(x["tipo"], x["puntos"]) for x in md.hoy(cfg, ahora=AHORA, org={})["lo_primero"]]
        self.assertNotIn(("plazo", 100), tipos)
        self.assertNotIn(("correo", 60), tipos)
        # al día siguiente el correo vuelve (con más días de espera)
        manana = md.hoy(cfg, ahora=h(2026, 12, 3, 9), org={})
        self.assertIn(("correo", 60), [(x["tipo"], x["puntos"]) for x in manana["lo_primero"]])

    def test_lo_que_vuelve_hoy_sube(self):
        cfg = self.preparar()
        r = md.hoy(cfg, ahora=AHORA, org={})
        c40 = next(x for x in r["lo_primero"] if x["puntos"] == 40)
        rs.marcar(cfg, c40["id"], "posponer", opcion="manana", hoy=dt.date(2026, 12, 1))   # pospuesto ayer hasta hoy
        x = next(x for x in md.hoy(cfg, ahora=AHORA, org={})["lo_primero"] if x["id"] == c40["id"])
        self.assertEqual(x["puntos"], 45)
        self.assertTrue(x["etiqueta"].startswith("Volvió de posponer"))
        self.assertEqual(md.hoy(cfg, ahora=AHORA, org={})["bloques"]["vuelven_hoy"]["total"], 1)

    def test_sin_datos_lo_dice(self):
        cfg = self.cfgv()
        r = md.hoy(cfg, ahora=AHORA, org={})
        self.assertEqual(r["lo_primero"], [])
        self.assertTrue(r["bloques"]["correos"]["sin_datos"])
        self.assertTrue(r["bloques"]["reuniones"]["sin_datos"])
        self.assertIn("aún sin revisar", r["texto_claude"])

    def test_texto_para_claude_tiene_cada_bloque(self):
        t = md.hoy(self.preparar(), ahora=AHORA, org=ORG)["texto_claude"]
        for trozo in ("miércoles 2 de diciembre", "Lo primero", "Vence HOY", "Reuniones de hoy", "Comité curricular",
                      "Plazos: 1 vencidos", "Correos por responder: 2", "Esperando respuesta de otros: 1",
                      "por organizar en Descargas o Escritorio: 3"):
            self.assertIn(trozo, t)


class TestSaludo(BaseM):
    def test_dias_no_habiles_y_antes_de_la_hora_sin_aviso(self):
        cfg = self.preparar()
        self.assertFalse(md.aviso(cfg, ahora=h(2026, 12, 8, 9), org={})["mostrar"])     # festivo
        self.assertFalse(md.aviso(cfg, ahora=h(2026, 12, 5, 9), org={})["mostrar"])     # sábado
        self.assertFalse(md.aviso(cfg, ahora=h(2026, 12, 2, 7, 0), org={})["mostrar"])  # antes de las 7:30
        self.assertFalse(md.aviso(cfg, ahora=h(2026, 12, 2, 19, 0), org={})["mostrar"])  # ya de tarde
        self.assertTrue(md.aviso(cfg, ahora=h(2026, 12, 2, 13, 0), org={})["mostrar"])   # el Mac se usó a mediodía
        cfg.data["mi_dia"] = {"aviso_notch": False}
        a = md.aviso(cfg, ahora=AHORA, org={})
        self.assertEqual((a["activo"], a["mostrar"]), (False, False))

    def test_texto_del_saludo(self):
        cfg = self.preparar()
        a = md.aviso(cfg, ahora=h(2026, 12, 2, 8), org={})
        self.assertTrue(a["mostrar"])
        self.assertEqual(a["titulo"], "Buenos días: miércoles 2 de diciembre")
        self.assertEqual(a["detalle"], "1 plazo vencido, 1 plazo para hoy, 2 reuniones (la primera a las 10:00), "
                                       "2 correos que llevan días esperando y 1 respuesta que esperas hace 5+ días.")
        self.assertFalse(a["lunes"])
        self.assertTrue(md.aviso(cfg, ahora=h(2026, 12, 7, 8), org={})["lunes"])

    def test_dia_tranquilo(self):
        vacio = md.aviso(self.cfgv(), ahora=h(2026, 12, 2, 8), org={})
        self.assertEqual(vacio["detalle"], "Hoy no tienes nada urgente.")


if __name__ == "__main__":
    unittest.main(verbosity=2)
