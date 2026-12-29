# -*- coding: utf-8 -*-
"""crea_demo.py — el coche de demostracion: una plantilla inventada, sus zonas, su tabla
para cruzar juntas (`hoja.py`) y una malla sencilla para el visor 3D.

No es ningun coche real ni sale de la plantilla de nadie: son rectangulos redondeados
colocados como en una plantilla de wrap, con la misma convencion de nombres y giros
(`zonas.ROT`). Sirve para usar y probar el motor sin las plantillas de Tesla, que no
vienen con este proyecto.

Cada pieza tiene DOS posiciones, y eso es lo que deja probar `hoja.py`:

  - donde esta en el coche, en centimetros de su hoja (las cuatro de `hoja.SIGNO`);
  - donde cae en la plantilla, a 2 px por cm y CORRIDA respecto a sus vecinas, como en
    una plantilla real. Una franja recta en la plantilla da un salto en la junta; la
    misma franja colocada con `en` sale recta en el coche.

    python crea_demo.py                  escribe los seis ficheros del modelo `demo`
    python crea_demo.py --destino DIR    los escribe en DIR/plantillas, DIR/zonas, ...
    python crea_demo.py --mira           dice si los de disco son los que saldrian
"""
from __future__ import annotations

import io
import json
import os
import sys

import numpy as np
from PIL import Image

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
import zonas                                   # noqa: E402

MODELO = "demo"
LADO = 1024
S = 2.0            # pixeles de plantilla por centimetro, como las reales (5 mm por pixel)
R_ESQ = 4.0        # radio de las esquinas, en cm
PASO = 8           # la rejilla de la tabla de juntas, en pixeles

# hoja -> [(pieza, (u0, u1, v0, v1) en cm de la hoja, (dx, dy) desplazamiento en px)]
#
#   costado_izq / costado_der   u = cm desde la punta del morro hacia la cola,
#                               v = cm de altura desde el suelo
#   frente                      u = cm desde el eje, + a la derecha de quien mira de frente,
#                               v = cm sobre la junta entre capo y morro
#   cola                        u = cm desde el eje, + a la derecha de quien mira por detras,
#                               v = cm de altura desde el suelo
#
# El desplazamiento (dx, dy) es lo que separa la plantilla del coche: en el coche las
# dos puertas estan a la misma altura; en la plantilla la trasera esta 4 cm corrida.
PIEZAS = {
    "costado_izq": [
        ("aleta_del_izq", (40, 128, 52, 96), (62, -20)),
        ("puerta_del_izq", (130, 226, 30, 100), (0, 0)),
        ("puerta_tras_izq", (228, 316, 30, 100), (8, 6)),
        ("lateral_izq", (318, 440, 36, 100), (-34, 14)),
    ],
    "costado_der": [
        ("aleta_del_der", (40, 128, 52, 96), (62, -20)),
        ("puerta_del_der", (130, 226, 30, 100), (0, 0)),
        ("puerta_tras_der", (228, 316, 30, 100), (8, 6)),
        ("lateral_der", (318, 440, 36, 100), (-34, 14)),
    ],
    "frente": [
        ("morro", (-90, 90, -50, 0), (0, 0)),
        ("capo", (-74, 74, 1, 99), (0, 12)),
    ],
    "cola": [
        ("paragolpes_tras", (-90, 90, 24, 56), (0, 0)),
        ("moldura_tras", (-74, 74, 57, 65), (0, -8)),
        ("porton", (-74, 74, 66, 104), (0, -18)),
    ],
}
# donde cae el origen de cada hoja en la plantilla, en pixeles
XL, YL, XR = 0, 40, 1023          # los costados: el izquierdo a la izquierda, en espejo
XF, YF = 512, 130                 # el frente arriba, del reves (giro 180)
XC, YC = 512, 1020                # la cola abajo, derecha (giro 0)

# el coche en 3D, en metros: x al costado izquierdo, y hacia la cola, z hacia arriba
LARGO, ANCHO, ALTO = 4.72, 1.85, 1.44
BAJOS = 0.20                      # altura de los bajos de la carroceria
MORRO_Z = 0.70                    # alto del frente, donde empieza el capo
CAPO_FIN = (0.98, 0.92)           # (u, z) donde acaba el capo
CINTURA = 1.00                    # alto de la carroceria en el costado
COLA_Z = 1.06                     # alto de la cola


