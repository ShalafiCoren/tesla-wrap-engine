# NOTAS de la copia limpia

Esta carpeta es una copia limpia de la herramienta de wraps de la máquina de origen
(carpeta `tools/wrap`). El original no se ha modificado. La copia no se ha publicado.

## 1. Qué entra y qué queda fuera

### Ficheros que entran

| fichero | de dónde sale | qué cambia |
|---|---|---|
| `motor.py` | original | rutas en `config.py`, ComfyUI y traductor configurables, fuentes portables, cuatro modelos, comentarios limpios |
| `hoja.py` | original | la ruta de la tabla sale de `config.py`; el formato de la tabla queda documentado |
| `motivos.py`, `formas.py` | original | comentarios limpios; `formas.numero` usa las fuentes del motor |
| `acabado.py` | original | «metal sin pintar (bare)» en vez de la palabra del original; comentarios limpios |
| `referencia.py` | original | la carpeta `refs/` sale de `config.py`; comentarios limpios |
| `piezas3d.py` | original | la carpeta sale de `config.py`; rectángulos de la demo; `ruta()` valida el nombre |
| `malla3d.py` | original | texto limpio; los ejes quedan documentados |
| `zonas.py` | original, reescrito | pone el nombre de cada panel por su posición y su tamaño |
| `visor3d.html` | original | textos limpios; la receta llega de `visor.py`; dos botones nuevos para guardar la receta |
| `config.py` | nuevo | rutas y servidores con variables `WRAP_*` y valor por defecto |
| `componer.py` | nuevo | de la receta al PNG; avisa de los límites de Tesla |
| `visor.py` | nuevo | sirve el visor 3D en 127.0.0.1 |
| `crea_demo.py` | nuevo | hace el coche de demostración, que es inventado |
| `prueba_motor.py`, `prueba_visor.py` | nuevo | las pruebas |
| `recetas/ejemplo.json`, `recetas/ejemplo_model3.json` | nuevo | recetas de ejemplo con formas y colores, sin personajes |
| `plantillas/plantilla_demo.png`, `zonas/*demo*`, `hojas/demo.npz`, `malla/demo.*` | nuevo | los datos de la demo, hechos por `crea_demo.py` |
| `README.md`, `NOTAS.md`, `LICENSE`, `.gitignore`, `requirements.txt`, `plantillas/README.md`, `fuentes/README.md` | nuevo | documentación y licencia MIT |

### Ficheros que quedan fuera

- `LEEME.md`, `GUIA.md`, `GUIA.html`, `guia/`, `guia_html.py`, `PUBLICAR.md`: documentación interna con datos personales. La sustituye `README.md`.
- `panel.py`, `panel.html`, `rutas3d.py`, `vista.py` y los siete `.js`: el taller web antiguo, fuera del encargo. `visor.py` sustituye la parte que sirve el visor.
- `arranca.py`, `empaqueta.py`, `empaqueta_wraps.py`, `prueba_portable.py`, `sitio.py`, `lanza.ps1`, `taller.ps1`, `taller.vbs`: lanzadores y copia portable de la máquina de origen. `config.py` sustituye a `sitio.py`.
- `coches3d.py`, `coches3d/`, `comprueba3d.py`, `visor3d_gltf.html`, `zonas_gltf.py`, `cdp.py`, `atado.py`: trabajan con modelos 3D de una galería de terceros sin licencia declarada.
- `mockup.py`, `traspasa2.py`, `wrap.py`: herramientas fuera del encargo.
- `partidas.py`: lleva diseños de partida, y los diseños no entran.
- `malla/`: la malla del coche real sale de un `.blend` de origen desconocido.
- `plantillas/`: nueve plantillas oficiales de otros coches de Tesla. Su repositorio no declara licencia (duda 1).
- Las tres plantillas del Model 3 estaban en otra carpeta de la máquina. Salen del alfa de 19 wraps de terceros.
- `zonas/` de los coches reales: salen de esas plantillas. `zonas.py` las rehace con la plantilla del usuario.
- `hojas/model3_2024_sp.npz`: se midió sobre el modelo 3D de terceros. La herramienta de medida no está en `tools/wrap`.
- `fuentes/`: 22 tipografías OFL o Apache, pero renombradas. Su nombre original se perdió, y sin él no se puede atribuir.
- `refs/` (400 MB), `capas/` (155 MB) y `grupos/`: imágenes propias, dibujos generados y diseños.
- `.git`, `.claude`, `__pycache__` y el `.gitignore` original: historia y ajustes de la máquina de origen.

## 2. Qué cambia

