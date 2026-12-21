# -*- coding: utf-8 -*-
"""Pruebas de la fase 3: correos por responder (qué sigue sin respuesta, de quién y desde hace cuántos días hábiles)."""
import datetime as dt
import os
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "engine"))
sys.path.insert(0, AQUI)
import plazos as pz  # noqa: E402
import respuestas as rs  # noqa: E402
from test_vigilancia import BaseV  # noqa: E402

TZ = dt.datetime.now().astimezone().tzinfo
HOY = dt.date(2026, 12, 1)            # martes


def f(y, m, d, hh=9):
    return dt.datetime(y, m, d, hh, tzinfo=TZ).isoformat()


def msj(i, asunto, de, fecha, cuenta="Exchange", respondido="false", leido="true", para=""):
    return {"id": "<m%d@x>" % i, "cuenta": cuenta, "buzon": "Bandeja de entrada", "pos": str(i), "fecha": fecha,
            "asunto": asunto, "de": de, "respondido": respondido, "leido": leido, "para": para}


class BaseC(BaseV):
    def cargar(self, bandeja, enviados=(), direcciones=("usuario@organizacion.edu.co",)):
        cfg = self.cfgv()
        r = rs.recibir(cfg, {"bandeja": list(bandeja), "enviados": list(enviados), "direcciones": list(direcciones)})
        self.assertTrue(r["ok"])
        return cfg


