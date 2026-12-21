# -*- coding: utf-8 -*-
"""Pruebas de «Limpieza de Documentos». Solo carpetas temporales: nada toca los Documentos reales."""
import datetime as dt
import os
import sys
import time
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "engine"))
sys.path.insert(0, AQUI)
import limpieza as lim  # noqa: E402
import ranvi_core as oc  # noqa: E402
from test_core import Base  # noqa: E402

DIA = 86400


class BaseL(Base):
    def setUp(self):
        super().setUp()
        self.data["estado_vigilancia"] = os.path.join(self.tmp, "estado", "vigilancia.json")
        self._orig = (lim.solo_en_nube, lim.calcular_hash, lim.ultimo_uso)
        self.hasheados = []

        def contar(p):
            self.hasheados.append(os.path.basename(p))
            return self._orig[1](p)
        lim.calcular_hash = contar
        lim.ultimo_uso = lambda rutas: {}

    def tearDown(self):
        lim.solo_en_nube, lim.calcular_hash, lim.ultimo_uso = self._orig
        super().tearDown()

    def mk(self, *a, **k):
        return os.path.realpath(super().mk(*a, **k))

    def mios(self):
        return sorted(x for x in self.hasheados if x in ("a.pdf", "b.pdf"))

    def analizar(self, cfg=None, dias=0):
        cfg = cfg or self.cfg()
        lim.Analizador(cfg).analizar(ahora=time.time() + dias * DIA)
        return cfg, lim.resultado(cfg)

    @staticmethod
    def grupos(res, cat):
        return [g for g in res["grupos"] if g["categoria"] == cat]


class TestDuplicados(BaseL):
    def test_duplicados_con_distinto_nombre(self):
        self.mk("Personal/Finanzas/Extracto marzo.pdf", b"extracto-marzo" * 300)
        self.mk("Personal/Viajes/scan_0042.pdf", b"extracto-marzo" * 300)
        _, res = self.analizar()
        g = self.grupos(res, "duplicados")
        self.assertEqual(len(g), 1)
        acciones = {i["rel"]: (i["accion"], i["destino"]) for i in g[0]["items"]}
        self.assertEqual(len(acciones), 2)
        self.assertEqual(g[0]["liberable"], len(b"extracto-marzo" * 300))
        self.assertEqual(res["propuestas"], 1)

    def test_eleccion_de_la_copia_que_se_conserva(self):
        a = self.mk("_Bandeja_de_entrada/Por_clasificar/Acta comite.pdf", b"acta-comite" * 300)
        b = self.mk("Proyectos_Investigacion/Grupo/Acta comite (1).pdf", b"acta-comite" * 300)
        c = self.mk("Proyectos_Investigacion/Grupo/2026-03-04_Acta_comite_v1.pdf", b"acta-comite" * 300)
        os.utime(a, (time.time() - 900 * DIA,) * 2)            # la más antigua, pero está en la bandeja
        _, res = self.analizar()
        g = self.grupos(res, "duplicados")[0]
        conservar = [i for i in g["items"] if i["accion"] == "conservar"]
        self.assertEqual([i["ruta"] for i in conservar], [c])  # fuera de la bandeja y con nombre estándar
        destinos = {i["ruta"]: i["destino"] for i in g["items"] if i["accion"] == "mover"}
        self.assertEqual(destinos[b], "Proyectos_Investigacion/_Duplicados_para_revisar")
        self.assertEqual(destinos[a], "_Bandeja_de_entrada/_Duplicados_para_revisar")
        self.assertTrue(all(i["marcado"] for i in g["items"] if i["accion"] == "mover"))

    def test_lo_ya_apartado_no_vuelve_a_proponerse(self):
        self.mk("Personal/Finanzas/Recibo.pdf", b"recibo" * 400)
        self.mk("Personal/_Duplicados_para_revisar/Recibo.pdf", b"recibo" * 400)
        _, res = self.analizar()
        self.assertEqual(self.grupos(res, "duplicados"), [])


