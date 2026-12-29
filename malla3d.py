# -*- coding: utf-8 -*-
"""Saca de un .blend la malla que ensena el visor 3D (`visor3d.html`).

    blender --background coche.blend --python malla3d.py -- malla/<modelo>.bin OBJETIVO

Escribe `<modelo>.bin` y, al lado, `<modelo>.json`. El visor espera el coche con el
morro hacia -Y, el costado izquierdo hacia +X y el techo hacia +Z, en metros: si el
.blend viene de otra forma, se gira y se escala antes en Blender.

**El reparto es por SUPERFICIE, no por objeto.** Medido en un coche real: de sus
2.181.660 triangulos, las cuatro ruedas se llevan el 30 % en 1,9 m2 de chapa, y
cuatro piezas de 0,008 m2 traen 45.632 triangulos cada una. Un `decimate` con la
misma proporcion para todos reparte el presupuesto igual: la carroceria se
quedaba con un tercio y por eso se veia poco fina.

Aqui cada objeto recibe triangulos segun los METROS CUADRADOS que ocupa, asi que
la densidad sale pareja por todo el coche. Y lo que no se ve desde fuera —el
interior, 14,7 m2 de los 78,6— cobra a cuarto de densidad: esta detras del
cristal y no lleva vinilo nunca.

Por vertice van posicion, normal y **piel**: cuanto de "esta en la chapa de
fuera" tiene, que es lo que decide si ahi puede haber vinilo. La piel se calcula
AQUI y no en el navegador porque necesita ver la malla entera —el maximo de
carroceria en cada celda— y el shader solo ve un fragmento cada vez.

Todo en memoria: el .blend de origen no se toca ni se guarda.
"""
import json
import os
import sys

import bpy
import numpy as np

arg = sys.argv[sys.argv.index("--") + 1:]
SAL = arg[0]
OBJETIVO = int(arg[1]) if len(arg) > 1 else 400000
CELDA, TOL, MIN_H = 0.06, 0.10, 0.40
DENTRO = 0.25      # densidad de lo que no se ve desde fuera, en tanto por uno
ES_PIEL = 0.15     # con menos de este trozo de area en la piel, es de dentro


def mundo(ob):
    """Vertices en coordenadas del mundo y triangulos, con modificadores puestos."""
    me = ob.data
    me.calc_loop_triangles()
    co = np.empty(len(me.vertices)*3, np.float64)
    me.vertices.foreach_get("co", co)
    M = np.array(ob.matrix_world.to_4x4())
    v = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
    t = np.empty(len(me.loop_triangles)*3, np.int32)
    me.loop_triangles.foreach_get("vertices", t)
    return v, t.reshape(-1, 3)


def rejilla(pos, mn, mx):
    """Los extremos de carroceria por celda, para saber que esta en la piel."""
    nY = int((mx[1]-mn[1])/CELDA) + 2
    nZ = int((mx[2]-mn[2])/CELDA) + 2
    nX = int((mx[0]-mn[0])/CELDA) + 2
    g = {"xp": np.full((nY, nZ), -1e9), "xn": np.full((nY, nZ), 1e9),
         "yp": np.full((nX, nZ), -1e9), "yn": np.full((nX, nZ), 1e9),
         "n": (nX, nY, nZ), "mn": mn}
    iy = np.clip(((pos[:, 1]-mn[1])/CELDA).astype(int), 0, nY-1)
    iz = np.clip(((pos[:, 2]-mn[2])/CELDA).astype(int), 0, nZ-1)
    ix = np.clip(((pos[:, 0]-mn[0])/CELDA).astype(int), 0, nX-1)
    np.maximum.at(g["xp"], (iy, iz), pos[:, 0])
    np.minimum.at(g["xn"], (iy, iz), pos[:, 0])
    np.maximum.at(g["yp"], (ix, iz), pos[:, 1])
    np.minimum.at(g["yn"], (ix, iz), pos[:, 1])
    return g


def piel_de(g, pos, nor):
    nX, nY, nZ = g["n"]
    mn = g["mn"]
    iy = np.clip(((pos[:, 1]-mn[1])/CELDA).astype(int), 0, nY-1)
    iz = np.clip(((pos[:, 2]-mn[2])/CELDA).astype(int), 0, nZ-1)
    ix = np.clip(((pos[:, 0]-mn[0])/CELDA).astype(int), 0, nX-1)
    comp = np.stack([-nor[:, 0], nor[:, 0], -nor[:, 1], nor[:, 1]], 1)
    mejor = comp.argmax(1)
    dist = np.stack([pos[:, 0]-g["xn"][iy, iz], g["xp"][iy, iz]-pos[:, 0],
                     pos[:, 1]-g["yn"][ix, iz], g["yp"][ix, iz]-pos[:, 1]], 1)
    d = dist[np.arange(len(pos)), mejor]
    # de lado O hacia arriba: el capo y el techo tambien llevan vinilo
    arriba = nor[:, 2] > 0.55
    lateral = comp.max(1) >= MIN_H
    return ((lateral | arriba) & (d <= TOL)).astype(np.float32)


