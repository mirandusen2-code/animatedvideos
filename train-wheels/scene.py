"""Blender scene for "How trains steer without a steering wheel" (Cycles, posed per frame).

Sets (only the active one is rendered), 1 unit = 1 ft:
  world  a three-car train leaning through a big curve in green countryside (frame 0 / loop / wheel close-up)
  lab    a dark blueprint studio: a single wheelset on a straight and on a curved test track; coned wheels drawn with
         an exaggerated taper, glowing guides for rail lengths, rolling circles and contact-point trails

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
SETS = {k: [] for k in ("world", "lab")}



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
_wmr.inputs["From Min"].default_value, _wmr.inputs["From Max"].default_value = -0.02, 0.6
wnt.links.new(_wsep.outputs["Z"], _wmr.inputs["Value"])
_wramp = wnt.nodes.new("ShaderNodeValToRGB")
_cr = _wramp.color_ramp
_cr.elements[0].position, _cr.elements[0].color = 0.0, (0.86, 0.88, 0.90, 1)
_cr.elements[1].position, _cr.elements[1].color = 1.0, (0.20, 0.42, 0.85, 1)
wnt.links.new(_wmr.outputs["Result"], _wramp.inputs[0])
_wmix = wnt.nodes.new("ShaderNodeMix")
_wmix.data_type = "RGBA"
wnt.links.new(_wramp.outputs[0], _wmix.inputs[7])
wnt.links.new(_wmix.outputs[2], _wbg.inputs["Color"])
WSKY = _wmix.inputs[0]
WCOL = _wmix.inputs[6]
WSTR = _wbg.inputs["Strength"]
WORLD = {"world": ((0.5, 0.6, 0.8), 0.55, 1.0), "lab": ((0.010, 0.018, 0.034), 1.0, 0.0)}

LO = np.array(T.LAB_O, float)
CVO = np.array(T.CURVE_O, float)
G2 = T.GAUGE / 2


# ================================================================= materials
steel_m, _ = principled("Steel", (0.62, 0.63, 0.65), rough=0.32)
_steel_p = steel_m.node_tree.nodes["Principled BSDF"]
_steel_p.inputs["Metallic"].default_value = 1.0
tread_m, _p = principled("Tread", (0.80, 0.80, 0.82), rough=0.16)
_p.inputs["Metallic"].default_value = 1.0
railhead_m, _p = principled("RailHead", (0.78, 0.78, 0.80), rough=0.2)
_p.inputs["Metallic"].default_value = 1.0
rail_m, _ = principled("Rail", (0.24, 0.17, 0.12), rough=0.75, bump=0.25, bump_scale=30.0)     # rusty web
tie_m, _ = principled("Tie", (0.46, 0.45, 0.43), rough=0.85, bump=0.3, bump_scale=8.0)         # concrete sleepers
dark_m, _ = principled("DarkSteel", (0.07, 0.07, 0.08), rough=0.5)
paint_m, _ = principled("Paint", (0.85, 0.12, 0.08), rough=0.4)
axle_m, AXLE_A, AXLE_S = glow_mat("AxleGlow", (1.0, 0.55, 0.12), 6.0, alpha=0.0, edge=1.2)


def ballast_mat(name):
    m, nt, out = new_mat(name)
    tc = node(nt, "ShaderNodeTexCoord")
    vo = nt.nodes.new("ShaderNodeTexVoronoi")
    vo.inputs["Scale"].default_value = 9.0
    nt.links.new(tc.outputs["Object"], vo.inputs["Vector"])
    nz = node(nt, "ShaderNodeTexNoise", Scale=2.0, Detail=4.0)
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.22, 0.21, 0.20, 1)
    ramp.color_ramp.elements[1].color = (0.55, 0.52, 0.48, 1)
    nt.links.new(vo.outputs["Color"], ramp.inputs[0])
    p = node(nt, "ShaderNodeBsdfPrincipled", Roughness=0.9)
    nt.links.new(ramp.outputs[0], p.inputs["Base Color"])
    bp = node(nt, "ShaderNodeBump", Strength=0.5, Distance=0.08)
    nt.links.new(vo.outputs["Distance"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], p.inputs["Normal"])
    nt.links.new(p.outputs[0], out.inputs[0])
    return m


def grass_mat(name, c0, c1, scale=0.02):
    m, nt, out = new_mat(name)
    tc = node(nt, "ShaderNodeTexCoord")
    nz = node(nt, "ShaderNodeTexNoise", Scale=scale, Detail=6.0, Roughness=0.6)
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (*c0, 1)
    ramp.color_ramp.elements[1].color = (*c1, 1)
    nt.links.new(nz.outputs["Fac"], ramp.inputs[0])
    p = node(nt, "ShaderNodeBsdfPrincipled", Roughness=0.95)
    p.inputs["Specular IOR Level"].default_value = 0.15
    nt.links.new(ramp.outputs[0], p.inputs["Base Color"])
    nz2 = node(nt, "ShaderNodeTexNoise", Scale=3.0, Detail=4.0)
    nt.links.new(tc.outputs["Object"], nz2.inputs["Vector"])
    bp = node(nt, "ShaderNodeBump", Strength=0.6, Distance=0.3)
    nt.links.new(nz2.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], p.inputs["Normal"])
    nt.links.new(p.outputs[0], out.inputs[0])
    return m


def livery_mat(name, loco=False):
    """Train body: grey skirt, white sides with a red stripe, a dark window band with pillars, light roof."""
    m, nt, out = new_mat(name)
    tc = node(nt, "ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    els = ramp.color_ramp.elements
    stops = [(0.0, (0.16, 0.17, 0.18)), (0.16, (0.90, 0.90, 0.88)), (0.36, (0.80, 0.06, 0.05)),
             (0.42, (0.90, 0.90, 0.88)), (0.47, (0.03, 0.04, 0.06)), (0.71, (0.90, 0.90, 0.88)),
             (0.86, (0.70, 0.71, 0.72))]
    els[0].position, els[0].color = stops[0][0], (*stops[0][1], 1)
    els[1].position, els[1].color = stops[1][0], (*stops[1][1], 1)
    for pos, cc in stops[2:]:
        e = els.new(pos)
        e.color = (*cc, 1)
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 3.6, 13.6
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], ramp.inputs[0])
    # window pillars: inside the window band, every 6 ft a 0.9 ft white pillar
    wv = nt.nodes.new("ShaderNodeMath")
    wv.operation = "PINGPONG"
    wv.inputs[1].default_value = 3.0
    nt.links.new(sep.outputs["X"], wv.inputs[0])
    pil = nt.nodes.new("ShaderNodeMath")
    pil.operation = "LESS_THAN"
    pil.inputs[1].default_value = 0.45
    nt.links.new(wv.outputs[0], pil.inputs[0])
    zin1 = nt.nodes.new("ShaderNodeMath")
    zin1.operation = "GREATER_THAN"
    zin1.inputs[1].default_value = 8.3
    nt.links.new(sep.outputs["Z"], zin1.inputs[0])
    zin2 = nt.nodes.new("ShaderNodeMath")
    zin2.operation = "LESS_THAN"
    zin2.inputs[1].default_value = 10.7
    nt.links.new(sep.outputs["Z"], zin2.inputs[0])
    band = nt.nodes.new("ShaderNodeMath")
    band.operation = "MULTIPLY"
    nt.links.new(zin1.outputs[0], band.inputs[0])
    nt.links.new(zin2.outputs[0], band.inputs[1])
    pmask = nt.nodes.new("ShaderNodeMath")
    pmask.operation = "MULTIPLY"
    nt.links.new(band.outputs[0], pmask.inputs[0])
    nt.links.new(pil.outputs[0], pmask.inputs[1])
    mixc = nt.nodes.new("ShaderNodeMix")
    mixc.data_type = "RGBA"
    nt.links.new(pmask.outputs[0], mixc.inputs[0])
    nt.links.new(ramp.outputs[0], mixc.inputs[6])
    mixc.inputs[7].default_value = (0.90, 0.90, 0.88, 1)
    col_out = mixc.outputs[2]
    glassmask = band.outputs[0]
    if loco:                                             # windshield on the nose
        xm = nt.nodes.new("ShaderNodeMath")
        xm.operation = "GREATER_THAN"
        xm.inputs[1].default_value = LOCO_L / 2 - 7.0
        nt.links.new(sep.outputs["X"], xm.inputs[0])
        zm = nt.nodes.new("ShaderNodeMath")
        zm.operation = "GREATER_THAN"
        zm.inputs[1].default_value = 8.6
        nt.links.new(sep.outputs["Z"], zm.inputs[0])
        ws = nt.nodes.new("ShaderNodeMath")
        ws.operation = "MULTIPLY"
        nt.links.new(xm.outputs[0], ws.inputs[0])
        nt.links.new(zm.outputs[0], ws.inputs[1])
        mix2 = nt.nodes.new("ShaderNodeMix")
        mix2.data_type = "RGBA"
        nt.links.new(ws.outputs[0], mix2.inputs[0])
        nt.links.new(col_out, mix2.inputs[6])
        mix2.inputs[7].default_value = (0.02, 0.03, 0.05, 1)
        col_out = mix2.outputs[2]
        gm = nt.nodes.new("ShaderNodeMath")
        gm.operation = "MAXIMUM"
        nt.links.new(band.outputs[0], gm.inputs[0])
        nt.links.new(ws.outputs[0], gm.inputs[1])
        glassmask = gm.outputs[0]
    p = node(nt, "ShaderNodeBsdfPrincipled")
    p.inputs["Coat Weight"].default_value = 0.6
    p.inputs["Coat Roughness"].default_value = 0.08
    nt.links.new(col_out, p.inputs["Base Color"])
    rr = nt.nodes.new("ShaderNodeMapRange")
    rr.inputs["To Min"].default_value, rr.inputs["To Max"].default_value = 0.35, 0.05
    nt.links.new(glassmask, rr.inputs["Value"])
    nt.links.new(rr.outputs["Result"], p.inputs["Roughness"])
    nt.links.new(p.outputs[0], out.inputs[0])
    return m


def lab_floor_mat(name):
    """Navy floor with a faint blueprint grid (1 ft and 5 ft lines)."""
    m, nt, out = new_mat(name)
    tc = node(nt, "ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])

    def grid(period, width):
        outs = []
        for ax in ("X", "Y"):
            pp = nt.nodes.new("ShaderNodeMath")
            pp.operation = "PINGPONG"
            pp.inputs[1].default_value = period / 2
            nt.links.new(sep.outputs[ax], pp.inputs[0])
            lt = nt.nodes.new("ShaderNodeMath")
            lt.operation = "LESS_THAN"
            lt.inputs[1].default_value = width
            nt.links.new(pp.outputs[0], lt.inputs[0])
            outs.append(lt.outputs[0])
        mx = nt.nodes.new("ShaderNodeMath")
        mx.operation = "MAXIMUM"
        nt.links.new(outs[0], mx.inputs[0])
        nt.links.new(outs[1], mx.inputs[1])
        return mx.outputs[0]
    g1 = grid(1.0, 0.012)
    g5 = grid(5.0, 0.025)
    sm = nt.nodes.new("ShaderNodeMath")
    sm.operation = "MULTIPLY_ADD"
    sm.inputs[1].default_value = 0.35
    nt.links.new(g1, sm.inputs[0])
    nt.links.new(g5, sm.inputs[2])
    p = node(nt, "ShaderNodeBsdfPrincipled", Roughness=0.55)
    p.inputs["Base Color"].default_value = (0.020, 0.034, 0.062, 1)
    p.inputs["Emission Color"].default_value = (0.25, 0.55, 0.95, 1)
    em = nt.nodes.new("ShaderNodeMath")
    em.operation = "MULTIPLY"
    em.inputs[1].default_value = 0.35
    nt.links.new(sm.outputs[0], em.inputs[0])
    nt.links.new(em.outputs[0], p.inputs["Emission Strength"])
    nt.links.new(p.outputs[0], out.inputs[0])
    return m


ballast_m = ballast_mat("Ballast")
grass_m = grass_mat("Grass", (0.10, 0.22, 0.05), (0.26, 0.38, 0.10))
hill_m = grass_mat("Hills", (0.12, 0.24, 0.10), (0.30, 0.36, 0.18), scale=0.003)
tree_m = grass_mat("Trees", (0.04, 0.13, 0.04), (0.12, 0.28, 0.07), scale=0.05)
trunk_m, _ = principled("Trunk", (0.18, 0.12, 0.08), rough=0.9)
floor_m = lab_floor_mat("LabFloor")
head_m, _ = emit_mat("Headlight", (1.0, 0.95, 0.85), 30.0)
spark_m, _ = emit_mat("Spark", (1.0, 0.55, 0.15), 40.0)
pebble_m, _ = principled("Pebble", (0.40, 0.38, 0.35), rough=0.8)
glow_amber_m, AMB_A, _ = glow_mat("GlowAmber", (1.0, 0.45, 0.05), 3.5, alpha=0.0, edge=0.8)
glow_cyan_m, CYA_A, _ = glow_mat("GlowCyan", (0.05, 0.6, 1.0), 3.5, alpha=0.0, edge=0.8)
trail_amber_m, TRA_A, _ = glow_mat("TrailAmber", (1.0, 0.42, 0.04), 2.2, alpha=0.0, edge=0.25)
trail_cyan_m, TRC_A, _ = glow_mat("TrailCyan", (0.04, 0.55, 1.0), 2.2, alpha=0.0, edge=0.25)
cone_m, CONE_A, _ = glow_mat("GhostCone", (0.35, 0.80, 1.0), 1.6, alpha=0.0, edge=2.2)


# ================================================================= geometry helpers
def lathe_y(prof, seg=72):
    """Revolve (y, r) profile points around the y axis. Returns verts, faces."""
    prof = np.asarray(prof, float)
    a = np.linspace(0, 2 * np.pi, seg, endpoint=False)
    v = np.stack([prof[:, 1][:, None] * np.cos(a)[None], np.repeat(prof[:, 0][:, None], seg, 1),
                  prof[:, 1][:, None] * np.sin(a)[None]], -1).reshape(-1, 3)
    f = [[i * seg + k, (i + 1) * seg + k, (i + 1) * seg + (k + 1) % seg, i * seg + (k + 1) % seg]
         for i in range(len(prof) - 1) for k in range(seg)]
    return v, f


def wheel_profile(k):
    """One wheel, outward = +y, y = 0 at the nominal tread point (rolling radius R0 there).
    Returns (body profile, tread profile) as (y, r) lists; the tread is a separate shiny ring."""
    R = T.R0
    yi, yo = -0.30, 0.40                         # tread from the flange root (inside) to the outer edge
    tread = [(yi + (yo - yi) * u, R - k * (yi + (yo - yi) * u)) for u in np.linspace(0, 1, 12)]
    r_in, r_out = tread[0][1], tread[-1][1]
    body = [(yo, r_out), (yo + 0.02, r_out - 0.05), (yo + 0.02, r_out - 0.22), (0.12, r_out - 0.30),
            (0.10, 0.55), (0.22, 0.42), (0.22, 0.30), (-0.62, 0.30), (-0.62, 0.42), (-0.48, 0.55),
            (-0.30, r_in - 0.32), (-0.44, r_in - 0.18), (-0.46, r_in + 0.10), (-0.42, r_in + 0.16),
            (-0.36, r_in + 0.16), (-0.32, r_in + 0.06), (yi, r_in)]
    return body, tread


def mirror_y(v, f):
    v = np.array(v, float)
    v[:, 1] *= -1
    return v, [list(reversed(x)) for x in f]


def merge(parts):
    vv, ff, off = [], [], 0
    for v, f in parts:
        vv.append(np.asarray(v, float))
        ff += [[i + off for i in x] for x in f]
        off += len(v)
    return np.concatenate(vv), ff


def sweep(prof2d, pts, ups=None, closed_ring=True, closed_path=False):
    """Sweep a closed 2D profile (lateral, up) along a 3D polyline. Lateral = left of the travel direction."""
    pts = np.asarray(pts, float)
    d = np.gradient(pts, axis=0)
    if closed_path:
        d = np.roll(pts, -1, 0) - np.roll(pts, 1, 0)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    up = np.array([0.0, 0.0, 1.0])
    lat = np.cross(up, d)
    lat /= np.linalg.norm(lat, axis=1, keepdims=True)
    prof = np.asarray(prof2d, float)
    m = len(prof)
    v = (pts[:, None, :] + prof[None, :, 0, None] * lat[:, None, :] + prof[None, :, 1, None] * up).reshape(-1, 3)
    n = len(pts)
    f = []
    for i in range(n if closed_path else n - 1):
        i2 = (i + 1) % n
        for j in range(m if closed_ring else m - 1):
            j2 = (j + 1) % m
            f.append([i * m + j, i * m + j2, i2 * m + j2, i2 * m + j])
    if not closed_path:
        f.append(list(range(m))[::-1])
        f.append([(n - 1) * m + j for j in range(m)])
    return v, f


RAIL_PROF = [(-0.25, -0.55), (0.25, -0.55), (0.25, -0.50), (0.04, -0.44), (0.035, -0.17), (0.12, -0.13),
             (0.12, -0.02), (0.08, 0.0), (-0.08, 0.0), (-0.12, -0.02), (-0.12, -0.13), (-0.035, -0.17),
             (-0.04, -0.44), (-0.25, -0.50)]
HEAD_PROF = [(-0.121, -0.135), (0.121, -0.135), (0.121, -0.02), (0.082, 0.002), (-0.082, 0.002), (-0.121, -0.02)]


class Carrier:
    """A wheelset: carrier empty (position, heading, roll) -> spin empty -> wheels + axle."""
    def __init__(self, name, sets, k, marks=True, axle_mat=None, flat_tread=False):
        self.car = bpy.data.objects.new(name + "Car", None)
        self.spin = bpy.data.objects.new(name + "Spin", None)
        col.objects.link(self.car)
        col.objects.link(self.spin)
        self.spin.parent = self.car
        self.objs = []
        body, tread = wheel_profile(k)
        for side in (+1, -1):
            bv, bf = lathe_y(body)
            tv, tf = lathe_y(tread)
            for (v, f), mat, nm in (((bv, bf), steel_m, "Wheel"), ((tv, tf), tread_m, "Tread")):
                v = np.array(v)
                if side < 0:
                    v, f = mirror_y(v, f)
                v[:, 1] += side * G2
                o = obj_from(f"{name}{nm}{side:+d}", v, f, mat)
                o.parent = self.spin
                self.objs.append(o)
            if marks:                                     # painted spoke marks on both faces: show the spin
                for face in (0.15, -0.55):
                    yy = side * (G2 + face)
                    lo = (-0.09, yy - 0.012, 0.55)
                    hi = (0.09, yy + 0.012, 1.2)
                    v, f = box_vf(lo, hi)
                    o = obj_from(f"{name}Mark{side:+d}{face}", v, f, paint_m, smooth=False)
                    o.parent = self.spin
                    self.objs.append(o)
        av, af = lathe_y([(-G2 + 0.5, 0.01), (-G2 + 0.5, 0.29), (G2 - 0.5, 0.29), (G2 - 0.5, 0.01)], seg=36)
        o = obj_from(name + "Axle", av, af, steel_m)
        o.parent = self.spin
        self.objs.append(o)
        if axle_mat is not None:                          # glow sleeve over the axle
            gv, gf = lathe_y([(-G2 + 0.45, 0.01), (-G2 + 0.45, 0.36), (G2 - 0.45, 0.36), (G2 - 0.45, 0.01)], seg=36)
            o = obj_from(name + "AxleGlow", gv, gf, axle_mat)
            o.parent = self.spin
            no_shadow(o)
            self.objs.append(o)
        for s in sets:
            SETS[s].extend(self.objs)

    def place(self, loc, heading, roll, spin):
        from mathutils import Matrix
        M = (Matrix.Translation(V(tuple(loc))) @ Matrix.Rotation(heading, 4, "Z") @ Matrix.Rotation(roll, 4, "X"))
        self.car.matrix_world = M
        self.spin.matrix_parent_inverse = Matrix.Identity(4)
        self.spin.matrix_basis = Matrix.Rotation(spin, 4, "Y")

    def show(self, on):
        for o in self.objs:
            o.hide_render = not on


# ================================================================= WORLD (1 unit = 1 ft): a train on a big curve
NT = 2200
_ang = np.linspace(0, 2 * np.pi, 1400, endpoint=False)


def ring_pts(n_left, z_fn=None, npts=1400):
    a = np.linspace(0, 2 * np.pi, npts, endpoint=False)
    r = T.RW - n_left
    z = T.cant_z(n_left) if z_fn is None else z_fn
    return np.stack([r * np.cos(a), r * np.sin(a), np.full(npts, z)], -1)


# rails (head + web/base) at n = +-G2, raised by the cant on the outer side
for side in (+1, -1):
    n = side * G2
    pts = ring_pts(n)
    v, f = sweep(RAIL_PROF, pts, closed_path=True)
    puts(obj_from(f"WRail{side:+d}", v, f, rail_m), "world")
    v, f = sweep(HEAD_PROF, pts + (0, 0, 0.001), closed_path=True)
    puts(obj_from(f"WHead{side:+d}", v, f, railhead_m), "world")
# concrete ties
_tv, _tf = [], []
for k in range(NT):
    a = 2 * np.pi * k / NT
    c, s = math.cos(a), math.sin(a)
    bv, bf = box_vf((-4.25, -0.36, -0.95), (4.25, 0.36, -0.55))
    bv = np.array(bv)
    # local: x = lateral (left), y = along track; z lifted by cant
    lat = bv[:, 0]
    rr = T.RW - lat
    along = bv[:, 1]
    zz = bv[:, 2] + np.array([T.cant_z(x) for x in lat])
    x = rr * c - along * s
    y = rr * s + along * c
    _tf += [[i + len(_tv) * 8 for i in q] for q in bf]
    _tv.append(np.stack([x, y, zz], -1))
puts(obj_from("WTies", np.concatenate(_tv), _tf, tie_m, smooth=False), "world")
# ballast bed: trapezoid swept around the circle (top follows the cant)
_bp = np.array([(-8.5, -1.7), (8.5, -1.7), (6.0, -0.95 + T.cant_z(-6.0) - 0.05), (-6.0, -0.95 + T.cant_z(6.0) - 0.05)])
v, f = sweep([(-p[0], p[1]) for p in _bp], ring_pts(0.0, 0.0), closed_path=True)
puts(obj_from("WBallast", v, f, ballast_m), "world")
# ground with gentle relief, cut low near the track
_gx = np.linspace(-5200, 5200, 261)
_GX, _GY = np.meshgrid(_gx, _gx)
def ground_z(x, y):
    r = np.hypot(x, y)
    w = np.clip((np.abs(r - T.RW) - 25) / 120, 0, 1)
    z = (-1.6 + 6.0 * np.sin(x * 0.004 + 1.0) * np.cos(y * 0.0035) + 3.0 * np.sin(x * 0.011 - y * 0.009)) * w
    z += -1.6 * (1 - w)
    th = np.arctan2(y, x)
    z += np.clip((r - 2600) / 900, 0, 1) ** 2 * (120 + 90 * np.sin(th * 5 + 0.6) + 50 * np.sin(th * 11))
    return z


_GZ = ground_z(_GX, _GY)
_GF = [[i * 261 + j, i * 261 + j + 1, (i + 1) * 261 + j + 1, (i + 1) * 261 + j] for i in range(260) for j in range(260)]
puts(obj_from("WGround", np.stack([_GX, _GY, _GZ], -1).reshape(-1, 3), _GF, grass_m), "world")
# trees: low-poly cones on trunks, kept away from the track
_gt = np.random.default_rng(3)
_trv, _trf, _tkv, _tkf = [], [], [], []
_cnt = 0
while _cnt < 900:
    r = _gt.uniform(150, 2600)
    a = _gt.uniform(0, 2 * np.pi)
    if abs(r - T.RW) < 45:
        continue
    x, y = r * math.cos(a), r * math.sin(a)
    gz = float(ground_z(x, y)) - 0.5
    h = _gt.uniform(25, 55)
    w = h * _gt.uniform(0.28, 0.4)
    sides = 9
    base = [(x + w * math.cos(2 * np.pi * q / sides), y + w * math.sin(2 * np.pi * q / sides), gz + h * 0.22)
            for q in range(sides)]
    o = len(_trv)
    _trv += base + [(x, y, gz + h)]
    _trf += [[o + q, o + (q + 1) % sides, o + sides] for q in range(sides)] + [list(range(o, o + sides))[::-1]]
    bv, bf = box_vf((x - 0.8, y - 0.8, gz), (x + 0.8, y + 0.8, gz + h * 0.25))
    ok = len(_tkv)
    _tkv += [tuple(p) for p in bv]
    _tkf += [[i + ok for i in q] for q in bf]
    _cnt += 1
puts(obj_from("WTrees", _trv, _trf, tree_m, smooth=False), "world")
puts(obj_from("WTrunks", _tkv, _tkf, trunk_m, smooth=False), "world")
SUN = light("Sun", "SUN", (0, 0, 100), None, 4.2, 0.02, (1.0, 0.93, 0.82), ("world",))
SUN.rotation_euler = (math.radians(58), 0.0, math.radians(-35))
SUN.data.angle = math.radians(1.2)

# ---------------------------------------------------------------- the train
LOCO_L, CAR_L, GAP = 70.0, 72.0, 3.0
BOGIE_IN = 11.0                                       # bogie centre this far in from each car end


def body_mesh(length, loco):
    """Extruded rounded body; the loco gets a raked nose at +x."""
    prof = []
    W2, zb, zt, rt, rb = 5.0, 3.4, 13.4, 1.8, 0.6
    for a in np.linspace(0, np.pi / 2, 7):                       # top right corner ... (lateral, z)
        prof.append((W2 - rt + rt * math.cos(a), zt - rt + rt * math.sin(a)))
    for a in np.linspace(np.pi / 2, np.pi, 7):
        prof.append((-W2 + rt + rt * math.cos(a), zt - rt + rt * math.sin(a)))
    for a in np.linspace(np.pi, 1.5 * np.pi, 4):
        prof.append((-W2 + rb + rb * math.cos(a), zb + rb + rb * math.sin(a)))
    for a in np.linspace(1.5 * np.pi, 2 * np.pi, 4):
        prof.append((W2 - rb + rb * math.cos(a), zb + rb + rb * math.sin(a)))
    prof = np.array(prof)
    xs = list(np.linspace(-length / 2, length / 2 - (14 if loco else 0), 4))
    if loco:
        xs += list(np.linspace(length / 2 - 14, length / 2, 15)[1:])
    rings = []
    for x in xs:
        p = prof.copy()
        if loco and x > length / 2 - 14:
            f = (x - (length / 2 - 14)) / 14
            p[:, 0] *= 1 - 0.20 * f ** 2.2
            p[:, 1] = zb + (p[:, 1] - zb) * (1 - 0.62 * f ** 1.6)
        rings.append(np.stack([np.full(len(p), x), p[:, 0], p[:, 1]], -1))
    v = np.concatenate(rings)
    m = len(prof)
    f = [[i * m + j, i * m + (j + 1) % m, (i + 1) * m + (j + 1) % m, (i + 1) * m + j]
         for i in range(len(rings) - 1) for j in range(m)]
    f.append(list(range(m))[::-1])
    f.append([(len(rings) - 1) * m + j for j in range(m)])
    return v, f


class Car:
    def __init__(self, name, length, loco):
        self.L = length
        v, f = body_mesh(length, loco)
        self.body = puts(obj_from(name + "Body", v, f, livery_mat(name + "Livery", loco)), "world")
        self.extra = []
        if loco:
            hv, hf = ico_vf(2)
            for yy in (-3.0, 3.0):
                o = obj_from(name + f"Head{yy}", hv * 0.45 + (length / 2 + 0.05, yy, 5.0), hf, head_m)
                o.parent = self.body
                self.extra.append(puts(o, "world"))
        self.bogies = []
        for sgn in (+1, -1):
            bv, bf = merge([box_vf((-5.2, -3.4, 3.05), (5.2, 3.4, 3.4)), box_vf((-2.7, -3.25, 1.0), (2.7, -2.95, 2.4)),
                            box_vf((-2.7, 2.95, 1.0), (2.7, 3.25, 2.4)), box_vf((-2.7, -3.25, 2.4), (2.7, -2.95, 3.05)),
                            box_vf((-2.7, 2.95, 2.4), (2.7, 3.25, 3.05))])
            bo = puts(obj_from(name + f"Bogie{sgn}", bv, bf, dark_m, smooth=False), "world")
            ws = [Carrier(name + f"WS{sgn}{q}", ("world",), 0.05, marks=False) for q in (+1, -1)]
            self.bogies.append((sgn, bo, ws))

    def place(self, s_front, tc):
        """s_front: arc position of this car's front end."""
        from mathutils import Matrix
        sa = s_front - BOGIE_IN
        sb = s_front - self.L + BOGIE_IN
        roll = math.atan2(T.CANT, T.GAUGE)              # leans in (towards the centre, +y local)
        pa, pb = T.arc_pt(sa), T.arc_pt(sb)
        mid = 0.5 * (pa + pb)
        d = pa - pb
        hd = math.atan2(d[1], d[0])
        zc = T.cant_z(0.0)
        M = Matrix.Translation(V((mid[0], mid[1], zc))) @ Matrix.Rotation(hd, 4, "Z") @ Matrix.Rotation(-roll, 4, "X")
        self.body.matrix_world = M
        for sgn, bo, ws in self.bogies:
            sc = sa if sgn > 0 else sb
            p = T.arc_pt(sc)
            dd = T.arc_dir(sc)
            h2 = math.atan2(dd[1], dd[0])
            bo.matrix_world = (Matrix.Translation(V((p[0], p[1], zc))) @ Matrix.Rotation(h2, 4, "Z")
                               @ Matrix.Rotation(-roll, 4, "X"))
            for q, w in zip((+1, -1), ws):
                s_w = sc + q * 4.25
                pw = T.arc_pt(s_w)
                dw = T.arc_dir(s_w)
                hw = math.atan2(dw[1], dw[0])
                # axle centre: R0 above the mid-height of the two (canted) rails
                w.place((pw[0], pw[1], zc + T.R0 * math.cos(roll)), hw, -roll, s_w / T.R0)