class TestVersiones(BaseL):
    def test_versiones_en_dos_carpetas(self):
        v1 = self.mk("Organizacion/01._Gestion_Area/Informe PROG v1.docx", b"v1" * 600)
        v2 = self.mk("Organizacion/01._Gestion_Area/05._PROG/Informe_PROG_final.docx", b"v2" * 700)
        os.utime(v1, (time.time() - 60 * DIA,) * 2)
        os.utime(v2, (time.time() - 2 * DIA,) * 2)
        _, res = self.analizar()
        g = self.grupos(res, "versiones")
        self.assertEqual(len(g), 1)
        mov = [i for i in g[0]["items"] if i["accion"] == "mover"]
        self.assertEqual([i["ruta"] for i in mov], [v1])
        self.assertEqual(mov[0]["destino"], "Organizacion/01._Gestion_Area/05._PROG/_Versiones_anteriores")
        self.assertFalse(mov[0]["marcado"])                     # D6: desmarcado por defecto

    def test_mismo_nombre_generico_no_es_version(self):
        self.mk("Personal/Finanzas/Acta.docx", b"a1" * 600)
        self.mk("Personal/Viajes/Acta.docx", b"a2" * 600)
        _, res = self.analizar()
        self.assertEqual(self.grupos(res, "versiones"), [])


class TestBandejas(BaseL):
    def test_bandeja_con_antiguedad(self):
        self.mk("_Bandeja_de_entrada/Por_clasificar/Declaracion_Renta_2025.pdf", b"renta25" * 300)
        self.mk("_Bandeja_de_entrada/Por_clasificar/zzqx.bin", b"zz" * 300)
        self.mk("Personal/_Duplicados_para_revisar/viejo.pdf", b"viejo" * 300)
        _, res = self.analizar()
        self.assertEqual(self.grupos(res, "bandejas"), [])      # recién llegados (ctime = ahora)
        _, res = self.analizar(dias=40)
        g = {x["titulo"]: x for x in self.grupos(res, "bandejas")}
        items = {i["nombre"]: i for i in g["Por clasificar"]["items"]}
        self.assertEqual(items["Declaracion_Renta_2025.pdf"]["accion"], "mover")
        self.assertIn("Finanzas", items["Declaracion_Renta_2025.pdf"]["destino"])
        self.assertIn("Lleva 40 días", items["Declaracion_Renta_2025.pdf"]["motivo"])
        self.assertEqual(items["zzqx.bin"]["accion"], "info")
        self.assertEqual(g["Personal/_Duplicados_para_revisar"]["items"][0]["accion"], "info")


class TestNombresYPesados(BaseL):
    def test_nombres_por_ordenar(self):
        p = self.mk("Personal/Finanzas/Copia de Presupuesto hogar.xlsx", b"pres" * 300)
        self.mk("Personal/Finanzas/Sin título.docx", b"vacio" * 300)
        _, res = self.analizar()
        g = {x["titulo"]: x["items"][0] for x in self.grupos(res, "nombres")}
        fecha = dt.date.fromtimestamp(os.stat(p).st_mtime).isoformat()
        self.assertEqual(g["Copia de Presupuesto hogar.xlsx"]["nombre_final"], fecha + "_Presupuesto_hogar_v1.xlsx")
        self.assertFalse(g["Copia de Presupuesto hogar.xlsx"]["marcado"])   # renombrar es opcional: desmarcado
        self.assertIn("sin contenido", g["Sin título.docx"]["motivo"])
        self.mk("Personal/Finanzas/Martens (2016).pdf", b"martens" * 300)   # un año entre paréntesis no es una copia
        _, res = self.analizar()
        self.assertNotIn("Martens (2016).pdf", [x["titulo"] for x in self.grupos(res, "nombres")])

    def test_pesados_sin_uso_solo_se_informan(self):
        cfg = self.cfg(limpieza={"mb_pesado": 0.01})            # 10 KB para la prueba
        p = self.mk("Personal/Viajes/video.mov", b"v" * 20000)
        os.utime(p, (time.time() - 500 * DIA,) * 2)
        q = self.mk("Personal/Viajes/video_reciente.mov", b"w" * 20000)
        lim.ultimo_uso = lambda rutas: {q: time.time() - 5 * DIA}   # Spotlight dice que se abrió hace poco
        _, res = self.analizar(cfg)
        g = self.grupos(res, "pesados")
        self.assertEqual([x["items"][0]["ruta"] for x in g], [p])
        self.assertEqual(g[0]["items"][0]["accion"], "info")
        self.assertEqual(res["liberable"], 20000)


