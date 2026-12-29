# -*- coding: utf-8 -*-
"""acabado.py — EL MAPA DE MATERIAL POR PIXEL.

Brillante, satinado, mate, metalizado, perlado, cromo, fibra de carbono y purpurina,
mas el reflejo en el visor 3D. **No son ocho trabajos: son uno.** Es lo que hacen los
simuladores de carreras con su «spec map» — un SEGUNDO PNG donde cada pixel dice de
que esta hecho ese trozo de chapa:

    R = METALICO     0 = pintura,           255 = metal sin pintar (bare)
    G = RUGOSIDAD    0 = espejo,            255 = mate total
    B = EFECTO       0 = nada, medio = perla, alto = purpurina

Con eso, «cromo» no es codigo nuevo: es (255, 10, 0). Y anadir un acabado manana
es una linea de la tabla, no otra rama en el motor.

POR QUE NO TOCA `motor.py`. El mapa se compone con el MISMO `motor.compone` de
siempre, pasandole una receta PARALELA donde cada color se ha cambiado por el
color-material de su acabado. Asi el mapa sale con la geometria exacta del wrap
—las mismas piezas, las mismas capas, los mismos recortes y transparencias— sin
un segundo camino de composicion que mantener. Un segundo camino se habria
desincronizado a la primera pieza nueva.

Y NO GASTA TARJETA. Las zonas generadas se aplanan a su color-material, asi que
`capa()` no llega a llamarse; las capas con prompt solo entran si YA estan en el
cache. Pedir el mapa de material no puede disparar una generacion por sorpresa,
igual que no la dispara la vista previa.
"""
from __future__ import annotations

import json
import os

from PIL import Image

import motor

# (metalico, rugosidad, efecto), los tres de 0 a 1.
#
# Los numeros no son inventados: son los que usan los PBR de siempre. Una laca de
# coche esta sobre 0,08-0,15 de rugosidad; un mate de vinilo, sobre 0,85; el cromo
# es metal puro casi sin rugosidad. El metalizado NO es metal sin pintar —es laca con
# escamas dentro— y por eso va a 0,65 y no a 1: a 1 sale un espejo, que es el
# error clasico de quien confunde «metallic» con «metalizado».
ACABADOS = {
    "brillante": (0.00, 0.10, 0.00),
    "satinado":  (0.00, 0.38, 0.00),
    "mate":      (0.00, 0.88, 0.00),
    "metalizado": (0.65, 0.25, 0.00),
    "perlado":   (0.35, 0.16, 0.70),
    "cromo":     (1.00, 0.04, 0.00),
    "cepillado": (1.00, 0.38, 0.00),
    "carbono":   (0.22, 0.32, 0.35),
    "purpurina": (0.55, 0.20, 1.00),
}
# el de siempre. Un wrap guardado no lleva `acabado` en ninguna parte y tiene que
# salir como una laca normal, que es lo que se ha estado viendo hasta hoy.
POR_DEFECTO = "brillante"

# COMO LO LLAMAN ALGUNAS RECETAS. La lista dice «Cromado» y «Metal cepillado», y quien
# escribe una receta a mano pone eso. Sin esta tabla salian en brillante sin decir nada.
ALIAS = {"cromado": "cromo", "metal_cepillado": "cepillado"}

# EL SUFIJO DEL MAPA, EN UN SOLO SITIO. Lo escribe `guarda_junto` y lo tiene que
# SALTAR quien liste la carpeta de wraps: el mapa es un fichero de apoyo, no un
# diseno. Escrito dos veces, el dia que cambie uno de los dos se queda viejo.
SUFIJO_MAPA = ".material.png"

NOMBRES = [
    ("brillante", "Brillante (laca de serie)"),
    ("satinado",  "Satinado"),
    ("mate",      "Mate"),
    ("metalizado", "Metalizado"),
    ("perlado",   "Perlado / camaleon"),
    ("cromo",     "Cromado"),
    ("cepillado", "Metal cepillado"),
    ("carbono",   "Fibra de carbono"),
    ("purpurina", "Purpurina (metal flake)"),
]


def _hx(v):
    return "%02x" % max(0, min(255, int(round(v * 255))))


def id_de(spec):
    """El acabado que pide ese spec, con el nombre de la tabla. '' si no lo dice."""
    a = (spec or {}).get("acabado") or ""
    a = ALIAS.get(a, a)
    return a if a in ACABADOS else ""


def hex_de(spec):
    """El color-material de un spec: '#rrggbb' con metalico, rugosidad y efecto.

    `fuerza` (0..1) sube o baja el METALICO sin cambiar de acabado, como el
    deslizador de intensidad de los editores de librea. Al maximo se ve falso: a 1
    el metalizado deja de parecer pintura y parece cromo.
    """
    a = id_de(spec) or POR_DEFECTO
    m, r, e = ACABADOS[a]
    f = (spec or {}).get("fuerza_acabado")
    if f is not None and a in ("metalizado", "perlado", "purpurina"):
        m = max(0.0, min(1.0, float(f)))
    return "#" + _hx(m) + _hx(r) + _hx(e)


