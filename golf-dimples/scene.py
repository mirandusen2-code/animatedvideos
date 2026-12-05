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



# ================================================================= world (sky gradient outside, dark studio in the lab)
world = bpy.data.worlds.new("World")
scene.world = world
world.use_nodes = True
wnt = world.node_tree
_wbg = wnt.nodes["Background"]
_wtc = wnt.nodes.new("ShaderNodeTexCoord")
_wsep = wnt.nodes.new("ShaderNodeSeparateXYZ")
wnt.links.new(_wtc.outputs["Generated"], _wsep.inputs[0])
_wmr = wnt.nodes.new("ShaderNodeMapRange")
_wmr.inputs["From Min"].default_value, _wmr.inputs["From Max"].default_value = -0.02, 0.55
wnt.links.new(_wsep.outputs["Z"], _wmr.inputs["Value"])
_wramp = wnt.nodes.new("ShaderNodeValToRGB")
_cr = _wramp.color_ramp
_cr.elements[0].position, _cr.elements[0].color = 0.0, (0.80, 0.86, 0.92, 1)
_cr.elements[1].position, _cr.elements[1].color = 1.0, (0.16, 0.38, 0.86, 1)
wnt.links.new(_wmr.outputs["Result"], _wramp.inputs[0])
_wmix = wnt.nodes.new("ShaderNodeMix")
_wmix.data_type = "RGBA"
wnt.links.new(_wramp.outputs[0], _wmix.inputs[7])
wnt.links.new(_wmix.outputs[2], _wbg.inputs["Color"])
WSKY = _wmix.inputs[0]
WCOL = _wmix.inputs[6]
WSTR = _wbg.inputs["Strength"]
WORLD = {"course": ((0.5, 0.6, 0.8), 0.8, 1.0), "lab": ((0.010, 0.018, 0.034), 1.0, 0.0)}

LO = np.array(T.LAB_O, float)
AMBER = (1.0, 0.62, 0.15)
CYAN = (0.35, 0.80, 1.0)
RED = (1.0, 0.20, 0.08)


# ================================================================= materials
def tex_noise(nt, scale, detail=3.0, coord="Object"):
    tc = node(nt, "ShaderNodeTexCoord")
    nz = node(nt, "ShaderNodeTexNoise", Scale=scale, Detail=detail)
    nt.links.new(tc.outputs[coord], nz.inputs["Vector"])
    return nz


ball_m, _p = principled("Ball", (0.92, 0.92, 0.90), rough=0.38, coat=0.8)
_p.inputs["Subsurface Weight"].default_value = 0.05
crown_m, _p = principled("Crown", (0.015, 0.016, 0.02), rough=0.25, coat=1.0)
sole_m, _p = principled("Sole", (0.55, 0.56, 0.6), rough=0.3)
_p.inputs["Metallic"].default_value = 1.0
shaft_m, _p = principled("Shaft", (0.75, 0.76, 0.78), rough=0.18)
_p.inputs["Metallic"].default_value = 1.0
tee_m, _ = principled("Tee", (0.95, 0.93, 0.88), rough=0.5)


def face_mat():
    m, nt, out = new_mat("Face")
    p = node(nt, "ShaderNodeBsdfPrincipled", Roughness=0.32, Metallic=1.0)
    p.inputs["Base Color"].default_value = (0.70, 0.71, 0.74, 1)
    tc = node(nt, "ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    wv = nt.nodes.new("ShaderNodeTexWave")
    wv.wave_type = "BANDS"
    wv.bands_direction = "Z"
    wv.inputs["Scale"].default_value = 3.0
    wv.inputs["Distortion"].default_value = 0.0
    wv.wave_profile = "SAW"
    nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
    bp = node(nt, "ShaderNodeBump", Strength=0.35, Distance=0.002)
    nt.links.new(wv.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], p.inputs["Normal"])
    nt.links.new(p.outputs[0], out.inputs[0])
    return m


face_m = face_mat()


def turf_mat(name, c0, c1, scale, stripes=0.0):
    m, nt, out = new_mat(name)
    p = node(nt, "ShaderNodeBsdfPrincipled", Roughness=0.85)
    nz = tex_noise(nt, scale, 6.0)
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (*c0, 1)
    ramp.color_ramp.elements[1].color = (*c1, 1)
    nt.links.new(nz.outputs["Fac"], ramp.inputs[0])
    col_out = ramp.outputs[0]
    if stripes:
        tc = node(nt, "ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(tc.outputs["Object"], sep.inputs[0])
        sn = nt.nodes.new("ShaderNodeMath")
        sn.operation = "SINE"
        mul = nt.nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        mul.inputs[1].default_value = 2 * math.pi / stripes
        nt.links.new(sep.outputs["X"], mul.inputs[0])
        nt.links.new(mul.outputs[0], sn.inputs[0])
        gt = nt.nodes.new("ShaderNodeMath")
        gt.operation = "GREATER_THAN"
        gt.inputs[1].default_value = 0.0
        nt.links.new(sn.outputs[0], gt.inputs[0])
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.inputs[0].default_value = 0.0
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = 0.0, 0.22
        nt.links.new(gt.outputs[0], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], mix.inputs[0])
        nt.links.new(col_out, mix.inputs[6])
        mix.inputs[7].default_value = (min(1, c1[0] * 1.5), min(1, c1[1] * 1.35), min(1, c1[2] * 1.3), 1)
        col_out = mix.outputs[2]
    nt.links.new(col_out, p.inputs["Base Color"])
    bp = node(nt, "ShaderNodeBump", Strength=0.4, Distance=0.02)
    nz2 = tex_noise(nt, scale * 8, 2.0)
    nt.links.new(nz2.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], p.inputs["Normal"])
    nt.links.new(p.outputs[0], out.inputs[0])
    return m


