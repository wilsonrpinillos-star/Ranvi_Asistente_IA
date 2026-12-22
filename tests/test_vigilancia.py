# -*- coding: utf-8 -*-
"""Pruebas de la vigilancia (avisos, 4 horas, posponer, dejar aquí y organizar tras aprobar). Solo carpetas temporales."""
import copy
import os
import sys
import time
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "engine"))
sys.path.insert(0, AQUI)
import ranvi_core as oc  # noqa: E402
import vigilancia as vg  # noqa: E402
from test_core import Base  # noqa: E402

H = 3600.0


class BaseV(Base):
    def cfgv(self, **vig):
        d = copy.deepcopy(self.data)
        d["estado_vigilancia"] = os.path.join(self.tmp, "estado", "vig.json")
        d["vigilancia"] = dict({"activa": True, "min_archivos": 3, "horas_aviso": 4.0, "recordar_minutos": 60}, **vig)
        return oc.Config(d, os.path.join(self.tmp, "reglas.json"))

    def llenar(self, n, prefijo="Informe PROG", base=None):
        base = base or self.dl
        return [self.mk("%s %d.docx" % (prefijo, i), (b"c%d" % i) * 400, base=base) for i in range(n)]


class TestNiveles(BaseV):
    def test_pocos_archivos_es_tranquilo(self):
        self.llenar(2)
        r = vg.resumen(self.cfgv(), time.time() + 5 * H)
        self.assertEqual((r["nivel"], r["total"]), ("tranquilo", 2))

    def test_varios_archivos_dan_aviso_suave(self):
        self.llenar(3)
        t0 = time.time()
        vg.resumen(self.cfgv(), t0)
        r = vg.resumen(self.cfgv(), t0 + 0.5 * H)
        self.assertEqual((r["nivel"], r["total"]), ("aviso", 3))
        self.assertEqual(r["por_origen"]["descargas"], 3)

    def test_pregunta_a_las_cuatro_horas_y_no_antes(self):
        self.llenar(4)
        t0 = time.time()
        vg.resumen(self.cfgv(), t0)
        self.assertEqual(vg.resumen(self.cfgv(), t0 + 3.9 * H)["nivel"], "aviso")
        r = vg.resumen(self.cfgv(), t0 + 4.01 * H)
        self.assertEqual(r["nivel"], "pregunta")
        self.assertGreaterEqual(r["mas_antiguo_h"], 4.0)

    def test_recien_llegados_no_cuentan(self):
        self.llenar(5)
        r = vg.resumen(self.cfgv(), time.time())
        self.assertEqual((r["nivel"], r["total"]), ("tranquilo", 0))

    def test_un_archivo_terminado_cuenta_a_los_pocos_segundos(self):
        self.llenar(1)                      # fecha de modificación antigua: ya no se está bajando
        t0 = time.time()
        vg.resumen(self.cfgv(min_archivos=1), t0)
        r = vg.resumen(self.cfgv(min_archivos=1), t0 + 6)
        self.assertEqual((r["nivel"], r["total"]), ("aviso", 1))

    def test_la_hora_de_llegada_no_se_reinicia_si_el_archivo_se_toca(self):
        ps = self.llenar(3)
        t0 = time.time()
        cfg = self.cfgv()
        vg.resumen(cfg, t0)
        vg.resumen(cfg, t0 + 1 * H)
        for p in ps:
            os.chmod(p, 0o600)      # cambia ctime (como abrirlo en Finder): no debe reiniciar el reloj
        self.assertEqual(vg.resumen(cfg, t0 + 4.5 * H)["nivel"], "pregunta")

    def test_cuenta_archivos_de_descargas_y_escritorio_juntos(self):
        self.llenar(2, base=self.dl)
        self.llenar(1, prefijo="Acta", base=self.ds)
        t0 = time.time()
        vg.resumen(self.cfgv(), t0)
        r = vg.resumen(self.cfgv(), t0 + 1 * H)
        self.assertEqual((r["total"], r["por_origen"]["descargas"], r["por_origen"]["escritorio"]), (3, 2, 1))

    def test_ignora_temporales_enlaces_y_carpetas_vacias(self):
        self.llenar(2)
        for n in ("app.dmg", "~$doc.docx", "x.pdf.crdownload", "run.command"):
            self.mk(n, b"x" * 300, base=self.dl)
        os.symlink(self.doc, os.path.join(self.dl, "enlace"))
        os.makedirs(os.path.join(self.dl, "vacia"))
        t0 = time.time()
        cfg = self.cfgv()
        vg.resumen(cfg, t0)
        self.assertEqual(vg.resumen(cfg, t0 + 5 * H)["total"], 2)

    def test_desactivada(self):
        self.llenar(5)
        t0 = time.time()
        cfg = self.cfgv(activa=False)
        vg.resumen(cfg, t0)
        self.assertEqual(vg.resumen(cfg, t0 + 9 * H)["nivel"], "desactivada")

    @unittest.skipIf(os.name == "nt", "chmod 0 no quita el permiso de lectura en Windows")
    def test_sin_permiso_de_macos_se_informa(self):
        os.chmod(self.dl, 0)
        try:
            r = vg.resumen(self.cfgv(), time.time())
        finally:
            os.chmod(self.dl, 0o755)
        self.assertEqual(r["sin_permiso"], ["descargas"])

    def test_estado_corrupto_no_rompe(self):
        cfg = self.cfgv()
        os.makedirs(os.path.dirname(cfg.ruta_estado), exist_ok=True)
        with open(cfg.ruta_estado, "w") as fh:
            fh.write("{esto no es json")
        self.assertEqual(vg.resumen(cfg, time.time())["nivel"], "tranquilo")


