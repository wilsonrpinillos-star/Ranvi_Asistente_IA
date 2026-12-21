# -*- coding: utf-8 -*-
"""Pruebas de plazos: días hábiles de Colombia, derechos de petición, fechas en el texto, correo y calendario."""
import datetime as dt
import os
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "engine"))
sys.path.insert(0, AQUI)
import plazos as pz  # noqa: E402
from test_vigilancia import BaseV  # noqa: E402

D = dt.date


class TestHabiles(unittest.TestCase):
    def test_festivos_2026(self):
        f = pz.festivos(2026)
        for d in [D(2026, 1, 1), D(2026, 1, 12), D(2026, 3, 23), D(2026, 4, 2), D(2026, 4, 3), D(2026, 5, 1), D(2026, 5, 18),
                  D(2026, 6, 8), D(2026, 6, 15), D(2026, 6, 29), D(2026, 7, 20), D(2026, 8, 7), D(2026, 8, 17),
                  D(2026, 10, 12), D(2026, 11, 2), D(2026, 11, 16), D(2026, 12, 8), D(2026, 12, 25)]:
            self.assertIn(d, f, d)
        self.assertEqual(len(f), 18)

    def test_pascua(self):
        self.assertEqual(pz.pascua(2026), D(2026, 4, 5))
        self.assertEqual(pz.pascua(2027), D(2027, 3, 28))

    def test_quince_habiles_saltan_fin_de_semana_y_festivo(self):
        # llega el martes 3 de noviembre de 2026; el 16 es festivo (Independencia de Cartagena)
        self.assertEqual(pz.sumar_habiles(D(2026, 11, 3), 15), D(2026, 11, 25))

    def test_habiles_restantes(self):
        self.assertEqual(pz.habiles_hasta(D(2026, 11, 27), D(2026, 11, 30)), 1)     # viernes → lunes
        self.assertEqual(pz.habiles_hasta(D(2026, 11, 30), D(2026, 11, 30)), 0)
        self.assertLess(pz.habiles_hasta(D(2026, 12, 2), D(2026, 11, 30)), 0)


class TestDetectar(unittest.TestCase):
    base = D(2026, 11, 3)

    def tipos(self, texto, titulo=""):
        return [(p["tipo"], p["fecha"]) for p in pz.detectar(texto, self.base, titulo)]

    def test_derecho_de_peticion_general(self):
        r = self.tipos("En ejercicio del derecho de petición consagrado en el artículo 23 solicito que se revise mi caso.")
        self.assertIn(("peticion", D(2026, 11, 25)), r)

    def test_peticion_de_informacion_son_diez_dias(self):
        r = pz.detectar("Derecho de petición: solicitud de información sobre el programa.", self.base)
        self.assertEqual(r[0]["fecha"], pz.sumar_habiles(self.base, 10))

    def test_peticion_consulta_son_treinta(self):
        r = pz.detectar("Derecho de petición. Elevo consulta sobre la aplicación del acuerdo.", self.base)
        self.assertEqual(r[0]["fecha"], pz.sumar_habiles(self.base, 30))

    def test_respuesta_a_peticion_no_es_un_plazo(self):
        self.assertEqual(pz.detectar("Se da respuesta al derecho de petición radicado.", self.base, "Respuesta derecho de petición"), [])

    def test_fecha_explicita_a_mas_tardar(self):
        self.assertIn(("explicito", D(2026, 12, 4)), self.tipos("Favor remitir el informe a más tardar el 4 de diciembre de 2026."))

    def test_fecha_numerica_y_sin_anio(self):
        self.assertIn(("explicito", D(2026, 11, 20)), self.tipos("Fecha límite: 20/11/2026"))
        self.assertIn(("explicito", D(2026, 11, 28)), self.tipos("El plazo vence el 28 de noviembre."))

    def test_plazo_relativo_en_habiles(self):
        self.assertIn(("relativo", pz.sumar_habiles(self.base, 5)), self.tipos("Debe responder dentro de los cinco (5) días hábiles siguientes."))

    def test_plazo_relativo_calendario(self):
        self.assertIn(("relativo", self.base + dt.timedelta(days=10)), self.tipos("en un término de 10 días calendario"))

    def test_texto_sin_plazos(self):
        self.assertEqual(pz.detectar("Acta de la reunión del comité. Se aprobó el plan.", self.base), [])


