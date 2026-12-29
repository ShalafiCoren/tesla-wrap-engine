# -*- coding: utf-8 -*-
"""visor.py — sirve el visor 3D (`visor3d.html`) y lo que pide: la malla, el mapa de
piezas, la vista previa del wrap y su mapa de material.

    python visor.py                          sin receta: ensena el mapa de piezas
    python visor.py recetas/ejemplo.json     con esa receta
    python visor.py mi_wrap.png              con la receta que lleva dentro el PNG
    python visor.py ... --puerto 8807        otro puerto (0 = uno libre cualquiera)

Solo escucha en 127.0.0.1. No abre ningun navegador: escribe la URL. Se cierra con Ctrl+C.

El coche sale de `malla/<modelo>.bin` (lo hace `malla3d.py` desde un .blend, o
`crea_demo.py` para el coche de demostracion). Sin malla, el visor lo dice.

LA VISTA PREVIA NO GENERA NADA CON IA. Lo que no este ya en el cache sale con su color de
relleno (`solo_lo_que_hay`): mirar como queda no puede disparar la tarjeta por sorpresa.
"""
from __future__ import annotations

import base64
import http.server
import io
import json
import os
import re
import socket
import sys
import threading
import time
import urllib.parse

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)

import numpy as np                             # noqa: E402
from PIL import Image                          # noqa: E402

import acabado                                 # noqa: E402
import componer                                # noqa: E402
import config                                  # noqa: E402
import motor                                   # noqa: E402
import piezas3d                                # noqa: E402
import referencia                              # noqa: E402
import zonas                                   # noqa: E402

PUERTO = 8807
MAX_CUERPO = 40 * 1024 * 1024
_MODELO_OK = re.compile(r"^[a-z0-9_]{1,40}$")
# QUE MALLA LE TOCA A CADA MODELO. No es uno a uno: el Standard y el Performance de
# 2024 son la misma carroceria; lo que cambia es el DESPIECE del vinilo, no la chapa.
# Un modelo sin malla NO cae al de al lado: se dice.
MALLA_DE = {"model3_2024_perf": "model3_2024_sp"}
_lock = threading.Lock()                       # motor.compone no es para dos a la vez


# --- lo que se ensena sin generar ---------------------------------------------------
def todos_los_specs(receta):
    """Todo lo que habria que generar: zonas, el fondo si es patron, y pegatinas."""
    specs = list((receta.get("zonas") or {}).values())
    fo = receta.get("fondo") or {}
    if fo.get("tipo") == "patron":
        specs.append(fo)
    for p in (receta.get("pegatinas") or []):
        # LAS QUE NO PASAN POR EL MODELO, y la lista tiene que estar COMPLETA: una capa
        # puede arrastrar un prompt de cuando era otra cosa, y sin este filtro se
        # contaria como pendiente algo que al componer resuelve la forma o el texto.
        if p.get("clase") in motor.formas.SIN_TARJETA:
            continue
        if (p.get("prompt") or "").strip():
            specs.append(dict(p, tipo="pegatina"))
    return specs


def faltan(receta):
    """Lo que NO esta en el cache: lo unico que costaria GPU."""
    fs = []
    for sp in todos_los_specs(receta):
        if sp.get("tipo") in ("patron", "dibujo", "pegatina"):
            r = os.path.join(motor.CACHE, motor.clave(sp) + ".png")
            if not os.path.exists(r) and sp not in fs:
                fs.append(sp)
    return fs


def solo_lo_que_hay(rec):
    """(receta_limpia, claves_pendientes): lo que NO esta generado, sustituido por su
    relleno. Una zona sin fondo propio se deja HEREDAR, que es lo que se vera debajo;
    una pegatina sin generar no se dibuja."""
    pend = {motor.clave(s) for s in faltan(rec)}
    limpia = json.loads(json.dumps(rec))
    for k, sp in list((limpia.get("zonas") or {}).items()):
        if motor.clave(sp) in pend:
            limpia["zonas"][k] = ({"tipo": "color", "color": sp["color"]}
                                  if sp.get("fondo") != "nada" and sp.get("color")
                                  else {"tipo": "heredar"})
    fo = limpia.get("fondo") or {}
    if fo.get("tipo") == "patron" and motor.clave(fo) in pend:
        limpia["fondo"] = {"tipo": "color", "color": "#1b2430"}
    limpia["pegatinas"] = [p for p in (limpia.get("pegatinas") or [])
                           if motor.clave(dict(p, tipo="pegatina")) not in pend]
    return limpia, pend


