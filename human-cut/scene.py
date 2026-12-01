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


# ================================================================= level content (mesh levels), in level units
CONTENT = {}


def new_coll(key):
    c = bpy.data.collections.new("C_" + key)
    CONTENT[key] = c
    return c


SKIN = (0.90, 0.62, 0.46)
MUSCLE = (0.72, 0.16, 0.17)
FAT = (0.98, 0.86, 0.50)
BONE = (0.95, 0.91, 0.80)
MARROW_Y = (0.95, 0.70, 0.35)
MARROW_R = (0.70, 0.12, 0.15)


def build_human():
    c = new_coll("human")
    skin = solid("Skin", SKIN, 0.55, cap=MUSCLE, sss=0.08)
    shirt = solid("Shirt", (0.16, 0.42, 0.85), 0.7, cap=(0.12, 0.30, 0.62))
    shorts = solid("Shorts", (0.22, 0.24, 0.30), 0.75, cap=(0.15, 0.16, 0.2))
    shoe = solid("Shoe", (0.95, 0.95, 0.96), 0.5, cap=(0.8, 0.8, 0.8))
    sole = solid("Sole", (0.85, 0.22, 0.18), 0.5, cap=(0.6, 0.15, 0.12))
    hair = solid("Hair", (0.30, 0.20, 0.13), 0.6, cap=(0.22, 0.15, 0.1))
    eye = solid("Eye", (0.03, 0.03, 0.04), 0.2, cap=(0.03, 0.03, 0.04))
    bone = solid("BoneH", BONE, 0.5, cap=BONE)
    marrow = solid("MarrowH", MARROW_R, 0.5, cap=MARROW_R)
    heart = solid("Heart", (0.65, 0.08, 0.10), 0.4, cap=(0.55, 0.06, 0.08))
    lung = solid("Lung", (0.95, 0.60, 0.62), 0.6, cap=(0.90, 0.52, 0.56))
    brain = solid("Brain", (0.94, 0.70, 0.72), 0.6, cap=(0.92, 0.66, 0.68))
    gut = solid("Gut", (0.92, 0.55, 0.45), 0.6, cap=(0.85, 0.45, 0.38))
    zf = -0.5
    H = lambda z: zf + z                                       # noqa: E731  heights from the floor
    ellipsoid("Head", (0, 0, H(0.84)), (0.082, 0.082, 0.09), skin, c)
    ellipsoid("HairCap", (0, 0.008, H(0.865)), (0.086, 0.086, 0.075), hair, c, sph=SPH, power=1.0)
    for sx in (-1, 1):
        ellipsoid(f"Eye{sx}", (sx * 0.03, -0.074, H(0.85)), (0.011, 0.006, 0.014), eye, c, sph=SPH_S)
        ellipsoid(f"Ear{sx}", (sx * 0.082, 0, H(0.84)), (0.012, 0.02, 0.025), skin, c, sph=SPH_S)
    arc = [(0.024 * math.cos(a_), -0.077 + 0.006 * math.sin(a_) ** 2, H(0.818) - 0.012 * math.sin(a_))
           for a_ in np.linspace(0.35, math.pi - 0.35, 24)]
    tube_path("Smile", arc, 0.0045, eye, c, seg=8)
    capsule("Neck", (0, 0, H(0.70)), (0, 0, H(0.76)), 0.032, skin, c)
    rbox("Torso", (0, 0, H(0.56)), (0.30, 0.16, 0.30), shirt, c, power=0.45)
    rbox("Pelvis", (0, 0, H(0.42)), (0.26, 0.15, 0.12), shorts, c, power=0.45)
    for sx in (-1, 1):
        capsule(f"Thigh{sx}", (sx * 0.065, 0, H(0.40)), (sx * 0.062, 0, H(0.22)), 0.062, skin, c)
        capsule(f"ShortLeg{sx}", (sx * 0.066, 0, H(0.42)), (sx * 0.064, 0, H(0.30)), 0.068, shorts, c)
        capsule(f"Shin{sx}", (sx * 0.062, 0, H(0.22)), (sx * 0.06, 0, H(0.05)), 0.046, skin, c)
        rbox(f"Shoe{sx}", (sx * 0.06, -0.025, H(0.03)), (0.075, 0.15, 0.055), shoe, c, power=0.5)
        rbox(f"Sole{sx}", (sx * 0.06, -0.025, H(0.006)), (0.078, 0.152, 0.014), sole, c, power=0.4)
        capsule(f"UArm{sx}", (sx * 0.175, 0, H(0.67)), (sx * 0.20, 0, H(0.50)), 0.036, skin, c)
        capsule(f"Sleeve{sx}", (sx * 0.172, 0, H(0.68)), (sx * 0.19, 0, H(0.59)), 0.044, shirt, c)
        capsule(f"FArm{sx}", (sx * 0.20, 0, H(0.50)), (sx * 0.215, -0.01, H(0.35)), 0.03, skin, c)
        ellipsoid(f"Hand{sx}", (sx * 0.218, -0.012, H(0.32)), (0.024, 0.03, 0.04), skin, c)
        # skeleton and marrow
        capsule(f"Femur{sx}", (sx * 0.065, 0, H(0.40)), (sx * 0.062, 0, H(0.22)), 0.022, bone, c)
        capsule(f"FemurM{sx}", (sx * 0.065, 0, H(0.38)), (sx * 0.062, 0, H(0.24)), 0.011, marrow, c)
        capsule(f"Tibia{sx}", (sx * 0.062, 0, H(0.21)), (sx * 0.06, 0, H(0.06)), 0.017, bone, c)
        capsule(f"Humerus{sx}", (sx * 0.175, 0, H(0.66)), (sx * 0.20, 0, H(0.51)), 0.013, bone, c)
        capsule(f"Radius{sx}", (sx * 0.20, 0, H(0.49)), (sx * 0.214, -0.01, H(0.36)), 0.01, bone, c)
        ellipsoid(f"Lung{sx}", (sx * 0.06, 0.005, H(0.60)), (0.05, 0.05, 0.085), lung, c)
    ellipsoid("Skull", (0, 0, H(0.845)), (0.068, 0.068, 0.075), bone, c)
    ellipsoid("Brain", (0, 0.004, H(0.86)), (0.058, 0.058, 0.055), brain, c)
    for k in range(14):
        z = H(0.44 + 0.024 * k)
        cylinder(f"Vert{k}", (0, 0.045, z), (0, 0.045, z + 0.017), 0.016, bone, c, seg=24)
    ellipsoid("Heart", (-0.02, -0.02, H(0.57)), (0.032, 0.03, 0.038), heart, c)
    ellipsoid("Gut", (0, -0.01, H(0.47)), (0.08, 0.05, 0.05), gut, c)
    rbox("Hips", (0, 0.01, H(0.42)), (0.17, 0.08, 0.06), bone, c, power=0.5)
    for o in c.objects:                                          # designer-toy proportions: wider, a bit taller
        v = np.empty(len(o.data.vertices) * 3)
        o.data.vertices.foreach_get("co", v)
        v = v.reshape(-1, 3)
        v[:, 0] *= 1.45
        v[:, 1] *= 1.45
        v[:, 2] = -0.5 + (v[:, 2] + 0.5) * 1.03
        o.data.vertices.foreach_set("co", v.ravel())
        o.data.update()
    return c