TRAIN = [Car("Loco", LOCO_L, True), Car("CarA", CAR_L, False), Car("CarB", CAR_L, False)]


def pose_train(tc):
    s = T.nose_s(tc)
    for c in TRAIN:
        c.place(s, tc)
        s -= c.L + GAP


# ---------------------------------------------------------------- pebbles kicked up by the leading wheels (periodic in tc)
NPEB = 70
_gp = np.random.default_rng(17)
PEB_P = 1.2                                            # period (s): every pebble re-launches each period
PEB_PH = _gp.uniform(0, PEB_P, NPEB)
PEB_V = np.stack([_gp.uniform(4, 24, NPEB),            # along the track, on top of 0.85 x the train speed
                  -_gp.uniform(9, 24, NPEB),           # outward (towards the camera side)
                  _gp.uniform(7, 17, NPEB)], -1)
PEB_SZ = _gp.uniform(0.10, 0.28, NPEB)
PEB_WHEEL = _gp.integers(0, 2, NPEB)
_pv, _pf = ico_vf(1)
PEB = Dyn("Pebbles", np.zeros((NPEB * len(_pv), 3)), [[k * len(_pv) + a for a in tri] for k in range(NPEB) for tri in _pf],
          pebble_m, sets=("world",), smooth=False)
_PR = rodrigues(rand_dirs(NPEB, _gp), _gp.uniform(0, 6.28, NPEB))
_PL = np.einsum("kij,vj->kvi", _PR, _pv * np.array([1.0, 0.8, 0.6])) * PEB_SZ[:, None, None]


