"""Blender scene for "Cutting a Firing Rocket in Half Until the Smallest Thing" (Cycles CPU, posed per frame).

One box on a soft studio floor, one cleaver, 19 worlds. Mesh levels (the rocket and its engine down to one cooling
channel, then a copper crystal, an atom, a nucleus...) sit in a glass box and are clipped to it in the shader; their
cut faces come from back faces ("caps"), so every cut shows a clean, coloured cross-section. Field levels (copper
grains, fatigue cells, dislocations, chromium clusters, empty space) fill the box with a 3D pattern in shader nodes,
so any cut face shows the right inside.
Renders RGBA with a transparent background (the studio gradient and graphics are added in post), only inside the
screen box of what moves.

Usage: python3 scene.py <out_dir> [--frames a,b,c | --keys] [--res 1920x1080] [--spp 24]
"""
import bpy  # noqa: I001
import bmesh
import math
import os
import sys

import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import levels as L  # noqa: E402
import pose as P  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]
OUT = args[0]
RES = tuple(int(v) for v in args[args.index("--res") + 1].split("x")) if "--res" in args else (1280, 720)
SPP = int(args[args.index("--spp") + 1]) if "--spp" in args else 8
os.makedirs(OUT, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
col = scene.collection
V = Vector


# ================================================================= helpers
def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    return m, nt, nt.nodes["Material Output"]


def node(nt, kind, **inputs):
    n = nt.nodes.new(kind)
    for k, v in inputs.items():
        n.inputs[k].default_value = v
    return n


def math_node(nt, op, a=None, b=None):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = op
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            nt.links.new(v, n.inputs[i])
    return n.outputs[0]


def outside_box(nt):
    """1 where the shading point lies outside the instancer's clip box (custom props bmin / bmax)."""
    geo = node(nt, "ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Position"], sep.inputs[0])
    out = None
    for key, op in (("bmin", "LESS_THAN"), ("bmax", "GREATER_THAN")):
        at = nt.nodes.new("ShaderNodeAttribute")
        at.attribute_type = "INSTANCER"
        at.attribute_name = key
        sa = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(at.outputs["Vector"], sa.inputs[0])
        for ax in "XYZ":
            v = math_node(nt, op, sep.outputs[ax], sa.outputs[ax])
            out = v if out is None else math_node(nt, "MAXIMUM", out, v)
    return out


def clip_wrap(m, cap=None, cap_emit=0.25):
    """Clip a content material to its instancer's box; back faces become a flat cross-section colour."""
    nt = m.node_tree
    outn = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    src = outn.inputs[0].links[0].from_socket
    if cap is not None:
        geo = node(nt, "ShaderNodeNewGeometry")
        df = node(nt, "ShaderNodeBsdfDiffuse", Color=(*cap, 1))
        em = node(nt, "ShaderNodeEmission", Color=(*cap, 1), Strength=cap_emit)
        ad = nt.nodes.new("ShaderNodeAddShader")
        nt.links.new(df.outputs[0], ad.inputs[0])
        nt.links.new(em.outputs[0], ad.inputs[1])
        mx = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(geo.outputs["Backfacing"], mx.inputs[0])
        nt.links.new(src, mx.inputs[1])
        nt.links.new(ad.outputs[0], mx.inputs[2])
        src = mx.outputs[0]
    tr = node(nt, "ShaderNodeBsdfTransparent")
    mx2 = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(outside_box(nt), mx2.inputs[0])
    nt.links.new(src, mx2.inputs[1])
    nt.links.new(tr.outputs[0], mx2.inputs[2])
    nt.links.new(mx2.outputs[0], outn.inputs[0])
    m.blend_method = "BLEND" if hasattr(m, "blend_method") else None
    return m


def solid(name, base, rough=0.45, cap=None, sss=0.0, coat=0.0, metal=0.0, emit=0.0, cap_emit=0.25):
    m, nt, out = new_mat(name)
    p = node(nt, "ShaderNodeBsdfPrincipled", Roughness=rough, Metallic=metal)
    p.inputs["Base Color"].default_value = (*base, 1)
    p.inputs["Coat Weight"].default_value = coat
    p.inputs["Subsurface Weight"].default_value = sss
    if emit:
        p.inputs["Emission Color"].default_value = (*base, 1)
        p.inputs["Emission Strength"].default_value = emit
    nt.links.new(p.outputs[0], out.inputs[0])
    return clip_wrap(m, cap, cap_emit)


def glow(name, color, strength, edge=2.0, alpha=1.0):
    """Soft glow that fades toward the silhouette, clipped to the box."""
    m, nt, out = new_mat(name)
    em = node(nt, "ShaderNodeEmission", Color=(*color, 1), Strength=strength)
    tr = node(nt, "ShaderNodeBsdfTransparent")
    lw = node(nt, "ShaderNodeLayerWeight", Blend=0.5)
    inv = math_node(nt, "SUBTRACT", 1.0, lw.outputs["Facing"])
    pw = math_node(nt, "POWER", inv, edge)
    a = math_node(nt, "MULTIPLY", pw, alpha)
    mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(a, mx.inputs[0])
    nt.links.new(tr.outputs[0], mx.inputs[1])
    nt.links.new(em.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs[0])
    return clip_wrap(m)


def mesh(name, verts, faces, mat, coll, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata(np.asarray(verts, float).tolist(), [], faces)
    if smooth:
        me.shade_smooth()
    o = bpy.data.objects.new(name, me)
    o.data.materials.append(mat)
    coll.objects.link(o)
    return o


def uv_vf(u=48, v=24):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=u, v_segments=v, radius=1.0)
    vv = np.array([x.co[:] for x in bm.verts])
    ff = [[x.index for x in f.verts] for f in bm.faces]
    bm.free()
    return vv, ff


def ico_vf(sub):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1.0)
    vv = np.array([x.co[:] for x in bm.verts])
    ff = [[x.index for x in f.verts] for f in bm.faces]
    bm.free()
    return vv, ff


SPH = uv_vf(48, 24)
SPH_S = uv_vf(20, 10)


def ellipsoid(name, c, r, mat, coll, rot=None, sph=SPH, power=1.0):
    v, f = sph
    v = np.sign(v) * np.abs(v) ** power
    v = v * np.array(r)
    if rot is not None:
        v = v @ np.array(rot).T
    return mesh(name, v + np.array(c), f, mat, coll)


def capsule(name, a, b, r, mat, coll, seg=32, ring=12):
    a, b = np.array(a, float), np.array(b, float)
    d = b - a
    ln = np.linalg.norm(d)
    z = d / ln
    x = np.cross(z, [0, 0, 1] if abs(z[2]) < 0.9 else [1, 0, 0])
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    verts, faces = [], []
    rows = []
    for k in range(ring + 1):                                    # bottom cap
        th = -math.pi / 2 + (math.pi / 2) * k / ring
        rows.append((ln * 0 + r * math.sin(th), r * math.cos(th)))
    for k in range(ring + 1):                                    # top cap
        th = (math.pi / 2) * k / ring
        rows.append((ln + r * math.sin(th), r * math.cos(th)))
    for zz, rr in rows:
        for j in range(seg):
            ang = 2 * math.pi * j / seg
            verts.append(a + z * zz + rr * (math.cos(ang) * x + math.sin(ang) * y))
    for i in range(len(rows) - 1):
        for j in range(seg):
            faces.append([i * seg + j, i * seg + (j + 1) % seg, (i + 1) * seg + (j + 1) % seg, (i + 1) * seg + j])
    return mesh(name, np.array(verts), faces, mat, coll)


def cylinder(name, a, b, r, mat, coll, seg=48, caps=True):
    a, b = np.array(a, float), np.array(b, float)
    z = (b - a) / np.linalg.norm(b - a)
    x = np.cross(z, [0, 0, 1] if abs(z[2]) < 0.9 else [1, 0, 0])
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    verts = []
    for p in (a, b):
        for j in range(seg):
            ang = 2 * math.pi * j / seg
            verts.append(p + r * (math.cos(ang) * x + math.sin(ang) * y))
    faces = [[j, (j + 1) % seg, seg + (j + 1) % seg, seg + j] for j in range(seg)]
    if caps:
        faces.append(list(range(seg))[::-1])
        faces.append(list(range(seg, 2 * seg)))
    return mesh(name, np.array(verts), faces, mat, coll)


def rbox(name, c, size, mat, coll, power=0.35, sph=SPH):
    """Rounded box (superellipsoid)."""
    v, f = sph
    v = np.sign(v) * np.abs(v) ** power * np.array(size) / 2
    return mesh(name, v + np.array(c), f, mat, coll)


def torus_vf(R, r, seg=64, ring=16):
    v, f = [], []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        for j in range(ring):
            b = 2 * math.pi * j / ring
            v.append(((R + r * math.cos(b)) * math.cos(a), (R + r * math.cos(b)) * math.sin(a), r * math.sin(b)))
    for i in range(seg):
        for j in range(ring):
            f.append([i * ring + j, ((i + 1) % seg) * ring + j, ((i + 1) % seg) * ring + (j + 1) % ring,
                      i * ring + (j + 1) % ring])
    return np.array(v), f


