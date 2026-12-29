# -*- coding: utf-8 -*-
"""prueba_visor.py — el servidor del visor 3D, como lo usa la pagina, sin navegador.

    python -I prueba_visor.py

Arranca `visor.py` en un puerto libre, con la malla y las imagenes en una carpeta
temporal, le pide todo lo que pide `visor3d.html` y lo cierra por su PID. Comprueba
tambien que no arranca en un puerto ocupado. No dibuja nada en pantalla: lo que se
comprueba es lo que la pagina recibe.
"""
from __future__ import annotations

import base64
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)

TMP = tempfile.mkdtemp(prefix="prueba-visor-")
ENTORNO = dict(os.environ, WRAP_MALLA=os.path.join(TMP, "malla"),
               WRAP_REFS=os.path.join(TMP, "refs"), WRAP_CACHE=os.path.join(TMP, "capas"),
               WRAP_COMFY_DIR="", WRAP_LLM_URL="", PYTHONIOENCODING="utf-8")
os.environ.update({k: ENTORNO[k] for k in ("WRAP_MALLA", "WRAP_REFS", "WRAP_CACHE")})

import numpy as np                             # noqa: E402
from PIL import Image                          # noqa: E402

import motor                                   # noqa: E402

RECETA = os.path.join(AQUI, "recetas", "ejemplo.json")
SIN_VENTANA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
RES = []


def anota(nombre, ok, det=""):
    RES.append((nombre, ok))
    print("  %-24s %s  %s" % (nombre, "BIEN" if ok else "MAL ", det), flush=True)


def pide(url, cuerpo=None, seg=60):
    """(codigo, cabeceras, bytes)."""
    datos = None if cuerpo is None else json.dumps(cuerpo).encode("utf-8")
    req = urllib.request.Request(url, datos, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=seg) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def cierra(p):
    """Cierra el proceso y lo que haya lanzado, por su PID."""
    if p.poll() is None:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"],
                           capture_output=True, creationflags=SIN_VENTANA)
        else:
            p.terminate()
        try:
            p.wait(15)
        except subprocess.TimeoutExpired:
            p.kill()


def lanza(*args):
    return subprocess.Popen([sys.executable, "-I", os.path.join(AQUI, "visor.py")] + list(args),
                            cwd=AQUI, env=ENTORNO, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, creationflags=SIN_VENTANA)


def espera_url(p, seg=60):
    t0 = time.time()
    while time.time() - t0 < seg:
        linea = p.stdout.readline().decode("utf-8", "replace")
        if "http://127.0.0.1:" in linea:
            return linea.split("visor en ", 1)[1].split()[0]
        if not linea and p.poll() is not None:
            return None
    return None


def png(b):
    return Image.open(io.BytesIO(b))