class TestAcciones(BaseV):
    def test_posponer_silencia_y_luego_vuelve_a_preguntar(self):
        self.llenar(3)
        t0 = time.time()
        cfg = self.cfgv()
        vg.resumen(cfg, t0)
        t1 = t0 + 5 * H
        self.assertEqual(vg.resumen(cfg, t1)["nivel"], "pregunta")
        vg.posponer(cfg, 60, t1)
        self.assertEqual(vg.resumen(cfg, t1 + 0.5 * H)["nivel"], "pospuesto")
        self.assertEqual(vg.resumen(cfg, t1 + 1.01 * H)["nivel"], "pregunta")

    def test_dejar_aqui_excluye_esos_archivos_pero_no_los_nuevos(self):
        self.llenar(3)
        t0 = time.time()
        cfg = self.cfgv()
        vg.resumen(cfg, t0)
        t1 = t0 + 5 * H
        self.assertEqual(vg.descartar(cfg, t1)["descartados"], 3)
        self.assertEqual(vg.resumen(cfg, t1 + 1)["total"], 0)
        self.llenar(1, prefijo="Nuevo PROG")
        self.assertEqual(vg.resumen(cfg, t1 + 2 * H)["total"], 1)
        self.assertEqual(vg.reiniciar_descartados(cfg)["reiniciados"], 3)
        self.assertEqual(vg.resumen(cfg, t1 + 2 * H)["total"], 4)

    def test_archivo_reemplazado_con_mismo_nombre_vuelve_a_contar(self):
        ps = self.llenar(3)
        t0 = time.time()
        cfg = self.cfgv()
        vg.resumen(cfg, t0)
        vg.descartar(cfg, t0 + 5 * H)
        # Mismo nombre, otro archivo (otro inodo). Se crea el nuevo ANTES de quitar el viejo y se renombra encima: si se borrara y
        # se recreara, Linux y Windows pueden reutilizar el mismo inodo y la prueba dependería del sistema de archivos.
        nuevo = self.mk("reemplazo_temporal.bin", b"otro" * 500, base=self.dl)
        self.assertNotEqual(os.stat(nuevo).st_ino, os.stat(ps[0]).st_ino)
        os.replace(nuevo, ps[0])
        self.assertEqual(vg.resumen(cfg, t0 + 6 * H)["total"], 1)

    def test_mostrar_siempre_es_el_valor_por_defecto_y_se_puede_apagar(self):
        cfg = self.cfgv()
        cfg.ruta = os.path.join(self.tmp, "reglas.json")
        self.assertTrue(vg.resumen(cfg, time.time())["mostrar_siempre"])
        oc.ajustes(cfg, {"mostrar_siempre": False})
        self.assertFalse(vg.resumen(cfg, time.time())["mostrar_siempre"])

    def test_ajustes_de_vigilancia_con_limites(self):
        cfg = self.cfgv()
        cfg.ruta = os.path.join(self.tmp, "reglas.json")
        oc.ajustes(cfg, {"vigilancia_activa": False, "min_archivos": 0, "horas_aviso": 9999, "recordar_minutos": 0})
        self.assertEqual((cfg.vig["activa"], cfg.vig["min_archivos"], cfg.vig["horas_aviso"], cfg.vig["recordar_minutos"]),
                         (False, 1, 240.0, 1))


