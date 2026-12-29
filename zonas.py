# -*- coding: utf-8 -*-
"""zonas.py — parte la plantilla de un modelo en PANELES con nombre, y los deja en disco.

POR QUE: un wrap de patron no necesita saber donde esta nada — se rellena el lienzo
entero y ya. Pero para poner un personaje en una puerta y un color en el capo hay que
saber que pixel es que panel, y eso el modelo de imagen no lo sabe. Aqui se calcula una
vez y se guarda.

COMO: la plantilla es una mascara binaria y cada panel es una isla separada (no se
tocan entre si). Etiquetado de componentes conexos por BFS, sin scipy.

LOS NOMBRES SE ASIGNAN POR GEOMETRIA, NO POR EL NUMERO DE ISLA. El numero depende del
orden del barrido y de cuantas motas de borde haya antes, asi que dos plantillas del
mismo coche bajadas de sitios distintos pueden numerar distinto. Cada panel conocido
lleva aqui su centro y su area de referencia (`REFERENCIA`), y cada isla se casa con el
panel mas parecido. Si alguno no casa, NO se escribe nada y se dice cual: un panel mal
nombrado no da error, pone el dibujo en otro sitio y solo se ve en el coche.

LA ROTACION ES EL DATO QUE MAS IMPORTA y es el que nadie adivina: el mapa UV tiene cada
panel girado a su aire. Un personaje pegado sin girar sale tumbado en el coche. Medido
girando el recorte en las cuatro posiciones y mirando cual se lee:

    capo 180 · morro 180 · porton 0 · paragolpes trasero 0
    todo lo del lado izquierdo 90 · todo lo del derecho 270

`rot` es cuanto hay que girar el recorte para LEERLO. Al componer se aplica la contraria.

CADA MODELO LLEVA SU TABLA, Y ES A PROPOSITO: los tres Model 3 tienen DESPIECE
DISTINTO. El 2024+ separa las aletas delanteras del morro (el anterior las trae pegadas)
y mete una moldura bajo el porton; el Performance ademas funde las dos puertas de cada
lado en un solo panel del 13 %, que es justo la suma de las dos. Forzar 15 nombres sobre
21 paneles reparte nombres falsos con pinta de correctos.

Salida por modelo, en `zonas/` (o WRAP_ZONAS):
    mapa_<modelo>.png    PNG en gris, valor de pixel = id de panel (0 = fuera)
    zonas_<modelo>.json  id, nombre, slug, caja, area y rotacion

    python zonas.py --modelo model3_2024_sp          con la plantilla ya en plantillas/
    python zonas.py --modelo model3_2024_sp --pinta  y mapa_pintado_<modelo>.png para mirarlo
    python zonas.py                                  todos los que tengan plantilla
"""
import io
import json
import os
import sys
from collections import deque

import numpy as np
from PIL import Image, ImageDraw

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)

TITULOS = {
    "morro":            "Morro (paragolpes delantero)",
    "aleta_del_izq":    "Aleta delantera izquierda",
    "aleta_del_der":    "Aleta delantera derecha",
    "capo":             "Capó",
    "pilar_izq":        "Marco del techo izquierdo",
    "pilar_der":        "Marco del techo derecho",
    "retrovisor_izq":   "Retrovisor izquierdo",
    "retrovisor_der":   "Retrovisor derecho",
    "puerta_del_izq":   "Puerta delantera izquierda",
    "puerta_del_der":   "Puerta delantera derecha",
    "puerta_tras_izq":  "Puerta trasera izquierda",
    "puerta_tras_der":  "Puerta trasera derecha",
    "puertas_izq":      "Las dos puertas izquierdas",
    "puertas_der":      "Las dos puertas derechas",
    "lateral_izq":      "Faldón y aleta trasera izquierda",
    "lateral_der":      "Faldón y aleta trasera derecha",
    "porton":           "Portón trasero",
    "moldura_tras":     "Moldura bajo el portón",
    "paragolpes_tras":  "Paragolpes trasero",
}
# LO QUE UNA PLANTILLA UNE LO DICE EL NOMBRE. En el Model 3 anterior a 2024 el morro y
# la aleta izquierda son la misma isla: quien pinta el morro pinta la aleta.
PROPIOS = {
    ("model3", "morro"): "Morro (paragolpes delantero) y aleta delantera izquierda",
}