def tube_path(name, pts, r, mat, coll, seg=10):
    pts = np.asarray(pts, float)
    d = np.gradient(pts, axis=0)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    ref = np.array([0.3, 0.5, 0.8])
    a = np.cross(d, ref)
    a /= np.linalg.norm(a, axis=1, keepdims=True)
    b = np.cross(d, a)
    verts = []
    for i, p in enumerate(pts):
        for j in range(seg):
            ang = 2 * math.pi * j / seg
            verts.append(p + r * (math.cos(ang) * a[i] + math.sin(ang) * b[i]))
    faces = [[i * seg + j, i * seg + (j + 1) % seg, (i + 1) * seg + (j + 1) % seg, (i + 1) * seg + j]
             for i in range(len(pts) - 1) for j in range(seg)]
    return mesh(name, np.array(verts), faces, mat, coll)


# ================================================================= node-graph helper
class G:
    """Tiny node-graph builder: every method returns an output socket."""
    def __init__(self, nt):
        self.nt = nt

    def n(self, kind, **kw):
        return node(self.nt, kind, **kw)

    def m(self, op, a=None, b=None):
        return math_node(self.nt, op, a, b)

    def attr(self, name, kind="OBJECT", out="Vector"):
        at = self.nt.nodes.new("ShaderNodeAttribute")
        at.attribute_type = kind
        at.attribute_name = name
        return at.outputs[out]

    def vm(self, op, a, b=None, scale=None):
        n = self.nt.nodes.new("ShaderNodeVectorMath")
        n.operation = op
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (tuple, list)):
                n.inputs[i].default_value = v
            else:
                self.nt.links.new(v, n.inputs[i])
        if scale is not None:
            n.inputs["Scale"].default_value = scale
        return n.outputs["Value"] if op in ("LENGTH", "DOT_PRODUCT", "DISTANCE") else n.outputs["Vector"]

    def sep(self, v):
        n = self.nt.nodes.new("ShaderNodeSeparateXYZ")
        self.nt.links.new(v, n.inputs[0])
        return n.outputs

    def comb(self, x, y, z):
        n = self.nt.nodes.new("ShaderNodeCombineXYZ")
        for i, v in enumerate((x, y, z)):
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                self.nt.links.new(v, n.inputs[i])
        return n.outputs[0]

    def vor(self, vec, scale, feature="F1", dim="3D", rand=1.0):
        n = self.nt.nodes.new("ShaderNodeTexVoronoi")
        n.voronoi_dimensions = dim
        n.feature = feature
        n.inputs["Scale"].default_value = scale
        n.inputs["Randomness"].default_value = rand
        self.nt.links.new(vec, n.inputs["Vector"])
        return n.outputs

    def noise(self, vec, scale, detail=2.0, rough=0.5):
        n = self.nt.nodes.new("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = detail
        n.inputs["Roughness"].default_value = rough
        self.nt.links.new(vec, n.inputs["Vector"])
        return n.outputs["Fac"]

    def red(self, colsock):
        n = self.nt.nodes.new("ShaderNodeSeparateColor")
        self.nt.links.new(colsock, n.inputs[0])
        return n.outputs[0]

    def mix(self, fac, a, b):
        n = self.nt.nodes.new("ShaderNodeMix")
        n.data_type = "RGBA"
        for sock, v in ((n.inputs[0], fac), (n.inputs[6], a), (n.inputs[7], b)):
            if isinstance(v, (int, float)):
                sock.default_value = v
            elif isinstance(v, tuple):
                sock.default_value = (*v, 1) if len(v) == 3 else v
            else:
                self.nt.links.new(v, sock)
        return n.outputs[2]

    def ramp(self, fac, stops, const=True):
        n = self.nt.nodes.new("ShaderNodeValToRGB")
        cr = n.color_ramp
        if const:
            cr.interpolation = "CONSTANT"
        cr.elements[0].position, cr.elements[0].color = stops[0][0], (*stops[0][1], 1)
        cr.elements[1].position, cr.elements[1].color = stops[1][0], (*stops[1][1], 1)
        for pos, c in stops[2:]:
            e = cr.elements.new(pos)
            e.color = (*c, 1)
        self.nt.links.new(fac, n.inputs[0])
        return n.outputs[0]

    def lt(self, a, b):
        return self.m("LESS_THAN", a, b)

    def gt(self, a, b):
        return self.m("GREATER_THAN", a, b)

    def band(self, *xs):
        out = xs[0]
        for x in xs[1:]:
            out = self.m("MULTIPLY", out, x)
        return out

    def scale_vec(self, v, s):
        return self.vm("MULTIPLY", v, tuple(s) if isinstance(s, (tuple, list)) else (s, s, s))


# ================================================================= level content (mesh levels), in level units
CONTENT = {}


def new_coll(key):
    c = bpy.data.collections.new("C_" + key)
    CONTENT[key] = c
    return c


# ----------------------------------------------------------------- the rocket world (world.py, metres)
# One model (rocket, pad, tower, fire) serves the eight chain levels from the whole rocket down to one cooling
# channel: each level gets the parts that touch its box, mapped into its own units (pose.ORIGIN).
import world as WLD  # noqa: E402


def box_vf(lo, hi):
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    v, f = unit_cube_vf_()
    return v * (hi - lo) + (lo + hi) / 2, f


def unit_cube_vf_():
    v = np.array([(x, y, z) for x in (-0.5, 0.5) for y in (-0.5, 0.5) for z in (-0.5, 0.5)], float)
    f = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]
    return v, f


SPH_R = uv_vf(64, 32)


def rbox_vf(c, size, power=0.2, sph=None):
    v, f = sph or SPH_R
    v = np.sign(v) * np.abs(v) ** power * np.array(size) / 2
    return v + np.array(c), f


def cyl_vf(a, b, r, seg=48):
    a, b = np.array(a, float), np.array(b, float)
    z = (b - a) / np.linalg.norm(b - a)
    x = np.cross(z, [0, 0, 1] if abs(z[2]) < 0.9 else [1, 0, 0])
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    verts = [p + r * (math.cos(2 * math.pi * j / seg) * x + math.sin(2 * math.pi * j / seg) * y)
             for p in (a, b) for j in range(seg)]
    faces = [[j, (j + 1) % seg, seg + (j + 1) % seg, seg + j] for j in range(seg)]
    faces += [list(range(seg))[::-1], list(range(seg, 2 * seg))]
    return np.array(verts), faces


def ell_vf(c, r, sph=None):
    v, f = sph or SPH_S
    return v * np.array(r) + np.array(c), f


def tex_emit(name, stops, strength, unit, nscale, glow_edge=None, alpha=1.0, mask=None, cap=None):
    """Emission coloured by 3D noise (feature size 1/nscale metres; the mesh is in level units of `unit` metres).
    glow_edge: fade toward the silhouette like glow(); mask: (scale, lo, hi) noise-shaped holes (steam puffs)."""
    m, nt, out = new_mat(name)
    g = G(nt)
    tc = g.n("ShaderNodeTexCoord")
    q = g.vm("MULTIPLY", tc.outputs["Object"], (nscale * unit,) * 3)
    n1 = g.noise(q, 1.0, 6.0, 0.6)
    colr = g.ramp(n1, stops, const=False)
    em = g.n("ShaderNodeEmission", Strength=strength)
    nt.links.new(colr, em.inputs["Color"])
    shader = em.outputs[0]
    a = None
    if glow_edge is not None:
        lw = g.n("ShaderNodeLayerWeight", Blend=0.5)
        a = g.m("MULTIPLY", g.m("POWER", g.m("SUBTRACT", 1.0, lw.outputs["Facing"]), glow_edge), alpha)
    if mask is not None:
        n2 = g.noise(g.vm("MULTIPLY", tc.outputs["Object"], (mask[0] * unit,) * 3), 1.0, 4.0, 0.55)
        mk = g.m("MINIMUM", g.m("MAXIMUM", g.m("DIVIDE", g.m("SUBTRACT", n2, mask[1]), mask[2] - mask[1]), 0.0), 1.0)
        a = mk if a is None else g.m("MULTIPLY", a, mk)
    if a is not None:
        tr = g.n("ShaderNodeBsdfTransparent")
        mx = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(a, mx.inputs[0])
        nt.links.new(tr.outputs[0], mx.inputs[1])
        nt.links.new(shader, mx.inputs[2])
        shader = mx.outputs[0]
    nt.links.new(shader, out.inputs[0])
    return clip_wrap(m, cap, 1.3) if cap is not None else clip_wrap(m)


RMAT = {}


