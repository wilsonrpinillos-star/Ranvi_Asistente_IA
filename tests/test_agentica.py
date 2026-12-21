# -*- coding: utf-8 -*-
"""Pruebas de la conexión con Agentica (fases 6.2, 6.3 y 6.4) contra un Agentica de mentira en 127.0.0.1.

Cubre: leer lo que copia «Copiar para Ranvi», canjear el código, que la clave nunca se escriba en disco, consultar,
agrupar «Equipo», 401 → «vuelve a conectar», sin conexión → se conserva lo anterior, no seguir redirecciones,
desconectar (anula la clave en Agentica), «Lo primero» de Mi día con las aprobaciones, aprobar y devolver (con
motivo obligatorio y sin repetir lo que ya cambió en Agentica), el aviso del notch, uno por tarea, y asignar una tarea
desde Notas (propuesta, validación, sin duplicar si la red se corta, nota enlazada)."""
import base64
import datetime as dt
import http.server
import json
import os
import sys
import threading
import urllib.parse
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "engine"))
sys.path.insert(0, AQUI)
import agentica as at  # noqa: E402
import midia as md  # noqa: E402
import notas as nt  # noqa: E402
import plazos as pz  # noqa: E402
from test_vigilancia import BaseV  # noqa: E402

CLAVE = "rnv1.area." + "a" * 12 + "." + "b" * 64
AHORA = dt.datetime(2026, 12, 2, 10, 0).astimezone()


def iso(d):
    return d.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def tarea(i, estado, vence, quien=("advisor", "adv-1"), desde=None, **extra):
    t = {"id": "task-%d" % i, "title": "Tarea %d" % i, "category": "Informes", "priority": "media", "status": estado,
         "dueAt": iso(vence), "description": "", "assignees": [{"kind": quien[0], "id": quien[1]}],
         "deliverables": [], "history": [{"status": estado, "at": iso(desde or AHORA - dt.timedelta(hours=3))}]}
    t.update(extra)
    return t