def pebble_pos(tc):
    """World positions of the pebbles at clock tc, and their visibility."""
    age = np.mod(tc + PEB_PH, PEB_P)
    ts = tc - age
    out = np.zeros((NPEB, 3))
    vis = np.ones(NPEB)
    for k in range(NPEB):
        sw = T.bogie_s(ts[k]) + 4.25 - 8.5 * PEB_WHEEL[k]       # one of the two leading wheelsets
        p0 = T.arc_pt(sw, -G2 - 0.2, T.cant_z(-G2) + 0.05)
        d = T.arc_dir(sw)
        outv = np.array([d[1], -d[0], 0.0])                    # right of travel = outward
        v = d * (T.V_TRAIN * 0.85 + PEB_V[k, 0]) + outv * (-PEB_V[k, 1]) + np.array([0, 0, PEB_V[k, 2]])
        a = age[k]
        p = p0 + v * a
        p[2] -= 16.0 * a * a
        if p[2] < -1.0:
            vis[k] = 0.0
        out[k] = p
    return out, vis


def pose_world(t):
    tc = T.world_tc(t)
    pose_train(tc)
    p, vis = pebble_pos(tc)
    PEB.set((_PL * vis[:, None, None] + p[:, None, :]).reshape(-1, 3))


# ================================================================= LAB (1 unit = 1 ft)
puts(obj_from("LabFloor", [tuple(LO + p) for p in [(-400, -400, -0.95), (900, -400, -0.95), (900, 400, -0.95),
                                                   (-400, 400, -0.95)]], [[0, 1, 2, 3]], floor_m), "lab")
