# -*- coding: utf-8 -*-
"""Pruebas de la capa de plataforma: datos, abrir/mostrar, búsqueda sin índice del sistema y energía. Corren en cualquier sistema."""
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "engine"))
import plataforma as pl  # noqa: E402
import ranvi_core as oc  # noqa: E402


def _leer(ruta):
    with open(ruta, encoding="utf8") as fh:                  # cerrado siempre: en Windows un archivo abierto impide borrar la carpeta temporal
        return fh.read()


class TestPlataforma(unittest.TestCase):
    def test_los_datos_se_pueden_fijar_con_una_variable(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.dict(os.environ, {"RANVI_DATOS": t}):
            self.assertEqual(pl.dir_datos(), os.path.abspath(t))

    def test_en_mac_se_conserva_la_carpeta_historica_si_ya_existe(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.dict(os.environ, {}, clear=False), \
                mock.patch.object(pl, "es_mac", return_value=True), mock.patch.object(pl, "es_windows", return_value=False), \
                mock.patch("os.path.expanduser", side_effect=lambda p: p.replace("~", t)):
            os.environ.pop("RANVI_DATOS", None)
            base = os.path.join(t, "Library", "Application Support")
            self.assertTrue(pl.dir_datos().endswith(pl.NOMBRE_APP))               # instalación nueva: nombre neutro
            os.makedirs(os.path.join(base, pl.NOMBRE_DATOS_HISTORICO))
            self.assertTrue(pl.dir_datos().endswith(pl.NOMBRE_DATOS_HISTORICO))   # ya instalada: no se migra nada

    def test_en_windows_los_datos_van_a_appdata(self):
        with mock.patch.object(pl, "es_mac", return_value=False), mock.patch.object(pl, "es_windows", return_value=True), \
                mock.patch.dict(os.environ, {"APPDATA": "C:\\Users\\x\\AppData\\Roaming"}):
            os.environ.pop("RANVI_DATOS", None)
            self.assertIn("AppData", pl.dir_datos())
            self.assertTrue(pl.dir_datos().endswith(pl.NOMBRE_APP))

    def test_las_rutas_internas_siempre_llevan_barra_normal(self):
        self.assertEqual(pl.logica("UCund/Plan/informe"), "UCund/Plan/informe")
        with mock.patch.object(pl.os, "sep", "\\"):
            self.assertEqual(pl.logica("Contratos\\2026\\a.pdf"), "Contratos/2026/a.pdf")

    def test_archivos_a_peticion_de_onedrive_en_windows_cuentan_como_nube(self):
        import limpieza as lim
        st = types.SimpleNamespace(st_file_attributes=0x00400000)
        self.assertTrue(lim.solo_en_nube("x", st))
        self.assertFalse(lim.solo_en_nube("x", types.SimpleNamespace(st_file_attributes=0x20)))
        self.assertTrue(lim.solo_en_nube("x", types.SimpleNamespace(st_flags=0x40000000)))

    def test_programas_y_scripts_nunca_se_abren(self):
        for ext in (".exe", ".bat", ".lnk", ".ps1", ".command", ".app", ".msi", ".scr", ".hta", ".reg"):
            self.assertIn(ext, pl.NO_SE_ABRE)
        for ext in (".pdf", ".docx", ".txt", ".png"):
            self.assertNotIn(ext, pl.NO_SE_ABRE)

    def test_energia_e_inactividad_devuelven_tipos_validos(self):
        self.assertIsInstance(pl.con_cargador(), bool)
        self.assertGreaterEqual(pl.segundos_inactivo(), 0.0)

    def test_sin_indice_del_sistema_la_busqueda_lee_los_documentos(self):
        with tempfile.TemporaryDirectory() as t:
            doc = os.path.join(t, "Documents")
            os.makedirs(os.path.join(doc, "Informes"))
            for nombre, texto in (("a.txt", "Informe de gestión del programa de Norte"), ("b.txt", "Otra cosa sin relación"),
                                  ("c.md", "norte y gestión")):
                with open(os.path.join(doc, "Informes", nombre), "w", encoding="utf8") as fh:
                    fh.write(texto)
            cfg = oc.Config({"raiz_documentos": doc, "origenes": {"descargas": os.path.join(t, "D")}, "raiz_usuario": t})
            leer = _leer
            with mock.patch.object(pl, "busca_con_indice_del_sistema", return_value=False):
                r = oc.buscar_contenido(cfg, "gestion norte", leer_texto=leer)
            self.assertEqual(sorted(x["nombre"] for x in r), ["a.txt", "c.md"])
            self.assertTrue(all("norte" in x["fragmento"].lower() or x["fragmento"] == "" for x in r))
            with mock.patch.object(pl, "busca_con_indice_del_sistema", return_value=False):
                self.assertEqual(oc.buscar_contenido(cfg, "gestion norte"), [])      # sin lector no inventa resultados

    def test_la_busqueda_sin_indice_no_sale_de_documentos(self):
        with tempfile.TemporaryDirectory() as t:
            doc = os.path.join(t, "Documents")
            os.makedirs(doc)
            fuera = os.path.join(t, "fuera.txt")
            with open(fuera, "w", encoding="utf8") as fh:
                fh.write("secreto norte")
            cfg = oc.Config({"raiz_documentos": doc, "origenes": {"descargas": os.path.join(t, "D")}, "raiz_usuario": t})
            with mock.patch.object(pl, "busca_con_indice_del_sistema", return_value=False):
                self.assertEqual(oc.buscar_contenido(cfg, "secreto norte", leer_texto=_leer), [])


if __name__ == "__main__":
    unittest.main(verbosity=1)
