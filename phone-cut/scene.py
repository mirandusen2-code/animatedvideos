"""Blender scene for "Cutting a Human in Half Until the Smallest Thing" (Cycles CPU + OSL, posed per frame).

One box on a soft studio floor, one cleaver, 20 worlds. Mesh levels (a figure, a thigh, a cell, a molecule, an atom...)
sit in a glass box and are clipped to it in the shader; their cut faces come from back faces ("caps"), so every cut
shows a clean, coloured cross-section. Field levels (bone, marrow, cells, hemoglobin, empty space, the unknown) fill
the box with a 3D pattern written in OSL, so any cut face shows the right inside.
Renders RGBA with a transparent background (the studio gradient and graphics are added in post), only inside the
screen box of what moves, which keeps a 1080p frame to a few seconds.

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


# ----------------------------------------------------------------- the phone world (metres, centred on the phone)
# x = width, y = thickness (screen on -y, toward the camera), z = height. One model serves four levels (phone, inside,
# board, chip): each level gets the parts that touch its box, mapped into its own units (pose.ORIGIN).
MM = 1e-3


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


def flip(vf):
    v, f = vf
    return v, [ff[::-1] for ff in f]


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


def screen_mat():
    """Front glass: glossy black over a home screen (wallpaper, a grid of app icons, a dock, the camera pill),
    clipped; pale glass when cut."""
    m, nt, out = new_mat("Screen")
    g = G(nt)
    tc = g.n("ShaderNodeTexCoord")
    x, y, z = g.sep(tc.outputs["Generated"])
    n1 = g.noise(tc.outputs["Generated"], 2.2, 2.0, 0.5)
    wave = g.m("SINE", g.m("ADD", g.m("MULTIPLY", z, 9.0), g.m("MULTIPLY", n1, 5.0)))
    t = g.m("ADD", g.m("MULTIPLY", z, 0.7), g.m("MULTIPLY", wave, 0.12))
    wall = g.ramp(t, [(0.0, (0.10, 0.05, 0.35)), (0.35, (0.35, 0.12, 0.70)), (0.6, (0.12, 0.45, 0.95)),
                      (0.9, (0.70, 0.85, 1.0))], const=False)

    def icons(z0, z1, rows, cols=4):
        """rounded-square icons in a cols x rows grid between heights z0..z1; returns (mask, colour)"""
        u = g.m("MULTIPLY", g.m("SUBTRACT", x, 0.07), cols / 0.86)
        v = g.m("MULTIPLY", g.m("SUBTRACT", z, z0), rows / (z1 - z0))
        fu = g.m("SUBTRACT", g.m("FRACT", u), 0.5)
        fv = g.m("SUBTRACT", g.m("FRACT", v), 0.5)
        inside = g.band(g.gt(u, 0.0), g.lt(u, float(cols)), g.gt(v, 0.0), g.lt(v, float(rows)))
        ax = g.m("MAXIMUM", g.m("SUBTRACT", g.m("ABSOLUTE", fu), 0.20), 0.0)
        ay = g.m("MAXIMUM", g.m("SUBTRACT", g.m("ABSOLUTE", g.m("MULTIPLY", fv, 0.55 * rows / (z1 - z0) / cols * 0.86
                                                                  * 1.0)), 0.20), 0.0)
        rr = g.vm("LENGTH", g.comb(ax, ay, 0.0))
        mask = g.band(inside, g.lt(rr, 0.10))
        wn = nt.nodes.new("ShaderNodeTexWhiteNoise")
        wn.noise_dimensions = "3D"
        nt.links.new(g.comb(g.m("FLOOR", u), g.m("FLOOR", v), z0), wn.inputs["Vector"])
        colr = g.ramp(wn.outputs["Value"], [(0.0, (0.20, 0.75, 0.35)), (0.15, (0.95, 0.30, 0.25)),
                                            (0.30, (0.25, 0.55, 1.0)), (0.45, (1.0, 0.75, 0.15)),
                                            (0.6, (0.95, 0.95, 0.97)), (0.75, (0.60, 0.35, 0.95)),
                                            (0.88, (0.15, 0.80, 0.85))])
        shade = g.m("ADD", 0.85, g.m("MULTIPLY", g.m("SUBTRACT", 0.5, fv), 0.3))
        return mask, g.mix(g.m("SUBTRACT", 1.0, shade), colr, (0.05, 0.05, 0.08))

    m1, c1 = icons(0.40, 0.86, 6)
    m2, c2 = icons(0.035, 0.105, 1)
    dock = g.band(g.lt(z, 0.125), g.gt(z, 0.02), g.gt(x, 0.04), g.lt(x, 0.96))
    col_ = g.mix(g.m("MULTIPLY", dock, 0.35), wall, (0.85, 0.88, 0.95))
    col_ = g.mix(m1, col_, c1)
    col_ = g.mix(m2, col_, c2)
    pill = g.lt(g.vm("LENGTH", g.comb(g.m("MAXIMUM", g.m("SUBTRACT", g.m("ABSOLUTE", g.m("SUBTRACT", x, 0.5)),
                                                                          0.10), 0.0),
                                       g.m("MULTIPLY", g.m("SUBTRACT", z, 0.955), 2.0), 0.0)), 0.035)
    col_ = g.mix(pill, col_, (0.0, 0.0, 0.0))
    p = g.n("ShaderNodeBsdfPrincipled", Roughness=0.05)
    p.inputs["Base Color"].default_value = (0.01, 0.01, 0.015, 1)
    p.inputs["Coat Weight"].default_value = 1.0
    nt.links.new(col_, p.inputs["Emission Color"])
    p.inputs["Emission Strength"].default_value = 1.0
    nt.links.new(p.outputs[0], out.inputs[0])
    return clip_wrap(m, (0.72, 0.84, 0.88), 0.35)


PMAT = {}


def phone_mats():
    S = solid
    PMAT.update({
        "frame": S("Frame", (0.56, 0.56, 0.58), 0.28, cap=(0.74, 0.74, 0.76), metal=1.0),
        "screen": screen_mat(),
        "oled": S("OLED", (0.08, 0.04, 0.12), 0.4, cap=(0.30, 0.12, 0.42)),
        "back": S("BackGlass", (0.13, 0.17, 0.30), 0.45, cap=(0.62, 0.72, 0.78), coat=0.8),
        "plate": S("Plate", (0.74, 0.75, 0.78), 0.35, cap=(0.84, 0.84, 0.86), metal=1.0),
        "foil": S("Foil", (0.80, 0.80, 0.82), 0.3, cap=(0.85, 0.85, 0.87), metal=0.8),
        "anode": S("Anode", (0.10, 0.10, 0.11), 0.6, cap=(0.12, 0.12, 0.14)),
        "sep": S("Separator", (0.95, 0.95, 0.92), 0.6, cap=(0.96, 0.96, 0.93)),
        "cathode": S("Cathode", (0.30, 0.34, 0.44), 0.5, cap=(0.34, 0.40, 0.55)),
        "copper": S("Copper", (0.85, 0.50, 0.26), 0.3, cap=(0.92, 0.58, 0.30), metal=1.0, cap_emit=0.35),
        "fr4": S("FR4", (0.62, 0.56, 0.28), 0.6, cap=(0.70, 0.64, 0.34)),
        "mask": S("Mask", (0.08, 0.42, 0.24), 0.35, cap=(0.12, 0.55, 0.32), coat=0.4),
        "sub": S("Substrate", (0.24, 0.20, 0.14), 0.5, cap=(0.36, 0.30, 0.20)),
        "solder": S("Solder", (0.78, 0.78, 0.80), 0.25, cap=(0.86, 0.86, 0.88), metal=1.0),
        "die": S("Die", (0.30, 0.33, 0.42), 0.25, cap=(0.46, 0.50, 0.62), metal=0.3, coat=0.6),
        "active": S("Active", (0.72, 0.42, 0.85), 0.3, cap=(0.80, 0.50, 0.92), cap_emit=0.4),
        "under": S("Underfill", (0.90, 0.84, 0.66), 0.6, cap=(0.92, 0.86, 0.70)),
        "mold": S("Mold", (0.05, 0.05, 0.06), 0.55, cap=(0.16, 0.16, 0.18)),
        "dram": S("DRAM", (0.38, 0.42, 0.50), 0.3, cap=(0.52, 0.56, 0.66), metal=0.3),
        "attach": S("Attach", (0.20, 0.16, 0.30), 0.5, cap=(0.30, 0.24, 0.42)),
        "chipblk": S("ChipBlack", (0.04, 0.04, 0.05), 0.45, cap=(0.30, 0.32, 0.38)),
        "capbody": S("CapBody", (0.66, 0.54, 0.40), 0.5, cap=(0.74, 0.62, 0.46)),
        "capend": S("CapEnd", (0.86, 0.86, 0.88), 0.25, cap=(0.90, 0.90, 0.92), metal=1.0),
        "ind": S("Inductor", (0.12, 0.12, 0.13), 0.5, cap=(0.36, 0.30, 0.24)),
        "camhouse": S("CamHousing", (0.06, 0.06, 0.07), 0.4, cap=(0.20, 0.20, 0.22)),
        "lens": S("Lens", (0.55, 0.75, 0.95), 0.05, cap=(0.70, 0.88, 1.0), coat=1.0, cap_emit=0.45),
        "sensor": S("Sensor", (0.25, 0.10, 0.45), 0.2, cap=(0.45, 0.25, 0.70), coat=0.5),
        "ring": S("CamRing", (0.70, 0.70, 0.73), 0.2, cap=(0.80, 0.80, 0.82), metal=1.0),
        "speaker": S("Speaker", (0.10, 0.10, 0.11), 0.6, cap=(0.30, 0.30, 0.33)),
        "magnet": S("Magnet", (0.60, 0.62, 0.66), 0.3, cap=(0.70, 0.72, 0.76), metal=1.0),
        "taptic": S("Taptic", (0.45, 0.46, 0.50), 0.35, cap=(0.58, 0.58, 0.62), metal=0.8),
    })


def phone_parts():
    """List of (material key, verts in metres, faces)."""
    P_ = []
    add = lambda mk, vf: P_.append((mk, np.asarray(vf[0], float), vf[1]))  # noqa: E731
    W, T, H = 71.6 * MM, 7.8 * MM, 147.0 * MM
    # frame: a hollow rounded shell (outer surface + inward-facing inner surface)
    add("frame", rbox_vf((0, 0, 0), (W, 7.18 * MM, H), 0.16))
    add("frame", flip(rbox_vf((0, 0, 0), (W - 2.6 * MM, 6.86 * MM, H - 2.6 * MM), 0.12)))
    add("screen", rbox_vf((0, -3.75 * MM, 0), (W - 0.6 * MM, 0.62 * MM, H - 0.6 * MM), 0.14))
    add("back", rbox_vf((0, 3.75 * MM, 0), (W - 0.6 * MM, 0.62 * MM, H - 0.6 * MM), 0.14))
    add("oled", box_vf((-34 * MM, -3.42 * MM, -71 * MM), (34 * MM, -3.05 * MM, 71 * MM)))
    add("plate", box_vf((-34.4 * MM, -3.0 * MM, -71.5 * MM), (34.4 * MM, -2.6 * MM, 71.5 * MM)))
    # battery: a foil pouch of stacked electrode layers
    bx0, bx1, bz0, bz1 = -31 * MM, 31 * MM, -62 * MM, 17 * MM
    add("foil", box_vf((bx0 - 0.3 * MM, -2.55 * MM, bz0 - 0.3 * MM), (bx1 + 0.3 * MM, 3.05 * MM, bz1 + 0.3 * MM)))
    y = -2.45 * MM
    seq = ("anode", "sep", "cathode", "sep")
    k = 0
    while y < 2.9 * MM:
        th = 0.30 * MM if seq[k % 4] != "sep" else 0.12 * MM
        add(seq[k % 4], box_vf((bx0, y, bz0), (bx1, min(y + th, 2.95 * MM), bz1)))
        if seq[k % 4] in ("anode", "cathode"):                      # current collector foil in the middle
            ym = y + th / 2
            add("copper" if seq[k % 4] == "anode" else "foil", box_vf((bx0, ym - 0.012 * MM, bz0),
                                                                     (bx1, ym + 0.012 * MM, bz1)))
        y += th
        k += 1
    # logic board: 8-layer PCB, y from -1.05 to -0.25 mm
    px0, px1, pz0, pz1 = -33 * MM, 12 * MM, 21 * MM, 69 * MM
    yb = -1.05 * MM
    add("mask", box_vf((px0, yb, pz0), (px1, yb + 0.03 * MM, pz1)))
    yy = yb + 0.03 * MM
    for j in range(8):
        add("copper", box_vf((px0, yy, pz0), (px1, yy + 0.035 * MM, pz1)))
        yy += 0.035 * MM
        if j < 7:
            add("fr4", box_vf((px0, yy, pz0), (px1, yy + 0.06 * MM, pz1)))
            yy += 0.06 * MM
    # vias through the board (copper barrels)
    g = np.random.default_rng(4)
    for _ in range(140):
        cx, cz = g.uniform(px0 + 1 * MM, px1 - 1 * MM), g.uniform(pz0 + 1 * MM, pz1 - 1 * MM)
        add("copper", cyl_vf((cx, yb, cz), (cx, -0.25 * MM, cz), 0.08 * MM, 16))
    add("mask", box_vf((px0, -0.28 * MM, pz0), (px1, -0.25 * MM, pz1)))
    # the main chip (SoC) and its memory (package on package), centred at x=-10.5, z=44.2 mm
    cx, cz = -10.5 * MM, 44.2 * MM
    sx, sz = 7.5 * MM, 7.25 * MM
    # BGA balls under the package
    xs = np.arange(cx - sx + 0.3 * MM, cx + sx - 0.2 * MM, 0.35 * MM)
    zs = np.arange(cz - sz + 0.3 * MM, cz + sz - 0.2 * MM, 0.35 * MM)
    vv, ff = [], []
    sb = uv_vf(14, 8)
    for x_ in xs:
        for z_ in zs:
            v, f = ell_vf((x_, -0.125 * MM, z_), (0.125 * MM, 0.13 * MM, 0.125 * MM), sb)
            ff += [[i + len(vv) for i in fc] for fc in f]
            vv += v.tolist()
    add("solder", (np.array(vv), ff))
    # package substrate: dark core with copper layers, y 0..0.35 mm
    yy = 0.0
    for j in range(7):
        th = 0.06 * MM if j % 2 == 0 else 0.0233 * MM
        add("sub" if j % 2 == 0 else "copper", box_vf((cx - sx, yy, cz - sz), (cx + sx, yy + th, cz + sz)))
        yy += th
    # the silicon die, flipped: active side (with its wiring) facing down onto copper pillars in underfill
    dx, dz = 4.6 * MM, 4.6 * MM
    add("under", box_vf((cx - dx - 0.25 * MM, 0.35 * MM, cz - dz - 0.25 * MM),
                        (cx + dx + 0.25 * MM, 0.40 * MM, cz + dz + 0.25 * MM)))
    vv, ff = [], []
    sp = uv_vf(12, 6)
    for x_ in np.arange(cx - 1.4 * MM, cx + 1.4 * MM, 0.13 * MM):        # copper pillars near the dive point
        for z_ in np.arange(cz - 1.4 * MM, cz + 1.4 * MM, 0.13 * MM):
            v, f = cyl_vf((x_, 0.35 * MM, z_), (x_, 0.40 * MM, z_), 0.032 * MM, 14)
            ff += [[i + len(vv) for i in fc] for fc in f]
            vv += v.tolist()
    add("copper", (np.array(vv), ff))
    add("active", box_vf((cx - dx, 0.40 * MM, cz - dz), (cx + dx, 0.415 * MM, cz + dz)))
    add("die", box_vf((cx - dx, 0.415 * MM, cz - dz), (cx + dx, 0.70 * MM, cz + dz)))
    # memory package on top: a ring of tall balls, its own substrate, four stacked DRAM dies in black mould
    vv, ff = [], []
    for x_ in np.arange(cx - sx + 0.35 * MM, cx + sx - 0.2 * MM, 0.42 * MM):
        for z_ in np.arange(cz - sz + 0.35 * MM, cz + sz - 0.2 * MM, 0.42 * MM):
            if abs(x_ - cx) < dx + 0.6 * MM and abs(z_ - cz) < dz + 0.6 * MM:
                continue
            v, f = ell_vf((x_, 0.62 * MM, z_), (0.16 * MM, 0.27 * MM, 0.16 * MM), sb)
            ff += [[i + len(vv) for i in fc] for fc in f]
            vv += v.tolist()
    add("solder", (np.array(vv), ff))
    add("sub", box_vf((cx - sx, 0.90 * MM, cz - sz), (cx + sx, 1.10 * MM, cz + sz)))
    add("copper", box_vf((cx - sx, 0.99 * MM, cz - sz), (cx + sx, 1.01 * MM, cz + sz)))
    add("mold", box_vf((cx - sx, 1.10 * MM, cz - sz), (cx + sx, 1.95 * MM, cz + sz)))
    for j in range(4):
        y0 = 1.16 * MM + j * 0.18 * MM
        off = (j % 2) * 0.4 * MM
        add("attach", box_vf((cx - 5.4 * MM + off, y0, cz - 5.0 * MM), (cx + 5.4 * MM + off, y0 + 0.03 * MM,
                                                                          cz + 5.0 * MM)))
        add("dram", box_vf((cx - 5.4 * MM + off, y0 + 0.03 * MM, cz - 5.0 * MM),
                           (cx + 5.4 * MM + off, y0 + 0.15 * MM, cz + 5.0 * MM)))
    # other chips on the board
    for (x0, z0, x1, z1, h) in ((-31, 23, -20, 35, 1.0), (0, 27, 10, 37, 0.8), (-2, 54, 8, 63, 0.7),
                                (-31, 54, -22, 64, 0.8), (-30, 40, -22, 47, 0.6)):
        add("chipblk", box_vf((x0 * MM, -0.25 * MM, z0 * MM), (x1 * MM, (h - 0.25) * MM, z1 * MM)))
    for k in range(7):                                                  # power inductors
        x0 = (-31 + 4.2 * k) * MM
        add("ind", box_vf((x0, -0.25 * MM, 65.5 * MM), (x0 + 2.0 * MM, 0.75 * MM, 67.1 * MM)))
    # hundreds of tiny capacitors (01005: 0.4 x 0.2 x 0.2 mm), crowded around the main chip
    vb, fb, ve, fe = [], [], [], []
    placed = 0
    while placed < 420:
        r_ = abs(g.normal(0, 7.0 * MM)) + 8.2 * MM
        a_ = g.uniform(0, 2 * math.pi)
        x_, z_ = cx + r_ * math.cos(a_), cz + r_ * math.sin(a_)
        if not (px0 + 0.5 * MM < x_ < px1 - 0.5 * MM and pz0 + 0.5 * MM < z_ < pz1 - 0.5 * MM):
            continue
        big = g.random() < 0.3
        L_, W_ = (0.6 * MM, 0.3 * MM) if big else (0.4 * MM, 0.2 * MM)
        alongx = g.random() < 0.5
        dxl, dzl = (L_ / 2, W_ / 2) if alongx else (W_ / 2, L_ / 2)
        y0, y1 = -0.25 * MM, -0.25 * MM + W_
        v, f = box_vf((x_ - dxl, y0, z_ - dzl), (x_ + dxl, y1, z_ + dzl))
        fb += [[i + len(vb) for i in fc] for fc in f]
        vb += v.tolist()
        e = 0.08 * MM
        for sgn in (-1, 1):
            if alongx:
                xa = x_ + sgn * dxl
                lo, hi = (min(xa, xa - sgn * e) - 0.005 * MM, y0, z_ - dzl - 0.005 * MM), \
                         (max(xa, xa - sgn * e) + 0.005 * MM, y1 + 0.005 * MM, z_ + dzl + 0.005 * MM)
            else:
                za = z_ + sgn * dzl
                lo, hi = (x_ - dxl - 0.005 * MM, y0, min(za, za - sgn * e) - 0.005 * MM), \
                         (x_ + dxl + 0.005 * MM, y1 + 0.005 * MM, max(za, za - sgn * e) + 0.005 * MM)
            v, f = box_vf(lo, hi)
            fe += [[i + len(ve) for i in fc] for fc in f]
            ve += v.tolist()
        placed += 1
    add("capbody", (np.array(vb), fb))
    add("capend", (np.array(ve), fe))
    # cameras on the back, upper right: housing, five lens elements, the sensor, a metal ring
    for (x_, z_) in ((23 * MM, 60 * MM), (23 * MM, 45.5 * MM)):
        add("camhouse", cyl_vf((x_, -1.2 * MM, z_), (x_, 4.9 * MM, z_), 6.2 * MM, 64))
        add("ring", cyl_vf((x_, 3.4 * MM, z_), (x_, 5.0 * MM, z_), 6.6 * MM, 64))
        add("sensor", box_vf((x_ - 3.4 * MM, -1.0 * MM, z_ - 2.6 * MM), (x_ + 3.4 * MM, -0.6 * MM, z_ + 2.6 * MM)))
        for j, (yl, rl, tl) in enumerate(((0.2, 2.6, 0.35), (1.0, 3.0, 0.4), (1.9, 3.4, 0.45), (2.9, 3.9, 0.5),
                                          (4.1, 4.4, 0.6))):
            add("lens", ell_vf((x_, yl * MM, z_), (rl * MM, tl * MM, rl * MM), uv_vf(48, 16)))
    # speaker, vibration motor, USB-C port at the bottom
    add("speaker", box_vf((-28 * MM, -2.2 * MM, -71 * MM), (2 * MM, 2.4 * MM, -64 * MM)))
    add("magnet", box_vf((-24 * MM, -1.2 * MM, -69.5 * MM), (-2 * MM, 1.4 * MM, -66 * MM)))
    add("taptic", box_vf((8 * MM, -2.2 * MM, -71 * MM), (31 * MM, 2.4 * MM, -63 * MM)))
    add("plate", box_vf((-5 * MM, -1.6 * MM, -73.4 * MM), (5 * MM, 1.6 * MM, -66.5 * MM)))
    add("chipblk", box_vf((-4.2 * MM, -0.9 * MM, -73.6 * MM), (4.2 * MM, 0.9 * MM, -67.5 * MM)))
    for zb in (40 * MM, 25 * MM, 55 * MM):                                # side buttons
        add("frame", rbox_vf((-W / 2 - 0.4 * MM, 0, zb), (1.4 * MM, 2.6 * MM, 9 * MM), 0.3))
    return P_


def build_chain(key):
    """The phone model's parts that touch this level's box, mapped into the level's units and merged per material."""
    c = new_coll(key)
    w_c, w_s = P.ORIGIN[key]
    per = {}
    for mk, v, f in PARTS:
        q = (v / L.S0 - np.array(w_c)) / w_s
        lo, hi = q.min(0), q.max(0)
        if np.any(hi < -0.52) or np.any(lo > 0.52):
            continue
        if key != "phone" and np.max(hi - lo) < 0.004:                  # too small to see at this scale
            continue
        acc = per.setdefault(mk, ([], []))
        n0 = len(acc[0])
        acc[0].extend(q.tolist())
        acc[1].extend([[i + n0 for i in fc] for fc in f])
    for mk, (vv, ff) in per.items():
        mesh(f"{key}_{mk}", np.array(vv), ff, PMAT[mk], c, smooth=mk in ("screen", "back", "frame", "lens", "solder",
                                                                          "camhouse", "ring"))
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
        mesh(name, np.array(vv), ff, mat, coll, smooth=smooth)


