"""Blender scene for "Why do golf balls have dimples?" (Cycles, posed per frame).

Sets (only the active one is rendered), 1 unit = 1 ft:
  course  a sunny golf course: the slow-motion strike off the tee (frame 0 / loop) and the tracer view of two flights
  lab     a dark wind-tunnel studio: a giant smooth and a giant dimpled ball in a 2D slice of glowing streamlines,
          a swirling low-pressure wake, a drag arrow, and a macro of the thin churning layer over the dimples

Usage: python3 scene.py <out_dir> [--frames a,b,c | --range a b] [--res 1080x1920] [--quality 1.0]
"""
import bpy  # noqa: I001  (bpy must be imported before bmesh)
import bmesh
import math
import os
import sys

import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import timeline as T  # noqa: E402

args = sys.argv[1:]
OUT = args[0]
FRAMES = list(range(T.NFRAMES))
if "--frames" in args:
    FRAMES = [int(v) for v in args[args.index("--frames") + 1].split(",")]
if "--range" in args:
    i = args.index("--range")
    FRAMES = list(range(int(args[i + 1]), min(T.NFRAMES, int(args[i + 2]) + 1)))
RES = tuple(int(v) for v in args[args.index("--res") + 1].split("x")) if "--res" in args else (1080, 1920)
QUALITY = float(args[args.index("--quality") + 1]) if "--quality" in args else 1.0
os.makedirs(OUT, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = T.FPS
col = scene.collection
V = Vector
SETS = {k: [] for k in ("course", "lab")}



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


def principled(name, base, rough=0.5, coat=0.0, bump=0.0, bump_scale=12.0):
    m, nt, out = new_mat(name)
    p = node(nt, "ShaderNodeBsdfPrincipled", Roughness=rough)
    p.inputs["Base Color"].default_value = (*base, 1)
    p.inputs["Coat Weight"].default_value = coat
    p.inputs["Coat Roughness"].default_value = 0.1
    p.inputs["Specular IOR Level"].default_value = 0.3
    if bump:
        tc = node(nt, "ShaderNodeTexCoord")
        nz = node(nt, "ShaderNodeTexNoise", Scale=bump_scale, Detail=3.0)
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        bp = node(nt, "ShaderNodeBump", Strength=bump, Distance=0.05)
        nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], p.inputs["Normal"])
    nt.links.new(p.outputs[0], out.inputs[0])
    return m, p


def emit_mat(name, color, strength):
    m, nt, out = new_mat(name)
    em = node(nt, "ShaderNodeEmission", Color=(*color, 1), Strength=strength)
    nt.links.new(em.outputs[0], out.inputs[0])
    return m, em.inputs["Strength"]


NOISE_W = []                                   # animated 4D-noise 'time' sockets (turbulent glow)


def glow_mat(name, color, strength, alpha=1.0, edge=6.0, turb=0.0):
    """Emission that fades towards the silhouette (a soft glow, not a hard disc). Returns (mat, alpha, strength)."""
    m, nt, out = new_mat(name)
    em = node(nt, "ShaderNodeEmission", Color=(*color, 1), Strength=strength)
    if turb:
        tc = node(nt, "ShaderNodeTexCoord")
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.noise_dimensions = "4D"
        nz.inputs["Scale"].default_value = 2.2
        nz.inputs["Detail"].default_value = 4.0
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        NOISE_W.append(nz.inputs["W"])
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 0.3, 0.7
        mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = 1 - turb, 1 + turb
        nt.links.new(nz.outputs["Fac"], mr.inputs["Value"])
        st = nt.nodes.new("ShaderNodeValue")
        st.outputs[0].default_value = strength
        mul_s = nt.nodes.new("ShaderNodeMath")
        mul_s.operation = "MULTIPLY"
        nt.links.new(st.outputs[0], mul_s.inputs[0])
        nt.links.new(mr.outputs[0], mul_s.inputs[1])
        nt.links.new(mul_s.outputs[0], em.inputs["Strength"])
        em_strength = st.outputs[0]
    else:
        em_strength = em.inputs["Strength"]
    tr = node(nt, "ShaderNodeBsdfTransparent")
    lw = node(nt, "ShaderNodeLayerWeight", Blend=0.5)
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    nt.links.new(lw.outputs["Facing"], inv.inputs[1])
    pw = nt.nodes.new("ShaderNodeMath")
    pw.operation = "POWER"
    pw.inputs[1].default_value = edge
    nt.links.new(inv.outputs[0], pw.inputs[0])
    a = nt.nodes.new("ShaderNodeValue")
    a.outputs[0].default_value = alpha
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    nt.links.new(a.outputs[0], mul.inputs[0])
    nt.links.new(pw.outputs[0], mul.inputs[1])
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(mul.outputs[0], mix.inputs[0])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])
    return m, a.outputs[0], em_strength