def build_thigh():
    c = new_coll("thigh")
    skin = solid("SkinT", SKIN, 0.55, cap=FAT, sss=0.08)
    mus = [solid(f"Mus{k}", col_, 0.5, cap=col_) for k, col_ in
           enumerate(((0.74, 0.17, 0.18), (0.66, 0.13, 0.15), (0.78, 0.22, 0.20), (0.70, 0.15, 0.17), (0.62, 0.12, 0.14)))]
    bone = solid("BoneT", BONE, 0.45, cap=BONE)
    marrow = solid("MarrowT", MARROW_Y, 0.5, cap=MARROW_Y)
    art = solid("Artery", (0.80, 0.08, 0.10), 0.35, cap=(0.85, 0.1, 0.12))
    vein = solid("Vein", (0.20, 0.25, 0.70), 0.35, cap=(0.25, 0.3, 0.75))
    nerve = solid("Nerve", (0.98, 0.85, 0.35), 0.4, cap=(0.98, 0.85, 0.35))
    zz = (-1.2, 1.2)
    cylinder("Skin", (0, 0, zz[0]), (0, 0, zz[1]), 0.43, skin, c, seg=96, caps=False)
    groups = [((-0.13, -0.12), 0.16, 0), ((0.12, -0.13), 0.15, 1), ((0.17, 0.10), 0.13, 2), ((-0.02, 0.19), 0.13, 3),
              ((-0.18, 0.09), 0.12, 4), ((0.0, -0.22), 0.11, 2), ((0.0, 0.0), 0.10, 1)]
    for k, ((x, y), r, mi) in enumerate(groups):
        cylinder(f"Musc{k}", (x * 1.2, y * 1.2, zz[0]), (x * 1.2, y * 1.2, zz[1]), r * 1.2, mus[mi], c, seg=64, caps=False)
    cylinder("FemurT", (0.02, 0.03, zz[0]), (0.02, 0.03, zz[1]), 0.075, bone, c, seg=64, caps=False)
    cylinder("MarrowT", (0.02, 0.03, zz[0]), (0.02, 0.03, zz[1]), 0.045, marrow, c, seg=48, caps=False)
    cylinder("ArteryT", (0.10, 0.06, zz[0]), (0.10, 0.06, zz[1]), 0.022, art, c, seg=32, caps=False)
    cylinder("VeinT", (0.135, 0.075, zz[0]), (0.135, 0.075, zz[1]), 0.026, vein, c, seg=32, caps=False)
    cylinder("NerveT", (0.11, 0.105, zz[0]), (0.11, 0.105, zz[1]), 0.014, nerve, c, seg=24, caps=False)
    return c


