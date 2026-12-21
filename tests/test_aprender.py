# -*- coding: utf-8 -*-
"""Pruebas de «aprender de tus acciones» y la comprobación de reglas (Ajustes y reglas, fase 4)."""
import datetime as dt
import json
import os
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "engine"))
sys.path.insert(0, AQUI)
import aprender as ap  # noqa: E402
import configuracion as cf  # noqa: E402
import editor_reglas as er  # noqa: E402
import respuestas as rs  # noqa: E402
from test_ajustes import BaseAj  # noqa: E402

PROG = "Organizacion/01._Gestion_Area/05._PROG"


class TestComprobar(BaseAj):
    def avisos(self, cfg, **kw):
        return [(a["tipo"], a["regla"]) for a in ap.comprobar(cfg, [], **kw)["avisos"]]

    def test_regla_tapada_y_palabra_tapada(self):
        cfg = self.cfg_en_disco()
        n = len(cfg.data["reglas"])
        er.guardar(cfg, {"nombre": "Informes PROG", "palabras": "informe prog", "destino": "Personal", "posicion": n})
        er.guardar(cfg, {"nombre": "Mixta", "palabras": "prog, presupuesto casa", "destino": "Personal/Finanzas",
                         "posicion": n + 1})
        av = self.avisos(cfg)
        self.assertIn(("tapada", "Informes PROG"), av)                          # «PROG» siempre gana antes
        self.assertIn(("palabra", "Mixta"), av)
        er.mover(cfg, "Informes PROG", -1)
        for _ in range(n + 2):
            er.mover(cfg, "Informes PROG", -1)
        self.assertNotIn(("tapada", "Informes PROG"), self.avisos(cfg))           # subida: ya gana

    def test_misma_carpeta_y_destino_no_permitido(self):
        cfg = self.cfg_en_disco()
        er.guardar(cfg, {"nombre": "Encuestas PROG", "palabras": "encuesta prog", "destino": PROG})
        cfg.data["reglas"].append({"nombre": "Mala", "patron": "zzzmala", "destino": "../fuera"})
        cf.recargar(cfg, cfg.data)
        av = ap.comprobar(cfg, [])["avisos"]
        self.assertEqual((av[0]["tipo"], av[0]["regla"], av[0]["nivel"]), ("destino", "Mala", "alto"))
        self.assertIn(("misma_carpeta", "Encuestas PROG"), [(a["tipo"], a["regla"]) for a in av])

    def _lote(self, cfg, dia, nombre, carpeta):
        os.makedirs(cfg.dir_registro, exist_ok=True)
        lid = "lote_%s_120000" % dia.replace("-", "")
        with open(os.path.join(cfg.dir_registro, lid + ".json"), "w", encoding="utf8") as fh:
            json.dump({"id": lid, "fecha": dia + " 12:00:00", "estado": "aplicado",
                       "items": [{"origen": "descargas", "src": "/x/" + nombre, "dst": "/d/" + nombre,
                                  "dst_rel": carpeta + "/" + nombre}]}, fh)

    def test_uso_y_reglas_sin_uso(self):
        cfg = self.cfg_en_disco()
        hoy = dt.date(2026, 12, 3)
        self.assertEqual(ap.uso_reglas(cfg)["desde"], None)
        self.assertNotIn("sin_uso", [a[0] for a in self.avisos(cfg, hoy=hoy)])  # sin historial: nada que sugerir
        self._lote(cfg, "2026-08-01", "Informe PROG.docx", PROG)
        self._lote(cfg, "2026-11-20", "Cuestionario_prog.pdf", PROG)
        u = ap.uso_reglas(cfg)
        self.assertEqual((u["desde"], u["uso"]["PROG"]), ("2026-08-01", {"n": 2, "ultima": "2026-11-20"}))
        sin_uso = {a[1] for a in self.avisos(cfg, hoy=hoy) if a[0] == "sin_uso"}
        self.assertIn("Doctorado", sin_uso)
        self.assertNotIn("PROG", sin_uso)
        cf.cambiar(cfg, {"aprender.dias_sin_uso": 0})
        self.assertNotIn("sin_uso", [a[0] for a in self.avisos(cfg, hoy=hoy)])