def normales(ob):
    me = ob.data
    nr = np.empty(len(me.vertices)*3, np.float64)
    me.vertices.foreach_get("normal", nr)
    M = np.array(ob.matrix_world.to_4x4())
    n = nr.reshape(-1, 3) @ M[:3, :3].T
    return n / np.maximum(1e-9, np.linalg.norm(n, axis=1))[:, None]


# --- 1) modificadores aplicados, SIN juntar todavia ---------------------------
bpy.ops.object.select_all(action="DESELECT")
mallas = [o for o in bpy.data.objects if o.type == "MESH"]
for o in mallas:
    o.select_set(True)
bpy.context.view_layer.objects.active = mallas[0]
bpy.ops.object.convert(target="MESH")
mallas = [o for o in bpy.data.objects if o.type == "MESH"]

datos, todo = [], []
for ob in mallas:
    v, t = mundo(ob)
    if len(t) == 0:
        continue
    a = v[t[:, 0]]; b = v[t[:, 1]]; c = v[t[:, 2]]
    ar = 0.5*np.linalg.norm(np.cross(b-a, c-a), axis=1)
    datos.append({"ob": ob, "v": v, "t": t, "ar": ar})
    todo.append(v)
P = np.concatenate(todo)
mn, mx = P.min(0), P.max(0)
print("JUNTABLE %d objetos · %d triangulos · caja %s .. %s"
      % (len(datos), sum(len(d["t"]) for d in datos),
         np.round(mn, 3).tolist(), np.round(mx, 3).tolist()))

# --- 2) quien esta en la piel de fuera y quien no -----------------------------
g = rejilla(P, mn, mx)
for d in datos:
    pl = piel_de(g, d["v"], normales(d["ob"]))
    cara = pl[d["t"]].max(1) > 0.5           # el triangulo toca la piel
    d["area"] = float(d["ar"].sum())
    d["area_piel"] = float(d["ar"][cara].sum())
    d["fuera"] = d["area_piel"] >= ES_PIEL*max(1e-9, d["area"])

A_f = sum(d["area"] for d in datos if d["fuera"])
A_d = sum(d["area"] for d in datos if not d["fuera"])
print("PIEL %.1f m2 en %d objetos · DENTRO %.1f m2 en %d"
      % (A_f, sum(1 for d in datos if d["fuera"]),
         A_d, sum(1 for d in datos if not d["fuera"])))


# --- 3) el reparto: misma densidad por metro cuadrado -------------------------
def reparte(D):
    return [min(len(d["t"]),
                int(D*d["area"]*(1.0 if d["fuera"] else DENTRO)))
            for d in datos]


lo, hi = 0.0, 1e7
for _ in range(60):                     # el tope por objeto hace la suma no lineal
    D = (lo+hi)/2
    if sum(reparte(D)) < OBJETIVO:
        lo = D
    else:
        hi = D
obj_t = reparte((lo+hi)/2)
print("DENSIDAD %.0f triangulos/m2 en la piel · reparto %d triangulos"
      % ((lo+hi)/2, sum(obj_t)))

# --- 4) decimar cada objeto a lo suyo ----------------------------------------
for d, dest in zip(datos, obj_t):
    n = len(d["t"])
    if dest >= n or dest <= 0:
        continue
    ob = d["ob"]
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    m = ob.modifiers.new("dec", "DECIMATE")
    m.ratio = dest/float(n)
    bpy.ops.object.modifier_apply(modifier=m.name)

# --- 5) juntar y escribir -----------------------------------------------------
bpy.ops.object.select_all(action="DESELECT")
mallas = [o for o in bpy.data.objects if o.type == "MESH"]
for o in mallas:
    o.select_set(True)
bpy.context.view_layer.objects.active = mallas[0]
bpy.ops.object.join()
ob = bpy.context.view_layer.objects.active
me = ob.data
me.calc_loop_triangles()
print("JUNTADO %d triangulos" % len(me.loop_triangles))

M = np.array(ob.matrix_world.to_4x4())
co = np.empty(len(me.vertices)*3, np.float64)
me.vertices.foreach_get("co", co)
pos = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
nor = normales(ob)
tri = np.empty(len(me.loop_triangles)*3, np.int32)
me.loop_triangles.foreach_get("vertices", tri)
tri = tri.reshape(-1, 3)

mn, mx = pos.min(0), pos.max(0)
piel = piel_de(rejilla(pos, mn, mx), pos, nor)
print("PIEL %d de %d vertices (%.1f%%)"
      % (int(piel.sum()), len(piel), 100.0*piel.mean()))

vert = np.concatenate([pos.astype(np.float32), nor.astype(np.float32),
                       piel[:, None]], 1).astype("<f4")
idx = tri.astype("<u4")
with open(SAL, "wb") as f:
    f.write(vert.tobytes())
    f.write(idx.tobytes())
json.dump({"vertices": int(len(pos)), "triangulos": int(len(tri)),
           "flotantes_por_vertice": 7,
           "min": mn.tolist(), "max": mx.tolist(),
           "bytes_vertices": int(vert.nbytes), "bytes_indices": int(idx.nbytes)},
          open(os.path.splitext(SAL)[0] + ".json", "w"), indent=1)
print("GUARDADO %s  %.2f MB" % (SAL, (vert.nbytes+idx.nbytes)/1e6))
