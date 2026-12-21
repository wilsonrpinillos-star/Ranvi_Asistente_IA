# -*- coding: utf-8 -*-
"""Pruebas de «Posponer» (Plazos y Correos por responder). Solo carpetas temporales.
Calendario de referencia: miércoles 2 de diciembre de 2026; el martes 8 de diciembre es festivo."""
import datetime as dt
import os
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "engine"))
sys.path.insert(0, AQUI)
import plazos as pz  # noqa: E402
import posponer as pp  # noqa: E402
import respuestas as rs  # noqa: E402
from test_correos import HOY, BaseC, f, msj  # noqa: E402
from test_vigilancia import BaseV  # noqa: E402

D = dt.date
MIE = D(2026, 12, 2)


class TestFechas(unittest.TestCase):
    def test_opciones_basicas(self):
        self.assertEqual(pp.fecha_regreso("manana", hoy=MIE), (D(2026, 12, 3), False))
        self.assertEqual(pp.fecha_regreso("3habiles", hoy=MIE), (D(2026, 12, 7), False))
        self.assertEqual(pp.fecha_regreso("lunes", hoy=MIE), (D(2026, 12, 7), False))

    def test_saltan_fin_de_semana_y_festivo(self):
        vie = D(2026, 12, 4)
        self.assertEqual(pp.fecha_regreso("manana", hoy=vie)[0], D(2026, 12, 7))
        self.assertEqual(pp.fecha_regreso("3habiles", hoy=vie)[0], D(2026, 12, 10))      # el 8 es festivo

    def test_lunes_festivo_pasa_al_siguiente_habil(self):
        lunes = pp.proximo_lunes(D(2027, 1, 6))                                         # el 11 de enero es festivo
        self.assertEqual(lunes, D(2027, 1, 12))
        self.assertTrue(pz.es_habil(lunes))

    def test_fecha_elegida_y_errores(self):
        self.assertEqual(pp.fecha_regreso(hasta="2026-12-15", hoy=MIE), (D(2026, 12, 15), False))
        for mala in ("2026-12-02", "2026-11-30", "no-es-fecha", "2028-01-01"):
            with self.assertRaises(ValueError):
                pp.fecha_regreso(hasta=mala, hoy=MIE)
        with self.assertRaises(ValueError):
            pp.fecha_regreso("nunca", hoy=MIE)

    def test_limite_de_un_plazo(self):
        self.assertEqual(pp.limite_plazo(D(2026, 12, 10), MIE), (D(2026, 12, 9), None))
        self.assertEqual(pp.limite_plazo(D(2026, 12, 9), MIE)[0], D(2026, 12, 7))      # salta el festivo del 8
        self.assertIsNone(pp.limite_plazo(MIE, MIE)[0])                                 # vence hoy
        self.assertIsNone(pp.limite_plazo(D(2026, 12, 3), MIE)[0])                      # vence el próximo hábil
        self.assertEqual(pp.limite_plazo(D(2026, 11, 30), MIE)[0], D(2026, 12, 7))     # vencido: máx. 3 hábiles
        self.assertEqual(pp.fecha_regreso(hasta="2026-12-15", hoy=MIE, limite=D(2026, 12, 9)), (D(2026, 12, 9), True))

    def test_veces_y_reanudar(self):
        ent = {}
        pp.posponer(ent, "a", D(2026, 12, 3))
        pp.posponer(ent, "a", D(2026, 12, 7))
        self.assertEqual(ent["a"]["veces"], 2)
        self.assertTrue(pp.vigente(ent["a"], MIE))
        pp.reanudar(ent, "a")
        self.assertFalse(pp.vigente(ent["a"], MIE))
        self.assertEqual(pp.info(ent["a"], MIE)["veces_pospuesto"], 2)