turf_m = turf_mat("Turf", (0.06, 0.16, 0.03), (0.16, 0.34, 0.07), 40.0)
fairway_m = turf_mat("Fairway", (0.08, 0.22, 0.04), (0.17, 0.38, 0.08), 0.05, stripes=60.0)
rough_m = turf_mat("Rough", (0.04, 0.12, 0.025), (0.10, 0.22, 0.05), 0.03)
hill_m = turf_mat("Hills", (0.12, 0.20, 0.12), (0.22, 0.30, 0.20), 0.004)
blade_m, _p = principled("Blade", (0.12, 0.32, 0.05), rough=0.55)
_p.inputs["Subsurface Weight"].default_value = 0.0
clip_m, _ = principled("Clipping", (0.20, 0.45, 0.08), rough=0.5)
leaf_m = turf_mat("Leaves", (0.03, 0.10, 0.03), (0.10, 0.24, 0.06), 0.4)
trunk_m, _ = principled("Trunk", (0.18, 0.12, 0.08), rough=0.9)


def water_mat():
    m, nt, out = new_mat("Dew")
    p = node(nt, "ShaderNodeBsdfPrincipled", Roughness=0.02, IOR=1.33)
    p.inputs["Transmission Weight"].default_value = 1.0
    p.inputs["Base Color"].default_value = (0.95, 0.98, 1.0, 1)
    nt.links.new(p.outputs[0], out.inputs[0])
    return m


dew_m = water_mat()
tracer_d_m, TRD_A, TRD_S = glow_mat("TracerD", AMBER, 9.0, alpha=1.0, edge=1.0)
tracer_s_m, TRS_A, TRS_S = glow_mat("TracerS", CYAN, 9.0, alpha=1.0, edge=1.0)
balld_glow_m, _, _ = glow_mat("BallGlowD", (1.0, 0.85, 0.6), 14.0, alpha=1.0, edge=1.5)
balls_glow_m, _, _ = glow_mat("BallGlowS", (0.7, 0.9, 1.0), 14.0, alpha=1.0, edge=1.5)
landd_m, LANDD_A, _ = glow_mat("LandD", AMBER, 6.0, alpha=0.0, edge=1.0)
lands_m, LANDS_A, _ = glow_mat("LandS", CYAN, 6.0, alpha=0.0, edge=1.0)

# lab
lball_m, _p = principled("LabBall", (0.88, 0.88, 0.86), rough=0.35, coat=0.6)
stream_m, STREAM_A, STREAM_S = glow_mat("Stream", (0.85, 0.93, 1.0), 2.2, alpha=0.0, edge=1.0)
dash_m, DASH_A, _ = glow_mat("Dash", (1.0, 1.0, 1.0), 9.0, alpha=0.0, edge=1.0)
swirl_m, SWIRL_A, _ = glow_mat("Swirl", (1.0, 0.33, 0.12), 7.0, alpha=0.0, edge=1.0)
bl_m, BL_A, _ = glow_mat("Boundary", AMBER, 8.0, alpha=0.0, edge=1.0)
arrow_m, ARROW_A, _ = glow_mat("Arrow", (1.0, 0.16, 0.10), 7.0, alpha=0.0, edge=0.6)
stream2_m, STREAM2_A, _ = glow_mat("Stream2", (0.85, 0.93, 1.0), 2.2, alpha=0.0, edge=1.0)
dash2_m, DASH2_A, _ = glow_mat("Dash2", (1.0, 1.0, 1.0), 9.0, alpha=0.0, edge=1.0)
swirl2_m, SWIRL2_A, _ = glow_mat("Swirl2", (1.0, 0.33, 0.12), 7.0, alpha=0.0, edge=1.0)
arrow2_m, ARROW2_A, _ = glow_mat("Arrow2", (1.0, 0.16, 0.10), 7.0, alpha=0.0, edge=0.6)


def wake_mat(name):
    """Red low-pressure glow, strongest just behind the ball and fading downstream (object x)."""
    m, nt, out = new_mat(name)
    em = node(nt, "ShaderNodeEmission", Color=(1.0, 0.10, 0.04, 1), Strength=3.0)
    tr = node(nt, "ShaderNodeBsdfTransparent")
    tc = node(nt, "ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 0.3, 6.5
    mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = 0.85, 0.0
    nt.links.new(sep.outputs["X"], mr.inputs["Value"])
    a = nt.nodes.new("ShaderNodeValue")
    a.outputs[0].default_value = 0.0
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    nt.links.new(mr.outputs["Result"], mul.inputs[0])
    nt.links.new(a.outputs[0], mul.inputs[1])
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(mul.outputs[0], mix.inputs[0])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])
    return m, a.outputs[0]


wake_m, WAKE_A = wake_mat("Wake")
wake2_m, WAKE2_A = wake_mat("Wake2")