def mapa_coloreado(modelo):
    """El mapa de piezas para MIRARLO: cada pieza de su color, transparente fuera."""
    lab, fichas = motor.zonas_de(modelo)
    a = np.zeros(lab.shape + (4,), np.uint8)
    for f in fichas:
        a[lab == f["id"]] = zonas.PAL.get(f["slug"], (200, 200, 200)) + (255,)
    b = io.BytesIO()
    Image.fromarray(a, "RGBA").save(b, "PNG")
    return b.getvalue()


# --- el servidor ----------------------------------------------------------------------
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    receta = None                  # la que llega por la linea de ordenes
    origen = ""

    def log_message(self, *a):
        pass

    def _env(self, cod, tipo, datos, cache=False, extra=None):
        if isinstance(datos, str):
            datos = datos.encode("utf-8")
        self.send_response(cod)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(datos)))
        for k, v in (extra or {}).items():
            self.send_header(k, str(v))
        if not cache:
            self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(datos)
        except OSError:
            pass

    def _json(self, o, cod=200):
        self._env(cod, "application/json; charset=utf-8", json.dumps(o, ensure_ascii=False))

    def _modelo(self, q):
        mo = (q.get("modelo") or ["demo"])[0]
        if not _MODELO_OK.match(mo):
            raise ValueError("modelo no valido: %r" % mo)
        return mo

    def _pagina(self):
        with io.open(os.path.join(AQUI, "visor3d.html"), encoding="utf-8") as f:
            html = f.read()
        if H.receta is not None:
            js = json.dumps(H.receta, ensure_ascii=False).replace("</", "<\\/")
            pon = ("<script>window.RECETA_SERVIDOR = %s; window.RECETA_ORIGEN = %s;</script>\n"
                   % (js, json.dumps(H.origen)))
            html = html.replace("<script>", pon + "<script>", 1)
        return html

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        try:
            if u.path in ("/", "/3d", "/index.html"):
                return self._env(200, "text/html; charset=utf-8", self._pagina())
            if u.path == "/api/receta":
                return self._json({"receta": H.receta})
            if u.path in ("/api/malla3d/meta", "/api/malla3d"):
                mo = self._modelo(q)
                ma = MALLA_DE.get(mo, mo)
                nom = motor.MODELOS.get(mo, (mo,))[0]
                ext = "json" if u.path.endswith("meta") else "bin"
                r = os.path.join(config.MALLA, "%s.%s" % (ma, ext))
                if not os.path.exists(r):
                    return self._json({"error": "No hay malla 3D del %s (falta %s). Se saca "
                                                "de un .blend con malla3d.py." % (nom, r)}, 404)
                if ext == "json":
                    with io.open(r, encoding="utf-8") as f:
                        d = json.load(f)
                    d["coche"] = nom
                    d["malla"] = ma
                    return self._json(d)
                with open(r, "rb") as f:
                    return self._env(200, "application/octet-stream", f.read(), cache=True)
            if u.path == "/api/idmap":
                # EL ID EN EL ROJO, sin colorear: el shader necesita el numero exacto, y
                # se lee con NEAREST — un pixel interpolado entre la pieza 3 y la 5 daria
                # 4, que es otra pieza
                lab, _f = motor.zonas_de(self._modelo(q))
                a = np.zeros(lab.shape + (4,), np.uint8)
                a[:, :, 0] = lab.astype(np.uint8)
                a[:, :, 3] = 255
                b = io.BytesIO()
                Image.fromarray(a, "RGBA").save(b, "PNG")
                return self._env(200, "image/png", b.getvalue(), cache=True)
            if u.path == "/api/mapa":
                return self._env(200, "image/png", mapa_coloreado(self._modelo(q)))
            if u.path == "/api/piezas3d":
                mo = self._modelo(q)
                # «volver al defecto» devuelve los rectangulos de fabrica pero NO borra lo
                # marcado a mano: se deshace lo barato, no lo caro
                d = piezas3d.lee(mo)
                if (q.get("defecto") or [""])[0]:
                    d["piezas"] = piezas3d._completa(
                        [dict(p) for p in piezas3d.POR_DEFECTO.get(mo, [])])
                _lab, fichas = motor.zonas_de(mo)
                d["fichas"] = [{"slug": f["slug"], "titulo": f["titulo"], "id": f["id"],
                                "caja": f["caja"], "rot": f["rot"]} for f in fichas]
                return self._json(d)
            return self._json({"error": "no existe %s" % u.path}, 404)
        except (ValueError, FileNotFoundError) as e:
            return self._json({"error": str(e)}, 400 if isinstance(e, ValueError) else 404)
        except Exception as e:                  # el visor lo ensena en su caja de error
            return self._json({"error": "%s: %s" % (type(e).__name__, e)}, 500)

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_CUERPO:
                return self._json({"error": "cuerpo demasiado grande"}, 413)
            cuerpo = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
            if u.path in ("/api/previo", "/api/material"):
                limpia, pend = solo_lo_que_hay(cuerpo.get("receta") or {})
                mo = limpia.get("modelo") or "model3"
                if not _MODELO_OK.match(str(mo)):
                    raise ValueError("modelo no valido: %r" % mo)
                with _lock:
                    if u.path == "/api/previo":
                        im = motor.compone(limpia)
                        extra = {"X-Faltan": len(pend)}
                    else:
                        im = acabado.compone_material(limpia)
                        extra = {"X-Faltan": len(pend),
                                 "X-Acabados": ", ".join(acabado.cuales(limpia))}
                b = io.BytesIO()
                im.save(b, "PNG")
                return self._env(200, "image/png", b.getvalue(), extra=extra)
            if u.path == "/api/piezas3d":
                ps = cuerpo.get("piezas") or []
                if not ps:
                    return self._json({"error": "no llego ninguna pieza"}, 400)
                mo = cuerpo.get("modelo") or "demo"
                if not _MODELO_OK.match(str(mo)):
                    raise ValueError("modelo no valido: %r" % mo)
                r = piezas3d.guarda(mo, ps, cuerpo.get("pintado") or "",
                                    cuerpo.get("vertices") or 0, cuerpo.get("formato") or 2)
                return self._json({"ok": True, "ruta": os.path.basename(r)})
            if u.path == "/api/sube":
                # la imagen llega en base64 dentro del JSON: para unos megas por localhost
                # el 33 % que engorda no se nota, y no hace falta parsear multipart
                d = (cuerpo.get("datos") or "").split(",", 1)[-1]
                if not d:
                    return self._json({"error": "no llego ninguna imagen"}, 400)
                try:
                    k = referencia.guarda(base64.b64decode(d))
                except Exception as e:
                    return self._json({"error": "no pude leer esa imagen: %s" % e}, 400)
                return self._json({"ok": True, "k": k, "paleta": referencia.paleta(k, 8)})
            return self._json({"error": "no existe %s" % u.path}, 404)
        except (ValueError, FileNotFoundError) as e:
            return self._json({"error": str(e)}, 400 if isinstance(e, ValueError) else 404)
        except Exception as e:
            return self._json({"error": "%s: %s" % (type(e).__name__, e)}, 500)