LAB_STRAIGHT, LAB_CURVE = [], []
for side in (+1, -1):                                   # straight test track
    pts = np.stack([np.linspace(-60, 200, 300), np.full(300, side * G2), np.zeros(300)], -1) + LO
    v, f = sweep(RAIL_PROF, pts)
    LAB_STRAIGHT.append(puts(obj_from(f"LRail{side:+d}", v, f, rail_m), "lab"))
    v, f = sweep(HEAD_PROF, pts + (0, 0, 0.001))
    LAB_STRAIGHT.append(puts(obj_from(f"LHead{side:+d}", v, f, railhead_m), "lab"))
_tv, _tf = [], []
for k, x in enumerate(np.arange(-60, 200, 2.0)):
    bv, bf = box_vf((x - 0.36, -4.25, -0.95), (x + 0.36, 4.25, -0.55))
    _tf += [[i + len(_tv) * 8 for i in q] for q in bf]
    _tv.append(np.array(bv) + LO)
LAB_STRAIGHT.append(puts(obj_from("LTies", np.concatenate(_tv), _tf, tie_m, smooth=False), "lab"))
_al = np.concatenate([np.linspace(-1.0, 0, 40)[:-1], np.linspace(0, T.ARC + 0.25, 260)])
for side in (+1, -1):                                   # curved test track (straight run-in, then a quarter circle)
    n = side * G2
    pts = np.array([T.curve_pt(a, n) if a >= 0 else CVO + np.array([a * T.RC, n, 0.0]) for a in _al])
    v, f = sweep(RAIL_PROF, pts)
    LAB_CURVE.append(puts(obj_from(f"CRail{side:+d}", v, f, rail_m), "lab"))
    v, f = sweep(HEAD_PROF, pts + (0, 0, 0.001))
    LAB_CURVE.append(puts(obj_from(f"CHead{side:+d}", v, f, railhead_m), "lab"))