class Falso:
    """Un Agentica mínimo: canje, lectura con clave, desconexión y una ruta que redirige."""

    def __init__(self):
        self.tareas = [
            tarea(1, "en_aprobacion", AHORA + dt.timedelta(days=2), desde=AHORA - dt.timedelta(days=3),
                  deliverables=[{"title": "Informe final", "type": "informe", "location": "https://drive.test/x"}]),
            tarea(2, "pendiente", AHORA - dt.timedelta(days=1), ("agent", "ag-1")),
            tarea(3, "en_progreso", AHORA + dt.timedelta(hours=5)),
            tarea(4, "correcciones", AHORA + dt.timedelta(days=4), reviewNote="Falta la firma"),
            tarea(5, "pendiente", AHORA + dt.timedelta(days=6), ("agent", "ag-1")),
            tarea(6, "completada", AHORA - dt.timedelta(days=9)),
        ]
        self.clave_valida = True
        self.revocada = False
        self.categorias = [{"id": "cat-informes", "name": "Informes", "active": True},
                           {"id": "cat-actas", "name": "Actas", "active": True},
                           {"id": "cat-vieja", "name": "Vieja", "active": False}]
        self.agentes = [{"id": "ag-1", "name": "Angie", "area": "RC", "categories": ["Informes", "Actas"]},
                        {"id": "ag-2", "name": "Diego", "area": "PA", "status": "inactivo", "categories": ["Actas"]}]
        self.asesores = [{"id": "adv-1", "name": "Ana", "area": "AA", "active": True, "categories": ["Informes"]},
                         {"id": "adv-2", "name": "Pedro Gómez", "area": "AA", "active": False, "categories": ["Actas"]},
                         {"id": "adv-3", "name": "Luis", "area": "AA", "active": True, "categories": ["Vieja"]}]
        self.cortar_al_crear = False
        self.estado_adjunto = 201                    # lo que responde la ruta de archivos (404 = Agentica anterior)
        self.pedidos = []
        falso = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _resp(self, codigo, obj, extra=None):
                b = json.dumps(obj).encode()
                self.send_response(codigo)
                for k, v in (extra or {}).items():
                    self.send_header(k, v)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def _auth(self):
                return falso.clave_valida and self.headers.get("Authorization") == "Bearer " + CLAVE

            def do_POST(self):
                crudo = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                ruta = self.path.split("?")[0].split("/")
                if len(ruta) == 5 and ruta[1:3] == ["api", "tasks"] and ruta[4] == "attachments":     # archivo de apoyo
                    falso.pedidos.append(("POST", self.path, crudo, self.headers.get("Authorization"),
                                          self.headers.get("Content-Type")))
                    if not self._auth():
                        return self._resp(401, {"error": "La clave de Ranvi no es válida", "code": "clave-ranvi"})
                    t = next((x for x in falso.tareas if x["id"] == ruta[3]), None)
                    if falso.estado_adjunto != 201 or not t:
                        return self._resp(falso.estado_adjunto if falso.estado_adjunto != 201 else 404,
                                          {"error": "No se pudo adjuntar."})
                    nombre = urllib.parse.unquote(self.path.split("nombre=", 1)[1])
                    t["attachments"] = [{"id": "file-1", "name": nombre, "size": len(crudo)}]
                    return self._resp(201, {"task": t})
                cuerpo = json.loads(crudo or b"{}")
                falso.pedidos.append(("POST", self.path, cuerpo, self.headers.get("Authorization")))
                if self.path == "/api/ranvi/canjear":
                    if cuerpo.get("codigo") == "area.ABCD2345":
                        return self._resp(200, {"clave": CLAVE, "expiresAt": "2027-05-31T00:00:00.000Z",
                                                "cuenta": {"displayName": "Usuario"},
                                                "organizacion": {"id": "area", "nombre": "Agentica"}})
                    return self._resp(400, {"error": "El código no es válido o ya venció."})
                if self.path == "/api/tasks":
                    if not self._auth():
                        return self._resp(401, {"error": "La clave de Ranvi no es válida", "code": "clave-ranvi"})
                    cat = next((c for c in falso.categorias if c["name"] == cuerpo.get("category")), None)
                    a = (cuerpo.get("assignees") or [{}])[0]
                    m = next((x for x in falso.agentes + falso.asesores if x["id"] == a.get("id")), None)
                    if not cat or not m or cuerpo["category"] not in m["categories"]:
                        return self._resp(400, {"error": "%s no tiene asignada la categoría." % (m or {}).get("name")})
                    t = {"id": "task-%d" % (100 + len(falso.tareas)), "title": cuerpo["title"],
                         "category": cuerpo["category"], "priority": cuerpo.get("priority", "media"),
                         "status": "pendiente", "dueAt": cuerpo["dueAt"], "description": cuerpo.get("description", ""),
                         "assignees": cuerpo["assignees"], "deliverables": [],
                         "history": [{"status": "pendiente", "at": iso(AHORA), "via": "ranvi"}], "source": "ranvi"}
                    falso.tareas.append(t)
                    if falso.cortar_al_crear:                 # la tarea llegó, pero la respuesta se pierde
                        self.close_connection = True
                        return
                    return self._resp(201, {"task": t})
                partes = self.path.split("/")
                if len(partes) == 5 and partes[1:3] == ["api", "tasks"] and partes[4] == "transition":
                    if not self._auth():
                        return self._resp(401, {"error": "La clave de Ranvi no es válida", "code": "clave-ranvi"})
                    t = next((x for x in falso.tareas if x["id"] == partes[3]), None)
                    if not t:
                        return self._resp(404, {"error": "Tarea no encontrada."})
                    if t["status"] != "en_aprobacion" or cuerpo.get("to") not in ("completada", "correcciones"):
                        return self._resp(409, {"error": "No se puede pasar a ese estado."})
                    if cuerpo["to"] == "correcciones" and not str(cuerpo.get("note", "")).strip():
                        return self._resp(422, {"error": "Indica qué debe corregirse.", "needs": "note"})
                    t["status"] = cuerpo["to"]
                    t["history"].append({"status": cuerpo["to"], "at": iso(AHORA), "via": "ranvi"})
                    if cuerpo["to"] == "correcciones":
                        t["reviewNote"] = cuerpo["note"]
                    return self._resp(200, {"task": t})
                self._resp(404, {})

            def do_DELETE(self):
                falso.pedidos.append(("DELETE", self.path, None, self.headers.get("Authorization")))
                if self.path == "/api/ranvi/yo" and self._auth():
                    falso.revocada = True
                    return self._resp(200, {"ok": True})
                self._resp(401, {"error": "no"})

            def do_GET(self):
                falso.pedidos.append(("GET", self.path, None, self.headers.get("Authorization")))
                if self.path == "/api/redirige":
                    return self._resp(302, {}, {"Location": "http://127.0.0.1:1/robar"})
                if not self._auth():
                    return self._resp(401, {"error": "La clave de Ranvi no es válida", "code": "clave-ranvi"})
                datos = {"/api/tasks": {"tasks": falso.tareas},
                         "/api/categories": {"categories": falso.categorias},
                         "/api/agents": {"agents": falso.agentes},
                         "/api/advisors": {"advisors": falso.asesores}}
                if self.path in datos:
                    return self._resp(200, datos[self.path])
                self._resp(404, {})

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.origen = "http://127.0.0.1:%d" % self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def cerrar(self):
        self.srv.shutdown()
        self.srv.server_close()


