# -*- coding: utf-8 -*-
"""hoja.py — el costado del coche como UNA hoja de vinilo, y no como recortes sueltos.

EL FALLO QUE ARREGLA. La plantilla del Model 3 parte el coche en 17 recortes. Cada
uno esta a 5 mm por pixel y sin deformar, pero CORRIDO respecto a sus vecinos: 4 cm
entre las dos puertas, 17 entre las puertas y el lateral, 31 hasta la aleta. El motor
pintaba en la plantilla como si fuera el coche, asi que una franja que en la plantilla
cruza recta de una puerta a otra, en el coche da un salto en la junta. Y con el mismo
`giro` en los dos costados, uno sube hacia la cola y el otro baja: girar no es reflejar.

COMO. `hojas/<modelo>.npz` dice que punto de la chapa pinta cada pixel, en centimetros.
La tabla se mide sobre un modelo 3D del coche, casando los bordes que en el coche se
tocan y contando el hueco de la junta (en el costado del Model 3 queda 1 mm de media).
Este proyecto solo trae la del coche de demostracion; el formato esta al final de este
texto, para quien quiera hacer la de su coche. Con la tabla:

    1. Lo que CRUZA varias piezas sigue recto. Una pegatina o un grupo de paneles se
       dibuja una vez y cada pieza coge su trozo de donde esta en el coche. La pieza que
       hay debajo del centro de la pegatina sale EXACTAMENTE igual que antes.
    2. Una pegatina se puede colocar en centimetros del coche con `en`:

         "en": "costados"      los dos, en espejo (o "costado_izq" / "costado_der")
         "x_cm": 205           del morro hacia la cola   (el coche mide 472)
         "y_cm": 60            altura desde el suelo
         "cm": 120             el lado largo de la figura
         "giro": -8            como lo ve quien mira ESE costado

       En "costados" el derecho sale reflejado: la figura mirando tambien hacia el morro
       y con el giro al reves. LOS TEXTOS NO SE REFLEJAN, solo cambian de sitio y de
       giro. Con `"refleja": false` una figura tampoco (un logo, por ejemplo).

         "en": "frente"        x_cm desde el centro (+ a la derecha de quien mira de
                               frente), y_cm sobre la junta entre capo y morro
         "en": "cola"          x_cm desde el centro, y_cm altura desde el suelo

Un modelo sin su tabla en `hojas/` se pinta como siempre.

EL FORMATO DE LA TABLA. Un `.npz` con tres arrays por pieza y hoja, con la clave
`<hoja>|<pieza>|<que>`:

    A    (2, 3)       la parte rigida: [u, v] = A[:, :2] @ [x, y] + A[:, 2], de pixel de
                      la plantilla (centro del pixel) a centimetros de la hoja
    o    (3,)         la rejilla: x0, y0 y paso, en pixeles de la plantilla
    uv   (gh, gw, 2)  [u, v] en cada punto de la rejilla; lo que se aparte de A es la
                      correccion suave que cierra la junta. Con correccion cero, uv = A.

Las hojas son las cuatro de `SIGNO` y las piezas, las de `PROPIAS`.
"""
from __future__ import annotations

import os
import sys

import numpy as np
from PIL import Image

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
import config                                  # noqa: E402

# en el costado derecho el morro queda a la DERECHA de quien mira
SIGNO = {"costado_izq": 1, "costado_der": -1, "frente": 1, "cola": 1}
# las piezas donde cae una pegatina de esa hoja si no dice `recorta`
PROPIAS = {
    "costado_izq": ("puerta_del_izq", "puerta_tras_izq", "lateral_izq", "aleta_del_izq"),
    "costado_der": ("puerta_del_der", "puerta_tras_der", "lateral_der", "aleta_del_der"),
    "frente": ("capo", "morro"),
    "cola": ("porton", "moldura_tras", "paragolpes_tras"),
}
PX_CM = 4.0          # la figura se dibuja al doble de fina que la plantilla (2 px/cm)
SS = 2               # y se muestrea 2x2 por pixel

_tablas: dict = {}
_pix: dict = {}
_uv: dict = {}
_pasa: dict = {}