_tv, _tf = [], []
for s_ in np.arange(-24, T.RC * (T.ARC + 0.25), 2.0):
    a = s_ / T.RC
    c0 = T.curve_pt(a) if a >= 0 else CVO + np.array([s_, 0.0, 0.0])
    hd = max(a, 0.0)
    bv, bf = box_vf((-0.36, -4.25, -0.95), (0.36, 4.25, -0.55))
    bv = np.array(bv)
    c, s = math.cos(hd), math.sin(hd)
    bv = np.stack([c * bv[:, 0] - s * bv[:, 1], s * bv[:, 0] + c * bv[:, 1], bv[:, 2]], -1) + c0
    _tf += [[i + len(_tv) * 8 for i in q] for q in bf]
    _tv.append(bv)
LAB_CURVE.append(puts(obj_from("CTies", np.concatenate(_tv), _tf, tie_m, smooth=False), "lab"))

WS_CONE = Carrier("Cone", ("lab",), T.K_CONE, axle_mat=axle_m)
WS_FLAT = Carrier("Flat", ("lab",), 0.0)

# ghost cones extending each coned tread out to its apex
_cones = []
for side in (+1, -1):
    yi, apex = -0.30, T.R0 / T.K_CONE
    prof = [(yi, T.R0 - T.K_CONE * yi), (apex, 0.02)]
    v, f = lathe_y([(y, r) for y, r in [(prof[0][0] + (prof[1][0] - prof[0][0]) * u,
                                          prof[0][1] + (prof[1][1] - prof[0][1]) * u) for u in np.linspace(0, 1, 16)]],
                   seg=64)
    v = np.array(v)
    if side < 0:
        v, f = mirror_y(v, f)
    v[:, 1] += side * G2
    o = obj_from(f"GhostCone{side:+d}", v, f, cone_m)
    o.parent = WS_CONE.spin
    no_shadow(o)
    _cones.append(puts(o, "lab"))