class Servidor(http.server.ThreadingHTTPServer):
    # EN WINDOWS, SO_REUSEADDR DEJA ESCUCHAR EN UN PUERTO QUE YA USA OTRO, sin error: las
    # peticiones irian al que llego antes. Aqui el puerto se pide en exclusiva.
    allow_reuse_address = False
    daemon_threads = True

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def puerto_ocupado(puerto):
    if not puerto:
        return False
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", puerto)) == 0


def arranca(puerto=PUERTO, receta=None):
    """El servidor, ya escuchando (sin servir todavia). Devuelve (servidor, url)."""
    if puerto_ocupado(puerto):
        raise SystemExit("el puerto %d ya esta en uso: elige otro con --puerto" % puerto)
    H.receta = receta
    H.origen = "%d-%d" % (int(time.time()), hash(json.dumps(receta, sort_keys=True)) & 0xffffff)
    srv = Servidor(("127.0.0.1", puerto), H)
    return srv, "http://127.0.0.1:%d/" % srv.server_address[1]


def main(argv):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    puerto = PUERTO
    if "--puerto" in argv:
        puerto = int(argv[argv.index("--puerto") + 1])
    args = [a for i, a in enumerate(argv)
            if not a.startswith("--") and (i == 0 or argv[i - 1] != "--puerto")]
    receta = componer.lee(args[0]) if args else None
    srv, url = arranca(puerto, receta)
    print("visor en %s  (modelo: %s). Ctrl+C para cerrar." % (
        url, (receta or {}).get("modelo", "sin receta")), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