SI_C = (0.45, 0.55, 0.78)                      # silicon
SI_CAP = (0.58, 0.68, 0.90)


def build_fet():
    """One FinFET (1 unit = 153 nm): fins along x, three gates along y, spacers, source/drain, contacts, wires."""
    c = new_coll("fet")
    si = solid("FSi", SI_C, 0.35, cap=SI_CAP)
    sti = solid("FSTI", (0.86, 0.90, 0.96), 0.5, cap=(0.92, 0.95, 0.99))
    hk = solid("FHk", (0.78, 0.36, 0.88), 0.3, cap=(0.85, 0.45, 0.95), cap_emit=0.45)
    gm = solid("FGate", (0.42, 0.30, 0.70), 0.3, cap=(0.55, 0.42, 0.85), metal=0.6)
    spc = solid("FSpacer", (0.96, 0.96, 0.98), 0.45, cap=(0.98, 0.98, 1.0))
    epi = solid("FEpi", (0.95, 0.62, 0.25), 0.35, cap=(0.98, 0.70, 0.32), coat=0.4)
    ct = solid("FContact", (0.74, 0.76, 0.80), 0.25, cap=(0.82, 0.84, 0.88), metal=1.0)
    cu = solid("FCu", (0.86, 0.50, 0.26), 0.3, cap=(0.93, 0.58, 0.30), metal=1.0, cap_emit=0.35)
    mesh("Sub", *box_vf((-0.6, -0.6, -0.6), (0.6, 0.6, -0.15)), si, c, smooth=False)
    mesh("STI", *box_vf((-0.6, -0.6, -0.15), (0.6, 0.6, 0.0)), sti, c, smooth=False)
    fins_y = (-0.27, -0.09, 0.09, 0.27)
    gates_x = (-0.31, 0.0, 0.31)
    fins = [rbox_vf((0, y_, -0.20), (1.3, 0.042, 0.80), 0.25) for y_ in fins_y]
    merged("Fins", fins, si, c)
    # gate stacks: high-k liner around each fin inside the gate, metal around that
    merged("HighK", [rbox_vf((gx, y_, -0.02), (0.10, 0.070, 0.46), 0.25) for gx in gates_x for y_ in fins_y], hk, c)
    merged("Gates", [box_vf((gx - 0.05, -0.6, 0.0), (gx + 0.05, 0.6, 0.36)) for gx in gates_x], gm, c, smooth=False)
    merged("Spacers", [box_vf((gx + 0.05, -0.6, 0.0), (gx + 0.08, 0.6, 0.40)) for gx in gates_x] +
           [box_vf((gx - 0.08, -0.6, 0.0), (gx - 0.05, 0.6, 0.40)) for gx in gates_x] +
           [box_vf((gx - 0.05, -0.6, 0.36), (gx + 0.05, 0.6, 0.40)) for gx in gates_x], spc, c, smooth=False)
    # source / drain: faceted epitaxial blobs grown on the fins between the gates
    sd_x = (-0.465, -0.155, 0.155, 0.465)
    merged("Epi", [rbox_vf((sx_, y_, 0.12), (0.20, 0.13, 0.26), 0.9, uv_vf(32, 16)) for sx_ in sd_x for y_ in fins_y],
           epi, c)
    merged("Contacts", [box_vf((sx_ - 0.05, -0.42, 0.18), (sx_ + 0.05, 0.42, 0.42)) for sx_ in sd_x], ct, c,
           smooth=False)
    merged("M0", [box_vf((-0.6, y_ - 0.028, 0.44), (0.6, y_ + 0.028, 0.50)) for y_ in (-0.35, -0.21, -0.07, 0.07,
                                                                                         0.21, 0.35)], cu, c,
           smooth=False)
    return c