class BaseA(BaseV):
    def setUp(self):
        super().setUp()
        at._memoria["clave"] = None
        self.falso = Falso()
        self.addCleanup(self.falso.cerrar)
        self.cfg = self.cfgv()

    def conectar(self):
        r = at.conectar(self.cfg, "%s area.ABCD2345" % self.falso.origen, "MacBook de prueba")
        self.assertTrue(r.get("ok"), r)
        return r


class TestPegadoYDireccion(unittest.TestCase):
    def test_lo_que_copia_agentica(self):
        o, c, e = at.leer_pegado("https://agentica.ejemplo.edu.co area.ABCD2345")
        self.assertEqual((o, c, e), ("https://agentica.ejemplo.edu.co", "area.ABCD2345", ""))
        o, c, e = at.leer_pegado("  https://agentica.ejemplo.edu.co/panel?tab=ranvi   area.abcd-2345 ")
        self.assertEqual((o, c), ("https://agentica.ejemplo.edu.co", "area.abcd-2345"))

    def test_rechaza_lo_que_no_es_https_ni_tiene_codigo(self):
        self.assertTrue(at.leer_pegado("http://agentica.ejemplo.edu.co area.ABCD2345")[2])
        self.assertTrue(at.leer_pegado("https://agentica.ejemplo.edu.co")[2])
        self.assertTrue(at.leer_pegado("area.ABCD2345")[2])
        self.assertTrue(at.leer_pegado("https://x.co ABCD2345")[2])
        self.assertIsNone(at.origen_valido("https://usuario:clave@x.co"))
        self.assertIsNone(at.origen_valido("ftp://x.co"))
        self.assertEqual(at.origen_valido("http://localhost:3000/x"), "http://localhost:3000")   # solo en pruebas


class TestConexion(BaseA):
    def test_conectar_guarda_la_cuenta_y_no_la_clave(self):
        r = self.conectar()
        self.assertEqual(r["clave"], CLAVE)                  # solo para la app (Llavero)
        self.assertEqual((r["cuenta"], r["organizacion"]["nombre"]), ("Usuario", "Agentica"))
        self.assertTrue(at.tiene_clave())
        with open(at._ruta(self.cfg), encoding="utf8") as fh:
            self.assertNotIn(CLAVE.split(".")[-1], fh.read())
        canje = self.falso.pedidos[0]
        self.assertEqual((canje[1], canje[2]["equipo"]), ("/api/ranvi/canjear", "MacBook de prueba"))
        self.assertNotIn(CLAVE.split(".")[-1], json.dumps(at.equipo(self.cfg, AHORA)))   # la ventana nunca la ve

    def test_codigo_rechazado_y_sin_conexion(self):
        r = at.conectar(self.cfg, "%s area.ZZZZ9999" % self.falso.origen)
        self.assertIn("no es válido", r["error"])
        self.assertFalse(at.tiene_clave())
        r = at.conectar(self.cfg, "http://127.0.0.1:1 area.ABCD2345")
        self.assertIn("No pude llegar", r["error"])

    def test_al_arrancar_la_app_pasa_la_clave_solo_para_su_direccion(self):
        self.conectar()
        at._memoria["clave"] = None
        self.assertIn("error", at.fijar_clave(self.cfg, "https://otro.ejemplo.co", CLAVE))
        self.assertIn("error", at.fijar_clave(self.cfg, self.falso.origen, "rnv1.malformada"))
        self.assertEqual(at.fijar_clave(self.cfg, self.falso.origen, CLAVE), {"ok": True})

    def test_no_sigue_redirecciones(self):
        st, _ = at.pedir(self.falso.origen, "/api/redirige", clave=CLAVE)
        self.assertEqual(st, 302)
        self.assertEqual([p[1] for p in self.falso.pedidos], ["/api/redirige"])

    def test_desconectar_anula_la_clave_en_agentica_y_olvida(self):
        self.conectar()
        r = at.desconectar(self.cfg)
        self.assertEqual((r["ok"], r["anulada"]), (True, True))
        self.assertTrue(self.falso.revocada)
        self.assertFalse(at.tiene_clave())
        self.assertFalse(at.equipo(self.cfg, AHORA)["conectado"])


