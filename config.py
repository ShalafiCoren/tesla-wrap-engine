# -*- coding: utf-8 -*-
"""config.py — donde esta cada cosa. Todo sale de variables de entorno con un valor por defecto.

Sin ninguna variable, todo vive dentro de esta carpeta y no se genera nada con IA:
el motor compone con colores, degradados, formas, texto, motivos e imagenes propias.

    WRAP_PLANTILLAS   carpeta de las plantillas (silueta del coche)      ./plantillas
    WRAP_ZONAS        mapas de paneles (mapa_<modelo>.png + zonas_*.json) ./zonas
    WRAP_HOJAS        tablas para cruzar juntas (<modelo>.npz)            ./hojas
    WRAP_MALLA        mallas del visor 3D y piezas guardadas              ./malla
    WRAP_CACHE        dibujos generados con IA, por su clave              ./capas
    WRAP_REFS         imagenes propias, bocetos y mascaras, por su hash   ./refs
    WRAP_FUENTES      tipografias extra (.ttf/.otf); el nombre del fichero es su nombre
                                                                          ./fuentes
    WRAP_COMFY_URL    ComfyUI para los dibujos con IA                     http://127.0.0.1:8188
    WRAP_COMFY_DIR    carpeta de ComfyUI portable, para arrancarlo solo   (vacio: no se arranca)
    WRAP_CKPT         checkpoint SDXL que pide el grafo                   sd_xl_base_1.0.safetensors
    WRAP_LLM_URL      servidor compatible con la API de OpenAI, para traducir al ingles
                      los prompts escritos en espanol                     (vacio: no se traduce)
    WRAP_LLM_MODEL    nombre de modelo que se manda a ese servidor        local-model

Una ruta relativa en una variable se cuenta desde el directorio de trabajo. Las de por
defecto se cuentan desde esta carpeta.

    python config.py        lo que ha resuelto, y si cada carpeta existe
"""
from __future__ import annotations

import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))


def _ruta(var: str, defecto: str) -> str:
    v = (os.environ.get(var) or "").strip()
    if v:
        return os.path.abspath(os.path.expanduser(v))
    return os.path.join(AQUI, defecto)


def _texto(var: str, defecto: str) -> str:
    v = os.environ.get(var)
    return defecto if v is None else v.strip()


PLANTILLAS = _ruta("WRAP_PLANTILLAS", "plantillas")
ZONAS = _ruta("WRAP_ZONAS", "zonas")
HOJAS = _ruta("WRAP_HOJAS", "hojas")
MALLA = _ruta("WRAP_MALLA", "malla")
CACHE = _ruta("WRAP_CACHE", "capas")
REFS = _ruta("WRAP_REFS", "refs")
FUENTES = _ruta("WRAP_FUENTES", "fuentes")

COMFY_URL = _texto("WRAP_COMFY_URL", "http://127.0.0.1:8188").rstrip("/")
_dir = _texto("WRAP_COMFY_DIR", "")
COMFY_DIR = os.path.abspath(os.path.expanduser(_dir)) if _dir else ""
CKPT = _texto("WRAP_CKPT", "sd_xl_base_1.0.safetensors")
LLM_URL = _texto("WRAP_LLM_URL", "").rstrip("/")
LLM_MODEL = _texto("WRAP_LLM_MODEL", "local-model")

CARPETAS = {"WRAP_PLANTILLAS": PLANTILLAS, "WRAP_ZONAS": ZONAS, "WRAP_HOJAS": HOJAS,
            "WRAP_MALLA": MALLA, "WRAP_CACHE": CACHE, "WRAP_REFS": REFS,
            "WRAP_FUENTES": FUENTES}


def main():
    for k, v in CARPETAS.items():
        print("  %-16s %s  (%s)" % (k, v, "existe" if os.path.isdir(v) else "no existe"))
    print("  %-16s %s" % ("WRAP_COMFY_URL", COMFY_URL))
    print("  %-16s %s" % ("WRAP_COMFY_DIR", COMFY_DIR or '"" (no se arranca)'))
    print("  %-16s %s" % ("WRAP_CKPT", CKPT))
    print("  %-16s %s" % ("WRAP_LLM_URL", LLM_URL or '"" (no se traduce)'))
    print("  %-16s %s" % ("WRAP_LLM_MODEL", LLM_MODEL))
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main())
