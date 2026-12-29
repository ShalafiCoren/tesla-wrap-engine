# -*- coding: utf-8 -*-
"""Donde esta cada pieza del wrap EN EL COCHE.

El mapa UV de Tesla dice que pixeles son de cada pieza y con que giro, pero no
donde cae esa pieza en la chapa: es un empaquetado, hecho para aprovechar el
cuadrado. Mirandolo, el porton y el paragolpes salen uno encima de otro aunque en
el coche esten uno encima de otro de otra manera, y la puerta trasera puede estar
dibujada al lado de la delantera o debajo. Para un mockup 3D hace falta el dato
que falta: **el rectangulo fisico de cada pieza**.

Son quince numeros por modelo, se hacen una vez, y no hay forma de deducirlos del
PNG. Lo que si hay es forma de comprobarlos: se pintan sobre el coche y se mira.
Por eso el visor 3D (`visor3d.html`) trae los deslizadores — se colocan viendolo, no
escribiendo coordenadas.

Coordenadas normalizadas, para que valgan con cualquier malla:

    ty  0 = morro ................ 1 = cola
    tz  0 = bajos ................ 1 = techo
    tx  0 = costado derecho ...... 1 = costado izquierdo

y cada pieza lleva su vista, que decide que dos ejes usa su rectangulo:

    der / izq     -> [ty0, ty1, tz0, tz1]
    frente / cola -> [tx0, tx1, tz0, tz1]
    arriba        -> [ty0, ty1, tx0, tx1]

**El orden importa.** Se prueban de arriba abajo y gana la primera que contiene
al punto, asi que las piezas pequenas van antes que las grandes: el faldon
`lateral` cubre medio coche y se comeria las dos puertas.
"""
from __future__ import annotations

import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
import config                                  # noqa: E402

CARPETA = config.MALLA