def lab_wall_mat():
    m, nt, out = new_mat("LabWall")
    p = node(nt, "ShaderNodeBsdfPrincipled", Roughness=0.9)
    p.inputs["Base Color"].default_value = (0.012, 0.022, 0.045, 1)
    tc = node(nt, "ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    lines = []
    for ax in ("X", "Z"):
        mod = nt.nodes.new("ShaderNodeMath")
        mod.operation = "PINGPONG"
        mod.inputs[1].default_value = 0.5
        nt.links.new(sep.outputs[ax], mod.inputs[0])
        lt = nt.nodes.new("ShaderNodeMath")
        lt.operation = "LESS_THAN"
        lt.inputs[1].default_value = 0.025
        nt.links.new(mod.outputs[0], lt.inputs[0])
        lines.append(lt)
    mx = nt.nodes.new("ShaderNodeMath")
    mx.operation = "MAXIMUM"
    nt.links.new(lines[0].outputs[0], mx.inputs[0])
    nt.links.new(lines[1].outputs[0], mx.inputs[1])
    em = node(nt, "ShaderNodeEmission", Color=(0.10, 0.25, 0.45, 1), Strength=0.35)
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(mx.outputs[0], mix.inputs[0])
    nt.links.new(p.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])
    return m


lab_wall_m = lab_wall_mat()


# ================================================================= the dimpled ball mesh
def dimpled_sphere(sub, depth):
    v, f = ico_vf(sub)
    cen, _ = ico_vf(3)                                       # 642 dimple centres, ~0.155 rad apart
    rd = 0.068                                               # dimple angular radius (rad)
    cosd = np.empty(len(v))
    for a in range(0, len(v), 20000):
        cosd[a:a + 20000] = (v[a:a + 20000] @ cen.T).max(1)
    ang = np.arccos(np.clip(cosd, -1, 1))
    x = np.clip(ang / rd, 0, 1)
    dent = depth * (1 - x * x) ** 1.5 * (x < 1)
    return v * (1 - dent)[:, None], f


DIMV, DIMF = dimpled_sphere(6, 0.022)
DIMV_L, DIMF_L = dimpled_sphere(7, 0.03)
SMV, SMF = ico_vf(5)

# ================================================================= course: the tee, the club, the turf
BALL = obj_from("Ball", DIMV * T.RB, DIMF, ball_m)
BALL.rotation_euler = (0.4, 0.2, 0.0)
puts(BALL, "course")
_tp = [(0.0, -0.11), (0.012, -0.11), (0.006, -0.105), (0.008, 0.06), (0.012, 0.075), (0.03, 0.093),
       (0.031, 0.100), (0.0, 0.098)]
_n = 32
_tv, _tf = [], []
for k, (r_, z_) in enumerate(_tp):
    for j in range(_n):
        a = 2 * math.pi * j / _n
        _tv.append((r_ * math.cos(a), r_ * math.sin(a), z_))
for k in range(len(_tp) - 1):
    for j in range(_n):
        _tf.append([k * _n + j, k * _n + (j + 1) % _n, (k + 1) * _n + (j + 1) % _n, (k + 1) * _n + j])
TEE = puts(obj_from("Tee", np.array(_tv), _tf, tee_m), "course")
TEE.rotation_mode = "XYZ"


def club_head():
    v, f = uv_vf(64, 32)
    p = np.sign(v) * np.abs(v) ** 0.8
    p *= np.array([0.19, 0.205, 0.10])
    p[:, 0] -= 0.19
    front = p[:, 0] > -0.03
    p[front, 0] = -0.03 + (p[front, 0] + 0.03) * 0.12
    p[:, 2] += 0.012 * (p[:, 0] / 0.38) * (p[:, 2] > 0)   # crown slopes a little
    return p, f


_hv, _hf = club_head()
HEAD = puts(obj_from("Head", _hv, _hf, crown_m), "course")
_fv, _ff = [], []
_nu, _nv = 24, 12
for i in range(_nu + 1):
    for j in range(_nv + 1):
        y_ = -0.15 + 0.30 * i / _nu
        z_ = -0.07 + 0.14 * j / _nv
        sh = (abs(y_) / 0.15) ** 4 + (abs(z_) / 0.07) ** 4
        s = 1.0 if sh <= 1 else sh ** -0.25
        _fv.append((0.0045 - 0.004 * (y_ * y_ / 0.0225), y_ * s, z_ * s))
for i in range(_nu):
    for j in range(_nv):
        a = i * (_nv + 1) + j
        _ff.append([a, a + _nv + 1, a + _nv + 2, a + 1])
FACE = puts(obj_from("Face", np.array(_fv), _ff, face_m), "course")
SHAFT_DIR = np.array([-0.10, 0.50, 0.86])
SHAFT_DIR /= np.linalg.norm(SHAFT_DIR)
_sp = np.array([np.array([-0.07, 0.17, 0.05]) + SHAFT_DIR * s for s in np.linspace(0, 3.8, 40)])
_sv = tube_verts(_sp, np.linspace(0.016, 0.026, 40), 16)
SHAFT = puts(obj_from("Shaft", _sv, tube_faces(40, 16), shaft_m), "course")
_hosel = tube_verts(_sp[:4] - SHAFT_DIR * 0.04, np.full(4, 0.028), 16)
HOSEL = puts(obj_from("Hosel", _hosel, tube_faces(4, 16), crown_m), "course")
CLUB = [HEAD, FACE, SHAFT, HOSEL]
HEAD_Z = T.BALL_Z - 0.03

