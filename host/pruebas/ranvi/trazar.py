# -*- coding: utf-8 -*-
"""Vectoriza la imagen oficial de Ranvi (ranvi_oficial.png) para que el personaje animado conserve sus rasgos exactos:
la forma de la barba y su brillo, la nariz y cómo se funde con la barba, las gafas, la oreja y el pelo punteado.

Genera:
  host/RanviTrazos.swift              trazos para la isla, el icono y las pruebas (Swift)
  engine/ui/index.html (entre marcas) los mismos trazos para el Ranvi de la ventana (SVG)

Separa en piezas lo que se anima (pupilas, cejas, boca) del resto (contorno, gafas, nariz, barba, oreja).
Uso: python3 host/pruebas/ranvi/trazar.py      (necesita Pillow y numpy; no usa Internet)
"""
import json
import math
import os
import re

import numpy as np
from PIL import Image

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.normpath(os.path.join(AQUI, "..", "..", ".."))
SRC = os.path.join(AQUI, "ranvi_oficial.png")

a = np.array(Image.open(SRC).convert("L")).astype(np.float32)
H, W = a.shape
tinta = a < 128

# ------------------------------------------------------------------ componentes conectados (8 vecinos)
lab = np.zeros((H, W), np.int32)
padre = [0]


def raiz(x):
    while padre[x] != x:
        padre[x] = padre[padre[x]]
        x = padre[x]
    return x


n = 0
for y in range(H):
    fila = tinta[y]
    for x in range(W):
        if not fila[x]:
            continue
        vec = [lab[y - 1, x] if y else 0, lab[y, x - 1] if x else 0,
               lab[y - 1, x - 1] if y and x else 0, lab[y - 1, x + 1] if y and x < W - 1 else 0]
        vec = [v for v in vec if v]
        if not vec:
            n += 1
            padre.append(n)
            lab[y, x] = n
        else:
            m = min(raiz(v) for v in vec)
            lab[y, x] = m
            for v in vec:
                r = raiz(v)
                if r != m:
                    padre[r] = m
raices = np.array([raiz(i) for i in range(n + 1)], np.int32)
lab = raices[lab]
ids, areas = np.unique(lab[lab > 0], return_counts=True)
comp = {}
for i, ar in zip(ids, areas):
    ys, xs = np.where(lab == i)
    comp[int(i)] = {"area": int(ar), "cx": float(xs.mean()), "cy": float(ys.mean()),
                    "x0": int(xs.min()), "x1": int(xs.max()), "y0": int(ys.min()), "y1": int(ys.max())}

principal = max(comp, key=lambda i: comp[i]["area"])
grandes = [i for i in comp if i != principal and comp[i]["area"] >= 60]
puntos = [i for i in comp if comp[i]["area"] < 60]
P = comp[principal]
alto_c = P["y1"] - P["y0"]


def cual(f):
    return [i for i in grandes if f(comp[i])]


# pupilas: manchas ovaladas a media altura; cejas: trazos anchos y bajos encima; boca: dentro de la barba; oreja: a la izquierda
pupilas = sorted(cual(lambda c: c["y0"] > P["y0"] + 0.35 * alto_c and c["y1"] < P["y0"] + 0.48 * alto_c and (c["x1"] - c["x0"]) < 40),
                 key=lambda i: comp[i]["cx"])
cejas = sorted(cual(lambda c: c["y1"] < P["y0"] + 0.33 * alto_c), key=lambda i: comp[i]["cx"])
boca = cual(lambda c: c["y0"] > P["y0"] + 0.55 * alto_c)
oreja = cual(lambda c: c["cx"] < P["x0"] + 0.2 * (P["x1"] - P["x0"]))
assert len(pupilas) == 2 and len(cejas) == 2 and len(boca) == 1 and len(oreja) == 1, (pupilas, cejas, boca, oreja)

# ------------------------------------------------------------------ normalización: el personaje centrado en un cuadrado unidad
LADO = alto_c * 1.045
CX, CY = (P["x0"] + P["x1"]) / 2, (P["y0"] + P["y1"]) / 2