def build_gate():
    """The gate stack around the top of one fin (1 unit = 38 nm): silicon fin, ~1 nm oxide, ~1.6 nm high-k,
    work-function metal, tungsten fill; the oxide below the gate between fins."""
    c = new_coll("gate")
    si = solid("GSi", SI_C, 0.35, cap=SI_CAP)
    il = solid("GIL", (0.97, 0.97, 0.99), 0.4, cap=(1.0, 1.0, 1.0), cap_emit=0.5)
    hk = solid("GHk", (0.78, 0.36, 0.88), 0.3, cap=(0.86, 0.46, 0.96), cap_emit=0.5)
    tin = solid("GTiN", (0.80, 0.60, 0.28), 0.3, cap=(0.88, 0.68, 0.34), metal=0.8)
    w = solid("GW", (0.66, 0.68, 0.74), 0.3, cap=(0.76, 0.78, 0.84), metal=1.0)
    sti = solid("GSTI", (0.86, 0.90, 0.96), 0.5, cap=(0.92, 0.95, 0.99))
    fw, top, base = 0.158, 0.15, -0.30
    mesh("W", *box_vf((-0.62, -0.62, base), (0.62, 0.62, 0.62)), w, c, smooth=False)
    mesh("STIg", *box_vf((-0.62, -0.62, -0.62), (0.62, 0.62, base)), sti, c, smooth=False)
    for k, (t, m) in enumerate(((0.130, tin), (0.063, hk), (0.021, il))):
        h = (top + t) - base
        mesh(f"Shell{k}", *rbox_vf((0, 0, base + h / 2 - 0.001 * k), (1.3, fw + 2 * t, h), 0.18), m, c)
        mesh(f"Liner{k}", *box_vf((-0.62, -0.62, base), (0.62, 0.62, base + t)), m, c, smooth=False)
    mesh("Fin", *rbox_vf((0, 0, (top + -0.62) / 2), (1.3, fw, top + 0.62), 0.18), si, c)
    return c