# turf around the tee: a noisy ground plus grass blades (the strike camera sits 0.26 ft above it)
_gn = 160
_gx = np.linspace(-6, 6, _gn + 1)
_GX, _GY = np.meshgrid(_gx, _gx, indexing="ij")
_gz = 0.004 * np.sin(_GX * 7.1) * np.cos(_GY * 5.3)
_gv = np.stack([_GX.ravel(), _GY.ravel(), _gz.ravel()], -1)
_gf = [[i * (_gn + 1) + j, (i + 1) * (_gn + 1) + j, (i + 1) * (_gn + 1) + j + 1, i * (_gn + 1) + j + 1]
       for i in range(_gn) for j in range(_gn)]
puts(obj_from("Turf", _gv, _gf, turf_m), "course")
_rg = np.random.default_rng(3)
NBL = 60000
_bx = _rg.uniform(-2.0, 3.2, NBL)
_by = _rg.uniform(-1.6, 1.6, NBL)
_keep = (np.hypot(_bx, _by) > 0.02)
_bx, _by = _bx[_keep], _by[_keep]
nb = len(_bx)
_bh = _rg.uniform(0.025, 0.06, nb)
_ba = _rg.uniform(0, math.pi, nb)
_bw = _rg.uniform(0.0035, 0.006, nb)
_lean = _rg.normal(0, 0.25, (nb, 2))
_bv = np.zeros((nb * 3, 3))
_bv[0::3] = np.stack([_bx - _bw * np.cos(_ba), _by - _bw * np.sin(_ba), np.zeros(nb)], -1)
_bv[1::3] = np.stack([_bx + _bw * np.cos(_ba), _by + _bw * np.sin(_ba), np.zeros(nb)], -1)
_bv[2::3] = np.stack([_bx + _lean[:, 0] * _bh, _by + _lean[:, 1] * _bh, _bh], -1)
puts(obj_from("Blades", _bv, [[3 * k, 3 * k + 1, 3 * k + 2] for k in range(nb)], blade_m, smooth=False), "course")

# fairway, rough, trees and hills for the wide shots (and the background of the strike)
puts(obj_from("Fairway", np.array([(-60, -70, -0.01), (1300, -70, -0.01), (1300, 70, -0.01), (-60, 70, -0.01)]),
              [[0, 1, 2, 3]], fairway_m, smooth=False), "course")
puts(obj_from("Rough", np.array([(-3000, -3000, -0.03), (4000, -3000, -0.03), (4000, 3000, -0.03),
                                  (-3000, 3000, -0.03)]), [[0, 1, 2, 3]], rough_m, smooth=False), "course")
_rt = np.random.default_rng(9)
_trees_v, _trees_f, _trunk_v, _trunk_f = [], [], [], []
_iv, _if = ico_vf(2)


def _add_tree(x, y, s):
    for k in range(3):
        c = np.array([x + _rt.normal(0, 0.25 * s), y + _rt.normal(0, 0.25 * s), s * (1.4 + 0.55 * k)])
        r = s * (0.9 - 0.2 * k) * _rt.uniform(0.85, 1.15)
        vv = _iv * r * (1 + 0.12 * _rt.standard_normal((len(_iv), 1))) + c
        _trees_f.extend([[a + len(_trees_v) for a in fc] for fc in _if])
        _trees_v.extend(vv.tolist())
    tv = tube_verts(np.array([[x, y, 0.0], [x, y, s * 1.6]]), np.array([0.12 * s, 0.09 * s]), 8)
    _trunk_f.extend([[a + len(_trunk_v) for a in fc] for fc in tube_faces(2, 8)])
    _trunk_v.extend(tv.tolist())


for _ in range(420):                                       # tree lines along both sides of the fairway
    x = _rt.uniform(-150, 1250)
    side = _rt.choice([-1, 1])
    _add_tree(x, side * _rt.uniform(100, 190), _rt.uniform(14, 24))
for _ in range(140):                                       # behind the green and behind the tee
    _add_tree(_rt.uniform(1250, 1500), _rt.uniform(-260, 260), _rt.uniform(16, 26))
for _ in range(160):
    a = _rt.uniform(0, 2 * math.pi)
    rr = _rt.uniform(90, 160)
    x, y = -rr * abs(math.cos(a)) - 20, rr * math.sin(a)
    _add_tree(x, y, _rt.uniform(14, 24))
puts(obj_from("Trees", np.array(_trees_v), _trees_f, leaf_m), "course")
puts(obj_from("Trunks", np.array(_trunk_v), _trunk_f, trunk_m), "course")
_hx = np.linspace(-3000, 4000, 140)
_hy = np.linspace(-3000, 3000, 120)
_HX, _HY = np.meshgrid(_hx, _hy, indexing="ij")
_HR = np.maximum(np.abs(_HX - 500) / 1.0, np.abs(_HY) * 1.1)
_HZ = np.clip((_HR - 1700) / 1300, 0, 1) ** 1.5 * (220 + 120 * np.sin(_HX / 300) * np.cos(_HY / 260))
_hv = np.stack([_HX.ravel(), _HY.ravel(), _HZ.ravel() - 0.05], -1)
_hf = [[i * 120 + j, (i + 1) * 120 + j, (i + 1) * 120 + j + 1, i * 120 + j + 1] for i in range(139) for j in range(119)]
puts(obj_from("Hills", _hv, _hf, hill_m), "course")