def matriz(h, d):
    """A (2 x 3): pixel de la plantilla (su centro) -> cm de la hoja `h`."""
    dx, dy = d
    if h == "costado_izq":        # x = XL + 2 v + dx,  y = YL + 2 u + dy
        return np.array([[0, 1 / S, -(YL + dy) / S], [1 / S, 0, -(XL + dx) / S]])
    if h == "costado_der":        # x = XR - 2 v - dx,  y = YL + 2 u + dy
        return np.array([[0, 1 / S, -(YL + dy) / S], [-1 / S, 0, (XR - dx) / S]])
    if h == "frente":             # x = XF - 2 u + dx,  y = YF + 2 v + dy
        return np.array([[-1 / S, 0, (XF + dx) / S], [0, 1 / S, -(YF + dy) / S]])
    if h == "cola":               # x = XC + 2 u + dx,  y = YC - 2 v + dy
        return np.array([[1 / S, 0, -(XC + dx) / S], [0, -1 / S, (YC + dy) / S]])
    raise ValueError(h)


def _dentro(u, v, caja):
    """Rectangulo de esquinas redondeadas, en cm."""
    u0, u1, v0, v1 = caja
    du = np.maximum(np.maximum(u0 + R_ESQ - u, 0), u - (u1 - R_ESQ))
    dv = np.maximum(np.maximum(v0 + R_ESQ - v, 0), v - (v1 - R_ESQ))
    return (u >= u0) & (u <= u1) & (v >= v0) & (v <= v1) & (du * du + dv * dv <= R_ESQ ** 2)


def piezas():
    """[(hoja, pieza, caja en cm, A, mascara 1024 x 1024)] en el orden de la tabla."""
    yy, xx = np.mgrid[0:LADO, 0:LADO].astype(np.float64)
    sal = []
    for h, lista in PIEZAS.items():
        for slug, caja, d in lista:
            A = matriz(h, d)
            u = A[0, 0] * xx + A[0, 1] * yy + A[0, 2]
            v = A[1, 0] * xx + A[1, 1] * yy + A[1, 2]
            sal.append((h, slug, caja, A, _dentro(u, v, caja)))
    return sal


def plantilla_y_zonas(ps):
    """(plantilla L, mapa de ids L, fichas). Los ids salen en el orden en que los
    encuentra un barrido por filas, que es el que da `zonas.islas`."""
    total = np.zeros((LADO, LADO), bool)
    for *_x, m in ps:
        if (total & m).any():
            raise RuntimeError("dos piezas se pisan en la plantilla")
        total |= m
    primero = []
    for k, (_h, _s, _c, _A, m) in enumerate(ps):
        ys, xs = np.nonzero(m)
        i = np.lexsort((xs, ys))[0]
        primero.append(((int(ys[i]), int(xs[i])), k))
    orden = [k for _p, k in sorted(primero)]
    lab = np.zeros((LADO, LADO), np.uint8)
    fichas = []
    area_total = float(total.sum())
    for n, k in enumerate(orden, 1):
        h, slug, _c, _A, m = ps[k]
        lab[m] = n
        f = zonas.ficha(lab, n)
        f.update(slug=slug, titulo=zonas.TITULOS.get(slug, slug),
                 rot=zonas.rot_de(MODELO, slug), pct=round(f["area"] / area_total * 100, 1))
        fichas.append(f)
    fichas.sort(key=lambda f: zonas.ORDEN.index(f["slug"]))
    plant = Image.fromarray((total * 255).astype(np.uint8), "L")
    return plant, Image.fromarray(lab, "L"), fichas


def tabla(ps, fichas):
    """{clave: array} con el formato de `hoja.py`: sin correccion, uv = A en la rejilla."""
    caja_de = {f["slug"]: f["caja"] for f in fichas}
    t = {}
    for h, slug, _c, A, _m in ps:
        x0, y0, x1, y1 = caja_de[slug]
        gx0, gy0 = x0 - PASO, y0 - PASO
        gw = (x1 - x0 + 2 * PASO) // PASO + 2
        gh = (y1 - y0 + 2 * PASO) // PASO + 2
        gy, gx = np.mgrid[0:gh, 0:gw]
        p = np.stack([gx0 + gx * PASO, gy0 + gy * PASO], 2).astype(np.float64)
        uv = p @ A[:, :2].T + A[:, 2]
        t["%s|%s|A" % (h, slug)] = A.astype(np.float64)
        t["%s|%s|o" % (h, slug)] = np.array([gx0, gy0, PASO], np.float64)
        t["%s|%s|uv" % (h, slug)] = uv.astype(np.float32)
    return t