def build_crystal():
    """Silicon crystal (1 unit = 9.54 nm): diamond lattice, a = 0.543 nm, with the thin oxide on top."""
    c = new_coll("crystal")
    si = solid("CSi", (0.42, 0.55, 0.85), 0.3, cap=(0.60, 0.72, 0.98), coat=0.6)
    bond = solid("CBond", (0.82, 0.86, 0.95), 0.4, cap=(0.85, 0.88, 0.96))
    six = solid("COxSi", (0.95, 0.80, 0.35), 0.3, cap=(0.98, 0.86, 0.45), coat=0.6)
    ox = solid("COx", (0.92, 0.25, 0.22), 0.3, cap=(0.96, 0.35, 0.30), coat=0.6)
    a = 0.5431 / 9.54
    basis = np.array([(0, 0, 0), (0, .5, .5), (.5, 0, .5), (.5, .5, 0),
                      (.25, .25, .25), (.25, .75, .75), (.75, .25, .75), (.75, .75, .25)])
    n = int(math.ceil(1.1 / a)) + 1
    ii = np.arange(-n // 2 - 1, n // 2 + 2)
    cells = np.array(np.meshgrid(ii, ii, ii, indexing="ij")).reshape(3, -1).T
    pts = (cells[:, None, :] + basis[None]).reshape(-1, 3) * a
    zox = 0.30
    keep = np.all(np.abs(pts) < 0.53, 1) & (pts[:, 2] < zox)
    pts = pts[keep]
    sv, sf = ico_vf(2)
    r = 0.0105
    merged("SiAtoms", [(sv * r + p, sf) for p in pts], si, c)
    # bonds: each atom of the second sublattice bonds to its four tetrahedral neighbours
    dirs = np.array([(1, 1, 1), (1, -1, -1), (-1, 1, -1), (-1, -1, 1)]) * a / 4
    sub2 = pts[np.isclose(((pts / a) % 1.0 * 4).round() % 2, 1).all(1)]
    bonds = []
    for p in sub2:
        for d in dirs:
            q = p - d
            if np.all(np.abs(q) < 0.53) and q[2] < zox:
                bonds.append(cyl_vf(p, q, 0.0032, 6))
    merged("SiBonds", bonds, bond, c, smooth=False)
    # amorphous oxide on top: random Si and O, roughly 1 Si : 2 O, kept apart
    g = np.random.default_rng(14)
    m = int(0.2 * 1.06 * 1.06 * (9.54 ** 3) * 66 * 0.55)
    q = np.column_stack([g.uniform(-0.53, 0.53, m), g.uniform(-0.53, 0.53, m), g.uniform(zox + 0.005, 0.53, m)])
    o_items, s_items = [], []
    for k, p in enumerate(q):
        (s_items if k % 3 == 0 else o_items).append((sv * (0.0095 if k % 3 == 0 else 0.0078) + p, sf))
    merged("OxSi", s_items, six, c)
    merged("OxO", o_items, ox, c)
    return c


def build_atom():
    """One silicon atom (1 unit = 596 pm) in the crystal: a glowing core, four bond clouds toward its neighbours,
    the neighbours themselves, and its electrons."""
    c = new_coll("atom")
    g = np.random.default_rng(3)
    dirs = np.array([(1, 1, 1), (1, -1, -1), (-1, 1, -1), (-1, -1, 1)], float) / math.sqrt(3)
    R = rot_to(np.array([0.2, -0.3, 0.93]) / np.linalg.norm([0.2, -0.3, 0.93]))
    dirs = dirs @ R.T
    for k, (r, col_, s_) in enumerate(((0.20, (0.55, 0.70, 1.0), 0.7), (0.09, (0.70, 0.80, 1.0), 1.6),
                                       (0.035, (0.90, 0.92, 1.0), 3.0))):
        m = glow(f"AS{k}", col_, s_, edge=1.6)
        mesh(f"AShell{k}", uv_vf(64, 32)[0] * r, uv_vf(64, 32)[1], m, c)
    lobe = glow("Lobe", (0.45, 0.65, 1.0), 1.4, edge=1.4)
    nb = glow("Neighbour", (0.50, 0.62, 1.0), 0.9, edge=1.8)
    el = glow("AElectron", (1.0, 0.92, 0.55), 16.0, edge=0.5)
    v, f = uv_vf(48, 24)
    for k, d in enumerate(dirs):
        p = d * 0.39                                                       # neighbour at 235 pm
        mesh(f"Nb{k}", v * 0.20 + p, f, nb, c)
        Rl = rot_to(d)
        mesh(f"Lobe{k}", (v * np.array([0.075, 0.075, 0.15])) @ Rl.T + d * 0.20, f, lobe, c)
        for j, t in enumerate((0.16, 0.24)):                               # the shared electron pair
            off = np.cross(d, [0.3, 0.5, 0.8])
            off /= np.linalg.norm(off)
            ellipsoid(f"Ae{k}_{j}", d * t + off * (0.025 if j else -0.025), (0.012,) * 3, el, c, sph=SPH_S)
    for j in range(8):                                                     # second shell
        u = g.normal(0, 1, 3)
        u /= np.linalg.norm(u)
        ellipsoid(f"A2e{j}", u * 0.075, (0.008,) * 3, el, c, sph=SPH_S)
    nuc = glow("ANuc", (1.0, 0.95, 0.85), 30.0, edge=0.3)
    ellipsoid("ANucleus", (0, 0, 0), (0.004,) * 3, nuc, c, sph=SPH_S)
    return c


def build_inner():
    """The inner shells (1 unit = 74.5 pm): 2s/2p clouds (three dumbbells), the tight 1s cloud, 10 electrons."""
    c = new_coll("inner")
    v, f = uv_vf(64, 32)
    haze = glow("IHaze", (0.40, 0.55, 1.0), 0.35, edge=2.5)
    mesh("IHaze", v * 0.75, f, haze, c)
    s2 = glow("I2s", (0.55, 0.70, 1.0), 0.9, edge=1.8)
    mesh("I2s", v * 0.30, f, s2, c)
    cols = ((1.0, 0.55, 0.45), (0.50, 1.0, 0.65), (0.75, 0.55, 1.0))
    for k, ax in enumerate(np.eye(3)):
        m = glow(f"I2p{k}", cols[k], 1.3, edge=1.5)
        Rl = rot_to(ax)
        for sg in (-1, 1):
            mesh(f"I2p{k}{sg}", (v * np.array([0.11, 0.11, 0.17])) @ Rl.T + ax * 0.19 * sg, f, m, c)
    s1 = glow("I1s", (0.85, 0.92, 1.0), 3.5, edge=1.3)
    mesh("I1s", v * 0.055, f, s1, c)
    el = glow("IElectron", (1.0, 0.92, 0.55), 16.0, edge=0.5)
    g = np.random.default_rng(9)
    for k, ax in enumerate(np.eye(3)):
        for sg in (-1, 1):
            ellipsoid(f"Ie{k}{sg}", ax * 0.21 * sg + g.normal(0, 0.03, 3), (0.012,) * 3, el, c, sph=SPH_S)
    for j in range(2):
        u = g.normal(0, 1, 3)
        u /= np.linalg.norm(u)
        ellipsoid(f"I2e{j}", u * 0.24, (0.012,) * 3, el, c, sph=SPH_S)
        ellipsoid(f"I1e{j}", u * 0.035 * (1 if j else -1), (0.006,) * 3, el, c, sph=SPH_S)
    nuc = glow("INuc", (1.0, 0.95, 0.85), 30.0, edge=0.3)
    ellipsoid("INucleus", (0, 0, 0), (0.002,) * 3, nuc, c, sph=SPH_S)
    return c


def build_nucleus():
    c = new_coll("nucleus")
    pr = solid("Proton", (0.92, 0.22, 0.22), 0.25, cap=(0.85, 0.2, 0.2), coat=0.6)
    ne = solid("Neutron", (0.82, 0.86, 0.95), 0.25, cap=(0.78, 0.82, 0.92), coat=0.6)
    g = np.random.default_rng(28)
    pts = []
    r = 0.092
    while len(pts) < 28:
        p = g.normal(0, 0.15, 3)
        if all(np.linalg.norm(p - q) > 2 * r * 0.93 for q in pts):
            pts.append(p)
    kinds = ["p"] * 14 + ["n"] * 14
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


phone_mats()
PARTS = phone_parts()
BUILD = {"phone": lambda: build_chain("phone"), "inside": lambda: build_chain("inside"),
         "board": lambda: build_chain("board"), "chip": lambda: build_chain("chip"),
         "fet": build_fet, "gate": build_gate, "crystal": build_crystal, "atom": build_atom, "inner": build_inner,
         "nucleus": build_nucleus, "proton": build_proton, "quark": build_quark}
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
for _key in ("inside", "board", "chip", "fet", "gate", "crystal"):
    _li = L.KEYS.index(_key)
    _c0, _c1 = L.LEVELS[_li][1], L.LEVELS[_li + 1][1]
    for _c in range(_c0, _c1 + 1):
        _cen = np.array(P.CEN[(_li, _c)])
        _d = np.array(P.level_dims(_c, _li))
        _m = 0.02 * _d.max()
        STAGE[(_key, _c)] = cull_coll(CONTENT[_key], _cen - _d / 2 - _m, _cen + _d / 2 + _m, f"S_{_key}_{_c}")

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

    def cellrand(a, b, sc):
        """random 0..1 per grid cell of size 1/sc in (a, b)"""
        wn = nt.nodes.new("ShaderNodeTexWhiteNoise")
        wn.noise_dimensions = "3D"
        nt.links.new(g.comb(g.m("FLOOR", g.m("MULTIPLY", a, sc)), g.m("FLOOR", g.m("MULTIPLY", b, sc)),
                            g.attr("seed", out="Fac")), wn.inputs["Vector"])
        return wn.outputs["Value"]

    def floorplan(sc):
        """die-shot colours: big functional blocks, each with its own texture (logic speckle or memory grid)"""
        r1 = cellrand(x, y, sc)
        blk = g.ramp(r1, [(0.0, (0.04, 0.30, 0.38)), (0.22, (0.62, 0.22, 0.06)), (0.40, (0.36, 0.10, 0.48)),
                          (0.58, (0.10, 0.18, 0.55)), (0.76, (0.55, 0.45, 0.08)), (0.9, (0.16, 0.38, 0.14))])
        fine = g.noise(q, sc * 40.0, 1.0, 0.5)
        grid = g.band(g.lt(g.m("FRACT", g.m("MULTIPLY", x, sc * 30.0)), 0.75),
                      g.lt(g.m("FRACT", g.m("MULTIPLY", y, sc * 30.0)), 0.75))
        mem = g.gt(r1, 0.58)
        tex = g.mix(mem, g.m("ADD", 0.75, g.m("MULTIPLY", fine, 0.5)), g.m("ADD", 0.7, g.m("MULTIPLY", grid, 0.45)))
        bright = g.n("ShaderNodeMix")
        bright.data_type = "RGBA"
        bright.blend_type = "MULTIPLY"
        bright.inputs[0].default_value = 1.0
        nt.links.new(blk, bright.inputs[6])
        nt.links.new(g.comb(tex, tex, tex), bright.inputs[7])
        edge = g.m("MAXIMUM", g.lt(g.m("FRACT", g.m("MULTIPLY", x, sc)), 0.012),
                   g.lt(g.m("FRACT", g.m("MULTIPLY", y, sc)), 0.012))
        return g.mix(edge, bright.outputs[2], (0.70, 0.70, 0.74))

    def stack(top, t0, r, tint=None, pitch=1.1):
        """copper wiring layers below `top`: geometric thickness t0 * r^j, lines alternating x / y per layer,
        broken into segments, with vias between; low-k dielectric between the lines (tinted by the floorplan)"""
        d = g.m("SUBTRACT", top, z)
        arg = g.m("MAXIMUM", g.m("SUBTRACT", 1.0, g.m("MULTIPLY", d, (1 - r) / t0)), 1e-6)
        jf = g.m("DIVIDE", g.m("LOGARITHM", arg, math.e), math.log(r))
        j = g.m("FLOOR", jf)
        tj = g.m("MULTIPLY", t0, g.m("POWER", r, j))
        u = g.m("FRACT", jf)
        par = g.m("MODULO", j, 2.0)
        w = g.m("ADD", x, g.m("MULTIPLY", par, g.m("SUBTRACT", y, x)))
        o = g.m("ADD", y, g.m("MULTIPLY", par, g.m("SUBTRACT", x, y)))
        p = g.m("MULTIPLY", tj, pitch)
        lw = g.m("DIVIDE", w, p)
        line = g.lt(g.m("FRACT", g.m("ADD", lw, g.m("MULTIPLY", j, 0.37))), 0.5)
        seg = g.noise(g.comb(g.m("FLOOR", lw), g.m("DIVIDE", o, g.m("MULTIPLY", p, 6.0)), j), 1.0, 0.0, 0.5)
        line = g.band(line, g.gt(seg, 0.36))
        inline = g.lt(u, 0.62)
        via = g.band(g.gt(u, 0.62), g.lt(g.m("FRACT", g.m("ADD", lw, g.m("MULTIPLY", j, 0.37))), 0.5),
                     g.lt(g.m("FRACT", g.m("DIVIDE", o, p)), 0.5), g.gt(seg, 0.62))
        cu = g.m("MAXIMUM", g.band(line, inline), via)
        shade = g.m("ADD", 0.85, g.m("MULTIPLY", g.noise(q, 3.0 / t0, 2.0, 0.5), 0.3))
        copper = g.mix(g.m("SUBTRACT", 1.0, shade), (0.95, 0.60, 0.32), (0.70, 0.36, 0.18))
        diel = (0.16, 0.18, 0.30) if tint is None else g.mix(0.38, (0.16, 0.18, 0.30), tint)
        return g.mix(cu, diel, copper), None

    SIC = (0.16, 0.19, 0.30)
    if key in ("die", "core"):
        fp = floorplan(5.0 if key == "die" else 18.0)
        top = 0.5
        t0, depth = (0.0055, 0.03) if key == "die" else (0.022, 0.12)
        st, _ = stack(top, t0, 0.82, fp)
        active = g.band(g.lt(z, top - depth + 0.004), g.gt(z, top - depth - 0.004 * (4 if key == "core" else 1)))
        # bulk silicon: dark blue-grey and a little metallic (the real wafer looks like a dark mirror)
        bulk = g.mix(g.noise(q, 4.0, 3.0, 0.6), (0.07, 0.08, 0.12), (0.13, 0.14, 0.20))
        inst = g.gt(z, top - depth)
        colr = g.mix(inst, bulk, st)
        colr = g.mix(active, colr, fp)
        # the top face shows the die-shot look: floorplan colours through the top layers
        topf = g.gt(z, top - 0.002)
        colr = g.mix(g.m("MULTIPLY", topf, 0.7), colr, fp)
    elif key in ("stack", "wires"):
        st, _ = stack(0.5, 0.1, 0.8, None if key == "stack" else None, 1.1 if key == "stack" else 1.25)
        bulk = g.mix(g.noise(q, 6.0, 3.0, 0.6), SIC, (0.22, 0.25, 0.38))
        colr = g.mix(g.gt(z, -0.02), bulk, st)
        act = g.band(g.lt(z, 0.0), g.gt(z, -0.02))
        colr = g.mix(act, colr, (0.62, 0.30, 0.70))
    elif key == "transistors":
        fy = g.lt(g.m("ABSOLUTE", g.m("SUBTRACT", g.m("FRACT", g.m("DIVIDE", y, 0.045)), 0.5)), 0.11)
        gx = g.lt(g.m("ABSOLUTE", g.m("SUBTRACT", g.m("FRACT", g.m("DIVIDE", x, 0.08)), 0.5)), 0.16)
        spx = g.band(g.lt(g.m("ABSOLUTE", g.m("SUBTRACT", g.m("FRACT", g.m("DIVIDE", x, 0.08)), 0.5)), 0.24),
                     g.m("SUBTRACT", 1.0, gx))
        ctx = g.lt(g.m("ABSOLUTE", g.m("SUBTRACT", g.m("FRACT", g.m("DIVIDE", g.m("ADD", x, 0.04), 0.08)), 0.5)),
                   0.12)
        finy = g.lt(g.m("ABSOLUTE", g.m("SUBTRACT", g.m("FRACT", g.m("DIVIDE", y, 0.045)), 0.5)), 0.16)
        si = g.mix(g.noise(q, 30.0, 2.0, 0.5), (0.20, 0.26, 0.45), (0.25, 0.31, 0.52))
        sti = (0.86, 0.90, 0.96)
        gate = (0.52, 0.38, 0.82)
        hk = (0.85, 0.45, 0.95)
        epi = (0.96, 0.66, 0.28)
        spc = (0.97, 0.97, 0.99)
        ctc = (0.78, 0.80, 0.85)
        st, _ = stack(0.5, 0.12, 0.72, None, 1.0)
        # z bands: substrate < -0.1 < STI/fins < 0.0 < devices < 0.10 < caps/contacts < 0.13 < wiring
        sub = g.lt(z, -0.1)
        band1 = g.band(g.gt(z, -0.1), g.lt(z, 0.0))
        band2 = g.band(g.gt(z, 0.0), g.lt(z, 0.10))
        band3 = g.band(g.gt(z, 0.10), g.lt(z, 0.13))
        c1 = g.mix(fy, sti, si)
        finhk = g.band(finy, g.m("SUBTRACT", 1.0, fy))
        c2 = g.mix(gx, g.mix(spx, g.mix(g.m("MULTIPLY", finy, 1.0), (0.18, 0.20, 0.32), epi), spc),
                   g.mix(fy, g.mix(finhk, gate, hk), si))
        c2 = g.mix(g.band(ctx, g.gt(z, 0.06)), c2, ctc)
        c3 = g.mix(gx, g.mix(ctx, (0.18, 0.20, 0.32), ctc), spc)
        colr = g.mix(sub, g.mix(band1, g.mix(band2, g.mix(band3, st, c3), c2), c1), si)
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


FIELD_KEYS = ["die", "core", "stack", "wires", "transistors", "empty"]
FMAT = {k: field_mat(k) for k in FIELD_KEYS}


def unit_cube_vf():
    v = np.array([(x, y, z) for x in (-0.5, 0.5) for y in (-0.5, 0.5) for z in (-0.5, 0.5)], float)
    f = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]
    return v, f


