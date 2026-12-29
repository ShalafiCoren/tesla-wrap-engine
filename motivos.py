# -*- coding: utf-8 -*-
"""INDICE

  QUE ES            motivos.py — dibujos que se ANCLAN AL CONTORNO de la ...
  tramo_ancho()     El tramo contiguo mas largo donde el panel es ALTO. ...
  color()           <que hace>
  dientes()         Boca de tiburon: dientes apoyados en el borde de abajo ...
  franja()          Una banda recta de lado a lado, como las de un Shelby. Se ...
  filete()          El filete que recorre el CONTORNO REAL de la pieza, por ...
  llamas()          Llamas que SALEN DE UN BORDE de la pieza y lamen hacia ...
  tramado()         El TEJIDO: fibra de carbono, hexagonos, chapa de diamante ...
  chevron()         Galones en V, uno tras otro, con la punta hacia el morro ...
  dibuja()          mask = mascara del panel en su VISTA DERECHA. Devuelve la ...

---

motivos.py — dibujos que se ANCLAN AL CONTORNO de la pieza, no a un cuadrado.

El modelo de imagen no sabe la forma de cada pieza: si se le pide una boca con
dientes, dibuja una boca con dientes, pero no la pone en el coche como si fuera la
boca del coche.

Y NO SE ARREGLA CON EL PROMPT. Medido:

- El modelo genera una ilustracion CUADRADA y AISLADA, que se recortaba y se pegaba
  centrada. Nada le decia donde esta el borde inferior del paragolpes.
- Generando con el aspecto del panel mejora el encuadre, pero los dientes siguen
  cayendo donde el modelo quiere.
- Y decirle "painted on the front of a car" es peor: **dibuja un coche entero**,
  igual que con "vehicle livery". Mencionar el coche invoca el coche.

Una boca de tiburon NO es una ilustracion: es geometria pegada a un borde. Con
triangulos sobre la curva real del panel sale exacta, nitida, en un cuarto de
segundo y sin tarjeta — y ademas sale IGUAL cada vez, que es lo que un modelo
generativo no puede prometer.

El contorno se saca de la mascara del panel YA GIRADA a su vista derecha, asi que
"abajo" aqui es abajo en el coche.
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter


def _borde_inferior(mask):
    """Para cada columna, el ultimo pixel de dentro. None donde la columna esta
    vacia. Es la curva sobre la que se apoyan los dientes."""
    a = np.array(mask) > 127
    h, w = a.shape
    idx = np.where(a.any(0), h - 1 - a[::-1].argmax(0), -1)
    return idx


def _borde_superior(mask):
    a = np.array(mask) > 127
    return np.where(a.any(0), a.argmax(0), -1)


def _suaviza(v, n=41):
    """Media movil sobre la curva. El borde de la plantilla tiene escalones de un
    pixel y sin esto los dientes salen bailando."""
    ok = v >= 0
    if ok.sum() < 3:
        return v
    x = np.arange(len(v))
    lleno = np.interp(x, x[ok], v[ok])
    k = np.ones(n) / n
    s = np.convolve(np.pad(lleno, n, mode="edge"), k, mode="same")[n:-n]
    return np.where(ok, s, -1)


def tramo_ancho(inf, sup, cols, umbral=0.55):
    """El tramo contiguo mas largo donde el panel es ALTO. Devuelve (x_ini, x_fin).

    Hace falta porque en el Model 3 el morro y la aleta delantera izquierda son la
    MISMA isla: el borde de abajo sigue subiendo por la aleta, y en la primera
    prueba los dientes trepaban por ella, que no es lo que hace un coche de
    verdad. Quedandose con la parte gruesa se coge el paragolpes y se deja la
    aleta fuera, sin que nadie tenga que ajustar nada a mano.
    """
    alto = np.where(inf >= 0, inf - sup, -1.0)
    tope = float(alto[cols].max())
    ok = alto >= tope * umbral
    mejor, i = (int(cols[0]), int(cols[-1])), 0
    largo = 0
    while i < len(ok):
        if ok[i]:
            j = i
            while j < len(ok) and ok[j]:
                j += 1
            if (j - i) > largo:
                mejor, largo = (i, j), j - i
            i = j
        else:
            i += 1
    return int(mejor[0]), int(mejor[1])


def color(c, por_defecto=(255, 255, 255)):
    try:
        c = str(c).strip().lstrip("#")
        if len(c) == 3:
            c = "".join(x * 2 for x in c)
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return por_defecto


def dientes(mask, p):
    """Boca de tiburon: dientes apoyados en el borde de abajo, encia por encima y
    dos ojos arriba. `mask` es la mascara del panel EN SU VISTA DERECHA.

    Devuelve una capa RGBA del tamano de la mascara, ya recortada a ella.
    """
    w, h = mask.size
    cap = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(cap)

    inf = _suaviza(_borde_inferior(mask))
    sup = _suaviza(_borde_superior(mask))
    cols = np.where(inf >= 0)[0]
    if len(cols) < 20:
        return cap

    # solo el tramo ANCHO del panel: el paragolpes, no la aleta pegada a el
    x_ini, x_fin = tramo_ancho(inf, sup, cols, float(p.get("umbral", 0.55)))
    if p.get("desde") is not None:
        x_ini = int(len(inf) * float(p["desde"]))
    if p.get("hasta") is not None:
        x_fin = int(len(inf) * float(p["hasta"]))
    ancho = max(10, x_fin - x_ini)

    # margenes: el diseno no llega al filo del panel, como en los coches reales
    m = float(p.get("margen", 0.03))
    x_ini += int(ancho * m)
    x_fin -= int(ancho * m)
    ancho = max(10, x_fin - x_ini)

    dentro = np.arange(max(0, x_ini), min(len(inf), x_fin))
    alto_panel = float(np.median(inf[dentro] - sup[dentro]))
    alto_d = max(6.0, alto_panel * float(p.get("alto", 0.42)))
    n = max(3, int(p.get("dientes", 14)))
    paso = ancho / n

    c_diente = color(p.get("color_diente"), (250, 250, 245))
    c_encia = color(p.get("color_encia"), (190, 24, 30))
    c_linea = color(p.get("color_linea"), (18, 18, 18))
    hueco = float(p.get("separacion", 0.10))     # 0 = dientes pegados

    # 1) la banda de encia: sigue la curva y sube un poco por encima de los dientes
    alto_e = alto_d * float(p.get("encia", 0.55))
    banda = [(x, inf[x] - alto_d - alto_e) for x in range(x_ini, x_fin)]
    banda += [(x, inf[x] + 2) for x in range(x_fin - 1, x_ini - 1, -1)]
    if p.get("encia", 0.55) > 0:
        d.polygon(banda, fill=c_encia + (255,))

    # 2) los dientes, uno por hueco, con la base sobre la curva
    for i in range(n):
        a = x_ini + i * paso + paso * hueco / 2
        b = x_ini + (i + 1) * paso - paso * hueco / 2
        xa, xb = int(round(a)), int(round(b))
        if xb - xa < 2:
            continue
        ya = inf[min(max(xa, 0), w - 1)]
        yb = inf[min(max(xb, 0), w - 1)]
        xm = (xa + xb) // 2
        ym = inf[min(max(xm, 0), w - 1)] - alto_d
        d.polygon([(xa, ya + 2), (xb, yb + 2), (xm, ym)],
                  fill=c_diente + (255,), outline=c_linea + (255,))

    # 3) los ojos, en las esquinas de arriba
    if p.get("ojos", True):
        ro = max(8.0, alto_panel * float(p.get("ojo", 0.20)))
        for lado in (0, 1):
            cx = x_ini + ancho * (0.13 if lado == 0 else 0.87)
            cy = sup[int(min(max(cx, 0), w - 1))] + alto_panel * 0.30
            d.ellipse((cx - ro * 1.5, cy - ro, cx + ro * 1.5, cy + ro),
                      fill=color(p.get("color_ojo"), (250, 250, 245)) + (255,),
                      outline=c_linea + (255,), width=max(2, int(ro / 6)))
            # la pupila mira al centro, que es lo que le da la cara de enfadado
            gx = cx + (ro * 0.5 if lado == 0 else -ro * 0.5)
            d.ellipse((gx - ro * 0.45, cy - ro * 0.55, gx + ro * 0.45, cy + ro * 0.55),
                      fill=color(p.get("color_pupila"), (20, 20, 20)) + (255,))

    # recorte a la pieza: lo que se salga no existe
    m8 = mask.point(lambda v: 255 if v > 127 else 0)
    cap.putalpha(Image.composite(cap.getchannel("A"), Image.new("L", (w, h), 0), m8))
    return cap


def franja(mask, p):
    """Una banda recta de lado a lado, como las de un Shelby. Se dibuja sobre la
    vista derecha, asi que 'horizontal' es horizontal EN EL COCHE.

    `angulo` la inclina: son los grados que SUBE HACIA LA COLA. Va asi, y no «en el
    sentido del reloj», porque el mismo numero vale para los dos costados y salen en
    espejo: un costado tiene el morro a la izquierda y el otro a la derecha."""
    w, h = mask.size
    cap = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(cap)
    grosor = max(4, int(h * float(p.get("grosor", 0.18))))
    sep = int(grosor * float(p.get("separacion", 0.35)))
    y = int(h * float(p.get("centro", 0.5)))
    c1 = color(p.get("color_diente"), (255, 255, 255))
    n = max(1, int(p.get("dientes", 2)))          # se reaprovecha: nº de franjas
    total = n * grosor + (n - 1) * sep
    y0 = y - total // 2
    ang = max(-80.0, min(80.0, float(p.get("angulo") or 0)))
    if ang and not p.get("vertical"):
        morro = LADO_MORRO.get(int(p.get("rot", 90)) % 360, "izquierda")
        t = np.tan(np.radians(ang)) * (1 if morro == "derecha" else -1) * w / 2.0
        k = 1.0 / np.cos(np.radians(ang))       # el grosor se mide a traves de la banda
        for i in range(n):
            a = y + (y0 - y + i * (grosor + sep)) * k
            b = a + grosor * k
            d.polygon([(0, a - t), (w, a + t), (w, b + t), (0, b - t)], fill=c1 + (255,))
        n = 0
    for i in range(n):
        yy = y0 + i * (grosor + sep)
        if p.get("vertical"):
            d.rectangle((yy, 0, yy + grosor, h), fill=c1 + (255,))
        else:
            d.rectangle((0, yy, w, yy + grosor), fill=c1 + (255,))
    m8 = mask.point(lambda v: 255 if v > 127 else 0)
    cap.putalpha(Image.composite(cap.getchannel("A"), Image.new("L", (w, h), 0), m8))
    return cap


def _erosiona(m8, px):
    """Encoge la mascara `px` pixeles. Con MinFilter(5) repetido: cada pasada come
    2 px. Sin scipy y sin distancia euclidea — para un filete de 6 px sobra, y
    depender de otra libreria por esto seria pagar caro un redondeo."""
    px = int(px)
    if px <= 0:
        return m8
    im = m8
    for _ in range(px // 2):
        im = im.filter(ImageFilter.MinFilter(5))
    if px % 2:
        im = im.filter(ImageFilter.MinFilter(3))
    return im


def filete(mask, p):
    """El filete que recorre el CONTORNO REAL de la pieza, por dentro.

    Es el motivo mas general de todos y el que peor se le da al modelo: una linea
    a un dedo del borde, paralela a el, en una pieza que no es un rectangulo. Aqui
    sale de encoger la propia mascara: la diferencia entre encogerla `margen` y
    encogerla `margen+grosor` ES la linea, con las curvas del panel incluidas.
    """
    w, h = mask.size
    m8 = mask.point(lambda v: 255 if v > 127 else 0)
    base = min(w, h)
    cap = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    grosor = max(2, int(base * float(p.get("grosor", 0.014))))
    sep = max(2, int(grosor * float(p.get("separacion", 1.2))))
    margen = int(base * float(p.get("margen", 0.05)))
    c = color(p.get("color_linea"), (250, 250, 245))
    tinta = Image.new("RGBA", (w, h), c + (255,))
    fuera = _erosiona(m8, margen)
    for _i in range(2 if p.get("doble") else 1):
        dentro = _erosiona(fuera, grosor)
        cap.paste(tinta, (0, 0), ImageChops.subtract(fuera, dentro))
        fuera = _erosiona(dentro, sep)      # la siguiente linea, mas adentro
    return cap


# de que lado del panel viene el morro, EN SU VISTA DERECHA. Sale de la rotacion,
# que ya esta medida: el mapa UV pone el coche con el morro arriba, y al girar
# cada panel a su vista derecha ese arriba cae en un sitio distinto. Asi "llamas
# desde el morro" es lo mismo en el capo que en el costado sin que nadie lo
# ajuste a mano.
LADO_MORRO = {0: "arriba", 90: "izquierda", 180: "abajo", 270: "derecha"}


def _bez(p0, p1, p2, n=18):
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1])
            for t in (i / (n - 1.0) for i in range(n))]


# largos de las lenguas, en vueltas de 6. Fijos y no al azar: un motivo tiene que
# salir IGUAL cada vez, que es justo lo que lo distingue de pedirselo al modelo.
_LARGOS = (1.0, 0.52, 0.82, 0.36, 0.94, 0.62)


def _degradado_lineal(w, h, x0, x1, paradas):
    """Una franja horizontal degradada segun `paradas` ([pos, color]) entre las
    columnas x0 y x1. Fuera de ese tramo se queda en el color del extremo mas
    cercano — es la misma idea de `motor._degradado`, repetida en pequeno para
    no importar motor desde aqui (motor ya importa motivos, no al reves).
    """
    ps = sorted((pp for pp in paradas if pp and len(pp) >= 2), key=lambda pp: float(pp[0]))
    pos = np.array([min(1.0, max(0.0, float(pp[0]))) for pp in ps], np.float32)
    cols = np.array([color(pp[1], (0, 0, 0)) for pp in ps], np.float32)
    xs = np.arange(w, dtype=np.float32)
    t = np.clip((xs - x0) / max(1e-6, (x1 - x0)), 0.0, 1.0)
    fila = np.stack([np.interp(t, pos, cols[:, k]) for k in range(3)], -1)
    arr = np.repeat(fila[None, :, :], h, axis=0).astype(np.uint8)
    return Image.fromarray(arr, "RGB").convert("RGBA")


def _lenguas(w, h, p, largo, alto, c, borde=None, paradas=None, raiz_en_punta=False):
    """Las lenguas de fuego saliendo del borde IZQUIERDO de un lienzo w x h.

    `paradas` pinta cada lengua con un DEGRADADO DE VERDAD de la raiz a la punta:
    dos colores planos con solo el difuminado del antialiasing en el borde no se
    leen como fuego real. Si no viene, se mantiene el relleno solido de siempre.

    `raiz_en_punta` cierra la lengua en un punto tambien en la raiz, en vez del
    canto vertical recto de siempre. El canto recto esta bien cuando la raiz es
    el sitio real donde nace el fuego (el paso de rueda); en un panel que solo
    hereda el motivo a medio coche (la puerta), ese mismo canto recto se lee como
    una pegatina cortada y no como una lengua que sigue lamiendo.
    """
    cap = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(cap)
    n = max(2, int(p.get("dientes", 7)))         # se reaprovecha: nº de lenguas
    hb = h / n * 1.16                            # se solapan: fuego, no peines
    raiz = w * float(p.get("raiz", 0.04))
    # TODAS las lenguas nacen del MISMO punto, no cada una del suyo: un abanico
    # que sale de un solo sitio, no varias llamas sueltas que por casualidad
    # empiezan en la misma x. Es lo que hace que la puerta lea como que SIGUE la
    # lengua del guardabarros y no como que empieza una nueva.
    apex = h * float(p.get("nace_en", 0.5))
    if raiz > 1 and not raiz_en_punta:
        # con degradado el bloque de raiz va al color del extremo 0 (la base):
        # es la franja SOLIDA de antes del primer diente, no hay tramo que recorrer.
        c_raiz = color(sorted(paradas, key=lambda pp: float(pp[0]))[0][1]) if paradas else c
        d.rectangle((0, 0, raiz, h), fill=c_raiz + (255,))
    for i in range(n + 1):
        yc = h * (i + 0.5) / n
        L = raiz + (w - raiz) * largo * _LARGOS[i % len(_LARGOS)]
        # TOPE DE ESBELTEZ. En un faldon —610 x 224 en vista derecha— siete
        # lenguas de 37 px de alto por 366 de largo salen como agujas, no como
        # fuego. Atando el largo al alto de la propia lengua, el motivo se ve
        # igual de bien en el capo que en el costado sin tocar nada.
        L = min(L, raiz + hb * float(p.get("esbeltez", 8.0)))
        # la punta se va hacia un lado, alternando: es lo que da el lameteo
        yt = yc + (hb * 0.42 if i % 2 else -hb * 0.42)
        y0, y1 = yc - hb * alto / 2, yc + hb * alto / 2
        r0, r1 = (apex, apex) if raiz_en_punta else (y0, y1)
        pol = (_bez((raiz, r0), (raiz + (L - raiz) * 0.45, y0 - hb * 0.10), (L, yt))
               + _bez((L, yt), (raiz + (L - raiz) * 0.35, y1 + hb * 0.30), (raiz, r1)))
        if paradas:
            m = Image.new("L", (w, h), 0)
            ImageDraw.Draw(m).polygon(pol, fill=255)
            franja = _degradado_lineal(w, h, raiz, L, paradas)
            franja.putalpha(m)
            cap.alpha_composite(franja)
            if borde:
                d.polygon(pol, outline=borde + (255,))
        else:
            d.polygon(pol, fill=c + (255,),
                      outline=(borde + (255,)) if borde else None)
    return cap


def llamas(mask, p):
    """Llamas que SALEN DE UN BORDE de la pieza y lamen hacia atras.

    Es el mismo problema que la boca de tiburon: el modelo dibuja unas llamas
    estupendas flotando en medio de un cuadrado. Unas llamas de wrap nacen en el
    filo del morro y se estiran hacia la cola, y eso es geometria pegada a un
    borde, no una ilustracion.
    """
    w, h = mask.size
    lado = p.get("desde") or "morro"
    if lado == "morro":
        lado = LADO_MORRO.get(int(p.get("rot", 180)) % 360, "izquierda")
    # todo se dibuja con el fuego saliendo de la IZQUIERDA y luego se gira: una
    # sola geometria en vez de cuatro que se desincronizan al tocar una
    tumbado = lado in ("arriba", "abajo")
    W, H = (h, w) if tumbado else (w, h)
    largo = float(p.get("alto", 0.55))            # se reaprovecha: cuanto lamen
    c_fuera = color(p.get("color_encia"), (214, 40, 20))
    c_dentro = color(p.get("color_diente"), (255, 190, 40))
    c_linea = color(p.get("color_linea"), (18, 18, 18)) if p.get("contorno") else None
    paradas = [pp for pp in (p.get("paradas") or []) if pp and len(pp) >= 2]
    raiz_en_punta = bool(p.get("raiz_en_punta"))

    if len(paradas) >= 2:
        # UN DEGRADADO DE VERDAD, por lengua, de la raiz a la punta: sustituye a
        # las dos capas planas de abajo, que solo daban dos tonos con un canto duro
        # entre ellos.
        cap = _lenguas(W, H, p, largo, 1.0, c_fuera, c_linea, paradas=paradas,
                       raiz_en_punta=raiz_en_punta)
    else:
        # DOS CAPAS, y la de dentro claramente mas corta y mas estrecha. Con las dos
        # parecidas (0,62 y 0,55) el amarillo se come al rojo y el capo sale como una
        # mancha naranja.
        cap = _lenguas(W, H, p, largo, 1.0, c_fuera, c_linea, raiz_en_punta=raiz_en_punta)
        if p.get("dos_colores", True):
            cap.alpha_composite(_lenguas(W, H, p, largo * 0.62, 0.40, c_dentro,
                                         raiz_en_punta=raiz_en_punta))

    if lado == "derecha":
        cap = cap.transpose(Image.FLIP_LEFT_RIGHT)
    elif lado == "arriba":
        cap = cap.transpose(Image.ROTATE_270)
    elif lado == "abajo":
        cap = cap.transpose(Image.ROTATE_90)
    m8 = mask.point(lambda v: 255 if v > 127 else 0)
    cap.putalpha(Image.composite(cap.getchannel("A"), Image.new("L", (w, h), 0), m8))
    return cap


def tramado(mask, p):
    """El TEJIDO: fibra de carbono, hexagonos, chapa de diamante o malla.

    Va aqui y no en el shader del visor a proposito. La fibra de carbono de un
    juego se dibuja en la tarjeta grafica y no existe en ningun fichero; aqui el
    PNG ES el producto —se imprime en vinilo—, asi que un carbono que solo se
    viera en el 3D seria un carbono que no se puede pegar en el coche.

    El BRILLO lo pone el mapa de material (`acabado.py`); el DIBUJO lo pone esto.
    Son las dos mitades de lo mismo y ninguna sirve sola: el tramado sin material
    es tela mate, y el material sin tramado es plastico gris oscuro.
    """
    w, h = mask.size
    c1 = color(p.get("color_diente"), (26, 26, 28))       # el hilo en sombra
    c2 = color(p.get("color_encia"), (58, 60, 66))        # el hilo iluminado
    paso = max(4, int(min(w, h) * float(p.get("grosor", 0.055))))
    y, x = np.mgrid[0:h, 0:w].astype(float)
    ang = np.radians(float(p.get("giro_tramado", 0)))
    if ang:
        x, y = (x * np.cos(ang) + y * np.sin(ang), -x * np.sin(ang) + y * np.cos(ang))
    tipo = p.get("tejido") or "carbono"

    if tipo == "carbono":
        # SARGA 2x2, que es el tejido de la fibra de verdad: cuadros que alternan
        # en tablero de ajedrez, y dentro de cada uno el hilo brilla por el centro
        # y cae en los bordes, porque un hilo es un cilindro. Sin la alternancia
        # sale una rejilla de ventanas, que es el carbono falso de siempre.
        cx, cy = np.floor(x / paso), np.floor(y / paso)
        alterna = ((cx + cy) % 2 == 0)
        fx, fy = (x / paso) % 1.0, (y / paso) % 1.0
        bri = np.where(alterna, 1.0 - 2.2 * np.abs(fy - 0.5),
                       1.0 - 2.2 * np.abs(fx - 0.5))
        v = np.clip(0.45 + 0.55 * bri, 0.0, 1.0)
    elif tipo == "hexagono":
        # la celdilla sale de la distancia al centro mas cercano de DOS rejillas
        # desplazadas media casilla: teselar hexagonos sin trigonometria
        px, py = x / (paso * 1.732), y / paso
        a = np.abs((px % 1.0) - 0.5) + np.abs((py % 1.0) - 0.5)
        b = np.abs(((px + 0.5) % 1.0) - 0.5) + np.abs(((py + 0.5) % 1.0) - 0.5)
        v = np.clip((np.minimum(a, b) - 0.18) * 6.0, 0.0, 1.0)
    elif tipo == "diamante":
        d1 = np.abs(((x + y) / paso) % 2.0 - 1.0)
        d2 = np.abs(((x - y) / paso) % 2.0 - 1.0)
        v = np.clip((np.minimum(d1, d2) - 0.30) * 4.0, 0.0, 1.0)
    else:                                   # malla: rejilla de hilos finos
        v = np.where(((x % paso) < paso * 0.25) | ((y % paso) < paso * 0.25), 0.0, 1.0)

    tela = np.stack([c1[i] + (c2[i] - c1[i]) * v for i in range(3)], axis=2)
    cap = Image.fromarray(np.dstack([tela.astype(np.uint8),
                                     np.full((h, w), 255, np.uint8)]), "RGBA")
    cap.putalpha(mask.point(lambda t: 255 if t > 127 else 0))
    return cap


def chevron(mask, p):
    """Galones en V, uno tras otro, con la punta hacia el morro.

    Sin esta funcion, `dibuja` devolvia una capa vacia sin decir nada para el motivo
    «chevron», y el capo salia liso.

    Las medidas van a lo largo del coche y son fracciones de la pieza: `paso`, de un galon al
    siguiente; `grosor`, lo gordo de cada uno; `centro`, por donde va el del medio. Sin decir
    nada, los que se pidan en `dientes` llenan la pieza y dejan tanto hueco como galon.
    `ancho` es cuanto de la pieza cruzan, y `punta`, lo que avanza la V por cada paso de lado.
    """
    w, h = mask.size
    lado = p.get("desde") or "morro"
    if lado == "morro":
        lado = LADO_MORRO.get(int(p.get("rot", 180)) % 360, "abajo")
    # se dibuja con la punta hacia ABAJO y luego se gira, como las llamas
    tumbado = lado in ("izquierda", "derecha")
    W, H = (h, w) if tumbado else (w, h)
    n = max(1, int(p.get("dientes", 3)))
    paso = H * float(p.get("paso") or 1.0 / n)
    grosor = max(2.0, H * float(p["grosor"]) if p.get("grosor") else paso / 2.0)
    medio = W * float(p.get("ancho", 1.0)) / 2.0
    punta = medio * float(p.get("punta", 0.5))
    centro = H * float(p.get("centro", 0.5))
    # a cuatro veces su tamano y reducido: son diagonales, y a su tamano salen con escalones
    K = 4
    m = Image.new("L", (W * K, H * K), 0)
    d = ImageDraw.Draw(m)
    for i in range(n):
        # `centro` es el del brazo a media altura, asi el grupo queda centrado en la pieza
        y = centro + (i - (n - 1) / 2.0) * paso - punta / 2.0
        a, b = y - grosor / 2.0, y + grosor / 2.0
        d.polygon([(K * q[0], K * q[1]) for q in (
            (W / 2.0 - medio, a), (W / 2.0, a + punta), (W / 2.0 + medio, a),
            (W / 2.0 + medio, b), (W / 2.0, b + punta), (W / 2.0 - medio, b))], fill=255)
    m = m.resize((W, H), Image.LANCZOS)
    giro = {"abajo": None, "arriba": Image.ROTATE_180, "izquierda": Image.ROTATE_270,
            "derecha": Image.ROTATE_90}[lado]
    if giro is not None:
        m = m.transpose(giro)
    cap = Image.new("RGBA", (w, h), color(p.get("color_diente"), (255, 255, 255)) + (255,))
    m8 = mask.point(lambda v: 255 if v > 127 else 0)
    cap.putalpha(Image.composite(m, Image.new("L", (w, h), 0), m8))
    return cap


# LOS TEJIDOS QUE `tramado` SABE DIBUJAR, con su nombre para el desplegable. La
# lista sale de aqui y viaja por `/api/inicio`: escrita otra vez en el .js, el dia
# que se anada uno la interfaz ofreceria algo que el motor no conoce, y `tramado`
# lo resolveria como «malla» sin dar ningun error. Es la leccion de
# `preguntar-al-nodo`, aplicada al propio motor.
TEJIDOS = [
    ("carbono", "Fibra de carbono (sarga 2x2)"),
    ("hexagono", "Panal de abeja"),
    ("diamante", "Chapa de diamante"),
    ("malla", "Malla / rejilla"),
]

MOTIVOS = {
    "dientes": ("Boca de tiburon (dientes en el borde de abajo)", dientes),
    "franja": ("Franjas rectas de lado a lado", franja),
    "filete": ("Filete siguiendo el contorno de la pieza", filete),
    "llamas": ("Llamas desde el morro", llamas),
    "tramado": ("Tejido: carbono, hexagonos, diamante o malla", tramado),
    "chevron": ("Galones en V hacia el morro", chevron),
}


def dibuja(mask, p):
    """mask = mascara del panel en su VISTA DERECHA. Devuelve la capa RGBA."""
    f = MOTIVOS.get(p.get("motivo") or "dientes")
    if not f:
        return Image.new("RGBA", mask.size, (0, 0, 0, 0))
    cap = f[1](mask, p)
    if p.get("suave"):
        cap = cap.filter(ImageFilter.SMOOTH)
    return cap