def rocket_mats():
    S = solid
    RMAT.update({
        "concrete": S("Concrete", (0.50, 0.50, 0.51), 0.8, cap=(0.62, 0.61, 0.58)),
        "scorch": S("Scorch", (0.07, 0.06, 0.06), 0.9, cap=(0.18, 0.16, 0.15)),
        "mount": S("Mount", (0.30, 0.31, 0.34), 0.4, cap=(0.52, 0.53, 0.56), metal=0.8),
        "clamp": S("Clamp", (0.80, 0.62, 0.10), 0.4, cap=(0.85, 0.70, 0.25), metal=0.3),
        "tower": S("Tower", (0.62, 0.15, 0.09), 0.5, cap=(0.72, 0.30, 0.20), metal=0.3),
        "white": S("White", (0.90, 0.90, 0.92), 0.35, cap=(0.70, 0.72, 0.76), coat=0.4),
        "black": S("Black", (0.035, 0.035, 0.04), 0.4, cap=(0.26, 0.26, 0.28), coat=0.3),
        "alu": S("Alu", (0.70, 0.72, 0.75), 0.3, cap=(0.80, 0.82, 0.85), metal=1.0),
        "fuel_bulk": S("Kerosene", (0.85, 0.52, 0.10), 0.2, cap=(0.98, 0.64, 0.16), coat=0.6, cap_emit=0.45),
        "lox": S("LOX", (0.50, 0.78, 1.0), 0.15, cap=(0.62, 0.86, 1.0), coat=0.6, cap_emit=0.55),
        "copv": S("COPV", (0.09, 0.09, 0.10), 0.35, cap=(0.20, 0.20, 0.22), coat=0.6),
        "struct": S("Struct", (0.45, 0.46, 0.50), 0.35, cap=(0.60, 0.61, 0.65), metal=1.0),
        "shield": S("Shield", (0.78, 0.78, 0.76), 0.7, cap=(0.86, 0.85, 0.82)),
        "blanket": S("Blanket", (0.88, 0.86, 0.80), 0.8, cap=(0.92, 0.90, 0.86)),
        "gold": S("GoldFoil", (0.95, 0.68, 0.18), 0.25, cap=(0.92, 0.72, 0.30), metal=1.0),
        "solar": S("Solar", (0.04, 0.08, 0.32), 0.15, cap=(0.20, 0.30, 0.60), coat=1.0),
        "steel": S("Steel", (0.60, 0.61, 0.64), 0.3, cap=(0.72, 0.73, 0.76), metal=1.0),
        "ring": S("Ring", (0.76, 0.77, 0.80), 0.25, cap=(0.82, 0.83, 0.86), metal=1.0),
        "pump": S("Pump", (0.70, 0.70, 0.73), 0.3, cap=(0.80, 0.80, 0.83), metal=1.0),
        "duct": S("Duct", (0.05, 0.05, 0.05), 0.5, cap=(0.22, 0.22, 0.23)),
        "injector": S("Injector", (0.66, 0.66, 0.69), 0.3, cap=(0.78, 0.78, 0.80), metal=1.0),
        "orifice": S("Orifice", (0.03, 0.03, 0.035), 0.5, cap=(0.10, 0.10, 0.11)),
        "copper": S("Copper", (0.86, 0.44, 0.24), 0.45, cap=(0.82, 0.36, 0.17), metal=1.0, cap_emit=0.30),
        "jacket": S("Jacket", (0.48, 0.50, 0.55), 0.35, cap=(0.40, 0.43, 0.50), metal=1.0),
        "nozzle": S("Nozzle", (0.20, 0.18, 0.24), 0.35, cap=(0.46, 0.42, 0.48), metal=0.8),
        "fuel": S("KeroChannel", (0.80, 0.52, 0.10), 0.2, cap=(0.85, 0.52, 0.05), coat=0.5, cap_emit=0.25),
    })


FIRE_STOPS = [(0.30, (1.0, 0.28, 0.03)), (0.50, (1.0, 0.55, 0.12)), (0.66, (1.0, 0.82, 0.40)),
              (0.80, (1.0, 0.96, 0.85))]
FLAME_STOPS = [(0.32, (0.85, 0.10, 0.02)), (0.48, (1.0, 0.30, 0.04)), (0.62, (1.0, 0.55, 0.10)),
               (0.78, (1.0, 0.82, 0.40))]
_TEX = {}


def chain_mat(mk, key, unit):
    """Materials for the fire and steam: their noise is sized in metres, so each level gets its own copy."""
    if mk in RMAT:
        return RMAT[mk]
    k = (mk, key)
    if k not in _TEX:
        if mk == "flame":
            _TEX[k] = tex_emit(f"Flame_{key}", FLAME_STOPS, 1.4, unit, 9.0)
        elif mk == "jet_core":
            _TEX[k] = tex_emit(f"JetCore_{key}", [(0.3, (1.0, 0.85, 0.55)), (0.7, (1.0, 0.98, 0.92))], 3.0, unit,
                               3.0, glow_edge=0.8)
        elif mk == "jet":
            _TEX[k] = tex_emit(f"Jet_{key}", FIRE_STOPS, 1.6, unit, 2.5, glow_edge=1.6, alpha=0.95)
        elif mk == "column":
            _TEX[k] = tex_emit(f"Column_{key}", FIRE_STOPS, 1.7, unit, 0.9, glow_edge=1.6, alpha=0.9)
        elif mk == "trench_fire":
            _TEX[k] = tex_emit(f"TFire_{key}", FIRE_STOPS, 2.2, unit, 0.6, glow_edge=1.1, alpha=1.0)
        elif mk == "trench_core":
            _TEX[k] = tex_emit(f"TCore_{key}", [(0.3, (1.0, 0.70, 0.30)), (0.7, (1.0, 0.95, 0.80))], 2.4, unit, 0.8,
                               glow_edge=1.0)
        elif mk == "steam_hot":
            _TEX[k] = tex_emit(f"SteamHot_{key}", [(0.3, (0.75, 0.38, 0.18)), (0.6, (1.0, 0.62, 0.32)),
                                                   (0.85, (1.0, 0.85, 0.55))], 1.4, unit, 0.35, glow_edge=1.2,
                               alpha=0.8, mask=(0.25, 0.35, 0.6))
        elif mk == "steam":
            _TEX[k] = tex_emit(f"Steam_{key}", [(0.3, (0.55, 0.52, 0.55)), (0.6, (0.92, 0.85, 0.80)),
                                                (0.85, (1.0, 0.80, 0.60))], 1.25, unit, 0.35, glow_edge=1.2,
                               alpha=0.75, mask=(0.25, 0.35, 0.6))
    return _TEX[k]


GLOW_KEYS = ("jet_core", "jet", "column", "trench_fire", "trench_core", "steam", "steam_hot")


def build_chain(key):
    """The rocket model's parts that touch this level's box, mapped into the level's units and merged per
    material."""
    c = new_coll(key)
    w_c, w_s = P.ORIGIN[key]
    unit = L.S0 * w_s
    per = {}
    for mk, v, f in PARTS:
        q = (v / L.S0 - np.array(w_c)) / w_s
        lo, hi = q.min(0), q.max(0)
        if np.any(hi < -0.52) or np.any(lo > 0.52):
            continue
        if key != "rocket" and np.max(hi - lo) < 0.004:                 # too small to see at this scale
            continue
        if unit > 2.0 and mk in ("copper_band", "fuel", "orifice"):     # sub-pixel detail of the target engine
            continue
        acc = per.setdefault(mk, ([], []))
        n0 = len(acc[0])
        acc[0].extend(q.tolist())
        acc[1].extend([[i + n0 for i in fc] for fc in f])
    for mk, (vv, ff) in per.items():
        o = mesh(f"{key}_{mk}", np.array(vv), ff, chain_mat("copper" if mk == "copper_band" else mk, key, unit), c,
                 smooth=mk in ("white", "black", "alu", "copv", "lox", "fuel_bulk", "steel", "ring", "pump", "duct",
                               "copper", "jacket", "nozzle", "flame", "blanket") or mk in GLOW_KEYS)
        if mk in GLOW_KEYS or mk == "flame":
            o.visible_shadow = False
    return c


def rot_to(ax):
    """Rotation matrix taking +z to the unit vector ax."""
    z = np.array([0.0, 0.0, 1.0])
    v = np.cross(z, ax)
    s_ = np.linalg.norm(v)
    if s_ < 1e-8:
        return np.eye(3) if ax[2] > 0 else np.diag([1.0, -1.0, -1.0])
    cth = z @ ax
    vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + vx + vx @ vx * ((1 - cth) / s_ ** 2)


def merged(name, items, mat, coll, smooth=True):
    """One mesh from many (verts, faces) pieces (keeps the object count low)."""
    vv, ff = [], []
    for v, f in items:
        n0 = len(vv)
        vv.extend(np.asarray(v, float).tolist())
        ff.extend([[i + n0 for i in fc] for fc in f])
    if vv:
        return mesh(name, np.array(vv), ff, mat, coll, smooth=smooth)


CU_A = 0.3615e-9                                    # copper lattice constant (m)