SUN = light("Sun", "SUN", (0, 0, 100), None, 4.5, 0.02, (1.0, 0.94, 0.84), ("course",))
SUN.rotation_euler = (math.radians(42), 0.0, math.radians(-35))

# debris swept up by the club head just before impact (clippings + dew), flying toward the strike camera
NDEW, NCLIP = 70, 90
DEW = Burst("Dew", NDEW, ("course",), 21, dew_m, size=(0.003, 0.008), shape="drop")
CLIP = Burst("Clip", NCLIP, ("course",), 22, clip_m, size=(0.006, 0.016), shape="tet", stretch=3.0)


def _plan_debris(b, seed):
    g = np.random.default_rng(seed)
    n = b.n
    te = g.uniform(-0.0016, -0.0003, n)
    p0 = np.stack([np.array([T.face_x(x) + 0.03 for x in te]), g.uniform(-0.16, 0.16, n), g.uniform(0.01, 0.05, n)], -1)
    v0 = np.stack([g.uniform(110, 260, n), g.uniform(-70, 25, n), g.uniform(10, 80, n)], -1)
    # keep every piece clear of the lens over the whole hook and loop
    ok = np.ones(n, bool)
    for tc in np.linspace(-1.2, T.C1, 160):
        tau = T.SLOW * tc
        loc = np.array(T.cam_hit(tc)[0])
        p = p0 + v0 * np.maximum(0, tau - te)[:, None]
        ok &= np.linalg.norm(p - loc, axis=1) > 0.12
    v0[~ok] *= np.array([1.0, -1.0, 0.4])           # re-aim the few that would hit the lens
    b.emit(p0, v0, te, np.full(n, 1e-6), 0.0)


_plan_debris(DEW, 31)
_plan_debris(CLIP, 32)

# tracer view: two glowing trails, two glowing balls, two landing rings
TRACE_D = Line("TraceD", 220, tracer_d_m, ("course",), seg=10)
TRACE_S = Line("TraceS", 220, tracer_s_m, ("course",), seg=10)
_gv1, _gf1 = ico_vf(3)
GLOW_D = Dyn("GlowD", _gv1, _gf1, balld_glow_m, sets=("course",))
GLOW_S = Dyn("GlowS", _gv1, _gf1, balls_glow_m, sets=("course",))


def ring_flat(r, w=0.12, n=96):
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    v = np.concatenate([np.stack([np.cos(a) * (r - w), np.sin(a) * (r - w), np.zeros(n)], -1),
                        np.stack([np.cos(a) * (r + w), np.sin(a) * (r + w), np.zeros(n)], -1)])
    f = [[k, (k + 1) % n, n + (k + 1) % n, n + k] for k in range(n)]
    return v, f


_rv, _rf = ring_flat(1.0, 0.18)
LAND_D = Dyn("LandD", _rv, _rf, landd_m, sets=("course",), smooth=False)
LAND_S = Dyn("LandS", _rv, _rf, lands_m, sets=("course",), smooth=False)


# ================================================================= lab: the wind tunnel
puts(obj_from("LabWall", np.array([(-60, 9, -40), (60, 9, -40), (60, 9, 40), (-60, 9, 40)]) + LO,
              [[0, 1, 2, 3]], lab_wall_m, smooth=False), "lab")
LB_SMOOTH = puts(obj_from("LabSmooth", SMV, SMF, lball_m), "lab")
LB_DIMPLED = puts(obj_from("LabDimpled", DIMV_L, DIMF_L, lball_m), "lab")
LB_DIMPLED.rotation_mode = "XYZ"
light("LabKey", "AREA", tuple(LO + np.array([-4.0, -7.0, 6.0])), tuple(LO), 900.0, 5.0, (1.0, 0.96, 0.9), ("lab",))
light("LabRim", "AREA", tuple(LO + np.array([5.0, 5.0, 3.0])), tuple(LO), 700.0, 3.0, (0.55, 0.75, 1.0), ("lab",))
light("LabFill", "AREA", tuple(LO + np.array([3.0, -8.0, -4.0])), tuple(LO), 250.0, 6.0, (0.7, 0.8, 1.0), ("lab",))

Z0S = [0.10, 0.28, 0.48, 0.72, 1.0, 1.32, 1.7, 2.15]
NPT = 240
NDASH = 9
NSW = 300
NV = 8


def arrow_vf(length, r=0.075, head=0.36, seg=16):
    length = max(length, head + 0.02)
    pts = np.array([[0, 0, 0], [length - head, 0, 0]], float)
    v = tube_verts(np.linspace(pts[0], pts[1], 4), np.full(4, r), seg)
    f = tube_faces(4, seg)
    a = np.linspace(0, 2 * np.pi, seg, endpoint=False)
    base = np.stack([np.full(seg, length - head), np.cos(a) * r * 2.6, np.sin(a) * r * 2.6], -1)
    k0 = len(v)
    v = np.concatenate([v, base, [[length, 0, 0]], [[length - head, 0, 0]]])
    for k in range(seg):
        f.append([k0 + k, k0 + (k + 1) % seg, k0 + seg])
        f.append([k0 + (k + 1) % seg, k0 + k, k0 + seg + 1])
    return v, f