def ring_vf(r, y, tube=0.035, seg=96, tseg=10):
    """Torus in the x-z plane at lateral y (wheel plane), radius r."""
    a = np.linspace(0, 2 * np.pi, seg, endpoint=False)
    b = np.linspace(0, 2 * np.pi, tseg, endpoint=False)
    A, B = np.meshgrid(a, b, indexing="ij")
    rr = r + tube * np.cos(B)
    v = np.stack([rr * np.cos(A), y + tube * np.sin(B), rr * np.sin(A)], -1).reshape(-1, 3)
    f = [[i * tseg + j, i * tseg + (j + 1) % tseg, ((i + 1) % seg) * tseg + (j + 1) % tseg, ((i + 1) % seg) * tseg + j]
         for i in range(seg) for j in range(tseg)]
    return v, f


# tread-edge rings (cone shot: wide inside / narrow outside) on the coned wheelset, fixed to the carrier
EDGE_RINGS = []
for side in (+1, -1):
    for which, (yy, mat) in (("in", (-0.27, glow_amber_m)), ("out", (0.37, glow_cyan_m))):
        r = T.R0 - T.K_CONE * yy + 0.01
        v, f = ring_vf(r + 0.02, side * (G2 + yy), tube=0.055)
        o = obj_from(f"Edge{which}{side:+d}", v, f, mat)
        o.parent = WS_CONE.car
        no_shadow(o)
        EDGE_RINGS.append(puts(o, "lab"))