def tabla(modelo):
    """{(hoja, pieza): (origen, correccion en la rejilla, matriz)} o None si no hay."""
    if modelo not in _tablas:
        r = os.path.join(config.HOJAS, "%s.npz" % modelo)
        t = None
        if os.path.exists(r):
            t = {}
            with np.load(r) as d:
                for k in d.files:
                    if k.endswith("|uv"):
                        h, s, _ = k.split("|")
                        A = d["%s|%s|A" % (h, s)]
                        o = d["%s|%s|o" % (h, s)]
                        uv = d[k].astype(np.float64)
                        gy, gx = np.mgrid[0:uv.shape[0], 0:uv.shape[1]]
                        p = np.stack([o[0] + gx * o[2], o[1] + gy * o[2]], 2)
                        # se guarda la CORRECCION sobre la matriz: fuera de la pieza se
                        # sigue la matriz con la correccion del borde, sin dispararse
                        t[(h, s)] = (o.astype(float), uv - (p @ A[:, :2].T + A[:, 2]), A)
        _tablas[modelo] = t
    return _tablas[modelo]


def hay(modelo):
    return bool(tabla(modelo))


def hoja_de(modelo, slug):
    """La hoja a la que pertenece una pieza (la aleta es del costado)."""
    if not hay(modelo):
        return None
    for h, ps in PROPIAS.items():
        if slug in ps:
            return h
    return None


def uv_en(modelo, h, slug, p):
    """Punto(s) de la plantilla -> centimetros de la hoja, siguiendo ESA pieza."""
    o, c, A = tabla(modelo)[(h, slug)]
    p = np.asarray(p, float)
    x = np.clip((p[..., 0] - o[0]) / o[2], 0, c.shape[1] - 1.001)
    y = np.clip((p[..., 1] - o[1]) / o[2], 0, c.shape[0] - 1.001)
    i, j = y.astype(int), x.astype(int)
    fy, fx = (y - i)[..., None], (x - j)[..., None]
    k = ((c[i, j] * (1 - fx) + c[i, j + 1] * fx) * (1 - fy)
         + (c[i + 1, j] * (1 - fx) + c[i + 1, j + 1] * fx) * fy)
    return p @ A[:, :2].T + A[:, 2] + k


def atlas_en(modelo, h, slug, uv):
    """Lo contrario: centimetros de la hoja -> plantilla, segun esa pieza."""
    A = tabla(modelo)[(h, slug)][2]
    I = np.linalg.inv(A[:, :2])
    uv = np.asarray(uv, float)
    p = (uv - A[:, 2]) @ I.T
    for _ in range(4):
        p = p - (uv_en(modelo, h, slug, p) - uv) @ I.T
    return p


def _pixeles(modelo, lab, fichas, slug):
    """(filas, columnas, caja) de los pixeles de una pieza, ordenados por fila."""
    k = (modelo, slug)
    if k not in _pix:
        f = next((g for g in fichas if g["slug"] == slug), None)
        if f is None:
            return None
        x0, y0, x1, y1 = f["caja"]
        y, x = np.nonzero(lab[y0:y1, x0:x1] == f["id"])
        _pix[k] = (y + y0, x + x0, f["caja"])
    return _pix[k]


def _uv_de(modelo, h, slug, lab, fichas, ss):
    """uv de cada pixel de la pieza, con ss x ss submuestras. Se calcula una vez."""
    k = (modelo, h, slug, ss)
    if k not in _uv:
        y, x, _c = _pixeles(modelo, lab, fichas, slug)
        d = (np.arange(ss) + 0.5) / ss - 0.5
        dx, dy = [a.ravel() for a in np.meshgrid(d, d)]
        p = np.stack([x[:, None] + dx, y[:, None] + dy], 2)
        _uv[k] = uv_en(modelo, h, slug, p).astype(np.float32)
    return _uv[k]


def _premul(im):
    a = np.array(im.convert("RGBA"), np.float32) / 255.0
    a[:, :, :3] *= a[:, :, 3:4]
    return a


def _toma(fig, fx, fy):
    """Muestrea `fig` (RGBA premultiplicado) y promedia las submuestras de cada pixel.
    Fuera de la figura, transparente. -> (n, 4) uint8 sin premultiplicar."""
    H, W = fig.shape[:2]
    out = np.zeros((fx.shape[0], 4), np.float32)
    plano = fig.reshape(-1, 4)
    for m in range(fx.shape[1]):
        x, y = fx[:, m], fy[:, m]
        k = np.nonzero((x > -1) & (x < W) & (y > -1) & (y < H))[0]
        if not len(k):
            continue
        x, y = x[k], y[k]
        x0, y0 = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
        ax, ay = x - x0, y - y0
        v = np.zeros((len(k), 4), np.float32)
        for dy, wy in ((0, 1 - ay), (1, ay)):
            for dx, wx in ((0, 1 - ax), (1, ax)):
                i, j = y0 + dy, x0 + dx
                w = (wx * wy * ((i >= 0) & (i < H) & (j >= 0) & (j < W))).astype(np.float32)
                v += plano[np.clip(i, 0, H - 1) * W + np.clip(j, 0, W - 1)] * w[:, None]
        out[k] += v
    out /= fx.shape[1]
    out[:, :3] /= np.maximum(out[:, 3:4], 1e-6)
    return np.clip(out * 255.0 + 0.5, 0, 255).astype(np.uint8)