# el punto de partida, a ojo de coche. No es la verdad: es lo que se corrige
# mirando, y en cuanto se guarda una vez manda el fichero.
POR_DEFECTO = {
    # el coche de demostracion: salen de la misma geometria que su plantilla y su
    # malla (`crea_demo.piezas_3d()`), asi que aqui si son la verdad
    "demo": [
        {"slug": "aleta_del_izq",   "vista": "izq",    "r": [0.0847, 0.2712, 0.3611, 0.6667]},
        {"slug": "aleta_del_der",   "vista": "der",    "r": [0.0847, 0.2712, 0.3611, 0.6667]},
        {"slug": "puerta_del_izq",  "vista": "izq",    "r": [0.2754, 0.4788, 0.2083, 0.6944]},
        {"slug": "puerta_del_der",  "vista": "der",    "r": [0.2754, 0.4788, 0.2083, 0.6944]},
        {"slug": "puerta_tras_izq", "vista": "izq",    "r": [0.4831, 0.6695, 0.2083, 0.6944]},
        {"slug": "puerta_tras_der", "vista": "der",    "r": [0.4831, 0.6695, 0.2083, 0.6944]},
        {"slug": "capo",            "vista": "arriba", "r": [0.0021, 0.2047, 0.1, 0.9],
         "giro": -180.0},
        {"slug": "porton",          "vista": "cola",   "r": [0.1, 0.9, 0.4583, 0.7222]},
        {"slug": "moldura_tras",    "vista": "cola",   "r": [0.1, 0.9, 0.3958, 0.4514]},
        {"slug": "paragolpes_tras", "vista": "cola",   "r": [0.0135, 0.9865, 0.1667, 0.3889]},
        {"slug": "morro",           "vista": "frente", "r": [0.0135, 0.9865, 0.1389, 0.4861]},
        {"slug": "lateral_izq",     "vista": "izq",    "r": [0.6737, 0.9322, 0.25, 0.6944]},
        {"slug": "lateral_der",     "vista": "der",    "r": [0.6737, 0.9322, 0.25, 0.6944]},
    ],
    "model3": [
        {"slug": "retrovisor_izq",  "vista": "izq",    "r": [0.30, 0.36, 0.60, 0.67]},
        {"slug": "retrovisor_der",  "vista": "der",    "r": [0.30, 0.36, 0.60, 0.67]},
        {"slug": "pilar_izq",       "vista": "izq",    "r": [0.30, 0.74, 0.60, 0.84]},
        {"slug": "pilar_der",       "vista": "der",    "r": [0.30, 0.74, 0.60, 0.84]},
        {"slug": "aleta_del_der",   "vista": "der",    "r": [0.10, 0.29, 0.28, 0.60]},
        {"slug": "puerta_del_izq",  "vista": "izq",    "r": [0.29, 0.48, 0.16, 0.60]},
        {"slug": "puerta_del_der",  "vista": "der",    "r": [0.29, 0.48, 0.16, 0.60]},
        {"slug": "puerta_tras_izq", "vista": "izq",    "r": [0.48, 0.66, 0.16, 0.60]},
        {"slug": "puerta_tras_der", "vista": "der",    "r": [0.48, 0.66, 0.16, 0.60]},
        {"slug": "capo",            "vista": "arriba", "r": [0.13, 0.37, 0.08, 0.92]},
        {"slug": "porton",          "vista": "cola",   "r": [0.06, 0.94, 0.36, 0.72]},
        {"slug": "paragolpes_tras", "vista": "cola",   "r": [0.00, 1.00, 0.02, 0.38]},
        {"slug": "morro",           "vista": "frente", "r": [0.00, 1.00, 0.02, 0.50]},
        {"slug": "lateral_izq",     "vista": "izq",    "r": [0.10, 0.92, 0.02, 0.62]},
        {"slug": "lateral_der",     "vista": "der",    "r": [0.10, 0.92, 0.02, 0.62]},
    ],
    # EL 2024 NO ES EL MISMO DESPIECE, y por eso no vale copiar la lista de arriba
    # y ya. Separa las aletas del morro —en el Model 3 anterior salen unidas— y
    # mete una moldura bajo el porton: 17 piezas contra 15. La chapa si es la misma
    # que la del Performance; lo que cambia es como se corta el vinilo.
    "model3_2024_sp": [
        {"slug": "retrovisor_izq",  "vista": "izq",    "r": [0.30, 0.36, 0.60, 0.67]},
        {"slug": "retrovisor_der",  "vista": "der",    "r": [0.30, 0.36, 0.60, 0.67]},
        {"slug": "pilar_izq",       "vista": "izq",    "r": [0.30, 0.74, 0.60, 0.84]},
        {"slug": "pilar_der",       "vista": "der",    "r": [0.30, 0.74, 0.60, 0.84]},
        {"slug": "aleta_del_izq",   "vista": "izq",    "r": [0.10, 0.29, 0.28, 0.60]},
        {"slug": "aleta_del_der",   "vista": "der",    "r": [0.10, 0.29, 0.28, 0.60]},
        {"slug": "puerta_del_izq",  "vista": "izq",    "r": [0.29, 0.48, 0.16, 0.60]},
        {"slug": "puerta_del_der",  "vista": "der",    "r": [0.29, 0.48, 0.16, 0.60]},
        {"slug": "puerta_tras_izq", "vista": "izq",    "r": [0.48, 0.66, 0.16, 0.60]},
        {"slug": "puerta_tras_der", "vista": "der",    "r": [0.48, 0.66, 0.16, 0.60]},
        {"slug": "capo",            "vista": "arriba", "r": [0.13, 0.37, 0.08, 0.92]},
        {"slug": "porton",          "vista": "cola",   "r": [0.06, 0.94, 0.40, 0.74]},
        {"slug": "moldura_tras",    "vista": "cola",   "r": [0.06, 0.94, 0.34, 0.42]},
        {"slug": "paragolpes_tras", "vista": "cola",   "r": [0.00, 1.00, 0.02, 0.36]},
        {"slug": "morro",           "vista": "frente", "r": [0.00, 1.00, 0.02, 0.50]},
        {"slug": "lateral_izq",     "vista": "izq",    "r": [0.10, 0.92, 0.02, 0.62]},
        {"slug": "lateral_der",     "vista": "der",    "r": [0.10, 0.92, 0.02, 0.62]},
    ],
    # el Performance funde las dos puertas de cada lado en una sola pieza
    "model3_2024_perf": [
        {"slug": "retrovisor_izq",  "vista": "izq",    "r": [0.30, 0.36, 0.60, 0.67]},
        {"slug": "retrovisor_der",  "vista": "der",    "r": [0.30, 0.36, 0.60, 0.67]},
        {"slug": "pilar_izq",       "vista": "izq",    "r": [0.30, 0.74, 0.60, 0.84]},
        {"slug": "pilar_der",       "vista": "der",    "r": [0.30, 0.74, 0.60, 0.84]},
        {"slug": "aleta_del_izq",   "vista": "izq",    "r": [0.10, 0.29, 0.28, 0.60]},
        {"slug": "aleta_del_der",   "vista": "der",    "r": [0.10, 0.29, 0.28, 0.60]},
        {"slug": "puertas_izq",     "vista": "izq",    "r": [0.29, 0.66, 0.16, 0.60]},
        {"slug": "puertas_der",     "vista": "der",    "r": [0.29, 0.66, 0.16, 0.60]},
        {"slug": "capo",            "vista": "arriba", "r": [0.13, 0.37, 0.08, 0.92]},
        {"slug": "porton",          "vista": "cola",   "r": [0.06, 0.94, 0.40, 0.74]},
        {"slug": "moldura_tras",    "vista": "cola",   "r": [0.06, 0.94, 0.34, 0.42]},
        {"slug": "paragolpes_tras", "vista": "cola",   "r": [0.00, 1.00, 0.02, 0.36]},
        {"slug": "morro",           "vista": "frente", "r": [0.00, 1.00, 0.02, 0.50]},
        {"slug": "lateral_izq",     "vista": "izq",    "r": [0.10, 0.92, 0.02, 0.62]},
        {"slug": "lateral_der",     "vista": "der",    "r": [0.10, 0.92, 0.02, 0.62]},
    ],
}