def bumpy_sphere(name, c, r, amp, mat, coll, seed=0, sub=5, squash=(1, 1, 1)):
    v, f = ico_vf(sub)
    g = np.random.default_rng(seed)
    k = g.normal(0, 1, (6, 3))
    disp = sum(np.sin(v @ kk * 3.0 + g.uniform(0, 6)) for kk in k) / 6
    v = v * (1 + amp * disp)[:, None] * np.array(squash) * r
    return mesh(name, v + np.array(c), f, mat, coll)


def rbc_vf(R, sub_u=72, sub_v=36):
    """Biconcave disc (Evans-Fung shape), radius R."""
    v, f = uv_vf(sub_u, sub_v)
    x, y, z = v[:, 0], v[:, 1], v[:, 2]
    rr = np.clip(x * x + y * y, 0, 1)
    h = 0.5 * np.sqrt(np.clip(1 - rr, 0, 1)) * (0.21 + 2.0 * rr - 1.12 * rr * rr)
    zz = np.sign(z) * np.maximum(h, 0.035)
    return np.stack([x * R, y * R, zz * R], -1), f


def build_stem():
    c = new_coll("stem")
    cell = solid("StemCell", (0.80, 0.70, 0.92), 0.35, cap=(0.86, 0.78, 0.95), sss=0.1)
    nuc = solid("StemNuc", (0.42, 0.20, 0.62), 0.4, cap=(0.38, 0.16, 0.56))
    red = solid("RBCs", (0.85, 0.12, 0.13), 0.35, cap=(0.75, 0.1, 0.1))
    white = solid("WBC", (0.95, 0.94, 0.90), 0.45, cap=(0.9, 0.9, 0.85))
    plt = solid("Platelet", (0.92, 0.75, 0.55), 0.45, cap=(0.9, 0.7, 0.5))
    bumpy_sphere("Stem", (0, 0, 0), 0.17, 0.04, cell, c, seed=1)
    bumpy_sphere("StemNucleus", (0.02, -0.01, 0.01), 0.10, 0.08, nuc, c, seed=2, squash=(1.1, 0.9, 1))
    g = np.random.default_rng(5)
    v0, f0 = rbc_vf(0.12)
    placed = [np.array([0.27, -0.22, 0.16])]
    for _ in range(24):
        for _try in range(30):
            p = g.uniform(-0.62, 0.62, 3)
            if np.linalg.norm(p) > 0.33 and all(np.linalg.norm(p - q) > 0.25 for q in placed):
                placed.append(p)
                break
    for k, p in enumerate(placed):
        ax = g.normal(0, 1, 3)
        ax /= np.linalg.norm(ax)
        R = rot_to(ax)
        mesh(f"RBC{k}", v0 @ R.T * (1.0 if k else 1.1) + p, f0, red, c)
    for k in range(3):
        p = g.uniform(-0.55, 0.55, 3)
        if np.linalg.norm(p) > 0.35:
            bumpy_sphere(f"WBC{k}", p, 0.11, 0.08, white, c, seed=10 + k)
    for k in range(6):
        p = g.uniform(-0.6, 0.6, 3)
        if np.linalg.norm(p) > 0.3:
            ellipsoid(f"Plt{k}", p, (0.04, 0.03, 0.015), plt, c, sph=SPH_S)
    return c