class TestEquipo(BaseA):
    def test_grupos(self):
        self.conectar()
        self.assertTrue(at.consultar(self.cfg)["ok"])
        r = at.equipo(self.cfg, AHORA)
        g = r["grupos"]
        self.assertEqual([x["id"] for x in g["aprobar"]], ["task-1"])
        self.assertEqual(g["aprobar"][0]["entregables"][0]["donde"], "https://drive.test/x")
        self.assertEqual(g["aprobar"][0]["quien"], "Ana (asesor)")
        self.assertEqual([x["id"] for x in g["vencidas"]], ["task-2"])
        self.assertEqual(g["vencidas"][0]["principal"], "Angie (gestor)")
        self.assertEqual([x["id"] for x in g["por_vencer"]], ["task-3"])
        self.assertEqual([x["id"] for x in g["devueltas"]], ["task-4"])
        self.assertEqual(g["devueltas"][0]["nota_revision"], "Falta la firma")
        self.assertEqual([(b["responsable"], [x["id"] for x in b["tareas"]]) for b in g["resto"]],
                         [("Angie (gestor)", ["task-5"])])
        self.assertEqual(r["cifras"], {"aprobar": 1, "vencidas": 1, "por_vencer": 1, "devueltas": 1, "abiertas": 3})
        self.assertEqual(g["aprobar"][0]["categoria_nombre"], "Informes")

    def test_clave_que_ya_no_vale_pide_reconectar(self):
        self.conectar()
        at.consultar(self.cfg)
        self.falso.clave_valida = False
        r = at.consultar(self.cfg)
        self.assertIn("Vuelve a conectar", r["error"])
        e = at.equipo(self.cfg, AHORA)
        self.assertEqual(e["problema"], "clave")
        self.assertEqual(e["cifras"]["aprobar"], 1)          # se sigue mostrando lo último descargado

    def test_sin_conexion_conserva_lo_anterior(self):
        self.conectar()
        at.consultar(self.cfg)
        self.falso.cerrar()
        r = at.consultar(self.cfg)
        self.assertIn("sin conexión", r["error"])
        self.assertEqual(at.equipo(self.cfg, AHORA)["cifras"]["vencidas"], 1)

    def test_lo_que_ve_la_ventana_nunca_trae_la_clave_error(self):
        # el servidor responde 400 a cualquier respuesta con «error»: Equipo y su resumen no deben traerla
        self.assertNotIn("error", at.equipo(self.cfg, AHORA))
        self.conectar()
        at.consultar(self.cfg)
        self.assertNotIn("error", at.equipo(self.cfg, AHORA))
        self.assertNotIn("error", at.resumen(self.cfg, AHORA))

    def test_sin_conectar(self):
        self.assertIn("no está conectado", at.consultar(self.cfg)["error"])
        self.assertEqual(at.equipo(self.cfg, AHORA)["grupos"], {})


class TestMiDia(BaseA):
    def test_las_aprobaciones_entran_en_lo_primero(self):
        self.conectar()
        at.consultar(self.cfg)
        r = md.hoy(self.cfg, ahora=AHORA, org={})
        apr = [x for x in r["lo_primero"] if x["tipo"] == "aprobar"]
        self.assertEqual(len(apr), 1)
        self.assertEqual(apr[0]["puntos"], 70)                # lleva 3 días esperando
        self.assertIn("Espera tu aprobación hace 3 días", apr[0]["etiqueta"])
        self.assertEqual(r["bloques"]["equipo"]["aprobar"], 1)
        self.assertIn("esperan mi aprobación", r["texto_claude"])

    def test_sin_agentica_mi_dia_no_cambia(self):
        r = md.hoy(self.cfg, ahora=AHORA, org={})
        self.assertFalse(r["bloques"]["equipo"]["conectado"])
        self.assertFalse([x for x in r["lo_primero"] if x["tipo"] == "aprobar"])



