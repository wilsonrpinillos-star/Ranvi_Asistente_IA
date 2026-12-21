# -*- coding: utf-8 -*-
"""Pruebas de «Esperando respuesta de otros». Solo carpetas temporales.
Calendario de referencia: miércoles 2 de diciembre de 2026; el martes 8 de diciembre es festivo."""
import datetime as dt
import os
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "engine"))
sys.path.insert(0, AQUI)
import esperando as es  # noqa: E402
import respuestas as rs  # noqa: E402
from test_correos import BaseC, f, msj  # noqa: E402

D = dt.date
MIE = D(2026, 12, 2)
YO = "usuario@organizacion.edu.co"


def env(i, asunto, fecha, para="ana@x.co", cuenta="Exchange"):
    return {"cuenta": cuenta, "fecha": fecha, "asunto": asunto, "id": "<e%d@x>" % i, "buzon": "Elementos enviados",
            "pos": str(i), "para": para}


class BaseE(BaseC):
    def cargar_e(self, enviados, bandeja=()):
        return self.cargar(list(bandeja), enviados=list(enviados))

    def asuntos(self, cfg, hoy=MIE, **kw):
        return [x["asunto"] for x in es.listar(cfg, hoy, **kw)]


class TestDefinicion(BaseE):
    def test_hilo_iniciado_sin_respuesta_entra(self):
        cfg = self.cargar_e([env(1, "Solicitud aval PROG", f(2026, 11, 26))])
        l = es.listar(cfg, MIE)
        self.assertEqual(len(l), 1)
        x = l[0]
        self.assertEqual((x["dias"], x["grupo"], x["para"], x["pide"]), (4, "trabajo", ["ana@x.co"], True))
        self.assertEqual((x["ref"], x["buzon"], x["pos"]), ("<e1@x>", "Elementos enviados", "1"))
        r = es.resumen(cfg, MIE)
        self.assertEqual((r["pendientes"], r["largos"], r["mas_antiguo"]["asunto"]), (1, 0, "Solicitud aval PROG"))

    def test_aun_es_pronto(self):
        cfg = self.cargar_e([env(1, "Propuesta de horario", f(2026, 11, 30))])      # lunes: 2 días hábiles
        self.assertEqual(es.listar(cfg, MIE), [])
        self.assertEqual(es.resumen(cfg, MIE)["recientes"], 1)

    def test_respuesta_posterior_lo_saca(self):
        enviados = [env(1, "Informe de pares", f(2026, 11, 25))]
        cfg = self.cargar_e(enviados, [msj(9, "RE: Informe de pares", "Ana Pérez <ana@x.co>", f(2026, 11, 27))])
        self.assertEqual(es.listar(cfg, MIE), [])
        t = es.listar(cfg, MIE, incluir_resueltos=True)[0]
        self.assertEqual((t["estado"], t["por_que"]), ("respondido", "respondió Ana Pérez"))
        # una respuesta anterior a tu último envío no cuenta
        cfg = self.cargar_e(enviados + [env(2, "RE: Informe de pares", f(2026, 11, 27, 15))],
                            [msj(9, "RE: Informe de pares", "Ana <ana@x.co>", f(2026, 11, 27))])
        self.assertEqual(self.asuntos(cfg, D(2026, 12, 3)), ["RE: Informe de pares"])

    def test_la_respuesta_automatica_no_cuenta(self):
        cfg = self.cargar_e([env(1, "Documentos visita", f(2026, 11, 25))],
                            [msj(9, "RE: Documentos visita", "Mesa <no-reply@x.co>", f(2026, 11, 26))])
        self.assertEqual(self.asuntos(cfg), ["Documentos visita"])

    def test_respuestas_tuyas_excluidas_por_defecto(self):
        cfg = self.cargar_e([env(1, "RE: Consulta de Luis", f(2026, 11, 25)), env(2, "RV: Acta", f(2026, 11, 25))])
        self.assertEqual(self.asuntos(cfg, incluir_resueltos=True), [])
        cfg.data["esperando_respuesta"] = {"incluir_respuestas": True}
        self.assertEqual(sorted(self.asuntos(cfg)), ["RE: Consulta de Luis", "RV: Acta"])

    def test_mas_de_5_destinatarios_o_a_ti_mismo(self):
        muchos = ",".join("p%d@x.co" % i for i in range(6))
        cfg = self.cargar_e([env(1, "Convocatoria comité", f(2026, 11, 25), para=muchos),
                             env(2, "Nota para mí", f(2026, 11, 25), para=YO),
                             env(3, "Para cinco", f(2026, 11, 25), para=",".join("p%d@x.co" % i for i in range(5)) + "," + YO)])
        self.assertEqual(self.asuntos(cfg), ["Para cinco"])
        r = {x["asunto"]: x["por_que"] for x in es.listar(cfg, MIE, incluir_resueltos=True)}
        self.assertEqual(r["Convocatoria comité"], "va a 6 destinatarios")
        self.assertEqual(r["Nota para mí"], "te lo enviaste a ti mismo")

    def test_cierres_e_invitaciones_excluidos(self):
        cfg = self.cargar_e([env(1, "Gracias por la información", f(2026, 11, 25)),
                             env(2, "Recibido: acta firmada", f(2026, 11, 25)),
                             env(3, "Invitación: Comité curricular", f(2026, 11, 25)),
                             env(4, "Revisión del documento maestro", f(2026, 11, 25)),
                             env(5, "Following: Visita de pares", f(2026, 11, 25)),
                             env(6, "Provisional: Mesa de trabajo", f(2026, 11, 25)),
                             env(7, 'Usuario comentó en "Lineamientos"', f(2026, 11, 25))])
        self.assertEqual(self.asuntos(cfg), ["Revisión del documento maestro"])
        # el texto también cuenta: «Gracias, recibido» sin pedir nada es un cierre
        es.recibir_textos(cfg, {"<e4@x>": "Muchas gracias, recibido. Saludos"})
        self.assertEqual(self.asuntos(cfg), [])
        self.assertTrue(es.es_cierre("Asunto", "Gracias. ¿Me confirmas la fecha?") is False)

    def test_dias_habiles_cruzan_festivo(self):
        cfg = self.cargar_e([env(1, "Datos SNIES", f(2026, 12, 4))])                 # viernes 4
        x = es.listar(cfg, D(2026, 12, 10))[0]                                       # lun 7, mié 9, jue 10 (8 festivo)
        self.assertEqual(x["dias"], 3)
        self.assertEqual(es.listar(cfg, D(2026, 12, 9)), [])                         # solo 2: aún es pronto

    def test_fuera_de_la_ventana(self):
        cfg = self.cargar_e([env(1, "Muy viejo", f(2026, 10, 20))])
        self.assertEqual(es.listar(cfg, MIE, incluir_resueltos=True), [])

    def test_largos_y_nombres_de_destinatarios(self):
        cfg = self.cargar_e([env(1, "Aval presupuestal", f(2026, 11, 20), para="ana@x.co,luis@x.co")],
                            [msj(9, "Otro asunto", "Ana Pérez <ana@x.co>", f(2026, 11, 30))])
        x = es.listar(cfg, MIE)[0]
        self.assertEqual((x["largo"], x["destinatarios"]), (True, "Ana Pérez, luis@x.co"))
        self.assertEqual(es.resumen(cfg, MIE)["largos"], 1)


