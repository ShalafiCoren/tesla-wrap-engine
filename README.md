# tesla-wrap-engine

Make vinyl wrap designs for the 3D car preview of a Tesla (Toybox → Paint Shop → Wraps)
from a small JSON recipe, panel by panel, with a 3D viewer in the browser.

> Tesla, Model 3 and Paint Shop are named here only to describe compatibility. This
> project is not affiliated with, endorsed by or sponsored by Tesla, Inc.

## What it does

- Turns a **recipe** (JSON) into the PNG that the car reads: 1024 × 1024, RGBA,
  transparent outside the car silhouette.
- Works **panel by panel**: hood, doors, fenders, bumpers. Each panel gets a color, a
  gradient, a motif (shark teeth, stripes, flames, carbon weave, chevrons), your own
  image or a generated drawing.
- Turns each panel as the template turns it, so a drawing is upright on the car and
  "move it right" means right on the car.
- Puts **stickers** on top: 24 vector shapes, race numbers, text with any font, your own
  images. You place them in template pixels, or in centimetres on the car with
  `"en": "costados"`, which mirrors the design on both sides.
- Can make a design **cross the door gaps without a jump** with a crossing table
  (`hojas/<model>.npz`, see `hoja.py`). The table comes only for the demo car.
- Writes the recipe **inside the PNG** (text chunk `wrap_receta`), so the file you copy
  to the USB drive is also the file you open again to change it.
- Makes a **material map** (metallic, roughness, effect) for finishes such as gloss,
  satin, matte, metallic, pearl, chrome, brushed metal, carbon and glitter.
- Serves a **3D viewer** (`visor.py` + `visor3d.html`, WebGL2) that projects the wrap on
  a car mesh, piece by piece. You can move each piece rectangle with sliders and save it.
- Optional: generated drawings and patterns through a ComfyUI server (SDXL), and
  translation of Spanish prompts through any OpenAI-compatible server.

## Why it is useful

- A recipe is a few lines of text. To change one door, you change one line, and the
  PNG is made again in a fraction of a second.
- Shapes, numbers and text are drawn with code and fonts, not by an image model: they
  come out the same every time and they are sharp.
- `componer.py` tells you when a file breaks the limits of the car: 30 characters for
  the file name and 1 MB for the file.
- The demo car lets you try everything without any download.

## Requirements

- Python 3 with `numpy` and `Pillow` 10.1 or newer. Tested with Python 3.12.10,
  numpy 2.5.1 and Pillow 12.2.0 on Windows 11.
- A browser with WebGL2, for the 3D viewer.
- Optional:
  - the template of your car (see below);
  - Blender, to export a mesh of your car for the 3D viewer (`malla3d.py`);
  - ComfyUI with an SDXL checkpoint, for generated drawings (`tipo` `dibujo` or
    `patron`, or stickers with a `prompt`);
  - an OpenAI-compatible server, to translate Spanish prompts to English.

## Installation

    git clone <this repository>
    cd tesla-wrap-engine
    pip install -r requirements.txt
    python crea_demo.py --mira

The last command checks that the demo files on disk are the ones the code makes.

### Car templates

The templates of the real cars do not come with this project. Download the template of
your car from <https://github.com/teslamotors/custom-wraps>, save it in `plantillas/`
with the name in the table, and make its panel map:

| model id | car | file name |
|---|---|---|
| `model3` | Model 3 (before the 2024 update) | `plantilla_model3.png` |
| `model3_2024_sp` | Model 3 2024+ Standard and Premium | `plantilla_model3_2024_sp.png` |
| `model3_2024_perf` | Model 3 2024+ Performance | `plantilla_model3_2024_perf.png` |
| `demo` | invented car, included | `plantilla_demo.png` |

    python zonas.py --modelo model3_2024_sp

`zonas.py` names the panels by position and size. If the template does not match the
panel table of the model, it stops and writes nothing. More in `plantillas/README.md`.

