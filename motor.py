# -*- coding: utf-8 -*-
"""INDICE

  QUE ES               motor.py — compone un wrap PANEL A PANEL a partir de una ...
  prompts_de()         (positivo, negativo) segun lo que se este pidiendo de ...
  parece_espanol()     Heuristica corta y a proposito conservadora: solo ...
  a_ingles()           Traduce con el servidor de WRAP_LLM_URL. Devuelve {original ...
  vivo()               True si esa URL contesta en el plazo.
  puede_generar()      (si, motivo). Generar pide un ComfyUI: uno en marcha o ...
  arranca_comfy()      Levanta ComfyUI si no esta. True si lo levanto ESTE ...
  apaga_comfy()        Para el ComfyUI que arranco este proceso, por su PID.
  zonas_de()           (mapa de ids como array, lista de fichas). Se lee una vez ...
  ruta_plantilla()     Donde esta la plantilla de un modelo: plantillas/ o ...
  plantilla_de()       La silueta del coche en gris: blanco donde hay chapa ...
  modelos_ip()         Los nombres EXACTOS que ve el NODO, no los que se cree ...
  ref_de()             La referencia de un spec, o None. Va PLANA en el spec ...
  modelo_scribble()    El ControlNet de lineas que ve EL NODO. Igual que con ...
  boceto_de()          El boceto de un spec, o None. Plano en la receta, como la ...
  genera_patron()      Textura que llena el lienzo. `lado` es LA palanca del ...
  genera_dibujo()      UNA figura recortada, con alfa. El recorte lo hace ...
  retoques_de()        Los retoques de un spec que traen mascara.
  genera_retoque()     Repinta SOLO lo que tape la mascara. Devuelve la capa ...
  clave()              Solo lo que cambia los PIXELES GENERADOS. Encaje, escala ...
  capa()               La imagen generada de una zona o pegatina, del cache o ...
  semillas_nuevas()    n semillas seguidas a partir de una.
  miniatura_capa()     Una capa del cache en pequeno, sobre TABLERO.
  recorta_al_dibujo()  Al contorno real. Lo que devuelve RMBG es un lienzo de ...
  ruta_fuente()        La fuente pedida si existe, o la de reserva.
  fuente()             La fuente a un cuerpo; sin ruta, la de Pillow.
  dibuja_texto()       Pegatina de texto: letras con contorno, y un disco detras ...
  nivel_de()           La capa de un spec, acotada a 1..CAPAS. Se llama `nivel` ...
  imagen_propia()      La imagen que ha puesto EL: un PNG o un JPG, tal cual ...
  pinta_zona()         El contenido de un panel, en su VISTA DERECHA (como se ve ...
  pega_pegatinas()     La PILA DE CAPAS, en coordenadas del lienzo y en el orden ...
  compone()            Receta -> PNG RGBA de 1024, listo para el USB.
  guarda()             Guarda el PNG con la receta dentro (chunk wrap_receta).
  lee_receta()         La receta de un PNG hecho aqui, o None si es de otro ...

---

motor.py — compone un wrap PANEL A PANEL a partir de una receta.

Un wrap tiene dos necesidades: un tema por paneles (un dibujo en una puerta, un color
en el capo) y poder retocar una parte sin rehacer el resto. LAS DOS COSAS SON LA
MISMA COSA. Un wrap descrito como UNA imagen solo se puede rehacer entero; descrito
como una RECETA por paneles, cambiar una puerta es cambiar una linea del JSON. Por
eso el formato es la receta y no el PNG.

    receta = {
      "modelo": "model3",
      "fondo":  {"tipo": "color", "color": "#101820"},
      "zonas": {
        "capo":           {"tipo": "dibujo", "prompt": "a red fox mascot",
                           "lora": "...", "seed": 7, "escala": 1.0, "dx": 0, "dy": 0},
        "puerta_del_izq": {"tipo": "color", "color": "#c81e2b"},
        "porton":         {"tipo": "patron", "prompt": "japanese wave", "seed": 3}
      },
      "pegatinas": [ {"prompt": "racing number 1 roundel", "x": 512, "y": 300,
                      "lado_px": 180, "giro": 0} ]
    }

TRES IDEAS SOSTIENEN ESTO:

1. **La receta viaja DENTRO del PNG**, en un chunk tEXt `wrap_receta`. El fichero
   que va al USB es el mismo que se puede reabrir y retocar. Sin fichero aparte
   que se pierda al copiar la carpeta. Es el mismo truco que usan las tarjetas de
   personaje en PNG.

2. **El cache separa lo caro de lo barato.** La clave solo lleva lo que cambia los
   PIXELES GENERADOS (prompt, LoRA, semilla, tamano). La escala, el desplazamiento
   y el giro se aplican al COMPONER. Asi "hazlo mas grande" no toca la tarjeta:
   recompone en decimas de segundo con el dibujo que ya estaba.

3. **Las pegatinas van por encima de todo y en coordenadas del lienzo**, para
   poder colocarlas a mano donde sea, incluso a caballo de dos paneles.

LA ROTACION POR PANEL NO ES UN ADORNO. El mapa UV lleva cada panel girado a su
aire (la tabla esta en `zonas.py`). Un personaje pegado
sin girar sale TUMBADO en el coche. Aqui el contenido se monta en la vista
DERECHA del panel (que es como lo ve quien mira el coche) y se gira al pegarlo,
asi que "muevelo a la derecha" significa a la derecha en el coche, no en el UV.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import numpy as np
from PIL import Image, PngImagePlugin

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
import config                             # noqa: E402

# LAS RUTAS SALEN DE `config.py` (variables de entorno con valor por defecto), no
# se escriben aqui.
ZONAS = config.ZONAS
CACHE = config.CACHE
COMFY = config.COMFY_URL
COMFY_RAIZ = config.COMFY_DIR
PLANTILLAS = config.PLANTILLAS
MOTOR_TEXTO = config.LLM_URL
CKPT = config.CKPT
LADO = 1024

# id del modelo -> (nombre, fichero de plantilla). Las plantillas de Tesla NO vienen
# con este proyecto: se bajan del repositorio oficial y se dejan en `plantillas/`
# con este nombre (ver README). `demo` es un coche inventado que si viene, para
# las pruebas y el ejemplo.
#
# Otro coche vale igual si tiene su plantilla y sus zonas: `ruta_plantilla` busca
# `plantilla_<modelo>.png` aunque no este en esta tabla. Lo que no se soporta es un
# lienzo no cuadrado: aqui LADO es 1024 a secas, y el wrap saldria estirado.
MODELOS = {
    "demo": ("Coche de demostracion (inventado)", "plantilla_demo.png"),
    "model3": ("Model 3", "plantilla_model3.png"),
    "model3_2024_sp": ("Model 3 2024+ Standard y Premium", "plantilla_model3_2024_sp.png"),
    "model3_2024_perf": ("Model 3 2024+ Performance", "plantilla_model3_2024_perf.png"),
}

# --- los prompts base, que no son intercambiables ----------------------------
# PATRON: tiene que llenar el panel de punta a punta. Medido: pedir "centered
# composition" daba detalle 4,66 contra 16,81 de los wraps reales, o sea un
# dibujito en medio y el resto liso.
PATRON_POS = ("seamless repeating pattern, allover print, tileable texture, "
              "uniform density across the whole image, edge to edge, "
              "flat graphic design, vector art, bold shapes, clean lines, "
              "high contrast, wrapping paper design")
PATRON_NEG = ("car, vehicle, automobile, sports car, race car, "
              "centered composition, single centered object, "
              "empty background, plain background, blank space, vignette, border, "
              "photo, 3d render, perspective, landscape, sky, shadow, "
              "depth of field, blurry, text, letters, watermark, signature, "
              "worst quality, low quality, jpeg artifacts")

# DIBUJO: justo lo contrario — UNA figura, centrada, recortable. Aqui si se
# quiere fondo vacio, porque el fondo lo pone el panel y la figura se recorta con
# RMBG. Mezclar los dos prompts es el error que hace que un personaje salga
# repetido en mosaico por toda la puerta.
#
# SIN "clean lineart": con esa palabra el modelo se la toma literal y devuelve
# el CONTORNO. Un personaje salio como unas lineas rojas sin una sola zona de
# color — 7,5% de pixeles opacos contra 26,3% del que salio bien al lado. En un
# wrap eso es invisible.
#
# Y HAY DOS, NO UNO. Con un solo prompt base que decia "solo, single character,
# full body", una boca de tiburon pedida como objeto salia convertida en un
# personaje: la base EMPUJABA a un personaje aunque se pidiera un objeto. Un prompt
# base que contradice lo que pide el usuario no da error: da otra cosa con buena
# pinta.
POS_PERSONAJE = ("solo, single character, full body, centered, "
                 "simple background, white background, "
                 "vibrant saturated colors, flat cel shading, bold outlines, "
                 "sticker art, high quality")
POS_OBJETO = ("die-cut sticker, vinyl decal art, single object, centered, "
              "isolated on plain white background, "
              "bold thick outline, flat vector illustration, "
              "vibrant saturated colors, high contrast, high quality")
DIBUJO_NEG = ("lineart, line art, sketch, rough sketch, outline only, uncolored, "
              "monochrome, greyscale, "
              "multiple views, collage, grid, tiled, repeated, "
              "border, frame, watermark, signature, "
              "cropped, out of frame, blurry, worst quality, low quality, "
              "jpeg artifacts")
# El negativo del personaje añade lo suyo, y va aparte porque "extra limbs" o
# "2girls" no significan nada en un logo. Y "text" tiene que poder QUITARSE: una
# pegatina de carreras con el numero 1 necesita justo el texto que un personaje
# no quiere.
NEG_PERSONAJE = ", multiple characters, 2girls, 2boys, extra limbs, bad hands, text"
NEG_SIN_TEXTO = ", text, letters, words, caption"

# Y HAY UNA TERCERA CLASE: LA SILUETA. Un wrap de estampa japonesa —blanco
# delante, rojo detras, un samurai negro en la puerta— no lleva una ilustracion:
# lleva una MANCHA plana de un solo color. Con las dos clases de arriba no sale, y
# NO por culpa de lo que se escriba: los dos positivos piden "vibrant saturated
# colors" y DIBUJO_NEG niega "monochrome, greyscale". O sea que la base pedia justo
# lo contrario de lo que se pedia a mano, y ganaba la base. Medido: un samurai
# descrito como silueta salio con la armadura de colores.
POS_SILUETA = ("solid black silhouette, flat solid black shape, no shading, "
               "no gradient, no color, stencil, cut paper, "
               "japanese ink brush art, sumi-e, bold graphic shape, "
               "isolated on plain white background, high contrast")
NEG_SILUETA = ("color, colorful, colored, vibrant colors, rainbow, gradient, "
               "shading, cel shading, 3d render, photo, realistic, "
               "grey, gray, outline only, lineart, sketch, "
               "multiple views, collage, grid, tiled, repeated, "
               "border, frame, watermark, signature, "
               "cropped, out of frame, blurry, worst quality, low quality")


# Y EL ENCUADRE LO MANDA EL USUARIO, NO LA BASE. `POS_PERSONAJE` lleva "full body"
# a fuego y va DETRAS del prompt, asi que pedir "upper body" era pedir dos cosas
# contrarias y ganaba la base: salia un cuerpo entero con la cara de veinte pixeles,
# justo cuando lo que se pedia era que se viera la cara. Es el mismo fallo que el de
# la boca de tiburon en el otro sentido — una base que contradice al usuario no da
# error, da otra cosa con buena pinta.
#
# "cropped" tambien sale del negativo con un encuadre corto: un medio cuerpo ES una
# imagen recortada, y negarlo empuja al modelo a meter el cuerpo entero otra vez.
#
# NO CAMBIA NINGUN WRAP GUARDADO: solo actua cuando el prompt NOMBRA un encuadre, y
# ninguno de los que hay lo hace. Los prompts base entran en la clave del cache, asi
# que tocarlo a lo bruto habria puesto a regenerar todos los personajes guardados.
_ENCUADRE = re.compile(r"\b(upper body|half body|bust|portrait|close-?up|"
                       r"cowboy shot|head and shoulders|face focus)\b", re.I)


def prompts_de(spec):
    """(positivo, negativo) segun lo que se este pidiendo de verdad."""
    prompt = (spec.get("prompt") or "").strip()
    clase = spec.get("clase") or "personaje"
    if clase == "silueta":
        # el negativo de la silueta NO puede heredar DIBUJO_NEG: ahi dentro estan
        # "monochrome" y "greyscale", que es exactamente lo que se esta pidiendo
        neg = NEG_SILUETA if spec.get("con_texto") else NEG_SILUETA + NEG_SIN_TEXTO
        return "%s, %s" % (prompt, POS_SILUETA), neg
    if clase == "personaje":
        pos, neg = POS_PERSONAJE, DIBUJO_NEG + NEG_PERSONAJE
        if _ENCUADRE.search(prompt):
            pos = pos.replace("full body, ", "")
            neg = neg.replace("cropped, ", "")
        return "%s, %s" % (prompt, pos), neg
    neg = DIBUJO_NEG if spec.get("con_texto") else DIBUJO_NEG + NEG_SIN_TEXTO
    return "%s, %s" % (prompt, POS_OBJETO), neg


# --- el idioma del prompt -----------------------------------------------------
# SDXL entiende ingles. Un prompt en espanol NO da error: el modelo se queda con
# las palabras que reconoce —o sea, con el prompt base— y devuelve algo con buena
# pinta que no es lo pedido. Ejemplo medido: "una boca de tiburon, tipo avion de
# guerra antiguo" salio como un personaje cualquiera, y con el texto en ingles sale
# lo pedido.
_ES = re.compile(
    r"(?:^|\s)(el|la|los|las|un|una|unos|unas|de|del|con|sin|para|por|que|y|o|"
    r"en|sobre|entre|muy|mas|menos|tipo|estilo|color|colores|fondo|coche|"
    r"dibujo|letras|numero|grande|pequeno|peque\u00f1o)(?:\s|$)", re.I)


def parece_espanol(t: str) -> bool:
    """Heuristica corta y a proposito conservadora: solo palabras que en ingles no
    existen o casi. Prefiero no avisar de mas que avisar en falso — un aviso que
    salta siempre se ignora, y entonces no avisa de nada."""
    t = " " + (t or "").strip().lower() + " "
    if not t.strip():
        return False
    if re.search(r"[\u00e1\u00e9\u00ed\u00f3\u00fa\u00f1\u00bf\u00a1]", t):
        return True
    return len(_ES.findall(t)) >= 2


def a_ingles(textos, avisa=None):
    """Traduce con un servidor compatible con la API de OpenAI (`WRAP_LLM_URL`).
    Devuelve {original: traduccion}, o {} si no hay servidor.

    NO SE ARRANCA NI SE PARA NADA AQUI: el servidor tiene que estar ya en marcha.
    Y si ComfyUI ya esta vivo tampoco se traduce: en una tarjeta pequena no caben a
    la vez el modelo de texto y SDXL, y es mejor generar con el prompt tal cual y
    decirlo que tirar una generacion en curso por quedarse sin memoria.
    """
    textos = [t for t in dict.fromkeys(textos) if t and parece_espanol(t)]
    if not textos or not MOTOR_TEXTO:
        return {}
    if vivo(COMFY + "/system_stats", 2):
        return {}
    if not vivo(MOTOR_TEXTO + "/v1/models", 2):
        if avisa:
            avisa("no contesta el servidor de texto de WRAP_LLM_URL: no se traduce")
        return {}
    sal = {}
    try:
        for t in textos:
            cuerpo = {
                "model": config.LLM_MODEL,
                "messages": [
                    {"role": "system", "content":
                     "You translate image prompts into English. Reply with ONLY the "
                     "translated prompt as comma-separated tags, no explanation, "
                     "no quotes."},
                    {"role": "user", "content": t}],
                "temperature": 0.2, "max_tokens": 120, "stream": False}
            req = urllib.request.Request(
                MOTOR_TEXTO + "/v1/chat/completions", json.dumps(cuerpo).encode(),
                {"Content-Type": "application/json"})
            d = json.load(urllib.request.urlopen(req, timeout=90))
            txt = d["choices"][0]["message"]["content"].strip()
            # algunos modelos abren un bloque de razonamiento; nos quedamos con lo
            # de despues, que es lo unico que vale como prompt
            txt = re.sub(r"(?s)^.*</think>", "", txt).strip().strip('"').strip()
            if txt:
                sal[t] = txt.splitlines()[-1].strip()
    except Exception as e:
        print("traduccion fallida:", e)
    return sal


# --- utilidades ---------------------------------------------------------------
def vivo(url: str, seg: int = 3) -> bool:
    try:
        urllib.request.urlopen(url, timeout=seg).read(1)
        return True
    except Exception:
        return False


SIN_GENERADOR = ("Los dibujos con IA piden ComfyUI: deja uno en marcha en "
                 "WRAP_COMFY_URL, o pon WRAP_COMFY_DIR para que se arranque solo. "
                 "Todo lo demas funciona igual.")


def _python_de_comfy():
    """El Python de un ComfyUI portable, o None si esa carpeta no lo tiene."""
    for r in (os.path.join(COMFY_RAIZ, "python_embeded", "python.exe"),
              os.path.join(COMFY_RAIZ, "python_embeded", "bin", "python3")):
        if os.path.exists(r):
            return r
    return None


def puede_generar():
    """(si, motivo). Generar pide un ComfyUI: uno ya en marcha en `COMFY`, o una
    carpeta portable en `COMFY_RAIZ` desde la que arrancarlo.

    Sin el, el motor sigue entero menos lo que pasa por el modelo: dibujos y
    patrones generados, retoques y quitar el fondo.
    """
    if COMFY_RAIZ:
        if _python_de_comfy():
            return True, ""
        return False, ("No encuentro el Python de ComfyUI en %s. Los dibujos con IA "
                       "no estan disponibles; todo lo demas funciona igual."
                       % COMFY_RAIZ)
    if vivo(COMFY + "/system_stats", 2):
        return True, ""
    return False, SIN_GENERADOR


# el ComfyUI que arranco ESTE proceso, para pararlo por su PID y no por su puerto
_COMFY_PROC = {"p": None}


def arranca_comfy() -> bool:
    """Levanta ComfyUI si no esta. True si lo levanto ESTE proceso: se apaga solo
    lo que uno enciende."""
    if vivo(COMFY + "/system_stats"):
        return False
    si, motivo = puede_generar()
    if not si:
        # sin esto acababa en un error del Popen, que no dice que falta
        raise RuntimeError(motivo)
    import subprocess
    puerto = urllib.parse.urlparse(COMFY).port or 8188
    _COMFY_PROC["p"] = subprocess.Popen(
        [_python_de_comfy(), "-s", os.path.join(COMFY_RAIZ, "ComfyUI", "main.py"),
         "--listen", "127.0.0.1", "--port", str(puerto)],
        cwd=COMFY_RAIZ, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    for _ in range(90):
        if vivo(COMFY + "/system_stats"):
            return True
        if _COMFY_PROC["p"].poll() is not None:
            raise RuntimeError("ComfyUI se cerro al arrancar (codigo %s)"
                               % _COMFY_PROC["p"].returncode)
        time.sleep(2)
    apaga_comfy()
    raise RuntimeError("ComfyUI no arranco en 3 minutos")


def apaga_comfy() -> None:
    """Para el ComfyUI que arranco este proceso, con todo su arbol. Uno que ya
    estaba en marcha no se toca."""
    p = _COMFY_PROC["p"]
    _COMFY_PROC["p"] = None
    if p is None or p.poll() is not None:
        return
    import subprocess
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"],
                       capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    else:
        p.terminate()
    try:
        p.wait(20)
    except Exception:
        p.kill()


_zc: dict = {}


def zonas_de(modelo: str):
    """(mapa de ids como array, lista de fichas). Se lee una vez por proceso."""
    if modelo not in _zc:
        rm = os.path.join(ZONAS, "mapa_%s.png" % modelo)
        rz = os.path.join(ZONAS, "zonas_%s.json" % modelo)
        if not (os.path.exists(rm) and os.path.exists(rz)):
            raise FileNotFoundError(
                "faltan las zonas de %s en %s. Se sacan de su plantilla con "
                "`python zonas.py --modelo %s`." % (modelo, ZONAS, modelo))
        lab = np.array(Image.open(rm))
        d = json.load(io.open(rz, encoding="utf-8"))
        _zc[modelo] = (lab, d["zonas"])
    return _zc[modelo]


def ruta_plantilla(modelo: str) -> str:
    """Donde esta la plantilla de un modelo: `plantillas/` o `WRAP_PLANTILLAS`."""
    nom = MODELOS.get(modelo, (modelo, "plantilla_%s.png" % modelo))[1]
    r = os.path.join(PLANTILLAS, nom)
    if os.path.exists(r):
        return r
    raise FileNotFoundError(
        "falta la plantilla %s en %s. Las de Tesla no vienen con este proyecto: "
        "se bajan del repositorio oficial teslamotors/custom-wraps (ver README)."
        % (nom, PLANTILLAS))


def plantilla_de(modelo: str) -> Image.Image:
    """La silueta del coche en gris: blanco donde hay chapa, negro fuera.

    LAS DOS FAMILIAS DE PLANTILLA NO GUARDAN LA SILUETA EN EL MISMO SITIO, y
    confundirlas no da error: da un wrap con el coche entero pintado o con medio
    coche transparente.

    - Una plantilla en gris: la silueta ES la luminancia (blanco = chapa).
    - Las oficiales de Tesla son RGBA: llevan el DIBUJO del despiece en el color y
      la silueta en el ALFA. Medido: la luminancia y el alfa solo coinciden entre
      un 82 % y un 92 %, asi que leer la luminancia ahi recorta el coche por donde
      no es.

    Se elige por lo que trae el fichero, no por el nombre del modelo.
    """
    im = Image.open(ruta_plantilla(modelo))
    if im.mode in ("RGBA", "LA"):
        a = im.getchannel("A")
        # un alfa constante a 255 es «esta imagen no usa alfa»: entonces manda la
        # luminancia, como en las de siempre
        if a.histogram()[255] < a.width * a.height * 0.99:
            return a.point(lambda v: 255 if v > 127 else 0).convert("L")
    return im.convert("L")


# `color` ('#rrggbb' -> tupla) vive en motivos y se IMPORTA, no se copia: estaba
# duplicado linea por linea en los dos ficheros, que es como un dia uno aprende a
# leer un formato nuevo y el otro no. La dependencia va en un solo sentido.
sys.path.insert(0, AQUI)
import motivos                            # noqa: E402
from motivos import color                 # noqa: E402,F401
import hoja                               # noqa: E402


# --- generacion con ComfyUI ---------------------------------------------------
def _lanza(wf: dict, seg: int = 900) -> bytes:
    req = urllib.request.Request(COMFY + "/prompt",
                                 json.dumps({"prompt": wf}).encode(),
                                 {"Content-Type": "application/json"})
    try:
        pid = json.load(urllib.request.urlopen(req, timeout=60))["prompt_id"]
    except urllib.error.HTTPError as e:
        # el cuerpo del 400 dice el nodo y el campo exactos; sin el es un muro
        raise RuntimeError("ComfyUI rechazo el grafo: %s"
                           % e.read().decode("utf-8", "replace")[:400]) from None
    t0 = time.time()
    while time.time() - t0 < seg:
        time.sleep(1.5)
        try:
            h = json.load(urllib.request.urlopen(COMFY + "/history/" + pid, timeout=20))
        except Exception:
            continue
        if pid not in h:
            continue
        st = h[pid].get("status") or {}
        if st.get("status_str") == "error":
            raise RuntimeError("ComfyUI: %s" % json.dumps(st)[:400])
        for _n, o in (h[pid].get("outputs") or {}).items():
            for f in (o.get("images") or []):
                v = ("/view?filename=%s&subfolder=%s&type=%s"
                     % (urllib.parse.quote(f["filename"]),
                        urllib.parse.quote(f.get("subfolder", "")),
                        f.get("type", "output")))
                datos = urllib.request.urlopen(COMFY + v, timeout=120).read()
                # no dejar rastro en la carpeta de ComfyUI, si sabemos cual es; con
                # COMFY_RAIZ vacio la ruta saldria relativa al directorio de trabajo
                if COMFY_RAIZ:
                    try:
                        os.remove(os.path.join(COMFY_RAIZ, "ComfyUI", "output",
                                               f.get("subfolder", ""), f["filename"]))
                    except OSError:
                        pass
                return datos
        break
    raise RuntimeError("sin imagen (timeout de %ds)" % seg)


# --- la foto de referencia: IPAdapter -----------------------------------------
# La foto entra en el condicionamiento del MODELO y lo que salga coge SU ESTILO:
# paleta, trazo, acabado. Lo que NO copia es la COLOCACION — que los dientes
# caigan en el paragolpes es entender la foto, no parecerse a ella; para eso
# estan los motivos de `motivos.py`. Prometer lo otro seria mentirle.
_IP = {}


def modelos_ip():
    """Los nombres EXACTOS que ve el NODO, no los que se cree que hay en disco.

    El disco y el nodo no son la misma lista. Y si falta alguno, el error dice cual
    y donde va — un `Value not in list` que no nombra el fichero no ayuda.
    """
    if _IP:
        return _IP

    def lista(nodo, campo):
        d = json.load(urllib.request.urlopen(
            "%s/object_info/%s" % (COMFY, nodo), timeout=20))
        if nodo not in d:
            raise RuntimeError(
                "ComfyUI no tiene el nodo %s. Falta ComfyUI_IPAdapter_plus en "
                "custom_nodes, o hay que reiniciar ComfyUI para que lo cargue." % nodo)
        return d[nodo]["input"]["required"][campo][0]

    ips = lista("IPAdapterModelLoader", "ipadapter_file")
    cvs = lista("CLIPVisionLoader", "clip_name")
    ip = next((x for x in ips if "sdxl" in x.lower()), ips[0] if ips else None)
    cv = next((x for x in cvs if "vit-h" in x.lower()), cvs[0] if cvs else None)
    if not ip:
        raise RuntimeError("falta el modelo IPAdapter en ComfyUI/models/ipadapter "
                           "(ip-adapter-plus_sdxl_vit-h.safetensors)")
    if not cv:
        raise RuntimeError("falta el CLIP Vision en ComfyUI/models/clip_vision "
                           "(CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors)")
    _IP.update(ipadapter=ip, clip_vision=cv)
    return _IP


def ref_de(spec):
    """La referencia de un spec, o None. Va PLANA en el spec para que viaje en la
    receta sin anidar nada: `ref` (la clave de la foto), `ref_peso` y `ref_modo`."""
    k = (spec or {}).get("ref")
    if not k:
        return None
    return {"clave": k, "peso": float(spec.get("ref_peso", 0.7)),
            "modo": spec.get("ref_modo") or "style transfer"}


# --- el boceto: ControlNet ----------------------------------------------------
# La foto de referencia da el ESTILO y no la forma. Esto es lo contrario: un
# boceto de cuatro lineas y el dibujo sale CON ESA SILUETA. Es la respuesta
# general a "quiero esta forma y no la que le apetezca al modelo", que es lo que
# no se puede arreglar escribiendo mas texto en el prompt.
_CN = {}


def modelo_scribble():
    """El ControlNet de lineas que ve EL NODO. Igual que con IPAdapter: la lista
    buena no es la del disco, y si falta se dice cual y donde va."""
    if _CN:
        return _CN["nombre"]
    d = json.load(urllib.request.urlopen(
        COMFY + "/object_info/ControlNetLoader", timeout=20))
    hay = d["ControlNetLoader"]["input"]["required"]["control_net_name"][0]
    n = next((x for x in hay if "scribble" in x.lower()), None) \
        or next((x for x in hay if "canny" in x.lower()), None)
    if not n:
        raise RuntimeError(
            "falta el ControlNet de lineas en ComfyUI/models/controlnet "
            "(controlnet-scribble-sdxl-xinsir.safetensors). Lo que hay: %s"
            % ", ".join(hay))
    _CN["nombre"] = n
    return n


def boceto_de(spec):
    """El boceto de un spec, o None. Plano en la receta, como la referencia."""
    k = (spec or {}).get("boceto")
    if not k:
        return None
    return {"clave": k, "fuerza": float(spec.get("boceto_fuerza", 0.8)),
            "lineas": spec.get("boceto_lineas") or "auto",
            "hasta": float(spec.get("boceto_hasta", 0.85))}


def _lineas_blancas(im, lado=1024):
    """El boceto como lo espera el modelo: LINEAS BLANCAS SOBRE NEGRO, cuadrado.

    Dos arreglos que se hacen solos porque nadie deberia tener que saberlos:

    - **Se invierte si hace falta.** Un boceto natural es lapiz negro sobre papel
      blanco, y el modelo espera lo contrario. Se mira la mediana del gris: si es
      claro, se invierte. Sin esto el modelo recibe un rectangulo casi todo
      "linea" y devuelve ruido, sin dar ningun error.
    - **Se encaja en cuadrado sin estirar.** ComfyUI escala la pista al tamano del
      latente, asi que un boceto apaisado saldria deformado. Se centra en negro.
    """
    fondo = Image.new("RGBA", im.size, (255, 255, 255, 255))
    fondo.alpha_composite(im.convert("RGBA"))
    g = fondo.convert("L")
    a = np.array(g)
    if float(np.median(a)) > 127:
        g = Image.fromarray(255 - a)
    g.thumbnail((lado, lado), Image.LANCZOS)
    lienzo = Image.new("L", (lado, lado), 0)
    lienzo.paste(g, ((lado - g.width) // 2, (lado - g.height) // 2))
    return lienzo.convert("RGB")


def _controlnet(wf, pos, neg, boceto, lado):
    """Mete el boceto entre el texto y el muestreador. Devuelve (positivo, negativo).

    Va sobre el CONDICIONAMIENTO, no sobre el modelo: por eso se puede combinar
    con la foto de referencia (que parchea el modelo) sin que se peleen.
    """
    import referencia
    r = referencia.ruta_de(boceto["clave"])
    if not r:
        raise RuntimeError("el boceto %s no esta en refs/: vuelve a guardarlo"
                           % boceto["clave"])
    src = Image.open(r)
    modo = boceto["lineas"]
    if modo == "auto":
        # un boceto es casi todo papel; una foto no. Medido sobre el propio
        # fichero en vez de preguntarselo a el, que es una decision que no tiene
        # por que tomar
        gg = np.array(src.convert("L"))
        modo = "dibujo" if float((gg > 235).mean()) > 0.55 else "foto"
    if modo == "foto":
        nom = referencia.sube(src.convert("RGB"), COMFY, boceto["clave"])
        wf["BI"] = {"class_type": "LoadImage", "inputs": {"image": nom}}
        wf["BC"] = {"class_type": "Canny",
                    "inputs": {"image": ["BI", 0], "low_threshold": 0.4,
                               "high_threshold": 0.8}}
        pista = ["BC", 0]
    else:
        nom = referencia.sube(_lineas_blancas(src, lado), COMFY,
                              boceto["clave"] + "_lin")
        wf["BI"] = {"class_type": "LoadImage", "inputs": {"image": nom}}
        pista = ["BI", 0]
    wf["BN"] = {"class_type": "ControlNetLoader",
                "inputs": {"control_net_name": modelo_scribble()}}
    wf["BA"] = {"class_type": "ControlNetApplyAdvanced",
                "inputs": {"positive": pos, "negative": neg,
                           "control_net": ["BN", 0], "image": pista,
                           "strength": boceto["fuerza"], "start_percent": 0.0,
                           # se suelta antes del final a proposito: con el
                           # ControlNet hasta el ultimo paso el dibujo sale
                           # correcto de forma y plano de color
                           "end_percent": boceto["hasta"]}}
    return ["BA", 0], ["BA", 1]


def _ipadapter(wf, m, ref):
    """Engancha la foto al MODEL y devuelve el modelo ya parcheado."""
    import referencia
    r = referencia.ruta_de(ref["clave"])
    if not r:
        raise RuntimeError("la foto de referencia %s no esta en refs/: vuelve "
                           "a guardarla" % ref["clave"])
    nom = referencia.sube(Image.open(r).convert("RGB"), COMFY, ref["clave"])
    mo = modelos_ip()
    wf["V"] = {"class_type": "CLIPVisionLoader",
               "inputs": {"clip_name": mo["clip_vision"]}}
    wf["P"] = {"class_type": "IPAdapterModelLoader",
               "inputs": {"ipadapter_file": mo["ipadapter"]}}
    wf["IM"] = {"class_type": "LoadImage", "inputs": {"image": nom}}
    wf["IP"] = {"class_type": "IPAdapterAdvanced",
                "inputs": {"model": m, "ipadapter": ["P", 0], "image": ["IM", 0],
                           "weight": ref["peso"], "weight_type": ref["modo"],
                           "combine_embeds": "concat", "start_at": 0.0,
                           "end_at": 1.0, "embeds_scaling": "V only",
                           "clip_vision": ["V", 0]}}
    return ["IP", 0]


def _base(pos, neg, seed, lado, loras, pasos=28, cfg=6.5, ref=None, boceto=None):
    """Cadena checkpoint -> LoRAs -> [IPAdapter] -> [ControlNet] -> KSampler.

    Las LoRAs se encadenan: cada LoraLoader toma el modelo y el clip del
    anterior. Los nombres se piden con el separador que use el NODO, no el del
    disco: con la barra cambiada el nodo no encuentra ninguna.

    LAS TRES PALANCAS ENTRAN POR SITIOS DISTINTOS, y por eso se pueden usar a la
    vez sin pelearse: la LoRA y el IPAdapter parchean el MODELO (quien es y como
    se ve), y el boceto entra por el CONDICIONAMIENTO (que forma tiene).
    """
    wf = {"1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}}}
    m, c = ["1", 0], ["1", 1]
    for i, (fn, peso) in enumerate(loras or []):
        k = "L%d" % i
        wf[k] = {"class_type": "LoraLoader",
                 "inputs": {"lora_name": fn, "strength_model": peso,
                            "strength_clip": peso, "model": m, "clip": c}}
        m, c = [k, 0], [k, 1]
    if ref:
        m = _ipadapter(wf, m, ref)
    wf["2"] = {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": c}}
    wf["3"] = {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": c}}
    p_cond, n_cond = ["2", 0], ["3", 0]
    if boceto:
        p_cond, n_cond = _controlnet(wf, p_cond, n_cond, boceto, lado)
    wf["4"] = {"class_type": "EmptyLatentImage",
               "inputs": {"width": lado, "height": lado, "batch_size": 1}}
    wf["5"] = {"class_type": "KSampler",
               "inputs": {"seed": seed, "steps": pasos, "cfg": cfg,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": 1.0, "model": m,
                          "positive": p_cond, "negative": n_cond,
                          "latent_image": ["4", 0]}}
    wf["6"] = {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}}
    return wf, ["6", 0]


def genera_patron(prompt, seed, lado=512, ref=None):
    """Textura que llena el lienzo. `lado` es LA palanca del tamano del motivo:
    pedirlo por prompt no funciona — SDXL repite el motivo hasta llenar lo que se
    le da, asi que 512 ampliado a 1024 saca cada elemento al doble."""
    wf, sal = _base("%s, %s" % (prompt.strip(), PATRON_POS), PATRON_NEG, seed, lado,
                    [], ref=ref)
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"images": sal, "filename_prefix": "wrapz/p%d" % (time.time() * 1000)}}
    return _lanza(wf)


def genera_dibujo(spec):
    """UNA figura recortada, con alfa. El recorte lo hace RMBG-2.0 con
    `refine_foreground`, que es lo que evita la orla del fondo viejo en el pelo —
    sin el, un flequillo sobre fondo blanco queda con halo al pegarlo en rojo."""
    pos, neg = prompts_de(spec)
    lora = spec.get("lora") or None
    loras = [(lora, float(spec.get("peso", 0.85)))] if lora else []
    wf, sal = _base(pos, neg, int(spec.get("seed", 1)),
                    int(spec.get("lado", 1024)), loras, ref=ref_de(spec),
                    boceto=boceto_de(spec))
    wf["R"] = {"class_type": "RMBG",
               "inputs": {"image": sal, "model": "RMBG-2.0", "background": "Alpha",
                          "sensitivity": 1.0, "process_res": 1024, "mask_blur": 0,
                          "mask_offset": 0, "invert_output": False,
                          "refine_foreground": True}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"images": ["R", 0],
                          "filename_prefix": "wrapz/d%d" % (time.time() * 1000)}}
    return _lanza(wf)


# --- retoque parcial: cambiar UN TROZO sin rehacer el dibujo ------------------
# "Ponle gafas" no deberia costar otro dibujo entero, y sobre todo no deberia
# cambiar el resto: cuando algo ya esta bien, lo que hay que asegurar es que se
# QUEDA como esta. Por eso el retoque:
#
#   1. se guarda EN LA RECETA, en una lista `retoques` que se aplica en orden;
#   2. cada paso tiene su propia entrada en el cache, asi que anadir un tercer
#      retoque NO rehace los dos primeros — y quitarlo devuelve el de antes;
#   3. y al terminar, lo de FUERA de la mascara se copia del original pixel a
#      pixel. El VAE mueve un poco TODOS los pixeles al decodificar, asi que sin
#      esto "solo cambia lo que pintas" seria casi verdad. En una herramienta que
#      existe para no estropear lo que ya estaba bien, casi verdad no vale.
def retoques_de(spec):
    rs = (spec or {}).get("retoques") or []
    return [r for r in rs if r and r.get("mask")]


def _mascara_de(k, lado):
    """La mascara pintada, en blanco y negro y al tamano del dibujo."""
    import referencia
    r = referencia.ruta_de(k)
    if not r:
        raise RuntimeError("la mascara %s no esta en refs/: vuelve a pintarla" % k)
    m = Image.open(r)
    fondo = Image.new("RGBA", m.size, (0, 0, 0, 255))
    fondo.alpha_composite(m.convert("RGBA"))     # lo no pintado es negro
    g = fondo.convert("L").resize((lado, lado), Image.LANCZOS)
    return g.point(lambda v: 255 if v > 40 else 0)


def genera_retoque(spec, base, r):
    """Repinta SOLO lo que tape la mascara. Devuelve la capa RGBA resultante.

    Con `cuanto` = 1 se tira lo que habia debajo (VAEEncodeForInpaint) y con menos
    se conserva como guia (SetLatentNoiseMask): lo primero para meter algo nuevo,
    lo segundo para retocar lo que ya hay sin perderlo.
    """
    import referencia
    lado = int(spec.get("lado", 1024))
    if base.size != (lado, lado):
        base = base.resize((lado, lado), Image.LANCZOS)
    masc = _mascara_de(r["mask"], lado)
    # el dibujo va al modelo SOBRE BLANCO, que es como se genero: pasandole el
    # alfa como negro, pintaria contra un fondo que nunca existio
    blanco = Image.new("RGBA", (lado, lado), (255, 255, 255, 255))
    blanco.alpha_composite(base)
    pos, neg = prompts_de(dict(spec, prompt=(r.get("prompt") or spec.get("prompt"))))
    lora = spec.get("lora") or None
    loras = [(lora, float(spec.get("peso", 0.85)))] if lora else []
    cuanto = float(r.get("cuanto", 1.0))

    wf = {"1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}}}
    m, c = ["1", 0], ["1", 1]
    for i, (fn, peso) in enumerate(loras):
        k = "L%d" % i
        wf[k] = {"class_type": "LoraLoader",
                 "inputs": {"lora_name": fn, "strength_model": peso,
                            "strength_clip": peso, "model": m, "clip": c}}
        m, c = [k, 0], [k, 1]
    if ref_de(spec):
        m = _ipadapter(wf, m, ref_de(spec))
    wf["2"] = {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": c}}
    wf["3"] = {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": c}}
    wf["BI"] = {"class_type": "LoadImage",
                "inputs": {"image": referencia.sube(blanco.convert("RGB"), COMFY,
                                                    "ret_base")}}
    wf["MI"] = {"class_type": "LoadImage",
                "inputs": {"image": referencia.sube(masc.convert("RGB"), COMFY,
                                                    "ret_masc")}}
    wf["MK"] = {"class_type": "ImageToMask",
                "inputs": {"image": ["MI", 0], "channel": "red"}}
    # crecer y difuminar: sin margen se ve la costura del parche, y con el borde
    # duro el modelo dibuja pegado al filo
    wf["MG"] = {"class_type": "GrowMask",
                "inputs": {"mask": ["MK", 0], "expand": 8, "tapered_corners": True}}
    wf["MF"] = {"class_type": "FeatherMask",
                "inputs": {"mask": ["MG", 0], "left": 8, "top": 8,
                           "right": 8, "bottom": 8}}
    if cuanto >= 0.99:
        wf["LT"] = {"class_type": "VAEEncodeForInpaint",
                    "inputs": {"pixels": ["BI", 0], "vae": ["1", 2],
                               "mask": ["MG", 0], "grow_mask_by": 6}}
        den = 1.0
    else:
        wf["LE"] = {"class_type": "VAEEncode",
                    "inputs": {"pixels": ["BI", 0], "vae": ["1", 2]}}
        wf["LT"] = {"class_type": "SetLatentNoiseMask",
                    "inputs": {"samples": ["LE", 0], "mask": ["MG", 0]}}
        den = max(0.15, cuanto)
    wf["5"] = {"class_type": "KSampler",
               "inputs": {"seed": int(r.get("seed", 1)), "steps": 28, "cfg": 6.5,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": den, "model": m, "positive": ["2", 0],
                          "negative": ["3", 0], "latent_image": ["LT", 0]}}
    wf["6"] = {"class_type": "VAEDecode",
               "inputs": {"samples": ["5", 0], "vae": ["1", 2]}}
    wf["CO"] = {"class_type": "ImageCompositeMasked",
                "inputs": {"destination": ["BI", 0], "source": ["6", 0],
                           "x": 0, "y": 0, "resize_source": False,
                           "mask": ["MF", 0]}}
    wf["R"] = {"class_type": "RMBG",
               "inputs": {"image": ["CO", 0], "model": "RMBG-2.0",
                          "background": "Alpha", "sensitivity": 1.0,
                          "process_res": 1024, "mask_blur": 0, "mask_offset": 0,
                          "invert_output": False, "refine_foreground": True}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"images": ["R", 0],
                          "filename_prefix": "wrapz/r%d" % (time.time() * 1000)}}
    nueva = Image.open(io.BytesIO(_lanza(wf))).convert("RGBA")
    # y AQUI la promesa: fuera de la mascara, el original pixel a pixel
    return Image.composite(nueva, base, masc)


# --- cache de capas -----------------------------------------------------------
def clave(spec: dict) -> str:
    """Solo lo que cambia los PIXELES GENERADOS. Encaje, escala, desplazamiento y
    giro quedan fuera a proposito: son lo que se toca al iterar y no deben costar
    GPU.

    Y LOS PROMPTS BASE ENTRAN EN LA CLAVE. Si la clave llevara solo el prompt
    escrito por el usuario, cambiar un prompt base y regenerar serviria el dibujo
    viejo del cache, y se estaria mirando el resultado de un arreglo que no se ha
    aplicado. Un cache cuya clave no cubre todas las entradas no cachea: miente.
    """
    d = {k: spec.get(k) for k in
         ("tipo", "prompt", "lora", "peso", "seed", "lado", "clase", "con_texto",
          "ref", "ref_peso", "ref_modo",
          "boceto", "boceto_fuerza", "boceto_lineas", "boceto_hasta")}
    d["ckpt"] = CKPT
    # los retoques entran EN LA CLAVE y EN ORDEN: quitar el ultimo tiene que
    # devolver exactamente el dibujo de antes, y eso solo pasa si cada paso tiene
    # su propia entrada en el cache.
    #
    # Y SOLO SE ANADE SI HAY RETOQUES. Metiendo `"retoques": []` en todos los
    # specs cambiaria el hash de TODO lo ya generado: cualquier wrap guardado, al
    # reabrirlo, se pondria a regenerar de cero sin que hubiera cambiado nada. Una
    # entrada nueva en la clave solo debe existir cuando se usa.
    _rs = retoques_de(spec)
    if _rs:
        d["retoques"] = [[r.get("mask"), r.get("prompt"), r.get("cuanto"),
                          r.get("seed")] for r in _rs]
    if spec.get("tipo") in ("dibujo", "pegatina"):
        pos, neg = prompts_de(spec)
        base = pos.replace((spec.get("prompt") or "").strip(), "") + neg
    else:
        base = PATRON_POS + PATRON_NEG
    d["base"] = hashlib.sha1(base.encode()).hexdigest()[:8]
    return hashlib.sha1(json.dumps(d, sort_keys=True).encode()).hexdigest()[:16]


def capa(spec: dict, avisa=None) -> Image.Image:
    """La imagen generada de una zona o pegatina, del cache o recien hecha."""
    os.makedirs(CACHE, exist_ok=True)
    ruta = os.path.join(CACHE, clave(spec) + ".png")
    if os.path.exists(ruta):
        return Image.open(ruta).convert("RGBA")
    si, motivo = puede_generar()
    if not si:
        # por aqui pasa TODO lo que se genera. Sin ComfyUI se dice el motivo en
        # vez de intentar la conexion y devolver un error de red
        raise RuntimeError(motivo)
    # Con una carpeta portable en WRAP_COMFY_DIR y ComfyUI parado, se arranca aqui.
    # Lo para quien llamo (componer.py, al terminar) con `apaga_comfy`, y solo si lo
    # arranco este proceso. Si ya estaba en marcha, no hace nada.
    arranca_comfy()
    rs = retoques_de(spec)
    if rs:
        # EL ULTIMO RETOQUE SOBRE EL ANTERIOR, que ya estara en el cache. Asi el
        # cuarto retoque cuesta un retoque y no cinco generaciones.
        base = capa(dict(spec, retoques=rs[:-1]), avisa)
        if avisa:
            avisa(spec)
        im = genera_retoque(spec, base, rs[-1])
        im.save(ruta)
        return im
    if avisa:
        avisa(spec)
    if spec.get("tipo") in ("dibujo", "pegatina"):
        png = genera_dibujo(spec)
    else:
        png = genera_patron(spec.get("prompt", ""), int(spec.get("seed", 1)),
                            int(spec.get("lado", 512)), ref_de(spec))
    im = Image.open(io.BytesIO(png)).convert("RGBA")
    im.save(ruta)
    return im


# --- variantes: cuatro semillas del mismo dibujo ------------------------------
# El azar de la semilla es la parte que no se controla con palabras. Antes solo se
# podia generar, mirar, cambiar el numero a mano y volver a esperar — el "genera y
# reza". Cuatro de golpe cuestan lo mismo por unidad y se elige VIENDOLAS.
#
# Las semillas van SEGUIDAS a proposito, no al azar: asi el contacto se puede
# volver a pedir y sale el mismo, la elegida se escribe en la receta y el PNG
# guardado la lleva dentro. Una semilla al azar que no se apunta es un dibujo que
# no se puede repetir.
def semillas_nuevas(desde, n=4):
    return [int(desde) + i for i in range(int(n))]


def miniatura_capa(k, lado=260):
    """Una capa del cache en pequeno, sobre TABLERO.

    El tablero no es decoracion: lo que se cachea es RGBA con la figura recortada,
    y sobre un fondo liso una zona transparente y una zona de ese mismo color se
    ven igual. Sin tablero, un recorte que salio mal parece bueno.
    """
    r = os.path.join(CACHE, str(k or "") + ".png")
    if not os.path.exists(r):
        return None
    im = Image.open(r).convert("RGBA")
    im.thumbnail((int(lado), int(lado)))
    c = 16
    fila, col = np.indices((im.height, im.width))
    tab = np.where(((fila // c + col // c) % 2)[:, :, None],
                   np.array([58, 63, 70, 255], np.uint8),
                   np.array([44, 48, 54, 255], np.uint8)).astype(np.uint8)
    fondo = Image.fromarray(tab, "RGBA")
    fondo.alpha_composite(im)
    b = io.BytesIO()
    fondo.convert("RGB").save(b, "PNG")
    return b.getvalue()


def recorta_al_dibujo(fig):
    """Al contorno real. Lo que devuelve RMBG es un lienzo de 1024 con la figura
    donde le toco y transparente alrededor; escalando el lienzo entero, el margen
    vacio se lleva el sitio y el dibujo sale pequeno sin que nada lo cante.
    `getbbox` sobre el canal ALFA, no sobre la imagen: en RGBA un pixel invisible
    con color cuenta y el recorte se queda igual de grande."""
    caja = fig.getchannel("A").getbbox()
    return fig.crop(caja) if caja else fig


# --- texto: con FUENTE, no con el modelo -------------------------------------
# SDXL NO SABE ESCRIBIR. Medido: pidiendole "round racing decal, number 1"
# devolvio un circulo estupendo con letras inventadas dentro, y el numero sin
# parecerse a un 1. En un dorsal de carreras eso no es un detalle: es justo lo que
# se queria. Asi que el texto se DIBUJA con una fuente —nitido, legible,
# instantaneo y sin tarjeta— y al modelo se le deja lo que si sabe hacer.
#
# FUENTES lleva SOLO las que existen en disco: nombre en la receta -> fichero. Se
# buscan en la carpeta de fuentes de Windows y en las de Linux y macOS. Si no hay
# ninguna, el texto sale con la que trae Pillow: nunca falla por falta de fuente.
_WIN_FUENTES = os.path.join(os.environ.get("WINDIR") or os.environ.get("SystemRoot")
                            or "C:" + os.sep + "Windows", "Fonts")
_OTRAS_FUENTES = ["/usr/share/fonts", "/usr/local/share/fonts",
                  os.path.expanduser("~/.fonts"), os.path.expanduser("~/.local/share/fonts"),
                  "/Library/Fonts", "/System/Library/Fonts",
                  "/System/Library/Fonts/Supplemental"]
_INDICE = {}


def _indice_fuentes():
    """{nombre de fichero en minusculas: ruta} de las carpetas de fuentes. Una vez."""
    if not _INDICE:
        _INDICE["_hecho"] = ""
        if os.path.isdir(_WIN_FUENTES):
            for f in os.listdir(_WIN_FUENTES):
                _INDICE.setdefault(f.lower(), os.path.join(_WIN_FUENTES, f))
        for base in _OTRAS_FUENTES:
            if not os.path.isdir(base):
                continue
            for d, _s, fs in os.walk(base):
                for f in fs:
                    _INDICE.setdefault(f.lower(), os.path.join(d, f))
    return _INDICE


def _busca_fuente(nombres):
    """La primera de esas fuentes que exista, o None."""
    ix = _indice_fuentes()
    for n in nombres:
        r = ix.get(n.lower())
        if r:
            return r
    return None


# las cuatro de serie, con su fichero en Windows y sus equivalentes en otros sistemas
_DE_SERIE = {
    "impact": ["impact.ttf"],
    "gorda": ["ariblk.ttf", "Arial Black.ttf", "Arial_Black.ttf"],
    "negrita": ["arialbd.ttf", "Arial Bold.ttf", "Arial_Bold.ttf", "DejaVuSans-Bold.ttf"],
    "estrecha": ["bahnschrift.ttf", "DejaVuSansCondensed-Bold.ttf"],
}
FUENTES = {}
for _k, _ns in _DE_SERIE.items():
    _r = _busca_fuente(_ns)
    if _r:
        FUENTES[_k] = _r


def ruta_fuente(nombre=None):
    """La fuente pedida si existe; si no, la primera de reserva; None si no hay ninguna
    (entonces `fuente` usa la de Pillow)."""
    if nombre and nombre in FUENTES:
        return FUENTES[nombre]
    for k in ("impact", "negrita", "gorda", "estrecha"):
        if k in FUENTES:
            return FUENTES[k]
    return FUENTES[sorted(FUENTES)[0]] if FUENTES else None


def fuente(ruta, tam):
    """La fuente a ese cuerpo. Sin ruta, la escalable que trae Pillow."""
    from PIL import ImageFont
    if ruta:
        return ImageFont.truetype(ruta, tam)
    return ImageFont.load_default(size=tam)


def dibuja_texto(p):
    """Pegatina de texto: letras con contorno, y un disco detras si se pide."""
    from PIL import ImageDraw
    txt = (p.get("texto") or "").strip() or "1"
    lado = 1024
    _pedida = p.get("fuente") or "impact"
    ruta = FUENTES.get(_pedida)
    if not ruta:
        # NO CALLARSE. Una fuente que no existe caia en la de reserva en silencio, y
        # no habia forma de enterarse mirando el wrap.
        ruta = ruta_fuente(None)
        print("[motor] fuente %r no disponible: uso %s. Las que hay: %s"
              % (_pedida, os.path.basename(ruta) if ruta else "la de Pillow",
                 ", ".join(sorted(FUENTES)) or "ninguna"), flush=True)
    im = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if p.get("disco"):
        r = lado // 2 - 6
        d.ellipse((lado // 2 - r, lado // 2 - r, lado // 2 + r, lado // 2 + r),
                  fill=color(p.get("color_disco"), (255, 255, 255)) + (255,),
                  outline=color(p.get("color_contorno"), (16, 16, 16)) + (255,),
                  width=max(4, lado // 26))
    # el cuerpo de la fuente se BUSCA, no se calcula: cada familia mide distinto y
    # una cuenta a ojo deja el texto o minusculo o saliendose del disco
    caja_max = lado * (0.60 if p.get("disco") else 0.92)
    tam, fnt = 20, fuente(ruta, 20)
    while tam < 900:
        prueba = fuente(ruta, tam + 10)
        b = d.textbbox((0, 0), txt, font=prueba, stroke_width=max(2, (tam + 10) // 20))
        if (b[2] - b[0]) > caja_max or (b[3] - b[1]) > caja_max:
            break
        tam, fnt = tam + 10, prueba
    d.text((lado // 2, lado // 2), txt, font=fnt, anchor="mm",
           fill=color(p.get("color_texto"), (16, 16, 16)) + (255,),
           stroke_width=max(2, tam // 20),
           stroke_fill=color(p.get("color_contorno"), (255, 255, 255)) + (255,))
    return im


# --- composicion --------------------------------------------------------------
def _rampa(tam, angulo=90):
    """El recorrido 0..1 del degradado sobre `tam`, en la direccion `angulo`.

    Se saca aparte porque lo usan los dos degradados —el de dos colores con
    reparto y el de varias paradas— y una segunda copia de esta cuenta acabaria
    discrepando el dia que se toque el sentido de los angulos.
    """
    w, h = tam
    a = np.deg2rad(float(angulo))
    yy, xx = np.mgrid[0:h, 0:w]
    t = xx * np.cos(a) + yy * np.sin(a)
    return (t - t.min()) / max(1e-6, (t.max() - t.min()))


def _degradado(tam, c1, c2, angulo=90, reparto=0.5, paradas=None):
    """El degradado de c1 a c2, y `reparto` dice CUANTO ocupa cada uno.

    Con 50/50 es el degradado de siempre; con 25/75 el primer color solo ocupa un
    25 %. `reparto` es donde cae la mitad de la mezcla: con 0,25, a un cuarto del
    recorrido ya se esta en el punto medio, asi que el primer color manda solo en
    ese primer cuarto y el segundo en los tres restantes.

    Son DOS RECTAS que se juntan en (reparto, 0,5). Y con 0,5 sale la IDENTIDAD
    exacta, no una aproximacion: eso es lo que hace que un wrap ya guardado, que
    no lleva `reparto`, salga pixel a pixel como antes.

    `paradas` es LO DE MAS DE DOS COLORES: una lista de [posicion,
    color] con la posicion entre 0 y 1. Cuando viene, MANDA ELLA y `c1`/`c2`/
    `reparto` se ignoran — con dos paradas en 0 y 1 sale exactamente el degradado
    de siempre, asi que no hacen falta dos caminos que mantener.

    Se interpola con `np.interp` canal a canal. Escribir la mezcla a mano por
    tramos es lo mismo con mas sitios donde equivocarse, y ademas `interp` ya
    trata bien los extremos: antes de la primera parada manda su color, y despues
    de la ultima el suyo.
    """
    t = _rampa(tam, angulo)
    ps = [p for p in (paradas or []) if p and len(p) >= 2]
    if len(ps) >= 2:
        ps = sorted(ps, key=lambda p: float(p[0]))
        pos = np.array([min(1.0, max(0.0, float(p[0]))) for p in ps], np.float32)
        cols = np.array([color(p[1], (0, 0, 0)) for p in ps], np.float32)
        arr = np.stack([np.interp(t, pos, cols[:, k]) for k in range(3)], -1)
        return Image.fromarray(arr.astype(np.uint8), "RGB").convert("RGBA")
    p = min(0.95, max(0.05, float(reparto)))
    if abs(p - 0.5) > 1e-9:
        t = np.where(t <= p, t / (2.0 * p), 0.5 + (t - p) / (2.0 * (1.0 - p)))
    c1, c2 = np.array(c1, np.float32), np.array(c2, np.float32)
    arr = (c1[None, None] * (1 - t[..., None]) + c2[None, None] * t[..., None])
    return Image.fromarray(arr.astype(np.uint8), "RGB").convert("RGBA")


def _tinta(fig, spec):
    """EL DEGRADADO DENTRO DE UNA CAPA: que la propia letra o la propia forma vaya
    de un color a otro, como las formas con degradado de los editores de librea.

    Se hace con el ALFA que ya tiene la figura: se pinta un degradado del tamano de la figura y se le pone ESE alfa,
    asi que el color cambia y el recorte no se toca. Repintar la figura de otro
    color habria perdido el borde suave del recorte.

    Va DESPUES de escalar y ANTES de girar, como todo lo que es sobre el dibujo:
    si fuera despues de girar, la direccion del degradado seria respecto al mapa y
    no respecto a la figura, y en cada panel saldria hacia un lado.
    """
    g = (spec or {}).get("tinte")
    if not g:
        return fig
    paradas = g.get("paradas") or []
    if len(paradas) < 2:
        return fig
    deg = _degradado(fig.size, (0, 0, 0), (255, 255, 255),
                     g.get("angulo", 90), 0.5, paradas)
    deg.putalpha(fig.getchannel("A"))
    return deg


# --- LAS CAPAS ----------------------------------------------------------------
# Que un cambio afecte a una capa y no pise las pegatinas de una capa superior:
# 2 o 3 capas que actuan como alturas, la base es la 1 y encima la 2, y asi.
#
# Antes habia DOS capas y estaban implicitas: los paneles primero y las pegatinas
# encima, siempre. O sea que un dibujo de panel no podia ir por encima de una
# pegatina ni una pegatina por debajo de un panel, y no habia forma de decirlo.
#
# Ahora cada zona y cada pegatina llevan `capa` (1, 2 o 3) y se componen POR
# ALTURAS: primero todo lo de la 1, luego todo lo de la 2, luego la 3. Dentro de
# una altura sigue mandando la regla de siempre — paneles y despues pegatinas.
#
# LOS DEFECTOS SON LOS DE ANTES A PROPOSITO: zona 1, pegatina 2. Un wrap guardado
# no lleva `capa` en ninguna parte y tiene que salir exactamente igual, asi que el
# valor por omision no puede ser una eleccion nueva.
CAPAS = 3


def nivel_de(spec, porDefecto=1):
    """La capa de un spec, acotada a 1..CAPAS. Se llama `nivel` por dentro porque
    `capa` ya es la funcion del cache de imagenes generadas — dos cosas con el
    mismo nombre en el mismo fichero es como se cuela un fallo tonto."""
    try:
        return max(1, min(CAPAS, int((spec or {}).get("capa", porDefecto))))
    except (TypeError, ValueError):
        return porDefecto


def _cubre(im, tam):
    """Escala conservando proporcion hasta CUBRIR y recorta el sobrante."""
    w, h = tam
    e = max(w / im.width, h / im.height)
    im = im.resize((max(1, int(im.width * e)), max(1, int(im.height * e))), Image.LANCZOS)
    x = (im.width - w) // 2
    y = (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


def imagen_propia(spec):
    """La imagen que ha puesto EL: un PNG o un JPG, tal cual, sin modelo.

    Es la salida para todo lo que el modelo no sabe hacer —un logo de verdad, un
    escudo, un dibujo propio— y ademas no gasta tarjeta ni tiene azar: sale igual
    siempre. Se guarda en `refs/` por el hash de su contenido, igual que la foto
    de referencia, asi que la receta solo lleva la clave.
    """
    import referencia
    r = referencia.ruta_de((spec or {}).get("img"))
    if not r:
        raise RuntimeError("la imagen %s no esta en refs/: guardala con "
                           "`referencia.guarda` o desde el visor" % (spec or {}).get("img"))
    return Image.open(r).convert("RGBA")


def pinta_zona(spec, tam, fondo_global, avisa=None, mask=None, vacio=False):
    """El contenido de un panel, en su VISTA DERECHA (como se ve en el coche).

    `mask` es la silueta del panel, tambien en vista derecha. La necesitan los
    MOTIVOS, que se dibujan sobre el CONTORNO real de la pieza y no sobre un
    cuadrado: es lo que hace que los dientes caigan en el filo del paragolpes en
    vez de flotar en medio de el.

    `vacio` es para las CAPAS de arriba. Ahi «lo que hay debajo» no es el fondo
    del coche: es lo que ya esta pintado. Asi que el panel sale TRANSPARENTE y
    solo aporta lo que dibuja. Sin esto, un dibujo puesto en la capa 2 taparia con
    el fondo entero lo que hubiera en la 1 dentro de su silueta — justo lo que las
    capas existen para evitar.
    """
    tipo = (spec or {}).get("tipo", "heredar")
    base = None
    if tipo in ("heredar", "dibujo", "imagen", "motivo") and fondo_global is not None:
        base = _cubre(fondo_global, tam) if fondo_global.size != tam else fondo_global.copy()
    if tipo == "color":
        base = Image.new("RGBA", tam, color(spec.get("color"), (20, 20, 20)) + (255,))
    elif tipo == "degradado":
        base = _degradado(tam, color(spec.get("color"), (20, 20, 20)),
                          color(spec.get("color2"), (200, 200, 200)),
                          spec.get("angulo", 90), spec.get("reparto", 0.5),
                          spec.get("paradas"))
    elif tipo == "patron":
        base = _cubre(capa(spec, avisa).convert("RGBA"), tam)
    if base is None:
        base = Image.new("RGBA", tam,
                         (0, 0, 0, 0) if vacio else (20, 20, 20, 255))

    if tipo == "motivo" and mask is not None:
        # Aqui NO interviene el modelo: es geometria sobre el borde de la pieza.
        # Un modelo de imagen dibuja una boca con dientes, pero no la pone en el
        # coche como si fuera la boca del coche. Sobre el contorno real sale bien,
        # igual cada vez y sin gastar tarjeta.
        if spec.get("fondo") != "nada" and spec.get("color"):
            base = Image.new("RGBA", tam, color(spec["color"]) + (255,))
        if mask.size != tam:
            mask = mask.resize(tam, Image.NEAREST)
        base.alpha_composite(motivos.dibuja(mask, spec))

    if tipo in ("dibujo", "imagen"):
        # EL FONDO DEL PANEL ES OPCIONAL. Antes se pintaba siempre un color y eso
        # PISABA el degradado del coche: poner un dibujo en el morro obligaba a
        # elegirle un fondo. Con `fondo: "nada"` la figura se pega sobre lo que ya
        # hubiera —el degradado, el patron, el color heredado— que es lo que se
        # espera de una pegatina.
        if spec.get("fondo") != "nada" and spec.get("color"):
            base = Image.new("RGBA", tam, color(spec["color"]) + (255,))
        # generada o suya, a partir de aqui se COLOCA IGUAL. Un camino aparte para
        # la imagen propia seria un segundo sitio donde arreglar el mismo fallo, y
        # uno de los dos se quedaria sin arreglar.
        fig = recorta_al_dibujo(imagen_propia(spec) if tipo == "imagen"
                                else capa(spec, avisa))
        g = int(spec.get("giro", 0)) % 360
        if g:
            fig = fig.rotate(-g, expand=True, resample=Image.BICUBIC)
        # (los MOTIVOS se pintan mas arriba: no pasan por aqui porque no son una
        #  figura que se coloque, sino geometria atada al borde de la pieza)
        # `escala` 1.0 = lo mas grande que cabe. Y los dos encajes hacen falta: una
        # figura vertical en un panel apaisado —una puerta lo es, en el coche es
        # mas larga que alta— con "cabe" se queda a media altura, y con "llena" se
        # sale por arriba y abajo, que es justo lo que hacen los itasha reales.
        esc = max(0.05, float(spec.get("escala", 1.0)))
        junta = max if spec.get("encaje") == "llena" else min
        e = junta(tam[0] / fig.width, tam[1] / fig.height) * esc
        fig = fig.resize((max(1, int(fig.width * e)), max(1, int(fig.height * e))),
                         Image.LANCZOS)
        # dx/dy en % del panel, y en la vista derecha: "a la derecha" es a la
        # derecha EN EL COCHE, no en el mapa UV
        x = int((tam[0] - fig.width) / 2 + float(spec.get("dx", 0)) / 100.0 * tam[0])
        y = int((tam[1] - fig.height) / 2 + float(spec.get("dy", 0)) / 100.0 * tam[1])
        base.alpha_composite(fig, (x, y))
    return base


# --- LA PILA DE CAPAS ---------------------------------------------------------
# Los editores de librea de los juegos de coches apilan capas libres sobre el
# coche; aqui habia UNA cosa por panel mas las pegatinas.
#
# LA LISTA DE PEGATINAS YA ERA UNA PILA DE CAPAS: tiene orden, posicion, tamano y
# giro. Lo que le faltaba era lo que hace un editor de verdad — transparencia,
# modos de fusion, estirar, sesgar, espejo, ocultar y recortar a un panel. Asi que
# no se inventa una estructura nueva: se le anaden campos a esta.
#
# Y LA CLAVE DEL JSON SIGUE SIENDO `pegatinas`, a proposito. Renombrarla a `capas`
# habria dejado sin abrir todos los wraps ya guardados, que llevan la receta dentro
# del PNG. El nombre de fuera puede cambiar; el del fichero no.
#
# Cada campo nuevo vale por defecto lo que reproduce el comportamiento de antes, y
# solo se escribe cuando de verdad se ha movido.
FUSIONES = ("normal", "multiplicar", "pantalla", "superponer")


def _funde(out, fig, pos, modo="normal"):
    """Pega `fig` sobre `out` con el modo de fusion pedido.

    `normal` es el alpha_composite de siempre. De los otros el que importa es
    MULTIPLICAR: una forma negra encima RECORTA lo que hay debajo y una blanca lo
    conserva. Asi se hacen mascaras sin tener herramienta de recortar — sale gratis
    de tener el modo.

    La cuenta es la de PDF y CSS (Porter-Duff «over» sobre el color ya fundido). La
    version facil —mezclar y ya— agujerea el resultado en cuanto lo de debajo es
    transparente.
    """
    if modo not in FUSIONES or modo == "normal":
        out.alpha_composite(fig, pos)
        return out
    x, y = pos
    W, H = out.size
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(W, x + fig.width), min(H, y + fig.height)
    if x1 <= x0 or y1 <= y0:
        return out
    # SOLO EL TROZO QUE SE TOCA. Fundir el lienzo entero por una pegatina de 200 px
    # es 25 veces el trabajo para el mismo resultado.
    sub = np.asarray(out.crop((x0, y0, x1, y1))).astype(np.float32) / 255.0
    top = np.asarray(fig.crop((x0 - x, y0 - y, x1 - x, y1 - y))
                     ).astype(np.float32) / 255.0
    cb, ab = sub[:, :, :3], sub[:, :, 3:4]
    cs, asr = top[:, :, :3], top[:, :, 3:4]
    if modo == "multiplicar":
        m = cb * cs
    elif modo == "pantalla":
        m = 1.0 - (1.0 - cb) * (1.0 - cs)
    else:                                        # superponer
        m = np.where(cb <= 0.5, 2.0 * cb * cs, 1.0 - 2.0 * (1.0 - cb) * (1.0 - cs))
    mezcla = (1.0 - ab) * cs + ab * m            # sin nada debajo, la fusion no aplica
    ao = asr + ab * (1.0 - asr)
    co = asr * mezcla + ab * cb * (1.0 - asr)
    res = np.concatenate([co / np.maximum(ao, 1e-6), ao], 2)
    out.paste(Image.fromarray(np.clip(res * 255.0 + 0.5, 0, 255).astype(np.uint8),
                              "RGBA"), (x0, y0))
    return out


def _sesga(fig, gx, gy):
    """Inclina la figura: `gx` tumba las verticales (como la cursiva), `gy` las
    horizontales. En grados, acotado a 70 — a 90 la figura se estira al infinito y
    PIL devuelve un lienzo vacio sin decir nada.

    `Image.transform` pide la matriz INVERSA (de la salida a la entrada), que es al
    reves de como se piensa. Los dos sesgos van por separado: una sola matriz
    combinada es mas corta de escribir y mucho mas facil de equivocar.
    """
    import math
    for eje, g in (("x", gx), ("y", gy)):
        t = math.tan(math.radians(max(-70.0, min(70.0, float(g or 0)))))
        if abs(t) < 1e-6:
            continue
        w, h = fig.size
        if eje == "x":
            desp = max(0.0, -t * (h - 1))
            nw = int(math.ceil(w + abs(t) * (h - 1)))
            fig = fig.transform((max(1, nw), h), Image.AFFINE,
                                (1, -t, -desp, 0, 1, 0), resample=Image.BICUBIC)
        else:
            desp = max(0.0, -t * (w - 1))
            nh = int(math.ceil(h + abs(t) * (w - 1)))
            fig = fig.transform((w, max(1, nh)), Image.AFFINE,
                                (1, 0, 0, -t, 1, -desp), resample=Image.BICUBIC)
    return fig


def _alfa_de(fig, alfa):
    """Baja la transparencia de la capa entera. MULTIPLICA el canal que ya tiene,
    en vez de sustituirlo: si no, el borde suave de un recorte se volveria duro."""
    a = float(alfa)
    if a >= 0.999:
        return fig
    fig = fig.copy()
    fig.putalpha(fig.getchannel("A").point(
        lambda v: int(v * max(0.0, min(1.0, a)))))
    return fig


_rec_cache: dict = {}


def _recorte_de(recorta, lab, fichas, modelo=""):
    """La silueta de los paneles a los que se recorta una capa, en el lienzo.

    Es lo que convierte la pila de capas en «capas POR PANEL» sin cambiar nada mas:
    una capa recortada a la puerta izquierda no puede salirse de ella, y una sin
    recortar sigue flotando por todo el coche como hasta ahora.
    """
    slugs = tuple(sorted(set(recorta or [])))
    if not slugs:
        return None
    k = (modelo, slugs)
    if k not in _rec_cache:
        ids = [f["id"] for f in fichas if f["slug"] in set(slugs)]
        if not ids:
            return None
        _rec_cache[k] = Image.fromarray(
            (np.isin(lab, ids) * 255).astype(np.uint8), "L")
    return _rec_cache.get(k)


def _en_hoja(out, fig, p, h, lab, fichas, modelo):
    """Una pegatina colocada en centimetros del coche (`en`, `x_cm`, `y_cm`, `cm`).

    El orden de las transformaciones es el de siempre. Cambia el sitio donde se
    dibuja: en la vista del costado, no en la plantilla, asi que cruza las juntas sin
    salto y un giro de 10 grados son 10 grados en el coche. Ver `hoja.py`.
    """
    if p.get("espejo_x"):
        fig = fig.transpose(Image.FLIP_LEFT_RIGHT)
    if p.get("espejo_y"):
        fig = fig.transpose(Image.FLIP_TOP_BOTTOM)
    e = max(1.0, float(p.get("cm", 60))) * hoja.PX_CM / max(fig.width, fig.height)
    w = max(1, int(round(fig.width * e * max(0.05, float(p.get("ancho_pc", 100)) / 100.0))))
    a = max(1, int(round(fig.height * e * max(0.05, float(p.get("alto_pc", 100)) / 100.0))))
    fig = fig.resize((w, a), Image.LANCZOS)
    if p.get("sesgo_x") or p.get("sesgo_y"):
        fig = _sesga(fig, p.get("sesgo_x", 0), p.get("sesgo_y", 0))
    giro = float(p.get("giro", 0) or 0)
    if giro % 360:
        fig = fig.rotate(-giro, expand=True, resample=Image.BICUBIC)
    fig = _alfa_de(_tinta(fig, p), p.get("alfa", 1.0))
    capa_ = hoja.vuelca(fig, float(p.get("x_cm", 0)), float(p.get("y_cm", 0)), h,
                        p.get("recorta") or hoja.PROPIAS[h], modelo, lab, fichas)
    _funde(out, capa_, (0, 0), p.get("fusion", "normal"))


def pega_pegatinas(out, receta, lab, fichas, avisa=None, nivel=None):
    """La PILA DE CAPAS, en coordenadas del lienzo y en el orden de la lista.

    Se auto-orientan: al soltarlas se mira que panel hay debajo del centro y se
    aplica SU rotacion, para que la capa salga derecha EN EL COCHE aunque en el
    mapa UV se vea girada. Se desactiva con `auto: false`.

    Las de TEXTO no pasan por la tarjeta: se dibujan con una fuente porque SDXL no
    sabe escribir (ver `dibuja_texto`).

    `nivel` pega solo las de ESA altura. Con None van todas, que es como se
    llamaba antes de que existieran las alturas.

    EL ORDEN DE LAS TRANSFORMACIONES NO ES LIBRE, y equivocarlo no da error:
    espejo primero (es sobre el dibujo), luego el tamano, luego estirar, luego
    sesgar y por ultimo girar. Sesgar despues de girar inclina respecto al mundo y
    no respecto a la figura, que no es lo que se espera al mover el deslizador.
    """
    porid = {f["id"]: f for f in fichas}
    modelo = receta.get("modelo", "")
    for p in (receta.get("pegatinas") or []):
        if nivel is not None and nivel_de(p, 2) != nivel:
            continue
        if p.get("oculta"):
            continue
        if p.get("clase") == "texto":
            fig = recorta_al_dibujo(dibuja_texto(p))
        elif p.get("clase") == "forma":
            # LA BIBLIOTECA DE FORMAS. Va ANTES de mirar el prompt a proposito: una
            # capa puede arrastrar un prompt de cuando era un dibujo, y sin este
            # orden se generarian 15 s de tarjeta para algo que luego no se usa.
            # Mismo motivo por el que el texto y la imagen propia ya iban antes.
            fig = recorta_al_dibujo(formas.dibuja(p))
        elif p.get("clase") == "numero":
            fig = recorta_al_dibujo(formas.numero(p))
        elif p.get("clase") == "imagen" and p.get("img"):
            fig = recorta_al_dibujo(imagen_propia(p))     # la suya, tal cual, 0 s
        elif (p.get("prompt") or "").strip():
            fig = recorta_al_dibujo(capa(dict(p, tipo="pegatina"), avisa))
        else:
            continue

        if p.get("en"):
            if not hoja.hay(modelo):
                raise RuntimeError("«en: %s» pide la tabla hojas/%s.npz y este modelo no "
                                   "la tiene" % (p["en"], modelo))
            for h_, q in hoja.reparte(p):
                _en_hoja(out, fig, q, h_, lab, fichas, modelo)
            continue

        if p.get("espejo_x"):
            fig = fig.transpose(Image.FLIP_LEFT_RIGHT)
        if p.get("espejo_y"):
            fig = fig.transpose(Image.FLIP_TOP_BOTTOM)

        # `lado_px` sigue siendo EL LADO LARGO. No se cambia esa definicion aunque
        # ahora haya dos ejes: es la que llevan escrita todas las recetas guardadas.
        # Estirar va encima, en porcentaje, y a 100 no toca nada.
        lado_px = max(8, int(p.get("lado_px", 160)))
        e = lado_px / max(fig.width, fig.height)
        w = max(1, int(round(fig.width * e
                             * max(0.05, float(p.get("ancho_pc", 100)) / 100.0))))
        h = max(1, int(round(fig.height * e
                             * max(0.05, float(p.get("alto_pc", 100)) / 100.0))))
        fig = fig.resize((w, h), Image.LANCZOS)

        if p.get("sesgo_x") or p.get("sesgo_y"):
            fig = _sesga(fig, p.get("sesgo_x", 0), p.get("sesgo_y", 0))

        cx, cy = int(p.get("x", LADO // 2)), int(p.get("y", LADO // 2))
        giro = float(p.get("giro", 0))
        if p.get("auto", True) and 0 <= cy < lab.shape[0] and 0 <= cx < lab.shape[1]:
            f = porid.get(int(lab[cy, cx]))
            if f:
                giro += f["rot"]
        if giro % 360:
            fig = fig.rotate(-giro, expand=True, resample=Image.BICUBIC)

        # EL DEGRADADO DENTRO DE LA CAPA. Va aqui, despues de girar y antes del
        # alfa: si fuera antes de girar, la direccion seria la de la figura sin
        # colocar; y si fuera despues del alfa, el degradado pisaria la
        # transparencia que se acaba de poner.
        fig = _tinta(fig, p)

        fig = _alfa_de(fig, p.get("alfa", 1.0))
        pos = (cx - fig.width // 2, cy - fig.height // 2)

        rec = _recorte_de(p.get("recorta"), lab, fichas, modelo)
        # SI CRUZA UNA JUNTA, SIGUE RECTA. La pieza que hay debajo del centro sale como
        # siempre; las vecinas cogen su trozo de donde estan EN EL COCHE y no de donde
        # caen en la plantilla. Con `"cose": false` se queda como antes.
        cruza = (hoja.manda_en(cx, cy, p.get("recorta"), lab, fichas, modelo)
                 if p.get("cose", True) else None)
        if cruza:
            h_, manda, otras = cruza
            sigue = hoja.sigue(fig, pos, h_, manda, otras, modelo, lab, fichas)
            fuera = _recorte_de(otras, lab, fichas, modelo)
            caja = (max(0, pos[0]), max(0, pos[1]),
                    min(LADO, pos[0] + fig.width), min(LADO, pos[1] + fig.height))
            pisa = caja[2] > caja[0] and caja[3] > caja[1] and fuera.crop(caja).getbbox()
            if pisa or sigue is not None:
                from PIL import ImageChops
                entera = Image.new("RGBA", out.size, (0, 0, 0, 0))
                entera.alpha_composite(fig, pos)
                a = ImageChops.multiply(entera.getchannel("A"), ImageChops.invert(fuera))
                entera.putalpha(ImageChops.multiply(a, rec) if rec is not None else a)
                if sigue is not None:
                    entera.alpha_composite(sigue)
                _funde(out, entera, (0, 0), p.get("fusion", "normal"))
                continue
        if rec is not None:
            # el recorte va DESPUES de colocar, porque la silueta esta en el lienzo
            # y la figura acaba de aterrizar en el. Se monta la capa a tamano de
            # lienzo y se le multiplica el alfa por la silueta.
            from PIL import ImageChops
            entera = Image.new("RGBA", out.size, (0, 0, 0, 0))
            entera.alpha_composite(fig, pos)
            entera.putalpha(ImageChops.multiply(entera.getchannel("A"), rec))
            fig, pos = entera, (0, 0)

        _funde(out, fig, pos, p.get("fusion", "normal"))
    return out


def _zona_en_hoja(out, h, miembros, modelo, lab, fichas, avisa):
    """Un grupo de paneles que en el coche son una sola superficie. Ver `hoja.py`."""
    spec = miembros[0][1]
    slugs = [f["slug"] for f, _s in miembros]
    u0, v0, u1, v1 = hoja.caja_vista(h, slugs, modelo, lab, fichas)
    tam = (max(8, int(round((u1 - u0) * hoja.PX_CM))),
           max(8, int(round((v1 - v0) * hoja.PX_CM))))
    # de que lado cae el morro, como en la plantilla: 90 izquierda, 270 derecha
    rot = {"costado_izq": 90, "costado_der": 270, "frente": 180}.get(h, 0)
    propio = spec
    if spec.get("tipo") == "motivo":
        propio = dict(spec, rot=rot)
    elif spec.get("tipo") == "degradado" and spec.get("desde") in ("morro", "cola"):
        a = {0: 90, 90: 0, 180: 270, 270: 180}[rot]
        propio = dict(spec, angulo=(a + 180) % 360 if spec["desde"] == "cola" else a)
    # sin fondo: lo de debajo ya esta en `out`, y el corte a la pieza lo hace la hoja
    cont = pinta_zona(propio, tam, None, avisa, Image.new("L", tam, 255), vacio=True)
    out.alpha_composite(hoja.vuelca(cont, (u0 + u1) / 2.0, (v0 + v1) / 2.0, h, slugs,
                                    modelo, lab, fichas))


def compone(receta: dict, avisa=None) -> Image.Image:
    """Receta -> PNG RGBA de 1024, listo para el USB."""
    modelo = receta.get("modelo", "model3")
    lab, fichas = zonas_de(modelo)
    plant = plantilla_de(modelo)

    fondo_spec = receta.get("fondo") or {"tipo": "color", "color": "#101820"}
    if fondo_spec.get("tipo") == "patron":
        fondo_global = _cubre(capa(fondo_spec, avisa), (LADO, LADO))
    elif fondo_spec.get("tipo") == "degradado":
        # el REPARTO y las PARADAS tambien aqui. Sin pasarlos en esta llamada, la
        # receta llevaba el numero y el fondo no movia un pixel: probar la interfaz
        # y `_degradado` por separado no lo ve, hay que probar el camino entero.
        fondo_global = _degradado((LADO, LADO), color(fondo_spec.get("color")),
                                  color(fondo_spec.get("color2"), (200, 200, 200)),
                                  fondo_spec.get("angulo", 90),
                                  fondo_spec.get("reparto", 0.5),
                                  fondo_spec.get("paradas"))
    else:
        fondo_global = Image.new("RGBA", (LADO, LADO),
                                 color(fondo_spec.get("color"), (16, 24, 32)) + (255,))

    out = fondo_global.copy()
    zonas = receta.get("zonas") or {}

    # UN DIBUJO PUEDE ABARCAR VARIOS PANELES, y eso es la diferencia entre pegar
    # una pegatina en cada puerta y un diseno de verdad. En un wrap real una sola
    # figura cruza la puerta delantera, la trasera y el faldon; con una figura por
    # panel salen tres recortes y no se parece en nada.
    # Las zonas con el mismo `grupo` se componen como UNA superficie: caja
    # envolvente, un solo dibujo encima, y luego cada panel se queda su trozo.
    # Solo se agrupan paneles con la MISMA rotacion — juntar un capo (180) con una
    # puerta (90) daria una figura girada a medias, asi que los que no casan van
    # sueltos en vez de salir torcidos sin avisar.
    #
    # Y VALE IGUAL PARA LOS MOTIVOS, que es lo que hace que una franja CRUCE la
    # puerta delantera, la trasera y el faldon en linea recta. Panel a panel cada
    # trozo se dibuja centrado en SU caja: salen tres franjas desalineadas en vez
    # de una. Juntando las cajas se dibuja UNA VEZ sobre la superficie entera y
    # cada panel se queda con su parte.
    #
    # Y PARA EL DEGRADADO, que es lo mismo un paso mas abajo: con varias piezas
    # elegidas, el degradado empieza en una y sigue en la siguiente. Sin agrupar,
    # cada panel recorre el degradado ENTERO por su cuenta: dos puertas seguidas
    # van de claro a oscuro dos veces, con un escalon en la junta. Agrupadas, el
    # degradado se calcula UNA vez sobre la superficie entera.
    #
    # Y LA CAPA ENTRA EN LA CLAVE DEL LOTE. Dos paneles solo se unen si estan en
    # la misma altura: uno en la 1 y otro en la 2 no son una superficie, son dos
    # cosas a distinta altura, y juntarlos las mezclaria.
    lotes = {}
    for f in fichas:
        spec = zonas.get(f["slug"]) or {"tipo": "heredar"}
        g = (spec.get("grupo")
             if spec.get("tipo") in ("dibujo", "motivo", "degradado") else None)
        n = nivel_de(spec, 1)
        k = ("g:%s" % g, f["rot"], n) if g else ("z:%s" % f["slug"], f["rot"], n)
        lotes.setdefault(k, []).append((f, spec))

    # LAS ALTURAS, en orden. Solo se recorren las que existen de verdad, asi que
    # un wrap de siempre hace exactamente dos pasadas —zonas en la 1, pegatinas en
    # la 2— y el resultado es el de antes.
    pegs = receta.get("pegatinas") or []
    alturas = sorted(set([k[2] for k in lotes] + [nivel_de(p, 2) for p in pegs]))

    # UN GRUPO QUE CRUZA JUNTAS SE DIBUJA EN LA HOJA DEL COSTADO, no en la caja que
    # hacen las piezas en la plantilla: alli estan corridas, y la franja o el degradado
    # daban un salto en cada puerta. La aleta entra tambien, que antes se quedaba fuera
    # por llevar otra rotacion. El filete y los dientes no: siguen el contorno de CADA
    # pieza, que es justo lo que se les pide.
    en_hoja, enteros, caja_de = [], {}, {}
    if hoja.hay(modelo):
        for (k_, r, n), miembros in lotes.items():
            if k_.startswith("g:"):
                enteros.setdefault((k_, n), []).extend(miembros)
                caja_de[(k_, r, n)] = [m[0]["caja"] for m in miembros]
    for (k_, n), miembros in enteros.items():
        spec = miembros[0][1]
        if (spec.get("tipo") == "motivo"
                and spec.get("motivo") not in ("franja", "tramado", "llamas")):
            continue
        for h_, ss in hoja.hojas_de_grupo(modelo, [f["slug"] for f, _s in miembros]):
            en_hoja.append((h_, n, [m for m in miembros if m[0]["slug"] in ss]))
            for c in [c for c in lotes if c[0] == k_ and c[2] == n]:
                lotes[c] = [m for m in lotes[c] if m[0]["slug"] not in ss]
    lotes = {c: ms for c, ms in lotes.items() if ms}

    for altura in alturas:
        for h_, n, miembros in en_hoja:
            if n == altura:
                _zona_en_hoja(out, h_, miembros, modelo, lab, fichas, avisa)
        for (_k, rot, n), miembros in lotes.items():
            if n != altura:
                continue
            spec = miembros[0][1]
            # si parte del grupo se fue a la hoja, lo que queda conserva su caja
            cajas = caja_de.get((_k, rot, n)) or [m[0]["caja"] for m in miembros]
            x0 = min(c[0] for c in cajas)
            y0 = min(c[1] for c in cajas)
            x1 = max(c[2] for c in cajas)
            y1 = max(c[3] for c in cajas)
            w, h = x1 - x0, y1 - y0
            rot = int(rot) % 360
            # vista derecha: con 90/270 el alto y el ancho se cambian
            tam = (h, w) if rot in (90, 270) else (w, h)
            # EN LA CAPA 1 «lo que hay debajo» es el fondo del coche; de la 2 para
            # arriba es lo que ya esta pintado, y por eso NO se pasa el fondo: el
            # panel sale transparente y solo aporta lo suyo.
            trozo_global = (fondo_global.crop((x0, y0, x1, y1))
                            if altura == 1 else None)
            dentro = np.isin(lab[y0:y1, x0:x1], [m[0]["id"] for m in miembros])
            silueta = Image.fromarray((dentro * 255).astype(np.uint8), "L")
            silueta_v = silueta
            if rot:
                silueta_v = silueta.rotate(rot, expand=True, resample=Image.NEAREST)
                if trozo_global is not None:
                    trozo_global = trozo_global.rotate(rot, expand=True,
                                                       resample=Image.BICUBIC)
            # LO QUE DEPENDE DEL MAPA se resuelve aqui y viaja en una COPIA del
            # spec, nunca en la receta: la rotacion del panel es un dato del mapa,
            # no del diseno. Dos cosas la necesitan.
            #
            # 1) LOS MOTIVOS, para saber de que lado cae el morro ("llamas desde
            #    el morro"): el motivo no sabe donde esta el coche, la rotacion si.
            #
            # 2) EL DEGRADADO pedido POR DIRECCION en vez de por angulo. "Del
            #    morro a la cola" es el angulo 0 en el costado izquierdo y el 180
            #    en el derecho, porque los dos costados son espejo; en el capo es
            #    270 y en el porton 90. Sin esto, "de morro a cola" habria que
            #    ajustarlo a mano en cada panel y saldria al reves en medio coche.
            #
            #    El angulo se cuenta en la VISTA DERECHA del panel, como en
            #    `_degradado`: 0 = de izquierda a derecha, 90 = de arriba abajo. El
            #    mapa de abajo es el mismo `motivos.LADO_MORRO`, pero en grados.
            propio = spec
            if spec.get("tipo") == "motivo":
                propio = dict(spec, rot=rot)
            elif (spec.get("tipo") == "degradado"
                  and spec.get("desde") in ("morro", "cola")):
                a = {0: 90, 90: 0, 180: 270, 270: 180}.get(rot, 90)
                if spec["desde"] == "cola":
                    a = (a + 180) % 360
                propio = dict(spec, angulo=a)
            cont = pinta_zona(propio, tam, trozo_global, avisa, silueta_v,
                              vacio=(altura > 1))
            if rot:
                cont = cont.rotate(-rot, expand=True, resample=Image.BICUBIC)
            if cont.size != (w, h):
                cont = cont.resize((w, h), Image.LANCZOS)
            # el alfa del panel Y la silueta de la pieza, multiplicados. Con
            # `paste` mandaba solo la silueta y lo transparente de una capa de
            # arriba habria borrado lo de abajo. Comprobado que en la capa 1 sale
            # PIXEL A PIXEL como con `paste`: 0 de 1.048.576 distintos.
            from PIL import ImageChops
            cont.putalpha(ImageChops.multiply(cont.getchannel("A"), silueta))
            out.alpha_composite(cont, (x0, y0))

        out = pega_pegatinas(out, receta, lab, fichas, avisa, altura)

    # el alfa manda: fuera de la silueta, transparente. Sin esto el Paint Shop
    # pinta el coche entero. Y va AL FINAL, despues de las pegatinas: asi una
    # pegatina que sobresalga del coche se recorta sola en vez de ensuciar el alfa.
    if plant.size != out.size:
        plant = plant.resize(out.size, Image.NEAREST)
    out.putalpha(plant)
    return out


# --- la receta viaja dentro del PNG ------------------------------------------
def guarda(im: Image.Image, receta: dict, ruta: str) -> str:
    info = PngImagePlugin.PngInfo()
    info.add_text("wrap_receta", json.dumps(receta, ensure_ascii=False))
    im.save(ruta, pnginfo=info)
    return ruta


def lee_receta(ruta: str):
    """La receta de un PNG hecho aqui, o None si es de otro sitio."""
    try:
        with Image.open(ruta) as im:
            t = (im.info or {}).get("wrap_receta")
        return json.loads(t) if t else None
    except Exception:
        return None


# --- LA BIBLIOTECA DE FORMAS, enganchada AL FINAL ----------------------------
# `formas` se importa AQUI ABAJO y no arriba con `motivos`, y no es capricho:
# `formas.numero()` necesita `motor.FUENTES`. Importandolo arriba, `formas` se
# cargaria cuando `motor` esta a medio construir y `FUENTES` todavia no existe.
# Abajo no hay ciclo —cuando `pega_pegatinas` corre, el modulo ya esta entero— y
# ademas se puede EXTENDER la tabla de fuentes desde aqui, que es lo que sigue.
import formas                              # noqa: E402,F401

# MAS TIPOGRAFIAS DEL SISTEMA. SOLO SE ANADEN LAS QUE EXISTEN EN DISCO. Una
# entrada que apunta a un fichero ausente no falla al ofrecerla en una lista: falla
# al dibujar, y para entonces ya se ha elegido. Se comprueba una vez al arrancar.
_MAS_FUENTES = {
    "condensada": ["arialnb.ttf", "Arial Narrow Bold.ttf"],
    "romana": ["timesbd.ttf", "Times New Roman Bold.ttf", "DejaVuSerif-Bold.ttf"],
    "maquina": ["consolab.ttf", "DejaVuSansMono-Bold.ttf"],
    "redonda": ["segoeuib.ttf"],
    "manuscrita": ["segoesc.ttf"],
    "estencil": ["stencil.ttf"],
    "gotica": ["OLDENGL.TTF"],
    "futurista": ["BAUHS93.TTF"],
    # para japones, coreano y chino: las de arriba no tienen ni un glifo CJK
    "japonesa": ["YuGothB.ttc"],
    "japonesa_fina": ["msgothic.ttc"],
    "coreana": ["malgunbd.ttf"],
    "china": ["msyh.ttc"],
}
for _k, _ns in _MAS_FUENTES.items():
    _r = _busca_fuente(_ns)
    if _r:
        FUENTES[_k] = _r

# --- LAS QUE PONE CADA UNO ------------------------------------------------------
# La carpeta `fuentes/` (o la de WRAP_FUENTES) admite cualquier .ttf u .otf. El
# nombre del fichero ES el nombre de la fuente en la receta: `grafiti.ttf` se pide
# como `grafiti`. Anadir una es dejarla en la carpeta. Mandan sobre las del sistema.
_CARPETA_FUENTES = config.FUENTES
if os.path.isdir(_CARPETA_FUENTES):
    for _f in sorted(os.listdir(_CARPETA_FUENTES)):
        if _f.lower().endswith((".ttf", ".otf")):
            FUENTES[os.path.splitext(_f)[0].lower()] = os.path.join(_CARPETA_FUENTES, _f)
