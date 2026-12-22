# -*- coding: utf-8 -*-
"""Pruebas de seguridad y confiabilidad (paso 1): almacén de estado, servidor local, CSP y abrir seguro.
Solo carpetas temporales; el servidor de prueba escucha en 127.0.0.1 con un puerto aleatorio."""
import datetime
import http.client
import json
import os
import re
import secrets
import sys
import threading
import types
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "engine"))
sys.path.insert(0, AQUI)
import almacen as al  # noqa: E402
import servidor as sv  # noqa: E402
from test_core import Base  # noqa: E402

UI = os.path.join(AQUI, "..", "engine", "ui")


class TestAlmacen(Base):
    def setUp(self):
        super().setUp()
        al.configurar(self.tmp)
        al._problemas.clear()

    def test_escribe_y_lee(self):
        r = os.path.join(self.tmp, "a.json")
        self.assertTrue(al.escribir(r, {"x": 1}))
        self.assertEqual(al.leer(r, {}), {"x": 1})

    def test_guarda_la_version_anterior_en_bak(self):
        r = os.path.join(self.tmp, "a.json")
        al.escribir(r, {"v": 1})
        al.escribir(r, {"v": 2})
        with open(r + ".bak", encoding="utf8") as fh:
            self.assertEqual(json.load(fh), {"v": 1})

    def test_archivo_danado_se_aparta_y_se_recupera_el_bak(self):
        r = os.path.join(self.tmp, "a.json")
        al.escribir(r, {"hechos": ["a"]})
        al.escribir(r, {"hechos": ["a", "b"]})
        with open(r, "w") as fh:
            fh.write('{"hechos": [')                      # truncado
        self.assertEqual(al.leer(r, {}), {"hechos": ["a"]})
        self.assertTrue(any(".corrupto-" in f for f in os.listdir(self.tmp)))
        self.assertTrue(al.problemas())                   # queda constancia para el panel de salud
        self.assertEqual(al.leer(r, {}), {"hechos": ["a"]})   # y el archivo vuelve a estar sano

    def test_danado_sin_bak_no_se_pierde_en_silencio(self):
        r = os.path.join(self.tmp, "b.json")
        with open(r, "w") as fh:
            fh.write("no es json")
        self.assertEqual(al.leer(r, {"vacio": True}), {"vacio": True})
        self.assertTrue(any(".corrupto-" in f for f in os.listdir(self.tmp)))   # el original se conserva apartado
        self.assertTrue(al.problemas())

    def test_un_fallo_al_escribir_se_registra(self):
        r = os.path.join(self.tmp, "c.json")
        self.assertFalse(al.escribir(r, {"x": object()}))     # no serializable
        self.assertFalse(os.path.exists(r))
        self.assertFalse(os.path.exists(r + ".tmp"))
        self.assertTrue(al.problemas())
        with open(os.path.join(self.tmp, "ranvi.log"), encoding="utf8") as fh:
            self.assertIn("No pude guardar c.json", fh.read())

    def test_copia_diaria_rotativa(self):
        datos, copias = os.path.join(self.tmp, "datos"), os.path.join(self.tmp, "datos", "copias")
        os.makedirs(datos)
        al.escribir(os.path.join(datos, "notas.json"), {"n": 1})
        base = datetime.date(2026, 12, 1)
        for i in range(10):
            self.assertTrue(al.copia_diaria(datos, copias, base + datetime.timedelta(days=i)))
        self.assertIsNone(al.copia_diaria(datos, copias, base + datetime.timedelta(days=9)))   # una por día
        dias = sorted(os.listdir(copias))
        self.assertEqual(len(dias), 7)
        self.assertEqual(dias[-1], "2026-12-10")
        self.assertTrue(os.path.exists(os.path.join(copias, dias[-1], "notas.json")))
        self.assertFalse(any(f.endswith(".parcial") for f in dias))

    def test_rotacion_del_registro(self):
        al.MAX_LOG, antes = 200, al.MAX_LOG
        try:
            for i in range(30):
                al.registrar("linea %d con algo de texto" % i)
        finally:
            al.MAX_LOG = antes
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "ranvi.log.1")))