### Configuration

Every path and server comes from an environment variable with a default. Without any
variable, everything lives in this folder and nothing is generated with AI.
`python config.py` prints what it found.

| variable | what | default |
|---|---|---|
| `WRAP_PLANTILLAS` | car templates | `./plantillas` |
| `WRAP_ZONAS` | panel maps | `./zonas` |
| `WRAP_HOJAS` | crossing tables | `./hojas` |
| `WRAP_MALLA` | 3D meshes and saved piece rectangles | `./malla` |
| `WRAP_CACHE` | generated drawings | `./capas` |
| `WRAP_REFS` | your own images, sketches and masks | `./refs` |
| `WRAP_FUENTES` | extra fonts | `./fuentes` |
| `WRAP_COMFY_URL` | ComfyUI server | `http://127.0.0.1:8188` |
| `WRAP_COMFY_DIR` | portable ComfyUI folder, to start it when needed | empty: never started |
| `WRAP_CKPT` | SDXL checkpoint name in ComfyUI | `sd_xl_base_1.0.safetensors` |
| `WRAP_LLM_URL` | OpenAI-compatible server for prompt translation | empty: no translation |
| `WRAP_LLM_MODEL` | model name sent to that server | `local-model` |

If the engine starts ComfyUI itself, it stops that process (by its PID) when asked.
It never stops a ComfyUI that was already running.

## Usage

### Make a wrap

    python componer.py recetas/ejemplo.json                 # -> salidas/ejemplo.png
    python componer.py recetas/ejemplo.json mi_wrap.png     # to that file
    python componer.py recetas/ejemplo.json --material      # and the material map
    python componer.py mi_wrap.png otro.png                 # again, from the recipe inside the PNG

`recetas/ejemplo.json` is for the demo car and works at once.
`recetas/ejemplo_model3.json` needs `plantilla_model3_2024_sp.png` and its panel map.

To use it in the car: copy the PNG to a folder named `Wraps` at the root of a USB drive
(exFAT), plug it in the car and open Toybox → Paint Shop → Wraps.

### The recipe

```json
{
  "modelo": "demo",
  "fondo": {"tipo": "degradado", "color": "#0b1f3a", "color2": "#0e6e74", "angulo": 90},
  "zonas": {
    "capo": {"tipo": "color", "color": "#f2a007"},
    "puerta_del_izq": {"tipo": "degradado", "color": "#f2a007", "color2": "#d6371e",
                       "desde": "morro", "grupo": "costado_izq"}
  },
  "pegatinas": [
    {"clase": "forma", "figura": "estrella", "color": "#ffffff",
     "en": "costados", "x_cm": 180, "y_cm": 82, "cm": 26},
    {"clase": "numero", "texto": "7", "x": 512, "y": 242, "lado_px": 150}
  ]
}
```

| key | what |
|---|---|
| `modelo` | model id: `demo`, `model3`, `model3_2024_sp`, `model3_2024_perf` |
| `fondo` | what fills every panel without its own entry: `color`, `degradado` or `patron` |
| `zonas` | one entry per panel name (`capo`, `morro`, `puerta_del_izq`, `porton`…; `python zonas.py --modelo X` lists them) |
| `tipo` of a panel | `color`, `degradado` (`color`/`color2`/`angulo`, or `paradas`; `desde: morro`), `motivo` (`dientes`, `franja`, `filete`, `llamas`, `tramado`, `chevron`), `imagen` (your image, `img`), `dibujo` and `patron` (ComfyUI) |
| `grupo` | panels with the same group are drawn as one surface |
| `pegatinas` | stickers on top of everything, in order |
| `clase` of a sticker | `forma` (`figura`: `circulo`, `estrella`, `rectangulo`, `damero`, `flecha`… 24 in `formas.py`), `numero`, `texto` (`fuente`, `disco`), `imagen`; or a `prompt` for ComfyUI |
| where | `x`, `y`, `lado_px`, `giro` in template pixels (turned by the panel under the centre), or `en` + `x_cm`, `y_cm`, `cm` in centimetres on the car (needs a crossing table) |
| more | `capa` (1 to 3), `fusion` (`normal`, `multiplicar`, `pantalla`, `superponer`), `alfa`, `recorta` (limit to some panels), `acabado` (`brillante`, `mate`, `cromo`…) |