def obj_from(name, verts, faces, mat, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata(np.asarray(verts).tolist(), [], faces)
    if smooth:
        me.shade_smooth()
    o = bpy.data.objects.new(name, me)
    o.data.materials.append(mat)
    col.objects.link(o)
    return o


def puts(o, s):
    SETS[s].append(o)
    return o


def ico_vf(sub):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1.0)
    bm.verts.index_update()
    vv = np.array([x.co[:] for x in bm.verts])
    ff = [[x.index for x in f.verts] for f in bm.faces]
    bm.free()
    return vv, ff


def uv_vf(u, v):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=u, v_segments=v, radius=1.0)
    bm.verts.index_update()
    vv = np.array([x.co[:] for x in bm.verts])
    ff = [[x.index for x in f.verts] for f in bm.faces]
    bm.free()
    return vv, ff


class Dyn:
    """A mesh object whose vertex positions are rewritten every frame."""
    def __init__(self, name, verts, faces, mat, sets=("city",), smooth=True):
        self.o = obj_from(name, verts, faces, mat, smooth)
        self.n = len(verts)
        for s in sets:
            SETS[s].append(self.o)

    def set(self, verts):
        v = np.asarray(verts, np.float32).reshape(-1)
        self.o.data.vertices.foreach_set("co", v)
        self.o.data.update()


def rand_dirs(n, g):
    d = g.normal(0, 1, (n, 3))
    return d / np.linalg.norm(d, axis=1, keepdims=True)


def rodrigues(ax, ang):
    ax = np.asarray(ax, float)
    ang = np.asarray(ang, float)
    K = np.zeros((len(ax), 3, 3))
    K[:, 0, 1], K[:, 0, 2], K[:, 1, 2] = -ax[:, 2], ax[:, 1], -ax[:, 0]
    K[:, 1, 0], K[:, 2, 0], K[:, 2, 1] = ax[:, 2], -ax[:, 1], ax[:, 0]
    s, c = np.sin(ang)[:, None, None], np.cos(ang)[:, None, None]
    return np.eye(3)[None] + s * K + (1 - c) * (K @ K)


def rotz(p, ang, centre=(0, 0, 0)):
    c, s = math.cos(ang), math.sin(ang)
    q = np.asarray(p, float) - centre
    return np.stack([c * q[..., 0] - s * q[..., 1], s * q[..., 0] + c * q[..., 1], q[..., 2]], -1) + centre


TET = np.array([(1, 1, 1), (1, -1, -1), (-1, 1, -1), (-1, -1, 1)], float) / math.sqrt(3)
TETF = [[0, 1, 2], [0, 3, 1], [0, 2, 3], [1, 3, 2]]


class Burst:
    """Pieces flying out of the burst: p(a) = p0 + v0 (1 - e^-ka)/k - g a^2/2."""
    def __init__(self, name, n, sets, seed, mat, size=(0.02, 0.06), shape="tet", stretch=1.0):
        g = np.random.default_rng(seed)
        self.g, self.n = g, n
        if shape == "tet":
            L = np.repeat(TET[None] * 1.0, n, 0) * g.uniform(*size, (n, 1, 1))
            L[:, :, 2] *= stretch
            f = [[k * 4 + a for a in tri] for k in range(n) for tri in TETF]
        elif shape == "drop":
            sv, sf = ico_vf(1)
            L = np.repeat(sv[None], n, 0) * g.uniform(*size, (n, 1, 1)) * np.array([1.0, 1.0, 1.25])
            f = [[k * len(sv) + a for a in tri] for k in range(n) for tri in sf]
        else:                                                   # flat irregular flakes
            L = np.zeros((n, 4, 3))
            for k in range(n):
                s = g.uniform(*size)
                a = np.sort(g.uniform(0, 2 * math.pi, 4))
                rr = s * g.uniform(0.5, 1.0, 4)
                L[k, :, 0], L[k, :, 1] = rr * np.cos(a), rr * np.sin(a)
                L[k, :, 2] = g.uniform(-0.15, 0.15, 4) * s
            f = [[k * 4 + 0, k * 4 + 1, k * 4 + 2], [k * 4 + 0, k * 4 + 2, k * 4 + 3]]
            f = [[k * 4 + 0, k * 4 + 1, k * 4 + 2] for k in range(n)] + [[k * 4 + 0, k * 4 + 2, k * 4 + 3]
                                                                          for k in range(n)]
        self.L = L
        self.dyn = Dyn(name, np.zeros((n * L.shape[1], 3)), f, mat, sets=sets, smooth=(shape == "drop"))
        self.ax = rand_dirs(n, g)
        self.w = g.uniform(3.0, 12.0, n) * g.choice([-1, 1], n)
        self.ph = g.uniform(0, 6.28, n)
        self.R0 = rodrigues(rand_dirs(n, g), g.uniform(0, 6.28, n))

    def emit(self, p0, v0, t0, k, grav):
        self.p0, self.v0, self.t0 = np.asarray(p0, float), np.asarray(v0, float), np.asarray(t0, float)
        self.k = np.asarray(k, float) * np.ones(self.n)
        self.grav = grav

    def positions(self, te):
        a = np.maximum(0.0, te - self.t0)
        k = self.k
        p = self.p0 + self.v0 * ((1 - np.exp(-k * a)) / k)[:, None]
        p[:, 2] -= 0.5 * self.grav * a * a
        return p

    def pose(self, te, life=None):
        a = np.maximum(0.0, te - self.t0)
        on = (te >= self.t0).astype(float)
        if life is not None:
            on = on * np.clip((life - a) / 0.15, 0, 1)
        p = self.positions(te)
        R = rodrigues(self.ax, self.w * a + self.ph) @ self.R0
        sc = on * np.minimum(1.0, 0.3 + a * 20.0)
        v = np.einsum("kij,kvj->kvi", R, self.L * sc[:, None, None]) + p[:, None, :]
        self.dyn.set(v)