class TestPlazoPospuesto(BaseV):
    def plazo(self, cfg, fecha):
        pz.recibir_fuentes(cfg, "calendario", [{"id": "ev1", "titulo": "Entrega informe", "calendario": "Trabajo",
                                                "inicio": "%sT08:00:00-05:00" % fecha}])
        return pz.listar(cfg, None, MIE)[0]

    def test_se_oculta_y_vuelve_el_dia_indicado(self):
        cfg = self.cfgv()
        p = self.plazo(cfg, "2026-12-10")
        self.assertTrue(p["posponible"])
        r = pz.marcar(cfg, p["id"], "posponer", opcion="3habiles", hoy=MIE)
        self.assertEqual((r["hasta"], r["recortado"], r["veces"]), ("2026-12-07", False, 1))
        q = pz.listar(cfg, None, MIE)[0]
        self.assertEqual((q["estado"], q["pospuesto"]), ("pospuesto", True))
        res = pz.resumen(cfg, None, MIE)
        self.assertEqual((res["pendientes"], res["pospuestos"], res["urgentes"]), (0, 1, []))
        lunes = D(2026, 12, 7)
        q = pz.listar(cfg, None, lunes)[0]
        self.assertEqual((q["pospuesto"], q["vuelve_hoy"], q["estado"]), (False, True, "pendiente"))
        self.assertEqual((pz.resumen(cfg, None, lunes)["pendientes"], pz.resumen(cfg, None, lunes)["vuelven_hoy"]), (1, 1))

    def test_nunca_pasa_del_dia_habil_anterior_al_vencimiento(self):
        cfg = self.cfgv()
        p = self.plazo(cfg, "2026-12-10")
        r = pz.marcar(cfg, p["id"], "posponer", hasta="2026-12-20", hoy=MIE)
        self.assertEqual((r["hasta"], r["recortado"]), ("2026-12-09", True))

    def test_lo_que_vence_ya_no_se_pospone(self):
        cfg = self.cfgv()
        p = self.plazo(cfg, "2026-12-03")
        self.assertFalse(p["posponible"])
        self.assertIn("error", pz.marcar(cfg, p["id"], "posponer", opcion="manana", hoy=MIE))
        self.assertIn("error", pz.marcar(cfg, "no-existe", "posponer", opcion="manana", hoy=MIE))

    def test_reanudar_hecho_y_contador(self):
        cfg = self.cfgv()
        p = self.plazo(cfg, "2026-12-10")
        pz.marcar(cfg, p["id"], "posponer", opcion="manana", hoy=MIE)
        pz.marcar(cfg, p["id"], "reanudar", hoy=MIE)
        q = pz.listar(cfg, None, MIE)[0]
        self.assertEqual((q["pospuesto"], q["veces_pospuesto"]), (False, 1))
        pz.marcar(cfg, p["id"], "posponer", opcion="manana", hoy=MIE)
        self.assertEqual(pz.listar(cfg, None, MIE)[0]["veces_pospuesto"], 2)
        pz.marcar(cfg, p["id"], "hecho", hoy=MIE)                       # hecho anula el pospuesto
        q = pz.listar(cfg, None, MIE)[0]
        self.assertEqual((q["estado"], q["pospuesto"]), ("hecho", False))


class TestCorreoPospuesto(BaseC):
    def test_se_oculta_y_vuelve(self):
        cfg = self.cargar([msj(1, "Consulta", "Ana <ana@x.co>", f(2026, 11, 26))])
        c = rs.listar(cfg, HOY)[0]
        r = rs.marcar(cfg, c["id"], "posponer", opcion="manana", hoy=HOY)
        self.assertEqual(r["hasta"], "2026-12-02")
        self.assertEqual(rs.listar(cfg, HOY), [])
        res = rs.resumen(cfg, HOY)
        self.assertEqual((res["pendientes"], res["atrasados"], res["pospuestos"]), (0, 0, 1))
        t = rs.listar(cfg, HOY, incluir_resueltos=True)[0]
        self.assertEqual((t["estado"], t["por_que"]), ("pospuesto", "lo pospusiste"))
        v = rs.listar(cfg, MIE)[0]
        self.assertEqual((v["estado"], v["vuelve_hoy"]), ("pendiente", True))

    def test_mensaje_nuevo_lo_devuelve_antes(self):
        bandeja = [msj(1, "Consulta", "Ana <ana@x.co>", f(2026, 11, 26))]
        cfg = self.cargar(bandeja)
        c = rs.listar(cfg, HOY)[0]
        rs.marcar(cfg, c["id"], "posponer", opcion="lunes", hoy=HOY)
        self.assertEqual(rs.listar(cfg, HOY), [])
        rs.recibir(cfg, {"bandeja": bandeja + [msj(2, "RE: Consulta", "Ana <ana@x.co>", f(2026, 11, 30))],
                         "enviados": [], "direcciones": ["usuario@organizacion.edu.co"]})
        v = rs.listar(cfg, HOY)
        self.assertEqual(len(v), 1)
        self.assertTrue(v[0]["nuevo_mensaje"])

    def test_resolver_anula_el_pospuesto(self):
        cfg = self.cargar([msj(1, "Consulta", "Ana <ana@x.co>", f(2026, 11, 26))])
        c = rs.listar(cfg, HOY)[0]
        rs.marcar(cfg, c["id"], "posponer", opcion="manana", hoy=HOY)
        rs.marcar(cfg, c["id"], "respondido")
        t = rs.listar(cfg, MIE, incluir_resueltos=True)[0]
        self.assertEqual((t["estado"], t["vuelve_hoy"]), ("respondido", False))
        self.assertIn("error", rs.marcar(cfg, c["id"], "posponer", opcion="manana", hoy=HOY))   # ya no está pendiente


if __name__ == "__main__":
    unittest.main(verbosity=2)