class TestServidor(Base):
    """El manejador real, con un estado mínimo (sin escáneres ni hilos)."""

    @classmethod
    def setUpClass(cls):
        pass

    def setUp(self):
        super().setUp()
        al.configurar(self.tmp)
        # el estado vive en la carpeta temporal: NUNCA en la carpeta de datos real de la app
        self.data["estado_vigilancia"] = os.path.join(self.tmp, "estado", "vigilancia.json")
        st = sv.Estado.__new__(sv.Estado)
        st.cfg = self.cfg()
        st.token, st.token_app = secrets.token_urlsafe(18), secrets.token_urlsafe(18)
        st.lock, st.lock_pesado, st.lock_indice = threading.Lock(), threading.Lock(), threading.Lock()
        st.build, st.dir_datos = "prueba", self.tmp
        st.estaticos = {}
        for n in sorted(os.listdir(UI)):
            with open(os.path.join(UI, n), encoding="utf8") as fh:
                st.estaticos[n] = (fh.read(), "text/javascript" if n.endswith(".js") else "text/css" if n.endswith(".css") else "text/html")
        st.html = st.estaticos["index.html"][0]
        st._indice, st._indice_t, st.soltados = None, 0.0, []
        st.escaner = types.SimpleNamespace(ultimo=0.0, en_curso=False, progreso=(0, 0))
        st.limpieza = None
        sv.ST = st
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), sv.Manejador)
        st.puerto = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.st = st

    def test_el_estado_de_las_pruebas_es_temporal(self):
        self.assertTrue(self.st.cfg.ruta_estado.startswith(self.tmp))

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        sv.ST = None
        super().tearDown()

    def pedir(self, metodo, ruta, cuerpo=None, token=True, host=None, cabeceras=None):
        c = http.client.HTTPConnection("127.0.0.1", self.st.puerto, timeout=5)
        h = {"Host": host or "127.0.0.1:%d" % self.st.puerto}
        if token:
            h["X-Token"] = self.st.token
        h.update(cabeceras or {})
        datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
        if datos is not None:
            h["Content-Type"] = "application/json"
        c.request(metodo, ruta, body=datos, headers=h)
        r = c.getresponse()
        cont = r.read().decode("utf8")
        out = (r.status, dict(r.getheaders()), cont)
        c.close()
        return out

    # -- página, CSP y archivos de la interfaz
    def test_pagina_lleva_el_token_en_meta_y_sin_scripts_en_linea(self):
        st, h, cuerpo = self.pedir("GET", "/", token=False)
        self.assertEqual(st, 200)
        self.assertIn('<meta name="ranvi-token" content="%s">' % self.st.token, cuerpo)
        self.assertNotIn("__TOKEN__", cuerpo)
        self.assertEqual(re.findall(r"<script(?![^>]*\bsrc=)[^>]*>", cuerpo), [])      # ningún <script> en línea
        self.assertIsNone(re.search(r"\son[a-z]+\s*=", cuerpo))                        # ni manejadores en línea

    def test_csp_estricta(self):
        _, h, _ = self.pedir("GET", "/", token=False)
        csp = h["Content-Security-Policy"]
        self.assertIn("script-src 'self'", csp)
        self.assertNotRegex(csp, r"script-src[^;]*unsafe-inline")
        self.assertNotRegex(csp, r"script-src[^;]*unsafe-eval")
        for pieza in ("object-src 'none'", "base-uri 'none'", "form-action 'none'", "frame-ancestors 'none'"):
            self.assertIn(pieza, csp)

    def test_archivos_de_la_interfaz(self):
        st, h, cuerpo = self.pedir("GET", "/ui/base.js", token=False)
        self.assertEqual(st, 200)
        self.assertIn("javascript", h["Content-Type"])
        self.assertNotIn("__TOKEN__", cuerpo)
        self.assertEqual(self.pedir("GET", "/ui/app.css", token=False)[0], 200)
        self.assertEqual(self.pedir("GET", "/ui/no_existe.js", token=False)[0], 404)
        self.assertEqual(self.pedir("GET", "/ui/../servidor.py", token=False)[0], 404)
        # cada <script src> del HTML existe y se sirve
        _, _, html = self.pedir("GET", "/", token=False)
        for src in re.findall(r'<script src="(/ui/[^"]+)"', html):
            self.assertEqual(self.pedir("GET", src, token=False)[0], 200, src)

    def test_el_codigo_de_la_interfaz_no_usa_eval_ni_manejadores_en_linea(self):
        js = ""
        for n in sorted(os.listdir(UI)):
            if n.endswith(".js"):
                with open(os.path.join(UI, n), encoding="utf8") as fh:
                    js += fh.read() + "\n"
        for prohibido in ("eval(", "new Function", "document.write", "javascript:", "insertAdjacentHTML"):
            self.assertNotIn(prohibido, js)
        self.assertIsNone(re.search(r"""[\s'"]on[a-z]+=['"]""", js.replace("el.onclick=", "")),
                          "un atributo on…= dentro de HTML construido: la CSP lo bloquearía")

    # -- autorización y Host
    def test_sin_token_o_con_host_ajeno_no_hay_acceso(self):
        self.assertEqual(self.pedir("POST", "/api/buscar", {"q": "x"}, token=False)[0], 403)
        self.assertEqual(self.pedir("POST", "/api/buscar", {"q": "x"}, host="evil.example")[0], 403)
        self.assertEqual(self.pedir("GET", "/api/salud", token=False)[0], 403)
        self.assertEqual(self.pedir("GET", "/ui/app.js", token=False, host="evil.example")[0], 403)

    def test_content_length_negativo_no_cuelga_el_hilo(self):
        st, _, _ = self.pedir("POST", "/api/buscar", {"q": "x"}, cabeceras={"Content-Length": "-1"})
        self.assertEqual(st, 400)

    def test_cuerpo_demasiado_grande(self):
        st, _, _ = self.pedir("POST", "/api/buscar", {"q": "x"}, cabeceras={"Content-Length": str(sv.MAX_CUERPO + 1)})
        self.assertEqual(st, 413)

    def test_salud(self):
        st, _, cuerpo = self.pedir("GET", "/api/salud")
        d = json.loads(cuerpo)
        self.assertEqual(st, 200)
        self.assertEqual(d["build"], "prueba")
        self.assertIn("problemas", d)
        self.assertEqual({f["id"] for f in d["fuentes"]}, {"documentos", "calendario", "correo_plazos", "correo", "agentica", "limpieza"})
        self.assertEqual(d["fuentes"][0]["cuando"], 0.0)       # nunca revisado: la interfaz lo dice, no inventa una hora

    # -- interfaz (paso 2)
    def test_la_interfaz_trae_lo_que_los_modulos_buscan(self):
        _, _, html = self.pedir("GET", "/", token=False)
        ids = set(re.findall(r'\bid="([^"]+)"', html))
        for n in ("salud.js", "paleta.js", "accesibilidad.js"):
            with open(os.path.join(UI, n), encoding="utf8") as fh:
                for i in re.findall(r'\$\("#([A-Za-z0-9_-]+)"\)', fh.read()):
                    self.assertIn(i, ids, "%s busca #%s y el HTML no lo tiene" % (n, i))
        for k in ("plazos", "agenda", "correos", "esperando", "notas", "equipo", "organizar", "buscar", "soltar", "recientes",
                  "resumen", "limpieza", "salud"):
            self.assertIn('data-fx="%s"' % k, html)
        self.assertIn('id="rqMas"', html)
        # fusiones: Esperando es pestaña de Correos y Recientes vive dentro de Buscar (los recuadros quedan ocultos)
        self.assertEqual(html.count('class="fx-tab"'), 4)
        self.assertRegex(html, r'data-fx="esperando" hidden')
        self.assertRegex(html, r'data-fx="recientes" hidden')
        self.assertEqual(html.count('id="recLista"'), 1)
        self.assertNotIn('id="fx-recientes"', html)
        self.assertLess(html.index('id="fx-buscar"'), html.index('id="recLista"'))
        self.assertLess(html.index('id="recLista"'), html.index('id="fx-plazos"'))
        self.assertEqual(html.count('class="rq-grupo"'), 3)

    def test_tamano_del_texto_se_guarda_sin_pisar_el_menu(self):
        self.pedir("POST", "/api/ui/guardar", {"panel_contraido": True})
        st, _, c = self.pedir("POST", "/api/ui/guardar", {"zoom": 1.2})
        self.assertEqual(json.loads(c)["zoom"], 1.2)
        _, _, c = self.pedir("POST", "/api/ui", {})
        d = json.loads(c)
        self.assertEqual((d["zoom"], d["panel_contraido"]), (1.2, True))
        _, _, c = self.pedir("POST", "/api/ui/guardar", {"zoom": 9})
        self.assertEqual(json.loads(c)["zoom"], 1.3)               # se recorta al máximo
        self.assertEqual(self.pedir("POST", "/api/ui/guardar", {"zoom": "grande"})[0], 400)

    def test_personaje_visual_se_guarda_y_se_valida(self):
        _, _, c = self.pedir("POST", "/api/ui", {})
        self.assertEqual(json.loads(c)["personaje"], "clasico")        # sin elección: el Ranvi de siempre
        _, _, c = self.pedir("POST", "/api/ui/guardar", {"personaje": "lab"})
        self.assertEqual(json.loads(c)["personaje"], "lab")
        _, _, c = self.pedir("POST", "/api/ui", {})
        self.assertEqual(json.loads(c)["personaje"], "lab")
        self.assertEqual(self.pedir("POST", "/api/ui/guardar", {"personaje": "otro"})[0], 400)
        _, _, c = self.pedir("POST", "/api/ui/guardar", {"zoom": 1.1})   # otras preferencias no la pisan
        self.assertEqual(json.loads(c)["personaje"], "lab")

    def test_tema_claro_se_guarda_y_se_valida(self):
        _, _, c = self.pedir("POST", "/api/ui", {})
        self.assertIsNone(json.loads(c)["tema"])                       # sin elección: sigue al Mac
        _, _, c = self.pedir("POST", "/api/ui/guardar", {"tema": "claro"})
        self.assertEqual(json.loads(c)["tema"], "claro")
        self.pedir("POST", "/api/ui/guardar", {"zoom": 1.1})            # otro ajuste no pisa el tema
        self.assertEqual(json.loads(self.pedir("POST", "/api/ui", {})[2])["tema"], "claro")
        self.assertEqual(self.pedir("POST", "/api/ui/guardar", {"tema": "<script>"})[0], 400)
        self.pedir("POST", "/api/ui/guardar", {"tema": None})
        self.assertIsNone(json.loads(self.pedir("POST", "/api/ui", {})[2])["tema"])

    def test_interfaz_tiene_cinco_recuadros_con_pestanas_y_boton_de_tema(self):
        import re
        html = self.pedir("GET", "/")[2]
        visibles = re.findall(r'<button class="rq" data-fx="(\w+)"(?! hidden)', html)
        self.assertEqual(sorted(visibles), sorted(["plazos", "correos", "notas", "equipo", "organizar", "salud"]))
        for k in ("agenda", "resumen", "buscar", "soltar", "limpieza", "esperando", "recientes"):
            self.assertRegex(html, r'data-fx="%s" hidden' % k)          # siguen en el HTML (ids intactos) como pestañas
        self.assertIn('id="btnTema"', html)
        self.assertIn('/ui/tema.js', html)
        self.assertEqual(self.pedir("GET", "/ui/tema.js")[0], 200)

    # -- búsqueda por contenido
    def test_busqueda_por_contenido_es_segura(self):
        import ranvi_core as oc
        cfg = types.SimpleNamespace(doc=self.tmp)
        # comillas, comodines y operadores no llegan a la expresión de Spotlight: solo letras y números
        for q in ['" || kMDItemDisplayName == "*', "a'; rm -rf /", "*", "  ", "x"]:
            self.assertIsInstance(oc.buscar_contenido(cfg, q), list)
        self.assertEqual(oc.buscar_contenido(types.SimpleNamespace(doc="/no/existe"), "informe"), [])
        txt = "Introducción larga. " * 10 + "El PLAZO de entrega es el 15 de diciembre. " + "Cierre. " * 10
        frag = oc._fragmento(txt, ["plazo"])
        self.assertIn("PLAZO de entrega", frag)
        self.assertLess(len(frag), 170)
        self.assertEqual(oc._fragmento("nada que ver", ["xyz"]), "")

    # -- informe semanal local
    def test_informe_semanal_local(self):
        import agenda as ag
        import datetime as dt
        g = lambda n, e, h: {"nombre": n, "eventos": e, "horas": h, "dia_mas_cargado": None,
                             "lista": [{"inicio": "2026-12-09T10:00:00", "hora": "10:00", "titulo": "Mesa de planes"}] if e else []}
        r = {"desde": "2026-12-07", "hasta": "2026-12-13", "grupos": {"trabajo": g("Trabajo", 1, 1.0), "emprendimiento": g("Emprendimiento", 0, 0)},
             "plazos": {"total": 2, "hechos": 1, "atendidos": 0, "vencidos": 0, "pendientes": 1, "por_fuente": {}, "lista": [
                 {"titulo": "Informe pares", "fecha": "2026-12-08", "fuente": "correo", "hecho": True, "atendido": False, "habiles": 0},
                 {"titulo": "Radicar PROG", "fecha": "2026-12-11", "fuente": "documento", "hecho": False, "atendido": False, "habiles": 3}]},
             "organizados": 4, "limpiados": 0, "documentos": {"total": 5, "por_proceso": [{"proceso": "PROG", "n": 5}]}}
        md = ag.informe_markdown(r, None)
        self.assertIn("# Informe semanal: lun 7 dic a dom 13 dic", md)
        self.assertIn("Plazo cumplido: Informe pares", md)
        self.assertIn("Radicar PROG (pendiente)", md)
        self.assertIn("Prioridades para la próxima semana", md)
        cfg = types.SimpleNamespace(doc=self.tmp)
        a1 = ag.guardar_informe(cfg, md, dt.date(2026, 12, 8))
        a2 = ag.guardar_informe(cfg, md, dt.date(2026, 12, 8))             # el mismo día no sobrescribe
        self.assertNotEqual(a1, a2)
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, a1)) and os.path.isfile(os.path.join(self.tmp, a2)))
        import plazos as pz
        self.assertIn("Informes semanales", pz.CARPETAS_PROPIAS)           # el escáner de plazos no lee sus propios informes

    # -- exportar
    def test_exportar_csv_e_ics(self):
        import exportar as ex
        import datetime as dt
        filas = [{"fecha": "2026-12-15", "habiles": 4, "titulo": '=HYPERLINK("http://x")', "fuente": "Correo", "donde": "U · Ana",
                  "motivo": "Fecha límite, con coma", "confianza": "alta", "estado": "pendiente"}]
        c = ex.csv_de(ex.COL_PLAZOS, filas)
        self.assertTrue(c.startswith("\ufeffFecha"))
        self.assertIn("'=HYPERLINK", c)                                  # una celda no se convierte en fórmula
        self.assertIn('"Fecha límite, con coma"', c)
        p = dict(filas[0], id="abc", frase="Plazo: 15 de diciembre; entregar,\nya", titulo="Informe " + "largo " * 30)
        ics = ex.ics_de_plazos([p], dt.datetime(2026, 12, 8, 12, 0))
        self.assertIn("DTSTART;VALUE=DATE:20261215", ics)
        self.assertIn("DTEND;VALUE=DATE:20261216", ics)
        self.assertIn("\\;", ics.replace("\r\n ", ""))                 # el punto y coma se escapa (tras desplegar líneas)
        self.assertTrue(all(len(l.encode("utf8")) <= 75 for l in ics.split("\r\n")))
        self.assertEqual(ics.count("BEGIN:VEVENT"), ics.count("END:VEVENT"))
        self.assertEqual(ex.plazos_para_exportar([{"estado": "hecho"}, {"estado": "pospuesto"}, {"estado": "pendiente", "x": 1}]), [{"estado": "pendiente", "x": 1}])
        cfg = types.SimpleNamespace(ruta_estado=os.path.join(self.tmp, "estado", "v.json"))
        for i in range(25):
            ex.guardar(cfg, "Ranvi_x", "csv", "a", dt.datetime(2026, 12, 8, 12, 0, i))
        self.assertEqual(len(os.listdir(os.path.join(self.tmp, "estado", "exportaciones"))), ex.CONSERVAR)

    def test_historial_de_tandas_trae_ejemplos(self):
        import ranvi_core as oc
        self.assertIsInstance(oc.listar_lotes(types.SimpleNamespace(dir_registro="/no/existe")), list)

    # -- abrir seguro
    def test_no_ejecuta_programas_guardados_en_documentos(self):
        for nombre in ("Instalar.command", "script.sh", "Herramienta.app", "limpiar.scpt", "enlace.webloc"):
            self.mk("Varios/" + nombre, b"#!/bin/sh\necho hola\n")
        mostradas, abiertas = [], []
        with mock.patch.object(sv.pl, "revelar", side_effect=mostradas.append), mock.patch.object(sv.pl, "abrir", side_effect=abiertas.append):
            for nombre in ("Instalar.command", "script.sh", "Herramienta.app", "limpiar.scpt", "enlace.webloc"):
                st, _, cuerpo = self.pedir("POST", "/api/abrir", {"ruta": "Varios/" + nombre})
                self.assertEqual(st, 200, cuerpo)
                self.assertIn("aviso", json.loads(cuerpo))
        self.assertEqual(len(mostradas), 5)
        self.assertEqual(abiertas, [])                                              # solo se muestran en el explorador, nunca se abren

    def test_un_documento_normal_si_se_abre(self):
        self.mk("Varios/Informe.pdf", b"%PDF" * 100)
        mostradas, abiertas = [], []
        with mock.patch.object(sv.pl, "revelar", side_effect=mostradas.append), mock.patch.object(sv.pl, "abrir", side_effect=abiertas.append):
            st, _, cuerpo = self.pedir("POST", "/api/abrir", {"ruta": "Varios/Informe.pdf"})
        self.assertEqual(st, 200)
        self.assertNotIn("aviso", json.loads(cuerpo))
        self.assertEqual(len(abiertas), 1)
        self.assertEqual(mostradas, [])

    def test_no_abre_fuera_de_documentos(self):
        with mock.patch.object(sv.pl, "revelar") as mostrar, mock.patch.object(sv.pl, "abrir") as abrir:
            st, _, _ = self.pedir("POST", "/api/abrir", {"ruta": "../../etc/hosts"})
        self.assertEqual(st, 400)
        mostrar.assert_not_called()
        abrir.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=1)