def ruta(modelo: str) -> str:
    if not modelo or os.path.basename(modelo) != modelo or modelo.startswith("."):
        # el nombre llega de una peticion: con barras escribiria fuera de la carpeta
        raise ValueError("modelo no valido: %r" % modelo)
    return os.path.join(CARPETA, "piezas_%s.json" % modelo)


def _completa(ps: list) -> list:
    """Los campos que se anadieron despues, con su valor neutro.

    Un fichero guardado antes de que existiera el giro NO es un fichero malo: es
    uno viejo. Si el visor lo lee y le falta la clave, el deslizador saldria en
    `undefined` y el shader recibiria NaN — asi que se rellena aqui, en el unico
    sitio por el que pasan todos.
    """
    for k, p in enumerate(ps):
        p.setdefault("giro", 0.0)
        # QUIEN TAPA A QUIEN. Un trozo de chapa puede ser de dos piezas a la vez
        # —las intersecciones existen y pelearse con ellas es peor que aceptarlas—,
        # asi que hace falta decir cual se ve encima. Numero mas alto, mas arriba.
        # Por defecto manda el orden de la lista, que ya pone las pequenas primero.
        p.setdefault("orden", len(ps) - 1 - k)
    return ps


def lee(modelo: str = "model3") -> dict:
    """{"piezas": [...], "pintado": "<base64>", "vertices": n, "formato": 1|2}.

    `pintado` va por VERTICE de la malla ligera, en base64. Hay dos formatos y los
    dos se leen:

      * **1** (el viejo): un byte con el indice de su pieza, 255 = sin marcar. Un
        vertice era de UNA pieza.
      * **2** (el de ahora): cuatro bytes con una MASCARA DE BITS, el bit i por la
        pieza i. Un vertice puede ser de varias, que es lo que pasa de verdad en
        las intersecciones.

    Va aparte de las piezas porque no es del diseno ni del rectangulo: es que trozo
    de chapa es cada pieza, y eso solo tiene sentido contra ESA malla — de ahi que
    se guarde tambien `vertices`, para poder decir «esto es de otra malla» en vez
    de pintar cualquier cosa.
    """
    r = ruta(modelo)
    if os.path.exists(r):
        try:
            with open(r, encoding="utf-8") as f:
                d = json.load(f)
            if d.get("piezas"):
                return {"piezas": _completa(d["piezas"]),
                        "pintado": d.get("pintado") or "",
                        "vertices": int(d.get("vertices") or 0),
                        "formato": int(d.get("formato") or 1)}
        except Exception as e:
            print("piezas3d: %s ilegible (%s), tiro del defecto" % (r, e))
    return {"piezas": _completa([dict(p) for p in POR_DEFECTO.get(modelo, [])]),
            "pintado": "", "vertices": 0, "formato": 2}


def guarda(modelo: str, piezas: list, pintado: str = "", vertices: int = 0,
           formato: int = 2) -> str:
    os.makedirs(CARPETA, exist_ok=True)
    r = ruta(modelo)
    # con python y no con Set-Content: el BOM revienta el JSON.parse del navegador
    with open(r, "w", encoding="utf-8") as f:
        json.dump({"modelo": modelo, "piezas": _completa(piezas),
                   "pintado": pintado or "", "vertices": int(vertices or 0),
                   "formato": int(formato or 2)}, f,
                  ensure_ascii=False, indent=1)
    return r