class Flow:
    """A 2D slice of the flow around one lab ball: streamlines, moving dashes, wake swirls, wake glow, drag arrow."""
    def __init__(self, name, mats, z0s):
        sm, dm, swm, wm, am = mats
        self.z0s = [s * z for z in z0s for s in (1, -1)]
        self.lines = [Line(f"{name}L{k}", NPT, sm, ("lab",), seg=6) for k in range(len(self.z0s))]
        dv, df = ico_vf(1)
        self.dv = dv
        nd = len(self.z0s) * NDASH
        self.dash = Dyn(f"{name}Dash", np.zeros((nd * len(dv), 3)),
                        [[k * len(dv) + a for a in fc] for k in range(nd) for fc in df], dm, sets=("lab",))
        self.sw = Dyn(f"{name}Swirl", np.zeros((NSW * len(dv), 3)),
                      [[k * len(dv) + a for a in fc] for k in range(NSW) for fc in df], swm, sets=("lab",))
        g = np.random.default_rng(len(name) * 7 + 1)
        self.sw_v = g.integers(0, NV, NSW)
        self.sw_ph = g.uniform(0, 2 * np.pi, NSW)
        self.sw_r = np.sqrt(g.uniform(0.05, 1.0, NSW))
        self.sw_y = g.uniform(-0.25, 0.25, NSW)
        self.sw_s = g.uniform(0.022, 0.045, NSW)
        self.dash_ph = g.uniform(0, 1, nd)
        nw = 70
        self.nw = nw
        self.wake = Dyn(f"{name}Wake", np.zeros((nw * 2, 3)),
                        [[k, k + 1, nw + k + 1, nw + k] for k in range(nw - 1)], wm, sets=("lab",), smooth=False)
        av, af = arrow_vf(2.0)
        self.arrow = Dyn(f"{name}Arrow", av, af, am, sets=("lab",))

    def pose(self, t, c, sep, wake_w, drag, show_wake, z_lim=9.0):
        xs = T.XS_GRID
        paths = []
        for ln, z0 in zip(self.lines, self.z0s):
            z = T.stream_z(z0, sep, wake_w)
            pts = np.stack([xs, np.full(len(xs), 0.0), z], -1)
            if abs(z0) > z_lim:
                ln.hide()
                paths.append(None)
                continue
            p = resample(pts, NPT)
            ln.set(p + c, 0.016)
            paths.append(p)
        # dashes ride the lines at the flow speed (slower where the line bends round the nose)
        out = []
        k = 0
        for p in paths:
            for j in range(NDASH):
                if p is None:
                    out.append(np.zeros((len(self.dv), 3)) + c)
                    k += 1
                    continue
                cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
                s = ((self.dash_ph[k] + j * 0.0 + T.U_FLOW * t / cum[-1]) % 1.0) * cum[-1]
                q = np.array([np.interp(s, cum, p[:, a]) for a in range(3)])
                fade = min(1.0, (s / cum[-1]) / 0.08, (1 - s / cum[-1]) / 0.08)
                out.append(self.dv * 0.05 * max(0.0, fade) + q + c)
                k += 1
        self.dash.set(np.concatenate(out))
        # wake swirls: vortices shed alternately from the top and bottom separation points, drifting downstream
        th = math.radians(sep)
        x_s = -T.RL * math.cos(th)
        tsh = 0.42
        age = ((t + self.sw_v * tsh) % (NV * tsh))
        side = np.where(self.sw_v % 2 == 0, 1.0, -1.0)
        cx = x_s + 0.15 + 0.55 * T.U_FLOW * age
        bw = np.array([T.body_half(x, sep, wake_w) for x in cx])
        cz = side * 0.45 * bw * (1 - np.exp(-age / 0.4))
        rad = 0.5 * bw * self.sw_r * (0.55 + 0.45 * np.minimum(1, age / 0.8))
        ang = self.sw_ph - side * 3.2 * age
        px = cx + rad * np.cos(ang)
        pz = cz + rad * np.sin(ang)
        on = np.clip(age / 0.25, 0, 1) * np.clip((7.0 - px) / 1.5, 0, 1) * (show_wake > 0)
        pts = np.stack([px, self.sw_y, pz], -1) + c
        sc = (self.sw_s * on)[:, None, None]
        self.sw.set((self.dv[None] * sc + pts[:, None, :]).reshape(-1, 3))
        # wake glow polygon (behind the slice; the ball hides the part inside it)
        xw = np.linspace(x_s - 0.1, 7.0, self.nw)
        bw2 = np.array([T.body_half(x, sep, wake_w) for x in xw]) * 0.98
        top = np.stack([xw, np.full(self.nw, 0.06), bw2], -1)
        bot = np.stack([xw, np.full(self.nw, 0.06), -bw2], -1)
        self.wake.set(np.concatenate([top, bot]) + c)
        av, _ = arrow_vf(drag)
        self.arrow.set(av + c + np.array([0.55, -0.75, 0.0]))


FLOW_A = Flow("FA", (stream_m, dash_m, swirl_m, wake_m, arrow_m), Z0S)
FLOW_B = Flow("FB", (stream2_m, dash2_m, swirl2_m, wake2_m, arrow2_m), Z0S)

# the thin churning layer over the dimples (macro shot)
NBLP = 700
_gb = np.random.default_rng(44)
BL_TH0 = _gb.uniform(0, 1, NBLP)
BL_Y = _gb.uniform(-0.12, 0.12, NBLP)          # a slice around the silhouette seen in the macro
BL_H = _gb.uniform(0.004, 0.03, NBLP)
BL_E = _gb.uniform(0.004, 0.010, NBLP)
BL_W = _gb.uniform(9, 16, NBLP) * _gb.choice([-1, 1], NBLP)
BL_PH = _gb.uniform(0, 6.28, NBLP)
BL_S = _gb.uniform(0.003, 0.006, NBLP)
_bdv, _bdf = ico_vf(1)
BLP = Dyn("BLayer", np.zeros((NBLP * len(_bdv), 3)), [[k * len(_bdv) + a for a in fc] for k in range(NBLP) for fc in _bdf],
          bl_m, sets=("lab",))