# --- la malla del visor ------------------------------------------------------------
def _alto_arriba(u):
    """Alto de la carroceria en cada punto del largo (u en metros desde el morro)."""
    u = np.asarray(u, float)
    z = np.full(u.shape, CINTURA)
    a = u <= CAPO_FIN[0]
    z[a] = MORRO_Z + (CAPO_FIN[1] - MORRO_Z) * u[a] / CAPO_FIN[0]
    b = (u > CAPO_FIN[0]) & (u < 1.30)
    z[b] = CAPO_FIN[1] + (CINTURA - CAPO_FIN[1]) * (u[b] - CAPO_FIN[0]) / (1.30 - CAPO_FIN[0])
    c = u >= 3.95
    z[c] = CINTURA + (COLA_Z - CINTURA) * np.clip((u[c] - 3.95) / 0.10, 0, 1)
    return z


class _Malla:
    def __init__(self):
        self.v, self.i = [], []

    def rejilla(self, punto, na, nb, normal, piel):
        """Una cara como rejilla de na x nb celdas. `punto(a, b)` con a, b en 0..1 da
        el punto 3D; `normal(p)` la normal hacia fuera."""
        base = sum(len(x) for x in self.v)
        a = np.linspace(0, 1, na + 1)
        b = np.linspace(0, 1, nb + 1)
        A, B = np.meshgrid(a, b, indexing="ij")
        P = punto(A, B).reshape(-1, 3)
        N = normal(P)
        self.v.append(np.concatenate([P, N, np.full((len(P), 1), piel)], 1))
        k = np.arange((na + 1) * (nb + 1)).reshape(na + 1, nb + 1)
        q0, q1 = k[:-1, :-1].ravel(), k[1:, :-1].ravel()
        q2, q3 = k[1:, 1:].ravel(), k[:-1, 1:].ravel()
        tri = np.concatenate([np.stack([q0, q1, q2], 1), np.stack([q0, q2, q3], 1)])
        # el sentido de los triangulos se elige para que su normal geometrica salga
        # hacia fuera, igual que la normal guardada
        if len(tri):
            p = P[tri]
            ng = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
            al_reves = (ng * N[tri[:, 0]]).sum(1) < 0
            tri[al_reves] = tri[al_reves][:, [0, 2, 1]]
        self.i.append(tri + base)

    def bytes(self):
        V = np.concatenate(self.v).astype(np.float32)
        I = np.concatenate(self.i).astype(np.uint32)
        return V, I