# cuanto hay que girar el recorte para LEERLO derecho
ROT = {
    "morro": 180, "aleta_del_izq": 180, "aleta_del_der": 180, "capo": 180,
    "pilar_izq": 90, "pilar_der": 270,
    "retrovisor_izq": 90, "retrovisor_der": 270,
    "puerta_del_izq": 90, "puerta_del_der": 270,
    "puerta_tras_izq": 90, "puerta_tras_der": 270,
    "puertas_izq": 90, "puertas_der": 270,
    "lateral_izq": 90, "lateral_der": 270,
    "porton": 0, "moldura_tras": 0, "paragolpes_tras": 0,
}
# un modelo que coloca una pieza con otro giro lo dice aqui: el coche de demostracion
# dibuja las aletas con el costado, y no con el frente
ROT_DE = {
    "demo": {"aleta_del_izq": 90, "aleta_del_der": 270},
}

# panel -> (centro x, centro y, area en pixeles) en la plantilla de 1024 x 1024. Es la
# huella de cada panel, no la plantilla: con esto se reconoce cual es cual.
REFERENCIA = {
    "model3": {
        "morro": (430.6, 140.3, 66542),
        "aleta_del_der": (837.4, 280.4, 16464),
        "capo": (511.6, 288.9, 44796),
        "pilar_izq": (341.2, 432.8, 8261),
        "pilar_der": (682.7, 432.5, 8219),
        "retrovisor_izq": (275.9, 448.4, 1953),
        "retrovisor_der": (748.6, 447.0, 1945),
        "puerta_del_izq": (144.7, 492.2, 29912),
        "puerta_del_der": (883.3, 490.5, 29926),
        "puerta_tras_izq": (147.1, 704.7, 24955),
        "puerta_tras_der": (881.0, 702.8, 24939),
        "lateral_izq": (106.9, 764.4, 31288),
        "lateral_der": (920.6, 761.7, 31170),
        "porton": (510.7, 804.7, 37623),
        "paragolpes_tras": (513.1, 947.5, 38257),
    },
    "model3_2024_sp": {
        "morro": (511.5, 81.9, 54436),
        "aleta_del_izq": (158.7, 196.7, 19086),
        "aleta_del_der": (871.0, 195.2, 19085),
        "capo": (512.9, 282.3, 51161),
        "pilar_izq": (268.8, 585.6, 9050),
        "pilar_der": (761.8, 585.6, 9058),
        "retrovisor_izq": (347.7, 440.4, 2314),
        "retrovisor_der": (677.0, 440.4, 2307),
        "puerta_del_izq": (162.4, 435.1, 32485),
        "puerta_del_der": (865.8, 435.1, 32497),
        "puerta_tras_izq": (170.4, 651.5, 27003),
        "puerta_tras_der": (857.8, 651.5, 26993),
        "lateral_izq": (114.0, 692.0, 40277),
        "lateral_der": (913.8, 692.1, 40271),
        "porton": (513.0, 708.9, 32038),
        "moldura_tras": (512.0, 810.4, 10961),
        "paragolpes_tras": (511.7, 922.3, 39563),
    },
    "model3_2024_perf": {
        "morro": (512.2, 76.9, 44469),
        "aleta_del_izq": (156.2, 200.8, 19953),
        "aleta_del_der": (872.8, 200.4, 20392),
        "capo": (512.5, 286.7, 54047),
        "pilar_izq": (267.7, 585.5, 11152),
        "pilar_der": (760.8, 577.6, 10851),
        "retrovisor_izq": (347.9, 443.8, 2410),
        "retrovisor_der": (677.7, 443.7, 2367),
        "puertas_izq": (167.1, 533.7, 59844),
        "puertas_der": (860.8, 533.0, 59434),
        "lateral_izq": (115.5, 697.8, 42452),
        "lateral_der": (912.0, 697.1, 42015),
        "porton": (512.9, 707.1, 31898),
        "moldura_tras": (511.3, 811.3, 12658),
        "paragolpes_tras": (512.7, 928.1, 47267),
    },
    # el coche inventado de `crea_demo.py` (lo comprueba `prueba_motor.py`)
    "demo": {
        "morro": (512.0, 80.0, 36369),
        "aleta_del_izq": (210.0, 188.0, 15661),
        "aleta_del_der": (813.0, 188.0, 15661),
        "capo": (512.0, 242.0, 58417),
        "puerta_del_izq": (130.0, 396.0, 27121),
        "puerta_del_der": (893.0, 396.0, 27121),
        "puerta_tras_izq": (138.0, 590.0, 24865),
        "puerta_tras_der": (885.0, 590.0, 24865),
        "lateral_izq": (102.0, 812.0, 31513),
        "lateral_der": (921.0, 812.0, 31513),
        "porton": (512.0, 832.0, 22777),
        "moldura_tras": (512.0, 890.0, 4957),
        "paragolpes_tras": (512.0, 940.0, 23373),
    },
}
# lo que se admite entre una isla y su panel de referencia
TOLERA_PX = 40          # distancia entre centros
TOLERA_AREA = 0.25      # diferencia relativa de area
MIN_AREA = 300          # los cachos de menos son ruido del borde, no paneles
SOBRA = 2000            # una isla sin panel a partir de este tamano es un error