_cv, _cf = unit_cube_vf()
BLOCK = {}
for part in ("kept", "gone"):
    o = mesh("Block_" + part, _cv, _cf, FMAT["die"], col, smooth=False)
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


LIGHTS = [light("Key", (-2.8, -2.6, 4.6), (0, 0, 0.4), 850.0, 2.5, (1.0, 0.97, 0.93)),
          light("Fill", (4.0, -2.0, 2.5), (0, 0, 0.4), 140.0, 4.0, (0.92, 0.95, 1.0)),
          light("Rim", (1.5, 5.0, 3.5), (0, 0, 0.4), 320.0, 3.0, (1.0, 1.0, 1.0))]

# Shadow proxies. Levels whose content fills the box (circuit board, chip package, transistor, crystal) hold
# thousands of parts; most lie outside the box and are clipped away by transparency, and every shadow ray has to
# pass through all of them (5 min a frame, or a black blot when the bounce limit runs out). So those parts cast no
# shadows; a plain box does instead, but only onto the floor: each light gets a twin that lights the floor alone
# and is blocked only by the proxies and the knife, while the original lights everything except the floor.
PROXY_KEYS = ("inside", "board", "chip", "fet", "gate", "crystal")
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
world = bpy.data.worlds.new("W")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.92, 0.92, 0.96, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.30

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


ALL_DYN = list(INST.values()) + list(SHADOW.values()) + list(BLOCK.values()) + list(GLASS.values()) + list(EDGES.values()) + KNIFE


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
