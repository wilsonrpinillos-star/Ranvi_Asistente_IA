# -*- coding: utf-8 -*-
"""Pruebas de «Atendida» (Plazos, Correos y Agenda) y del cambio de nombre del registro. Solo carpetas temporales."""
import datetime as dt
import os
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "engine"))
sys.path.insert(0, AQUI)
import agenda as ag  # noqa: E402
import plazos as pz  # noqa: E402
import ranvi_core as oc  # noqa: E402
import respuestas as rs  # noqa: E402
from test_agenda import BaseA, h  # noqa: E402
from test_correos import HOY, BaseC, f, msj  # noqa: E402
from test_vigilancia import BaseV  # noqa: E402


class TestPlazoAtendido(BaseV):
    def test_atendido_sale_del_analisis_y_se_puede_recuperar(self):
        cfg = self.cfgv()
        pz.recibir_fuentes(cfg, "calendario", [{"id": "ev1", "titulo": "Entrega informe", "calendario": "Trabajo",
                                                "inicio": "2026-11-27T08:00:00-05:00"}])
        hoy = dt.date(2026, 11, 26)
        p = pz.listar(cfg, None, hoy)[0]
        self.assertEqual(p["estado"], "pendiente")
        self.assertEqual(len(pz.resumen(cfg, None, hoy)["urgentes"]), 1)        # vence mañana: Ranvi avisaría
        self.assertEqual(pz.marcar(cfg, p["id"], "atendido"), {"ok": True})
        q = pz.listar(cfg, None, hoy)[0]
        self.assertEqual((q["estado"], q["atendido"], q["hecho"]), ("atendido", True, True))
        r = pz.resumen(cfg, None, hoy)
        self.assertEqual((r["pendientes"], r["urgentes"]), (0, []))              # no cuenta ni avisa
        pz.marcar(cfg, p["id"], "hecho")                                         # hecho y atendido se excluyen
        self.assertEqual(pz.listar(cfg, None, hoy)[0]["estado"], "hecho")
        pz.marcar(cfg, p["id"], "atendido")
        pz.marcar(cfg, p["id"], "pendiente")
        self.assertEqual(pz.listar(cfg, None, hoy)[0]["estado"], "pendiente")


class TestCorreoAtendido(BaseC):
    def test_atendido_va_a_resueltos_con_su_motivo(self):
        cfg = self.cargar([msj(1, "Consulta", "Ana <ana@x.co>", f(2026, 11, 25))])
        c = rs.listar(cfg, HOY)[0]
        self.assertEqual(rs.resumen(cfg, HOY)["atrasados"], 1)
        rs.marcar(cfg, c["id"], "atendido")
        self.assertEqual(rs.listar(cfg, HOY), [])
        self.assertEqual((rs.resumen(cfg, HOY)["pendientes"], rs.resumen(cfg, HOY)["atrasados"]), (0, 0))
        r = rs.listar(cfg, HOY, incluir_resueltos=True)[0]
        self.assertEqual((r["estado"], r["por_que"]), ("atendido", "lo marcaste como atendido"))
        rs.marcar(cfg, c["id"], "pendiente")
        self.assertEqual(rs.listar(cfg, HOY)[0]["estado"], "pendiente")

    def test_atendido_se_conserva_al_releer_la_bandeja(self):
        bandeja = [msj(1, "Consulta", "Ana <ana@x.co>", f(2026, 11, 25))]
        cfg = self.cargar(bandeja)
        rs.marcar(cfg, rs.listar(cfg, HOY)[0]["id"], "atendido")
        rs.recibir(cfg, {"bandeja": bandeja, "enviados": [], "direcciones": ["usuario@organizacion.edu.co"]})
        self.assertEqual(rs.listar(cfg, HOY), [])