def rot_to(ax):
    """Rotation matrix taking +z to the unit vector ax."""
    z = np.array([0.0, 0.0, 1.0])
    v = np.cross(z, ax)
    s = np.linalg.norm(v)
    if s < 1e-8:
        return np.eye(3)
    cth = z @ ax
    vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + vx + vx @ vx * ((1 - cth) / s ** 2)


def build_rbc():
    c = new_coll("rbc")
    red = solid("RBCbig", (0.86, 0.13, 0.14), 0.32, cap=(0.78, 0.20, 0.16), coat=0.3)
    v, f = rbc_vf(0.46, 128, 64)
    R = rot_to(np.array([0.25, -0.35, 0.9]) / np.linalg.norm([0.25, -0.35, 0.9]))
    mesh("RBC", v @ R.T, f, red, c)
    return c


def build_hemo():
    c = new_coll("hemo")
    alpha = solid("HbA", (0.88, 0.30, 0.32), 0.45, cap=(0.80, 0.24, 0.26))
    beta = solid("HbB", (0.96, 0.62, 0.36), 0.45, cap=(0.90, 0.52, 0.30))
    hem = glow("HemeGlow", (1.0, 0.30, 0.10), 6.0, edge=0.6)
    g = np.random.default_rng(8)
    cents = [((-0.13, -0.11, 0.10), alpha), ((0.13, 0.11, 0.10), alpha), ((0.12, -0.12, -0.10), beta),
             ((-0.12, 0.12, -0.10), beta)]
    for k, (p, m) in enumerate(cents):
        for j in range(9):                                           # each chain: a knot of blobs
            q = np.array(p) + g.normal(0, 0.06, 3)
            bumpy_sphere(f"Hb{k}_{j}", q, 0.085 + 0.02 * g.random(), 0.12, m, c, seed=k * 20 + j, sub=4)
    hemes = [(0.13, -0.09, 0.11), (-0.12, 0.10, 0.12), (0.10, -0.15, -0.12), (-0.15, 0.08, -0.13)]
    for k, p in enumerate(hemes):
        ax = g.normal(0, 1, 3)
        ax /= np.linalg.norm(ax)
        v, f = uv_vf(24, 12)
        mesh(f"Heme{k}", (v * np.array([0.055, 0.055, 0.012])) @ rot_to(ax).T + np.array(p) +
             ax * 0.0, f, hem, c)
    return c