def pruebas(base):
    receta = json.load(io.open(RECETA, encoding="utf-8"))

    c, h, b = pide(base)
    html = b.decode("utf-8", "replace")
    anota("pagina", c == 200 and "RECETA_SERVIDOR" in html and "<canvas" in html,
          "%d, %d bytes, receta inyectada %s" % (c, len(b), "RECETA_SERVIDOR" in html))

    c, h, b = pide(base + "api/malla3d/meta?modelo=demo")
    meta = json.loads(b)
    anota("malla_meta", c == 200 and meta.get("flotantes_por_vertice") == 7,
          "%d vertices, %d triangulos" % (meta.get("vertices", 0), meta.get("triangulos", 0)))

    c, h, b = pide(base + "api/malla3d?modelo=demo")
    esperado = meta["bytes_vertices"] + meta["bytes_indices"]
    v = np.frombuffer(b, np.float32, meta["vertices"] * 7).reshape(-1, 7)
    i = np.frombuffer(b, np.uint32, meta["triangulos"] * 3, meta["bytes_vertices"])
    bien = c == 200 and len(b) == esperado and int(i.max()) == meta["vertices"] - 1 \
        and np.allclose(v[:, :3].min(0), meta["min"], atol=1e-4)
    anota("malla", bien, "%d bytes de %d, indice maximo %d" % (len(b), esperado, int(i.max())))

    c, h, b = pide(base + "api/piezas3d?modelo=demo")
    d = json.loads(b)
    anota("piezas3d", c == 200 and len(d["piezas"]) == 13 and len(d["fichas"]) == 13,
          "%d piezas, %d fichas" % (len(d["piezas"]), len(d["fichas"])))

    c, h, b = pide(base + "api/idmap?modelo=demo")
    lab, _f = motor.zonas_de("demo")
    ids = np.array(png(b))[:, :, 0]
    anota("idmap", c == 200 and np.array_equal(ids, lab), "ids iguales al mapa: %s"
          % np.array_equal(ids, lab))

    c, h, b = pide(base + "api/mapa?modelo=demo")
    anota("mapa", c == 200 and png(b).size == (1024, 1024), "%d, %s" % (c, png(b).size))

    c, h, b = pide(base + "api/previo", {"receta": receta})
    igual = np.array_equal(np.array(png(b)), np.array(motor.compone(receta)))
    anota("previo", c == 200 and igual, "el PNG es el que compone el motor: %s" % igual)

    c, h, b = pide(base + "api/material", {"receta": receta})
    anota("material", c == 200 and png(b).size == (1024, 1024),
          "%d, acabados: %r" % (c, h.get("X-Acabados")))

    im = Image.new("RGBA", (32, 32), (255, 0, 128, 255))
    bb = io.BytesIO()
    im.save(bb, "PNG")
    c, h, b = pide(base + "api/sube", {"datos": "data:image/png;base64,"
                                       + base64.b64encode(bb.getvalue()).decode()})
    d = json.loads(b)
    guardada = os.path.exists(os.path.join(TMP, "refs", "%s.png" % d.get("k", "")))
    anota("sube", c == 200 and d.get("ok") and guardada,
          "clave %s, guardada en la carpeta temporal %s" % (d.get("k"), guardada))

    c, h, b = pide(base + "api/piezas3d", {"modelo": "demo", "piezas": [{"slug": "capo",
                                           "vista": "arriba", "r": [0, 0.2, 0.1, 0.9]}]})
    escrito = os.path.exists(os.path.join(TMP, "malla", "piezas_demo.json"))
    anota("guarda_piezas", c == 200 and escrito, "escrito en la carpeta temporal: %s" % escrito)

    c, h, b = pide(base + "api/malla3d/meta?modelo=..%2Fx")
    anota("modelo_raro", c == 400, "%d %s" % (c, json.loads(b).get("error", "")[:50]))

    c, h, b = pide(base + "api/malla3d/meta?modelo=model3")
    anota("sin_malla_lo_dice", c == 404 and "malla3d.py" in json.loads(b).get("error", ""),
          "%d" % c)


def prueba_puerto_ocupado():
    """Con el puerto cogido por otro, el visor no arranca y lo dice."""
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(1)
    puerto = s.getsockname()[1]
    try:
        p = lanza("--puerto", str(puerto))
        try:
            out, _e = p.communicate(timeout=60)
        except subprocess.TimeoutExpired:
            cierra(p)
            out = b"sigue vivo"
        txt = out.decode("utf-8", "replace")
        anota("puerto_ocupado", p.returncode not in (0, None) and "en uso" in txt,
              "salida %s: %s" % (p.returncode, txt.strip()[-60:]))
    finally:
        s.close()


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    os.makedirs(os.path.join(TMP, "malla"))
    for ext in ("bin", "json"):
        shutil.copyfile(os.path.join(AQUI, "malla", "demo.%s" % ext),
                        os.path.join(TMP, "malla", "demo.%s" % ext))
    p = lanza(RECETA, "--puerto", "0")
    try:
        base = espera_url(p)
        anota("arranca", base is not None, "%s (pid %d)" % (base, p.pid))
        if base:
            pruebas(base)
    finally:
        cierra(p)
    anota("cerrado", p.poll() is not None, "pid %d, codigo %s" % (p.pid, p.returncode))
    prueba_puerto_ocupado()
    shutil.rmtree(TMP, ignore_errors=True)
    mal = [n for n, ok in RES if not ok]
    print("RESULTADO: %d de %d bien%s" % (len(RES) - len(mal), len(RES),
                                         (" · MAL: " + ", ".join(mal)) if mal else ""))
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
