# -*- coding: utf-8 -*-
"""prueba_motor.py — el motor sobre el coche de demostracion, sin red, sin ComfyUI y sin
tarjeta grafica. Escribe solo en una carpeta temporal, que borra al terminar.

    python -I prueba_motor.py

Cada caso dice BIEN o MAL; sale con 0 si todos estan bien. Los que miden algo llevan su
control: la misma medida en un caso donde TIENE que fallar.

Un caso levanta un ComfyUI FALSO en 127.0.0.1, en un puerto libre: no genera nada y
solo sirve para ver quien arranca y quien para el proceso. Se cierra por su PID.
"""
from __future__ import annotations

import io
import json
import os
import shutil
import sys
import tempfile
import traceback

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)

TMP = tempfile.mkdtemp(prefix="prueba-motor-")
# lo que el motor pueda escribir va a la carpeta temporal; lo demas se lee de la copia
os.environ["WRAP_CACHE"] = os.path.join(TMP, "capas")
os.environ["WRAP_REFS"] = os.path.join(TMP, "refs")
os.environ["WRAP_COMFY_DIR"] = ""
os.environ["WRAP_LLM_URL"] = ""

import numpy as np                             # noqa: E402
from PIL import Image                          # noqa: E402

import acabado                                 # noqa: E402
import componer                                # noqa: E402
import crea_demo                               # noqa: E402
import formas                                  # noqa: E402
import hoja                                    # noqa: E402
import motor                                   # noqa: E402
import referencia                              # noqa: E402
import zonas                                   # noqa: E402

# ComfyUI apuntado a un puerto donde no hay nadie: la prueba no depende de esta maquina
motor.COMFY = "http://127.0.0.1:9"
motor.COMFY_RAIZ = ""

CASOS, RES = [], []


def caso(f):
    CASOS.append(f)
    return f


def corre(f):
    try:
        ok, det = f()
    except Exception as e:                     # un caso que revienta es un caso MAL
        ok, det = False, "%s: %s\n%s" % (type(e).__name__, e, traceback.format_exc(limit=3))
    RES.append((f.__name__, ok))
    print("  %-26s %s  %s" % (f.__name__, "BIEN" if ok else "MAL ", det), flush=True)


def receta(nombre="ejemplo.json"):
    with io.open(os.path.join(AQUI, "recetas", nombre), encoding="utf-8") as f:
        return json.load(f)


@caso
def demo_al_dia():
    """Los ficheros del coche de demostracion son los que saca hoy `crea_demo.py`."""
    mal = crea_demo.diferencias()
    return not mal, ("los 6 ficheros al dia" if not mal else "por rehacer: %s" % mal)


@caso
def ejemplo_al_usb():
    """La receta de ejemplo sale como la pide el coche: 1024 x 1024, RGBA, transparente
    fuera de la silueta, opaca dentro, con la receta dentro y dentro de los limites."""
    sal = os.path.join(TMP, "ejemplo.png")
    componer.main([os.path.join(AQUI, "recetas", "ejemplo.json"), sal])
    im = Image.open(sal)
    a = np.array(im)
    pl = np.array(motor.plantilla_de("demo"))
    fuera = int(a[pl == 0][:, 3].max())
    dentro = int(a[pl > 0][:, 3].min())
    vuelve = motor.lee_receta(sal) == receta()
    av = componer.avisos_tesla(sal)
    ok = (im.size == (1024, 1024) and im.mode == "RGBA" and fuera == 0 and dentro == 255
          and vuelve and not av and (pl > 0).sum() > 100000)
    return ok, "%s %s, alfa fuera max %d, dentro min %d, receta dentro %s, %d bytes, avisos %s" % (
        im.size, im.mode, fuera, dentro, vuelve, os.path.getsize(sal), av or "ninguno")


def _franja_en(im, slug, modelo="demo", h="costado_izq"):
    """(v min, v max) en cm de la hoja de los pixeles blancos de una pieza."""
    lab, fichas = motor.zonas_de(modelo)
    fid = next(f["id"] for f in fichas if f["slug"] == slug)
    a = np.array(im)
    blanco = (lab == fid) & (a[:, :, 0] > 200) & (a[:, :, 1] > 200) & (a[:, :, 2] > 200)
    ys, xs = np.nonzero(blanco)
    if not len(ys):
        return None
    v = hoja.uv_en(modelo, h, slug, np.stack([xs, ys], 1).astype(float))[:, 1]
    return float(v.min()), float(v.max())