def _plano(spec, fondo=None):
    """Cualquier spec de zona, convertido en un color liso: SU material.

    `heredar` se conserva tal cual — una pieza que hereda el fondo tambien hereda
    su acabado, y aplanarla a un color habria roto justo eso.

    Y LA QUE LLEVA SU COLOR Y NO DICE ACABADO COGE EL DEL FONDO («el del fondo del
    coche»). Si saliera en brillante, «acabado de todo el coche: mate» dejaria
    brillantes las piezas pintadas, y no se veria en el wrap: solo en el reflejo.
    """
    if not spec or spec.get("tipo") == "heredar":
        return {"tipo": "heredar"}
    if not id_de(spec):
        spec = dict(spec, acabado=(fondo or {}).get("acabado"),
                    fuerza_acabado=(fondo or {}).get("fuerza_acabado"))
    nuevo = {"tipo": "color", "color": hex_de(spec)}
    # la ALTURA se conserva: si un panel esta en la capa 3 tapando una pegatina,
    # su material tambien tiene que taparla, o el color y el material contarian
    # dos historias distintas del mismo pixel
    if spec.get("capa"):
        nuevo["capa"] = spec["capa"]
    return nuevo


def _generada(p):
    """True si esa capa necesitaria la tarjeta y NO esta ya en el cache."""
    if p.get("clase") in motor.formas.SIN_TARJETA:
        return False
    if not (p.get("prompt") or "").strip():
        return True                      # no dibuja nada de todas formas
    r = os.path.join(motor.CACHE, motor.clave(dict(p, tipo="pegatina")) + ".png")
    return not os.path.exists(r)


def _capa_plana(p):
    """La capa, con su forma intacta y repintada del color de su material.

    Se hace con `tinte` y DOS PARADAS IGUALES, el mismo mecanismo del degradado:
    repinta cualquier clase de capa —texto, forma, dorsal, imagen o dibujo—
    conservando su alfa. Repintar cada clase por su lado habria sido cinco caminos
    y cuatro de ellos sin probar.

    Y la FUSION se quita. Un «multiplicar» en el mapa de material no significa
    nada: multiplicar dos rugosidades no da una rugosidad, da un numero sin
    sentido que el visor se creeria.
    """
    q = json.loads(json.dumps(p))
    h = hex_de(p)
    q["tinte"] = {"angulo": 0, "paradas": [[0, h], [1, h]]}
    q.pop("fusion", None)
    return q


def compone_material(receta, avisa=None):
    """El mapa de material del wrap, con la geometria EXACTA del color."""
    rec = json.loads(json.dumps(receta or {}))
    rec["fondo"] = {"tipo": "color", "color": hex_de(receta.get("fondo"))}
    rec["zonas"] = {k: _plano(v, receta.get("fondo"))
                    for k, v in (rec.get("zonas") or {}).items()}
    # LA CAPA QUE NO DICE ACABADO NO ENTRA, y asi se queda el del panel que tiene debajo.
    # Es lo que pasa con el vinilo: se imprime todo junto y se lamina entero. Si entrara
    # en brillante, un coche mate llevaria los dibujos con brillo.
    rec["pegatinas"] = [_capa_plana(p) for p in (rec.get("pegatinas") or [])
                        if id_de(p) and not _generada(p)]
    return motor.compone(rec, avisa)


def cuales(receta):
    """Los acabados que lleva el wrap, sin contar el de siempre, en el orden de la lista."""
    r = receta or {}
    hay = {id_de(s) for s in [r.get("fondo")] + list((r.get("zonas") or {}).values())
           + list(r.get("pegatinas") or [])}
    return [k for k, _n in NOMBRES if k in hay and k != POR_DEFECTO]


def usa_acabados(receta):
    """Si el wrap tiene ALGUN acabado que no sea el de siempre.

    Sirve para no guardar un mapa de material que es un color liso: un fichero de
    mas que no aporta nada es un fichero que alguien tendra que preguntar para que
    esta.
    """
    return bool(cuales(receta))


def guarda_junto(ruta_png, receta, avisa=None):
    """Deja el mapa al lado del wrap, como `<nombre>.material.png`.

    AL LADO y no dentro: el PNG del wrap va al USB y lo abre el Paint Shop, que no
    sabe nada de materiales. Un segundo canal metido dentro lo habria roto o se
    habria perdido al reconvertirlo. El visor 3D lo busca por el nombre.
    """
    if not usa_acabados(receta):
        return None
    dest = os.path.splitext(ruta_png)[0] + SUFIJO_MAPA
    compone_material(receta, avisa).save(dest)
    return dest
