# -*- coding: utf-8 -*-
"""componer.py — de una receta al PNG que se copia al USB.

    python componer.py recetas/ejemplo.json                 salidas/ejemplo.png
    python componer.py recetas/ejemplo.json mi_wrap.png     a ese fichero
    python componer.py viejo.png nuevo.png                  rehace un PNG hecho aqui (la
                                                            receta viaja dentro del PNG)
    python componer.py receta.json --material               y el mapa de material al lado

El PNG es de 1024 x 1024, RGBA, transparente fuera de la silueta del coche, y lleva la
receta dentro (chunk `wrap_receta`). Al terminar dice si pasa los limites de Tesla.

Con dibujos generados (`tipo` dibujo o patron, o pegatinas con `prompt`) hace falta
ComfyUI: ver config.py. Sin ComfyUI esas capas dan un error que dice que falta.
"""
from __future__ import annotations

import io
import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
import acabado                                 # noqa: E402
import motor                                   # noqa: E402

# LOS LIMITES DE TESLA: el nombre del fichero, 30 caracteres como mucho (sin el .png), y
# el fichero, 1 MB como mucho (1.048.576 bytes). Solo se avisa; no se cambia nada.
TESLA_NOMBRE = 30
TESLA_BYTES = 1024 * 1024


def avisos_tesla(ruta):
    """Los limites de Tesla que no pasa este fichero, en frases."""
    nom = os.path.splitext(os.path.basename(ruta))[0]
    peso = os.path.getsize(ruta)
    av = []
    if len(nom) > TESLA_NOMBRE:
        av.append("El nombre tiene %d caracteres y Tesla admite %d."
                  % (len(nom), TESLA_NOMBRE))
    if peso > TESLA_BYTES:
        av.append("El fichero pesa %.2f MB y Tesla admite 1 MB." % (peso / 1048576.0))
    return av


def lee(ruta):
    """La receta de un .json, o la que lleva dentro un PNG hecho con este motor."""
    if ruta.lower().endswith(".png"):
        r = motor.lee_receta(ruta)
        if r is None:
            raise SystemExit("%s no lleva receta dentro: no lo ha hecho este motor" % ruta)
        return r
    with io.open(ruta, encoding="utf-8-sig") as f:
        return json.load(f)


def main(argv):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    args = [a for a in argv if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 2
    receta = lee(args[0])
    if len(args) > 1:
        salida = args[1]
    else:
        salida = os.path.join(AQUI, "salidas",
                              os.path.splitext(os.path.basename(args[0]))[0] + ".png")
    os.makedirs(os.path.dirname(os.path.abspath(salida)), exist_ok=True)
    try:
        im = motor.compone(receta, avisa=lambda s: print("  generando:",
                                                         (s or {}).get("prompt", s)))
        motor.guarda(im, receta, salida)
        print("%s  %dx%d %s  %d bytes" % (salida, im.width, im.height, im.mode,
                                          os.path.getsize(salida)))
        if "--material" in argv:
            m = acabado.guarda_junto(salida, receta)
            print(m if m else "sin acabados: no hace falta mapa de material")
    finally:
        # si el motor arranco ComfyUI para esta receta, se para aqui (por su PID); uno
        # que ya estaba en marcha no se toca
        motor.apaga_comfy()
    for a in avisos_tesla(salida):
        print("AVISO:", a)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