def build_heme():
    c = new_coll("heme")
    cm = solid("Carbon", (0.30, 0.31, 0.34), 0.35, cap=(0.25, 0.25, 0.28), coat=0.5)
    nm = solid("Nitrogen", (0.25, 0.40, 0.95), 0.35, cap=(0.2, 0.35, 0.9), coat=0.5)
    fe = solid("Iron", (0.95, 0.45, 0.12), 0.3, cap=(0.95, 0.45, 0.12), coat=0.5, emit=0.6)
    om = solid("Oxygen", (0.95, 0.18, 0.15), 0.35, cap=(0.9, 0.15, 0.12), coat=0.5)
    bond = solid("Bond", (0.82, 0.82, 0.86), 0.4, cap=(0.8, 0.8, 0.84))
    atoms = []
    sc = 0.55
    ellipsoid("Fe", (0, 0, 0), (0.07, 0.07, 0.07), fe, c)
    for q in range(4):                                       # four pyrrole rings
        a0 = q * math.pi / 2
        n = np.array([math.cos(a0), math.sin(a0), 0]) * 0.20 * sc / 0.55
        atoms.append(("N", n))
        tng = np.array([-math.sin(a0), math.cos(a0), 0])
        rad = np.array([math.cos(a0), math.sin(a0), 0])
        ring = [n + 0.13 * tng + 0.08 * rad, n + 0.08 * tng + 0.21 * rad, n - 0.08 * tng + 0.21 * rad,
                n - 0.13 * tng + 0.08 * rad]
        for p in ring:
            atoms.append(("C", p))
        # meso bridge carbon between this ring and the next
        am = a0 + math.pi / 4
        atoms.append(("C", np.array([math.cos(am), math.sin(am), 0]) * 0.33))
        # side chains
        atoms.append(("C", ring[1] + rad * 0.12 + tng * 0.04))
        atoms.append(("C", ring[2] + rad * 0.12 - tng * 0.04))
    for k, (el, p) in enumerate(atoms):
        r = 0.05 if el == "C" else 0.052
        ellipsoid(f"A{k}", p, (r, r, r), cm if el == "C" else nm, c, sph=SPH_S)
    pts = [p for _, p in atoms]
    k = 0
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            d = np.linalg.norm(pts[i] - pts[j])
            if d < 0.16:
                cylinder(f"B{k}", pts[i], pts[j], 0.014, bond, c, seg=12)
                k += 1
    for el, p in atoms:
        if el == "N":
            cylinder(f"BFe{k}", (0, 0, 0), p, 0.016, bond, c, seg=12)
            k += 1
    ellipsoid("O1", (0, 0, 0.15), (0.05, 0.05, 0.05), om, c, sph=SPH_S)
    ellipsoid("O2", (0.05, 0.0, 0.24), (0.05, 0.05, 0.05), om, c, sph=SPH_S)
    cylinder("BO", (0, 0, 0), (0, 0, 0.15), 0.015, bond, c, seg=12)
    cylinder("BOO", (0, 0, 0.15), (0.05, 0, 0.24), 0.015, bond, c, seg=12)
    return c


def build_iron():
    c = new_coll("iron")
    for k, (r, col_, s) in enumerate(((0.42, (1.0, 0.62, 0.30), 0.9), (0.30, (1.0, 0.55, 0.25), 1.4),
                                      (0.18, (1.0, 0.70, 0.40), 2.2), (0.08, (1.0, 0.85, 0.6), 4.0))):
        m = glow(f"Shell{k}", col_, s, edge=1.6)
        v, f = uv_vf(64, 32)
        mesh(f"Shell{k}", v * r, f, m, c)
    el = glow("Electron", (0.55, 0.85, 1.0), 14.0, edge=0.5)
    ring = glow("Orbit", (1.0, 0.85, 0.65), 2.5, edge=0.5)
    g = np.random.default_rng(3)
    counts = (2, 8, 14, 2)
    radii = (0.09, 0.19, 0.31, 0.43)
    for sh, (n, r) in enumerate(zip(counts, radii)):
        ax = g.normal(0, 1, 3)
        ax /= np.linalg.norm(ax)
        R = rot_to(ax)
        v, f = torus_vf(r, 0.003, 128, 6)
        mesh(f"OrbitR{sh}", v @ R.T, f, ring, c)
        for j in range(n):
            a = 2 * math.pi * j / n + g.uniform(0, 0.3)
            p = R @ np.array([r * math.cos(a), r * math.sin(a), 0])
            ellipsoid(f"E{sh}_{j}", p, (0.014, 0.014, 0.014), el, c, sph=SPH_S)
    nuc = glow("NucDot", (1.0, 0.95, 0.85), 30.0, edge=0.3)
    ellipsoid("Nuc", (0, 0, 0), (0.006, 0.006, 0.006), nuc, c, sph=SPH_S)
    return c


def build_nucleus():
    c = new_coll("nucleus")
    pr = solid("Proton", (0.92, 0.22, 0.22), 0.25, cap=(0.85, 0.2, 0.2), coat=0.6)
    ne = solid("Neutron", (0.82, 0.86, 0.95), 0.25, cap=(0.78, 0.82, 0.92), coat=0.6)
    g = np.random.default_rng(56)
    pts = []
    r = 0.072
    # pack 56 spheres in a ball: random sequential packing toward the centre
    while len(pts) < 56:
        p = g.normal(0, 0.16, 3)
        if all(np.linalg.norm(p - q) > 2 * r * 0.93 for q in pts):
            pts.append(p)
    pts.sort(key=lambda p: np.linalg.norm(p))
    kinds = ["p"] * 26 + ["n"] * 30
    g.shuffle(kinds)
    for k, (p, kd) in enumerate(zip(pts, kinds)):
        ellipsoid(f"N{k}", p, (r, r, r), pr if kd == "p" else ne, c, sph=SPH_S)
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