Keys and code comments are in Spanish. The full detail is in the docstrings of
`motor.py`, `hoja.py`, `formas.py`, `motivos.py` and `acabado.py`.

Your own images go to `refs/` by the hash of their content. Upload them in the 3D viewer,
or from Python: `import referencia; clave = referencia.guarda(open("logo.png", "rb").read())`,
then use `{"clase": "imagen", "img": clave, ...}`.

### The 3D viewer

    python visor.py recetas/ejemplo.json            # prints http://127.0.0.1:8807/
    python visor.py mi_wrap.png --puerto 0          # any free port

It listens only on 127.0.0.1, opens no window and stops with Ctrl+C. It checks first
that the port is free. The preview never generates drawings: what is not in the cache
yet shows with its fill color.

The demo car has a mesh in `malla/`. For a real car, export your own mesh with Blender:

    blender --background car.blend --python malla3d.py -- malla/model3_2024_sp.bin

The viewer expects the nose towards −Y, the left side towards +X, the roof towards +Z, in
metres. Default piece rectangles for the Model 3 come in `piezas3d.py`; if they do not
fit your mesh, move them with the sliders and save.

## Tests

From this folder:

    python -I prueba_motor.py      # the engine: 14 checks with the demo car
    python -I prueba_visor.py      # the viewer server: 15 checks on a free port
    python -I crea_demo.py --mira  # the demo files on disk are up to date

The tests write only to a temporary folder and remove it. They need no template, no
GPU, no ComfyUI and no network.

## Limitations

- The templates of the real cars are not included (see above).
- The panel table in `zonas.py` for the three Model 3 variants was measured on
  templates of the same layout; it was not checked against the files of the official
  repository. If they differ, `zonas.py` stops with an error.
- The crossing table (`hojas/`) comes only for the demo car. Without a table, a design
  still works, but a sticker with `en` gives an error and a design drawn across two
  panels shows the offset of the template at the gap. A table is measured on a 3D
  model of the car; its format is at the end of the docstring of `hoja.py`.
- Only cars with a square 1024 × 1024 template are supported.
- Generated drawings need your own ComfyUI with the models named in the errors
  (SDXL checkpoint; IPAdapter, ControlNet and background removal for some features).
  That part was not run for this release.
- No mesh of a real car is included.
- Tested only on Windows 11. The font search also looks in the usual Linux and macOS
  folders, but that was not tested.

## License

MIT, see `LICENSE`. The car templates and car meshes that you download are not covered
by this license.

## En español

`tesla-wrap-engine` hace diseños de vinilo para la vista 3D de un Tesla (Toybox → Paint
Shop → Wraps) a partir de una receta JSON, panel a panel. El resultado es un PNG de
1024 × 1024 con transparencia, y lleva la receta dentro para poder retocarlo.

- Instalar: `pip install -r requirements.txt`.
- Probar con el coche de demostración: `python componer.py recetas/ejemplo.json`.
- Para un Model 3, baja la plantilla oficial de
  <https://github.com/teslamotors/custom-wraps>, déjala en `plantillas/` con el nombre de
  la tabla y ejecuta `python zonas.py --modelo model3_2024_sp`.
- Visor 3D: `python visor.py recetas/ejemplo.json` y abre la dirección que escribe.
- Pruebas: `python -I prueba_motor.py` y `python -I prueba_visor.py`.

Las claves de la receta y los comentarios del código están en español. Este proyecto no
tiene relación con Tesla, Inc.