# Orden en que se ensenan: de delante a atras del coche.
ORDEN = ["morro", "aleta_del_izq", "aleta_del_der", "capo",
         "pilar_izq", "pilar_der", "retrovisor_izq", "retrovisor_der",
         "puerta_del_izq", "puerta_del_der", "puerta_tras_izq", "puerta_tras_der",
         "puertas_izq", "puertas_der", "lateral_izq", "lateral_der",
         "porton", "moldura_tras", "paragolpes_tras"]

# color de cada panel en el mapa de comprobacion (no se usa al generar)
PAL = {"morro": (230, 80, 80), "aleta_del_izq": (240, 150, 90),
       "aleta_del_der": (190, 50, 140), "capo": (250, 190, 60),
       "pilar_izq": (120, 220, 220), "pilar_der": (50, 150, 170),
       "retrovisor_izq": (255, 255, 130), "retrovisor_der": (215, 210, 40),
       "puerta_del_izq": (90, 210, 100), "puerta_del_der": (25, 130, 55),
       "puerta_tras_izq": (100, 150, 255), "puerta_tras_der": (35, 65, 185),
       "puertas_izq": (90, 210, 100), "puertas_der": (25, 130, 55),
       "lateral_izq": (205, 130, 255), "lateral_der": (125, 55, 190),
       "porton": (255, 140, 200), "moldura_tras": (150, 90, 120),
       "paragolpes_tras": (165, 165, 165)}


def rot_de(modelo, slug):
    """El giro de una pieza en ese modelo."""
    return ROT_DE.get(modelo, {}).get(slug, ROT.get(slug, 0))


def islas(mask):
    """Componentes conexos por BFS. Devuelve (etiquetas, cuantas). Los ids salen en el
    orden de un barrido por filas."""
    h, w = mask.shape
    lab = np.zeros((h, w), np.int32)
    n = 0
    for y in range(h):
        fila = mask[y]
        if not fila.any():
            continue
        for x in np.nonzero(fila)[0]:
            if lab[y, x]:
                continue
            n += 1
            q = deque([(y, x)])
            lab[y, x] = n
            while q:
                cy, cx = q.popleft()
                for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    ny, nx = cy + dy, cx + dx
                    if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and lab[ny, nx] == 0:
                        lab[ny, nx] = n
                        q.append((ny, nx))
    return lab, n


def ficha(lab, i):
    ys, xs = np.where(lab == i)
    return {
        "id": int(i), "area": int(len(ys)),
        "caja": [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1],
        "cx": round(float(xs.mean()), 1), "cy": round(float(ys.mean()), 1),
    }


def casa(fichas, ref):
    """{id de isla: slug}, o RuntimeError con lo que no casa.

    Se casan de la pareja mas parecida a la menos, y cada isla y cada panel una sola
    vez. Una isla grande que sobra es un error; una mota pequena que sobra, no."""
    pares = []
    for f in fichas:
        for slug, (cx, cy, area) in ref.items():
            d = ((f["cx"] - cx) ** 2 + (f["cy"] - cy) ** 2) ** 0.5
            da = abs(f["area"] - area) / float(area)
            if d <= TOLERA_PX and da <= TOLERA_AREA:
                pares.append((d / TOLERA_PX + da / TOLERA_AREA, f["id"], slug))
    pares.sort()
    de, usados = {}, set()
    for _c, i, slug in pares:
        if i in de or slug in usados:
            continue
        de[i] = slug
        usados.add(slug)
    faltan = [s for s in ref if s not in usados]
    sobran = [f for f in fichas if f["id"] not in de and f["area"] >= SOBRA]
    if faltan or sobran:
        raise RuntimeError(
            "la plantilla no casa con la tabla de este modelo. Paneles sin isla: %s. "
            "Islas grandes sin panel: %s. No se ha escrito nada."
            % (", ".join(faltan) or "ninguno",
               ", ".join("id %d en (%.0f, %.0f), %d px" % (f["id"], f["cx"], f["cy"],
                                                           f["area"]) for f in sobran)
               or "ninguna"))
    return de


