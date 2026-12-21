# -*- coding: utf-8 -*-
"""Banco de pruebas de la interfaz con DATOS HOSTILES (no es una prueba automática: necesita un navegador).

Arranca un motor de Ranvi en una carpeta TEMPORAL (nunca toca tus Documentos ni tus datos), le siembra textos con HTML
inyectado en todos los campos que vienen de fuera (asuntos y remitentes de correos, títulos del calendario, nombres de
archivo y de carpeta, tareas de Agentica, notas) y espera. Luego se abre la URL que imprime y se comprueba que NINGÚN
elemento con el atributo data-pwn llegó al DOM:

    document.querySelectorAll('[data-pwn]').length   // debe ser 0 en cada pantalla

Uso:  python3 tests/herramientas/sembrar_hostil.py      (Ctrl+C para terminar y borrar la carpeta temporal)
"""
import datetime
import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

RAIZ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
HOY = datetime.date.today()
ISO = lambda d, h="09:00:00": "%sT%s" % (d.isoformat(), h)           # noqa: E731
P = "\"'><img src=x data-pwn=1><b data-pwn=1>PWN</b>"                 # texto hostil general
PF = "x\"'><b data-pwn=1>.pdf"                                         # versión para nombres de archivo (sin «/»)


def main():
    t = tempfile.mkdtemp(prefix="ranvi_hostil_")
    doc, dl, ds, datos = (os.path.join(t, n) for n in ("Documents", "Downloads", "Desktop", "datos"))
    for d in (doc, dl, ds, datos):
        os.makedirs(d)
    with open(os.path.join(RAIZ, "tests", "fixtures", "reglas_prueba.json"), encoding="utf8") as fh:
        cfg = json.load(fh)
    cfg.update({"raiz_documentos": doc, "origenes": {"descargas": dl, "escritorio": ds}, "raiz_usuario": t,
                "estado_vigilancia": os.path.join(datos, "vigilancia.json")})
    ruta = os.path.join(t, "reglas.json")
    with open(ruta, "w", encoding="utf8") as fh:
        json.dump(cfg, fh)

    # archivos con nombres hostiles (Descargas, Escritorio y dentro de Documentos)
    for i, base in enumerate((dl, ds)):
        for n in ("Informe PROG %s" % PF, "Copia de Acta %s" % PF, "(1) %s" % PF):
            with open(os.path.join(base, n), "wb") as fh:
                fh.write(os.urandom(1500) + bytes([i]))
    carpeta = os.path.join(doc, "Proceso %s" % PF[:-4], "Sub")
    os.makedirs(carpeta)
    os.makedirs(os.path.join(doc, "_Bandeja_de_entrada", "Por_clasificar"))
    dup = os.urandom(3000)
    for n in ("Resolución %s" % PF, "Copia de Resolución %s" % PF):
        with open(os.path.join(carpeta, n), "wb") as fh:
            fh.write(dup)
    with open(os.path.join(carpeta, "Plan v2 %s" % PF), "wb") as fh:
        fh.write(os.urandom(2000))

    # Agentica: tareas ya descargadas (con lo que escribiría cualquier persona del equipo)
    tarea = lambda i, est: {"id": "t%d" % i, "titulo": "Tarea %s" % P, "categoria": "Cat %s" % P, "prioridad": "alta",   # noqa: E731
                            "estado": est, "vence": (datetime.datetime.now().astimezone() + datetime.timedelta(hours=5)).isoformat(),
                            "descripcion": P, "responsables": ["agent:a1"],
                            "entregables": [{"titulo": P, "tipo": "link", "donde": "https://x.example/" + P}],
                            "adjuntos": [{"nombre": PF, "tamano": 10}], "nota_revision": P, "desde": ISO(HOY)}
    with open(os.path.join(datos, "agentica.json"), "w", encoding="utf8") as fh:
        json.dump({"origen": "https://agentica.invalid", "cuenta": "Admin %s" % P, "organizacion": {"id": "o", "nombre": P},
                   "conectado_desde": time.time(), "vence": "", "ultima": time.time(), "error": "",
                   "tareas": [tarea(1, "en_aprobacion"), tarea(2, "pendiente"), tarea(3, "correcciones"), tarea(4, "en_progreso")],
                   "categorias": [{"id": "c1", "nombre": "Cat %s" % P, "activa": True}],
                   "responsables": {"agent:a1": {"nombre": "Ana %s" % P, "clase": "gestor", "area": "Área %s" % P, "ref": "agent:a1",
                                                 "categorias": ["Cat %s" % P], "activo": True},
                                  "agent:a2": {"nombre": "Beto %s" % P, "clase": "asesor", "area": "", "ref": "agent:a2",
                                               "categorias": ["Cat %s" % P], "activo": True}},
                   "ultimas_categorias": {}}, fh)

    log = open(os.path.join(t, "motor.log"), "w")
    env = dict(os.environ, RANVI_REGLAS=ruta, PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.Popen([sys.executable, "-B", os.path.join(RAIZ, "engine", "servidor.py")], stdout=subprocess.PIPE, stderr=log, env=env)
    url = token = token_app = ""
    while not (url and token and token_app):
        linea = p.stdout.readline().decode().strip()
        if linea.startswith("TOKEN_APP="):
            token_app = linea[10:]
        elif linea.startswith("TOKEN="):
            token = linea[6:]
        if linea.startswith("URL="):
            url = linea[4:]
    puerto = int(url.rsplit(":", 1)[1].strip("/"))

    def api(ruta_api, cuerpo, app=False):
        c = http.client.HTTPConnection("127.0.0.1", puerto, timeout=30)
        cab = {"X-Token": token, "Host": "127.0.0.1:%d" % puerto, "Content-Type": "application/json"}
        if app:
            cab["X-Token-App"] = token_app
        c.request("POST", ruta_api, json.dumps(cuerpo), cab)
        r = json.loads(c.getresponse().read() or b"{}")
        c.close()
        return r

    # clave de Agentica FALSA (solo en memoria del motor temporal; nunca se usa: la dirección no existe)
    print("clave:", api("/api/agentica/clave", {"origen": "https://agentica.invalid", "clave": "rnv1.org.%s.%s" % ("a" * 12, "b" * 64)}, app=True))

    # correo (lo que mandaría la app desde Mail), calendario y notas
    antes = HOY - datetime.timedelta(days=6)
    bandeja = [{"id": str(i), "cuenta": "Outlook Institucional", "buzon": "INBOX", "pos": str(i), "fecha": ISO(HOY - datetime.timedelta(days=i)),
                "asunto": "Entrega informe plazo %s" % P, "de": "Remitente %s <a%d@x.co>" % (P, i), "respondido": "false",
                "leido": "false", "para": "yo@x.co"} for i in range(1, 5)]
    enviados = [{"cuenta": "Outlook Institucional", "fecha": ISO(antes), "asunto": "Solicitud %s" % P, "id": "e1", "buzon": "Sent",
                 "pos": "1", "para": "Pedro %s <p@x.co>" % P}]
    print("bandeja:", api("/api/correos/bandeja", {"bandeja": bandeja, "enviados": enviados, "direcciones": ["yo@x.co"],
                                                  "desde": HOY.isoformat()}))
    print("textos:", api("/api/esperando/textos", {"textos": {"e1": "Por favor envíame %s el informe" % P}}))
    print("fuentes correo:", api("/api/plazos/fuentes", {"tipo": "correo", "items": [
        {"id": "m1", "asunto": "Radicar informe %s" % P, "de": "Ana %s" % P, "cuenta": "Outlook Institucional",
         "fecha": ISO(HOY), "texto": "Debe entregarse antes del %s de diciembre de %d. %s" % (min(HOY.day + 3, 28), HOY.year, P)}]}))
    print("fuentes calendario:", api("/api/plazos/fuentes", {"tipo": "calendario", "items": [
        {"id": "c1", "titulo": "Entrega informe %s" % P, "calendario": "Calendario %s" % P, "cuenta": "Outlook Institucional",
         "inicio": ISO(HOY, "16:00:00"), "fin": ISO(HOY, "17:00:00"), "lugar": "Sala %s" % P, "notas": P, "todo_el_dia": "false"}]}))
    for texto in ("Tarea para Ana %s el informe de certificación para el viernes" % P, "Reunión con Luis %s mañana a las 10:00" % P,
                  "Escribir a luis@x.co sobre %s" % P, "Recordar %s el viernes" % P, "Nota suelta %s" % P):
        api("/api/notas/crear", {"texto": texto})
    print("regla:", api("/api/reglas/agregar", {"contiene": "zz%s" % PF[:6], "destino": "Proceso %s/Sub" % PF[:-4]}))
    print("\nLISTO. Abre:", url, "\nTemporal:", t, "\nCtrl+C para terminar y borrar.", flush=True)
    try:
        p.wait()
    except KeyboardInterrupt:
        pass
    finally:
        p.terminate()
        log.close()
        shutil.rmtree(t, ignore_errors=True)


if __name__ == "__main__":
    main()