class TestAprobarYDevolver(BaseA):
    def conectar(self):
        r = super().conectar()
        at.consultar(self.cfg)                      # como la app: conectar y descargar
        return r

    def transiciones(self):
        return [p for p in self.falso.pedidos if p[1].endswith("/transition")]

    def test_aprobar_actualiza_agentica_y_lo_descargado(self):
        self.conectar()
        r = at.decidir(self.cfg, "task-1", "aprobar")
        self.assertTrue(r.get("ok"), r)
        self.assertIn("Aprobada", r["mensaje"])
        self.assertNotIn("clave", json.dumps(r))
        metodo, ruta, cuerpo, auth = self.transiciones()[-1]
        self.assertEqual((ruta, cuerpo, auth), ("/api/tasks/task-1/transition", {"to": "completada"}, "Bearer " + CLAVE))
        self.assertEqual(at.equipo(self.cfg, AHORA)["cifras"]["aprobar"], 0)

    def test_devolver_exige_motivo_y_lo_envia(self):
        self.conectar()
        r = at.decidir(self.cfg, "task-1", "devolver", "   ")
        self.assertIn("corregirse", r["error"])
        self.assertEqual(self.transiciones(), [])                   # sin motivo no sale nada del Mac
        r = at.decidir(self.cfg, "task-1", "devolver", "Falta el anexo 3")
        self.assertTrue(r.get("ok"), r)
        self.assertEqual(self.transiciones()[-1][2], {"to": "correcciones", "note": "Falta el anexo 3"})
        self.assertEqual(at.equipo(self.cfg, AHORA)["cifras"]["devueltas"], 2)

    def test_si_ya_cambio_en_agentica_lo_dice_y_no_repite(self):
        self.conectar()
        self.falso.tareas[0]["status"] = "completada"              # alguien la aprobó desde la app web
        r = at.decidir(self.cfg, "task-1", "aprobar")
        self.assertTrue(r.get("cambio"), r)
        self.assertIn("ya cambió en Agentica", r["error"])
        self.assertIn("completada", r["error"])
        self.assertEqual(len(self.transiciones()), 1)               # un solo intento: Agentica decidió
        self.assertEqual(at.equipo(self.cfg, AHORA)["cifras"]["aprobar"], 0)   # y lo descargado ya está al día

    def test_clave_que_ya_no_vale(self):
        self.conectar()
        self.falso.clave_valida = False
        r = at.decidir(self.cfg, "task-1", "aprobar")
        self.assertIn("Vuelve a conectar", r["error"])
        self.assertEqual(at.estado(self.cfg)["error"], "clave")

    def test_rechaza_lo_que_no_es_una_tarea_o_una_accion(self):
        self.conectar()
        for tid, acc in (("../users", "aprobar"), ("", "aprobar"), ("task-1", "borrar")):
            self.assertTrue(at.decidir(self.cfg, tid, acc).get("error"))
        self.assertEqual(self.transiciones(), [])

    def test_sin_conectar(self):
        self.assertIn("no está conectado", at.decidir(self.cfg, "task-1", "aprobar")["error"])


class TestAvisoDelNotch(BaseA):
    def conectar(self):
        r = super().conectar()
        at.consultar(self.cfg)
        return r

    def test_un_aviso_por_tarea_que_entra_en_aprobacion(self):
        self.conectar()
        # Lo que ya esperaba al conectar se da por visto: el notch avisa lo que ENTRA en aprobación.
        self.assertFalse(at.aviso_aprobacion(self.cfg, ahora=AHORA)["mostrar"])
        self.assertFalse(at.aviso_aprobacion(self.cfg, ahora=AHORA)["mostrar"])
        self.falso.tareas.append(tarea(7, "en_aprobacion", AHORA + dt.timedelta(days=1), desde=AHORA - dt.timedelta(hours=1),
                                       deliverables=[{"title": "Acta", "type": "otro", "location": "https://drive.test/acta"},
                                                     {"title": "Nota", "type": "otro", "location": "en la carpeta"}]))
        at.consultar(self.cfg)
        a = at.aviso_aprobacion(self.cfg, ahora=AHORA)
        self.assertTrue(a["mostrar"], a)
        self.assertEqual((a["id"], a["titulo"], a["entregable"]),
                         ("task-7", "Lista para aprobar: Tarea 7", "https://drive.test/acta"))
        self.assertIn("Ana (asesor)", a["detalle"])
        self.assertTrue(at.aviso_aprobacion(self.cfg, marcar="task-7").get("ok"))
        self.assertFalse(at.aviso_aprobacion(self.cfg, ahora=AHORA)["mostrar"])

    def test_sin_conexion_no_avisa(self):
        self.assertFalse(at.aviso_aprobacion(self.cfg, ahora=AHORA)["mostrar"])
        self.assertTrue(at.aviso_aprobacion(self.cfg, marcar="../x").get("error"))


if __name__ == "__main__":
    unittest.main()