def nx(x):
    return (x - CX) / LADO + 0.5


def ny(y):
    return (y - CY) / LADO + 0.5


# ------------------------------------------------------------------ contornos con subpíxel (marching squares) y simplificación
def suavizar(m, veces=2):
    f = m.astype(np.float32)
    for _ in range(veces):
        g = np.pad(f, 1, mode="edge")
        f = sum(g[dy:dy + f.shape[0], dx:dx + f.shape[1]] for dy in range(3) for dx in range(3)) / 9.0
    return f


def contornos(mascara, nivel=0.5, veces=2):
    f = suavizar(mascara, veces)
    h, w = f.shape
    v0, v1, v2, v3 = f[:-1, :-1], f[:-1, 1:], f[1:, 1:], f[1:, :-1]      # sup-izq, sup-der, inf-der, inf-izq
    caso = (v0 > nivel) * 1 + (v1 > nivel) * 2 + (v2 > nivel) * 4 + (v3 > nivel) * 8
    ys, xs = np.nonzero((caso > 0) & (caso < 15))

    def punto(e):
        t, y, x = e
        if t == "h":   # arista horizontal (y, x)-(y, x+1)
            p, q = f[y, x], f[y, x + 1]
            k = (nivel - p) / (q - p) if q != p else 0.5
            return (x + k, y)
        p, q = f[y, x], f[y + 1, x]
        k = (nivel - p) / (q - p) if q != p else 0.5
        return (x, y + k)

    arriba = lambda y, x: ("h", y, x)
    abajo = lambda y, x: ("h", y + 1, x)
    izq = lambda y, x: ("v", y, x)
    der = lambda y, x: ("v", y, x + 1)
    tabla = {1: [(izq, arriba)], 2: [(arriba, der)], 3: [(izq, der)], 4: [(der, abajo)], 6: [(arriba, abajo)],
             7: [(izq, abajo)], 8: [(abajo, izq)], 9: [(abajo, arriba)], 11: [(abajo, der)], 12: [(der, izq)],
             13: [(der, arriba)], 14: [(arriba, izq)]}
    sig = {}
    for y, x in zip(ys, xs):
        c = int(caso[y, x])
        if c in (5, 10):
            centro = (v0[y, x] + v1[y, x] + v2[y, x] + v3[y, x]) / 4 > nivel
            if c == 5:
                segs = [(izq, arriba), (der, abajo)] if not centro else [(izq, abajo), (der, arriba)]
            else:
                segs = [(arriba, der), (abajo, izq)] if not centro else [(arriba, izq), (abajo, der)]
        else:
            segs = tabla[c]
        for e1, e2 in segs:
            sig[e1(y, x)] = e2(y, x)
    lazos, vistos = [], set()
    for ini in list(sig):
        if ini in vistos:
            continue
        lazo, e = [], ini
        while e not in vistos and e in sig:
            vistos.add(e)
            lazo.append(punto(e))
            e = sig[e]
        if len(lazo) > 4:
            lazos.append(lazo)
    return lazos


def area(l):
    return 0.5 * sum(l[i][0] * l[i - 1][1] - l[i - 1][0] * l[i][1] for i in range(len(l)))


def simplificar(l, tol):
    def dp(pts):
        if len(pts) < 3:
            return pts
        (x0, y0), (x1, y1) = pts[0], pts[-1]
        dx, dy = x1 - x0, y1 - y0
        L = math.hypot(dx, dy) or 1e-9
        dmax, imax = -1, 0
        for i in range(1, len(pts) - 1):
            d = abs(dy * pts[i][0] - dx * pts[i][1] + x1 * y0 - y1 * x0) / L
            if d > dmax:
                dmax, imax = d, i
        if dmax > tol:
            return dp(pts[:imax + 1])[:-1] + dp(pts[imax:])
        return [pts[0], pts[-1]]
    k = len(l) // 2
    return dp(l[:k + 1])[:-1] + dp(l[k:] + [l[0]])[:-1]