def malla():
    """(vertices float32 n x 7, indices uint32, meta) de un coche de cajas: carroceria con
    capo inclinado, habitaculo de cristal y cuatro ruedas. piel = 1 donde va vinilo."""
    m = _Malla()
    y0 = -LARGO / 2
    w = ANCHO / 2
    nu = int(LARGO / 0.08)

    def costado(signo):
        def punto(a, b):
            u = a * LARGO
            z = BAJOS + b * (_alto_arriba(u) - BAJOS)
            return np.stack([np.full(u.shape, signo * w), y0 + u, z], -1)
        return punto

    for signo in (1, -1):
        m.rejilla(costado(signo), nu, 10, lambda P, s=signo: np.tile([s, 0.0, 0.0], (len(P), 1)), 1.0)

    def arriba(a, b):
        u = a * LARGO
        return np.stack([-w + b * ANCHO, y0 + u, _alto_arriba(u)], -1)

    def normal_arriba(P):
        u = P[:, 1] - y0
        du = 0.002
        dz = (_alto_arriba(u + du) - _alto_arriba(u - du)) / (2 * du)
        n = np.stack([np.zeros(len(P)), -dz, np.ones(len(P))], 1)
        return n / np.linalg.norm(n, axis=1, keepdims=True)

    m.rejilla(arriba, nu, int(ANCHO / 0.08), normal_arriba, 1.0)
    m.rejilla(lambda a, b: np.stack([-w + b * ANCHO, y0 + a * LARGO, np.full(a.shape, BAJOS)], -1),
              nu, int(ANCHO / 0.08), lambda P: np.tile([0.0, 0.0, -1.0], (len(P), 1)), 0.0)
    m.rejilla(lambda a, b: np.stack([-w + a * ANCHO, np.full(a.shape, y0),
                                     BAJOS + b * (MORRO_Z - BAJOS)], -1),
              int(ANCHO / 0.08), 6, lambda P: np.tile([0.0, -1.0, 0.0], (len(P), 1)), 1.0)
    m.rejilla(lambda a, b: np.stack([-w + a * ANCHO, np.full(a.shape, -y0),
                                     BAJOS + b * (COLA_Z - BAJOS)], -1),
              int(ANCHO / 0.08), 11, lambda P: np.tile([0.0, 1.0, 0.0], (len(P), 1)), 1.0)

    # el habitaculo: perfil de cuatro tramos extruido a lo ancho, todo cristal (piel 0)
    perfil = [(1.30, CINTURA), (2.05, ALTO), (3.35, ALTO), (4.05, COLA_Z)]
    wc = 0.78
    for (ua, za), (ub, zb) in zip(perfil[:-1], perfil[1:]):
        def tramo(a, b, ua=ua, za=za, ub=ub, zb=zb):
            return np.stack([-wc + b * 2 * wc, y0 + ua + a * (ub - ua), za + a * (zb - za)], -1)
        n = np.array([0.0, -(zb - za), (ub - ua)])
        n /= np.linalg.norm(n)
        m.rejilla(tramo, 8, 12, lambda P, n=n: np.tile(n, (len(P), 1)), 0.0)
    for signo in (1, -1):
        def lado(a, b, s=signo):
            u = 1.30 + a * (4.05 - 1.30)
            arriba_ = np.interp(u, [p[0] for p in perfil], [p[1] for p in perfil])
            z = CINTURA + b * (arriba_ - CINTURA)
            return np.stack([np.full(u.shape, s * wc), y0 + u, z], -1)
        m.rejilla(lado, 30, 4, lambda P, s=signo: np.tile([s, 0.0, 0.0], (len(P), 1)), 0.0)

    # cuatro ruedas, por dentro del costado: asoman por debajo de los bajos
    r, ancho_r = 0.33, 0.22
    for uc in (0.85, 3.80):
        for signo in (1, -1):
            xo = signo * (w - 0.03)
            xi = xo - signo * ancho_r

            def banda(a, b, uc=uc, xo=xo, xi=xi):
                t = a * 2 * np.pi
                return np.stack([xi + b * (xo - xi), y0 + uc + r * np.cos(t), r + r * np.sin(t)], -1)

            def nbanda(P, uc=uc):
                d = np.stack([np.zeros(len(P)), P[:, 1] - (y0 + uc), P[:, 2] - r], 1)
                return d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
            m.rejilla(banda, 24, 1, nbanda, 0.0)

            def tapa(a, b, uc=uc, xo=xo):
                t = a * 2 * np.pi
                return np.stack([np.full(a.shape, xo), y0 + uc + b * r * np.cos(t),
                                 r + b * r * np.sin(t)], -1)
            m.rejilla(tapa, 24, 1, lambda P, s=signo: np.tile([s, 0.0, 0.0], (len(P), 1)), 0.0)

    V, I = m.bytes()
    pos = V[:, :3]
    meta = {"vertices": int(len(V)), "triangulos": int(len(I)), "flotantes_por_vertice": 7,
            "min": [round(float(x), 6) for x in pos.min(0)],
            "max": [round(float(x), 6) for x in pos.max(0)],
            "bytes_vertices": int(V.nbytes), "bytes_indices": int(I.nbytes)}
    return V, I, meta


def piezas_3d():
    """Los rectangulos de `piezas3d.POR_DEFECTO['demo']`, sacados de la misma geometria."""
    def tx(x):
        return round((x + ANCHO / 2) / ANCHO, 4)

    sal = []
    for h, lista in PIEZAS.items():
        for slug, (u0, u1, v0, v1), _d in lista:
            if h.startswith("costado"):
                vista = "izq" if h.endswith("izq") else "der"
                r = [round(u0 / (LARGO * 100), 4), round(u1 / (LARGO * 100), 4),
                     round(v0 / (ALTO * 100), 4), round(v1 / (ALTO * 100), 4)]
                sal.append({"slug": slug, "vista": vista, "r": r})
            elif slug == "morro":
                z0, z1 = MORRO_Z + v0 / 100.0, MORRO_Z + v1 / 100.0
                sal.append({"slug": slug, "vista": "frente",
                            "r": [tx(u0 / 100.0), tx(u1 / 100.0),
                                  round(z0 / ALTO, 4), round(z1 / ALTO, 4)]})
            elif slug == "capo":
                c = CAPO_FIN[0] / np.hypot(CAPO_FIN[0], CAPO_FIN[1] - MORRO_Z)
                sal.append({"slug": slug, "vista": "arriba", "giro": -180.0,
                            "r": [round(v0 * c / (LARGO * 100), 4), round(v1 * c / (LARGO * 100), 4),
                                  tx(u0 / 100.0), tx(u1 / 100.0)]})
            else:                                  # cola: + a la derecha de quien mira = -x
                sal.append({"slug": slug, "vista": "cola",
                            "r": [tx(-u1 / 100.0), tx(-u0 / 100.0),
                                  round(v0 / (ALTO * 100), 4), round(v1 / (ALTO * 100), 4)]})
    return sal


