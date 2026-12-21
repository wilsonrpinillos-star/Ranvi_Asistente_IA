# -*- coding: utf-8 -*-
"""Festivos por país: fechas conocidas de 2026 y la elección del país para los días hábiles."""
import datetime as dt
import os
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "engine"))
import festivos as fv  # noqa: E402
import plazos as pz  # noqa: E402

D = dt.date


class TestFestivos(unittest.TestCase):
    def tearDown(self):
        pz.fijar_pais("CO")

    def test_colombia_2026(self):
        f = fv.festivos("CO", 2026)
        for d in (D(2026, 1, 12), D(2026, 4, 2), D(2026, 4, 3), D(2026, 7, 20), D(2026, 8, 7), D(2026, 12, 8), D(2026, 12, 25)):
            self.assertIn(d, f, d)

    def test_estados_unidos_2026(self):
        f = fv.festivos("US", 2026)
        for d in (D(2026, 1, 1), D(2026, 1, 19), D(2026, 2, 16), D(2026, 5, 25), D(2026, 6, 19), D(2026, 7, 3),   # 4 de julio es sábado
                  D(2026, 9, 7), D(2026, 10, 12), D(2026, 11, 11), D(2026, 11, 26), D(2026, 12, 25)):
            self.assertIn(d, f, d)
        self.assertNotIn(D(2026, 7, 4), f)                      # se observa el viernes
        self.assertNotIn(D(2019, 6, 19), fv.festivos("US", 2019))   # Juneteenth empezó en 2021

    def test_mexico_2026_y_el_cambio_de_gobierno(self):
        f = fv.festivos("MX", 2026)
        for d in (D(2026, 1, 1), D(2026, 2, 2), D(2026, 3, 16), D(2026, 5, 1), D(2026, 9, 16), D(2026, 11, 16), D(2026, 12, 25)):
            self.assertIn(d, f, d)
        self.assertIn(D(2024, 10, 1), fv.festivos("MX", 2024))
        self.assertIn(D(2030, 10, 1), fv.festivos("MX", 2030))
        self.assertNotIn(D(2026, 10, 1), f)

    def test_espana_2026(self):
        f = fv.festivos("ES", 2026)
        for d in (D(2026, 1, 1), D(2026, 1, 6), D(2026, 4, 3), D(2026, 5, 1), D(2026, 8, 15), D(2026, 10, 12), D(2026, 12, 8)):
            self.assertIn(d, f, d)

    def test_sin_festivos_y_pais_desconocido(self):
        self.assertEqual(fv.festivos("ninguno", 2026), set())
        self.assertEqual(fv.festivos("XX", 2026), set())

    def test_el_pais_cambia_los_dias_habiles(self):
        navidad_hoy = D(2026, 7, 20)                              # festivo en Colombia, laborable en Estados Unidos
        pz.fijar_pais("CO")
        self.assertFalse(pz.es_habil(navidad_hoy))
        pz.fijar_pais("US")
        self.assertTrue(pz.es_habil(navidad_hoy))
        pz.fijar_pais("inventado")                                # un código raro no rompe nada: sin festivos
        self.assertTrue(pz.es_habil(navidad_hoy))

    def test_enesimo_dia(self):
        self.assertEqual(fv.enesimo_dia(2026, 5, 0, -1), D(2026, 5, 25))
        self.assertEqual(fv.enesimo_dia(2026, 12, 3, -1), D(2026, 12, 31))   # último jueves, mes que cierra el año
        self.assertEqual(fv.enesimo_dia(2026, 11, 3, 4), D(2026, 11, 26))


if __name__ == "__main__":
    unittest.main(verbosity=1)