class TestOrganizarTrasAprobar(BaseV):
    def preparar(self):
        self.mk("Informe PROG alfa.docx", b"a" * 600, base=self.dl)                        # seguro (regla)
        self.mk("Resolucion PROG beta.docx", b"b" * 600, base=self.dl)                     # seguro (regla)
        self.mk("R_024399_04092026 (1).pdf", b"resolucion-24399" * 200, base=self.dl)      # repetido idéntico: seguro
        self.mk("zzqq desconocido.pdf", b"z" * 600, base=self.dl)                          # dudoso: se queda
        self.mk("Informe PROG reciente.docx", b"r" * 600, base=self.dl, viejo=False)       # reciente: se queda

    def test_solo_mueve_lo_seguro_y_deja_lo_dudoso(self):
        self.preparar()
        cfg = self.cfgv()
        r = vg.organizar_seguros(cfg)
        self.assertEqual((r["movidos"], r["a_revisar"]), (3, 2))
        self.assertTrue(os.path.exists(os.path.join(self.dl, "zzqq desconocido.pdf")))
        self.assertTrue(os.path.exists(os.path.join(self.dl, "Informe PROG reciente.docx")))
        self.assertFalse(os.path.exists(os.path.join(self.dl, "Informe PROG alfa.docx")))
        self.assertTrue(os.path.exists(os.path.join(self.doc, "Organizacion/04._Certificacion/_Duplicados_para_revisar/R_024399_04092026 (1).pdf")))

    def test_se_puede_deshacer_lo_organizado(self):
        self.preparar()
        cfg = self.cfgv()
        r = vg.organizar_seguros(cfg)
        u = oc.deshacer(cfg, r["lote"])
        self.assertEqual(u["devueltos"], 3)
        self.assertTrue(os.path.exists(os.path.join(self.dl, "Informe PROG alfa.docx")))

    def test_respeta_los_archivos_dejados_aqui(self):
        self.preparar()
        cfg = self.cfgv()
        t0 = time.time()
        vg.resumen(cfg, t0)
        vg.descartar(cfg, t0 + 6 * H)
        r = vg.organizar_seguros(cfg)
        self.assertEqual(r["movidos"], 0)
        self.assertGreaterEqual(r["dejados"], 3)
        self.assertTrue(os.path.exists(os.path.join(self.dl, "Informe PROG alfa.docx")))

    def test_tambien_mueve_lo_que_se_parece_a_una_carpeta_de_documentos(self):
        self.mk("Grupo robotica educativa avance semestral.pdf", b"av" * 500, base=self.dl)
        r = vg.organizar_seguros(self.cfgv())
        self.assertEqual(r["movidos"], 1)
        self.assertTrue(os.path.exists(os.path.join(self.doc, "Proyectos_Investigacion/Grupo",
                                                    "Grupo robotica educativa avance semestral.pdf")))

    def test_el_resumen_dice_a_que_carpeta_iria_cada_archivo(self):
        self.mk("Informe PROG alfa.docx", b"a" * 600, base=self.dl)
        self.mk("zzqq desconocido.pdf", b"z" * 600, base=self.dl)
        r = vg.resumen(self.cfgv(min_archivos=1), time.time() + 5 * H)
        dest = {p["nombre"]: (p["destino"], p["seguro"]) for p in r["propuestas"]}
        self.assertTrue(dest["Informe PROG alfa.docx"][1])
        self.assertIn("PROG", dest["Informe PROG alfa.docx"][0])
        self.assertFalse(dest["zzqq desconocido.pdf"][1])
        self.assertEqual(r["propuestas"][0]["nombre"], "Informe PROG alfa.docx")   # lo seguro primero

    def test_sin_nada_seguro_no_mueve_nada(self):
        self.mk("zzqq uno.pdf", b"1" * 600, base=self.dl)
        r = vg.organizar_seguros(self.cfgv())
        self.assertEqual((r["movidos"], r["lote"]), (0, None))


if __name__ == "__main__":
    unittest.main(verbosity=2)
