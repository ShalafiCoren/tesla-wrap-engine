# -*- coding: utf-8 -*-
"""referencia.py — usar una FOTO o una imagen propia como punto de partida del wrap.

Resolver motivos de uno en uno no acaba nunca, y una foto de otro coche con un diseno
que guste es una forma rapida de decir lo que se quiere. Pero conviene separar DOS
cosas que suenan a lo mismo y no lo son:

  **ESTILO** — colores, trazo, acabado. Eso se transfiere: IPAdapter mete la foto
  en el condicionamiento del modelo y lo que salga se parecera a ella.

  **COLOCACION** — que los dientes vayan al paragolpes y no al techo. Eso es
  semantico: hay que ENTENDER la foto. IPAdapter no lo hace; copia el aire, no la
  intencion. Para eso hace falta un modelo de vision o que la lea alguien y escriba
  la receta.

Lo que hay aqui:

  - `recorta`   — quitar el fondo de la foto con RMBG. Imprescindible: la paleta
                  de una foto de un coche en la calle es la paleta de la CALLE.
                  Medido sobre la foto de un coche: sin recortar, los seis colores
                  dominantes eran asfalto, gente y cielo.
  - `paleta`    — los colores del diseno, ya sin fondo y sin reflejos.
  - `guarda`    — deja la imagen en `refs/` (o `WRAP_REFS`) para que la receta pueda
                  nombrarla por su hash. Es tambien la puerta de las imagenes propias
                  (capa `imagen`), de los bocetos y de las mascaras de retoque.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import sys
import uuid
import urllib.request

import numpy as np
from PIL import Image

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
import config                              # noqa: E402

REFS = config.REFS


def guarda(datos: bytes, nombre_sugerido="ref") -> str:
    """Deja la imagen en refs/ con un nombre por su CONTENIDO.

    Por el hash y no por el nombre del fichero: dos veces la misma foto es la misma
    referencia, y asi el cache de generacion no la ve como nueva. Y ademas nadie
    puede escribir fuera de refs/ colando un nombre con barras.
    """
    os.makedirs(REFS, exist_ok=True)
    h = hashlib.sha1(datos).hexdigest()[:16]
    ruta = os.path.join(REFS, h + ".png")
    if not os.path.exists(ruta):
        Image.open(io.BytesIO(datos)).convert("RGBA").save(ruta)
    return h


def ruta_de(clave) -> str | None:
    if not clave:
        return None
    r = os.path.join(REFS, os.path.basename(str(clave)) + ".png")
    return r if os.path.exists(r) else None


def recorta(clave, comfy, lanza) -> str:
    """Quita el fondo con RMBG y guarda el recorte. Devuelve la clave del recorte.

    Se apoya en ComfyUI porque RMBG (nodo de ComfyUI) hace un trabajo muy bueno con
    coches: en la prueba dejo el coche entero, con las ruedas y el aleron, y sin un
    pixel de la gente que habia detras.
    """
    r = ruta_de(clave)
    if not r:
        raise RuntimeError("no encuentro la referencia %s" % clave)
    im = Image.open(r).convert("RGB")
    nom = sube(im, comfy, clave)
    wf = {"L": {"class_type": "LoadImage", "inputs": {"image": nom}},
          "R": {"class_type": "RMBG",
                "inputs": {"image": ["L", 0], "model": "RMBG-2.0",
                           "background": "Alpha", "sensitivity": 1.0,
                           "process_res": 1024, "mask_blur": 0, "mask_offset": 0,
                           "invert_output": False, "refine_foreground": True}},
          "S": {"class_type": "SaveImage",
                "inputs": {"images": ["R", 0], "filename_prefix": "wrapz/rec"}}}
    return guarda(lanza(wf))


def sube(im, comfy, clave=None):
    """Sube una imagen a ComfyUI para que LoadImage pueda leerla.

    El nombre sale de la CLAVE de la referencia y va con `overwrite`: la misma
    foto acaba siempre en el mismo fichero. Con el nombre al azar de antes, cada
    generacion con referencia dejaba una copia nueva en el `input/` de ComfyUI —
    basura acumulandose en una carpeta que no es de este programa.
    """
    b = io.BytesIO()
    im.save(b, "PNG")
    nom = "wrapref_%s.png" % (os.path.basename(str(clave))[:32] if clave
                              else uuid.uuid4().hex[:8])
    lim = "----w" + uuid.uuid4().hex[:12]
    cuerpo = (("--%s\r\nContent-Disposition: form-data; name=\"image\"; "
               "filename=\"%s\"\r\nContent-Type: image/png\r\n\r\n" % (lim, nom)).encode()
              + b.getvalue()
              + ("\r\n--%s\r\nContent-Disposition: form-data; name=\"overwrite\""
                 "\r\n\r\ntrue\r\n" % lim).encode()
              + ("--%s--\r\n" % lim).encode())
    req = urllib.request.Request(comfy + "/upload/image", cuerpo,
                                 {"Content-Type": "multipart/form-data; boundary=%s" % lim})
    return json.load(urllib.request.urlopen(req, timeout=120))["name"]


def paleta(clave, n=6):
    """Los colores del diseno. Devuelve [(hex, porcentaje), ...] de mas a menos.

    DOS FILTROS QUE HACEN LA DIFERENCIA, y salen de mirar el resultado en vez del
    numero: en una foto de coche, lo que mas superficie ocupa no es la pintura sino
    los REFLEJOS del cielo en la chapa y las SOMBRAS de los bajos. Sin quitarlos, un
    coche verde militar devolvia seis grises azulados.
    """
    r = ruta_de(clave)
    if not r:
        return []
    im = Image.open(r).convert("RGBA")
    a = np.array(im)
    dentro = a[:, :, 3] > 200 if a.shape[2] == 4 else np.ones(a.shape[:2], bool)
    px = a[:, :, :3][dentro].astype(np.float32)
    if len(px) < 50:
        return []
    v = px.max(1)
    s = (px.max(1) - px.min(1)) / np.maximum(1.0, px.max(1))
    # fuera los reflejos casi blancos y las sombras casi negras, salvo que sean
    # colores de verdad (blanco y negro pintados son saturacion baja PERO area
    # grande y uniforme, asi que se conservan los que no son extremos)
    vale = (v > 28) & (v < 246)
    if vale.sum() > 200:
        px, s = px[vale], s[vale]
    rng = np.random.default_rng(0)
    if len(px) > 40000:
        i = rng.choice(len(px), 40000, replace=False)
        px = px[i]
    c = px[rng.choice(len(px), min(n, len(px)), replace=False)]
    for _ in range(30):
        q = ((px[:, None, :] - c[None, :, :]) ** 2).sum(2).argmin(1)
        for k in range(len(c)):
            if (q == k).any():
                c[k] = px[q == k].mean(0)
    cu = np.bincount(q, minlength=len(c))
    sal = []
    for k in np.argsort(-cu):
        rr, gg, bb = c[k].astype(int)
        sal.append(("#%02x%02x%02x" % (rr, gg, bb), round(100.0 * cu[k] / len(px), 1)))
    return sal


def miniatura(clave, lado=320):
    """PNG pequeño para enseñarla sin mover megas por el socket."""
    r = ruta_de(clave)
    if not r:
        return None
    im = Image.open(r).convert("RGBA")
    im.thumbnail((lado, lado), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()