def build_crystal():
    """Copper crystal (1 unit = 4.66 nm): face-centred cubic, a = 0.3615 nm, touching atoms (r = a / 2 sqrt 2),
    with the free electrons as small glowing specks in the gaps."""
    c = new_coll("crystal")
    unit = L.size_at(L.LEVELS[L.KEYS.index("crystal")][1])
    cu = solid("CCu", (0.90, 0.50, 0.30), 0.3, cap=(0.98, 0.64, 0.42), metal=0.6, coat=0.5, cap_emit=0.3)
    el = glow("CElectron", (0.55, 0.85, 1.0), 10.0, edge=0.6)
    a = CU_A / unit
    basis = np.array([(0, 0, 0), (0, .5, .5), (.5, 0, .5), (.5, .5, 0)])
    n = int(math.ceil(1.1 / a)) + 1
    ii = np.arange(-n // 2 - 1, n // 2 + 2)
    cells = np.array(np.meshgrid(ii, ii, ii, indexing="ij")).reshape(3, -1).T
    pts = (cells[:, None, :] + basis[None]).reshape(-1, 3) * a
    pts = pts[np.all(np.abs(pts) < 0.53, 1)]
    sv, sf = ico_vf(1)
    r = a * math.sqrt(2) / 4 * 0.97
    merged("CuAtoms", [(sv * r + p, sf) for p in pts], cu, c)
    # free electrons in the octahedral gaps (centre of each cube edge / cube centre)
    holes = (cells * 1.0 + np.array([0.5, 0.5, 0.5])) * a
    holes = holes[np.all(np.abs(holes) < 0.53, 1)]
    g = np.random.default_rng(5)
    holes = holes[g.random(len(holes)) < 0.5]
    ev, ef = ico_vf(0)
    merged("CuElectrons", [(ev * r * 0.16 + p, ef) for p in holes], el, c)
    return c


def build_atom():
    """One copper atom (1 unit = 582 pm) in the metal: a glowing core with the 3d cloud, its 12 touching
    neighbours (dimmer), and a few free electrons roaming between them."""
    c = new_coll("atom")
    unit = L.size_at(L.LEVELS[L.KEYS.index("atom")][1])
    g = np.random.default_rng(3)
    R = rot_to(np.array([0.2, -0.3, 0.93]) / np.linalg.norm([0.2, -0.3, 0.93]))
    nb = np.array([(x, y, 0) for x in (-1, 1) for y in (-1, 1)] + [(x, 0, z) for x in (-1, 1) for z in (-1, 1)]
                  + [(0, y, z) for y in (-1, 1) for z in (-1, 1)], float) / math.sqrt(2)
    d_nb = CU_A / math.sqrt(2) / unit                               # 256 pm
    nb = nb @ R.T * d_nb
    v, f = uv_vf(48, 24)
    r_at = 0.128e-9 / unit
    for k, (rr, col_, s_) in enumerate(((r_at, (0.95, 0.55, 0.35), 0.55), (r_at * 0.55, (1.0, 0.70, 0.45), 1.4),
                                        (r_at * 0.22, (1.0, 0.88, 0.70), 3.0))):
        mesh(f"AShell{k}", v * rr, f, glow(f"AS{k}", col_, s_, edge=1.6), c)
    lobe = glow("DLobe", (1.0, 0.62, 0.40), 1.6, edge=1.4)
    for k, d in enumerate(np.eye(3)):
        for e in ((1, 1), (1, -1)):
            ax = np.roll(np.array([e[0], e[1], 0.0]), k) / math.sqrt(2)
            Rl = rot_to(ax @ R.T)
            for sg in (-1, 1):
                mesh(f"D{k}{e[1]}{sg}", (v * np.array([0.022, 0.022, 0.05])) @ Rl.T + (ax @ R.T) * 0.05 * sg, f,
                     lobe, c)
    nbm = glow("Neighbour", (0.85, 0.50, 0.32), 0.8, edge=1.8)
    nbc = glow("NeighbourCore", (1.0, 0.80, 0.60), 2.5, edge=1.2)
    for k, p in enumerate(nb):
        mesh(f"Nb{k}", v * r_at + p, f, nbm, c)
        mesh(f"NbC{k}", v * r_at * 0.25 + p, f, nbc, c)
    el = glow("AElectron", (0.55, 0.85, 1.0), 16.0, edge=0.5)
    for j in range(14):                                             # free electrons between the atoms
        u = g.normal(0, 1, 3)
        u /= np.linalg.norm(u)
        p = u * g.uniform(0.25, 0.48)
        ellipsoid(f"Free{j}", p, (0.011,) * 3, el, c, sph=SPH_S)
    for j in range(10):                                             # 3d electrons
        u = g.normal(0, 1, 3)
        u /= np.linalg.norm(u)
        ellipsoid(f"D3e{j}", u * 0.055, (0.007,) * 3, glow("DElectron", (1.0, 0.92, 0.55), 16.0, edge=0.5)
                  if j == 0 else bpy.data.materials["DElectron"], c, sph=SPH_S)
    nuc = glow("ANuc", (1.0, 0.95, 0.85), 30.0, edge=0.3)
    ellipsoid("ANucleus", (0, 0, 0), (0.004,) * 3, nuc, c, sph=SPH_S)
    return c


def build_inner():
    """The inner shells of copper (1 unit = 72.8 pm): the third shell (3s, 3p, 3d: 18 electrons) as a haze with
    cloverleaf lobes, the second shell (8) and the first (2) tight round the nucleus."""
    c = new_coll("inner")
    v, f = uv_vf(64, 32)
    mesh("IHaze", v * 0.70, f, glow("IHaze", (1.0, 0.55, 0.35), 0.35, edge=2.5), c)
    mesh("I3", v * 0.42, f, glow("I3", (1.0, 0.62, 0.42), 0.6, edge=2.0), c)
    cols = ((1.0, 0.55, 0.45), (0.50, 1.0, 0.65), (0.75, 0.55, 1.0))
    for k, ax in enumerate(np.eye(3)):
        m = glow(f"I3d{k}", cols[k], 1.0, edge=1.6)
        for e in ((1, 1), (1, -1)):
            d = np.roll(np.array([e[0], e[1], 0.0]), k) / math.sqrt(2)
            Rl = rot_to(d)
            for sg in (-1, 1):
                mesh(f"I3d{k}{e[1]}{sg}", (v * np.array([0.07, 0.07, 0.13])) @ Rl.T + d * 0.20 * sg, f, m, c)
    s2 = glow("I2", (0.70, 0.80, 1.0), 1.6, edge=1.6)
    mesh("I2", v * 0.095, f, s2, c)
    s1 = glow("I1s", (0.90, 0.95, 1.0), 4.0, edge=1.3)
    mesh("I1s", v * 0.028, f, s1, c)
    el = glow("IElectron", (1.0, 0.92, 0.55), 16.0, edge=0.5)
    g = np.random.default_rng(9)
    for j, (n, rr, sz) in enumerate(((18, 0.30, 0.012), (8, 0.09, 0.008), (2, 0.025, 0.005))):
        for i in range(n):
            u = g.normal(0, 1, 3)
            u /= np.linalg.norm(u)
            ellipsoid(f"Ie{j}_{i}", u * rr * g.uniform(0.7, 1.25), (sz,) * 3, el, c, sph=SPH_S)
    nuc = glow("INuc", (1.0, 0.95, 0.85), 30.0, edge=0.3)
    ellipsoid("INucleus", (0, 0, 0), (0.0015,) * 3, nuc, c, sph=SPH_S)
    return c


def build_nucleus():
    """Copper-63: 29 protons and 34 neutrons (1 unit = 8.9 fm; the nucleus is about 9.6 fm across)."""
    c = new_coll("nucleus")
    pr = solid("Proton", (0.92, 0.22, 0.22), 0.25, cap=(0.85, 0.2, 0.2), coat=0.6)
    ne = solid("Neutron", (0.82, 0.86, 0.95), 0.25, cap=(0.78, 0.82, 0.92), coat=0.6)
    g = np.random.default_rng(63)
    r = 0.094
    pts = []
    while len(pts) < 63:
        p = g.uniform(-0.46, 0.46, 3)
        if np.linalg.norm(p) > 0.47:
            continue
        if all(np.linalg.norm(p - q) > 2 * r * 0.94 for q in pts):
            pts.append(p)
    kinds = ["p"] * 29 + ["n"] * 34
    g.shuffle(kinds)
    for k, (p, kd) in enumerate(zip(pts, kinds)):
        ellipsoid(f"N{k}", p, (r, r, r), pr if kd == "p" else ne, c, sph=SPH)
    return c


def build_proton():
    c = new_coll("proton")
    halo = glow("PHalo", (1.0, 0.55, 0.65), 0.8, edge=3.0)
    v, f = uv_vf(64, 32)
    mesh("Halo", v * 0.40, f, halo, c)
    qcol = {"u1": (1.0, 0.25, 0.25), "u2": (0.25, 0.85, 0.35), "d": (0.30, 0.45, 1.0)}
    qpos = {"u1": (0.1, -0.12, 0.08), "u2": (-0.15, -0.02, -0.06), "d": (0.06, 0.15, -0.04)}
    for k, (name, p) in enumerate(qpos.items()):
        m = solid(f"Q{name}", qcol[name], 0.2, cap=qcol[name], emit=1.5, coat=0.5)
        ellipsoid(f"Quark{name}", p, (0.055, 0.055, 0.055), m, c)
        gm = glow(f"QG{name}", qcol[name], 5.0, edge=1.0)
        ellipsoid(f"QuarkG{name}", p, (0.09, 0.09, 0.09), gm, c)
    gl = glow("Gluon", (1.0, 0.9, 0.35), 6.0, edge=0.6)
    names = list(qpos)
    for i in range(3):
        a, b = np.array(qpos[names[i]]), np.array(qpos[names[(i + 1) % 3]])
        d = b - a
        ln = np.linalg.norm(d)
        z = d / ln
        x = np.cross(z, [0.3, 0.7, 0.2])
        x /= np.linalg.norm(x)
        y = np.cross(z, x)
        tt = np.linspace(0.18, 0.82, 140)
        pts = [a + d * s + 0.022 * (math.cos(28 * s) * x + math.sin(28 * s) * y) for s in tt]
        tube_path(f"Glu{i}", pts, 0.008, gl, c)
    return c


def build_quark():
    c = new_coll("quark")
    for k, (r, s, col_) in enumerate(((0.36, 1.0, (0.55, 0.45, 1.0)), (0.2, 2.5, (0.75, 0.6, 1.0)),
                                      (0.08, 3.0, (0.90, 0.80, 1.0)))):
        m = glow(f"QH{k}", col_, s, edge=1.5)
        v, f = uv_vf(64, 32)
        mesh(f"QHalo{k}", v * r, f, m, c)
    sp = glow("Virtual", (1.0, 0.85, 0.5), 10.0, edge=0.5)
    g = np.random.default_rng(12)
    for k in range(40):
        p = g.normal(0, 0.22, 3)
        ellipsoid(f"V{k}", p, (0.008, 0.008, 0.008), sp, c, sph=SPH_S)
    # nobody knows how small a quark is: nested fuzzy shells and swarms of virtual particles at every scale, so
    # however deep the cuts go there is always more glow inside
    shm = [glow("QN0", (0.42, 0.30, 1.0), 1.1, edge=1.8), glow("QN1", (0.85, 0.40, 0.95), 1.0, edge=1.8)]
    spv = [glow("VirtA", (1.0, 0.80, 0.45), 9.0, edge=0.5), glow("VirtB", (0.55, 0.85, 1.0), 9.0, edge=0.5)]
    for k in range(1, 12):
        r = 0.08 * 2.0 ** (-0.7 * k)
        v, f = uv_vf(48, 24)
        mesh(f"QNest{k}", v * r, f, shm[k % 2], c)
        for j in range(10):
            p = g.normal(0, r * 0.55, 3)
            ellipsoid(f"VN{k}_{j}", p, (r * 0.03,) * 3, spv[(j + k) % 2], c, sph=SPH_S)
    return c


def scale_coll(key, k):
    for o in CONTENT[key].objects:
        v = np.empty(len(o.data.vertices) * 3)
        o.data.vertices.foreach_get("co", v)
        o.data.vertices.foreach_set("co", v * k)
        o.data.update()


rocket_mats()
PARTS = WLD.rocket_parts() + WLD.plume_parts()
CHAIN_KEYS = ("rocket", "booster", "engines", "engine", "chamber", "throat", "wall", "channel")
BUILD = {k: (lambda kk: (lambda: build_chain(kk)))(k) for k in CHAIN_KEYS}
BUILD.update({"crystal": build_crystal, "atom": build_atom, "inner": build_inner, "nucleus": build_nucleus,
              "proton": build_proton, "quark": build_quark})
for key in BUILD:
    BUILD[key]()
scale_coll("proton", 1.2)


def cull_coll(src, lo, hi, name):
    """Copy of a collection holding only the loose parts whose bounds touch the box [lo, hi] (level units)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    c = bpy.data.collections.new(name)
    for o in src.all_objects:
        if o.type != "MESH" or not len(o.data.vertices):
            continue
        me = o.data
        nv = len(me.vertices)
        v = np.empty(nv * 3)
        me.vertices.foreach_get("co", v)
        v = v.reshape(-1, 3) @ np.array(o.matrix_world)[:3, :3].T + np.array(o.matrix_world)[:3, 3]
        ed = np.empty(len(me.edges) * 2, dtype=np.int64)
        me.edges.foreach_get("vertices", ed)
        ed = ed.reshape(-1, 2)
        n, lab = connected_components(coo_matrix((np.ones(len(ed)), (ed[:, 0], ed[:, 1])), shape=(nv, nv)),
                                      directed=False)
        cmin = np.full((n, 3), np.inf)
        cmax = np.full((n, 3), -np.inf)
        np.minimum.at(cmin, lab, v)
        np.maximum.at(cmax, lab, v)
        keep = np.all(cmax >= lo, 1) & np.all(cmin <= hi, 1)
        if keep.all():
            c.objects.link(o)
            continue
        if not keep.any():
            continue
        vk = keep[lab]
        fs = [list(p.vertices) for p in me.polygons]
        fk = [f for f in fs if vk[f[0]]]
        idx = np.cumsum(vk) - 1
        nm = mesh(name + "_" + o.name, v[vk], [[int(idx[i]) for i in f] for f in fk], me.materials[0], c,
                  smooth=me.polygons[0].use_smooth if len(me.polygons) else False)
    return c


# Per-cut copies of the dense levels: for cut k both halves lie inside the box before the cut, so content outside
# it is never seen; dropping it keeps camera rays from wading through thousands of clipped-away parts.
STAGE = {}
for _key in ("booster", "engines", "engine", "chamber", "throat", "wall", "channel", "crystal"):
    _li = L.KEYS.index(_key)
    _c0, _c1 = L.LEVELS[_li][1], L.LEVELS[_li + 1][1]
    for _c in range(_c0, _c1 + 1):
        _cen = np.array(P.CEN[(_li, _c)])
        _d = np.array(P.level_dims(_c, _li))
        _m = 0.02 * _d.max()
        STAGE[(_key, _c)] = cull_coll(CONTENT[_key], _cen - _d / 2 - _m, _cen + _d / 2 + _m, f"S_{_key}_{_c}")

# The last channel boxes lie wholly inside the copper hot wall. A clipped mesh only shows surfaces inside the box,
# and the wall's surfaces are all outside it, so those boxes would render empty. Fill the copper part of each such
# box with a solid copper block (slightly inset so its faces stay inside the clip box).
_wc, _ws = P.ORIGIN["channel"]
_x_gas = ((WLD.ENG_C[0] - WLD.R_T - 2e-6) / L.S0 - _wc[0]) / _ws     # just inside the copper, short of the hot gas
_li = L.KEYS.index("channel")
for _c in range(48, L.LEVELS[_li + 1][1] + 1):
    _cen = np.array(P.CEN[(_li, _c)])
    _d = np.array(P.level_dims(_c, _li))
    _lo, _hi = _cen - _d / 2 * 0.998, _cen + _d / 2 * 0.998
    _hi[0] = min(_hi[0], _x_gas)
    _v, _f = box_vf(_lo, _hi)
    mesh(f"CuFill_{_c}", _v, _f, RMAT["copper"], STAGE[("channel", _c)], smooth=False)

# two instancers per mesh level: the kept part and the part that slides away
INST = {}
for key, cl in CONTENT.items():
    for part in ("kept", "gone"):
        e = bpy.data.objects.new(f"I_{key}_{part}", None)
        e.instance_type = "COLLECTION"
        e.instance_collection = cl
        e["bmin"] = (0.0, 0.0, 0.0)
        e["bmax"] = (0.0, 0.0, 0.0)
        col.objects.link(e)
        INST[(key, part)] = e


# ================================================================= field levels (shader nodes)
def field_mat(key):
    m, nt, out = new_mat("F_" + key)
    g = G(nt)
    tc = g.n("ShaderNodeTexCoord")
    q = g.vm("ADD", g.vm("MULTIPLY", tc.outputs["Object"], g.attr("dim")), g.attr("cen"))
    seed = g.vm("ADD", q, g.comb(g.attr("seed", out="Fac"), 0.0, 0.0))
    bsdf = g.n("ShaderNodeBsdfPrincipled", Roughness=0.5)
    bsdf.inputs["Specular IOR Level"].default_value = 0.35
    colr = None
    emit = None
    estr = 0.0
    x, y, z = g.sep(q)

    def stops_ebsd():
        return [(0.0, (0.95, 0.30, 0.25)), (0.16, (0.98, 0.62, 0.20)), (0.30, (0.95, 0.88, 0.30)),
                (0.45, (0.40, 0.85, 0.35)), (0.60, (0.25, 0.80, 0.85)), (0.75, (0.30, 0.45, 0.95)),
                (0.88, (0.75, 0.35, 0.90)), (1.0, (0.95, 0.30, 0.25))]

    if key == "grains":
        # an orientation map of the copper: one colour per crystal (grain), straight twin bands in some grains,
        # dark grain boundaries
        sc = 9.0
        vq = g.vm("MULTIPLY", q, (sc, sc, sc))
        vo = g.vor(vq, 1.0)
        r1 = g.red(vo["Color"])
        cs = g.n("ShaderNodeSeparateColor")
        nt.links.new(vo["Color"], cs.inputs[0])
        base = g.ramp(cs.outputs[1], stops_ebsd(), const=False)
        dirv = g.vm("NORMALIZE", g.vm("SUBTRACT", vo["Color"], (0.5, 0.5, 0.5)))
        band = g.lt(g.m("FRACT", g.m("MULTIPLY", g.vm("DOT_PRODUCT", q, dirv), 70.0)), 0.30)
        twin = g.band(band, g.gt(r1, 0.55))
        tcol = g.ramp(g.m("FRACT", g.m("ADD", cs.outputs[1], 0.33)), stops_ebsd(), const=False)
        colr = g.mix(twin, base, tcol)
        ve = g.vor(vq, 1.0, "DISTANCE_TO_EDGE")
        edge = g.lt(ve["Distance"], 0.018)
        colr = g.mix(edge, colr, (0.06, 0.06, 0.08))
        estr = 0.25
        emit = colr
    elif key in ("cells", "disloc", "clusters"):
        # inside one grain (one orientation colour): fatigue cells, then single dislocation lines, then chromium
        # clusters with the atomic planes showing at the end
        gcol = (0.22, 0.72, 0.78)
        mott = g.noise(q, 6.0, 3.0, 0.5)
        base = g.mix(mott, (0.17, 0.60, 0.68), (0.30, 0.82, 0.86))
        dark = (0.03, 0.06, 0.12)
        if key == "cells":
            vq = g.vm("ADD", g.vm("MULTIPLY", q, (34.0, 34.0, 34.0)),
                      g.vm("MULTIPLY", g.comb(g.noise(q, 40.0, 2.0), g.noise(q, 41.0, 2.0), g.noise(q, 42.0, 2.0)),
                           (0.6, 0.6, 0.6)))
            ve = g.vor(vq, 1.0, "DISTANCE_TO_EDGE")
            tang = g.noise(q, 260.0, 3.0, 0.6)
            wall = g.lt(ve["Distance"], g.m("ADD", 0.05, g.m("MULTIPLY", tang, 0.10)))
            spec = g.band(g.lt(g.m("ABSOLUTE", g.m("SUBTRACT", g.noise(q, 90.0, 2.0), 0.5)), 0.012),
                          g.gt(g.noise(q, 20.0, 1.0), 0.55))
            colr = g.mix(g.m("MAXIMUM", wall, spec), base, dark)
            tw = g.lt(g.m("ABSOLUTE", g.m("SUBTRACT", g.m("ADD", g.m("MULTIPLY", x, 0.6), g.m("MULTIPLY", z, 0.8)),
                                                       0.18)), 0.035)
            colr = g.mix(g.m("MULTIPLY", tw, 0.55), colr, (0.85, 0.40, 0.70))
        elif key == "disloc":
            lines = None
            for k_, (f_, w_) in enumerate(((7.0, 0.010), (11.0, 0.007), (17.0, 0.005))):
                sh = g.vm("ADD", q, (3.1 * k_, 1.7 * k_, 5.3 * k_))
                ln = g.lt(g.m("ABSOLUTE", g.m("SUBTRACT", g.noise(sh, f_, 1.0, 0.5), 0.5)), w_)
                lines = ln if lines is None else g.m("MAXIMUM", lines, ln)
            vp = g.vor(g.vm("MULTIPLY", q, (26.0, 26.0, 26.0)), 1.0)
            pin = g.band(g.lt(vp["Distance"], 0.10), g.gt(g.red(vp["Color"]), 0.6))
            colr = g.mix(lines, base, dark)
            colr = g.mix(pin, colr, (0.85, 0.88, 0.95))
        else:
            vp = g.vor(g.vm("MULTIPLY", q, (16.0, 16.0, 16.0)), 1.0)
            cl = g.band(g.lt(vp["Distance"], 0.13), g.gt(g.red(vp["Color"]), 0.35))
            rim = g.band(g.lt(vp["Distance"], 0.16), g.gt(g.red(vp["Color"]), 0.35))
            ln = g.lt(g.m("ABSOLUTE", g.m("SUBTRACT", g.noise(q, 2.0, 1.0, 0.5), 0.5)), 0.006)
            colr = g.mix(ln, base, dark)
            colr = g.mix(rim, colr, (0.10, 0.20, 0.42))
            colr = g.mix(cl, colr, (0.86, 0.90, 0.98))
            # atomic planes (0.18 nm apart) fade in once the box is a few nm across
            zf = g.attr("zf", out="Fac")
            fade = g.m("MINIMUM", g.m("MAXIMUM", g.m("SUBTRACT", zf, 4.4), 0.0), 1.0)
            per = 0.18e-9 / L.size_at(L.LEVELS[L.KEYS.index("clusters")][1])
            fr = g.m("MULTIPLY", g.m("SINE", g.m("MULTIPLY", g.m("ADD", x, g.m("MULTIPLY", y, 0.35)),
                                                  2 * math.pi / per)), 0.5)
            shade = g.m("ADD", 1.0, g.m("MULTIPLY", fr, g.m("MULTIPLY", fade, 0.55)))
            mul = g.n("ShaderNodeMix")
            mul.data_type = "RGBA"
            mul.blend_type = "MULTIPLY"
            mul.inputs[0].default_value = 1.0
            nt.links.new(colr, mul.inputs[6])
            nt.links.new(g.comb(shade, shade, shade), mul.inputs[7])
            colr = mul.outputs[2]
        emit = colr
        estr = 0.08
    else:
        # scale-free levels: octaves blended by the zoom inside the current anchor box (zf = log2 zoom), so the
        # pattern keeps the same on-screen size however deep the box goes
        s = g.vm("MULTIPLY", seed, (2.0, 2.0, 2.0))
        zf = g.attr("zf", out="Fac")

        def zsum(make, sigma=0.75):
            acc, ws = None, None
            for j in range(-1, 7):
                dj = g.m("DIVIDE", g.m("SUBTRACT", float(j), zf), sigma)
                w = g.m("EXPONENT", g.m("MULTIPLY", g.m("MULTIPLY", dj, dj), -0.5))
                v = g.m("MULTIPLY", w, make(2.0 ** j))
                acc = v if acc is None else g.m("ADD", acc, v)
                ws = w if ws is None else g.m("ADD", ws, w)
            return g.m("DIVIDE", acc, ws)

        if key == "empty":
            # near-empty space: a dark, faint electron haze with rare bright specks
            haze = zsum(lambda f: g.noise(s, 2.5 * f, 3.0, 0.55))
            spk = zsum(lambda f: g.band(g.lt(g.vor(s, 9.0 * f)["Distance"], 0.06),
                                        g.gt(g.red(g.vor(s, 9.0 * f)["Color"]), 0.75)))
            emit = g.ramp(haze, [(0.35, (0.01, 0.015, 0.06)), (0.52, (0.05, 0.08, 0.30)),
                                 (0.68, (0.22, 0.28, 0.80)), (0.82, (0.70, 0.75, 1.0))], const=False)
            emit = g.mix(g.m("MINIMUM", g.m("MULTIPLY", spk, 3.0), 1.0), emit, (0.95, 0.97, 1.0))
            estr = g.m("ADD", 1.0, g.m("MULTIPLY", spk, 6.0))
        elif key == "unknown":
            n1 = zsum(lambda f: g.noise(s, 3.0 * f, 4.0, 0.55))
            emit = g.ramp(n1, [(0.32, (0.02, 0.06, 0.45)), (0.5, (0.10, 0.30, 0.95)), (0.66, (0.55, 0.20, 0.95)),
                               (0.8, (0.85, 0.90, 1.0))], const=False)
            estr = g.m("ADD", 0.8, g.m("MULTIPLY", g.m("POWER", n1, 3.0), 4.0))
        elif key == "strings":
            line = zsum(lambda f: g.lt(g.m("ABSOLUTE", g.m("SUBTRACT", g.noise(s, 2.0 * f, 1.0), 0.5)), 0.018))
            line = g.m("MINIMUM", g.m("MULTIPLY", line, 1.6), 1.0)
            emit = g.mix(line, (0.06, 0.10, 0.55), (0.88, 0.93, 1.0))
            estr = g.m("ADD", 0.8, g.m("MULTIPLY", line, 3.5))
        else:
            sc = 6.0 if key == "foam" else 3.0
            edge = zsum(lambda f: g.lt(g.vor(s, sc * f, "DISTANCE_TO_EDGE")["Distance"], 0.05))
            edge = g.m("MINIMUM", g.m("MULTIPLY", edge, 1.6), 1.0)
            cl = zsum(lambda f: g.red(g.vor(s, sc * f)["Color"]))
            base = g.mix(cl, (0.30, 0.32, 0.90), (0.55, 0.45, 0.98))
            emit = g.mix(edge, base, (0.92, 0.95, 1.0))
            estr = g.m("ADD", 0.7, g.m("MULTIPLY", edge, 2.5))
        colr = (0.0, 0.0, 0.0)
    for sock, v in ((bsdf.inputs["Base Color"], colr), (bsdf.inputs["Emission Color"], emit),
                    (bsdf.inputs["Emission Strength"], estr)):
        if v is None:
            continue
        if isinstance(v, tuple):
            sock.default_value = (*v, 1)
        elif isinstance(v, float):
            sock.default_value = v
        else:
            nt.links.new(v, sock)
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    return m


FIELD_KEYS = ["grains", "cells", "disloc", "clusters", "empty"]
FMAT = {k: field_mat(k) for k in FIELD_KEYS}


def unit_cube_vf():
    v = np.array([(x, y, z) for x in (-0.5, 0.5) for y in (-0.5, 0.5) for z in (-0.5, 0.5)], float)
    f = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]
    return v, f


_cv, _cf = unit_cube_vf()
BLOCK = {}
for part in ("kept", "gone"):
    o = mesh("Block_" + part, _cv, _cf, FMAT["grains"], col, smooth=False)
    o["cen"] = (0.0, 0.0, 0.0)
    o["dim"] = (1.0, 1.0, 1.0)
    o["zf"] = 0.0
    o["seed"] = 0.0
    BLOCK[part] = o


# ================================================================= the glass box (mesh levels)
def glass_mat():
    m, nt, out = new_mat("Glass")
    tr = node(nt, "ShaderNodeBsdfTransparent", Color=(1.0, 1.0, 1.0, 1))
    em = node(nt, "ShaderNodeEmission", Color=(1.0, 1.0, 1.0, 1), Strength=1.0)
    lw = node(nt, "ShaderNodeLayerWeight", Blend=0.25)
    mx = nt.nodes.new("ShaderNodeMixShader")
    f = math_node(nt, "MULTIPLY", lw.outputs["Fresnel"], 0.10)
    nt.links.new(f, mx.inputs[0])
    nt.links.new(tr.outputs[0], mx.inputs[1])
    nt.links.new(em.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs[0])
    return m


glass_m = glass_mat()
edge_m, _nt, _o = new_mat("Edge")
_em = node(_nt, "ShaderNodeEmission", Color=(1, 1, 1, 1), Strength=2.2)
_nt.links.new(_em.outputs[0], _o.inputs[0])
GLASS = {p: mesh("Glass_" + p, _cv, _cf, glass_m, col, smooth=False) for p in ("kept", "gone")}
for o in GLASS.values():
    o.visible_shadow = False
EDGES = {}
_E = [(0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7)]


def edges_vf(dims, w=0.006):
    corners = np.array([(x, y, z) for x in (-0.5, 0.5) for y in (-0.5, 0.5) for z in (-0.5, 0.5)]) * np.array(dims)
    verts, faces = [], []
    for a, b in _E:
        pa, pb = corners[a], corners[b]
        d = pb - pa
        ax = int(np.argmax(np.abs(d)))
        lo = np.minimum(pa, pb) - w
        hi = np.maximum(pa, pb) + w
        bv = np.array([(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
        k = len(verts)
        verts.extend(bv.tolist())
        faces.extend([[k + i for i in fc] for fc in _cf])
    return np.array(verts), faces


for p in ("kept", "gone"):
    v, f = edges_vf((1, 1, 1))
    o = mesh("Edges_" + p, v, f, edge_m, col, smooth=False)
    o.visible_shadow = False
    EDGES[p] = o


def set_edges(o, dims):
    v, _ = edges_vf(dims)
    o.data.vertices.foreach_set("co", v.astype(np.float32).ravel())
    o.data.update()


# ================================================================= the cleaver
steel_m, _nt, _o = new_mat("Steel")
_p = node(_nt, "ShaderNodeBsdfPrincipled", Roughness=0.32, Metallic=1.0)
_p.inputs["Base Color"].default_value = (0.42, 0.43, 0.45, 1)
_p.inputs["Anisotropic"].default_value = 0.6
_tc = node(_nt, "ShaderNodeTexCoord")
_nz = node(_nt, "ShaderNodeTexNoise", Scale=1.0, Detail=2.0)
_mp = node(_nt, "ShaderNodeMapping")
_mp.inputs["Scale"].default_value = (2.0, 300.0, 2.0)
_nt.links.new(_tc.outputs["Object"], _mp.inputs[0])
_nt.links.new(_mp.outputs[0], _nz.inputs["Vector"])
_bp = node(_nt, "ShaderNodeBump", Strength=0.05, Distance=0.01)
_nt.links.new(_nz.outputs["Fac"], _bp.inputs["Height"])
_nt.links.new(_bp.outputs["Normal"], _p.inputs["Normal"])
_nt.links.new(_p.outputs[0], _o.inputs[0])
handle_m, _nt, _o = new_mat("Handle")
_p = node(_nt, "ShaderNodeBsdfPrincipled", Roughness=0.35)
_p.inputs["Base Color"].default_value = (0.03, 0.03, 0.035, 1)
_p.inputs["Coat Weight"].default_value = 0.6
_nt.links.new(_p.outputs[0], _o.inputs[0])
rivet_m, _nt, _o = new_mat("Rivet")
_p = node(_nt, "ShaderNodeBsdfPrincipled", Roughness=0.25, Metallic=1.0)
_p.inputs["Base Color"].default_value = (0.85, 0.8, 0.7, 1)
_nt.links.new(_p.outputs[0], _o.inputs[0])


def knife_parts():
    """Cleaver in its own frame: blade in the x-z plane, edge along -z, spine at z=0, handle toward -x."""
    parts = []
    # blade: rounded rectangle profile extruded in y, thinner at the edge
    n = 64
    prof = []
    W, Hh, rc = 1.55, 0.62, 0.08
    for i in range(n):
        tt = i / n
        if tt < 0.25:
            x, z = W * tt / 0.25, 0.0
        elif tt < 0.5:
            x, z = W, -Hh * (tt - 0.25) / 0.25
        elif tt < 0.75:
            x, z = W * (1 - (tt - 0.5) / 0.25), -Hh
        else:
            x, z = 0.0, -Hh * (1 - (tt - 0.75) / 0.25)
        prof.append((x, z))
    prof = np.array(prof)
    prof[:, 0] = np.clip(prof[:, 0], rc * 0.3, W - rc * 0.3)
    verts, faces = [], []
    for side in (-1, 1):
        for x, z in prof:
            th = 0.016 if z > -Hh * 0.75 else 0.016 * (1 - (-(z) - Hh * 0.75) / (Hh * 0.25)) + 0.002
            verts.append((x, side * th, z))
    for i in range(n):
        faces.append([i, (i + 1) % n, n + (i + 1) % n, n + i])
    faces.append(list(range(n))[::-1])
    faces.append(list(range(n, 2 * n)))
    parts.append((np.array(verts), faces, steel_m))
    v, f = SPH_S
    hv = np.sign(v) * np.abs(v) ** 0.5 * np.array([0.36, 0.05, 0.075])
    parts.append((hv + np.array([-0.38, 0, -0.08]), f, handle_m))
    for k in range(3):
        rv = v * np.array([0.022, 0.056, 0.022]) + np.array([-0.14 - 0.2 * k, 0, -0.08])
        parts.append((rv, f, rivet_m))
    bolster = np.sign(v) * np.abs(v) ** 0.5 * np.array([0.05, 0.035, 0.07]) + np.array([-0.02, 0, -0.08])
    parts.append((bolster, f, steel_m))
    return parts


KNIFE = []
for k, (v, f, m) in enumerate(knife_parts()):
    o = mesh(f"Knife{k}", v, f, m, col, smooth=(k > 0))
    o.rotation_mode = "QUATERNION"
    KNIFE.append(o)

# ================================================================= studio: shadow-catcher floor, lights, camera
floor = mesh("Floor", np.array([(-60, -60, 0), (60, -60, 0), (60, 60, 0), (-60, 60, 0)]), [[0, 1, 2, 3]],
             bpy.data.materials.new("FloorM"), col, smooth=False)
floor.is_shadow_catcher = True


def light(name, loc, target, energy, size, color):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy, ld.color, ld.size, ld.shape = energy, color, size, "DISK"
    o = bpy.data.objects.new(name, ld)
    o.location = loc
    o.rotation_euler = (V(loc) - V(target)).to_track_quat("Z", "Y").to_euler()
    col.objects.link(o)
    return o


LIGHTS = [light("Key", (-2.8, -2.6, 4.6), (0, 0, 0.4), float(os.environ.get("KEY_E", "350")), 2.5, (1.0, 0.97, 0.93)),
          light("Fill", (4.0, -2.0, 2.5), (0, 0, 0.4), 140.0, 4.0, (0.92, 0.95, 1.0)),
          light("Rim", (1.5, 5.0, 3.5), (0, 0, 0.4), 320.0, 3.0, (1.0, 1.0, 1.0))]

# Shadow proxies. Levels whose content fills the box (circuit board, chip package, transistor, crystal) hold
# thousands of parts; most lie outside the box and are clipped away by transparency, and every shadow ray has to
# pass through all of them (5 min a frame, or a black blot when the bounce limit runs out). So those parts cast no
# shadows; a plain box does instead, but only onto the floor: each light gets a twin that lights the floor alone
# and is blocked only by the proxies and the knife, while the original lights everything except the floor.
PROXY_KEYS = ("booster", "engines", "engine", "chamber", "throat", "wall", "channel", "crystal")
for _cl in [CONTENT[_k] for _k in PROXY_KEYS] + list(STAGE.values()):
    for _o in _cl.all_objects:
        _o.visible_shadow = False
SHADOW = {}
for _p in ("kept", "gone"):
    _o = mesh("Shadow_" + _p, _cv, _cf, bpy.data.materials.new("ShadowM"), col, smooth=False)
    _o.visible_camera = _o.visible_diffuse = _o.visible_glossy = False
    _o.visible_transmission = _o.visible_volume_scatter = False
    _o.hide_render = True
    SHADOW[_p] = _o


def _excl(name, objs):
    c = bpy.data.collections.new(name)
    for o in objs:
        c.objects.link(o)
        c.collection_objects[len(c.objects) - 1].light_linking.link_state = "EXCLUDE"
    return c


FLOOR_ONLY = bpy.data.collections.new("FloorOnly")
FLOOR_ONLY.objects.link(floor)
NOT_FLOOR = _excl("NotFloor", [floor])
NO_PROXY = _excl("NoProxy", list(SHADOW.values()))
for _L in list(LIGHTS):
    _t = _L.copy()
    _t.data = _L.data.copy()
    _t.name = _L.name + "_floor"
    col.objects.link(_t)
    _L.light_linking.receiver_collection = NOT_FLOOR
    if os.environ.get("LLT") != "noblock":
        _L.light_linking.blocker_collection = NO_PROXY
    _t.light_linking.receiver_collection = FLOOR_ONLY
    LIGHTS.append(_t)
# the fire's own light: a warm point light at the merged exhaust, placed per frame in display units
_fd = bpy.data.lights.new("FireLight", "POINT")
_fd.color = (1.0, 0.55, 0.22)
_fd.shadow_soft_size = 0.05
FIRE_LIGHT = bpy.data.objects.new("FireLight", _fd)
col.objects.link(FIRE_LIGHT)
FIRE_LIGHT.light_linking.receiver_collection = NOT_FLOOR
FIRE_W = np.array((WLD.AX[0], WLD.AX[1], WLD.Z_T - 1.77 - 1.3)) / L.S0      # world point (starting-box units)
FIRE_E = float(os.environ.get("FIRE_E", "2.0"))
world = bpy.data.worlds.new("W")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.05, 0.06, 0.10, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 1.0

cam_d = bpy.data.cameras.new("Cam")
cam_d.lens = 50
cam_d.sensor_width = 36
cam_d.clip_start = 0.05
cam = bpy.data.objects.new("Cam", cam_d)
CAM_LOC = V((3.05, -4.55, 2.85))
CAM_TGT = V((0.0, 0.0, 0.52))
cam.location = CAM_LOC
cam.rotation_mode = "QUATERNION"
cam.rotation_quaternion = (CAM_TGT - CAM_LOC).to_track_quat("-Z", "Y")
col.objects.link(cam)
scene.camera = cam


# ================================================================= posing
def knife_pose(kn):
    """Place the cleaver: blade in the cut plane, edge moving through the box, from a different side per axis.
    Knife frame: blade along local x (0..1.55), edge at local z = -0.62, plane normal = local y."""
    axis, dims, cen, u = kn["axis"], np.array(kn["dims"]), np.array(kn["centre"]), kn["u"]
    sc = 0.85 * float(max(dims))
    if axis == 0:
        m, lx = np.array([0.0, 0.0, -1.0]), np.array([0.0, -1.0, 0.0])
    elif axis == 1:
        m, lx = np.array([0.0, 0.0, -1.0]), np.array([1.0, 0.0, 0.0])
    else:
        m, lx = np.array([-1.0, 0.0, 0.0]), np.array([0.0, -1.0, 0.0])
    lz = -m
    ly = np.cross(lz, lx)
    ext = float(np.abs(m) @ dims) / 2
    e0 = cen @ m - ext - 0.62 * sc - 0.5
    e1 = cen @ m + ext - 0.004
    if u <= 1.0:
        e = e0 + (e1 - e0) * u
    else:
        e = e1 - (e1 - e0) * P.ease((u - 1.0) / 0.9)
    origin = np.zeros(3)
    origin += lx * (cen @ lx - 0.775 * sc)
    origin += ly * (cen @ ly)
    origin += m * (e - 0.62 * sc)
    R = Matrix(((lx[0], ly[0], lz[0]), (lx[1], ly[1], lz[1]), (lx[2], ly[2], lz[2])))
    q = R.to_quaternion()
    for o in KNIFE:
        o.hide_render = False
        o.location = tuple(origin)
        o.rotation_quaternion = q
        o.scale = (sc, sc, sc)


def place_part(part, key, kind, bx, li):
    """Show one box (kept or gone) of level `key`."""
    dims = np.array(bx["dims"])
    c = np.array(bx["centre"])
    lo, hi = c - dims / 2, c + dims / 2
    if kind == "mesh":
        e = INST[(key, part)]
        e.hide_render = False
        cb = bx["cbox"] - (1 if bx.get("flip") else 0)
        if (key, cb) in STAGE:
            e.instance_collection = STAGE[(key, cb)]
        z = bx["zoom"]
        rel = np.array(bx["rel"])
        e.matrix_world = Matrix.Translation(V(tuple(c - rel * z))) @ Matrix.Scale(z, 4)
        e["bmin"] = tuple(lo)
        e["bmax"] = tuple(hi)
        g = GLASS[part]
        g.hide_render = False
        g.location = tuple(c)
        g.scale = tuple(dims)
        EDGES[part].hide_render = False
        EDGES[part].location = tuple(c)
        set_edges(EDGES[part], dims)
        if part == "kept" and key in ("rocket", "booster", "engines", "engine"):
            w_c, w_s = P.ORIGIN[key]
            qf = (FIRE_W - np.array(w_c)) / w_s
            FIRE_LIGHT.hide_render = False
            FIRE_LIGHT.location = tuple(c + (qf - rel) * z)
            FIRE_LIGHT.data.energy = FIRE_E * (z / w_s) ** 2
        if key in PROXY_KEYS:
            sh = SHADOW[part]
            sh.hide_render = False
            sh.location = tuple(c)
            sh.scale = tuple(dims * 0.98)
    else:
        b = BLOCK[part]
        b.hide_render = False
        b.data.materials[0] = FMAT[key]
        b.location = tuple(c)
        b.scale = tuple(dims)
        if key in P.FREE:
            rel, dm, zl = P.anchored(bx, li)
        else:
            rel, dm, zl = bx["rel"], tuple(np.array(bx["dims"]) / bx["zoom"]), math.log2(bx["zoom"])
        b["cen"] = tuple(float(x) for x in rel)
        b["dim"] = tuple(float(x) for x in dm)
        b["zf"] = float(zl)
        b["seed"] = float(li)


ALL_DYN = [FIRE_LIGHT] + list(INST.values()) + list(SHADOW.values()) + list(BLOCK.values()) + list(GLASS.values()) + list(EDGES.values()) + KNIFE


def pose(p):
    for o in ALL_DYN:
        o.hide_render = True
    key = L.LEVELS[p["li"]][0]
    kind = L.LEVELS[p["li"]][5]
    place_part("kept", key, kind, p["kept"], p["li"])
    if p.get("gone"):
        place_part("gone", key, kind, p["gone"], p["li"])
    if p.get("knife"):
        knife_pose(p["knife"])


def screen_border(p):
    """Normalised render border around everything that is visible (box, flying half, knife, shadow)."""
    pts = []
    for part in ("kept", "gone"):
        bx = p.get(part)
        if not bx:
            continue
        c, d = np.array(bx["centre"]), np.array(bx["dims"])
        for sx in (-0.5, 0.5):
            for sy in (-0.5, 0.5):
                for sz in (-0.5, 0.5):
                    pts.append(c + d * np.array([sx, sy, sz]))
        for sx in (-1.0, 2.2):                                   # the soft shadow falls back and to the right
            for sy in (-1.0, 2.2):
                pts.append(np.array([c[0] + d[0] * sx, c[1] + d[1] * sy, 0.0]))
    if p.get("knife"):
        bpy.context.view_layer.update()
        for o in KNIFE[:2]:
            mw = o.matrix_world
            vv = o.data.vertices
            for i in range(0, len(vv), 4):
                pts.append(np.array(mw @ vv[i].co))
    xs, ys = [], []
    for q in pts:
        co = world_to_camera_view(scene, cam, V(tuple(q)))
        xs.append(co.x)
        ys.append(co.y)
    m = 0.06
    return max(0.0, min(xs) - m), min(1.0, max(xs) + m), max(0.0, min(ys) - m), min(1.0, max(ys) + m)


# ================================================================= render settings
r = scene.render
r.engine = "CYCLES"
r.resolution_x, r.resolution_y = RES
r.resolution_percentage = 100
r.film_transparent = True
r.image_settings.file_format = "PNG"
r.image_settings.color_mode = "RGBA"
r.use_motion_blur = False
r.use_border = True
r.use_crop_to_border = False
c = scene.cycles
c.device = "CPU"
c.samples = SPP
c.use_adaptive_sampling = True
c.adaptive_threshold = 0.04
c.use_denoising = True
c.denoising_quality = "BALANCED"
c.max_bounces = 4
c.diffuse_bounces = 1
c.glossy_bounces = 1
c.transparent_max_bounces = int(os.environ.get("TBOUNCE", "512"))
c.transmission_bounces = 2
c.caustics_reflective = False
c.caustics_refractive = False
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"

if __name__ == "__main__" or True:
    if "--keys" in args:
        import collections
        uniq = collections.OrderedDict()
        for f in range(L.NFRAMES):
            pp = P.frame_pose(f / L.FPS)
            uniq.setdefault(pp["key"], f)
        frames = list(uniq.values())
    elif "--frames" in args:
        frames = [int(v) for v in args[args.index("--frames") + 1].split(",")]
    else:
        frames = []
    for f in frames:
        pp = P.frame_pose(f / L.FPS)
        if pp["end"]:
            continue
        path = os.path.join(OUT, "r_" + "_".join(str(x) for x in pp["key"]) + ".png")
        if os.path.exists(path):
            continue
        pose(pp)
        x0, x1, y0, y1 = screen_border(pp)
        r.border_min_x, r.border_max_x, r.border_min_y, r.border_max_y = x0, x1, y0, y1
        r.filepath = path
        bpy.ops.render.render(write_still=True)
        print("rendered", f, path, flush=True)