def _salto(r):
    im = motor.compone(r)
    a = _franja_en(im, "puerta_del_izq")
    b = _franja_en(im, "puerta_tras_izq")
    if a is None or b is None:
        return None
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


@caso
def cruza_puertas_sin_salto():
    """Una franja recta en el coche cruza las dos puertas sin salto (menos de 0,6 cm).
    Control: la misma franja pegada recta EN LA PLANTILLA y con `cose: false` salta los
    4 cm que la plantilla corre la puerta trasera. El centro de las dos pegadas en la
    plantilla cae DENTRO de la puerta delantera: es la pieza de debajo del centro la que
    da el giro y la que manda al coser."""
    base = {"modelo": "demo", "fondo": {"tipo": "color", "color": "#000000"}, "zonas": {}}
    banda = {"clase": "forma", "figura": "rectangulo", "color": "#ffffff", "alto_pc": 5}
    en_coche = _salto(dict(base, pegatinas=[dict(banda, en="costado_izq", x_cm=228,
                                                 y_cm=65, cm=160)]))
    cosida = _salto(dict(base, pegatinas=[dict(banda, x=134, y=470, lado_px=320)]))
    sin_coser = _salto(dict(base, pegatinas=[dict(banda, x=134, y=470, lado_px=320,
                                                  cose=False)]))
    ok = (en_coche is not None and en_coche < 0.6 and cosida is not None and cosida < 0.6
          and sin_coser is not None and sin_coser > 3.0)
    def cm(x):
        return "sin franja en alguna puerta" if x is None else "%.2f cm" % x
    return ok, "salto con en: %s; pegada en la plantilla y cosida: %s; sin coser " \
               "(control): %s" % (cm(en_coche), cm(cosida), cm(sin_coser))


@caso
def costados_en_espejo():
    """`en: costados` pone la figura en los dos lados a la misma altura del coche."""
    r = {"modelo": "demo", "fondo": {"tipo": "color", "color": "#000000"}, "zonas": {},
         "pegatinas": [{"clase": "forma", "figura": "circulo", "color": "#ffffff",
                        "en": "costados", "x_cm": 180, "y_cm": 70, "cm": 30}]}
    im = motor.compone(r)
    i = _franja_en(im, "puerta_del_izq", h="costado_izq")
    d = _franja_en(im, "puerta_del_der", h="costado_der")
    ok = i is not None and d is not None and abs(i[0] - d[0]) < 0.6 and abs(i[1] - d[1]) < 0.6
    return ok, "izquierda %s, derecha %s cm" % (i and tuple(round(x, 1) for x in i),
                                                d and tuple(round(x, 1) for x in d))


@caso
def color_por_panel():
    """Cada panel lleva su color, y el que no dice nada hereda el fondo."""
    r = {"modelo": "demo", "fondo": {"tipo": "color", "color": "#102030"},
         "zonas": {"capo": {"tipo": "color", "color": "#ff0000"}}}
    a = np.array(motor.compone(r))
    lab, fichas = motor.zonas_de("demo")
    cid = {f["slug"]: f["id"] for f in fichas}
    capo = a[lab == cid["capo"]][:, :3]
    porton = a[lab == cid["porton"]][:, :3]
    ok = (capo == [255, 0, 0]).all() and (porton == [16, 32, 48]).all()
    return ok, "capo %s, porton %s" % (capo[0].tolist(), porton[0].tolist())


@caso
def fusion_multiplicar():
    """Una forma negra en «multiplicar» recorta lo de debajo; una blanca lo deja igual."""
    def con(color_forma):
        r = {"modelo": "demo", "fondo": {"tipo": "color", "color": "#3366cc"}, "zonas": {},
             "pegatinas": [{"clase": "forma", "figura": "cuadrado", "color": color_forma,
                            "x": 512, "y": 242, "lado_px": 60, "fusion": "multiplicar",
                            "cose": False}]}
        return np.array(motor.compone(r))[242, 512, :3].tolist()
    negro, blanco = con("#000000"), con("#ffffff")
    return negro == [0, 0, 0] and blanco == [51, 102, 204], "negra %s, blanca %s" % (negro, blanco)