def _toca(px, poligono, margen=14):
    """Que pixeles de la pieza puede tocar un poligono dado en plantilla."""
    y, x, _c = px
    x0, y0 = np.floor(poligono.min(0)) - margen
    x1, y1 = np.ceil(poligono.max(0)) + margen
    a, b = np.searchsorted(y, [y0, y1 + 1])
    if b <= a:
        return None
    k = np.nonzero((x[a:b] >= x0) & (x[a:b] <= x1))[0] + a
    return k if len(k) else None


def vuelca(fig, cx, cy, h, slugs, modelo, lab, fichas, px_cm=PX_CM):
    """Una figura en su vista (como se ve en el coche), centrada en (cx, cy) cm de la
    hoja `h` -> capa RGBA del tamano de la plantilla, repartida entre las piezas."""
    A = None
    W, H = fig.size
    s = SIGNO[h]
    out = np.zeros(lab.shape + (4,), np.uint8)
    ex, ey = W / 2.0 / px_cm, H / 2.0 / px_cm
    esq = np.array([[cx - ex, cy - ey], [cx + ex, cy - ey],
                    [cx + ex, cy + ey], [cx - ex, cy + ey]])
    for slug in slugs:
        if (h, slug) not in tabla(modelo):
            continue
        px = _pixeles(modelo, lab, fichas, slug)
        k = _toca(px, atlas_en(modelo, h, slug, esq)) if px else None
        if k is None:
            continue
        if A is None:
            A = _premul(fig)
        uv = _uv_de(modelo, h, slug, lab, fichas, SS)[k]
        out[px[0][k], px[1][k]] = _toma(A, W / 2.0 + s * (uv[..., 0] - cx) * px_cm - 0.5,
                                        H / 2.0 - (uv[..., 1] - cy) * px_cm - 0.5)
    return Image.fromarray(out, "RGBA")


def _equivale(modelo, h, manda, slug, lab, fichas):
    """Para cada pixel de `slug`, que punto de la plantilla seria si la pieza `manda`
    siguiera hasta alli. Es lo que hace que un dibujo cruce la junta recto."""
    k = (modelo, h, manda, slug)
    if k not in _pasa:
        _pasa[k] = atlas_en(modelo, h, manda,
                            _uv_de(modelo, h, slug, lab, fichas, 1)).astype(np.float32)
    return _pasa[k]


def sigue(fig, pos, h, manda, slugs, modelo, lab, fichas):
    """`fig`, ya girada y colocada en `pos` sobre la pieza `manda`, continuada en las
    demas. Devuelve la capa con SOLO esas otras piezas, o None si no las toca."""
    out = A = None
    x, y = pos
    w, a = fig.size
    esq = np.array([[x, y], [x + w, y], [x + w, y + a], [x, y + a]], float)
    uv4 = uv_en(modelo, h, manda, esq)
    for slug in slugs:
        if slug == manda or (h, slug) not in tabla(modelo):
            continue
        px = _pixeles(modelo, lab, fichas, slug)
        k = _toca(px, atlas_en(modelo, h, slug, uv4)) if px else None
        if k is None:
            continue
        q = _equivale(modelo, h, manda, slug, lab, fichas)[k]
        fx, fy = q[..., 0] - x, q[..., 1] - y
        n = np.nonzero(((fx > -1) & (fx < w) & (fy > -1) & (fy < a)).any(1))[0]
        if not len(n):
            continue
        if A is None:
            A = _premul(fig)
        v = _toma(A, fx[n], fy[n])
        if v[:, 3].any():
            if out is None:
                out = np.zeros(lab.shape + (4,), np.uint8)
            out[px[0][k[n]], px[1][k[n]]] = v
    return None if out is None else Image.fromarray(out, "RGBA")