BUILD = {"human": build_human, "thigh": build_thigh, "stem": build_stem, "rbc": build_rbc, "hemo": build_hemo,
         "heme": build_heme, "iron": build_iron, "nucleus": build_nucleus, "proton": build_proton,
         "quark": build_quark}
for key in BUILD:
    BUILD[key]()
scale_coll("hemo", 1.45)
scale_coll("heme", 1.5)
scale_coll("proton", 1.2)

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
    IV1, IV2 = (0.92, 0.87, 0.74), (0.98, 0.95, 0.87)
    MR1, MR2 = (0.58, 0.06, 0.09), (0.82, 0.20, 0.19)
    if key == "femur":
        x, y, z = g.sep(q)
        r = g.vm("LENGTH", g.comb(g.m("SUBTRACT", x, 0.02), g.m("ADD", y, 0.01), 0.0))
        wob = g.m("MULTIPLY", g.m("SUBTRACT", g.noise(q, 7.0), 0.5), 0.025)
        rw = g.m("SUBTRACT", r, wob)
        bone = g.lt(rw, 0.30)
        cort = g.band(bone, g.gt(rw, 0.255))
        ring = g.m("MULTIPLY", g.m("ADD", g.m("SINE", g.m("MULTIPLY", rw, 260.0)), 1.0), 0.5)
        cortc = g.mix(ring, IV1, IV2)
        tr = g.vor(seed, 9.0, "DISTANCE_TO_EDGE")
        strut = g.lt(g.m("ADD", tr["Distance"], g.m("MULTIPLY", g.noise(q, 20.0), 0.03)), 0.06)
        marrow = g.mix(g.noise(q, 30.0), MR1, MR2)
        spong = g.mix(strut, marrow, IV2)
        mus_cells = g.vor(g.comb(g.m("MULTIPLY", x, 7.0), g.m("MULTIPLY", y, 7.0), 0.3), 1.0, "F1", "2D")
        fas = g.vor(g.comb(g.m("MULTIPLY", x, 7.0), g.m("MULTIPLY", y, 7.0), 0.3), 1.0, "DISTANCE_TO_EDGE", "2D")
        fib = g.noise(g.vm("MULTIPLY", q, (90.0, 90.0, 4.0)), 1.0)
        mshade = g.m("ADD", g.m("MULTIPLY", fib, 0.35), g.m("MULTIPLY", g.red(mus_cells["Color"]), 0.4))
        mus = g.mix(mshade, (0.60, 0.10, 0.12), (0.84, 0.26, 0.25))
        mus = g.mix(g.lt(fas["Distance"], 0.025), mus, (0.96, 0.84, 0.74))
        bonec = g.mix(cort, spong, cortc)
        colr = g.mix(bone, mus, bonec)
    elif key == "spongy":
        tr = g.vor(g.vm("MULTIPLY", seed, (3.2, 3.2, 3.2)), 1.0, "DISTANCE_TO_EDGE")
        strut = g.lt(g.m("ADD", tr["Distance"], g.m("MULTIPLY", g.noise(q, 25.0), 0.04)), 0.075)
        bonec = g.mix(g.noise(q, 40.0), IV1, IV2)
        marrow = g.mix(g.noise(q, 70.0), MR1, MR2)
        fat = g.vor(q, 9.0)
        isfat = g.band(g.lt(fat["Distance"], 0.28), g.gt(g.red(fat["Color"]), 0.82))
        marrow = g.mix(isfat, marrow, (0.98, 0.88, 0.55))
        colr = g.mix(strut, marrow, bonec)
    elif key == "marrow":
        plate = g.vor(seed, 1.4, "DISTANCE_TO_EDGE")
        cells = g.vor(q, 26.0)
        edges = g.vor(q, 26.0, "DISTANCE_TO_EDGE")
        rid = g.red(cells["Color"])
        cc = g.ramp(rid, [(0.0, (0.88, 0.55, 0.70)), (0.35, (0.66, 0.35, 0.68)), (0.7, (0.84, 0.16, 0.18))])
        nuc = g.band(g.lt(cells["Distance"], 0.22), g.lt(rid, 0.7))
        cc = g.mix(g.m("MULTIPLY", nuc, 0.45), cc, (0.15, 0.05, 0.2))
        cc = g.mix(g.m("MULTIPLY", g.lt(edges["Distance"], 0.03), 0.6), cc, (0.98, 0.86, 0.86))
        fat = g.vor(q, 5.5)
        isfat = g.band(g.lt(fat["Distance"], 0.33), g.gt(g.red(fat["Color"]), 0.72))
        cc = g.mix(isfat, cc, (0.99, 0.92, 0.62))
        sn = g.m("ABSOLUTE", g.m("SUBTRACT", g.noise(g.vm("ADD", q, (4.1, 0.0, 0.0)), 2.2, 1.0), 0.5))
        sinus = g.lt(sn, 0.018)
        sincol = g.mix(g.lt(cells["Distance"], 0.3), (0.55, 0.05, 0.08), (0.88, 0.12, 0.12))
        cc = g.mix(sinus, cc, sincol)
        colr = g.mix(g.lt(plate["Distance"], 0.022), cc, IV2)
    elif key == "cells":
        cells = g.vor(g.vm("MULTIPLY", seed, (7.0, 7.0, 7.0)), 1.0)
        edges = g.vor(g.vm("MULTIPLY", seed, (7.0, 7.0, 7.0)), 1.0, "DISTANCE_TO_EDGE")
        rid = g.red(cells["Color"])
        cc = g.ramp(rid, [(0.0, (0.86, 0.60, 0.80)), (0.3, (0.62, 0.40, 0.75)), (0.55, (0.86, 0.16, 0.17)),
                          (0.85, (0.95, 0.90, 0.88))])
        nuc = g.band(g.lt(cells["Distance"], 0.24), g.lt(rid, 0.55))
        cc = g.mix(nuc, cc, (0.40, 0.18, 0.55))
        dimple = g.band(g.gt(rid, 0.55), g.lt(rid, 0.85), g.lt(cells["Distance"], 0.22))
        cc = g.mix(g.m("MULTIPLY", dimple, 0.3), cc, (0.3, 0.0, 0.0))
        colr = g.mix(g.lt(edges["Distance"], 0.02), cc, (0.98, 0.90, 0.92))
    elif key == "inside":
        bl = g.vor(g.vm("MULTIPLY", seed, (34.0, 34.0, 34.0)), 1.0)
        mr = g.n("ShaderNodeMapRange")
        mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 0.55, 0.25
        nt.links.new(bl["Distance"], mr.inputs["Value"])
        a = g.mix(g.red(bl["Color"]), (0.80, 0.16, 0.16), (0.98, 0.50, 0.30))
        colr = g.mix(mr.outputs[0], (0.42, 0.04, 0.07), a)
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