@caso
def texto_sin_fuentes():
    """Sin ninguna fuente en la maquina el texto sale igual, con la de Pillow."""
    guardadas = dict(motor.FUENTES)
    try:
        motor.FUENTES.clear()
        t = motor.dibuja_texto({"texto": "42", "fuente": "impact"})
        n = formas.numero({"texto": "7"})
    finally:
        motor.FUENTES.update(guardadas)
    pt = int((np.array(t)[:, :, 3] > 0).sum())
    pn = int((np.array(n)[:, :, 3] > 0).sum())
    return pt > 1000 and pn > 1000, "texto %d px, dorsal %d px" % (pt, pn)


@caso
def acabado_cromo():
    """El mapa de material pone el cromo como (255, 10, 0) en su panel."""
    r = {"modelo": "demo", "fondo": {"tipo": "color", "color": "#202020"},
         "zonas": {"capo": {"tipo": "color", "color": "#cccccc", "acabado": "cromo"}}}
    a = np.array(acabado.compone_material(r))
    lab, fichas = motor.zonas_de("demo")
    cid = {f["slug"]: f["id"] for f in fichas}
    c = a[lab == cid["capo"]][:, :3]
    m = c.mean(0).round().tolist()
    return m == [255.0, 10.0, 0.0] and acabado.cuales(r) == ["cromo"], "capo %s" % m


@caso
def capa_imagen_propia():
    """Una imagen guardada en refs/ se pega por su hash, sin modelo."""
    b = io.BytesIO()
    Image.new("RGBA", (64, 64), (0, 255, 0, 255)).save(b, "PNG")
    k = referencia.guarda(b.getvalue())
    r = {"modelo": "demo", "fondo": {"tipo": "color", "color": "#000000"}, "zonas": {},
         "pegatinas": [{"clase": "imagen", "img": k, "x": 512, "y": 242, "lado_px": 80,
                        "cose": False}]}
    px = np.array(motor.compone(r))[242, 512, :3].tolist()
    dentro_tmp = os.path.dirname(referencia.ruta_de(k)) == os.environ["WRAP_REFS"]
    return px == [0, 255, 0] and dentro_tmp, "pixel %s, refs en la carpeta temporal %s" % (
        px, dentro_tmp)


@caso
def sin_comfyui_lo_dice():
    """Un dibujo con IA sin ComfyUI da un error que lo nombra, no un fallo de red."""
    r = {"modelo": "demo", "zonas": {"capo": {"tipo": "dibujo", "prompt": "a red fox"}}}
    try:
        motor.compone(r)
    except RuntimeError as e:
        return "ComfyUI" in str(e), str(e)[:90]
    return False, "no dio error"


# Un ComfyUI FALSO: contesta /system_stats y rechaza cualquier grafo. No genera nada y
# no usa la tarjeta; solo sirve para ver quien arranca y quien para el proceso.
COMFY_FALSO = '''
import http.server, sys
PUERTO = int(sys.argv[sys.argv.index("--port") + 1])


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _manda(self, codigo, cuerpo):
        self.send_response(codigo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_GET(self):
        if self.path.startswith("/system_stats"):
            self._manda(200, b'{"system": {}}')
        else:
            self._manda(404, b"no")

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self._manda(400, b"grafo rechazado por el ComfyUI falso")


http.server.HTTPServer(("127.0.0.1", PUERTO), H).serve_forever()
'''


def _puerto_libre():
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _cierra(p):
    """Cierra un proceso lanzado aqui, por su PID y con su arbol."""
    import subprocess
    if p is None or p.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    else:
        p.terminate()
    p.wait(20)