class TestMarcas(BaseE):
    def test_marcas_sobreviven_a_una_nueva_lectura(self):
        enviados = [env(1, "Solicitud A", f(2026, 11, 24)), env(2, "Solicitud B", f(2026, 11, 24)),
                    env(3, "Solicitud C", f(2026, 11, 24))]
        cfg = self.cargar_e(enviados)
        ids = {x["asunto"]: x["id"] for x in es.listar(cfg, MIE)}
        es.marcar(cfg, ids["Solicitud A"], "respondido")
        es.marcar(cfg, ids["Solicitud B"], "atendido")
        es.marcar(cfg, ids["Solicitud C"], "no_espero")
        rs.recibir(cfg, {"bandeja": [], "enviados": enviados, "direcciones": [YO]})
        es.podar(cfg, MIE)
        self.assertEqual(es.listar(cfg, MIE), [])
        estados = {x["asunto"]: x["estado"] for x in es.listar(cfg, MIE, incluir_resueltos=True)}
        self.assertEqual(estados, {"Solicitud A": "respondido", "Solicitud B": "atendido", "Solicitud C": "no_espero"})
        es.marcar(cfg, ids["Solicitud B"], "pendiente")
        self.assertEqual(self.asuntos(cfg), ["Solicitud B"])

    def test_un_envio_nuevo_reactiva_lo_marcado_como_respondido(self):
        cfg = self.cargar_e([env(1, "Solicitud A", f(2026, 11, 20))])
        pid = es.listar(cfg, MIE)[0]["id"]
        es.marcar(cfg, pid, "respondido")
        e = es.estado(cfg)                                  # la marca se puso el sábado 21
        e["respondidos"][pid] = dt.datetime.fromisoformat(f(2026, 11, 21)).timestamp()
        es.pz._escribir(es._ruta(cfg), e)
        self.assertEqual(self.asuntos(cfg), [])
        # vuelves a escribir en la misma conversación (recordatorio): otra vez esperando, desde ese envío
        rs.recibir(cfg, {"bandeja": [], "direcciones": [YO], "enviados": [
            env(1, "Solicitud A", f(2026, 11, 20)), env(2, "RE: Solicitud A", "2099-01-01T09:00:00-05:00")]})
        self.assertEqual(self.asuntos(cfg), [])            # el envío «futuro» no cuenta: fuera de la ventana
        rs.recibir(cfg, {"bandeja": [], "direcciones": [YO], "enviados": [
            env(1, "Solicitud A", f(2026, 11, 20)), env(2, "RE: Solicitud A", f(2026, 11, 26))]})
        x = es.listar(cfg, MIE)
        self.assertEqual((len(x), x[0]["envios"], x[0]["dias"]), (1, 2, 4))

    def test_volver_a_pendiente_ignora_una_respuesta_que_no_resolvia(self):
        cfg = self.cargar_e([env(1, "Concepto jurídico", f(2026, 11, 20))],
                            [msj(9, "RE: Concepto jurídico", "Luis <luis@x.co>", f(2026, 11, 23))])
        t = es.listar(cfg, MIE, incluir_resueltos=True)[0]
        self.assertEqual(t["estado"], "respondido")
        es.marcar(cfg, t["id"], "pendiente")
        self.assertEqual(self.asuntos(cfg), ["Concepto jurídico"])

    def test_posponer(self):
        cfg = self.cargar_e([env(1, "Solicitud A", f(2026, 11, 24))])
        x = es.listar(cfg, MIE)[0]
        r = es.marcar(cfg, x["id"], "posponer", opcion="lunes", hoy=MIE)
        self.assertEqual(r["hasta"], "2026-12-07")
        self.assertEqual(es.listar(cfg, MIE), [])
        self.assertEqual(es.resumen(cfg, MIE)["pospuestos"], 1)
        v = es.listar(cfg, D(2026, 12, 7))[0]
        self.assertEqual((v["estado"], v["vuelve_hoy"]), ("pendiente", True))
        self.assertIn("error", es.marcar(cfg, "no-existe", "posponer", opcion="manana", hoy=MIE))
        self.assertIn("error", es.marcar(cfg, x["id"], "borrar"))