class TestFuentes(BaseV):
    def test_correo_y_calendario_dan_plazos(self):
        cfg = self.cfgv()
        hoy = D(2026, 11, 26)
        pz.recibir_fuentes(cfg, "correo", [{"id": "<m1@x>", "asunto": "Informe de avance", "de": "rectoria@u.edu.co",
                                            "cuenta": "Institucional", "fecha": "2026-11-25T09:00:00-05:00",
                                            "texto": "Por favor envíe el informe a más tardar el 2 de diciembre."}])
        pz.recibir_fuentes(cfg, "calendario", [{"id": "ev1", "titulo": "Entrega documento maestro", "calendario": "Trabajo",
                                                "inicio": "2026-11-30T08:00:00-05:00", "notas": ""},
                                               {"id": "ev2", "titulo": "Almuerzo", "calendario": "Personal",
                                                "inicio": "2026-11-28T12:00:00-05:00", "notas": ""}])
        lista = pz.listar(cfg, None, hoy)
        fuentes = {(p["fuente"], p["fecha"]) for p in lista}
        self.assertIn(("correo", "2026-12-02"), fuentes)
        self.assertIn(("calendario", "2026-11-30"), fuentes)
        self.assertNotIn(("calendario", "2026-11-28"), fuentes)      # un almuerzo no es una tarea

    def test_plazo_que_llega_por_asunto_sin_esperar_al_lunes(self):
        cfg = self.cfgv()
        bandeja = [{"id": "1", "asunto": "Plazo: entrega del informe 15 de diciembre", "de": "Ana", "cuenta": "U", "fecha": "2026-12-08T09:00:00"},
                   {"id": "2", "asunto": "Reunión de equipo", "de": "Ana", "cuenta": "U", "fecha": "2026-12-08T09:30:00"},
                   {"id": "3", "asunto": "Entrega pendiente (sin fecha)", "de": "Luis", "cuenta": "U", "fecha": "2026-12-08T10:00:00"}]
        self.assertEqual(pz.recibir_asuntos(cfg, bandeja, D(2026, 12, 8))["con_plazo_en_asunto"], 2)     # los que traen palabra de plazo
        lista = pz.listar(cfg, None, D(2026, 12, 8))
        self.assertEqual([(p["fecha"], p["fuente"]) for p in lista], [("2026-12-15", "correo")])       # solo el que trae fecha
        # el lunes llega el cuerpo completo del mismo correo: no se duplica
        pz.recibir_fuentes(cfg, "correo", [{"id": "1", "asunto": bandeja[0]["asunto"], "de": "Ana", "cuenta": "U",
                                            "fecha": "2026-12-08T09:00:00", "texto": "Fecha límite: 15 de diciembre de 2026."}])
        self.assertEqual(len(pz.listar(cfg, None, D(2026, 12, 8))), 1)
        # a los 45 días se olvida
        pz.recibir_asuntos(cfg, [], D(2027, 2, 1))
        self.assertEqual(pz.estado(cfg)["correo_asunto"], [])

    def test_proceso_por_regla(self):
        cfg = self.cfgv()
        pz.recibir_fuentes(cfg, "calendario", [
            {"id": "a", "titulo": "Entrega informe PROG", "calendario": "Trabajo", "inicio": "2026-11-30T08:00:00-05:00"},
            {"id": "b", "titulo": "Entrega informe de nada conocido", "calendario": "Trabajo", "inicio": "2026-11-30T09:00:00-05:00"}])
        por = {p["titulo"]: p["proceso"] for p in pz.listar(cfg, None, D(2026, 11, 26))}
        self.assertEqual(por["Entrega informe PROG"], "PROG")
        self.assertEqual(por["Entrega informe de nada conocido"], "")

    def test_hecho_y_descartado(self):
        cfg = self.cfgv()
        pz.recibir_fuentes(cfg, "calendario", [{"id": "ev1", "titulo": "Entrega informe", "calendario": "Trabajo",
                                                "inicio": "2026-11-30T08:00:00-05:00"}])
        hoy = D(2026, 11, 26)
        p = pz.listar(cfg, None, hoy)[0]
        pz.marcar(cfg, p["id"], "hecho")
        self.assertTrue(pz.listar(cfg, None, hoy)[0]["hecho"])
        self.assertEqual(pz.resumen(cfg, None, hoy)["pendientes"], 0)
        pz.marcar(cfg, p["id"], "descartar")
        self.assertEqual(pz.listar(cfg, None, hoy), [])

    def test_documentos_de_la_carpeta(self):
        self.mk("Organizacion/Comunicaciones/Derecho de peticion Juan.txt",
                "Derecho de petición: solicito información del programa.".encode("utf8"))
        self.mk("Organizacion/Comunicaciones/Circular.txt", "Remitir a más tardar el 15 de diciembre de 2026.".encode("utf8"))
        cfg = self.cfgv()
        esc = pz.Escaner(cfg)
        esc._recorrer()
        lista = pz.listar(cfg, esc, D(2026, 12, 1), dias_vencidos=100000)
        titulos = {p["titulo"] for p in lista}
        self.assertIn("Circular.txt", titulos)
        self.assertIn("Derecho de peticion Juan.txt", titulos)
        # la segunda vez no vuelve a leer lo que no cambió
        antes = dict(esc.cache)
        esc._recorrer()
        self.assertEqual(antes.keys(), esc.cache.keys())


if __name__ == "__main__":
    unittest.main(verbosity=2)