def lazos_norm(mascara, tol=0.45, minimo=12.0, veces=2):
    out = []
    for l in contornos(mascara, veces=veces):
        if abs(area(l)) < minimo:
            continue
        s = simplificar(l, tol)
        out.append([(round(nx(x + 0.5), 4), round(ny(y + 0.5), 4)) for x, y in s])
    return out


masc = lambda i: lab == i
tinta_fija = masc(principal) | masc(oreja[0])
lazos_tinta = lazos_norm(tinta_fija)

# silueta: el contorno exterior de todo el personaje (para rellenar de blanco y para el borde claro)
silueta = max(lazos_tinta, key=lambda l: abs(area(l)))

# hueco de la boca (blanco dentro de la barba): el lazo de la tinta que rodea la línea de la boca
bc = comp[boca[0]]
def contiene(l, px, py):
    dentro = False
    for i in range(len(l)):
        (x1, y1), (x2, y2) = l[i - 1], l[i]
        if (y1 > py) != (y2 > py) and px < x1 + (py - y1) * (x2 - x1) / (y2 - y1):
            dentro = not dentro
    return dentro
def rodea(l, c):
    xs, ys = [p[0] for p in l], [p[1] for p in l]
    return min(xs) <= nx(c["x0"]) and max(xs) >= nx(c["x1"]) and min(ys) <= ny(c["y0"]) and max(ys) >= ny(c["y1"])
huecos_boca = [l for l in lazos_tinta if l is not silueta and rodea(l, bc)]
hueco_boca = min(huecos_boca, key=lambda l: abs(area(l)))

# lentes: huecos que contienen cada pupila
lentes = []
for i in pupilas:
    c = comp[i]
    cand = [l for l in lazos_tinta if l is not silueta and contiene(l, nx(c["cx"]), ny(c["cy"]))]
    lentes.append(min(cand, key=lambda l: abs(area(l))))

# pelo: el gris claro punteado (sin los bordes antialias de la tinta)
gris = (a > 150) & (a < 245)
fondo_pelo = suavizar(gris, 6) > 0.35
lazos_pelo = [l for l in lazos_norm(fondo_pelo, tol=0.8, minimo=400, veces=3)]

def caja(i):
    c = comp[i]
    return {"cx": round(nx(c["cx"]), 4), "cy": round(ny(c["cy"]), 4),
            "rx": round((c["x1"] - c["x0"] + 1) / 2 / LADO, 4), "ry": round((c["y1"] - c["y0"] + 1) / 2 / LADO, 4)}

datos = {
    "silueta": silueta,
    "tinta": lazos_tinta,
    "pelo": lazos_pelo,
    "puntos": [[round(nx(comp[i]["cx"] + 0.5), 4), round(ny(comp[i]["cy"] + 0.5), 4),
                round(max(0.6, math.sqrt(comp[i]["area"] / math.pi)) / LADO, 4)] for i in puntos],
    "cejas": [lazos_norm(masc(i)) for i in cejas],
    "cejasCentro": [[round(nx(comp[i]["cx"]), 4), round(ny(comp[i]["cy"]), 4)] for i in cejas],
    "bocaLinea": lazos_norm(masc(boca[0])),
    "bocaHueco": hueco_boca,
    "bocaCentro": [round(nx(bc["cx"]), 4), round(ny(bc["cy"]), 4)],
    "pupilas": [caja(i) for i in pupilas],
    "lentes": lentes,
    "grosor": round(16.5 / LADO, 4),
}

# ------------------------------------------------------------------ salida Swift
def lazos_txt(ls):
    return "|".join(" ".join("%g,%g" % p for p in l) for l in ls)

sw = ["// GENERADO por host/pruebas/ranvi/trazar.py a partir de ranvi_oficial.png. No editar a mano.",
      "// Trazos del Ranvi oficial en un cuadrado unidad (x, y de 0 a 1; y hacia abajo). Lazos separados por «|».",
      "import CoreGraphics", "", "enum RanviTrazos {"]