FIELD_KEYS = ["femur", "spongy", "marrow", "cells", "inside", "empty", "unknown", "strings", "foam", "smallest"]
FMAT = {k: field_mat(k) for k in FIELD_KEYS}


def unit_cube_vf():
    v = np.array([(x, y, z) for x in (-0.5, 0.5) for y in (-0.5, 0.5) for z in (-0.5, 0.5)], float)
    f = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]
    return v, f


_cv, _cf = unit_cube_vf()
BLOCK = {}
for part in ("kept", "gone"):
    o = mesh("Block_" + part, _cv, _cf, FMAT["femur"], col, smooth=False)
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


light("Key", (-2.8, -2.6, 4.6), (0, 0, 0.4), 850.0, 2.5, (1.0, 0.97, 0.93))
light("Fill", (4.0, -2.0, 2.5), (0, 0, 0.4), 140.0, 4.0, (0.92, 0.95, 1.0))
light("Rim", (1.5, 5.0, 3.5), (0, 0, 0.4), 320.0, 3.0, (1.0, 1.0, 1.0))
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


ALL_DYN = list(INST.values()) + list(BLOCK.values()) + list(GLASS.values()) + list(EDGES.values()) + KNIFE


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
c.transparent_max_bounces = int(os.environ.get("TBOUNCE", "64"))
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
