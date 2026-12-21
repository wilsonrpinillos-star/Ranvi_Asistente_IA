# -*- coding: utf-8 -*-
"""Pruebas del panel de funciones: buscar en Documentos y soltar archivos sobre Ranvi. Solo carpetas temporales."""
import os
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "engine"))
sys.path.insert(0, AQUI)
import ranvi_core as oc  # noqa: E402
from test_core import Base  # noqa: E402


class TestBuscar(Base):
    def test_busca_por_palabras_sin_tildes(self):
        self.mk("Organizacion/01._Gestion_Area/05._PROG/Resolución PROG Norte.docx", b"a" * 900)
        self.mk("Organizacion/01._Gestion_Area/05._PROG/Otro.docx", b"b" * 900)
        r = oc.buscar(oc.Indice(self.cfg()), "resolucion norte")
        self.assertEqual(r[0]["nombre"], "Resolución PROG Norte.docx")
        self.assertNotIn("Otro.docx", [x["nombre"] for x in r])

    def test_encuentra_carpetas(self):
        self.mk("Organizacion/04._Certificacion/Informes Pares ENT/x.pdf", b"x" * 900)
        r = oc.buscar(oc.Indice(self.cfg()), "pares ent")
        self.assertIn("carpeta", [x["tipo"] for x in r])

    def test_consulta_vacia(self):
        self.assertEqual(oc.buscar(oc.Indice(self.cfg()), "  "), [])


class TestSoltar(Base):
    def test_propone_y_guarda_con_deshacer(self):
        p = self.mk("Informe PROG soltado.docx", b"s" * 700, base=self.dl)
        cfg = self.cfg()
        prop = oc.proponer_rutas(cfg, [p])[0]
        self.assertIn("PROG", prop["destino"])
        self.assertEqual(prop["confianza"], "alta")
        r = oc.aplicar_rutas(cfg, [{"ruta": p, "destino": prop["destino"], "nombre_final": prop["nombre_final"]}])
        self.assertEqual(r["movidos"], 1)
        self.assertFalse(os.path.exists(p))
        oc.deshacer(cfg, r["lote"])
        self.assertTrue(os.path.exists(p))

    def test_no_se_ve_repetido_de_si_mismo(self):
        p = self.mk("_Bandeja_de_entrada/Por_clasificar/Informe PROG suelto.docx", b"u" * 700)
        prop = oc.proponer_rutas(self.cfg(), [p])[0]
        self.assertNotEqual(prop["estado"], "identico")

    def test_rechaza_rutas_fuera_de_la_carpeta_personal_o_protegidas(self):
        cfg = self.cfg()
        self.assertIn("error", oc.proponer_rutas(cfg, ["/etc/hosts"])[0])
        self.assertIn("error", oc.proponer_rutas(cfg, ["relativa.txt"])[0])

    def test_no_sobrescribe(self):
        self.mk("Organizacion/01._Gestion_Area/05._PROG/Igual.docx", b"1" * 700)
        p = self.mk("Igual.docx", b"2" * 700, base=self.dl)
        r = oc.aplicar_rutas(self.cfg(), [{"ruta": p, "destino": "Organizacion/01._Gestion_Area/05._PROG"}])
        self.assertEqual(r["resultados"][0]["estado"], "omitido")
        self.assertTrue(os.path.exists(p))


if __name__ == "__main__":
    unittest.main(verbosity=2)