class TestProponer(BaseAj):
    def test_palabras_sugeridas(self):
        self.assertEqual(ap.palabras_sugeridas("2026-12-03_Informe_PROG_v2.docx"), "informe prog")
        self.assertEqual(ap.palabras_sugeridas("Acta de grado Juan Pérez.pdf"), "acta de grado")
        self.assertEqual(ap.palabras_sugeridas("IMG_2034.jpg"), "")

    def test_propone_solo_lo_nuevo_y_crea(self):
        cfg = self.cfg_en_disco()
        p = ap.proponer(cfg, [{"nombre": "Presupuesto_casa_2027.xlsx", "destino": "Personal/Finanzas"},
                              {"nombre": "Informe PROG.docx", "destino": PROG},        # ya lo manda la regla
                              {"nombre": "Presupuesto casa 2028.xlsx", "destino": "Personal/Finanzas"},  # repetida
                              {"nombre": "Algo.pdf", "destino": "/etc"}])["propuestas"]
        self.assertEqual([(x["palabras"], x["destino"]) for x in p], [("presupuesto casa", "Personal/Finanzas")])
        r = ap.crear(cfg, [{"palabras": "presupuesto casa", "destino": "Personal/Finanzas"}])
        self.assertEqual(r["creadas"], ["Tu regla: presupuesto casa"])
        self.assertEqual(er.probar(cfg, "Presupuesto_casa_2029.xlsx")["gana"], "Tu regla: presupuesto casa")
        self.assertEqual(ap.crear(cfg, [{"palabras": "presupuesto casa", "destino": "Personal/Finanzas"}])["creadas"],
                         ["Tu regla: presupuesto casa (2)"])
        cf.cambiar(cfg, {"aprender.proponer_reglas": False})
        self.assertEqual(ap.proponer(cfg, [{"nombre": "Viaje Cartagena.pdf", "destino": "Personal"}])["propuestas"], [])


class TestRemitentes(BaseAj):
    def test_pregunta_desde_la_segunda_vez_e_ignora(self):
        cfg = self.cfg_en_disco()
        c = {"direccion": "maria.lopez@ejemplo.org", "remitente": "María López"}
        e = rs.estado(cfg)
        e["no_requiere_de"]["maria.lopez@ejemplo.org"] = 1
        self.assertIsNone(rs._sugerir_ignorar(cfg, e, c))
        e["no_requiere_de"]["maria.lopez@ejemplo.org"] = 2
        self.assertEqual(rs._sugerir_ignorar(cfg, e, c)["veces"], 2)
        self.assertFalse(rs.es_automatico("María López <maria.lopez@ejemplo.org>", "Novedades", rs.config(cfg)))
        self.assertTrue(rs.aprender_remitente(cfg, "maria.lopez@ejemplo.org", "ignorar")["ok"])
        self.assertIn("maria.lopez@ejemplo.org", cf.valor(cfg, "correos_por_responder.ignorar_remitentes"))
        self.assertTrue(rs.es_automatico("María López <maria.lopez@ejemplo.org>", "Novedades", rs.config(cfg)))
        self.assertIsNone(rs._sugerir_ignorar(cfg, rs.estado(cfg), c))         # ya ignorado: no vuelve a preguntar

    def test_no_preguntar_mas(self):
        cfg = self.cfg_en_disco()
        c = {"direccion": "jefe@ejemplo.org", "remitente": "Jefe"}
        self.assertTrue(rs.aprender_remitente(cfg, "jefe@ejemplo.org", "no_preguntar")["ok"])
        e = rs.estado(cfg)
        e["no_requiere_de"]["jefe@ejemplo.org"] = 5
        self.assertIsNone(rs._sugerir_ignorar(cfg, e, c))
        self.assertNotIn("jefe@ejemplo.org", cf.valor(cfg, "correos_por_responder.ignorar_remitentes"))
        self.assertIn("error", rs.aprender_remitente(cfg, "", "ignorar"))


if __name__ == "__main__":
    unittest.main()