for k in ("silueta", "bocaHueco"):
    sw.append('    static let %s = "%s"' % (k, lazos_txt([datos[k]])))
for k in ("tinta", "pelo", "bocaLinea", "lentes"):
    sw.append('    static let %s = "%s"' % (k, lazos_txt(datos[k])))
sw.append('    static let cejas = ["%s", "%s"]' % (lazos_txt(datos["cejas"][0]), lazos_txt(datos["cejas"][1])))
sw.append("    static let cejasCentro: [CGPoint] = [%s]" % ", ".join("CGPoint(x: %g, y: %g)" % tuple(c) for c in datos["cejasCentro"]))
sw.append("    static let bocaCentro = CGPoint(x: %g, y: %g)" % tuple(datos["bocaCentro"]))
sw.append("    /// Pupilas: centro y semiejes (izquierda, derecha).")
sw.append("    static let pupilas: [CGRect] = [%s]" % ", ".join(
    "CGRect(x: %g, y: %g, width: %g, height: %g)" % (p["cx"] - p["rx"], p["cy"] - p["ry"], 2 * p["rx"], 2 * p["ry"]) for p in datos["pupilas"]))
sw.append('    static let puntos = "%s"' % " ".join("%g,%g,%g" % tuple(p) for p in datos["puntos"]))
sw.append("    static let grosor: CGFloat = %g" % datos["grosor"])
sw.append("}")
open(os.path.join(RAIZ, "host", "RanviTrazos.swift"), "w").write("\n".join(sw) + "\n")

# ------------------------------------------------------------------ salida SVG (viewBox 0 0 100 100) para la ventana
def d_svg(ls):
    out = []
    for l in ls:
        pts = [(x * 100, y * 100) for x, y in l]
        m = lambda p, q: ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
        a0 = m(pts[-1], pts[0])
        s = "M%.2f %.2f" % a0
        for i, p in enumerate(pts):
            q = m(p, pts[(i + 1) % len(pts)])
            s += "Q%.2f %.2f %.2f %.2f" % (p[0], p[1], q[0], q[1])
        out.append(s + "Z")
    return "".join(out)

js = {
    "silueta": d_svg([datos["silueta"]]), "tinta": d_svg(datos["tinta"]), "pelo": d_svg(datos["pelo"]),
    "cejas": [d_svg(c) for c in datos["cejas"]], "cejasCentro": [[c[0] * 100, c[1] * 100] for c in datos["cejasCentro"]],
    "bocaLinea": d_svg(datos["bocaLinea"]), "bocaHueco": d_svg([datos["bocaHueco"]]),
    "bocaCentro": [datos["bocaCentro"][0] * 100, datos["bocaCentro"][1] * 100],
    "pupilas": [{k: v * 100 for k, v in p.items()} for p in datos["pupilas"]],
    "puntos": [[round(x * 100, 2), round(y * 100, 2), round(r * 100, 3)] for x, y, r in datos["puntos"]],
    "grosor": datos["grosor"] * 100,
}
ruta_html = os.path.join(RAIZ, "engine", "ui", "index.html")
html = open(ruta_html, encoding="utf8").read()
bloque = "/*RANVI_TRAZOS*/const RT=" + json.dumps(js, separators=(",", ":")) + ";/*FIN_RANVI_TRAZOS*/"
if "/*RANVI_TRAZOS*/" in html:
    html = re.sub(r"/\*RANVI_TRAZOS\*/.*?/\*FIN_RANVI_TRAZOS\*/", lambda _: bloque, html, flags=re.S)
else:
    html = html.replace("const RANVI=(()=>{", bloque + "\nconst RANVI=(()=>{", 1)
open(ruta_html, "w", encoding="utf8").write(html)

print("tinta: %d lazos, %d puntos | pelo: %d lazos | puntitos: %d | lentes: %d" % (
    len(datos["tinta"]), sum(len(l) for l in datos["tinta"]), len(datos["pelo"]), len(datos["puntos"]), len(lentes)))
print("pupilas", datos["pupilas"])