# rolling-circle rings at the contact point (shift / steer shots): rebuilt per frame
ROLL_RING = {+1: Dyn("RollRingL", *ring_vf(1.0, 0.0, 0.065), glow_cyan_m, sets=("lab",)),
             -1: Dyn("RollRingR", *ring_vf(1.0, 0.0, 0.065), glow_amber_m, sets=("lab",))}
for d_ in ROLL_RING.values():
    no_shadow(d_.o)
    d_.o.parent = WS_CONE.car
TRAILS = {+1: Line("TrailIn", 120, trail_cyan_m, ("lab",), seg=8), -1: Line("TrailOut", 120, trail_amber_m, ("lab",), seg=8)}
for tl in TRAILS.values():
    no_shadow(tl.dyn.o)
RAILTRACE = {+1: Line("TraceIn", 160, trail_cyan_m, ("lab",), seg=8), -1: Line("TraceOut", 160, trail_amber_m, ("lab",), seg=8)}
for tl in RAILTRACE.values():
    no_shadow(tl.dyn.o)

# sparks under the skidding inner wheel (periodic re-launch)
NSP = 160
_gs = np.random.default_rng(23)
SP_P = 0.35
SP_PH = _gs.uniform(0, SP_P, NSP)
SP_V = np.stack([-_gs.uniform(4, 16, NSP), _gs.uniform(-3, 3, NSP), _gs.uniform(1, 8, NSP)], -1)
_sv = np.array([(0, 0, 0.0), (0.02, 0, 0.0), (0, 0.02, 0.0), (0, 0, 0.02)])
SPARKS = Dyn("Sparks", np.zeros((NSP * 4, 3)), [[k * 4 + a for a in tri] for k in range(NSP) for tri in TETF], spark_m,
             sets=("lab",), smooth=False)
no_shadow(SPARKS.o)

light("LabKey", "AREA", tuple(LO + (14, -18, 22)), tuple(LO + (0, 0, 1)), 9000.0, 14.0, (1.0, 0.94, 0.86), ("lab",))
light("LabRim", "AREA", tuple(LO + (-16, 16, 12)), tuple(LO + (0, 0, 1)), 7000.0, 10.0, (0.75, 0.85, 1.0), ("lab",))
no_glossy(light("LabFill", "AREA", tuple(LO + (-10, -20, 6)), tuple(LO + (0, 0, 1)), 2500.0, 16.0, (0.9, 0.95, 1.0),
                ("lab",)))
_cc = T.curve_pt(T.ARC / 2)
light("CurveKey", "AREA", tuple(_cc + (10, -24, 34)), tuple(_cc), 26000.0, 24.0, (1.0, 0.94, 0.86), ("lab",))
light("CurveRim", "AREA", tuple(_cc + (-20, 30, 16)), tuple(_cc), 14000.0, 18.0, (0.75, 0.85, 1.0), ("lab",))
no_glossy(light("CurveFill", "AREA", tuple(CVO + (-16, -6, 6)), tuple(CVO + (0, 0, 1)), 3500.0, 14.0, (0.9, 0.95, 1.0),
                ("lab",)))


def fade(t, a, b, w=0.2):
    """0 -> 1 from a over w, back to 0 at b."""
    return T.clamp((t - a) / w) * T.clamp((b - t) / w)