class TestExclusionesYNube(BaseL):
    def test_zonas_protegidas_y_herramientas_excluidas(self):
        self.mk("Herramienta_X/a/dup.pdf", b"igual" * 400)
        self.mk("Herramienta_X/b/dup.pdf", b"igual" * 400)
        self.mk("Personal/Herramientas/App/x (1).pdf", b"igual2" * 400)
        self.mk("Personal/Herramientas/App/y.pdf", b"igual2" * 400)
        self.mk("Personal/Laboratorio/Aplicaciones/Copia de main.pdf", b"lab" * 400)
        _, res = self.analizar()
        rels = [i["rel"] for g in res["grupos"] for i in g["items"]]
        self.assertFalse([r for r in rels if r.startswith(("Herramienta_X", "Personal/Herramientas", "Personal/Laboratorio"))])

    def test_solo_en_la_nube_no_se_lee(self):
        self.mk("Personal/Finanzas/nube.pdf", b"misma" * 400)
        self.mk("Personal/Viajes/local.pdf", b"misma" * 400)
        lim.solo_en_nube = lambda ruta, st: ruta.endswith("nube.pdf")
        _, res = self.analizar()
        self.assertNotIn("nube.pdf", self.hasheados)
        self.assertEqual(res["nube"], 1)
        self.assertEqual(self.grupos(res, "duplicados"), [])

    def test_bandera_dataless(self):
        class St:
            st_flags = lim.SF_DATALESS
        self.assertTrue(self._orig[0]("x", St()))
        St.st_flags = 0
        self.assertFalse(self._orig[0]("x", St()))