class TestReunionAtendida(BaseA):
    def test_atendida_no_cuenta_ni_avisa(self):
        cfg = self.cfgv()
        self.eventos(cfg)
        a = ag.agenda(cfg, None, ahora=h(2026, 11, 30, 8, 0))
        comite = next(e for e in a["eventos"] if e["id"] == "1")
        self.assertEqual(a["pendientes"], 2)
        self.assertEqual(ag.marcar(cfg, comite["id"], comite["inicio"], "atendido"), {"ok": True})
        b = ag.agenda(cfg, None, ahora=h(2026, 11, 30, 8, 0))
        self.assertTrue(next(e for e in b["eventos"] if e["id"] == "1")["atendido"])
        self.assertEqual((b["pendientes"], b["activas"], b["atendidas"], b["trabajo"]), (1, 1, 1, 0))
        self.assertEqual(b["proximo"]["titulo"], "Reunión socios Ranvi Lab")
        self.assertIsNone(ag.proximo_aviso(cfg, ahora=h(2026, 11, 30, 8, 52)))   # sin aviso en el notch
        # el resumen semanal la sigue contando: la reunión ocurrió
        r = ag.resumen_semanal(cfg, oc.Indice(cfg), None, 0, hoy=dt.date(2026, 12, 1))
        self.assertEqual(r["grupos"]["trabajo"]["eventos"], 2)
        ag.marcar(cfg, comite["id"], comite["inicio"], "pendiente")
        self.assertEqual(ag.agenda(cfg, None, ahora=h(2026, 11, 30, 8, 0))["pendientes"], 2)

    def test_evento_repetido_se_marca_por_fecha(self):
        cfg = self.cfgv()
        pz.recibir_fuentes(cfg, "calendario", [
            {"id": "rep", "titulo": "Seguimiento semanal", "calendario": "Calendario", "cuenta": "Exchange",
             "inicio": h(2026, 11, 30, 9).isoformat(), "fin": h(2026, 11, 30, 10).isoformat()},
            {"id": "rep", "titulo": "Seguimiento semanal", "calendario": "Calendario", "cuenta": "Exchange",
             "inicio": h(2026, 12, 7, 9).isoformat(), "fin": h(2026, 12, 7, 10).isoformat()}])
        lunes = ag.agenda(cfg, None, dia=dt.date(2026, 11, 30), ahora=h(2026, 11, 30, 7))["eventos"][0]
        ag.marcar(cfg, lunes["id"], lunes["inicio"], "atendido")
        siguiente = ag.agenda(cfg, None, dia=dt.date(2026, 12, 7), ahora=h(2026, 12, 7, 7))
        self.assertFalse(siguiente["eventos"][0]["atendido"])

    def test_datos_no_validos(self):
        cfg = self.cfgv()
        self.assertIn("error", ag.marcar(cfg, "", "", "atendido"))
        self.assertIn("error", ag.marcar(cfg, "1", "2026-11-30T09:00:00", "borrar"))


class TestRegistroRenombrado(BaseV):
    def test_migra_el_registro_anterior_una_sola_vez(self):
        cfg = self.cfgv()
        base = os.path.join(cfg.doc, cfg.carpeta_reg)
        os.makedirs(os.path.join(base, "Organizador"))
        with open(os.path.join(base, "Organizador", "lote_1.json"), "w") as fh:
            fh.write("{}")
        with open(os.path.join(base, "Registro_Organizador.txt"), "w") as fh:
            fh.write("tanda\n")
        self.assertEqual(sorted(oc.migrar_registros(cfg)), ["Ranvi_Asistente_IA", "Registro_Ranvi_Asistente_IA.txt"])
        self.assertTrue(os.path.exists(os.path.join(cfg.dir_registro, "lote_1.json")))
        self.assertTrue(os.path.exists(cfg.log_txt))
        self.assertFalse(os.path.exists(os.path.join(base, "Organizador")))
        self.assertEqual(oc.migrar_registros(cfg), [])                       # la segunda vez no hace nada


if __name__ == "__main__":
    unittest.main(verbosity=2)
