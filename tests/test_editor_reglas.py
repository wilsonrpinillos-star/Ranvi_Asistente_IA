# -*- coding: utf-8 -*-
"""Pruebas del editor de reglas de Organizar (Ajustes y reglas, fase 3): crear, editar, activar, ordenar, quitar,
probar con un nombre de archivo y marcar destinos que no existen. Todo con copia en el historial."""
import json
import os
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "engine"))
sys.path.insert(0, AQUI)
import configuracion as cf  # noqa: E402
import editor_reglas as er  # noqa: E402
import ranvi_core as oc  # noqa: E402
from test_ajustes import BaseAj  # noqa: E402


class TestPalabras(unittest.TestCase):
    def test_palabras_a_patron_y_de_vuelta(self):
        p = er.patron_de("Plan_de mejora, Certificación, plan de mejora")
        self.assertEqual(p, "plan de mejora|certificacion")
        self.assertEqual(er.palabras_de(p), ["plan de mejora", "certificacion"])
        self.assertIsNone(er.palabras_de(r"\bprog\b|^res088"))                   # avanzado: se edita como patrón
        with self.assertRaises(ValueError):
            er.patron_de("ab, informe")                                          # muy corta

    def test_patrones_peligrosos_o_rotos(self):
        for malo in ("", ".*", "a|", "(sin cerrar", "x" * 500):
            with self.assertRaises(ValueError, msg=malo):
                er._validar_patron(malo)

    def test_las_reglas_base_son_validas(self):
        with open(os.path.join(AQUI, "fixtures", "reglas_prueba.json"), encoding="utf8") as fh:
            for r in json.load(fh)["reglas"]:
                er._validar_patron(r["patron"])


class TestEditor(BaseAj):
    def test_listar_marca_destinos_y_respeta_tildes(self):
        cfg = self.cfg_en_disco()
        l = {r["nombre"]: r for r in er.listar(cfg, ["_Bandeja_de_entrada/Imagenes_de_WhatsApp"])["reglas"]}
        m = l["Medición de impacto"]                                             # la carpeta real lleva tilde
        self.assertTrue(m["existe"])
        self.assertEqual(m["carpeta"], "Organizacion/01._Gestion_Area/02._Medición_Impacto")
        w = l["Imágenes de WhatsApp"]
        self.assertFalse(w["existe"])
        self.assertEqual(w["parecida"], "_Bandeja_de_entrada/Imagenes_de_WhatsApp")

    def test_crear_editar_y_aplicar_al_momento(self):
        cfg = self.cfg_en_disco()
        r = er.guardar(cfg, {"nombre": "Actas de grado", "palabras": "acta de grado, actas grado",
                             "destino": "Organizacion/Actas"})
        self.assertTrue(r["ok"], r)
        self.assertEqual((cfg.data["reglas"][0]["nombre"], cfg.data["reglas"][0]["origen"]), ("Actas de grado", "usuario"))
        self.assertEqual(oc._regla(cfg, "Acta_de_grado_2026.pdf")[0], "Actas de grado")   # ya clasifica
        self.assertIn("errores", er.guardar(cfg, {"nombre": "Actas de grado", "palabras": "otra cosa",
                                                   "destino": "Personal"}))           # nombre repetido
        r = er.guardar(cfg, {"nombre": "Actas", "palabras": "acta de grado", "destino": "Organizacion/Grados"},
                       original="Actas de grado")
        self.assertTrue(r["ok"], r)
        self.assertEqual([x["nombre"] for x in cfg.data["reglas"]].count("Actas de grado"), 0)
        with open(cfg.ruta, encoding="utf8") as fh:
            self.assertEqual(json.load(fh)["reglas"][0]["destino"], "Organizacion/Grados")
        self.assertIn("Reglas: editar «Actas de grado»", cf.historial(cfg)["copias"][0]["motivo"])

    def test_destino_no_permitido_o_fuera(self):
        cfg = self.cfg_en_disco()
        for mal in ("/etc", "../fuera", "Personal/Laboratorio/Aplicaciones/App"):
            r = er.guardar(cfg, {"nombre": "X", "palabras": "informe", "destino": mal})
            self.assertIn("destino", r.get("errores", {}), mal)

    def test_desactivar_base_y_no_quitarla(self):
        cfg = self.cfg_en_disco()
        self.assertEqual(oc._regla(cfg, "Informe PROG 2026.docx")[0], "PROG")
        self.assertTrue(er.activar(cfg, "PROG", False)["ok"])
        self.assertIsNone(oc._regla(cfg, "Informe PROG 2026.docx"))            # desactivada: ya no clasifica
        self.assertIn("error", er.quitar(cfg, "PROG"))                            # las base no se borran
        self.assertEqual(er.probar(cfg, "Informe PROG.docx")["coinciden"][0]["activa"], False)
        er.activar(cfg, "PROG", True)
        self.assertNotIn("activa", next(r for r in cfg.data["reglas"] if r["nombre"] == "PROG"))
        self.assertEqual(oc._regla(cfg, "Informe PROG 2026.docx")[0], "PROG")

    def test_orden_decide_cual_gana(self):
        cfg = self.cfg_en_disco()
        nombre = "Certificación: resoluciones de certificacion 2026.pdf"
        antes = er.probar(cfg, nombre)
        self.assertEqual(antes["gana"], "Certificación: resoluciones")
        self.assertGreaterEqual(len(antes["coinciden"]), 2)
        for _ in range(30):
            er.mover(cfg, "Certificación (general)", -1)
        self.assertEqual(er.probar(cfg, nombre)["gana"], "Certificación (general)")

    def test_quitar_regla_propia_y_probar_borrador(self):
        cfg = self.cfg_en_disco()
        er.guardar(cfg, {"nombre": "Mías", "palabras": "presupuesto casa", "destino": "Personal/Finanzas"})
        p = er.probar(cfg, "Presupuesto_casa_2027.xlsx", palabras="presupuesto casa")
        self.assertEqual((p["gana"], p["borrador"]), ("Mías", True))
        self.assertTrue(er.quitar(cfg, "Mías")["ok"])
        self.assertTrue(er.probar(cfg, "Presupuesto_casa_2027.xlsx")["sin_regla"])
        self.assertIn("error", er.probar(cfg, ""))


if __name__ == "__main__":
    unittest.main()