class TestTextos(BaseE):
    def test_pide_lo_que_leer_y_guarda_el_texto(self):
        cfg = self.cargar_e([env(1, "Información estudiantes", f(2026, 11, 24)), env(2, "Hoy mismo", f(2026, 12, 2))])
        self.assertEqual([p["id"] for p in es.por_leer(cfg, MIE)], ["<e2@x>"])    # solo lo de la ventana (hoy)
        pedir = es.por_leer(cfg, D(2026, 11, 24))                                  # el día en que se envió, sí
        self.assertEqual(pedir[0], {"cuenta": "Exchange", "buzon": "Elementos enviados", "id": "<e1@x>", "pos": "1"})
        self.assertFalse(es.listar(cfg, MIE)[0]["pide"])
        es.recibir_textos(cfg, {"<e1@x>": "Buenos días, agradezco enviarme el listado antes del viernes."})
        x = es.listar(cfg, MIE)[0]
        self.assertEqual((x["pide"], x["texto_leido"]), (True, True))
        self.assertIn("listado", x["fragmento"])
        self.assertEqual([p["id"] for p in es.por_leer(cfg, MIE)], ["<e2@x>"])      # lo leído no se vuelve a pedir
        self.assertIn("error", es.recibir_textos(cfg, ["no"]))
        self.assertIn("pediste algo", es.texto_para_claude(es.listar(cfg, MIE)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