def manda_en(cx, cy, recorta, lab, fichas, modelo):
    """(hoja, pieza que manda, las demas de su hoja) para una pegatina con el centro en
    (cx, cy), o None si no cruza nada.

    Manda la pieza de debajo del centro. Si el centro cae en una junta, la mas cercana.
    """
    t = tabla(modelo)
    if not t:
        return None
    rec = set(recorta or [])
    porid = {f["id"]: f["slug"] for f in fichas}
    s = (porid.get(int(lab[cy, cx]))
         if 0 <= cy < lab.shape[0] and 0 <= cx < lab.shape[1] else None)
    if s is None or (rec and s not in rec) or hoja_de(modelo, s) is None:
        mejor = None
        for f in fichas:
            if (rec and f["slug"] not in rec) or hoja_de(modelo, f["slug"]) is None:
                continue
            my, mx, (x0, y0, x1, y1) = _pixeles(modelo, lab, fichas, f["slug"])
            lejos = max(x0 - cx, cx - x1, 0) + max(y0 - cy, cy - y1, 0)
            if not len(mx) or (not rec and lejos > 40):
                continue
            d = ((mx - cx) ** 2 + (my - cy) ** 2).min()
            if mejor is None or d < mejor[0]:
                mejor = (d, f["slug"])
        if mejor is None:
            return None
        s = mejor[1]
    h = hoja_de(modelo, s)
    otras = [b for (g, b) in t if g == h and b != s and (not rec or b in rec)]
    # el parachoques trasero entra en el costado solo si se pide: su sitio es la cola
    if h.startswith("costado") and "paragolpes_tras" not in rec:
        otras = [b for b in otras if b != "paragolpes_tras"]
    if h == "frente" and not rec:
        otras = [b for b in otras if not b.startswith("aleta")]
    return (h, s, otras) if otras else None


def caja_vista(h, slugs, modelo, lab, fichas):
    """Lo que ocupan esas piezas en la hoja: (u0, v0, u1, v1) en cm. En un costado, la
    media con el otro: la plantilla los corta con 1,4 cm de diferencia y saldrian con la
    misma franja a dos alturas."""
    def caja(g, ss):
        u = np.array([np.concatenate([q.min((0, 1)), q.max((0, 1))]) for q in
                      (_uv_de(modelo, g, s, lab, fichas, 1) for s in ss)])
        return np.concatenate([u[:, :2].min(0), u[:, 2:].max(0)])
    c = caja(h, slugs)
    if h.startswith("costado"):
        a, b = ("_izq", "_der") if h.endswith("_izq") else ("_der", "_izq")
        otras = [s.replace(a, b) for s in slugs]
        if all((h.replace(a, b), s) in tabla(modelo) for s in otras):
            c = (c + caja(h.replace(a, b), otras)) / 2
    return tuple(float(x) for x in c)


def hojas_de_grupo(modelo, slugs):
    """[(hoja, piezas)] de un grupo de paneles: las que en el coche son una superficie.
    La aleta va con las puertas; si el grupo es de capo y morro, va con ellos."""
    por = {}
    for s in slugs:
        por.setdefault(hoja_de(modelo, s), []).append(s)
    if "frente" in por:
        for L in ("izq", "der"):
            if por.get("costado_" + L) == ["aleta_del_" + L]:
                por["frente"] += por.pop("costado_" + L)
    return [(h, ss) for h, ss in por.items() if h and len(ss) > 1]


def reparte(p):
    """Una pegatina con `en` -> [(hoja, pegatina de esa hoja)]. Aqui, y solo aqui, se
    hace el espejo de los costados."""
    en = p.get("en")
    if en != "costados":
        return [(en, p)] if en in SIGNO else []
    q = dict(p, giro=-float(p.get("giro", 0) or 0))
    if p.get("clase") not in ("texto", "numero") and p.get("refleja", True):
        q["espejo_x"] = not p.get("espejo_x")
        if p.get("sesgo_x"):
            q["sesgo_x"] = -float(p["sesgo_x"])
        if p.get("sesgo_y"):
            q["sesgo_y"] = -float(p["sesgo_y"])
    t = p.get("tinte")
    if isinstance(t, dict) and t.get("angulo") is not None:
        q["tinte"] = dict(t, angulo=(180 - float(t["angulo"])) % 360)
    if p.get("recorta"):
        q["recorta"] = [s.replace("_izq", "_der") for s in p["recorta"]]
    return [("costado_izq", p), ("costado_der", q)]
