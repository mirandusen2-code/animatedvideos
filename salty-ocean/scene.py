"""Blender scene for "Why is the ocean salty?" (Cycles, posed per frame).

Sets (only the active one is rendered), each with its own origin and scale:
  city  1 unit = 1 ft: a city being buried in white salt up to the top of a 40-story (500 ft) tower (frame 0 / loop)
  dio   a cutaway diorama: mountain, river, sea in cross-section with the dissolved salt as small glowing cubes
  rock  macro: rain hitting a granite boulder and freeing tiny salt cubes
  jug   1 unit = 1 inch: a gallon jug of seawater next to a measuring cup filling with half a cup of salt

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
SETS = {k: [] for k in ("city", "dio", "rock", "jug")}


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


class BubbleSet(Dyn):
    """Many spheres with their own centre and radius (radius 0 = hidden)."""
    def __init__(self, name, n, mat, sets, sub=1):
        self.bv, bf = ico_vf(sub)
        self.nb = n
        super().__init__(name, np.zeros((n * len(self.bv), 3)),
                         [[k * len(self.bv) + a for a in tri] for k in range(n) for tri in bf], mat, sets=sets)

    def pose(self, pos, rad):
        pos = np.asarray(pos, float)
        rad = np.asarray(rad, float)
        if not (rad > 1e-4).any():
            self.o.hide_render = True
            return
        self.o.hide_render = False
        self.set(self.bv[None] * rad[:, None, None] + pos[:, None, :])



# ================================================================= world (sky gradient for the city, flat elsewhere)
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
_cr.elements[0].position, _cr.elements[0].color = 0.0, (0.80, 0.87, 0.95, 1)
_cr.elements[1].position, _cr.elements[1].color = 1.0, (0.16, 0.38, 0.85, 1)
wnt.links.new(_wmr.outputs["Result"], _wramp.inputs[0])
_wmix = wnt.nodes.new("ShaderNodeMix")
_wmix.data_type = "RGBA"
wnt.links.new(_wramp.outputs[0], _wmix.inputs[7])
wnt.links.new(_wmix.outputs[2], _wbg.inputs["Color"])
WSKY = _wmix.inputs[0]
WCOL = _wmix.inputs[6]
WSTR = _wbg.inputs["Strength"]
WORLD = {"city": ((0.5, 0.6, 0.8), 0.5, 1.0), "dio": ((0.012, 0.022, 0.040), 1.0, 0.0),
         "rock": ((0.030, 0.042, 0.055), 1.0, 0.0), "jug": ((0.30, 0.24, 0.19), 0.6, 0.0)}

CO = np.array(T.CITY_O, float)
DO = np.array(T.DIO_O, float)
RO = np.array(T.ROCK_O, float)
JO = np.array(T.JUG_O, float)


# ================================================================= materials
def voronoi_bump(nt, p, scale, strength, dist=0.02):
    tc = node(nt, "ShaderNodeTexCoord")
    vo = nt.nodes.new("ShaderNodeTexVoronoi")
    vo.inputs["Scale"].default_value = scale
    nt.links.new(tc.outputs["Object"], vo.inputs["Vector"])
    bp = node(nt, "ShaderNodeBump", Strength=strength, Distance=dist)
    nt.links.new(vo.outputs["Distance"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], p.inputs["Normal"])


def salt_mat(name, scale=0.6, strength=0.35, ripple=0.0):
    """Bright, slightly sparkly salt: crystal facets as a fine voronoi bump, a clear coat for glints."""
    m, nt, out = new_mat(name)
    p = node(nt, "ShaderNodeBsdfPrincipled", Roughness=0.42)
    p.inputs["Base Color"].default_value = (0.84, 0.85, 0.86, 1)
    p.inputs["Coat Weight"].default_value = 0.35
    p.inputs["Coat Roughness"].default_value = 0.08
    p.inputs["Subsurface Weight"].default_value = 0.15
    p.inputs["Subsurface Radius"].default_value = (0.6, 0.6, 0.7)
    voronoi_bump(nt, p, scale, strength)
    if ripple:                                   # wind ripples across the salt
        tc = node(nt, "ShaderNodeTexCoord")
        wv = nt.nodes.new("ShaderNodeTexWave")
        wv.inputs["Scale"].default_value = ripple
        wv.inputs["Distortion"].default_value = 6.0
        wv.inputs["Detail"].default_value = 3.0
        nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
        bp2 = node(nt, "ShaderNodeBump", Strength=0.9, Distance=2.0)
        nt.links.new(wv.outputs["Fac"], bp2.inputs["Height"])
        nt.links.new(p.inputs["Normal"].links[0].from_node.outputs["Normal"], bp2.inputs["Normal"])
        nt.links.new(bp2.outputs["Normal"], p.inputs["Normal"])
    nt.links.new(p.outputs[0], out.inputs[0])
    return m


salt_m = salt_mat("Salt", 0.08, 0.5, ripple=0.012)              # city salt (1 unit = 1 ft): a coarse, dune-like sparkle
crystal_m, _cp = principled("Crystal", (0.96, 0.97, 1.0), rough=0.12, coat=0.6)
_cp.inputs["Transmission Weight"].default_value = 0.45
_cp.inputs["IOR"].default_value = 1.54
ion_m, ION_STR = emit_mat("SaltIon", (1.0, 0.97, 0.90), 2.2)       # dissolved salt in the diorama
ionhot_m, _ = emit_mat("SaltIonHot", (1.0, 0.86, 0.55), 3.0)        # freed salt on the rock
ground_m, _ = principled("Ground", (0.33, 0.37, 0.30), rough=0.9, bump=0.2, bump_scale=0.02)


def facade_mat(name, wall, glass, floor_h, bay):
    """Floors and window bays from a brick texture on (x + y, z): walls as mortar, glass as bricks."""
    m, nt, out = new_mat(name)
    tc = node(nt, "ShaderNodeTexCoord")
    sp = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sp.inputs[0])
    ad = nt.nodes.new("ShaderNodeMath")
    ad.operation = "ADD"
    nt.links.new(sp.outputs["X"], ad.inputs[0])
    nt.links.new(sp.outputs["Y"], ad.inputs[1])
    cb = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(ad.outputs[0], cb.inputs["X"])
    nt.links.new(sp.outputs["Z"], cb.inputs["Y"])
    br = nt.nodes.new("ShaderNodeTexBrick")
    br.offset = 0.0
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Brick Width"].default_value = bay
    br.inputs["Row Height"].default_value = floor_h
    br.inputs["Mortar Size"].default_value = floor_h * 0.22
    br.inputs["Mortar Smooth"].default_value = 0.0
    br.inputs["Color1"].default_value = (*glass, 1)
    br.inputs["Color2"].default_value = (*glass, 1)
    br.inputs["Mortar"].default_value = (*wall, 1)
    nt.links.new(cb.outputs[0], br.inputs["Vector"])
    p = node(nt, "ShaderNodeBsdfPrincipled", Roughness=0.35)
    p.inputs["Specular IOR Level"].default_value = 0.5
    nt.links.new(br.outputs["Color"], p.inputs["Base Color"])
    rg = nt.nodes.new("ShaderNodeMapRange")                 # glass shiny, walls matte
    rg.inputs["To Min"].default_value, rg.inputs["To Max"].default_value = 0.08, 0.7
    nt.links.new(br.outputs["Fac"], rg.inputs["Value"])
    nt.links.new(rg.outputs["Result"], p.inputs["Roughness"])
    nt.links.new(p.outputs[0], out.inputs[0])
    return m


FACADES = [facade_mat("FacadeA", (0.82, 0.80, 0.76), (0.16, 0.24, 0.34), 12.0, 9.0),
           facade_mat("FacadeB", (0.55, 0.58, 0.62), (0.20, 0.30, 0.40), 12.0, 14.0),
           facade_mat("FacadeC", (0.72, 0.62, 0.52), (0.12, 0.17, 0.22), 12.0, 7.0),
           facade_mat("FacadeD", (0.90, 0.90, 0.88), (0.25, 0.38, 0.50), 12.5, 11.0)]
hero_facade_m = facade_mat("FacadeHero", (0.86, 0.68, 0.48), (0.10, 0.18, 0.28), 12.5, 8.0)
roof_m, _ = principled("Roof", (0.30, 0.30, 0.31), rough=0.8)
red_m, _ = principled("Red", (0.75, 0.08, 0.06), rough=0.5)
beacon_m, _ = emit_mat("Beacon", (1.0, 0.15, 0.1), 8.0)


# ================================================================= CITY (1 unit = 1 ft)
_gc = np.random.default_rng(5)
puts(obj_from("Ground", [tuple(CO + p) for p in [(-9000, -9000, 0), (9000, -9000, 0), (9000, 9000, 0),
                                                  (-9000, 9000, 0)]], [[0, 1, 2, 3]], ground_m), "city")
HERO_W, HERO_H = 90.0, 500.0
box("HeroTower", tuple(CO + (-HERO_W / 2, -HERO_W / 2, 0)), tuple(CO + (HERO_W / 2, HERO_W / 2, HERO_H)),
    hero_facade_m, "city")
box("HeroCrown", tuple(CO + (-HERO_W / 2 - 2, -HERO_W / 2 - 2, HERO_H - 1)),
    tuple(CO + (HERO_W / 2 + 2, HERO_W / 2 + 2, HERO_H + 4)), roof_m, "city")
box("HeroTop", tuple(CO + (-28, -28, HERO_H + 4)), tuple(CO + (28, 28, HERO_H + 22)), hero_facade_m, "city")
box("HeroMast", tuple(CO + (-1.5, -1.5, HERO_H + 22)), tuple(CO + (1.5, 1.5, HERO_H + 95)), red_m, "city")
_bv, _bf = ico_vf(2)
puts(obj_from("HeroBeacon", _bv * 3.2 + CO + (0, 0, HERO_H + 97), _bf, beacon_m), "city")
BUILDINGS = []                                     # (x, y, h)
for gx in range(-14, 15):
    for gy in range(-6, 26):
        x, y = gx * 170.0, gy * 170.0
        if abs(x) < 200 and abs(y) < 200:
            continue
        if _gc.random() < 0.15:
            continue
        w, d = _gc.uniform(60, 120), _gc.uniform(60, 120)
        far = math.hypot(x, y - 300)
        h = min(470.0, _gc.uniform(110, 230) + _gc.uniform(0, 300) * math.exp(-far / 1200))
        x += _gc.uniform(-20, 20)
        y += _gc.uniform(-20, 20)
        if math.hypot(x + 300, y + 560) < 160:              # keep the hook camera's spot clear
            continue
        mat = FACADES[_gc.integers(len(FACADES))]
        box(f"B{gx}_{gy}", tuple(CO + (x - w / 2, y - d / 2, 0)), tuple(CO + (x + w / 2, y + d / 2, h)), mat, "city")
        box(f"R{gx}_{gy}", tuple(CO + (x - w / 2 + 3, y - d / 2 + 3, h)), tuple(CO + (x + w / 2 - 3, y + d / 2 - 3, h + 3)),
            roof_m, "city")
        BUILDINGS.append((x, y, h))

# the salt surface: a big grid that rises with the level, with dunes
_sx = np.concatenate([np.linspace(-6000, -900, 40), np.linspace(-890, 890, 190)[1:-1], np.linspace(900, 6000, 42)])
_SX, _SY = np.meshgrid(_sx, _sx + 1200)
_SF = [[i * len(_sx) + j, i * len(_sx) + j + 1, (i + 1) * len(_sx) + j + 1, (i + 1) * len(_sx) + j]
       for i in range(len(_sx) - 1) for j in range(len(_sx) - 1)]
_DUNE = (9.0 * np.sin(_SX * 0.011 + 0.7) * np.cos(_SY * 0.009) + 5.0 * np.sin(_SX * 0.031 + _SY * 0.023)
         + 2.2 * np.sin(_SX * 0.09 - _SY * 0.07) + 0.8 * np.sin(_SX * 0.31 + _SY * 0.17))
for bx, by, bh in BUILDINGS + [(0.0, 0.0, 500.0)]:   # drifts piled up against every building
    _DUNE += 10.0 * np.exp(-(((_SX - bx) ** 2 + (_SY - by) ** 2) / 75.0 ** 2))
SALT = Dyn("SaltLayer", np.zeros((_SX.size, 3)), _SF, salt_m, sets=("city",))


def salt_surface(level, tc):
    return level + _DUNE + 1.5 * np.sin(_SX * 0.05 - tc * 1.2) * np.sin(_SY * 0.04 + tc * 0.8)


CUBE_V, CUBE_F = box_vf((-1, -1, -1), (1, 1, 1))
CUBE_TRI = [[a, b, c] for q in CUBE_F for a, b, c in ((q[0], q[1], q[2]), (q[0], q[2], q[3]))]


class Cubes(Dyn):
    """Many small cubes (salt crystals) with their own size, position and tumble."""
    def __init__(self, name, n, mat, sets, seed):
        super().__init__(name, np.zeros((n * 8, 3)), [[k * 8 + a for a in tri] for k in range(n) for tri in CUBE_TRI],
                         mat, sets=sets, smooth=False)
        g = np.random.default_rng(seed)
        self.nc = n
        self.ax = rand_dirs(n, g)
        self.ph = g.uniform(0, 6.28, n)
        self.w = g.uniform(1.0, 4.0, n) * g.choice([-1, 1], n)

    def pose(self, pos, size, t):
        size = np.asarray(size, float) * np.ones(self.nc)
        if not (size > 1e-5).any():
            self.o.hide_render = True
            return
        self.o.hide_render = False
        R = rodrigues(self.ax, self.ph + self.w * t)
        v = np.einsum("kij,vj->kvi", R, CUBE_V) * size[:, None, None] + np.asarray(pos)[:, None, :]
        self.set(v)


# a blizzard of salt crystals falling on the city (periodic in tc, so the loop is seamless)
NFALL = 3000
FALL = Cubes("SaltFall", NFALL, crystal_m, ("city",), 31)
_gf = np.random.default_rng(32)
FALL_XY = np.stack([_gf.uniform(-700, 500, NFALL), _gf.uniform(-700, 500, NFALL)], -1)
FALL_H = 650.0
FALL_V = _gf.uniform(55, 90, NFALL)                     # ft/s down
FALL_PH = _gf.uniform(0, 1, NFALL)
FALL_SIZE = _gf.uniform(0.6, 1.8, NFALL)
WIND = np.array([40.0, 25.0])                           # drift, ft/s

NLENS = 70                                              # the hero crystals blown past the lens on frame 0 / loop
LENS = Cubes("LensCrystals", NLENS, crystal_m, ("city",), 33)
_gl = np.random.default_rng(34)
LENS_PH = _gl.uniform(0, 1, NLENS)
LENS_PER = 1.6
LENS_OFF = np.stack([_gl.uniform(-1, 1, NLENS), _gl.uniform(-1, 1, NLENS)], -1)
LENS_SIZE = _gl.uniform(0.18, 0.55, NLENS)

light("Sun", "SUN", tuple(CO + (-3800, -1200, 1700)), tuple(CO), 4.4, 0.02, (1.0, 0.86, 0.68), ("city",))
bpy.data.lights["Sun"].angle = math.radians(1.0)


def pose_city(t):
    tc, level = T.city_state(t)
    SALT.set(np.stack([_SX, _SY, salt_surface(level, tc)], -1).reshape(-1, 3) + CO)
    # falling crystals: each one cycles from FALL_H above the salt down to the surface
    u = (tc * FALL_V / FALL_H + FALL_PH) % 1.0
    z = level + FALL_H * (1 - u)
    xy = FALL_XY + WIND[None] * (u * FALL_H / FALL_V)[:, None]
    sz = FALL_SIZE * np.clip(u * 10, 0, 1) * np.clip((1 - u) * 20, 0, 1)
    FALL.pose(np.concatenate([xy, z[:, None]], 1) + CO, sz, tc)
    # hero crystals: blown in from upwind, passing just beside the lens
    loc, tgt, _l = T.camera(t)
    cam = np.array(loc) - CO
    look = np.array(tgt) - np.array(loc)
    look /= np.linalg.norm(look)
    src = cam + look * 90.0 + np.array([18.0, 0.0, 6.0])
    a = ((tc / LENS_PER + LENS_PH) % 1.0)
    d = cam - src
    side = np.cross(d / np.linalg.norm(d), [0, 0, 1.0])
    side /= np.linalg.norm(side)
    miss = side[None] * (LENS_OFF[:, :1] * 5 + np.sign(LENS_OFF[:, :1]) * 1.6) + np.array([0, 0, 1.0])[None] * (
        LENS_OFF[:, 1:] * 4 + np.sign(LENS_OFF[:, 1:]) * 1.4)
    pos = src[None] + (d[None] * 1.08 + miss) * a[:, None]
    near = np.linalg.norm(pos - cam[None], axis=1)
    size = LENS_SIZE * np.clip(a * 6, 0, 1) * np.clip((1.0 - a) * 8, 0, 1) * (near > 1.2)
    LENS.pose(pos + CO, size * (T.shot_index(t) != T.S_WIDE), tc)


# ================================================================= DIORAMA (cutaway: mountain -> river -> sea)
XL, XR, YF, YB, ZB = -30.0, 30.0, -8.0, 8.0, -13.0       # block extent
XC = 4.0                                                   # coast


def strata_mat(name):
    """Soil and rock layers on the cut faces, banded by height."""
    m, nt, out = new_mat(name)
    tc = node(nt, "ShaderNodeTexCoord")
    sp = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sp.inputs[0])
    nz = node(nt, "ShaderNodeTexNoise", Scale=0.35, Detail=3.0)
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    ad = nt.nodes.new("ShaderNodeMath")
    ad.operation = "MULTIPLY_ADD"
    nt.links.new(nz.outputs["Fac"], ad.inputs[0])
    ad.inputs[1].default_value = 2.2
    nt.links.new(sp.outputs["Z"], ad.inputs[2])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = -13.0, 22.0
    nt.links.new(ad.outputs[0], mr.inputs["Value"])
    rp = nt.nodes.new("ShaderNodeValToRGB")
    rp.color_ramp.interpolation = "CONSTANT"
    cols = [(0.0, (0.22, 0.13, 0.09)), (0.12, (0.36, 0.22, 0.14)), (0.22, (0.50, 0.33, 0.20)),
            (0.32, (0.42, 0.40, 0.38)), (0.45, (0.58, 0.44, 0.30)), (0.60, (0.47, 0.46, 0.45))]
    rp.color_ramp.elements[0].position, rp.color_ramp.elements[0].color = cols[0][0], (*cols[0][1], 1)
    rp.color_ramp.elements[1].position, rp.color_ramp.elements[1].color = cols[1][0], (*cols[1][1], 1)
    for pos, c in cols[2:]:
        e = rp.color_ramp.elements.new(pos)
        e.color = (*c, 1)
    nt.links.new(mr.outputs["Result"], rp.inputs[0])
    p = node(nt, "ShaderNodeBsdfPrincipled", Roughness=0.9)
    nt.links.new(rp.outputs[0], p.inputs["Base Color"])
    nt.links.new(p.outputs[0], out.inputs[0])
    return m


def land_mat(name):
    """Grass low, bare rock high, by height and slope."""
    m, nt, out = new_mat(name)
    tc = node(nt, "ShaderNodeTexCoord")
    sp = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sp.inputs[0])
    nz = node(nt, "ShaderNodeTexNoise", Scale=0.6, Detail=4.0)
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    ad = nt.nodes.new("ShaderNodeMath")
    ad.operation = "MULTIPLY_ADD"
    nt.links.new(nz.outputs["Fac"], ad.inputs[0])
    ad.inputs[1].default_value = 5.0
    nt.links.new(sp.outputs["Z"], ad.inputs[2])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 5.0, 12.0
    nt.links.new(ad.outputs[0], mr.inputs["Value"])
    mx = nt.nodes.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    mx.inputs[6].default_value = (0.14, 0.34, 0.09, 1)
    mx.inputs[7].default_value = (0.30, 0.28, 0.27, 1)
    nt.links.new(mr.outputs["Result"], mx.inputs[0])
    p = node(nt, "ShaderNodeBsdfPrincipled", Roughness=0.85)
    nt.links.new(mx.outputs[2], p.inputs["Base Color"])
    bp = node(nt, "ShaderNodeBump", Strength=0.35, Distance=0.2)
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], p.inputs["Normal"])
    nt.links.new(p.outputs[0], out.inputs[0])
    return m


def water_mat(name, col=(0.12, 0.55, 0.72), alpha=0.55, wave=0.0):
    """See-through water without refraction (so the salt inside stays readable): tinted glass-like shine + colour."""
    m, nt, out = new_mat(name)
    p = node(nt, "ShaderNodeBsdfPrincipled", Roughness=0.05)
    p.inputs["Base Color"].default_value = (*col, 1)
    p.inputs["Specular IOR Level"].default_value = 0.7
    p.inputs["Emission Color"].default_value = (*col, 1)
    p.inputs["Emission Strength"].default_value = 0.12
    tr = node(nt, "ShaderNodeBsdfTransparent", Color=(*[0.55 + 0.45 * c for c in col], 1))
    mx = node(nt, "ShaderNodeMixShader", Fac=alpha)
    nt.links.new(tr.outputs[0], mx.inputs[1])
    nt.links.new(p.outputs[0], mx.inputs[2])
    if wave:
        tc = node(nt, "ShaderNodeTexCoord")
        mp = nt.nodes.new("ShaderNodeMapping")
        nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        WAVE_LOC.append(mp.inputs["Location"])
        nz = node(nt, "ShaderNodeTexNoise", Scale=0.9, Detail=2.0)
        nt.links.new(mp.outputs[0], nz.inputs["Vector"])
        bp = node(nt, "ShaderNodeBump", Strength=wave, Distance=0.1)
        nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], p.inputs["Normal"])
    nt.links.new(mx.outputs[0], out.inputs[0])
    return m


WAVE_LOC = []
strata_m = strata_mat("Strata")
land_m = land_mat("Land")
sea_m = water_mat("Sea", wave=0.25)
river_m = water_mat("River", col=(0.10, 0.50, 0.95), alpha=0.92, wave=0.5)
seafloor_m, _ = principled("Seafloor", (0.55, 0.47, 0.36), rough=0.9, bump=0.3, bump_scale=0.8)
sediment_m, _ = principled("Sediment", (0.92, 0.88, 0.78), rough=0.85, bump=0.25, bump_scale=1.5)
cloud_m, _cl = principled("Cloud", (0.95, 0.96, 0.98), rough=1.0)
_cl.inputs["Emission Color"].default_value = (0.9, 0.93, 1.0, 1)
_cl.inputs["Emission Strength"].default_value = 0.25
sun_m, _ = emit_mat("SunDisc", (1.0, 0.80, 0.35), 12.0)
vapor_m, VAPOR_A, _ = glow_mat("Vapor", (0.45, 0.75, 1.0), 2.0, alpha=0.6, edge=2.0)
rainstreak_m, _ = emit_mat("RainStreak", (0.55, 0.75, 1.0), 2.0)
plinth_m, _ = principled("Plinth", (0.05, 0.07, 0.10), rough=0.6)


def river_path():
    """The river centre line (x, y) from the spring on the mountain to the coast."""
    s = np.linspace(0, 1, 120)
    x = -16 + (XC + 1.5 + 16) * s
    y = 2.5 * np.sin(s * 5.2 + 0.4) * (1 - 0.6 * s)
    return np.stack([x, y], -1)


RIV = river_path()


def land_base(x, y):
    m = 20.0 * np.exp(-((x + 18) ** 2) / 90.0 - (y - 1.0) ** 2 / 160.0) + 5.0 * np.exp(-((x + 2) ** 2) / 70.0 - (y + 4) ** 2 / 30)
    base = 1.2 + 0.25 * (XC - x) / (XC - XL)
    n = 0.6 * np.sin(x * 0.9 + y * 0.7) * np.cos(y * 0.8 - x * 0.3) + 0.3 * np.sin(x * 2.1 - y * 1.7)
    return base + m + n * (0.3 + m / 20.0)


_rb = land_base(RIV[:, 0], RIV[:, 1])
RIV_BED = np.minimum.accumulate(_rb) - 0.55                # the river bed: always downhill, just below the land


def land_h(x, y):
    """Mountain (peak at x=-18) sloping to the coast, with a shallow river valley."""
    h = land_base(x, y)
    d = np.min(np.hypot(x[..., None] - RIV[None, :, 0], y[..., None] - RIV[None, :, 1]), axis=-1)
    valley = np.exp(-(d / 1.7) ** 2)
    rz = np.interp(x, RIV[:, 0], RIV_BED)
    return np.where(valley > 0.02, h * (1 - valley) + np.minimum(h, rz) * valley, h)


def floor_z(x):
    """Sea floor profile (x >= coast)."""
    return -9.5 + 10.1 * np.exp(-((x - XC) / 6.5) ** 2)


# land block: heightfield top + cut faces down to ZB
_nx, _ny = 150, 40
_lx = np.linspace(XL, XC, _nx)
_ly = np.linspace(YF, YB, _ny)
_LX, _LY = np.meshgrid(_lx, _ly)
_LH = land_h(_LX, _LY)
_lv = np.stack([_LX, _LY, _LH], -1).reshape(-1, 3)
_lf = [[i * _nx + j, i * _nx + j + 1, (i + 1) * _nx + j + 1, (i + 1) * _nx + j] for i in range(_ny - 1) for j in range(_nx - 1)]
puts(obj_from("Land", _lv + DO, _lf, land_m), "dio")


def cut_face(name, xs, ztop, y, mat, zbot=None, flip=False):
    """A vertical face in the XZ plane at y, from zbot (or ZB) up to the given top profile."""
    zb = np.full(len(xs), ZB) if zbot is None else zbot
    v = [(x, y, zb[i]) for i, x in enumerate(xs)] + [(x, y, ztop[i]) for i, x in enumerate(xs)]
    n = len(xs)
    f = [[i, i + 1, n + i + 1, n + i] for i in range(n - 1)]
    if flip:
        f = [q[::-1] for q in f]
    return puts(obj_from(name, np.array(v) + DO, f, mat, smooth=False), "dio")


cut_face("LandFront", _lx, _LH[0], YF, strata_m)
cut_face("LandBack", _lx, _LH[-1], YB, strata_m, flip=True)
_ly2 = _ly
puts(obj_from("LandLeft", np.array([(XL, y, ZB) for y in _ly2] + [(XL, y, h) for y, h in zip(_ly2, _LH[:, 0])]) + DO,
              [[i + 1, i, _ny + i, _ny + i + 1] for i in range(_ny - 1)], strata_m, smooth=False), "dio")
# sea floor block (under the water) and the water body
_sxs = np.linspace(XC, XR, 80)
_FZ = floor_z(_sxs)
_fv = np.array([(x, y, z) for y in (YF, YB) for x, z in zip(_sxs, _FZ)])
_nf = len(_sxs)
puts(obj_from("SeaFloor", _fv + DO, [[i, i + 1, _nf + i + 1, _nf + i] for i in range(_nf - 1)], seafloor_m), "dio")
cut_face("FloorFront", _sxs, _FZ, YF, strata_m)
cut_face("FloorBack", _sxs, _FZ, YB, strata_m, flip=True)
puts(obj_from("FloorRight", np.array([(XR, YF, ZB), (XR, YB, ZB), (XR, YB, _FZ[-1]), (XR, YF, _FZ[-1])]) + DO,
              [[0, 1, 2, 3]], strata_m, smooth=False), "dio")
box("Plinth", tuple(DO + (XL - 1.5, YF - 1.5, ZB - 2.5)), tuple(DO + (XR + 1.5, YB + 1.5, ZB)), plinth_m, "dio")

# water: top surface + front/back/right faces down to the floor profile (closed enough to read as a tank of sea)
_wx = np.linspace(XC - 0.4, XR, 120)
_wy = np.linspace(YF, YB, 34)
_WX, _WY = np.meshgrid(_wx, _wy)
SEA_TOP = Dyn("SeaTop", np.zeros((_WX.size, 3)),
              [[i * len(_wx) + j, i * len(_wx) + j + 1, (i + 1) * len(_wx) + j + 1, (i + 1) * len(_wx) + j]
               for i in range(len(_wy) - 1) for j in range(len(_wx) - 1)], sea_m, sets=("dio",))
cut_face("SeaFront", _wx, np.zeros(len(_wx)), YF - 0.01, sea_m, zbot=floor_z(_wx) + 0.02)
cut_face("SeaBack", _wx, np.zeros(len(_wx)), YB + 0.01, sea_m, zbot=floor_z(_wx) + 0.02, flip=True)


def sea_level_z(x, y, t):
    return 0.06 * np.sin(x * 1.3 + t * 2.0) + 0.05 * np.sin(y * 1.7 - t * 1.6 + x * 0.4)


# sediment layer on the sea floor (grows in the balance shot)
_sdx = np.linspace(XC + 3.0, XR, 70)
SED = Dyn("Sediment", np.zeros((len(_sdx) * 4, 3)),
          [[i, i + 1, len(_sdx) + i + 1, len(_sdx) + i] for i in range(len(_sdx) - 1)]
          + [[2 * len(_sdx) + i, 2 * len(_sdx) + i + 1, 3 * len(_sdx) + i + 1, 3 * len(_sdx) + i] for i in range(len(_sdx) - 1)]
          + [[i + 1, i, 2 * len(_sdx) + i, 2 * len(_sdx) + i + 1] for i in range(len(_sdx) - 1)],
          sediment_m, sets=("dio",), smooth=False)


def pose_sediment(th):
    z0 = floor_z(_sdx) + 0.01
    z1 = z0 + th * np.clip((_sdx - XC - 3.0) / 3.0, 0, 1)
    v = np.concatenate([np.stack([_sdx, np.full(len(_sdx), YF - 0.02), z1], -1),
                        np.stack([_sdx, np.full(len(_sdx), YB), z1], -1),
                        np.stack([_sdx, np.full(len(_sdx), YF - 0.02), z0], -1),
                        np.stack([_sdx, np.full(len(_sdx), YF - 0.02), z1], -1)])
    v[len(_sdx):2 * len(_sdx), 2] = z1
    SED.set(v + DO)
    SED.o.hide_render = th < 1e-3


# river ribbon (water surface along the valley)
_rw = np.linspace(-1, 1, 6)
_rv0 = []
for i in range(len(RIV)):
    d = RIV[min(i + 1, len(RIV) - 1)] - RIV[max(i - 1, 0)]
    nrm = np.array([-d[1], d[0]]) / (np.linalg.norm(d) + 1e-9)
    for w in _rw:
        x, y = RIV[i] + nrm * w * 0.8
        _rv0.append((x, y, float(RIV_BED[i]) + 0.42))
_rv0 = np.array(_rv0)
_rv0[:, 2] = np.minimum(_rv0[:, 2], np.repeat([_rv0[i * 6:(i + 1) * 6, 2].min() for i in range(len(RIV))], 6))
_rv0[:, 2] = np.maximum(_rv0[:, 2], 0.05)
puts(obj_from("River", _rv0 + DO, [[i * 6 + j, i * 6 + j + 1, (i + 1) * 6 + j + 1, (i + 1) * 6 + j]
                                    for i in range(len(RIV) - 1) for j in range(5)], river_m), "dio")
RIV_Z = _rv0.reshape(len(RIV), 6, 3)[:, :, 2].mean(1)

# sun and clouds
_sv, _sf = uv_vf(32, 16)
SUN_O = puts(obj_from("Sun", _sv * 1.4, _sf, sun_m), "dio")
no_shadow(SUN_O)
_cg = np.random.default_rng(8)


def cloud_obj(name, centre, n, spread):
    vs, fs = [], []
    iv, ifc = ico_vf(3)
    for k in range(n):
        c = np.array(centre) + _cg.normal(0, 1, 3) * np.array(spread)
        r = _cg.uniform(1.0, 2.0)
        fs += [[len(vs) + a for a in tri] for tri in ifc]
        vs += list(iv * r * np.array([1.2, 1.0, 0.8]) + c)
    return puts(obj_from(name, np.array(vs) + DO, fs, cloud_m), "dio")


CLOUD_A = cloud_obj("CloudA", (-15, 1, 27), 9, (2.6, 1.6, 0.6))
CLOUD_B = cloud_obj("CloudB", (16, 2, 29), 7, (2.2, 1.4, 0.5))
CLOUD_A0 = np.array(CLOUD_A.location)
CLOUD_B0 = np.array(CLOUD_B.location)

# rain streaks from cloud A onto the mountain
NRAIN = 240
_gr = np.random.default_rng(12)
RAIN_XY = np.stack([_gr.uniform(-21, -9, NRAIN), _gr.uniform(-3, 5, NRAIN)], -1)
RAIN_PH = _gr.uniform(0, 1, NRAIN)
RAIN = Dyn("Rain", np.zeros((NRAIN * 8, 3)), [[k * 8 + a for a in q] for k in range(NRAIN) for q in CUBE_F],
           rainstreak_m, sets=("dio",), smooth=False)
no_shadow(RAIN.o)
RAIN_TOP = 25.0


def pose_rain(t, on):
    if on <= 0:
        RAIN.o.hide_render = True
        return
    RAIN.o.hide_render = False
    ground = land_h(RAIN_XY[:, 0], RAIN_XY[:, 1])
    a = (t * 1.6 + RAIN_PH) % 1.0
    z = RAIN_TOP - (RAIN_TOP - ground) * a
    sz = np.array([0.016, 0.016, 0.2]) * on
    v = CUBE_V[None] * sz[None, None] + np.stack([RAIN_XY[:, 0], RAIN_XY[:, 1], z], -1)[:, None, :]
    RAIN.set(v + DO)


# dissolved salt: cubes inside the sea, along the river, sinking to the floor; vapour rising
NION = 1100
_gi = np.random.default_rng(21)
_ix = XC + 1.0 + (XR - XC - 1.6) * _gi.random(NION * 3)
_iy = _gi.uniform(YF + 0.4, YB - 0.6, NION * 3)
_iz = _gi.uniform(-9.4, -0.35, NION * 3)
_ok = _iz > floor_z(_ix) + 0.35
ION_P = np.stack([_ix, _iy, _iz], -1)[_ok][:NION]
_front = np.argsort(ION_P[:, 1])                               # the ones nearest the cut face appear first
ION_ORDER = np.empty(NION, int)
ION_ORDER[_front] = np.arange(NION)
ION_RANK = (ION_ORDER + _gi.integers(0, 120, NION)).argsort().argsort() / NION   # appear front-first, mixed a bit
ION_PH = _gi.uniform(0, 6.28, (NION, 3))
IONS = Cubes("SeaSalt", NION, ion_m, ("dio",), 22)
no_shadow(IONS.o)

NRIV = 26
RIV_IONS = Cubes("RiverSalt", NRIV, ion_m, ("dio",), 23)
no_shadow(RIV_IONS.o)
RIV_PH = np.random.default_rng(24).uniform(0, 1, NRIV)

NVAP = 140
_gv = np.random.default_rng(25)
VAP_XY = np.stack([_gv.uniform(XC + 3, XR - 1, NVAP), _gv.uniform(YF + 1, YB - 1, NVAP)], -1)
VAP_PH = _gv.uniform(0, 1, NVAP)
VAP = BubbleSet("Vapor", NVAP, vapor_m, ("dio",), sub=2)
no_shadow(VAP.o)

light("DioKey", "AREA", tuple(DO + (-25, -45, 45)), tuple(DO + (0, 0, 0)), 42000.0, 25.0, (1.0, 0.95, 0.88), ("dio",))
no_glossy(light("DioFill", "AREA", tuple(DO + (35, -40, 10)), tuple(DO + (5, 0, -3)), 16000.0, 30.0, (0.75, 0.85, 1.0),
                ("dio",)))
light("DioRim", "AREA", tuple(DO + (10, 45, 30)), tuple(DO + (0, 0, 2)), 30000.0, 30.0, (1.0, 0.85, 0.65), ("dio",))


def river_xyz(s):
    s = np.clip(s, 0, 1) * (len(RIV) - 1)
    x = np.interp(s, np.arange(len(RIV)), RIV[:, 0])
    y = np.interp(s, np.arange(len(RIV)), RIV[:, 1])
    z = np.interp(s, np.arange(len(RIV)), RIV_Z) + 0.08
    return np.stack([x, y, z], -1)


def pose_dio(t):
    i = T.shot_index(t)
    st = T.dio_state(t)
    for loc in WAVE_LOC:
        loc.default_value = (t * 0.4, t * 0.15, t * 0.2)
    SEA_TOP.set(np.stack([_WX, _WY, sea_level_z(_WX, _WY, t)], -1).reshape(-1, 3) + DO)
    # sun (sweeps fast in the time-lapse) and drifting clouds
    sa = st["sun"]
    SUN_O.location = tuple(DO + (24 * math.cos(sa), 6.0, 10 + 18 * math.sin(sa)))
    CLOUD_A.location = tuple(CLOUD_A0 + (st["cloud"] * 1.0, 0, 0))
    CLOUD_B.location = tuple(CLOUD_B0 + (-st["cloud"] * 0.8, 0, 0))
    pose_rain(t, st["rain"])
    # sea salt: the first n (front first) are visible; they drift; some sink into the floor in the balance shot
    n_vis = st["salt"]
    vis = ION_RANK < n_vis
    p = ION_P + 0.25 * np.sin(ION_PH + t * np.array([0.7, 0.5, 0.6]))
    sz = np.where(vis, 0.13, 0.0)
    sk = st["sink"]
    if sk is not None:                                          # a share of the cubes settle and disappear into the sediment
        k = (ION_RANK * 7.0) % 1.0 < 0.12
        a = ((sk * 0.45 + ION_RANK * 5.0) % 1.0)
        fz = floor_z(p[:, 0]) + st["sed"]
        p[k, 2] = p[k, 2] + (fz[k] - p[k, 2]) * a[k] ** 1.5
        sz = np.where(k, sz * np.clip((1 - a) * 5, 0, 1), sz)
    IONS.pose(p + DO, sz, t)
    # river salt: few, tiny, carried along to the sea
    if st["riv"] > 0:
        s = (t * 0.075 + RIV_PH) % 1.0
        pos = river_xyz(s)
        pos[:, 1] += 0.25 * np.sin(RIV_PH * 40 + t * 2)
        RIV_IONS.pose(pos + DO, 0.12 * st["riv"] * np.clip((1 - s) * 12, 0, 1), t)
    else:
        RIV_IONS.pose(np.zeros((NRIV, 3)), 0.0, t)
    # vapour: pure water rises out of the sea toward cloud B
    if st["vap"] > 0:
        a = (t * 0.35 + VAP_PH) % 1.0
        x = VAP_XY[:, 0] + (16 - VAP_XY[:, 0]) * a ** 2 * 0.6
        z = 0.2 + 27 * a
        y = VAP_XY[:, 1] * (1 - 0.5 * a)
        r = 0.22 * st["vap"] * np.clip(a * 8, 0, 1) * np.clip((1 - a) * 4, 0, 1)
        VAP.pose(np.stack([x, y, z], -1) + DO, r)
    else:
        VAP.pose(np.zeros((NVAP, 3)), np.zeros(NVAP))
    pose_sediment(st["sed"])


# ================================================================= ROCK (macro: rain dissolves a granite boulder)
def granite_mat(name):
    """Speckled granite (grey, pink feldspar, black mica) that turns darker and glossier as it gets wet."""
    m, nt, out = new_mat(name)
    tc = node(nt, "ShaderNodeTexCoord")
    vo = nt.nodes.new("ShaderNodeTexVoronoi")
    vo.inputs["Scale"].default_value = 11.0
    nt.links.new(tc.outputs["Object"], vo.inputs["Vector"])
    rp = nt.nodes.new("ShaderNodeValToRGB")
    rp.color_ramp.interpolation = "CONSTANT"
    rp.color_ramp.elements[0].position, rp.color_ramp.elements[0].color = 0.0, (0.10, 0.10, 0.11, 1)
    rp.color_ramp.elements[1].position, rp.color_ramp.elements[1].color = 0.12, (0.33, 0.32, 0.31, 1)
    e = rp.color_ramp.elements.new(0.55)
    e.color = (0.42, 0.30, 0.27, 1)
    e = rp.color_ramp.elements.new(0.80)
    e.color = (0.50, 0.49, 0.48, 1)
    nt.links.new(vo.outputs["Color"], rp.inputs[0])
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(vo.outputs["Color"], sep.inputs[0])
    nt.links.new(sep.outputs[0], rp.inputs[0])
    wet = nt.nodes.new("ShaderNodeValue")
    wet.outputs[0].default_value = 0.0
    dark = nt.nodes.new("ShaderNodeMix")
    dark.data_type = "RGBA"
    dark.blend_type = "MULTIPLY"
    dark.inputs[7].default_value = (0.55, 0.55, 0.58, 1)
    nt.links.new(wet.outputs[0], dark.inputs[0])
    nt.links.new(rp.outputs[0], dark.inputs[6])
    p = node(nt, "ShaderNodeBsdfPrincipled", Roughness=0.7)
    nt.links.new(dark.outputs[2], p.inputs["Base Color"])
    rr = nt.nodes.new("ShaderNodeMapRange")
    rr.inputs["To Min"].default_value, rr.inputs["To Max"].default_value = 0.65, 0.32
    nt.links.new(wet.outputs[0], rr.inputs["Value"])
    nt.links.new(rr.outputs["Result"], p.inputs["Roughness"])
    nz = node(nt, "ShaderNodeTexNoise", Scale=3.0, Detail=6.0)
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    bp = node(nt, "ShaderNodeBump", Strength=0.5, Distance=0.05)
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], p.inputs["Normal"])
    nt.links.new(p.outputs[0], out.inputs[0])
    return m, wet.outputs[0]


granite_m, ROCK_WET = granite_mat("Granite")
drop_m, _dp = principled("RainDrop", (0.85, 0.93, 1.0), rough=0.02)
_dp.inputs["Transmission Weight"].default_value = 1.0
_dp.inputs["IOR"].default_value = 1.33
_dp.inputs["Emission Color"].default_value = (0.6, 0.8, 1.0, 1)
_dp.inputs["Emission Strength"].default_value = 0.6
film_m = water_mat("WaterFilm", col=(0.35, 0.6, 0.8), alpha=0.35, wave=0.8)


def rock_h(x, y):
    """A rounded boulder top, sloping down toward -y (and the camera), with cracks and grain."""
    h = 6.0 - 0.012 * (x * x) - 0.006 * (y - 6) ** 2 * (y > 6) - 0.25 * (6 - y) * (y < 6) * 0.35
    h = h + 0.35 * np.sin(x * 0.7 + y * 0.4) * np.cos(y * 0.9) + 0.12 * np.sin(x * 2.3 - y * 1.9)
    crack = np.abs(np.sin(x * 0.45 + 0.6 * np.sin(y * 0.5)) )
    h = h - 0.35 * np.exp(-(crack / 0.05) ** 2)
    return h


_rx = np.linspace(-22, 22, 260)
_ry = np.linspace(-14, 20, 200)
_RX, _RY = np.meshgrid(_rx, _ry)
_RH = rock_h(_RX, _RY)
puts(obj_from("Boulder", np.stack([_RX, _RY, _RH], -1).reshape(-1, 3) + RO,
              [[i * len(_rx) + j, i * len(_rx) + j + 1, (i + 1) * len(_rx) + j + 1, (i + 1) * len(_rx) + j]
               for i in range(len(_ry) - 1) for j in range(len(_rx) - 1)], granite_m), "rock")
light("RockKey", "AREA", tuple(RO + (-18, -10, 30)), tuple(RO + (0, 2, 4)), 18000.0, 14.0, (1.0, 0.93, 0.85), ("rock",))
light("RockRim", "AREA", tuple(RO + (14, 30, 14)), tuple(RO + (0, 2, 4)), 22000.0, 16.0, (0.6, 0.78, 1.0), ("rock",))
no_glossy(light("RockFill", "AREA", tuple(RO + (16, -26, 8)), tuple(RO + (0, 0, 4)), 5000.0, 20.0, (0.8, 0.88, 1.0),
                ("rock",)))

NDROP = 40
_gd = np.random.default_rng(41)
DROP_XY = np.stack([_gd.uniform(-7, 7, NDROP), _gd.uniform(-4, 8, NDROP)], -1)
DROP_XY[0] = (0.0, 1.0)                                         # the hero drop, centre of frame
DROP_T = T.T_RAIN0 + np.sort(_gd.uniform(0, 1, NDROP)) * (T.ROCK_T1 - T.T_RAIN0 - 0.4)
DROP_T[0] = T.T_HERODROP
DROP_Z = rock_h(DROP_XY[:, 0], DROP_XY[:, 1])
DROPS = BubbleSet("RainDrops", NDROP, drop_m, ("rock",), sub=3)
NSPL = 6
SPLASH = BubbleSet("Splash", NDROP * NSPL, drop_m, ("rock",), sub=1)
_spd_dir = rand_dirs(NDROP * NSPL, _gd)
_spd_dir[:, 2] = np.abs(_spd_dir[:, 2]) + 0.6
NFREE = 4                                                       # salt cubes freed by each drop
FREE = Cubes("FreedSalt", NDROP * NFREE, ionhot_m, ("rock",), 42)
no_shadow(FREE.o)
FREE_OFF = _gd.normal(0, 0.35, (NDROP * NFREE, 2))
FREE_DEL = _gd.uniform(0.15, 0.55, NDROP * NFREE)
FREE_DEL[:NFREE] = T.T_FREE_HERO - T.T_HERODROP + np.array([0.0, 0.05, 0.1, 0.15])
PITS = BubbleSet("WetSpots", NDROP, film_m, ("rock",), sub=3)   # thin water discs where drops landed


def pose_rock(t):
    ROCK_WET.default_value = T.clamp((t - T.T_RAIN0) / 2.0) * 0.6
    fall = 30.0                                                 # units/s
    pos = np.zeros((NDROP, 3))
    rad = np.zeros(NDROP)
    a = t - DROP_T
    pre = (a < 0) & (a > -1.2)
    pos[:, :2] = DROP_XY
    pos[:, 2] = DROP_Z + 0.35 - fall * np.minimum(a, 0)
    rad[pre] = 0.38
    rad[0] = 0.5 if pre[0] else 0.0
    DROPS.pose(pos + RO, rad)
    DROPS.set(DROPS.bv[None] * (rad[:, None, None] * np.array([1.0, 1.0, 1.35])) + (pos + RO)[:, None, :])
    sp = np.zeros((NDROP * NSPL, 3))
    sr = np.zeros(NDROP * NSPL)
    ak = np.repeat(a, NSPL)
    on = (ak > 0) & (ak < 0.5)
    base = np.repeat(np.stack([DROP_XY[:, 0], DROP_XY[:, 1], DROP_Z + 0.1], -1), NSPL, 0)
    sp = base + _spd_dir * 9.0 * ak[:, None] - np.array([0, 0, 1.0]) * 40 * ak[:, None] ** 2
    sr[on] = 0.07 * (1 - ak[on] / 0.5)
    SPLASH.pose(sp + RO, sr)
    # wet spots spread where the drops landed
    wr = np.where(a > 0, np.minimum(1.6, 0.4 + 3.0 * np.sqrt(np.maximum(a, 0))), 0.0)
    wp = np.stack([DROP_XY[:, 0], DROP_XY[:, 1], DROP_Z + 0.02], -1)
    PITS.set(PITS.bv[None] * (wr[:, None, None] * np.array([1.0, 1.0, 0.03])) + (wp + RO)[:, None, :])
    PITS.o.hide_render = True
    # freed salt: pops out of the rock where the drop landed, then rides the trickle downhill (toward -y)
    fa = np.repeat(a, NFREE) - FREE_DEL
    fp = np.repeat(np.stack([DROP_XY[:, 0], DROP_XY[:, 1]], -1), NFREE, 0) + FREE_OFF
    slide = np.maximum(fa - 0.25, 0) ** 1.4 * 3.2
    x = fp[:, 0] + 0.3 * np.sin(fa * 3 + FREE_OFF[:, 0] * 9)
    y = fp[:, 1] - slide
    z = rock_h(x, y) + 0.12 + 0.25 * np.exp(-((fa - 0.12) / 0.1) ** 2)
    sz = np.where(fa > 0, 0.13 * np.clip(fa * 6, 0, 1), 0.0)
    sz[:NFREE] *= 1.8                                           # the hero drop's salt
    FREE.pose(np.stack([x, y, z], -1) + RO, sz, t)


# ================================================================= JUG (1 unit = 1 inch): a gallon of seawater, ½ cup salt
wood_m, _ = principled("Wood", (0.42, 0.27, 0.16), rough=0.45, bump=0.15, bump_scale=0.6)
tile_m = facade_mat("Tiles", (0.85, 0.86, 0.84), (0.62, 0.74, 0.78), 3.0, 6.0)
jugplastic_m, _jp = principled("JugPlastic", (0.93, 0.95, 0.96), rough=0.18)
_jp.inputs["Transmission Weight"].default_value = 0.92
_jp.inputs["IOR"].default_value = 1.15
seawater_m = water_mat("SeaWater", col=(0.10, 0.50, 0.62), alpha=0.6, wave=0.0)
cupglass_m = water_mat("CupGlass", col=(0.85, 0.92, 0.95), alpha=0.18)
cupsalt_m = salt_mat("CupSalt", 6.0, 0.4)
mark_m, _ = principled("CupMark", (0.8, 0.1, 0.06), rough=0.4)

box("Counter", tuple(JO + (-40, -14, -2)), tuple(JO + (40, 14, 0)), wood_m, "jug")
puts(obj_from("Backsplash", np.array([(-60, 14, -2), (60, 14, -2), (60, 14, 40), (-60, 14, 40)]) + JO, [[0, 1, 2, 3]],
              tile_m), "jug")


def lathe(name, prof, mat, seg=56, centre=(0, 0, 0)):
    v, f = lathe_vf(prof, seg)
    return puts(obj_from(name, v + JO + centre, f, mat), "jug")


def lathe_vf(prof, seg=56):
    prof = np.asarray(prof, float)
    a = np.linspace(0, 2 * np.pi, seg, endpoint=False)
    v = np.stack([prof[:, 0][:, None] * np.cos(a)[None], prof[:, 0][:, None] * np.sin(a)[None],
                  np.repeat(prof[:, 1][:, None], seg, 1)], -1).reshape(-1, 3)
    f = [[i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k]
         for i in range(len(prof) - 1) for k in range(seg)]
    return v, f


JUG_C = np.array([-5.5, 0.0, 0.0])
_jprof = [(0.01, 0.0), (2.9, 0.0), (3.05, 0.3), (3.1, 6.5), (3.0, 8.5), (2.3, 10.0), (0.95, 11.1), (0.75, 11.4),
          (0.75, 12.3), (0.01, 12.3)]
lathe("Jug", _jprof, jugplastic_m, centre=JUG_C)
lathe("JugWater", [(0.01, 0.15), (2.82, 0.15), (2.92, 0.4), (2.96, 6.5), (2.86, 8.5), (2.2, 9.7), (0.01, 9.7)],
      seawater_m, centre=JUG_C)
lathe("JugCap", [(0.01, 12.2), (0.85, 12.2), (0.85, 12.9), (0.01, 12.9)], red_m, centre=JUG_C)
_hp = np.array([(2.6 + 1.6 * math.sin(a), 0.0, 8.8 + 1.6 * math.cos(a)) for a in np.linspace(-0.3, math.pi + 0.3, 20)])
_hl = Line("JugHandle", 20, jugplastic_m, ("jug",), seg=10)
_hl.set(_hp + JO + JUG_C + (0.2, 0, 0), 0.38)
CUP_C = np.array([3.8, -3.5, 0.0])
CUP_R, CUP_H = 1.85, 2.6                                      # a 1-cup glass measure (inner r 1.73 in)
lathe("Cup", [(0.01, 0.0), (CUP_R - 0.1, 0.0), (CUP_R, 0.15), (CUP_R + 0.12, CUP_H), (CUP_R - 0.02, CUP_H),
              (CUP_R - 0.12, 0.25), (0.01, 0.25)], cupglass_m, centre=CUP_C)
for lab_, zz in (("Half", T.CUP_HALF_Z), ("Full", T.CUP_FULL_Z)):
    lathe(f"Mark{lab_}", [(CUP_R + 0.06, zz - 0.04), (CUP_R + 0.075, zz - 0.04), (CUP_R + 0.075, zz + 0.04),
                         (CUP_R + 0.06, zz + 0.04)], mark_m, seg=40, centre=CUP_C)
CUP_SALT = Dyn("CupSalt", np.zeros((3 * 48, 3)), [[i * 48 + k, i * 48 + (k + 1) % 48, (i + 1) * 48 + (k + 1) % 48,
                                                   (i + 1) * 48 + k] for i in range(2) for k in range(48)],
               cupsalt_m, sets=("jug",))
POUR = Line("SaltPour", 30, cupsalt_m, ("jug",), seg=10)
light("JugKey", "AREA", tuple(JO + (-20, -30, 30)), tuple(JO + (0, 0, 5)), 2600.0, 18.0, (1.0, 0.92, 0.82), ("jug",))
light("JugRim", "AREA", tuple(JO + (18, 20, 22)), tuple(JO + (0, 0, 6)), 1800.0, 14.0, (0.85, 0.9, 1.0), ("jug",))
no_glossy(light("JugFill", "AREA", tuple(JO + (20, -30, 8)), tuple(JO + (0, 0, 5)), 700.0, 20.0, (1.0, 0.95, 0.9),
                ("jug",)))


def pose_jug(t):
    fill = T.cup_fill(t)                                       # salt height in the cup (inches)
    a = np.linspace(0, 2 * np.pi, 48, endpoint=False)
    r = CUP_R - 0.14
    z = 0.26 + fill
    mound = 0.25 * min(1.0, fill / 1.0)
    v = np.concatenate([np.stack([np.full(48, 0.01) + r * 0.0, np.zeros(48), np.full(48, 0.26)], -1) * 0 + (0, 0, 0.26),
                        np.stack([r * np.cos(a), r * np.sin(a), np.full(48, 0.26)], -1),
                        np.stack([r * np.cos(a), r * np.sin(a), np.full(48, z)], -1)])
    v = np.concatenate([np.stack([r * np.cos(a), r * np.sin(a), np.full(48, 0.26)], -1),
                        np.stack([r * np.cos(a), r * np.sin(a), np.full(48, z)], -1),
                        np.stack([0.02 * np.cos(a), 0.02 * np.sin(a), np.full(48, z + mound)], -1)])
    CUP_SALT.set(v + JO + CUP_C)
    CUP_SALT.o.hide_render = fill < 0.02
    if T.pouring(t):
        top = 0.26 + fill + mound
        pts = np.stack([np.full(30, 0.15) + 0.05 * np.sin(np.linspace(0, 6, 30) + t * 20), np.zeros(30),
                        np.linspace(top, 16, 30)], -1)
        POUR.set(pts + JO + CUP_C, 0.11 + 0.02 * np.sin(np.linspace(0, 9, 30) + t * 30))
    else:
        POUR.hide()


# ================================================================= per-frame pose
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
    {"city": pose_city, "dio": pose_dio, "rock": pose_rock, "jug": pose_jug}[s](t)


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