def pose_bl(t, alpha):
    th0, th1 = math.radians(55), math.radians(125)
    u = (BL_TH0 + 0.16 * t) % 1.0
    th = th0 + (th1 - th0) * u
    rho = np.sqrt(np.maximum(0.0, 1 - BL_Y ** 2))
    n = np.stack([-np.cos(th) * rho, BL_Y, np.sin(th) * rho], -1)               # surface normal
    tg = np.stack([np.sin(th), np.zeros(NBLP), np.cos(th)], -1)                  # downstream along the surface
    e = BL_E * (1.0 + 0.4 * u)
    a = BL_W * t + BL_PH
    p = n * (1.0 + BL_H + e * np.sin(a))[:, None] + tg * (e * np.cos(a))[:, None]
    fade = np.clip(u / 0.1, 0, 1) * np.clip((1 - u) / 0.1, 0, 1) * alpha
    v = _bdv[None] * (BL_S * (fade > 0.02))[:, None, None] + (p + LO)[:, None, :]
    BLP.set(v.reshape(-1, 3))
    BL_A.default_value = alpha


# ================================================================= posing
def fade(t, a, b, w=0.2):
    return T.clamp((t - a) / w) * T.clamp((b - t) / w)


def pose_course(t):
    i = T.shot_index(t)
    strike = i in (T.S_HIT, T.LOOP_I)
    for o in (BALL, TEE, *CLUB, DEW.dyn.o, CLIP.dyn.o):
        o.hide_render = not strike
    for o in (TRACE_D.dyn.o, TRACE_S.dyn.o, GLOW_D.o, GLOW_S.o, LAND_D.o, LAND_S.o):
        o.hide_render = strike
    if strike:
        tc = T.strike_tc(t)
        tau = T.SLOW * tc
        s = T.squash(tau)
        bp = T.ball_pos(tau)
        BALL.location = tuple(bp)
        BALL.scale = (1 - s, 1 + 0.45 * s, 1 + 0.45 * s)
        fx = T.face_x(tau)
        for o in CLUB:
            o.location = (fx, 0.0, HEAD_Z)
        # the tee is clipped by the sole a moment after the ball leaves and spins away
        if tau > T.TC1:
            a = tau - T.TC1
            TEE.location = (40.0 * a, -6.0 * a, 25.0 * a - 0.5 * 32 * a * a)
            TEE.rotation_euler = (0.0, 900.0 * a, 0.0)
        else:
            TEE.location = (0.0, 0.0, 0.0)
            TEE.rotation_euler = (0.0, 0.0, 0.0)
        DEW.pose(tau)
        CLIP.pose(tau)
        return
    ud, us = T.flight_u(t)
    for (u, carry, apex, y, tr, gl, land, la) in ((ud, T.CARRY_D, T.APEX_D, 0.0, TRACE_D, GLOW_D, LAND_D, LANDD_A),
                                                 (us, T.CARRY_S, T.APEX_S, T.Y_S, TRACE_S, GLOW_S, LAND_S, LANDS_A)):
        pts = np.array([T.flight(k, carry, apex, y) for k in np.linspace(0, max(u, 0.002), 220)])
        tr.set(pts, np.linspace(0.35, 0.9, 220))
        p = pts[-1]
        gl.set(_gv1 * 1.6 + p)
        landed = u >= 1.0
        land.o.hide_render = not landed
        if landed:
            land.set(_rv * 9.0 + np.array([p[0], p[1], 0.06]))
        la.default_value = 1.0 if landed else 0.0