class TestCacheAplicarIgnorar(BaseL):
    def test_la_cache_evita_recalcular(self):
        self.mk("Personal/Finanzas/a.pdf", b"cache" * 400)
        b = self.mk("Personal/Viajes/b.pdf", b"cache" * 400)
        cfg, _ = self.analizar()
        self.assertEqual(self.mios(), ["a.pdf", "b.pdf"])
        self.hasheados.clear()
        self.analizar(cfg)
        self.assertEqual(self.hasheados, [])
        with open(b, "wb") as fh:                               # cambia uno: solo se recalcula ese
            fh.write(b"cachX" * 400)
        self.analizar(cfg)
        self.assertEqual(self.mios(), ["b.pdf"])

    def test_aplicar_y_deshacer(self):
        self.mk("Personal/Finanzas/Extracto.pdf", b"ext" * 500)
        dup = self.mk("Personal/Viajes/Extracto (1).pdf", b"ext" * 500)
        fea = self.mk("Personal/Viajes/Copia de Itinerario Cartagena.pdf", b"iti" * 500)
        cfg, res = self.analizar()
        ids = [i["id"] for g in res["grupos"] for i in g["items"] if i["accion"] in ("mover", "renombrar")]
        self.assertEqual(len(ids), 2)
        cambios = [{"id": i} for i in ids]
        cambios.append({"id": "inventado"})                     # un id que no salió del análisis se ignora
        r = lim.aplicar(cfg, cambios)
        self.assertEqual(r["movidos"], 2)
        self.assertTrue(r["lote"].endswith("_l"))
        self.assertFalse(os.path.exists(dup) or os.path.exists(fea))
        self.assertTrue(os.path.exists(os.path.join(self.doc, "Personal/_Duplicados_para_revisar/Extracto (1).pdf")))
        self.assertEqual(lim.resultado(cfg)["propuestas"], 0)   # lo hecho sale de la tabla
        self.assertEqual(oc.listar_lotes(cfg)[0]["tipo"], "limpieza")
        import agenda as ag
        sem = ag.resumen_semanal(cfg, oc.Indice(cfg))
        self.assertEqual((sem["limpiados"], sem["organizados"]), (2, 0))   # en el resumen semanal va aparte
        d = oc.deshacer(cfg, r["lote"])
        self.assertEqual(d["devueltos"], 2)
        self.assertTrue(os.path.exists(dup) and os.path.exists(fea))
        lim.reabrir_deshechos(cfg, r["lote"])
        self.assertEqual(lim.resultado(cfg)["propuestas"], 2)

    def test_destino_editado_se_valida(self):
        self.mk("Personal/Finanzas/Copia de Plan anual.docx", b"plan" * 400)
        cfg, res = self.analizar()
        it = self.grupos(res, "nombres")[0]["items"][0]
        r = lim.aplicar(cfg, [{"id": it["id"], "destino": "Herramienta_X/otra"}])   # zona protegida
        self.assertEqual(r["movidos"], 0)
        self.assertIn("protegida", r["resultados"][0]["detalle"])
        self.assertTrue(os.path.exists(it["ruta"]))

    def test_ignorar_grupo(self):
        self.mk("Personal/Finanzas/Copia de Plan anual.docx", b"plan" * 400)
        cfg, res = self.analizar()
        gid = self.grupos(res, "nombres")[0]["id"]
        lim.ignorar(cfg, gid)
        self.assertEqual(self.grupos(lim.resultado(cfg), "nombres"), [])
        _, res = self.analizar(cfg)                              # tampoco vuelve en el siguiente análisis
        self.assertEqual(self.grupos(res, "nombres"), [])
        lim.ignorar(cfg, gid, quitar=True)
        self.assertEqual(len(self.grupos(lim.resultado(cfg), "nombres")), 1)


class TestSemanalYAviso(BaseL):
    def test_cuando_toca_el_analisis_semanal(self):
        cfg = self.cfg()
        self.assertTrue(lim.toca_semanal(cfg, cargador=True, inactivo=900))
        self.assertFalse(lim.toca_semanal(cfg, cargador=False, inactivo=900))
        self.assertFalse(lim.toca_semanal(cfg, cargador=True, inactivo=60))
        self.analizar(cfg)
        self.assertFalse(lim.toca_semanal(cfg, cargador=True, inactivo=900))
        self.assertTrue(lim.toca_semanal(cfg, ahora=time.time() + 8 * DIA, cargador=True, inactivo=900))
        cfg.data["limpieza"] = {"analisis_semanal": False}
        self.assertFalse(lim.toca_semanal(cfg, ahora=time.time() + 8 * DIA, cargador=True, inactivo=900))

    def test_aviso_mensual(self):
        cfg = self.cfg(limpieza={"aviso_mensual_gb": 0.00001})  # ~10 KB para la prueba
        self.mk("Personal/Finanzas/grande.pdf", b"g" * 12000)
        self.mk("Personal/Viajes/grande copia.pdf", b"g" * 12000)
        self.analizar(cfg)
        hoy = dt.date(2026, 12, 2)
        self.assertTrue(lim.aviso_mensual(cfg, hoy)["mostrar"])
        lim.aviso_mensual(cfg, hoy, marcar=True)
        self.assertFalse(lim.aviso_mensual(cfg, hoy)["mostrar"])             # una vez al mes
        self.assertTrue(lim.aviso_mensual(cfg, dt.date(2027, 1, 4))["mostrar"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