- Los comentarios ya no llevan el nombre del usuario, sus frases, fechas ni anécdotas internas.
- El ejemplo del docstring de `motor.py` nombraba un personaje con derechos. Ahora dice «a red fox mascot».
- Todas las rutas salen de `config.py`. Sin variables, todo queda dentro de la carpeta del proyecto.
- `MODELOS` queda en la demo y los tres Model 3. Los otros coches piden plantilla, zonas y 3D que no vienen.
- ComfyUI ya no tiene ruta fija. El motor lo arranca solo si existe `WRAP_COMFY_DIR` y una capa lo pide.
- `componer.py` para ese ComfyUI al terminar, por su PID. Uno que ya estaba en marcha no se toca.
- En el original, el taller web arrancaba y paraba ComfyUI. El taller no entra, y por eso la llamada pasa a `capa()`.
- El checkpoint por defecto es `sd_xl_base_1.0.safetensors`. El original pedía un checkpoint de la máquina de origen.
- El motor ya no arranca ningún servidor de texto. Traduce solo con `WRAP_LLM_URL` y `WRAP_LLM_MODEL`.
- Las fuentes se buscan en las carpetas de Windows, Linux y macOS, y en `fuentes/`.
- Sin ninguna fuente, el texto sale con la fuente escalable de Pillow.
- El `zonas.py` original nombraba a mano los paneles de sus tres plantillas.
- El nuevo los nombra por posición y tamaño, contra una tabla medida en esas plantillas.
- Si la plantilla no casa con la tabla, `zonas.py` para y no escribe nada.
- `piezas3d.ruta()` rechaza un nombre de modelo con barras o puntos. Antes, ese nombre podía escribir fuera de su carpeta.
- `visor.py` sirve `visor3d.html` sin el taller. Antes de escuchar, comprueba que el puerto esté libre.
- `recetas/ejemplo_model3.json` no usa `en`, porque la tabla de juntas del Model 3 no viene.
- Los mensajes de error escriben las rutas con `/`.
- `acabado.py` y `visor3d.html` dicen «sin pintar (bare)» para el metal sin vinilo. El comportamiento no cambia.

## 3. Pruebas

Máquina: Windows 11, Python 3.12.10, numpy 2.5.1 y Pillow 12.2.0. Todo corrió con
prioridad baja, un hilo por librería numérica y sin tarjeta gráfica.

| orden, desde la carpeta de la copia | pasada 1 | pasada 2 |
|---|---|---|
| `python -I prueba_motor.py` | 14 de 14, código 0 | 14 de 14, código 0 |
| `python -I prueba_visor.py` | 15 de 15, código 0 | 15 de 15, código 0 |
| `python -I crea_demo.py --mira` | al día, código 0 | al día, código 0 |

Las pruebas escriben solo en una carpeta temporal y la borran al terminar.

Otras comprobaciones, hechas fuera de la copia:

- `python componer.py recetas/ejemplo.json` da un PNG de 1024 × 1024 RGBA y 29.904 bytes.
- Ese PNG tiene 704.363 píxeles transparentes y 344.213 opacos, y lleva la receta dentro.
- El caso `arranca_y_apaga_comfy` usa un ComfyUI falso en 127.0.0.1, sin tarjeta.
- Sin la llamada que arranca ComfyUI, ese caso sale MAL. Es su control positivo.
- Comparación con el original: 4 recetas, imagen y mapa de material, con las plantillas del Model 3 de la máquina.
- Las 8 imágenes salen idénticas píxel a píxel. Control: sin la tabla de juntas cambian 86.023 píxeles.
- `zonas.py` da el mismo mapa y las mismas fichas que el original en las tres plantillas del Model 3.
- La extracción de islas da las 114 fichas del original en siete plantillas oficiales de otros coches.
- Eso indica que el estilo de las plantillas oficiales no rompe la extracción.
- Flujo de usuario con el Model 3 2024: `zonas.py`, sin tabla de juntas, y `componer.py recetas/ejemplo_model3.json`.
- El resultado es un PNG de 1024 × 1024 RGBA, de 40.773 bytes y con 599.991 píxeles transparentes.
- Visor 3D en Chrome sin ventana, con WebGL por software, perfil temporal y cierre por PID.
- La página carga la malla de 9.878 triángulos, lista las 13 piezas y pinta el coche con el wrap.
- Esa comprobación del visor no está en las pruebas de la copia, porque necesita Chrome.

No se ejecutó, por las normas del encargo: la generación con ComfyUI (pide tarjeta
gráfica y modelos), la traducción con un modelo local y `malla3d.py` (pide Blender).

El verificador de limpieza da LIMPIA sobre esta carpeta. Su control positivo, una
carpeta aparte con dos palabras prohibidas, da dos avisos.

## 4. Dudas abiertas

1. La nota del original, de agosto de 2026, dice que `teslamotors/custom-wraps` no declara licencia.
   Hoy no lo he podido comprobar, porque el encargo no permite salir a la red.
2. Las plantillas oficiales del Model 3 no están en la máquina. La tabla de `zonas.py` sale de las derivadas.
   No está comprobado que case con las oficiales. Si no casa, `zonas.py` para con un error.
3. La tabla de juntas solo existe para la demo. Para un Model 3 real hay que medirla sobre un modelo 3D.
4. La generación con ComfyUI no se ha ejecutado en esta copia. El grafo es el del original.
5. Solo está probado en Windows 11. La búsqueda de fuentes en Linux y macOS no está probada.
6. `requirements.txt` pide Pillow 10.1 o más, por `load_default(size)`. Las versiones mínimas no están probadas.