class TestAsignarDesdeNotas(BaseA):
    HOY = dt.date(2026, 12, 2)                    # miércoles

    def conectar(self):
        r = super().conectar()
        at.consultar(self.cfg)
        return r

    def nota(self, texto, **extra):
        n = nt.crear(self.cfg, texto, hoy=self.HOY)["nota"]
        if extra:
            e = nt.estado(self.cfg)
            nt._buscar(e, n["id"]).update(extra)
            nt._guardar(self.cfg, e)
        return nt.nota(self.cfg, n["id"])

    def creadas(self):
        return [p for p in self.falso.pedidos if p[:2] == ("POST", "/api/tasks")]

    def campos(self, **cambios):
        c = {"responsable": "advisor:adv-1", "categoria": "Informes", "titulo": "Informe de matrícula",
             "descripcion": "Con cifras del semestre", "fecha": "2026-12-07", "hora": "17:00", "prioridad": "media"}
        c.update(cambios)
        return c

    def test_plazo_por_defecto_sale_de_ajustes(self):
        import configuracion as cf
        self.conectar()
        cf.cambiar(self.cfg, {"notas.dias_tarea": 5, "notas.hora_vence": "12:30"})
        r = at.proponer(self.cfg, self.nota("Pedirle a Ana el informe"), self.HOY)
        self.assertEqual((r["fecha"], r["hora"]), (pz.sumar_habiles(self.HOY, 5).isoformat(), "12:30"))

    def test_sin_conexion_no_propone(self):
        r = at.proponer(self.cfg, self.nota("Pedirle a Ana el informe"), self.HOY)
        self.assertIn("no está conectado", r["error"])

    def test_propone_responsable_categoria_fecha_y_prioridad(self):
        self.conectar()
        r = at.proponer(self.cfg, self.nota("Pedirle a Ana el informe de matrícula"), self.HOY)
        self.assertTrue(r.get("ok"), r)
        self.assertEqual(r["propuesto"], "advisor:adv-1")
        self.assertEqual(r["categoria"], "Informes")            # Ana solo tiene una categoría
        self.assertEqual((r["fecha"], r["hora"], r["prioridad"]), ("2026-12-07", "17:00", "media"))   # 3 hábiles
        refs = [x["ref"] for x in r["responsables"]]
        self.assertEqual(refs, ["agent:ag-1", "advisor:adv-1"])  # sin el inactivo ni quien solo tiene una categoría apagada
        self.assertNotIn("Vieja", json.dumps(r["responsables"]))

    def test_usa_la_fecha_de_la_nota_y_la_persona_ya_elegida(self):
        self.conectar()
        n = self.nota("El acta del consejo", tipo="tarea", fecha="2026-12-10",
                      persona={"nombre": "Angie", "correo": "angie@x.test"})
        r = at.proponer(self.cfg, n, self.HOY)
        self.assertEqual((r["propuesto"], r["fecha"]), ("agent:ag-1", "2026-12-10"))
        self.assertEqual(r["categoria"], "")                    # dos categorías y ninguna usada antes: la eliges tú

    def test_dos_con_el_mismo_nombre_no_propone_a_nadie(self):
        self.falso.asesores.append({"id": "adv-9", "name": "Ana Ruiz", "area": "B", "active": True,
                                    "categories": ["Actas"]})
        self.conectar()
        r = at.proponer(self.cfg, self.nota("Pedirle a Ana el informe"), self.HOY)
        self.assertEqual((r["propuesto"], r["ambiguo"]), ("", True))

    def test_asignar_crea_la_tarea_y_recuerda_la_categoria(self):
        self.conectar()
        n = self.nota("Pedirle a Angie el acta")
        r = at.asignar(self.cfg, n, self.campos(responsable="agent:ag-1", categoria="Actas", prioridad="alta"), AHORA)
        self.assertTrue(r.get("ok"), r)
        self.assertIn("Angie", r["mensaje"])
        _, _, cuerpo, auth = self.creadas()[-1]
        self.assertEqual(auth, "Bearer " + CLAVE)
        self.assertEqual(cuerpo["assignees"], [{"kind": "agent", "id": "ag-1"}])
        self.assertEqual((cuerpo["category"], cuerpo["priority"], cuerpo["title"]), ("Actas", "alta", "Informe de matrícula"))
        vence = dt.datetime.fromisoformat(cuerpo["dueAt"].replace("Z", "+00:00")).astimezone()
        self.assertEqual((vence.date().isoformat(), vence.strftime("%H:%M")), ("2026-12-07", "17:00"))
        self.assertEqual(set(cuerpo), {"title", "description", "category", "priority", "assignees", "dueAt"})
        self.assertTrue(any(t["id"] == r["tarea"]["id"] for t in at.estado(self.cfg)["tareas"]))
        r2 = at.proponer(self.cfg, self.nota("Otra cosa para Angie"), self.HOY)
        self.assertEqual(r2["categoria"], "Actas")              # D8: la última usada con esa persona

    def test_valida_antes_de_enviar(self):
        self.conectar()
        n = self.nota("Pedirle a Ana el informe")
        casos = [(dict(responsable="advisor:adv-2"), "a quién"),             # inactivo
                 (dict(categoria="Actas"), "categorías de Ana"),
                 (dict(titulo="   "), "nombre de la tarea"),
                 (dict(titulo="x" * 201), "200"),
                 (dict(prioridad="urgente"), "Prioridad"),
                 (dict(fecha="2026-12-01"), "ya pasó"),
                 (dict(fecha=""), "fecha"),
                 (dict(hora="25:00"), "Hora")]
        for cambio, texto in casos:
            r = at.asignar(self.cfg, n, self.campos(**cambio), AHORA)
            self.assertIn(texto, r.get("error", ""), cambio)
        self.assertEqual(self.creadas(), [])                     # nada salió del Mac

    PDF = b"%PDF-1.7\nmaterial de apoyo"

    def adjunto(self, nombre="guía de apoyo.pdf", datos=None):
        return {"nombre": nombre, "datos": base64.b64encode(self.PDF if datos is None else datos).decode()}

    def test_el_archivo_se_valida_antes_de_crear_la_tarea(self):
        self.conectar()
        n = self.nota("Pedirle a Ana el informe")
        casos = [(self.adjunto("pagina.html", b"<script>1</script>"), "formato no admitido"),
                 (self.adjunto("vacio.pdf", b""), "vacío"),
                 (self.adjunto("enorme.pdf", b"%PDF-" + b"0" * at.MAX_ADJUNTO), "más de 4 MB"),
                 (self.adjunto("falso.pdf", b"<html></html>"), "no parece ser un archivo PDF"),
                 (self.adjunto("falso.docx", self.PDF), "no parece ser un archivo DOCX"),
                 (self.adjunto("binario.txt", b"MZ\x90\x00\x03"), "no parece ser un archivo TXT"),
                 ({"nombre": "a.pdf", "datos": "no es base64!!"}, "No pude leer"),
                 ({"nombre": "///", "datos": ""}, "nombre"),
                 ("raro", "no es válido")]
        for adj, texto in casos:
            r = at.asignar(self.cfg, n, self.campos(adjunto=adj), AHORA)
            self.assertIn(texto, r.get("error", ""), adj if isinstance(adj, str) else adj.get("nombre"))
        self.assertEqual(self.falso.pedidos[-1][0:2] == ("POST", "/api/tasks"), False)   # nada salió del Mac
        self.assertEqual(self.creadas(), [])

    def test_el_nombre_del_archivo_no_lleva_carpetas_ni_caracteres_raros(self):
        self.assertEqual(at.nombre_adjunto("../../etc/passwd.pdf"), "passwd.pdf")
        self.assertEqual(at.nombre_adjunto("C:\\Users\\ana\\informe PROG.pdf"), "informe PROG.pdf")
        self.assertEqual(at.nombre_adjunto('a"b<c>d|e:f*g?.txt'), "abcdefg.txt")
        largo = at.nombre_adjunto("x" * 300 + ".pdf")
        self.assertEqual((len(largo), largo.endswith(".pdf")), (120, True))

    def test_el_archivo_se_sube_a_la_tarea_ya_creada(self):
        self.conectar()
        r = at.asignar(self.cfg, self.nota("Pedirle a Ana el informe"), self.campos(adjunto=self.adjunto()), AHORA)
        self.assertTrue(r.get("ok"), r)
        self.assertEqual((r["adjunto"], r["adjunto_error"]), ("guía de apoyo.pdf", ""))
        self.assertIn("Con el archivo «guía de apoyo.pdf»", r["mensaje"])
        self.assertEqual(len(self.creadas()), 1)
        self.assertNotIn("adjunto", self.creadas()[0][2])                     # la tarea sale sin el archivo adentro
        sube = self.falso.pedidos[-1]
        self.assertEqual(sube[1], "/api/tasks/%s/attachments?nombre=gu%%C3%%ADa%%20de%%20apoyo.pdf" % r["tarea"]["id"])
        self.assertEqual((sube[2], sube[3], sube[4]), (self.PDF, "Bearer " + CLAVE, "application/octet-stream"))

    def test_sin_archivo_no_se_pide_nada_mas(self):
        self.conectar()
        r = at.asignar(self.cfg, self.nota("Pedirle a Ana el informe"), self.campos(), AHORA)
        self.assertEqual((r["adjunto"], r["adjunto_error"]), ("", ""))
        self.assertEqual([p for p in self.falso.pedidos if "attachments" in p[1]], [])

    def test_si_agentica_no_recibe_archivos_la_tarea_se_crea_y_se_avisa(self):
        self.conectar()
        self.falso.estado_adjunto = 404                                        # una Agentica anterior a la decisión 0024
        r = at.asignar(self.cfg, self.nota("Pedirle a Ana el informe"), self.campos(adjunto=self.adjunto()), AHORA)
        self.assertTrue(r.get("ok"), r)
        self.assertEqual(len(self.creadas()), 1)
        self.assertEqual(r["adjunto"], "")
        self.assertIn("todavía no recibe archivos", r["adjunto_error"])
        self.assertIn("La tarea se creó, pero el archivo «guía de apoyo.pdf» no se pudo subir", r["mensaje"])

    def test_si_agentica_rechaza_el_archivo_dice_por_que(self):
        self.conectar()
        self.falso.estado_adjunto = 409
        r = at.asignar(self.cfg, self.nota("Pedirle a Ana el informe"), self.campos(adjunto=self.adjunto()), AHORA)
        self.assertTrue(r.get("ok"), r)
        self.assertIn("No se pudo adjuntar.", r["adjunto_error"])

    def test_la_nota_enlazada_recuerda_el_archivo(self):
        self.conectar()
        n = self.nota("Pedirle a Ana el informe")
        r = at.asignar(self.cfg, n, self.campos(adjunto=self.adjunto()), AHORA)
        nt.enlazar_agentica(self.cfg, n["id"], r["tarea"], r["responsable"], r["adjunto"])
        n = nt.nota(self.cfg, n["id"])
        self.assertEqual(n["agentica"]["adjunto"], "guía de apoyo.pdf")
        self.assertIn("con el archivo «guía de apoyo.pdf»", n["motivo"])

    def test_equipo_muestra_el_archivo_de_apoyo(self):
        self.conectar()
        self.falso.tareas[1]["attachments"] = [{"id": "file-9", "name": "criterios.docx", "size": 20480}]
        at.consultar(self.cfg)
        e = at.estado(self.cfg)
        t = next(x for x in e["tareas"] if x["id"] == self.falso.tareas[1]["id"])
        self.assertEqual(t["adjuntos"], [{"nombre": "criterios.docx", "tamano": 20480}])
        self.assertEqual(at._enriquecer(t, e, AHORA)["adjuntos"], t["adjuntos"])      # llega tal cual a la pantalla

    def test_si_agentica_rechaza_lo_dice(self):
        self.conectar()
        self.falso.asesores[0]["categories"] = ["Actas"]          # cambió en Agentica después de descargar
        r = at.asignar(self.cfg, self.nota("Pedirle a Ana el informe"), self.campos(), AHORA)
        self.assertIn("no tiene asignada la categoría", r["error"])

    def test_si_se_corta_la_red_no_la_crea_dos_veces(self):
        self.conectar()
        self.falso.cortar_al_crear = True
        r = at.asignar(self.cfg, self.nota("Pedirle a Ana el informe"), self.campos(), AHORA)
        self.assertTrue(r.get("ok"), r)                          # la encontró en Agentica
        self.assertEqual(len(self.creadas()), 1)
        self.assertEqual(r["tarea"]["titulo"], "Informe de matrícula")

    def test_clave_anulada(self):
        self.conectar()
        self.falso.clave_valida = False
        r = at.asignar(self.cfg, self.nota("Pedirle a Ana el informe"), self.campos(), AHORA)
        self.assertIn("vuelve a conectar", r["error"].lower())
        self.assertEqual(at.estado(self.cfg)["error"], "clave")
        self.assertIn("ya no vale", at.proponer(self.cfg, self.nota("otra"), self.HOY)["error"])

    def test_la_nota_queda_enlazada_y_no_se_asigna_dos_veces(self):
        self.conectar()
        n = self.nota("Pedirle a Ana el informe")
        r = at.asignar(self.cfg, n, self.campos(), AHORA)
        nt.enlazar_agentica(self.cfg, n["id"], r["tarea"], r["responsable"])
        n = nt.nota(self.cfg, n["id"])
        self.assertEqual((n["estado"], n["agentica"]["id"]), ("atendida", r["tarea"]["id"]))
        self.assertIn("asignada en Agentica a Ana", n["motivo"])
        self.assertEqual((n["tipo"], n["persona"]["nombre"]), ("tarea", r["responsable"]))   # queda como «Tarea para»
        self.assertIn("ya está asignada", at.asignar(self.cfg, n, self.campos(), AHORA)["error"])
        self.assertIn("ya está asignada", at.proponer(self.cfg, n, self.HOY)["error"])
        self.assertEqual(len(self.creadas()), 1)

    def test_las_notas_reconocen_al_equipo_de_agentica(self):
        n = self.nota("Pedirle a Angie el acta del consejo")
        self.assertEqual(n["sugerencia"]["tipo"], "recordatorio")          # sin conexión, Angie es desconocida
        self.conectar()
        n = self.nota("Pedirle a Angie el acta del consejo")
        self.assertEqual(n["sugerencia"]["tipo"], "tarea")
        self.assertEqual(n["sugerencia"]["persona"], {"nombre": "Angie", "correo": ""})
        self.assertEqual(at.proponer(self.cfg, n, self.HOY)["propuesto"], "agent:ag-1")