class TestPorResponder(BaseC):
    def test_pendiente_con_dias_habiles(self):
        # llegó el viernes 27; el martes 1 lleva 2 días hábiles (lunes y martes)
        cfg = self.cargar([msj(1, "Solicitud de información PROG", "Ana Pérez <ana@organizacion.edu.co>", f(2026, 11, 27))])
        l = rs.listar(cfg, HOY)
        self.assertEqual(len(l), 1)
        self.assertEqual(l[0]["remitente"], "Ana Pérez")
        self.assertEqual(l[0]["direccion"], "ana@organizacion.edu.co")
        self.assertEqual(l[0]["dias"], 2)
        self.assertEqual(l[0]["grupo"], "trabajo")

    def test_respondido_por_mail_o_por_enviado(self):
        cfg = self.cargar([
            msj(1, "Informe pares", "Ana <ana@x.co>", f(2026, 11, 26), respondido="true"),
            msj(2, "Acta comité", "Luis <luis@x.co>", f(2026, 11, 26)),
            msj(3, "Cronograma visita", "Eva <eva@x.co>", f(2026, 11, 27)),
        ], enviados=[{"cuenta": "Exchange", "fecha": f(2026, 11, 26, 15), "asunto": "RE: Acta comité"},
                     {"cuenta": "Exchange", "fecha": f(2026, 11, 20), "asunto": "RE: Cronograma visita"}])
        l = rs.listar(cfg, HOY)
        self.assertEqual([x["asunto"] for x in l], ["Cronograma visita"])     # el envío anterior a la llegada no cuenta
        todos = {x["asunto"]: x for x in rs.listar(cfg, HOY, incluir_resueltos=True)}
        self.assertEqual(todos["Informe pares"]["por_que"], "Mail lo marca como respondido")
        self.assertEqual(todos["Acta comité"]["por_que"], "le respondiste después")

    def test_agrupa_conversacion_y_cuenta_el_ultimo(self):
        cfg = self.cargar([
            msj(1, "Plan de mejoramiento", "Ana <ana@x.co>", f(2026, 11, 20)),
            msj(2, "RE: Plan de mejoramiento", "Ana <ana@x.co>", f(2026, 11, 30)),
        ], enviados=[{"cuenta": "Exchange", "fecha": f(2026, 11, 24), "asunto": "RE: Plan de mejoramiento"}])
        l = rs.listar(cfg, HOY)
        self.assertEqual(len(l), 1)
        self.assertEqual(l[0]["dias"], 1)        # Ana volvió a escribir el lunes después de tu respuesta

    def test_ignora_automaticos_y_propios(self):
        cfg = self.cargar([
            msj(1, "Tu código de verificación", "Google <no-reply@accounts.google.com>", f(2026, 11, 30), cuenta="Google"),
            msj(2, "Invitación: Comité @ lun 30 nov", "Ana <ana@x.co>", f(2026, 11, 30)),
            msj(3, "Respuesta automática: Informe", "Luis <luis@x.co>", f(2026, 11, 30)),
            msj(4, "Nota para mí", "Usuario <usuario@organizacion.edu.co>", f(2026, 11, 30)),
            msj(5, "RE: Invitación Novenas de Navidad", "Bienestar <bienestar@x.co>", f(2026, 11, 30)),
        ])
        self.assertEqual([x["asunto"] for x in rs.listar(cfg, HOY)], ["RE: Invitación Novenas de Navidad"])

    def test_en_copia_o_lista_no_cuenta(self):
        yo = "usuario@organizacion.edu.co"
        cfg = self.cargar([
            msj(1, "Para ti", "Ana <ana@x.co>", f(2026, 11, 30), para=yo),
            msj(2, "Circular", "Rectoría <rectoria@x.co>", f(2026, 11, 30), para="todos@organizacion.edu.co"),
            msj(3, "Sin dato de Para", "Luis <luis@x.co>", f(2026, 11, 30)),
            msj(4, "Gmail sin coincidencias", "Eva <eva@x.co>", f(2026, 11, 30), cuenta="Google", para="otro@gmail.com"),
        ])
        self.assertEqual(sorted(x["asunto"] for x in rs.listar(cfg, HOY)), ["Gmail sin coincidencias", "Para ti", "Sin dato de Para"])
        circ = [x for x in rs.listar(cfg, HOY, incluir_resueltos=True) if x["asunto"] == "Circular"][0]
        self.assertEqual(circ["por_que"], "estás en copia o va a una lista")
        rs.marcar(cfg, circ["id"], "pendiente")              # tu decisión manda
        self.assertIn("Circular", [x["asunto"] for x in rs.listar(cfg, HOY)])

    def test_masivos_con_emoji_o_de_comunicaciones(self):
        cfg = self.cargar([
            msj(1, "✨¡El plan es moverse!", "Organizacion te invita <eventos@x.co>", f(2026, 11, 30)),
            msj(2, "Day sin carro", "Organizacion te informa <info2@x.co>", f(2026, 11, 30)),
            msj(3, "NOTIFICACIÓN DEL SISTEMA DE SOLICITUDES", "Mesa <mesa@x.co>", f(2026, 11, 30)),
            msj(4, "Aval acta N° 006", "Nelson <nelson@x.co>", f(2026, 11, 30)),
        ])
        self.assertEqual([x["asunto"] for x in rs.listar(cfg, HOY)], ["Aval acta N° 006"])

    def test_marcar_a_mano(self):
        cfg = self.cargar([msj(1, "Consulta", "Ana <ana@x.co>", f(2026, 11, 30)),
                           msj(2, "Otra", "Luis <luis@x.co>", f(2026, 11, 30), cuenta="Google")])
        a, b = rs.listar(cfg, HOY)
        rs.marcar(cfg, a["id"], "respondido")
        rs.marcar(cfg, b["id"], "no_requiere")
        self.assertEqual(rs.listar(cfg, HOY), [])
        rs.marcar(cfg, a["id"], "pendiente")
        self.assertEqual(len(rs.listar(cfg, HOY)), 1)
        self.assertIn("error", rs.marcar(cfg, a["id"], "borrar"))

    def test_atendida_o_no_requiere_marca_leidos_en_mail(self):
        # dos mensajes sin leer de Ana en la conversación «Consulta» (uno con «RE:»), uno ya leído y otra conversación
        # un lunes (30 nov) la ventana va desde el viernes 27: los dos sin leer de Ana entran
        LUN = dt.date(2026, 11, 30)
        cfg = self.cargar([msj(1, "Consulta", "Ana <ana@x.co>", f(2026, 11, 27), leido="false"),
                           msj(2, "RE: Consulta", "Ana <ana@x.co>", f(2026, 11, 30), leido="false"),
                           msj(3, "Consulta", "Ana <ana@x.co>", f(2026, 11, 26)),
                           msj(4, "Otra", "Luis <luis@x.co>", f(2026, 11, 30), leido="false")])
        cons, otra = sorted(rs.listar(cfg, LUN), key=lambda x: x["asunto"] != "RE: Consulta")
        self.assertFalse(cons["leido"])
        r = rs.marcar(cfg, cons["id"], "atendido", hoy=LUN)
        self.assertEqual(sorted(x["id"] for x in r["leer"]), ["<m1@x>", "<m2@x>"])
        self.assertEqual(r["leer"][0]["buzon"], "Bandeja de entrada")
        self.assertTrue(next(x for x in rs.listar(cfg, LUN, incluir_resueltos=True) if x["id"] == cons["id"])["leido"])   # ya no dice «sin leer»
        r = rs.marcar(cfg, otra["id"], "no_requiere", hoy=LUN)
        self.assertEqual([x["id"] for x in r["leer"]], ["<m4@x>"])
        # «Ya respondí» y posponer no tocan Mail; repetir no vuelve a pedir nada
        self.assertNotIn("leer", rs.marcar(cfg, cons["id"], "respondido", hoy=LUN))
        self.assertEqual(rs.marcar(cfg, otra["id"], "no_requiere", hoy=LUN)["leer"], [])

    def test_marcar_leido_solo_dentro_de_la_ventana(self):
        # martes 1 dic: solo lo de hoy se busca en Mail; lo del lunes queda como está (se marca a mano)
        cfg = self.cargar([msj(1, "Informe", "Ana <ana@x.co>", f(2026, 11, 30), leido="false"),
                           msj(2, "RE: Informe", "Ana <ana@x.co>", f(2026, 12, 1), leido="false")])
        c = rs.listar(cfg, HOY)[0]
        self.assertEqual([x["id"] for x in rs.marcar(cfg, c["id"], "atendido", hoy=HOY)["leer"]], ["<m2@x>"])

    def test_inicio_ventana(self):
        self.assertEqual(rs.inicio_ventana(dt.date(2026, 12, 3)), dt.date(2026, 12, 3))      # jueves: hoy
        self.assertEqual(rs.inicio_ventana(dt.date(2026, 12, 7)), dt.date(2026, 12, 4))      # lunes: desde el viernes

    def test_lectura_por_ventana_conserva_lo_anterior(self):
        # primera lectura (completa) y luego una por ventana que solo trae lo de hoy: lo de antes sigue pendiente
        cfg = self.cargar([msj(1, "Solicitud", "Ana <ana@x.co>", f(2026, 11, 27)),
                           msj(2, "Viejo de hoy", "Luis <luis@x.co>", f(2026, 12, 1, 8))])
        hoy = f(2026, 12, 1, 0)
        r = rs.recibir(cfg, {"bandeja": [msj(2, "Viejo de hoy", "Luis <luis@x.co>", f(2026, 12, 1, 8), leido="true"),
                                         msj(3, "Nuevo", "Eva <eva@x.co>", f(2026, 12, 1, 10))],
                             "enviados": [], "direcciones": ["usuario@organizacion.edu.co"], "desde": hoy})
        self.assertEqual(r["recibidos"], 3)
        l = {x["asunto"]: x for x in rs.listar(cfg, HOY)}
        self.assertEqual(sorted(l), ["Nuevo", "Solicitud", "Viejo de hoy"])
        self.assertTrue(l["Viejo de hoy"]["leido"])                                          # lo de la ventana se actualiza

    def test_ventana_y_orden(self):
        cfg = self.cargar([
            msj(1, "Muy viejo", "Ana <ana@x.co>", f(2026, 10, 1)),
            msj(2, "Reciente", "Luis <luis@x.co>", f(2026, 11, 30)),
            msj(3, "Antiguo", "Eva <eva@x.co>", f(2026, 11, 18), cuenta="Google"),
        ])
        l = rs.listar(cfg, HOY)
        self.assertEqual([x["asunto"] for x in l], ["Antiguo", "Reciente"])
        self.assertEqual(l[0]["grupo"], "emprendimiento")

    def test_resumen_y_texto_para_claude(self):
        cfg = self.cargar([msj(1, "Solicitud", "Ana <ana@x.co>", f(2026, 11, 20)),
                           msj(2, "Hola", "Luis <luis@x.co>", f(2026, 12, 1))])
        r = rs.resumen(cfg, HOY)
        self.assertEqual((r["pendientes"], r["atrasados"]), (2, 1))
        self.assertEqual(r["mas_antiguo"]["remitente"], "Ana")
        t = rs.texto_para_claude(rs.listar(cfg, HOY))
        self.assertIn("Solicitud — de Ana (ana@x.co)", t)

    def test_texto_con_contexto_para_los_correos_elegidos(self):
        cfg = self.cargar([msj(1, "Solicitud", "Ana <ana@x.co>", f(2026, 11, 20)),
                           msj(2, "Hola", "Luis <luis@x.co>", f(2026, 12, 1))])
        pz.recibir_fuentes(cfg, "correo", [{"id": "<m1@x>", "asunto": "Solicitud", "de": "Ana", "cuenta": "Exchange",
                                            "fecha": f(2026, 11, 20), "texto": "Agradezco enviar el informe. " + "x" * 700}])
        l = [x for x in rs.listar(cfg, HOY) if x["asunto"] == "Solicitud"]
        t = rs.texto_para_claude(l, detalle=True)
        for pista in ("1. Solicitud", "Cuenta:", "De: Ana <ana@x.co>", "Recibido: 2026-11-20", "parece pedirte algo", "Extracto: «Agradezco"):
            self.assertIn(pista, t)
        self.assertLessEqual(len(t), 1200)                               # pocos correos: hasta 600 caracteres de extracto
        muchos = rs.texto_para_claude(l * 9, detalle=True, maximo=15)    # con muchos correos, extractos más cortos y lo dicen
        self.assertIn("…»", muchos)
        self.assertLess(len(muchos) / 9, len(t))

    def test_usa_el_texto_de_plazos_para_saber_si_pide_algo(self):
        cfg = self.cargar([msj(1, "Datos", "Ana <ana@x.co>", f(2026, 11, 30))])
        pz.recibir_fuentes(cfg, "correo", [{"id": "<m1@x>", "asunto": "Datos", "de": "Ana", "cuenta": "Exchange",
                                            "fecha": f(2026, 11, 30), "texto": "Agradezco enviar el informe. Quedo atenta."}])
        l = rs.listar(cfg, HOY)
        self.assertTrue(l[0]["pide"])
        self.assertIn("Agradezco", l[0]["fragmento"])

    def test_datos_no_validos(self):
        cfg = self.cfgv()
        self.assertIn("error", rs.recibir(cfg, []))
        self.assertTrue(rs.recibir(cfg, {"bandeja": ["x", {"asunto": "sin fecha"}]})["ok"])
        self.assertEqual(rs.listar(cfg, HOY), [])


class TestAsuntos(unittest.TestCase):
    def test_asunto_base(self):
        self.assertEqual(rs.asunto_base("RE: RV: Fw:  Informe  PRÓG"), "informe prog")
        self.assertEqual(rs.asunto_base("RES: [2] ENC: Acta"), "acta")

    def test_nombre_y_direccion(self):
        self.assertEqual(rs.nombre('"Ana Pérez" <ana@x.co>'), "Ana Pérez")
        self.assertEqual(rs.nombre("ana@x.co"), "ana@x.co")
        self.assertEqual(rs.direccion("Ana <Ana@X.co>"), "ana@x.co")


if __name__ == "__main__":
    unittest.main()