def tube_verts(pts, r, seg=8):
    pts = np.asarray(pts, float)
    d = np.gradient(pts, axis=0)
    d /= np.linalg.norm(d, axis=1, keepdims=True) + 1e-9
    ref = np.array([0.0, 1.0, 0.0])
    a = np.cross(d, ref)
    bad = np.linalg.norm(a, axis=1) < 1e-3
    a[bad] = np.cross(d[bad], [1.0, 0.0, 0.0])
    a /= np.linalg.norm(a, axis=1, keepdims=True) + 1e-9
    b = np.cross(d, a)
    ang = np.linspace(0, 2 * np.pi, seg, endpoint=False)
    rr = np.broadcast_to(np.asarray(r, float), (len(pts),))
    ring = np.cos(ang)[None, :, None] * a[:, None, :] + np.sin(ang)[None, :, None] * b[:, None, :]
    v = (pts[:, None, :] + rr[:, None, None] * ring).reshape(-1, 3)
    caps = np.array([pts[0] - d[0] * rr[0] * 0.8, pts[-1] + d[-1] * rr[-1] * 0.8])
    return np.concatenate([v, caps])


def tube_faces(n, seg=8):
    f = []
    for i in range(n - 1):
        for k in range(seg):
            f.append([i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k])
    c0, c1 = n * seg, n * seg + 1
    for k in range(seg):
        f.append([(k + 1) % seg, k, c0])
        f.append([(n - 1) * seg + k, (n - 1) * seg + (k + 1) % seg, c1])
    return f


class Line:
    """A glowing tube along a polyline that can be redrawn every frame (fixed point count)."""
    def __init__(self, name, n, mat, sets, seg=8):
        self.npt, self.seg = n, seg
        self.dyn = Dyn(name, np.zeros((n * seg + 2, 3)), tube_faces(n, seg), mat, sets=sets, smooth=True)

    def set(self, pts, r):
        self.dyn.set(tube_verts(pts, r, self.seg))
        self.dyn.o.hide_render = False

    def hide(self):
        self.dyn.o.hide_render = True


def resample(pts, n, upto=1.0):
    """n points along a polyline, from its start to fraction 'upto' of its length."""
    pts = np.asarray(pts, float)
    cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    s = np.linspace(0, cum[-1] * max(upto, 1e-4), n)
    return np.stack([np.interp(s, cum, pts[:, k]) for k in range(3)], -1)


def box_vf(lo, hi):
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1),
         (x0, y1, z1)]
    f = [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]
    return np.array(v, float), f


def box(name, lo, hi, mat, s):
    v, f = box_vf(lo, hi)
    return puts(obj_from(name, v, f, mat, smooth=False), s)


def light(name, kind, loc, target, energy, size, color, sets):
    ld = bpy.data.lights.new(name, kind)
    ld.energy, ld.color = energy, color
    if kind == "AREA":
        ld.size, ld.shape = size, "DISK"
    else:
        ld.shadow_soft_size = size
    o = bpy.data.objects.new(name, ld)
    o.location = loc
    if target is not None:
        o.rotation_euler = (V(loc) - V(target)).to_track_quat("Z", "Y").to_euler()
    col.objects.link(o)
    for s in sets:
        SETS[s].append(o)
    return o


def no_glossy(o):
    o.visible_glossy = False
    return o


def no_shadow(o):
    o.visible_shadow = False
    return o

