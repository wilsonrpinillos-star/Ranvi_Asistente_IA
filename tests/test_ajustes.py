# -*- coding: utf-8 -*-
"""Pruebas de Ajustes y reglas (fase 1): esquema único, validación, confirmación, historial, recarga y valores
que antes estaban repetidos (ventana de Mail, jornada, días no hábiles propios, plazo de las tareas)."""
import datetime as dt
import json
import os
import sys
import time
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "engine"))
sys.path.insert(0, AQUI)
import configuracion as cf  # noqa: E402
import esperando as es  # noqa: E402
import limpieza as lim  # noqa: E402
import midia as md  # noqa: E402
import notas as nt  # noqa: E402
import plazos as pz  # noqa: E402
import ranvi_core as oc  # noqa: E402
import respuestas as rs  # noqa: E402
from test_vigilancia import BaseV  # noqa: E402


class BaseAj(BaseV):
    def cfg_en_disco(self):
        """Config con reglas.json real en la carpeta temporal (para historial y recarga)."""
        cfg = self.cfgv()
        with open(cfg.ruta, "w", encoding="utf8") as fh:
            json.dump(cfg.data, fh, ensure_ascii=False)
        cfg = oc.cargar_config(cfg.ruta)
        cf.aplicar(cfg)
        self.addCleanup(pz.fijar_dias_propios, set())
        return cfg


class TestEsquema(BaseAj):
    def test_cada_ajuste_tiene_seccion_y_defecto_valido(self):
        secciones = {s[0] for s in cf.SECCIONES}
        claves = [a["clave"] for a in cf.esquema()]
        self.assertEqual(len(claves), len(set(claves)))                          # ninguna clave repetida
        for a in cf.esquema():
            self.assertIn(a["seccion"], secciones, a["clave"])
            self.assertTrue(a["etiqueta"], a["clave"])
            if a["clave"] not in ("zonas_protegidas", "destinos_permitidos_en_zonas_protegidas", "ignorar_nombres",
                                  "ignorar_extensiones", "no_indexar"):
                cf.validar(a, cf._defecto(a))                                    # el recomendado es válido

    def test_defectos_salen_de_cada_modulo(self):
        cfg = self.cfgv()
        v = cf.valores(cfg)
        self.assertEqual(v["esperando_respuesta.dias_largo"], es.DEFECTO["dias_largo"])
        self.assertEqual(v["limpieza.mb_pesado"], lim.DEFECTO["mb_pesado"])
        self.assertEqual(v["notas.dias_tarea"], nt.DEFECTO["dias_tarea"])
        self.assertEqual(v["mi_dia.max_lo_primero"], md.DEFECTO["max_lo_primero"])
        self.assertEqual(v["correos_por_responder.ignorar_remitentes"],
                         cfg.data["correos_por_responder"]["ignorar_remitentes"])  # lo de reglas.json manda

    def test_valor_no_valido_en_el_archivo_usa_el_recomendado(self):
        cfg = self.cfgv()
        cfg.data["correo"] = {"ventana_dias": 99}
        self.assertEqual(cf.valor(cfg, "correo.ventana_dias"), 0)

    def test_pantalla_por_secciones(self):
        p = cf.pantalla(self.cfgv())
        self.assertEqual([s["id"] for s in p["secciones"]], [s[0] for s in cf.SECCIONES])
        a = next(x for s in p["secciones"] for x in s["ajustes"] if x["clave"] == "jornada.inicio")
        self.assertEqual((a["valor"], a["tipo"]), ("07:30", "hora"))


class TestCambiar(BaseAj):
    def test_valida_y_no_guarda_nada_si_algo_falla(self):
        cfg = self.cfg_en_disco()
        r = cf.cambiar(cfg, {"correo.ventana_dias": 1, "jornada.inicio": "25:00", "agenda_avisos.minutos_antes": 500})
        self.assertEqual(set(r["errores"]), {"jornada.inicio", "agenda_avisos.minutos_antes"})
        self.assertEqual(cf.valor(cfg, "correo.ventana_dias"), 0)
        self.assertIn("ajuste desconocido", cf.cambiar(cfg, {"no.existe": 1})["errores"]["no.existe"])
        self.assertIn("errores", cf.cambiar(cfg, {"jornada.dias": []}))
        self.assertIn("errores", cf.cambiar(cfg, {"jornada.fin": "07:00"}))       # antes del inicio

    def test_guarda_normaliza_y_aplica_al_momento(self):
        cfg = self.cfg_en_disco()
        r = cf.cambiar(cfg, {"jornada.inicio": "8:00", "jornada.dias": ["Viernes", "lunes"], "vigilancia.horas_aviso": "2,5",
                             "duplicados": "avisar"})
        self.assertTrue(r["ok"], r)
        self.assertEqual(cf.valor(cfg, "jornada.inicio"), "08:00")
        self.assertEqual(cf.valor(cfg, "jornada.dias"), ["lunes", "viernes"])
        self.assertEqual((cfg.vig["horas_aviso"], cfg.modo_dup), (2.5, "avisar"))   # atributos recalculados
        with open(cfg.ruta, encoding="utf8") as fh:
            self.assertEqual(json.load(fh)["jornada"]["inicio"], "08:00")

    def test_seguridad_pide_confirmacion(self):
        cfg = self.cfg_en_disco()
        nuevas = cf.valor(cfg, "zonas_protegidas") + ["Personal/Privado"]
        r = cf.cambiar(cfg, {"zonas_protegidas": nuevas})
        self.assertEqual(r["confirmar"], ["zonas_protegidas"])
        self.assertNotIn("Personal/Privado", cf.valor(cfg, "zonas_protegidas"))
        self.assertTrue(cf.cambiar(cfg, {"zonas_protegidas": nuevas}, confirmado=True)["ok"])
        self.assertIn("personal/privado", cfg.protegidas)

    def test_historial_y_volver_atras(self):
        cfg = self.cfg_en_disco()
        cf.cambiar(cfg, {"notas.dias_tarea": 5})
        time.sleep(1.1)
        cf.cambiar(cfg, {"notas.dias_tarea": 8})
        h = cf.historial(cfg)["copias"]
        self.assertGreaterEqual(len(h), 2)
        self.assertIn("notas.dias_tarea", h[0]["motivo"])
        self.assertTrue(cf.volver_a(cfg, h[0]["id"])["ok"])                     # la copia de antes del último cambio
        self.assertEqual(cf.valor(cfg, "notas.dias_tarea"), 5)
        self.assertIn("error", cf.volver_a(cfg, "../reglas.json"))

    def test_volver_a_lo_recomendado(self):
        cfg = self.cfg_en_disco()
        cf.cambiar(cfg, {"agenda_avisos.minutos_antes": 30, "agenda_avisos.resumen_lunes": False})
        self.assertTrue(cf.restaurar_seccion(cfg, "agenda")["ok"])
        self.assertEqual((cf.valor(cfg, "agenda_avisos.minutos_antes"), cf.valor(cfg, "agenda_avisos.resumen_lunes")),
                         (10, True))