def pose_lab(t):
    i = T.shot_index(t)
    for f in (FLOW_A, FLOW_B):
        for ln in f.lines:
            ln.hide()
        for o in (f.dash.o, f.sw.o, f.wake.o, f.arrow.o):
            o.hide_render = True
    BLP.o.hide_render = True
    LB_SMOOTH.hide_render = LB_DIMPLED.hide_render = True
    sep, ww, drag, kind = T.flow_params(t)
    t0, t1 = T.SHOTS[i][0], T.SHOTS[i][1]

    def show(f, c, sep_, ww_, drag_, a_lines, a_sw, a_wake, a_arrow, z_lim=9.0):
        f.pose(t, c, sep_, ww_, drag_, a_sw, z_lim)
        for o in (f.dash.o, f.sw.o, f.wake.o, f.arrow.o):
            o.hide_render = False
        mats = {id(FLOW_A): (STREAM_A, DASH_A, SWIRL_A, WAKE_A, ARROW_A),
                id(FLOW_B): (STREAM2_A, DASH2_A, SWIRL2_A, WAKE2_A, ARROW2_A)}[id(f)]
        mats[0].default_value = 0.55 * a_lines
        mats[1].default_value = a_lines
        mats[2].default_value = a_sw
        mats[3].default_value = a_wake
        mats[4].default_value = a_arrow
        if a_lines < 0.01:
            for ln in f.lines:
                ln.hide()
            f.dash.o.hide_render = True
        if a_sw < 0.01:
            f.sw.o.hide_render = True
        if a_wake < 0.01:
            f.wake.o.hide_render = True
        if a_arrow < 0.01:
            f.arrow.o.hide_render = True

    if i == T.S_COMPARE:
        LB_SMOOTH.hide_render = LB_DIMPLED.hide_render = False
        LB_SMOOTH.location = tuple(T.TOP_O)
        LB_DIMPLED.location = tuple(T.BOT_O)
        LB_DIMPLED.rotation_euler = (0.3, 0.0, 0.5)
        a_ar = T.clamp((t - T.T_DRAG[0] + 0.1) / 0.3)
        show(FLOW_A, T.TOP_O, T.SEP_SMOOTH, T.WAKE_SMOOTH, T.DRAG_SMOOTH, 1.0, 1.0, 0.8, a_ar, z_lim=1.8)
        dd = T.lerp(T.DRAG_SMOOTH, T.DRAG_DIMPLED, T.smoother((t - T.T_DROPS[0]) / 0.5))
        show(FLOW_B, T.BOT_O, T.SEP_DIMPLED, T.WAKE_DIMPLED, dd, 1.0, 1.0, 0.8, a_ar, z_lim=1.8)
        return
    ball = LB_DIMPLED if kind == "dimpled" else LB_SMOOTH
    ball.hide_render = False
    ball.location = tuple(LO)
    if ball is LB_DIMPLED:
        LB_DIMPLED.rotation_euler = (0.3, 0.0, 0.5 + (0.25 * (t - t0) if i == T.S_WHY else 0.0))
    if i == T.S_WHY:
        a = T.clamp((t - T.T_AIR0[0] + 0.15) / 0.3)
        show(FLOW_A, LO, T.SEP_DIMPLED, T.WAKE_DIMPLED, 0.5, a, 0.0, 0.0, 0.0)
    elif i == T.S_SMOOTH:
        a_sw = T.clamp((t - T.T_PEELS[0] + 0.1) / 0.5)
        show(FLOW_A, LO, sep, ww, drag, 1.0, a_sw, 0.0, 0.0)
    elif i == T.S_DRAG:
        a_w = T.clamp((t - T.T_LOW[0] + 0.1) / 0.4)
        a_ar = T.clamp((t - T.T_PULLS[0] + 0.05) / 0.25)
        dg = drag * T.smoother((t - T.T_PULLS[0] + 0.05) / 0.45)
        show(FLOW_A, LO, sep, ww, max(dg, 0.4), 1.0, 1.0, a_w, a_ar)
    elif i == T.S_DIMPLE:
        show(FLOW_A, LO, sep, ww, drag, 0.8, 0.0, 0.0, 0.0)
        FLOW_A.dash.o.hide_render = True            # the dash markers read as big hexagons this close
        BLP.o.hide_render = False
        pose_bl(t, T.clamp((t - t0 - 0.1) / 0.3))
    elif i == T.S_CLING:
        show(FLOW_A, LO, sep, ww, drag, 1.0, 1.0, 0.7, 1.0)


def pose(t):
    i = T.shot_index(t)
    s = T.SET_OF[i]
    for k, objs in SETS.items():
        for o in objs:
            o.hide_render = True
    for o in SETS[s]:
        o.hide_render = False
    c, st, sky = WORLD[s]
    WCOL.default_value = (*c, 1)
    WSTR.default_value = st
    WSKY.default_value = sky
    {"course": pose_course, "lab": pose_lab}[s](t)


# ================================================================= camera
cam_d = bpy.data.cameras.new("Cam")
cam_d.sensor_fit = "AUTO"
cam_d.clip_start = 0.01
cam_d.clip_end = 30000
cam = bpy.data.objects.new("Cam", cam_d)
cam.rotation_mode = "QUATERNION"
col.objects.link(cam)
scene.camera = cam

# ================================================================= render
r = scene.render
r.engine = "CYCLES"
r.resolution_x, r.resolution_y = RES
r.resolution_percentage = 100
r.image_settings.file_format = "PNG"
r.image_settings.compression = 90
r.use_motion_blur = False
r.use_persistent_data = True
c = scene.cycles
c.device = "CPU"
c.use_adaptive_sampling = True
c.adaptive_threshold = 0.05
c.use_denoising = True
c.denoising_quality = "BALANCED"
c.denoising_prefilter = "ACCURATE"
c.max_bounces = 8
c.diffuse_bounces = 2
c.glossy_bounces = 3
c.transparent_max_bounces = 24
c.transmission_bounces = 6
c.caustics_reflective = False
c.caustics_refractive = False
c.blur_glossy = 1.0
try:
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.0
except Exception:
    pass

SPP = 16
if os.environ.get("MG_EXP"):
    exec(os.environ["MG_EXP"])

for f in FRAMES:
    t = f / T.FPS
    path = os.path.join(OUT, f"f_{f:04d}.png")
    if os.path.exists(path):
        continue
    pose(t)
    loc, tgt, lens = T.camera(t)
    cam.location = loc
    cam.rotation_quaternion = (V(tgt) - V(loc)).to_track_quat("-Z", "Y")
    cam_d.lens = lens
    scene.frame_set(f)
    c.samples = max(4, int(SPP * QUALITY))
    r.filepath = path
    bpy.ops.render.render(write_still=True)
    print(f"rendered {f}", flush=True)
print("done")