def todo():
    """{ruta relativa: bytes o array} de los seis ficheros."""
    ps = piezas()
    plant, lab, fichas = plantilla_y_zonas(ps)
    V, I, meta = malla()
    return {"plantilla": plant, "mapa": lab,
            "zonas": {"modelo": MODELO, "lado": LADO, "zonas": fichas},
            "tabla": tabla(ps, fichas), "malla": (V, I), "malla_meta": meta}


def rutas(destino=None):
    import config
    if destino:
        b = os.path.abspath(destino)
        d = {k: os.path.join(b, k) for k in ("plantillas", "zonas", "hojas", "malla")}
    else:
        d = {"plantillas": config.PLANTILLAS, "zonas": config.ZONAS,
             "hojas": config.HOJAS, "malla": config.MALLA}
    return {"plantilla": os.path.join(d["plantillas"], "plantilla_%s.png" % MODELO),
            "mapa": os.path.join(d["zonas"], "mapa_%s.png" % MODELO),
            "zonas": os.path.join(d["zonas"], "zonas_%s.json" % MODELO),
            "tabla": os.path.join(d["hojas"], "%s.npz" % MODELO),
            "malla": os.path.join(d["malla"], "%s.bin" % MODELO),
            "malla_meta": os.path.join(d["malla"], "%s.json" % MODELO)}


def escribe(destino=None):
    t, r = todo(), rutas(destino)
    for k in r:
        os.makedirs(os.path.dirname(r[k]), exist_ok=True)
    t["plantilla"].save(r["plantilla"])
    t["mapa"].save(r["mapa"])
    with io.open(r["zonas"], "w", encoding="utf-8") as f:
        json.dump(t["zonas"], f, ensure_ascii=False, indent=1)
    np.savez_compressed(r["tabla"], **t["tabla"])
    V, I = t["malla"]
    with open(r["malla"], "wb") as f:
        f.write(V.tobytes() + I.tobytes())
    with io.open(r["malla_meta"], "w", encoding="utf-8") as f:
        json.dump(t["malla_meta"], f, ensure_ascii=False, indent=1)
    return r


def diferencias(destino=None):
    """Lo que en disco no es lo que saldria ahora. Lista vacia = todo al dia."""
    t, r, mal = todo(), rutas(destino), []
    for k in ("plantilla", "mapa"):
        if not os.path.exists(r[k]) or not np.array_equal(np.array(Image.open(r[k])),
                                                          np.array(t[k])):
            mal.append(r[k])
    for k in ("zonas", "malla_meta"):
        if not os.path.exists(r[k]) or json.load(io.open(r[k], encoding="utf-8")) != \
                json.loads(json.dumps(t[k])):
            mal.append(r[k])
    if os.path.exists(r["tabla"]):
        with np.load(r["tabla"]) as d:
            igual = sorted(d.files) == sorted(t["tabla"]) and all(
                np.array_equal(d[k], t["tabla"][k]) for k in d.files)
    else:
        igual = False
    if not igual:
        mal.append(r["tabla"])
    V, I = t["malla"]
    if not os.path.exists(r["malla"]) or open(r["malla"], "rb").read() != V.tobytes() + I.tobytes():
        mal.append(r["malla"])
    return mal


def main():
    destino = None
    if "--destino" in sys.argv:
        destino = sys.argv[sys.argv.index("--destino") + 1]
    if "--mira" in sys.argv:
        mal = diferencias(destino)
        for x in mal:
            print("  distinto o ausente:", x)
        print("al dia" if not mal else "%d ficheros por rehacer" % len(mal))
        return 1 if mal else 0
    r = escribe(destino)
    for k, v in r.items():
        print("  %-11s %s" % (k, v))
    if "--rectangulos" in sys.argv:
        print(json.dumps(piezas_3d(), indent=1))
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main())
