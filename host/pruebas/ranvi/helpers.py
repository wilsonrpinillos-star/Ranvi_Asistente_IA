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