class TestRecarga(BaseAj):
    def test_editado_a_mano_se_aplica_sin_reiniciar(self):
        cfg = self.cfg_en_disco()
        with open(cfg.ruta, encoding="utf8") as fh:
            d = json.load(fh)
        d["edad_minima_minutos"] = 30
        time.sleep(0.05)
        with open(cfg.ruta, "w", encoding="utf8") as fh:
            json.dump(d, fh)
        os.utime(cfg.ruta, (time.time() + 2, time.time() + 2))
        self.assertTrue(cf.recargar_si_cambio(cfg))
        self.assertEqual(cfg.edad_min, 30)
        self.assertIsNone(cf.recargar_si_cambio(cfg))                           # sin cambios: nada que hacer

    def test_archivo_roto_sigue_con_lo_anterior(self):
        cfg = self.cfg_en_disco()
        with open(cfg.ruta, "w", encoding="utf8") as fh:
            fh.write("{ roto")
        os.utime(cfg.ruta, (time.time() + 3, time.time() + 3))
        self.assertFalse(cf.recargar_si_cambio(cfg))
        self.assertIn("error", cfg.error_reglas)
        self.assertTrue(cfg.reglas)                                              # las reglas de antes siguen


class TestValoresUnificados(BaseAj):
    def test_dias_no_habiles_propios(self):
        cfg = self.cfg_en_disco()
        jue, vie, lun = dt.date(2026, 12, 17), dt.date(2026, 12, 18), dt.date(2026, 12, 21)
        self.assertTrue(cf.cambiar(cfg, {"jornada.dias_no_habiles": ["2026-12-17 a 2026-12-18"]})["ok"])
        self.assertFalse(pz.es_habil(jue) or pz.es_habil(vie))
        self.assertEqual(pz.sumar_habiles(dt.date(2026, 12, 16), 1), lun)        # salta el receso
        self.assertFalse(cf.dia_de_jornada(cfg, jue))
        self.assertIn("errores", cf.cambiar(cfg, {"jornada.dias_no_habiles": ["mañana"]}))

    def test_ventana_de_mail_configurable(self):
        cfg = self.cfg_en_disco()
        jue, lun = dt.date(2026, 12, 3), dt.date(2026, 12, 7)
        self.assertEqual((rs.inicio_ventana(jue, cfg), rs.inicio_ventana(lun, cfg)), (jue, dt.date(2026, 12, 4)))
        cf.cambiar(cfg, {"correo.ventana_dias": 1, "correo.ventana_lunes_dias": 2})
        self.assertEqual((rs.inicio_ventana(jue, cfg), rs.inicio_ventana(lun, cfg)),
                         (dt.date(2026, 12, 2), dt.date(2026, 12, 5)))

    def test_para_la_app(self):
        cfg = self.cfg_en_disco()
        a = cf.para_app(cfg, dt.datetime(2026, 12, 7, 9, 0))                    # lunes 9:00
        self.assertEqual((a["jornada_inicio_min"], a["jornada_fin_min"], a["correo_ventana_dias"], a["correo_dia_plazos"]),
                         (450, 1080, 3, 2))
        self.assertTrue(a["en_jornada"] and a["hoy_laborable"])
        self.assertFalse(cf.para_app(cfg, dt.datetime(2026, 12, 8, 9, 0))["hoy_laborable"])   # 8 dic: festivo
        self.assertFalse(cf.para_app(cfg, dt.datetime(2026, 12, 7, 19, 0))["en_jornada"])

    def test_mi_dia_usa_la_jornada(self):
        cfg = self.cfg_en_disco()
        cf.cambiar(cfg, {"jornada.inicio": "09:00"})
        self.assertEqual(md.config(cfg)["hora_aviso"], "09:00")
        r = md.aviso(cfg, None, dt.datetime(2026, 12, 7, 8, 30).astimezone())
        self.assertFalse(r["mostrar"])                                           # antes de la jornada


if __name__ == "__main__":
    unittest.main()
