# -*- coding: utf-8 -*-
"""Autonomía por regla: se ofrece tras aciertos seguidos, solo se mueve lo autorizado y nada más. Carpetas temporales."""
import copy
import datetime as dt
import json
import os
import sys
import time
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "engine"))
sys.path.insert(0, AQUI)
import autonomia as au  # noqa: E402
import ranvi_core as oc  # noqa: E402
from test_vigilancia import BaseV  # noqa: E402


class TestAutonomia(BaseV):
    def cfg_a(self):
        d = copy.deepcopy(self.data)
        d["estado_vigilancia"] = os.path.join(self.tmp, "estado", "vig.json")
        d["vigilancia"] = {"activa": True, "min_archivos": 1, "horas_aviso": 4.0, "recordar_minutos": 60}
        return oc.Config(d, os.path.join(self.tmp, "reglas.json"))

    def tanda(self, cfg, nombres, hora, destino=None):
        """Descarga los archivos y los organiza como lo haría el usuario aceptando lo propuesto (o eligiendo otra carpeta)."""
        for n in nombres:
            self.mk(n, (n * 40).encode(), base=self.dl)
        filas = {f["nombre"]: f for f in oc.escanear(cfg, None)["filas"]}
        items = [{"origen": "descargas", "nombre": n, "destino": destino or filas[n]["destino"], "nombre_final": n} for n in nombres]
        r = oc.aplicar(cfg, items, ahora=dt.datetime(2026, 12, 1, hora, 0, 0))
        self.assertEqual(r["movidos"], len(nombres))

    def regla_prog(self, cfg):
        r = oc._regla(cfg, "Informe PROG 1.docx")
        self.assertIsNotNone(r, "el proyecto debe tener una regla para PROG")
        return r[0]

    def test_oferta_tras_cinco_aciertos_en_tres_tandas(self):
        cfg = self.cfg_a()
        nombre = self.regla_prog(cfg)
        self.tanda(cfg, ["Informe PROG 1.docx", "Informe PROG 2.docx"], 9)
        self.tanda(cfg, ["Informe PROG 3.docx", "Informe PROG 4.docx"], 10)
        self.assertEqual(au.panel(cfg)["ofertas"], [])                      # 4 aciertos: aún no
        self.tanda(cfg, ["Informe PROG 5.docx"], 11)                         # 5 aciertos seguidos en 3 tandas: se ofrece
        self.assertEqual([(o["regla"], o["racha"]) for o in au.panel(cfg)["ofertas"]], [(nombre, 5)])
        au.decidir(cfg, nombre, "no")
        self.assertEqual(au.panel(cfg)["ofertas"], [])                       # «No, gracias»: no se vuelve a ofrecer

    def test_cinco_en_una_sola_tanda_no_basta(self):
        cfg = self.cfg_a()
        self.tanda(cfg, ["Informe PROG %d.docx" % i for i in range(6)], 9)
        self.assertEqual(au.panel(cfg)["ofertas"], [])

    def test_mover_a_otra_carpeta_rompe_la_racha(self):
        cfg = self.cfg_a()
        for i, h in enumerate((9, 10, 11)):
            self.tanda(cfg, ["Informe PROG %d.docx" % (2 * i), "Informe PROG %d.docx" % (2 * i + 1)], h)
        self.assertEqual(len(au.panel(cfg)["ofertas"]), 1)
        self.tanda(cfg, ["Informe PROG 77.docx"], 12, destino="_Bandeja_de_entrada/Por_clasificar")     # tú lo llevaste a otra parte
        self.assertEqual(au.panel(cfg)["ofertas"], [])

    def preparar_autorizada(self):
        cfg = self.cfg_a()
        nombre = self.regla_prog(cfg)
        for i, h in enumerate((9, 10, 11)):
            self.tanda(cfg, ["Informe PROG %d.docx" % (2 * i), "Informe PROG %d.docx" % (2 * i + 1)], h)
        self.assertEqual(au.decidir(cfg, nombre, "si"), {"ok": True})
        return cfg, nombre

    def test_no_se_autoriza_sin_oferta_ni_con_reglas_inexistentes(self):
        cfg = self.cfg_a()
        self.assertIn("error", au.decidir(cfg, self.regla_prog(cfg), "si"))
        self.assertIn("error", au.decidir(cfg, "no existe", "si"))
        self.assertIn("error", au.decidir(cfg, self.regla_prog(cfg), "quizas"))

    def test_sin_autorizar_no_mueve_nada(self):
        cfg = self.cfg_a()
        self.mk("Informe PROG 90.docx", b"z" * 500, base=self.dl)
        self.assertEqual(au.ejecutar(cfg)["movidos"], 0)
        self.assertTrue(os.path.exists(os.path.join(self.dl, "Informe PROG 90.docx")))

    def test_autorizada_mueve_solo_archivos_nuevos_y_terminados(self):
        cfg, nombre = self.preparar_autorizada()
        self.mk("Informe PROG 90.docx", b"z" * 500, base=self.dl)                      # viejo: listo
        reciente = self.mk("Informe PROG 91.docx", b"y" * 500, base=self.dl, viejo=False)   # recién escrito: se está bajando
        self.mk("Receta de cocina.docx", b"r" * 500, base=self.dl)                     # no es de la regla
        r = au.ejecutar(cfg)
        self.assertEqual((r["movidos"], r["reglas"]), (1, {nombre: 1}))
        self.assertFalse(os.path.exists(os.path.join(self.dl, "Informe PROG 90.docx")))
        self.assertTrue(os.path.exists(reciente))
        self.assertTrue(os.path.exists(os.path.join(self.dl, "Receta de cocina.docx")))
        lote = [l for l in oc.listar_lotes(cfg) if l["id"] == r["lote"]][0]
        self.assertEqual(lote["tipo"], "automatico")
        self.assertTrue(oc.deshacer(cfg, r["lote"])["devueltos"] == 1)                 # se puede deshacer
        self.assertTrue(os.path.exists(os.path.join(self.dl, "Informe PROG 90.docx")))

    def test_respeta_dejar_aqui_pausa_y_cambios_de_regla(self):
        cfg, nombre = self.preparar_autorizada()
        p = self.mk("Informe PROG 92.docx", b"q" * 500, base=self.dl)
        import vigilancia as vg
        est = vg.cargar_estado(cfg)
        est["descartados"]["descargas/Informe PROG 92.docx|%d" % os.lstat(p).st_ino] = time.time()
        vg.guardar_estado(cfg, est)
        self.assertEqual(au.ejecutar(cfg)["movidos"], 0)                               # «Dejar aquí»
        est["descartados"] = {}
        vg.guardar_estado(cfg, est)
        self.assertEqual(au.ejecutar(cfg, activa=False)["movidos"], 0)                 # «No molestar»
        cfg.vig["activa"] = False
        self.assertEqual(au.ejecutar(cfg)["movidos"], 0)                               # vigilancia en pausa
        cfg.vig["activa"] = True
        for r in cfg.data["reglas"]:                                                   # la regla cambió: hay que volver a autorizar
            if r["nombre"] == nombre:
                r["patron"] = r["patron"] + "|otra_cosa"
        self.assertEqual(au.ejecutar(cfg)["movidos"], 0)
        self.assertFalse(au.panel(cfg)["autorizadas"][0]["vigente"])

    def test_quitar_apaga_y_no_vuelve_a_ofrecer(self):
        cfg, nombre = self.preparar_autorizada()
        self.assertEqual(au.decidir(cfg, nombre, "quitar"), {"ok": True})
        p = au.panel(cfg)
        self.assertEqual((p["ofertas"], p["autorizadas"]), ([], []))
        self.mk("Informe PROG 93.docx", b"w" * 500, base=self.dl)
        self.assertEqual(au.ejecutar(cfg)["movidos"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