def pose_lab(t):
    i = T.shot_index(t)
    st = T.lab_state(t)
    t1 = T.SHOTS[i][1]
    straight = st["track"] == "straight"
    for o in LAB_STRAIGHT:
        o.hide_render = not straight
    for o in LAB_CURVE:
        o.hide_render = straight
    p, hd, roll = T.axle_frame(t)
    cone = st["kind"] == "cone"
    WS_CONE.show(cone)
    WS_FLAT.show(not cone)
    (WS_CONE if cone else WS_FLAT).place(p, hd, roll, st["spin"])
    # axle glow: "one solid axle"
    AXLE_A.default_value = 0.85 * fade(t, T.T_LOCKED[0] - 0.1, T.T_TOGETHER[1] + 0.2, 0.25) if i == T.S_WHY else 0.0
    # ghost cones
    CONE_A.default_value = 0.55 * T.clamp((t - T.T_CONES[0] + 0.1) / 0.4) if i == T.S_CONE else 0.0
    for o in _cones:
        o.hide_render = not (i == T.S_CONE)
    amb_edge = fade(t, T.T_WIDE[0] - 0.05, t1 + 1, 0.2) if i == T.S_CONE else 0.0
    cya_edge = fade(t, T.T_NARROW[0] - 0.05, t1 + 1, 0.2) if i == T.S_CONE else 0.0
    for o in EDGE_RINGS:
        o.hide_render = i != T.S_CONE or ("in" in o.name and amb_edge < 0.01) or ("out" in o.name and cya_edge < 0.01)
    # rolling circles at the contact points
    ring_on = i in (T.S_SHIFT, T.S_STEER)
    if i == T.S_SHIFT:
        ra = T.clamp((t - T.T_WIDEP[0] + 0.1) / 0.3)
        rc = T.clamp((t - T.T_NARROWP[0] + 0.1) / 0.3)
    else:
        ra = rc = 1.0
    AMB_A.default_value = max(amb_edge, ra if ring_on else 0.0) * 0.9
    CYA_A.default_value = max(cya_edge, rc if ring_on else 0.0) * 0.9
    for side, d_ in ROLL_RING.items():
        if ring_on and (ra if side < 0 else rc) > 0.01:
            r = T.rolling_radius(side, st["shift"])
            yy = side * T.GAUGE / 2 - st["shift"]                 # contact lateral in the wheelset frame
            v, _f = ring_vf(r + 0.03, yy, 0.065)
            d_.set(v)
            d_.o.hide_render = False
        else:
            d_.o.hide_render = True
    # trails behind the contact points while steering
    if i == T.S_STEER:
        t0 = T.SHOTS[i][0]
        ts = np.linspace(t0, t, 120)
        TRA_A.default_value = TRC_A.default_value = 0.9
        for side, tl in TRAILS.items():
            pts = np.array([T.contact_pt(tt, side) for tt in ts]) + (0, 0, 0.30)
            if np.linalg.norm(pts[-1] - pts[0]) < 0.05:
                tl.hide()
            else:
                tl.set(pts, 0.13)
    else:
        for tl in TRAILS.values():
            tl.hide()
    # rail traces in the curve shot: both grow at the same angular rate; the outer one is longer
    if i == T.S_CURVE:
        TRA_A.default_value = TRC_A.default_value = 0.95
        x = T.smoother((t - T.T_OUTER[0] + 0.1) / max(0.5, T.T_FARTHER[1] - T.T_OUTER[0]))
        for side, tl in RAILTRACE.items():
            if x < 0.01:
                tl.hide()
                continue
            al = np.linspace(0, T.ARC * x, 160)
            pts = np.array([T.curve_pt(a, side * G2, 0.40) for a in al])
            tl.set(pts, 0.22)
    else:
        for tl in RAILTRACE.values():
            tl.hide()
    # sparks
    if T.sparking(t):
        age = np.mod(t + SP_PH, SP_P)
        out = np.zeros((NSP, 4, 3))
        for k in range(NSP):
            ts_ = t - age[k]
            if ts_ < T.T_SKID[0] - 0.1:
                continue
            c0 = T.contact_pt(ts_, +1)
            pp, hh, _ = T.axle_frame(ts_)
            c, s = math.cos(hh), math.sin(hh)
            v = np.array([c * SP_V[k, 0] - s * SP_V[k, 1], s * SP_V[k, 0] + c * SP_V[k, 1], SP_V[k, 2]])
            a = age[k]
            q = c0 + v * a
            q[2] -= 16.0 * a * a
            if q[2] < -0.5:
                continue
            dirv = v + np.array([0, 0, -32.0 * a])
            dirv /= np.linalg.norm(dirv) + 1e-9
            out[k] = q + np.array([[0, 0, 0], dirv * 0.16, dirv * 0.16 + (0.012, 0, 0), (0, 0.012, 0.012)])
        SPARKS.set(out.reshape(-1, 3))
        SPARKS.o.hide_render = False
    else:
        SPARKS.o.hide_render = True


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
    {"world": pose_world, "lab": pose_lab}[s](t)
# ================================================================= camera
cam_d = bpy.data.cameras.new("Cam")
cam_d.sensor_fit = "AUTO"
cam_d.clip_start = 0.05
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
r.use_motion_blur = False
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

SPP = 12
if os.environ.get("MG_EXP"):
    exec(os.environ["MG_EXP"])

for f in FRAMES:
    t = f / T.FPS
    path = os.path.join(OUT, f"f_{f:04d}.png")
    if os.path.exists(path):
        continue
    pose(t)
    loc, tgt, lens = T.camera(t)
    k = T.shake(t)
    if k:
        loc = tuple(a + k * b for a, b in zip(loc, (math.sin(t * 61), math.sin(t * 53) * 0.5, math.sin(t * 47))))
    cam.location = loc
    cam.rotation_quaternion = (V(tgt) - V(loc)).to_track_quat("-Z", "Y")
    cam_d.lens = lens
    scene.frame_set(f)
    c.samples = max(4, int(SPP * QUALITY))
    r.filepath = path
    bpy.ops.render.render(write_still=True)
    print(f"rendered {f}", flush=True)
print("done")
