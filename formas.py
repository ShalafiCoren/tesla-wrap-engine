# -*- coding: utf-8 -*-
"""formas.py — LA BIBLIOTECA DE FORMAS.

Es la primera categoria de cualquier editor de librea (las «primitivas»). Sin ella,
cualquier cosa geometrica —un circulo, una raya recta, un damero— habria que
pedirsela al modelo, esperar 15 s de tarjeta y aceptar lo que saliera. Una estrella
pedida por texto sale distinta cada vez y con las puntas torcidas.

TRES COSAS QUE LAS SEPARAN DE UN DIBUJO GENERADO:

  1. **No cuestan tarjeta.** Se dibujan con PIL en milesimas de segundo.
  2. **Salen IGUAL siempre.** Sin semilla y sin azar: un logo montado con ocho
     formas se puede rehacer dentro de un ano y sale identico.
  3. **Se escalan sin pixelarse**, porque se dibujan al tamano que se pidan.

NO SE CONFUNDEN CON LOS MOTIVOS de `motivos.py`. Un motivo esta atado al CONTORNO
de la pieza —los dientes caen en el filo del paragolpes— y una forma es una figura
suelta que se coloca donde sea, como una pegatina. Los dos existen porque resuelven
cosas distintas.

Todo lo de aqui devuelve un RGBA de `lado` x `lado` con la figura centrada y el
resto transparente, que es lo que `pega_pegatinas` espera de cualquier capa.
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

from motivos import color

# El catalogo, con el nombre que se ensena. El orden es el de una lista de eleccion.
CATALOGO = [
    ("circulo",    "Circulo"),
    ("anillo",     "Anillo"),
    ("rectangulo", "Rectangulo"),
    ("cuadrado",   "Cuadrado"),
    ("rombo",      "Rombo"),
    ("triangulo",  "Triangulo"),
    ("poligono",   "Poligono de N lados"),
    ("estrella",   "Estrella de N puntas"),
    ("linea",      "Linea recta"),
    ("filamento",  "Filamento (hebra curva que se afila)"),
    ("arco",       "Arco"),
    ("flecha",     "Flecha"),
    ("rayo",       "Rayo"),
    ("cruz",       "Cruz"),
    ("corazon",    "Corazon"),
    ("gota",       "Gota"),
    ("escudo",     "Escudo"),
    ("rayas",      "Rayas paralelas"),
    ("damero",     "Damero de meta"),
    ("chevron",    "Galones (chevrones)"),
    ("tribal",     "Tribal"),
    ("llama",      "Llama suelta"),
    ("salpicadura", "Salpicadura"),
    ("desgarro",   "Desgarro"),
]
NOMBRES = [k for k, _ in CATALOGO]

# LAS CLASES DE CAPA QUE NO PASAN POR LA TARJETA, en un solo sitio.
#
# `motor.pega_pegatinas` las resuelve sin GPU y `visor.todos_los_specs` tiene que
# saltarselas al contar lo que hay que generar. Escrita a mano en los dos ficheros,
# el dia que se anade una clase nueva uno de los dos se queda sin enterarse — y el
# sintoma seria mudo: una forma con un prompt viejo dentro se pondria a generar
# 15 s de tarjeta para nada, Y ADEMAS desapareceria de la vista previa, porque
# `solo_lo_que_hay` quita las pegatinas que no estan generadas.
#
# Vive aqui y no en `motor` porque `motor` importa `formas` al final: desde fuera
# se llega como `motor.formas.SIN_TARJETA`.
# Efectos horneados como una sombra ambiental o suciedad NO son clases nuevas: se
# hornean una vez a un PNG y entran como capa `imagen`, que ya existe y ya esta
# probada. Una clase nueva pediria su rama en el motor, su hueco en la vista previa,
# su caso en el cache y su prueba; una imagen ya generada no pide nada.
SIN_TARJETA = ("texto", "forma", "numero", "imagen")


def _lienzo(lado):
    im = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def _rgba(c, por=(255, 255, 255), alfa=255):
    return color(c, por) + (int(alfa),)


def _puntos_poligono(cx, cy, r, n, giro=-90.0):
    a0 = math.radians(giro)
    return [(cx + r * math.cos(a0 + 2 * math.pi * i / n),
             cy + r * math.sin(a0 + 2 * math.pi * i / n)) for i in range(int(n))]


def _puntos_estrella(cx, cy, r, n, dentro=0.42, giro=-90.0):
    """Las puntas y los valles alternados. `dentro` es el radio del valle, y es LA
    palanca de la estrella: a 0,38 sale la clasica de cinco puntas y a 0,7 una
    rueda dentada. Pedirlo por texto al modelo no da ninguna de las dos."""
    pts = []
    a0 = math.radians(giro)
    for i in range(int(n) * 2):
        rr = r if i % 2 == 0 else r * float(dentro)
        a = a0 + math.pi * i / n
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return pts


def _redondea(pts, veces=2):
    """Redondea una poligonal (Chaikin). Es lo que separa un tribal de un zigzag:
    las formas organicas —tribal, llama, salpicadura— se definen con pocos puntos y
    se redondean, en vez de escribir cien coordenadas a mano."""
    for _ in range(int(veces)):
        n = []
        for i in range(len(pts)):
            x0, y0 = pts[i]
            x1, y1 = pts[(i + 1) % len(pts)]
            n.append((0.75 * x0 + 0.25 * x1, 0.75 * y0 + 0.25 * y1))
            n.append((0.25 * x0 + 0.75 * x1, 0.25 * y0 + 0.75 * y1))
        pts = n
    return pts


def dibuja(spec, lado=1024):
    """La forma pedida, RGBA y centrada. Sin tarjeta y sin azar."""
    fig = (spec or {}).get("figura") or "circulo"
    relleno = _rgba(spec.get("color"), (255, 255, 255))
    borde = _rgba(spec.get("color_contorno"), (16, 16, 16))
    # el grosor del contorno va en % del lado para que no cambie al escalar la capa
    gr = max(0, int(lado * float(spec.get("borde", 0)) / 100.0))
    lados = max(3, int(spec.get("lados", 5)))
    n = max(1, int(spec.get("cuantas", 5)))
    # LA PROPORCION POR DEFECTO DEPENDE DE LA FIGURA, y esto lo canto mirar la hoja
    # de contactos: con 1,0 para todas, «Rectangulo» salia EXACTAMENTE igual que
    # «Cuadrado». Dos entradas del catalogo que dibujan lo mismo no son un catalogo
    # de dos, son uno con un nombre de mas — y ningun numero lo dice, porque las dos
    # pintaban su 85% de pixeles.
    POR_DEFECTO = {"rectangulo": 0.55, "linea": 0.22, "filamento": 0.22, "desgarro": 0.6}
    prop = max(0.05, min(1.0, float(spec.get("proporcion",
                                            POR_DEFECTO.get(fig, 1.0)))))

    im, d = _lienzo(lado)
    c = lado / 2.0
    r = lado * 0.46
    caja = (c - r, c - r * prop, c + r, c + r * prop)

    if fig == "circulo":
        d.ellipse(caja, fill=relleno, outline=borde if gr else None, width=gr)
    elif fig == "anillo":
        hueco = max(0.05, min(0.95, float(spec.get("hueco", 0.55))))
        d.ellipse(caja, fill=relleno)
        rh = r * hueco
        # el hueco se BORRA, no se pinta del color de debajo: si se pintara, el
        # anillo dejaria de ser transparente por dentro y taparia lo que hubiera
        d.ellipse((c - rh, c - rh * prop, c + rh, c + rh * prop), fill=(0, 0, 0, 0))
    elif fig in ("rectangulo", "cuadrado"):
        w = r if fig == "cuadrado" else r
        h = r * (1.0 if fig == "cuadrado" else prop)
        rad = max(0, int(lado * float(spec.get("redondeo", 0)) / 100.0))
        cj = (c - w, c - h, c + w, c + h)
        if rad:
            d.rounded_rectangle(cj, radius=rad, fill=relleno,
                                outline=borde if gr else None, width=gr)
        else:
            d.rectangle(cj, fill=relleno, outline=borde if gr else None, width=gr)
    elif fig == "rombo":
        d.polygon([(c, c - r * prop), (c + r, c), (c, c + r * prop), (c - r, c)],
                  fill=relleno, outline=borde if gr else None, width=gr)
    elif fig == "triangulo":
        d.polygon(_puntos_poligono(c, c, r, 3), fill=relleno,
                  outline=borde if gr else None, width=gr)
    elif fig == "poligono":
        d.polygon(_puntos_poligono(c, c, r, lados), fill=relleno,
                  outline=borde if gr else None, width=gr)
    elif fig == "estrella":
        d.polygon(_puntos_estrella(c, c, r, lados,
                                   float(spec.get("dentro", 0.42))),
                  fill=relleno, outline=borde if gr else None, width=gr)
    elif fig == "linea":
        h = max(2, int(lado * 0.5 * prop))
        d.rectangle((c - r, c - h / 2, c + r, c + h / 2), fill=relleno)
    elif fig == "filamento":
        # una hebra de gas: se curva y se afila hacia la punta, no una barra recta.
        # dos curvas de Bezier que se separan de un eje central -como la lengua de
        # motivos.py- pero horizontal y centrada, para caer en el mismo hueco que
        # "linea" (mismo x/y/giro/lado_px de la receta, sin tocar el resto).
        curva = float(spec.get("curva", 0.16)) * r
        afila = max(0.0, min(0.98, float(spec.get("afila", 0.8))))
        hb = r * prop
        p0, p1, p2 = (c - r, c), (c, c - curva), (c + r, c)
        n = 26
        arriba, abajo = [], []
        for i in range(n):
            t = i / (n - 1.0)
            bx = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            by = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            dx = 2 * (1 - t) * (p1[0] - p0[0]) + 2 * t * (p2[0] - p1[0])
            dy = 2 * (1 - t) * (p1[1] - p0[1]) + 2 * t * (p2[1] - p1[1])
            L = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / L, dx / L
            hw = hb * (1.0 - afila * t)
            arriba.append((bx + nx * hw, by + ny * hw))
            abajo.append((bx - nx * hw, by - ny * hw))
        d.polygon(arriba + abajo[::-1], fill=relleno)
    elif fig == "arco":
        ancho = max(4, int(lado * 0.10 * prop))
        d.arc((c - r, c - r, c + r, c + r), float(spec.get("desde_grados", 200)),
              float(spec.get("hasta_grados", 340)), fill=relleno, width=ancho)
    elif fig == "flecha":
        w = r * 0.55 * prop
        d.polygon([(c - r, c - w * 0.45), (c + r * 0.2, c - w * 0.45),
                   (c + r * 0.2, c - w), (c + r, c),
                   (c + r * 0.2, c + w), (c + r * 0.2, c + w * 0.45),
                   (c - r, c + w * 0.45)], fill=relleno)
    elif fig == "rayo":
        d.polygon([(c + r * 0.25, c - r), (c - r * 0.45, c + r * 0.12),
                   (c - r * 0.02, c + r * 0.12), (c - r * 0.28, c + r),
                   (c + r * 0.5, c - r * 0.18), (c + r * 0.06, c - r * 0.18)],
                  fill=relleno)
    elif fig == "cruz":
        b = r * max(0.08, min(0.9, float(spec.get("grueso", 0.32))))
        d.rectangle((c - b, c - r, c + b, c + r), fill=relleno)
        d.rectangle((c - r, c - b, c + r, c + b), fill=relleno)
    elif fig == "corazon":
        rr = r * 0.52
        d.ellipse((c - rr * 2, c - rr * 1.5, c, c + rr * 0.5), fill=relleno)
        d.ellipse((c, c - rr * 1.5, c + rr * 2, c + rr * 0.5), fill=relleno)
        d.polygon([(c - rr * 1.94, c - rr * 0.16), (c + rr * 1.94, c - rr * 0.16),
                   (c, c + r)], fill=relleno)
    elif fig == "gota":
        # EL REDONDEO SE COMIA LA PUNTA. La primera version la definia con seis
        # puntos y tres pasadas de Chaikin, y en la hoja de contactos salia un
        # HUEVO: el redondeo quita justo la esquina que la hace una gota, y el
        # porcentaje de pixeles pintados no dice nada de eso. Se monta como el
        # corazon —figuras primitivas sumadas—, que tiene la punta por
        # construccion y no depende de cuantas pasadas de suavizado se den.
        rr = r * 0.62
        cy = c + r - rr
        d.ellipse((c - rr, cy - rr, c + rr, cy + rr), fill=relleno)
        d.polygon([(c, c - r), (c - rr * 0.995, cy), (c + rr * 0.995, cy)],
                  fill=relleno)
    elif fig == "escudo":
        d.polygon(_redondea([(c - r * 0.86, c - r * 0.9), (c + r * 0.86, c - r * 0.9),
                            (c + r * 0.86, c + r * 0.1), (c, c + r),
                            (c - r * 0.86, c + r * 0.1)], 1),
                  fill=relleno, outline=borde if gr else None, width=gr)
    elif fig == "rayas":
        # N rayas paralelas con su separacion. Es lo que en el editor de Forza es
        # la categoria «Stripes», y aqui faltaba: el filete de `motivos.py` sigue el
        # contorno de la pieza, y esto es la raya RECTA de capo a maletero.
        sep = max(0.02, min(0.9, float(spec.get("separacion", 0.5))))
        paso = 2.0 * r / max(1, n)
        ancho = paso * (1.0 - sep)
        for i in range(n):
            y = c - r + paso * (i + 0.5)
            d.rectangle((c - r, y - ancho / 2, c + r, y + ancho / 2), fill=relleno)
    elif fig == "damero":
        cas = max(2, int(spec.get("casillas", 8)))
        p = 2.0 * r / cas
        for j in range(cas):
            for i in range(cas):
                if (i + j) % 2:
                    continue
                d.rectangle((c - r + i * p, c - r + j * p,
                             c - r + (i + 1) * p, c - r + (j + 1) * p), fill=relleno)
    elif fig == "chevron":
        paso = 2.0 * r / max(1, n)
        gruesa = paso * 0.5
        for i in range(n):
            y = c - r + paso * (i + 0.5)
            d.polygon([(c - r, y - gruesa / 2), (c, y - gruesa / 2 - r * 0.45),
                       (c + r, y - gruesa / 2), (c + r, y + gruesa / 2),
                       (c, y + gruesa / 2 - r * 0.45), (c - r, y + gruesa / 2)],
                      fill=relleno)
    elif fig == "tribal":
        # una punta curva que se afila, espejada. Con pocos puntos y Chaikin sale
        # organico; escribiendo el contorno a mano saldria un zigzag
        for s in (1, -1):
            pts = [(c, c + r * 0.10), (c + s * r * 0.30, c - r * 0.15),
                   (c + s * r * 0.80, c - r * 0.75), (c + s * r * 0.55, c - r * 0.10),
                   (c + s * r * 0.95, c + r * 0.35), (c + s * r * 0.35, c + r * 0.20),
                   (c + s * r * 0.25, c + r * 0.85)]
            d.polygon(_redondea(pts, 3), fill=relleno)
    elif fig == "llama":
        pts = [(c, c + r), (c - r * 0.55, c + r * 0.45), (c - r * 0.22, c + r * 0.15),
               (c - r * 0.42, c - r * 0.35), (c - r * 0.05, c - r * 0.10),
               (c + r * 0.10, c - r), (c + r * 0.32, c - r * 0.20),
               (c + r * 0.58, c - r * 0.45), (c + r * 0.50, c + r * 0.25)]
        d.polygon(_redondea(pts, 3), fill=relleno)
    elif fig == "salpicadura":
        # gotas de tamano decreciente alrededor de una mancha central. El azar va
        # por una cuenta FIJA y no por `random`: la misma forma tiene que salir
        # igual siempre, que es medio motivo para que estas formas existan
        pts = []
        for i in range(11):
            a = 2 * math.pi * i / 11.0
            rr = r * (0.42 + 0.36 * ((i * 7919) % 13) / 13.0)
            pts.append((c + rr * math.cos(a), c + rr * math.sin(a)))
        d.polygon(_redondea(pts, 3), fill=relleno)
        for i in range(7):
            a = 2 * math.pi * ((i * 5) % 7) / 7.0 + 0.4
            rr = r * (0.72 + 0.22 * ((i * 104729) % 11) / 11.0)
            rad = r * (0.05 + 0.07 * ((i * 7907) % 5) / 5.0)
            x, y = c + rr * math.cos(a), c + rr * math.sin(a)
            d.ellipse((x - rad, y - rad, x + rad, y + rad), fill=relleno)
    elif fig == "desgarro":
        # una banda con los dos bordes rotos, como el papel rasgado
        alto = r * 0.55 * prop
        arriba, abajo = [], []
        for i in range(15):
            x = c - r + 2 * r * i / 14.0
            arriba.append((x, c - alto + r * 0.12 * (((i * 7919) % 7) / 7.0 - 0.5)))
            abajo.append((x, c + alto + r * 0.12 * (((i * 104729) % 5) / 5.0 - 0.5)))
        d.polygon(arriba + abajo[::-1], fill=relleno)
    else:
        d.ellipse(caja, fill=relleno)

    return im


def contorno(spec, lado=1024):
    """El nombre de la figura para la lista de capas, sin abrir el JSON."""
    f = (spec or {}).get("figura") or "circulo"
    return dict(CATALOGO).get(f, f)


def numero(spec, lado=1024):
    """UN DORSAL DE CARRERAS: numero con doble contorno y sombra.

    Se separa del texto normal de `motor.dibuja_texto` porque un dorsal tiene
    reglas propias: el segundo contorno es lo que lo hace legible a 200 km/h sobre
    cualquier fondo, y sin sombra se pierde encima de un color parecido. Con un
    solo contorno —lo que habia— un 7 blanco sobre chapa blanca desaparece.
    """
    import motor
    txt = str((spec or {}).get("texto") or "1").strip() or "1"
    ruta = motor.ruta_fuente(spec.get("fuente") or "impact")
    im, d = _lienzo(lado)
    g1 = max(0, int(lado * float(spec.get("contorno1", 6)) / 100.0))
    g2 = max(0, int(lado * float(spec.get("contorno2", 0)) / 100.0))
    som = int(lado * float(spec.get("sombra", 0)) / 100.0)
    caja = lado * 0.80
    tam, fnt = 40, motor.fuente(ruta, 40)
    while tam < 1400:
        pr = motor.fuente(ruta, tam + 20)
        b = d.textbbox((0, 0), txt, font=pr, stroke_width=g1 + g2)
        if (b[2] - b[0]) > caja or (b[3] - b[1]) > caja:
            break
        tam, fnt = tam + 20, pr
    cx = cy = lado // 2
    if som:
        d.text((cx + som, cy + som), txt, font=fnt, anchor="mm",
               fill=(0, 0, 0, 150), stroke_width=g1 + g2, stroke_fill=(0, 0, 0, 150))
    # de fuera hacia dentro: el contorno exterior primero y el numero al final
    if g2:
        d.text((cx, cy), txt, font=fnt, anchor="mm",
               fill=_rgba(spec.get("color_contorno2"), (16, 16, 16)),
               stroke_width=g1 + g2,
               stroke_fill=_rgba(spec.get("color_contorno2"), (16, 16, 16)))
    if g1:
        d.text((cx, cy), txt, font=fnt, anchor="mm",
               fill=_rgba(spec.get("color_contorno"), (255, 255, 255)),
               stroke_width=g1,
               stroke_fill=_rgba(spec.get("color_contorno"), (255, 255, 255)))
    d.text((cx, cy), txt, font=fnt, anchor="mm",
           fill=_rgba(spec.get("color_texto"), (16, 16, 16)))
    return im