def pinta(lab, fichas, ruta, titulo):
    """Mapa coloreado para MIRARLO. Si un panel se llama como el de al lado, no hay
    excepcion que lo diga: se ve."""
    col = np.zeros(lab.shape + (3,), np.uint8)
    for f in fichas:
        col[lab == f["id"]] = PAL.get(f["slug"], (255, 255, 255))
    im = Image.fromarray(col).resize((760, 760), Image.NEAREST)
    d = ImageDraw.Draw(im)
    for f in fichas:
        d.text((f["cx"] * 760 / 1024 - 26, f["cy"] * 760 / 1024 - 6),
               f["slug"][:17], fill=(0, 0, 0))
    d.text((6, 4), titulo, fill=(255, 255, 255))
    im.save(ruta)


def calcula(modelo, plantilla=None):
    """(mapa de ids uint8, fichas, lado, % cubierto) de un modelo.

    `plantilla` es una imagen PIL; sin ella se lee la de `plantillas/` con la MISMA regla
    que usa el motor para la silueta (alfa si lo trae, luminancia si no)."""
    ref = REFERENCIA.get(modelo)
    if not ref:
        raise KeyError("no hay tabla de paneles para %r. Las que hay: %s"
                       % (modelo, ", ".join(k for k in sorted(REFERENCIA) if REFERENCIA[k])))
    if plantilla is None:
        import motor
        plantilla = motor.plantilla_de(modelo)
    m = np.array(plantilla.convert("L")) > 250
    lab, n = islas(m)
    fichas = [ficha(lab, i) for i in range(1, n + 1)]
    fichas = [f for f in fichas if f["area"] >= MIN_AREA]
    de = casa(fichas, ref)
    if max(de) > 255:
        raise RuntimeError("hay mas de 255 islas antes del ultimo panel y el mapa es de "
                           "8 bits: limpia las motas de la plantilla")
    fichas = [f for f in fichas if f["id"] in de]
    for f in fichas:
        f["slug"] = de[f["id"]]
        f["titulo"] = PROPIOS.get((modelo, f["slug"])) or TITULOS.get(f["slug"], f["slug"])
        f["rot"] = rot_de(modelo, f["slug"])
    # el mapa se queda solo con los paneles nombrados
    lab = np.where(np.isin(lab, list(de)), lab, 0).astype(np.uint8)
    fichas.sort(key=lambda f: ORDEN.index(f["slug"]) if f["slug"] in ORDEN else 99)
    total = float(m.sum())
    for f in fichas:
        f["pct"] = round(f["area"] / total * 100, 1)
    return lab, fichas, int(m.shape[0]), total / m.size * 100


def escribe(modelo, destino=None, pintar=False, plantilla=None):
    """Escribe mapa_<modelo>.png y zonas_<modelo>.json. Devuelve las fichas."""
    import config
    destino = destino or config.ZONAS
    lab, fichas, lado, cubre = calcula(modelo, plantilla)
    os.makedirs(destino, exist_ok=True)
    Image.fromarray(lab, "L").save(os.path.join(destino, "mapa_%s.png" % modelo))
    with io.open(os.path.join(destino, "zonas_%s.json" % modelo), "w",
                 encoding="utf-8") as f:
        json.dump({"modelo": modelo, "lado": lado, "zonas": fichas}, f,
                  ensure_ascii=False, indent=1)
    if pintar:
        pinta(lab, fichas, os.path.join(destino, "mapa_pintado_%s.png" % modelo), modelo)
    print("\n%s — %d paneles, cubren el %.1f%% del lienzo" % (modelo, len(fichas), cubre))
    for f in fichas:
        print("   %-17s %-34s %4.1f%%  rot %3d" % (f["slug"], f["titulo"], f["pct"], f["rot"]))
    return fichas


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    import motor
    pintar = "--pinta" in sys.argv
    if "--modelo" in sys.argv:
        modelos = [sys.argv[sys.argv.index("--modelo") + 1]]
    else:
        modelos = []
        for k in REFERENCIA:
            try:
                motor.ruta_plantilla(k)
                modelos.append(k)
            except FileNotFoundError:
                pass
        if not modelos:
            print("No hay ninguna plantilla en %s. Ver README." % motor.PLANTILLAS)
            return 1
    mal = 0
    for k in modelos:
        try:
            escribe(k, pintar=pintar)
        except Exception as e:
            print("\n%s: %s" % (k, e))
            mal += 1
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