@caso
def arranca_y_apaga_comfy():
    """Con WRAP_COMFY_DIR y ComfyUI parado, el motor lo arranca al necesitarlo, y
    `apaga_comfy` lo para por su PID. Control: con uno YA en marcha (el mismo falso,
    lanzado por la prueba), el motor no arranca otro y `apaga_comfy` no lo toca."""
    import subprocess
    import time
    raiz = os.path.join(TMP, "comfy_falso")
    os.makedirs(os.path.join(raiz, "ComfyUI"), exist_ok=True)
    main_py = os.path.join(raiz, "ComfyUI", "main.py")
    with io.open(main_py, "w", encoding="utf-8") as f:
        f.write(COMFY_FALSO)
    antes = (motor.COMFY, motor.COMFY_RAIZ, motor._python_de_comfy)
    spec = {"tipo": "dibujo", "prompt": "a red fox mascot", "seed": 1}
    suyo = None
    try:
        motor.COMFY_RAIZ = raiz
        motor._python_de_comfy = lambda: sys.executable
        # 1. parado: lo arranca el motor, y lo para apaga_comfy
        motor.COMFY = "http://127.0.0.1:%d" % _puerto_libre()
        try:
            motor.capa(spec)
            err1 = "no dio error"
        except RuntimeError as e:
            err1 = str(e)
        p = motor._COMFY_PROC["p"]
        arranco = p is not None and p.poll() is None and motor.vivo(motor.COMFY + "/system_stats")
        motor.apaga_comfy()
        paro = p is not None and p.poll() is not None
        callado = not motor.vivo(motor.COMFY + "/system_stats", 1)
        # 2. control: uno ya en marcha no se arranca otra vez ni se para
        puerto2 = _puerto_libre()
        motor.COMFY = "http://127.0.0.1:%d" % puerto2
        suyo = subprocess.Popen([sys.executable, "-s", main_py, "--port", str(puerto2)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for _ in range(50):
            if motor.vivo(motor.COMFY + "/system_stats", 1):
                break
            time.sleep(0.2)
        try:
            motor.capa(spec)
            err2 = "no dio error"
        except RuntimeError as e:
            err2 = str(e)
        sin_otro = motor._COMFY_PROC["p"] is None
        motor.apaga_comfy()
        sigue = suyo.poll() is None and motor.vivo(motor.COMFY + "/system_stats")
    finally:
        motor.COMFY, motor.COMFY_RAIZ, motor._python_de_comfy = antes
        motor.apaga_comfy()
        _cierra(suyo)
    ok = (arranco and paro and callado and "rechazo el grafo" in err1
          and sin_otro and sigue and "rechazo el grafo" in err2)
    return ok, ("arranco %s, parado por su PID %s, puerto libre despues %s; control: no "
                "arranca otro %s, el que ya estaba sigue %s" % (arranco, paro, callado,
                                                                sin_otro, sigue))


@caso
def zonas_de_la_demo():
    """`zonas.py` saca de la plantilla de la demo el mismo mapa y las mismas fichas."""
    lab, fichas, lado, _c = zonas.calcula("demo")
    lo = np.array(Image.open(os.path.join(motor.ZONAS, "mapa_demo.png")))
    with io.open(os.path.join(motor.ZONAS, "zonas_demo.json"), encoding="utf-8") as f:
        fo = json.load(f)["zonas"]
    ok = np.array_equal(lab, lo) and fichas == fo and lado == 1024
    return ok, "%d paneles, mapa igual %s, fichas iguales %s" % (
        len(fichas), np.array_equal(lab, lo), fichas == fo)


@caso
def zonas_que_no_casan():
    """Una plantilla que no es de ese coche no se etiqueta: error y nada escrito."""
    dest = os.path.join(TMP, "zonas_mal")
    try:
        zonas.escribe("model3", destino=dest, plantilla=motor.plantilla_de("demo"))
    except RuntimeError as e:
        nada = not os.path.exists(dest) or not os.listdir(dest)
        return nada and "no casa" in str(e), "error: %s..." % str(e)[:70]
    return False, "la etiqueto"


@caso
def falta_plantilla_lo_dice():
    """Sin la plantilla de Tesla, el error dice de donde se baja."""
    try:
        motor.ruta_plantilla("model3_que_no_existe")
    except FileNotFoundError as e:
        return "teslamotors/custom-wraps" in str(e), str(e)[:80]
    return False, "no dio error"


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    print("prueba_motor: %d casos" % len(CASOS))
    try:
        for f in CASOS:
            corre(f)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    mal = [n for n, ok in RES if not ok]
    print("RESULTADO: %d de %d bien%s" % (len(RES) - len(mal), len(RES),
                                         (" · MAL: " + ", ".join(mal)) if mal else ""))
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
