# -*- coding: utf-8 -*-
"""Primer arranque: dónde nace la configuración, la migración única, la bienvenida y «Equipo» opcional."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "engine"))
sys.path.insert(0, AQUI)
import configuracion as cf  # noqa: E402
import servidor as sv  # noqa: E402
import test_seguridad as ts  # noqa: E402


class TestRutaDeReglas(unittest.TestCase):
    def entorno(self, datos, **extra):
        e = {"RANVI_DATOS": datos}
        e.update(extra)
        return mock.patch.dict(os.environ, e, clear=False)

    def setUp(self):
        for k in ("RANVI_REGLAS", "ORGANIZABCR_REGLAS", "RANVI_REGLAS_ANTIGUAS", "ORGANIZABCR_REGLAS_ANTIGUAS"):
            os.environ.pop(k, None)

    def test_la_primera_vez_nace_de_la_plantilla_neutra_y_sin_bienvenida_hecha(self):
        with tempfile.TemporaryDirectory() as t, self.entorno(t):
            r = sv.ruta_reglas()
            self.assertEqual(r, os.path.join(t, "reglas.json"))
            with open(r, encoding="utf8") as fh:
                d = json.load(fh)
            self.assertFalse(d.get("perfil", {}).get("configurado"))
            self.assertFalse(d["equipo"]["activo"])
            texto = json.dumps(d, ensure_ascii=False).lower()
            for personal in ("ucund" + "inamarca", "da" + "ya", "ranvi_" + "lab", "agente_" + "da"):      # partidas: el depurador de la publicación no las toca
                self.assertNotIn(personal, texto)

    def test_no_pisa_lo_que_la_persona_ya_configuro(self):
        with tempfile.TemporaryDirectory() as t, self.entorno(t):
            with open(os.path.join(t, "reglas.json"), "w", encoding="utf8") as fh:
                json.dump({"mio": 1}, fh)
            sv.ruta_reglas()
            with open(os.path.join(t, "reglas.json"), encoding="utf8") as fh:
                self.assertEqual(json.load(fh), {"mio": 1})

    def test_migra_una_sola_vez_la_configuracion_anterior_y_conserva_equipo(self):
        with tempfile.TemporaryDirectory() as t, tempfile.TemporaryDirectory() as o:
            vieja = os.path.join(o, "reglas.json")
            with open(vieja, "w", encoding="utf8") as fh:
                json.dump({"reglas": [], "agenda": {"trabajo": ["x"]}}, fh)
            with self.entorno(t, RANVI_REGLAS_ANTIGUAS=vieja):
                r = sv.ruta_reglas()
                with open(r, encoding="utf8") as fh:
                    d = json.load(fh)
                self.assertTrue(d["perfil"]["configurado"])                 # no vuelve a ver la bienvenida
                self.assertTrue(d["equipo"]["activo"])                      # y conserva «Equipo»
                self.assertEqual(d["agenda"]["trabajo"], ["x"])
                with open(vieja, "w", encoding="utf8") as fh:               # un cambio posterior en la vieja NO se vuelve a copiar
                    json.dump({"reglas": [], "agenda": {"trabajo": ["y"]}}, fh)
                sv.ruta_reglas()
                with open(r, encoding="utf8") as fh:
                    self.assertEqual(json.load(fh)["agenda"]["trabajo"], ["x"])

    def test_la_variable_de_desarrollo_manda(self):
        with tempfile.TemporaryDirectory() as t:
            fija = os.path.join(t, "otra.json")
            with open(fija, "w") as fh:
                fh.write("{}")
            with self.entorno(os.path.join(t, "datos"), RANVI_REGLAS=fija):
                self.assertEqual(sv.ruta_reglas(), fija)
                self.assertFalse(os.path.exists(os.path.join(t, "datos", "reglas.json")))


class TestPerfil(ts.TestServidor):
    def post(self, ruta, cuerpo):
        st, _, c = self.pedir("POST", ruta, cuerpo)
        return st, json.loads(c)

    def test_perfil_y_bienvenida(self):
        self.st.cfg.data["perfil"] = {}
        self.st.cfg.data.pop("equipo", None)
        st, p = self.post("/api/perfil", {})
        self.assertEqual(st, 200)
        self.assertFalse(p["configurado"])
        self.assertFalse(p["equipo_activo"])
        self.assertIn("CO", [x["id"] for x in p["paises"]])
        st, r = self.post("/api/perfil/guardar", {"perfil.pais": "US", "perfil.organizacion": "  Mi   empresa ",
                                                  "grupos.trabajo": "Oficina", "grupos.emprendimiento": "Casa", "equipo.activo": True})
        self.assertEqual(st, 200, r)
        self.assertTrue(r["configurado"])
        self.assertEqual(r["pais"], "US")
        self.assertEqual(r["organizacion"], "Mi empresa")
        self.assertEqual(r["grupos"], {"trabajo": "Oficina", "emprendimiento": "Casa"})
        self.assertTrue(r["equipo_activo"])
        import agenda as ag
        import plazos as pz
        self.assertEqual(ag.NOMBRES["trabajo"], "Oficina")
        pz.fijar_pais("CO")
        ag.NOMBRES.update({"trabajo": "Trabajo", "emprendimiento": "Emprendimiento"})

    def test_un_pais_o_grupo_no_valido_no_se_guarda(self):
        st, r = self.post("/api/perfil/guardar", {"perfil.pais": "Narnia"})
        self.assertEqual(st, 400)
        st, r = self.post("/api/perfil/guardar", {"grupos.trabajo": "   "})
        self.assertEqual(st, 400)

    def test_con_equipo_desactivado_agentica_no_responde(self):
        self.st.cfg.data["equipo"] = {"activo": False}
        st, r = self.post("/api/agentica", {})
        self.assertEqual(st, 400)
        self.assertIn("desactivado", r["error"])
        st, r = self.post("/api/agentica/aviso", {})
        self.assertEqual((st, r), (200, {}))

    def test_la_interfaz_trae_la_bienvenida_y_el_perfil(self):
        self.assertIn("perfil.js", self.st.estaticos)
        self.assertIn("/ui/perfil.js", self.st.html)
        self.assertIn("bienvenida", self.st.estaticos["perfil.js"][0])


if __name__ == "__main__":
    unittest.main(verbosity=1)
