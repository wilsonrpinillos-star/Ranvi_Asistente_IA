# -*- coding: utf-8 -*-
"""Pruebas del motor. Trabajan SOLO en carpetas temporales: nunca tocan tus archivos reales.
Ejecutar:  python3 -B -m unittest discover -s tests -v   (desde la carpeta del proyecto)
"""
import copy
import datetime
import json
import os
import shutil
import sys
import tempfile
import time
import unicodedata
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "engine"))
import ranvi_core as oc  # noqa: E402

REGLAS = os.path.join(AQUI, "fixtures", "reglas_prueba.json")
VIEJO = time.time() - 3 * 86400


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="orgdoc_")
        self.doc = os.path.join(self.tmp, "Documents")
        self.dl = os.path.join(self.tmp, "Downloads")
        self.ds = os.path.join(self.tmp, "Desktop")
        for d in (self.doc, self.dl, self.ds):
            os.makedirs(d)
        with open(REGLAS, encoding="utf8") as fh:
            data = json.load(fh)
        data = copy.deepcopy(data)
        data["raiz_documentos"] = self.doc
        data["origenes"] = {"descargas": self.dl, "escritorio": self.ds}
        data["raiz_usuario"] = self.tmp
        data["estado_vigilancia"] = os.path.join(self.tmp, "estado", "vigilancia.json")     # NUNCA la carpeta de datos real
        self.data = data
        # estructura existente (con tildes en los nombres reales)
        self.mk("Organizacion/04._Certificacion/Resoluciones_y_Actos/R_024399_04092026.pdf", b"resolucion-24399" * 200)
        self.mk("Organizacion/01._Gestion_Area/02._Medición_Impacto/Metodologia_Medicion_Impacto_Ejemplo_v2.docx", b"metodo-v2" * 300)
        self.mk("Organizacion/01._Gestion_Area/05._PROG/Cuestionario diagnostico PROG.docx", b"prog" * 300)
        self.mk("Organizacion/01._Gestion_Area/Sello_Calidad/Carta_Sello_Calidad.pdf", b"carta" * 300)
        self.mk("Personal/Finanzas/Declaracion_Renta_2024.pdf", b"renta" * 300)
        self.mk("Personal/Laboratorio/Aplicaciones/App/main.py", b"print(1)")
        self.mk("Personal/Laboratorio/Marca/logo.png", b"png" * 300)
        self.mk("Herramienta_X/2026-11-28/chat/nota.txt", b"herramienta_x" * 300)
        self.mk("Proyectos_Investigacion/Grupo/Grupo robotica educativa informe parcial.pdf", b"sem" * 300)
        self.mk("Proyectos_Investigacion/Jardin/Jardin botanico catalogo plantas.pdf", b"jar" * 300)
        os.makedirs(os.path.join(self.doc, "_Bandeja_de_entrada", "Por_clasificar"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def mk(self, rel, contenido=b"x" * 2000, base=None, viejo=True):
        p = os.path.join(base or self.doc, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(contenido)
        if viejo:
            os.utime(p, (VIEJO, VIEJO))
        return p

    def cfg(self, **cambios):
        d = copy.deepcopy(self.data)
        d.update(cambios)
        return oc.Config(d, os.path.join(self.tmp, "reglas.json"))

    def fila(self, res, nombre):
        for f in res["filas"]:
            if oc.norm(f["nombre"]) == oc.norm(nombre):
                return f
        self.fail("no aparece %r en %s" % (nombre, [f["nombre"] for f in res["filas"]]))


class TestClasificacion(Base):
    def test_regla_con_destino_sin_tilde_reutiliza_carpeta_con_tilde(self):
        self.mk("Teoria de cambio Organizacion.docx", b"tc" * 500, base=self.dl)
        f = self.fila(oc.escanear(self.cfg(), ["descargas"]), "Teoria de cambio Organizacion.docx")
        self.assertEqual(f["destino"], "Organizacion/01._Gestion_Area/02._Medición_Impacto")
        self.assertEqual(f["estado"], "nuevo")
        self.assertTrue(f["marcado"])

    def test_nombre_en_forma_nfd_se_reconoce(self):
        nombre = unicodedata.normalize("NFD", "Resolución PROG - Actualizada 2026.docx")
        self.mk(nombre, b"res" * 500, base=self.dl)
        f = self.fila(oc.escanear(self.cfg(), ["descargas"]), "Resolución PROG - Actualizada 2026.docx")
        self.assertEqual(f["destino"], "Organizacion/01._Gestion_Area/05._PROG")

    def test_identico_se_aparta_en_duplicados_del_proceso(self):
        self.mk("R_024399_04092026 (1).pdf", b"resolucion-24399" * 200, base=self.dl)
        f = self.fila(oc.escanear(self.cfg(), ["descargas"]), "R_024399_04092026 (1).pdf")
        self.assertEqual(f["estado"], "identico")
        self.assertEqual(f["destino"], "Organizacion/04._Certificacion/_Duplicados_para_revisar")
        self.assertIn("R_024399_04092026.pdf", f["coincide"])
        self.assertTrue(f["marcado"])

    def test_identico_modo_avisar_queda_desmarcado(self):
        self.mk("copia.pdf", b"carta" * 300, base=self.dl)
        f = self.fila(oc.escanear(self.cfg(duplicados="avisar"), ["descargas"]), "copia.pdf")
        self.assertEqual(f["estado"], "identico")
        self.assertFalse(f["marcado"])

    def test_nueva_version_lleva_prefijo_y_va_junto_a_la_anterior(self):
        self.mk("Metodologia_Medicion_Impacto_Ejemplo_v3.docx", b"metodo-v3" * 300, base=self.dl)
        f = self.fila(oc.escanear(self.cfg(), ["descargas"]), "Metodologia_Medicion_Impacto_Ejemplo_v3.docx")
        self.assertEqual(f["estado"], "version")
        self.assertEqual(f["destino"], "Organizacion/01._Gestion_Area/02._Medición_Impacto")
        self.assertEqual(f["nombre_final"], "Ult_vs_Metodologia_Medicion_Impacto_Ejemplo_v3.docx")

    def test_las_reglas_reconocen_palabras_separadas_por_guion_bajo(self):
        cfg = self.cfg()
        self.assertIsNotNone(oc._regla(cfg, "Resolucion_PROG_Actualizada_09-11-2026.docx"))
        self.assertIsNotNone(oc._regla(cfg, "Informe-PROG.pdf"))

    def test_desconocido_va_a_pendientes_y_queda_desmarcado(self):
        self.mk("zzqq blah.pdf", b"nada" * 300, base=self.dl)
        f = self.fila(oc.escanear(self.cfg(), ["descargas"]), "zzqq blah.pdf")
        self.assertEqual(f["destino"], "_Bandeja_de_entrada/Por_clasificar")
        self.assertFalse(f["marcado"])
        self.assertEqual(f["confianza"], "baja")

    def test_similitud_sugiere_carpeta_por_palabras(self):
        self.mk("Grupo robotica educativa avance semestral.pdf", b"av" * 500, base=self.dl)
        f = self.fila(oc.escanear(self.cfg(), ["descargas"]), "Grupo robotica educativa avance semestral.pdf")
        self.assertEqual(f["destino"], "Proyectos_Investigacion/Grupo")
        self.assertEqual(f["confianza"], "media")

    def test_ignora_instaladores_temporales_ocultos_y_enlaces(self):
        for n in ("app.dmg", "~$doc.docx", "bajando.pdf.crdownload", ".oculto", "script.command"):
            self.mk(n, b"x" * 300, base=self.dl)
        os.symlink(os.path.join(self.doc, "Personal"), os.path.join(self.dl, "enlace"))
        self.mk("Real.pdf", b"real" * 300, base=self.dl)
        res = oc.escanear(self.cfg(), ["descargas"])
        self.assertEqual([f["nombre"] for f in res["filas"]], ["Real.pdf"])
        self.assertGreaterEqual(len(res["ignorados"]), 5)

    def test_archivo_reciente_queda_desmarcado(self):
        self.mk("Informe_PROG_nuevo.docx", b"n" * 500, base=self.dl, viejo=False)
        f = self.fila(oc.escanear(self.cfg(), ["descargas"]), "Informe_PROG_nuevo.docx")
        self.assertEqual(f["estado"], "reciente")
        self.assertFalse(f["marcado"])

    def test_carpeta_se_propone_como_unidad(self):
        self.mk("Remision PROG/a.docx", b"a" * 500, base=self.dl)
        self.mk("Remision PROG/b.docx", b"b" * 500, base=self.dl)
        f = self.fila(oc.escanear(self.cfg(), ["descargas"]), "Remision PROG")
        self.assertTrue(f["carpeta"])
        self.assertEqual(f["n_archivos"], 2)
        self.assertEqual(f["destino"], "Organizacion/01._Gestion_Area/05._PROG")

    def test_zonas_protegidas_no_se_sugieren_ni_se_indexan(self):
        self.mk("main.py", b"print(1)", base=self.dl)
        res = oc.escanear(self.cfg(), ["descargas"])
        carpetas = [c for c in res["carpetas"]]
        self.assertFalse(any(c.startswith("Herramienta_X") or c.startswith("Personal/Laboratorio/Aplicaciones") for c in carpetas))
        self.assertIn("Personal/Laboratorio/Marca", carpetas)

    def test_regla_hacia_zona_protegida_no_permitida_cae_a_pendientes(self):
        cfg = self.cfg()
        cfg.reglas.insert(0, ("mala", __import__("re").compile("xyzmala"), "Personal/Laboratorio/Aplicaciones/App", "usuario"))
        self.mk("xyzmala.txt", b"x" * 500, base=self.dl)
        f = self.fila(oc.escanear(cfg, ["descargas"]), "xyzmala.txt")
        self.assertEqual(f["destino"], "_Bandeja_de_entrada/Por_clasificar")
        self.assertFalse(f["marcado"])


class TestPermisos(Base):
    @unittest.skipIf(os.name == "nt", "chmod 0 no quita el permiso de lectura en Windows")
    def test_sin_permiso_de_lectura_explica_que_hacer(self):
        os.chmod(self.dl, 0)
        try:
            res = oc.escanear(self.cfg(), ["descargas"])
        finally:
            os.chmod(self.dl, 0o755)
        self.assertIn("error", res)
        self.assertIn("Privacidad y seguridad", res["error"])
        self.assertIn("Descargas", res["error"])


class TestNombres(Base):
    def test_nombre_estandar(self):
        cfg = self.cfg()
        d = datetime.date(2026, 11, 28)
        self.assertEqual(oc.nombre_estandar("Informe Plan Estratégico (1).pdf", d, cfg), "2026-11-28_Informe_Plan_Estrategico_v1.pdf")
        self.assertEqual(oc.nombre_estandar("Plan de trabajo v3.DOCX", d, cfg), "2026-11-28_Plan_de_trabajo_v3.docx")
        self.assertEqual(oc.nombre_estandar("ABCr001_V13 Carta.docx", d, cfg), "ABCr001_V13 Carta.docx")
        self.assertEqual(oc.nombre_estandar("2026-01-02_Algo_v1.pdf", d, cfg), "2026-01-02_Algo_v1.pdf")

    def test_nombre_estandar_activado_se_aplica_en_el_escaneo(self):
        self.mk("Informe de gestión final.pdf", b"i" * 500, base=self.dl)
        f = self.fila(oc.escanear(self.cfg(nombre_estandar=True), ["descargas"]), "Informe de gestión final.pdf")
        self.assertRegex(f["nombre_final"], r"^\d{4}-\d{2}-\d{2}_Informe_de_gestion_v1\.pdf$")

    def test_sanear(self):
        self.assertEqual(oc.sanear_nombre("a/b:c.pdf"), "a-b-c.pdf")
        self.assertEqual(oc.sanear_nombre("..oculto"), "oculto")
        self.assertLessEqual(len(oc.sanear_nombre("x" * 400 + ".pdf").encode()), 200)


class TestAplicarYDeshacer(Base):
    def item(self, nombre, destino, final=None, origen="descargas"):
        return {"origen": origen, "nombre": nombre, "destino": destino, "nombre_final": final or nombre}

    def test_mueve_registra_y_deshace(self):
        cfg = self.cfg()
        src = self.mk("Informe PROG.docx", b"contenido" * 100, base=self.dl)
        r = oc.aplicar(cfg, [self.item("Informe PROG.docx", "Organizacion/01._Gestion_Area/05._PROG")])
        self.assertEqual(r["movidos"], 1)
        dst = os.path.join(self.doc, "Organizacion/01._Gestion_Area/05._PROG/Informe PROG.docx")
        self.assertTrue(os.path.exists(dst))
        self.assertFalse(os.path.exists(src))
        self.assertTrue(os.path.exists(cfg.log_txt))
        self.assertEqual(len(oc.listar_lotes(cfg)), 1)
        u = oc.deshacer(cfg)
        self.assertEqual(u["devueltos"], 1)
        self.assertTrue(os.path.exists(src))
        self.assertFalse(os.path.exists(dst))
        self.assertEqual(oc.listar_lotes(cfg)[0]["estado"], "deshecho")

    def test_nunca_sobrescribe(self):
        cfg = self.cfg()
        self.mk("Carta_Sello_Calidad.pdf", b"OTRA" * 300, base=self.dl)
        r = oc.aplicar(cfg, [self.item("Carta_Sello_Calidad.pdf", "Organizacion/01._Gestion_Area/Sello_Calidad")])
        self.assertEqual(r["resultados"][0]["estado"], "omitido")
        self.assertTrue(os.path.exists(os.path.join(self.dl, "Carta_Sello_Calidad.pdf")))
        with open(os.path.join(self.doc, "Organizacion/01._Gestion_Area/Sello_Calidad/Carta_Sello_Calidad.pdf"), "rb") as fh:
            self.assertEqual(fh.read(), b"carta" * 300)

    def test_duplicados_obtienen_nombre_unico(self):
        cfg = self.cfg()
        destino = "Organizacion/04._Certificacion/_Duplicados_para_revisar"
        self.mk("a/x.pdf", b"1" * 400, base=self.dl)
        os.rename(os.path.join(self.dl, "a", "x.pdf"), os.path.join(self.dl, "x.pdf"))
        oc.aplicar(cfg, [self.item("x.pdf", destino)])
        self.mk("x.pdf", b"2" * 400, base=self.dl)
        r = oc.aplicar(cfg, [self.item("x.pdf", destino)])
        self.assertEqual(r["movidos"], 1)
        self.assertTrue(os.path.exists(os.path.join(self.doc, destino, "x_dup2.pdf")))

    def test_rechaza_rutas_peligrosas(self):
        cfg = self.cfg()
        self.mk("ok.pdf", b"o" * 400, base=self.dl)
        casos = [self.item("ok.pdf", "../fuera"), self.item("ok.pdf", "/etc"), self.item("ok.pdf", "Personal/../../x"),
                 self.item("../ok.pdf", "Personal/Finanzas"), self.item("ok.pdf", ""),
                 self.item("ok.pdf", "Personal/Laboratorio/Aplicaciones/App"), self.item("ok.pdf", "Herramienta_X/2026-11-28/chat"),
                 self.item("ok.pdf", "Organizacion/08._Agente_Equipo/x"), self.item("ok.pdf", "Personal/Finanzas", origen="otro")]
        r = oc.aplicar(cfg, casos)
        self.assertEqual(r["movidos"], 0)
        self.assertTrue(all(x["estado"] == "error" for x in r["resultados"]), r["resultados"])
        self.assertTrue(os.path.exists(os.path.join(self.dl, "ok.pdf")))

    def test_destino_permitido_dentro_de_zona_protegida(self):
        cfg = self.cfg()
        self.mk("Manual de imagen X.pdf", b"m" * 400, base=self.dl)
        r = oc.aplicar(cfg, [self.item("Manual de imagen X.pdf", "Personal/Laboratorio/Marca/Referencias_de_diseno")])
        self.assertEqual(r["movidos"], 1)

    def test_no_sigue_enlaces_simbolicos(self):
        cfg = self.cfg()
        os.symlink(os.path.join(self.doc, "Personal"), os.path.join(self.dl, "enlace"))
        r = oc.aplicar(cfg, [self.item("enlace", "Personal/Finanzas")])
        self.assertEqual(r["movidos"], 0)
        self.assertTrue(os.path.islink(os.path.join(self.dl, "enlace")))

    def test_mueve_carpeta_completa_y_la_devuelve(self):
        cfg = self.cfg()
        self.mk("Paquete PROG/a.docx", b"a" * 400, base=self.dl)
        self.mk("Paquete PROG/sub/b.docx", b"b" * 400, base=self.dl)
        r = oc.aplicar(cfg, [self.item("Paquete PROG", "Organizacion/01._Gestion_Area/05._PROG")])
        self.assertEqual(r["movidos"], 1)
        self.assertTrue(os.path.exists(os.path.join(self.doc, "Organizacion/01._Gestion_Area/05._PROG/Paquete PROG/sub/b.docx")))
        self.assertEqual(oc.deshacer(cfg)["devueltos"], 1)
        self.assertTrue(os.path.exists(os.path.join(self.dl, "Paquete PROG/sub/b.docx")))

    def test_deshacer_no_pisa_ni_revierte_cambios(self):
        cfg = self.cfg()
        self.mk("uno.pdf", b"1" * 400, base=self.dl)
        self.mk("dos.pdf", b"2" * 400, base=self.dl)
        oc.aplicar(cfg, [self.item("uno.pdf", "Personal/Finanzas"), self.item("dos.pdf", "Personal/Finanzas")])
        with open(os.path.join(self.doc, "Personal/Finanzas/uno.pdf"), "ab") as fh:   # el usuario lo editó
            fh.write(b"EDITADO")
        self.mk("dos.pdf", b"nuevo" * 100, base=self.dl)                            # y ya hay otro "dos.pdf" en el origen
        u = oc.deshacer(cfg)
        self.assertEqual(u["devueltos"], 0)
        self.assertEqual(u["pendientes"], 2)
        self.assertTrue(os.path.exists(os.path.join(self.doc, "Personal/Finanzas/uno.pdf")))
        with open(os.path.join(self.dl, "dos.pdf"), "rb") as fh:
            self.assertEqual(fh.read(), b"nuevo" * 100)
        self.assertEqual(oc.listar_lotes(cfg)[0]["estado"], "parcial")

    def test_prefijo_y_nombre_editado(self):
        cfg = self.cfg()
        self.mk("Metodologia_Medicion_Impacto_Ejemplo_v3.docx", b"m3" * 400, base=self.dl)
        r = oc.aplicar(cfg, [self.item("Metodologia_Medicion_Impacto_Ejemplo_v3.docx", "Organizacion/01._Gestion_Area/02._Medicion_Impacto",
                                       "Ult_vs_Metodologia_Medicion_Impacto_Ejemplo_v3.docx")])
        self.assertEqual(r["movidos"], 1)
        self.assertTrue(os.path.exists(os.path.join(self.doc, "Organizacion/01._Gestion_Area/02._Medición_Impacto/Ult_vs_Metodologia_Medicion_Impacto_Ejemplo_v3.docx")))
        self.assertFalse(os.path.isdir(os.path.join(self.doc, "Organizacion/01._Gestion_Area/02._Medicion_Impacto")), "no debe crear carpeta gemela sin tilde")


class TestReglasYAjustes(Base):
    def test_agregar_y_quitar_regla_propia(self):
        cfg = self.cfg()
        cfg.guardar()
        r = oc.agregar_regla(cfg, "Boletín Jardín", "Proyectos_Investigacion/Jardin")
        self.assertTrue(r.get("ok"), r)
        self.mk("boletin jardin mayo.pdf", b"b" * 500, base=self.dl)
        f = self.fila(oc.escanear(cfg, ["descargas"]), "boletin jardin mayo.pdf")
        self.assertEqual(f["destino"], "Proyectos_Investigacion/Jardin")
        self.assertIn("tuya", f["motivo"])
        self.assertIn("error", oc.agregar_regla(cfg, "ab", "Personal/Finanzas"))
        self.assertIn("error", oc.agregar_regla(cfg, "algo largo", "Personal/Laboratorio/Aplicaciones/App"))
        self.assertTrue(oc.quitar_regla(cfg, r["regla"]["nombre"]).get("ok"))
        self.assertIn("error", oc.quitar_regla(cfg, "Sello CALIDAD"))
        self.assertTrue(os.path.exists(cfg.ruta + ".bak"))

    def test_ajustes(self):
        cfg = self.cfg()
        cfg.guardar()
        oc.ajustes(cfg, {"nombre_estandar": True, "duplicados": "avisar", "edad_minima_minutos": 99999})
        self.assertTrue(cfg.estandar)
        self.assertEqual(cfg.modo_dup, "avisar")
        self.assertEqual(cfg.edad_min, 1440)


if __name__ == "__main__":
    unittest.main(verbosity=2)
