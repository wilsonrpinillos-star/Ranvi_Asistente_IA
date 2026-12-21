# -*- coding: utf-8 -*-
"""Pruebas de la fase 2: agenda de hoy (trabajo / emprendimiento), documento relacionado, recientes y resumen semanal."""
import datetime as dt
import os
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "engine"))
sys.path.insert(0, AQUI)
import agenda as ag  # noqa: E402
import ranvi_core as oc  # noqa: E402
import plazos as pz  # noqa: E402
from test_vigilancia import BaseV  # noqa: E402

TZ = dt.datetime.now().astimezone().tzinfo


def h(y, m, d, hh, mm=0):
    return dt.datetime(y, m, d, hh, mm, tzinfo=TZ)


class BaseA(BaseV):
    def eventos(self, cfg):
        pz.recibir_fuentes(cfg, "calendario", [
            {"id": "1", "titulo": "Comité de certificación PROG", "calendario": "Calendario", "cuenta": "Exchange",
             "inicio": h(2026, 11, 30, 9).isoformat(), "fin": h(2026, 11, 30, 10, 30).isoformat()},
            {"id": "2", "titulo": "Reunión socios Ranvi Lab", "calendario": "Calendario", "cuenta": "Google",
             "inicio": h(2026, 11, 30, 18).isoformat(), "fin": h(2026, 11, 30, 19).isoformat()},
            {"id": "3", "titulo": "Navidad", "calendario": "Festivos de Colombia", "cuenta": "Suscritos",
             "inicio": h(2026, 12, 25, 0).isoformat(), "fin": h(2026, 12, 26, 0).isoformat(), "todo_el_dia": "1"},
            {"id": "4", "titulo": "Entrega informe pares", "calendario": "Calendario", "cuenta": "Exchange",
             "inicio": h(2026, 12, 2, 8).isoformat(), "fin": h(2026, 12, 2, 9).isoformat()},
        ])


class TestAgenda(BaseA):
    def test_clasifica_por_cuenta_e_ignora_festivos(self):
        cfg = self.cfgv()
        self.eventos(cfg)
        cats = {e["titulo"]: e["categoria"] for e in ag.eventos(cfg)}
        self.assertEqual(cats["Comité de certificación PROG"], "trabajo")
        self.assertEqual(cats["Reunión socios Ranvi Lab"], "emprendimiento")
        self.assertNotIn("Navidad", cats)

    def test_agenda_de_hoy_y_proximo(self):
        cfg = self.cfgv()
        self.eventos(cfg)
        r = ag.agenda(cfg, None, ahora=h(2026, 11, 30, 9, 30))
        self.assertEqual((r["total"], r["trabajo"], r["emprendimiento"]), (2, 1, 1))
        self.assertEqual(r["eventos"][0]["estado"], "ahora")
        self.assertEqual(r["proximo"]["titulo"], "Comité de certificación PROG")

    def test_aviso_diez_minutos_antes(self):
        cfg = self.cfgv()
        self.eventos(cfg)
        self.assertIsNone(ag.proximo_aviso(cfg, ahora=h(2026, 11, 30, 8, 30)))
        self.assertEqual(ag.proximo_aviso(cfg, ahora=h(2026, 11, 30, 8, 52))["titulo"], "Comité de certificación PROG")

    def test_documento_relacionado(self):
        self.mk("Organizacion/01._Gestion_Area/05._PROG/Acta comite PROG certificacion.docx", b"a" * 900)
        idx = oc.Indice(self.cfgv())
        doc = ag.relacionado(idx, "Comité de certificación PROG")
        self.assertIsNotNone(doc)
        self.assertIn("PROG", doc["nombre"])
        self.assertIsNone(ag.relacionado(idx, "Almuerzo"))


class TestRecientesYResumen(BaseA):
    def test_recientes_ordenados_y_por_proceso(self):
        self.mk("Organizacion/04._Certificacion/viejo.pdf", b"v" * 900)
        self.mk("Personal/Finanzas/nuevo.pdf", b"n" * 900, viejo=False)
        r = ag.recientes(oc.Indice(self.cfgv()))
        self.assertEqual(r["recientes"][0]["nombre"], "nuevo.pdf")
        self.assertIn("Personal", [g["proceso"] for g in r["por_proceso"]])

    def test_resumen_semanal(self):
        cfg = self.cfgv()
        self.eventos(cfg)
        r = ag.resumen_semanal(cfg, oc.Indice(cfg), None, 0, hoy=dt.date(2026, 12, 1))
        self.assertEqual((r["desde"], r["hasta"]), ("2026-11-30", "2026-12-06"))
        self.assertEqual(r["grupos"]["trabajo"]["eventos"], 2)
        self.assertEqual(r["grupos"]["trabajo"]["horas"], 2.5)
        self.assertEqual(r["grupos"]["emprendimiento"]["eventos"], 1)
        self.assertGreaterEqual(r["plazos"]["total"], 1)          # «Entrega informe pares» es una tarea
        self.assertIn("Trabajo", ag.texto_resumen(r))


if __name__ == "__main__":
    unittest.main(verbosity=2)
