"""The rocket world, pure numpy (no bpy): a list of (material key, verts in metres, faces), every part a closed mesh
with outward normals (the cut faces are drawn from back faces, so every solid must be watertight).

World frame = the starting 80 m box, centred on the origin; the studio floor (box bottom) is z = -40.
Everything is placed around one target point T: the middle of the copper hot wall of one engine's throat, right under
a cooling channel. T is snapped to the centre of the box the cuts reach at the end of the chain levels, so the last
chain boxes lie wholly inside that copper wall (pose.py dives to T).
A stylised two-stage kerosene / liquid-oxygen rocket (no real brand or model), static-firing on its pad.
"""
import math

import numpy as np
from scipy.interpolate import PchipInterpolator

import levels as L

MM = 1e-3
# ---------------------------------------------------------------- where the cuts end (the copper hot wall)
C_END = L.LEVELS[L.KEYS.index("grains")][1]           # chain levels end here
CELL = L.S0 * 2.0 ** (-(C_END // 3))                  # edge of the box reached at C_END (a cube)


def snap(p):
    return tuple((math.floor((v + L.S0 / 2) / CELL) + 0.5) * CELL - L.S0 / 2 for v in p)


T = snap((-2.2496, 2.1342, -33.110))                  # nominal: hot wall, throat, engine at 135 deg
# engine wall layers (radial, outward from the hot-gas surface)
HW = 0.9 * MM                                         # copper hot wall (thinner than a coin)
CD = 2.5 * MM                                         # cooling-channel depth (copper ribs between channels)
JK = 2.6 * MM                                         # outer jacket
GAP = 0.001 * MM                                      # keeps touching solids apart (no coincident faces)
NCH = 360                                             # cooling channels around the circumference
# engine profile: hot-gas radius r against height above the throat
_ZT = np.array([0.53, 0.20, 0.14, 0.08, 0.04, 0.0, -0.03, -0.10, -0.30, -0.70, -1.20, -1.77])
_RT = np.array([0.20, 0.20, 0.19, 0.16, 0.128, 0.1155, 0.121, 0.15, 0.22, 0.32, 0.41, 0.46])
PROF = PchipInterpolator(_ZT[::-1], _RT[::-1])
R_T = 0.1155
# the target engine: its wall's hot-wall middle passes through T on the engine's -x side, at the throat
ENG_C = (T[0] + R_T + HW / 2, T[1])
Z_T = T[2]                                            # throat height
Z_HS = Z_T - 0.22                                     # heat shield plane (engine top is 0.75 above it)
RING = 1.25                                           # outer engines' circle
AX = (ENG_C[0] + RING * math.sqrt(0.5), ENG_C[1] - RING * math.sqrt(0.5))   # rocket axis (engine at 135 deg)
R_ROCKET = 1.83
FLOOR = -40.0
PAD_TOP = FLOOR + 4.5


# ---------------------------------------------------------------- mesh helpers
def box_vf(lo, hi):
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    v = np.array([(x, y, z) for x in (0, 1) for y in (0, 1) for z in (0, 1)], float)
    f = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]
    return lo + v * (hi - lo), f


def fix(v, f):
    """Make the closed mesh's normals point outward (signed volume > 0)."""
    v = np.asarray(v, float)
    vol = 0.0
    by_len = {}
    for fc in f:
        by_len.setdefault(len(fc), []).append(fc)
    for n, fs in by_len.items():
        F = np.array(fs)
        a = v[F[:, 0]]
        for i in range(1, n - 1):
            vol += np.einsum("ij,ij->", a, np.cross(v[F[:, i]], v[F[:, i + 1]]))
    if vol < 0:
        f = [fc[::-1] for fc in f]
    return v, f


def revolve(poly, seg, c=(0.0, 0.0), z0=0.0, th=(0.0, 2 * math.pi)):
    """Revolve a closed (r, z) polygon around the vertical axis through c (full turn or the sector th, closed
    with flat end faces). Points with r = 0 stay single (no slivers)."""
    poly = np.asarray(poly, float)
    n = len(poly)
    full = abs(th[1] - th[0] - 2 * math.pi) < 1e-9
    ns = seg if full else seg + 1
    ang = th[0] + (th[1] - th[0]) * np.arange(ns) / seg
    verts, idx = [], np.zeros((ns, n), int)
    for j, (r, z) in enumerate(poly):
        if r <= 1e-12:
            k = len(verts)
            verts.append((c[0], c[1], z0 + z))
            idx[:, j] = k
        else:
            for i, a in enumerate(ang):
                idx[i, j] = len(verts)
                verts.append((c[0] + r * math.cos(a), c[1] + r * math.sin(a), z0 + z))
    faces = []
    for i in range(seg):
        i2 = (i + 1) % ns
        for j in range(n):
            j2 = (j + 1) % n
            q = [idx[i, j], idx[i2, j], idx[i2, j2], idx[i, j2]]
            q = [x for k, x in enumerate(q) if x not in q[:k]]
            if len(q) >= 3:
                faces.append(q)
    if not full:
        faces.append([int(idx[0, j]) for j in range(n)])
        faces.append([int(idx[ns - 1, j]) for j in range(n)][::-1])
        faces = [fc for fc in faces if len(set(fc)) >= 3]
    return fix(np.array(verts), faces)


def cyl_vf(a, b, r, seg=32):
    a, b = np.array(a, float), np.array(b, float)
    z = (b - a) / np.linalg.norm(b - a)
    x = np.cross(z, [0, 0, 1] if abs(z[2]) < 0.9 else [1, 0, 0])
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    verts = [p + r * (math.cos(2 * math.pi * j / seg) * x + math.sin(2 * math.pi * j / seg) * y)
             for p in (a, b) for j in range(seg)]
    faces = [[j, (j + 1) % seg, seg + (j + 1) % seg, seg + j] for j in range(seg)]
    faces += [list(range(seg))[::-1], list(range(seg, 2 * seg))]
    return fix(np.array(verts), faces)


def tube_vf(pts, r, seg=16):
    """Closed tube along a polyline; r may be a scalar or one radius per point."""
    pts = np.asarray(pts, float)
    rr = np.broadcast_to(np.asarray(r, float), (len(pts),))
    d = np.gradient(pts, axis=0)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    a = np.cross(d, [0.31, 0.52, 0.79])
    a /= np.linalg.norm(a, axis=1, keepdims=True)
    b = np.cross(d, a)
    verts = [p + rr[i] * (math.cos(2 * math.pi * j / seg) * a[i] + math.sin(2 * math.pi * j / seg) * b[i])
             for i, p in enumerate(pts) for j in range(seg)]
    n = len(pts)
    faces = [[i * seg + j, i * seg + (j + 1) % seg, (i + 1) * seg + (j + 1) % seg, (i + 1) * seg + j]
             for i in range(n - 1) for j in range(seg)]
    faces += [list(range(seg))[::-1], [(n - 1) * seg + j for j in range(seg)]]
    return fix(np.array(verts), faces)


def ell_vf(c, r, u=24, v=12):
    verts = [(0, 0, -1)]
    for i in range(1, v):
        th = -math.pi / 2 + math.pi * i / v
        for j in range(u):
            ph = 2 * math.pi * j / u
            verts.append((math.cos(th) * math.cos(ph), math.cos(th) * math.sin(ph), math.sin(th)))
    verts.append((0, 0, 1))
    faces = [[0, 1 + (j + 1) % u, 1 + j] for j in range(u)]
    for i in range(v - 2):
        for j in range(u):
            a0, a1 = 1 + i * u, 1 + (i + 1) * u
            faces.append([a0 + j, a0 + (j + 1) % u, a1 + (j + 1) % u, a1 + j])
    top = len(verts) - 1
    faces += [[top, 1 + (v - 2) * u + j, 1 + (v - 2) * u + (j + 1) % u] for j in range(u)]
    return fix(np.array(verts) * np.array(r) + np.array(c), faces)


def rot_z(vf, a, c):
    v, f = vf
    ca, sa = math.cos(a), math.sin(a)
    q = v - np.array([c[0], c[1], 0.0])
    q = np.column_stack([q[:, 0] * ca - q[:, 1] * sa, q[:, 0] * sa + q[:, 1] * ca, q[:, 2]])
    return q + np.array([c[0], c[1], 0.0]), f


def obox_vf(c, size, a):
    """Box of size (sx, sy, sz) centred at c, turned by angle a about the vertical."""
    v, f = box_vf(-np.array(size) / 2, np.array(size) / 2)
    return rot_z((v + np.array(c), f), a, c)


def plate_with_holes(c, R, holes, z0, z1, cell=0.012):
    """Flat disc (radius R about c) with round holes [(x, y, r)], made on a fine grid: top, bottom and the
    boundary walls (vectorised)."""
    n = int(math.ceil(2 * R / cell))
    xs = c[0] - R + cell * (np.arange(n) + 0.5)
    ys = c[1] - R + cell * (np.arange(n) + 0.5)
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    keep = (X - c[0]) ** 2 + (Y - c[1]) ** 2 < R * R
    for hx, hy, hr in holes:
        keep &= (X - hx) ** 2 + (Y - hy) ** 2 > hr * hr
    gx = c[0] - R + cell * np.arange(n + 1)
    gy = c[1] - R + cell * np.arange(n + 1)
    vid = -np.ones((n + 1, n + 1, 2), int)
    used = np.zeros((n + 1, n + 1), bool)
    ii, jj = np.nonzero(keep)
    for di in (0, 1):
        for dj in (0, 1):
            used[ii + di, jj + dj] = True
    ui, uj = np.nonzero(used)
    m = len(ui)
    vid[ui, uj, 0] = np.arange(m)
    vid[ui, uj, 1] = np.arange(m) + m
    verts = np.concatenate([np.column_stack([gx[ui], gy[uj], np.full(m, z0)]),
                            np.column_stack([gx[ui], gy[uj], np.full(m, z1)])])
    faces = []
    for i, j in zip(ii, jj):
        a, b, cc, d = vid[i, j], vid[i + 1, j], vid[i + 1, j + 1], vid[i, j + 1]
        faces.append([a[1], b[1], cc[1], d[1]])                 # top (up)
        faces.append([a[0], d[0], cc[0], b[0]])                 # bottom (down)
    K = np.zeros((n + 2, n + 2), bool)
    K[1:-1, 1:-1] = keep
    for i, j in zip(ii, jj):
        if not K[i, j + 1]:                                     # -x neighbour empty: wall at x = gx[i]
            p, q = vid[i, j], vid[i, j + 1]
            faces.append([p[0], p[1], q[1], q[0]])
        if not K[i + 2, j + 1]:                                 # +x
            p, q = vid[i + 1, j], vid[i + 1, j + 1]
            faces.append([p[0], q[0], q[1], p[1]])
        if not K[i + 1, j]:                                     # -y
            p, q = vid[i, j], vid[i + 1, j]
            faces.append([p[0], q[0], q[1], p[1]])
        if not K[i + 1, j + 2]:                                 # +y
            p, q = vid[i, j + 1], vid[i + 1, j + 1]
            faces.append([p[0], p[1], q[1], q[0]])
    return fix(verts, [list(map(int, fc)) for fc in faces])


# ---------------------------------------------------------------- the engine
def _samples(z0, z1, step):
    n = max(1, int(round((z0 - z1) / step)))
    return list(np.linspace(z0, z1, n + 1))


BAND = (-0.30, 0.30)                                    # cooling channels modelled in this height range
ZC = np.array(_samples(0.53, 0.0, 0.02)[:-1] + _samples(0.0, -1.77, 0.02))          # coarse engines
ZB = np.array(sorted(set(np.round(_samples(0.30, 0.06, 0.01)[:-1] + _samples(0.06, -0.06, 0.003)
                                  + _samples(-0.06, -0.30, 0.01)[1:], 6)), reverse=True))
ZU = np.array(_samples(0.53, 0.30, 0.02))               # above the band (detailed engine)
ZL = np.array(_samples(-0.30, -0.62, 0.02))             # below the band, down to the end of the cooled part
ZN = np.array(_samples(-0.62, -1.77, 0.03))             # nozzle extension


def crenel_liner(c, zt, zs, thetas):
    """The copper liner in the band as ONE solid: a smooth hot-gas side, and on the outside the ribs left standing
    between the milled channels (outline per height: rib top r+HW+CD, channel floor r+HW)."""
    r = PROF(zs)
    m = len(thetas)
    th = np.array([t for t, _ in thetas])
    up = np.array([u for _, u in thetas])
    nz = len(zs)
    out_r = r[:, None] + HW + CD * up[None, :]
    inn_r = np.repeat(r[:, None], m, 1)
    X = lambda rad: c[0] + rad * np.cos(th)[None, :]  # noqa: E731
    Y = lambda rad: c[1] + rad * np.sin(th)[None, :]  # noqa: E731
    Z = np.repeat((zt + zs)[:, None], m, 1)
    vo = np.stack([X(out_r), Y(out_r), Z], -1).reshape(-1, 3)
    vi = np.stack([X(inn_r), Y(inn_r), Z], -1).reshape(-1, 3)
    v = np.concatenate([vo, vi])
    off = nz * m
    i, j = np.meshgrid(np.arange(nz - 1), np.arange(m), indexing="ij")
    i, j = i.ravel(), j.ravel()
    j2 = (j + 1) % m
    fo = np.stack([i * m + j, i * m + j2, (i + 1) * m + j2, (i + 1) * m + j], 1)
    fi = np.stack([off + i * m + j, off + (i + 1) * m + j, off + (i + 1) * m + j2, off + i * m + j2], 1)
    faces = fo.tolist() + fi.tolist()
    jj = np.arange(m)
    for ii in (0, nz - 1):                                   # end rings: quads between outer and inner outline
        q = np.stack([ii * m + jj, ii * m + (jj + 1) % m, off + ii * m + (jj + 1) % m, off + ii * m + jj], 1)
        faces += (q if ii == nz - 1 else q[:, ::-1]).tolist()
    return fix(v, faces)


def channel_solid(c, zt, zs, ta, tb, r_off0, r_off1):
    """Closed block filling one channel: angles ta..tb, radial offsets r_off0..r_off1 from the hot-gas surface."""
    r = PROF(zs)
    corners = [(r_off0, ta), (r_off1, ta), (r_off1, tb), (r_off0, tb)]
    v = np.stack([np.stack([c[0] + (r + ro) * math.cos(t), c[1] + (r + ro) * math.sin(t), zt + zs], 1)
                  for ro, t in corners], 1).reshape(-1, 3)
    n = len(zs)
    i, j = np.meshgrid(np.arange(n - 1), np.arange(4), indexing="ij")
    i, j = i.ravel(), j.ravel()
    f = np.stack([i * 4 + j, (i + 1) * 4 + j, (i + 1) * 4 + (j + 1) % 4, i * 4 + (j + 1) % 4], 1).tolist()
    f += [[0, 1, 2, 3], [(n - 1) * 4 + k for k in (3, 2, 1, 0)]]
    return fix(v, f)


def wall_poly(z, d0, d1):
    """(r, z) polygon of the layer between radial offsets d0..d1 from the hot-gas surface, over heights z (desc)."""
    z = np.asarray(z, float)
    r = PROF(z)
    return np.concatenate([np.column_stack([r + d0, z]), np.column_stack([r + d1, z])[::-1]])


def engine(parts, c, zt, detail=False, rot=0.0):
    """One engine, axis vertical through c, throat at height zt. `detail`: model every cooling channel."""
    add = lambda mk, vf: parts.append((mk, *vf))  # noqa: E731
    seg = 360 if detail else 96
    if detail:
        dth = 2 * math.pi / NCH
        # the channel right over T is centred at angle pi (the -x side); each channel and rib is half a pitch
        thetas = []
        for k in range(NCH):
            a0 = math.pi + (k - 0.25) * dth
            thetas += [(a0, 1.0), (a0, 0.0), (a0 + 0.5 * dth, 0.0), (a0 + 0.5 * dth, 1.0)]
        add("copper_band", crenel_liner(c, zt, ZB, thetas))
        g = GAP / R_T
        for k in range(NCH):
            a0 = math.pi + (k - 0.25) * dth
            add("fuel", channel_solid(c, zt, ZB, a0 + g, a0 + 0.5 * dth - g, HW + GAP, HW + CD - GAP))
        add("copper", revolve(wall_poly(ZU[:-1].tolist() + [BAND[1] + GAP], 0.0, HW + CD), seg, c, zt))
        add("copper", revolve(wall_poly([BAND[0] - GAP] + ZL[1:].tolist(), 0.0, HW + CD), seg, c, zt))
        zc = np.concatenate([ZU[:-1], ZB, ZL[1:]])
    else:
        zc = ZC[ZC >= -0.62]
        add("copper", revolve(wall_poly(zc, 0.0, HW + CD), seg, c, zt))
    add("jacket", revolve(wall_poly(zc, HW + CD + GAP, HW + CD + JK), seg, c, zt))
    zn = ZN if detail else ZC[ZC <= -0.62]
    add("nozzle", revolve(wall_poly(np.concatenate([[zc[-1]], zn[1:]]), 0.0, 0.006), seg, c, zt))
    zall = np.concatenate([zc, zn[1:]])
    # the flame inside (hot gas) and the injector above it
    zf = zall[zall <= 0.52]
    rf = PROF(zf) - GAP
    poly = np.concatenate([[[0.0, zf[0]]], np.column_stack([rf, zf]), [[0.0, zf[-1]]]])
    add("flame", revolve(poly, 180 if detail else 64, c, zt))
    add("injector", revolve([(0.0, 0.53 + GAP), (0.2 + HW + CD + JK, 0.53 + GAP), (0.2 + HW + CD + JK, 0.60),
                             (0.0, 0.60)], seg, c, zt))
    # injector face: rings of orifices (dark dots on the plate's underside)
    holes = []
    for ring_r, n in ((0.03, 6), (0.065, 12), (0.10, 18), (0.135, 24), (0.17, 30)):
        for k in range(n):
            a = 2 * math.pi * (k + 0.5 * (n % 12 == 0)) / n
            x, y = c[0] + ring_r * math.cos(a), c[1] + ring_r * math.sin(a)
            holes.append(cyl_vf((x, y, zt + 0.53 + 2 * GAP), (x, y, zt + 0.545), 0.0045, 12))
    for vf in holes:
        add("orifice", vf)
    # dome, gimbal, inlets
    add("steel", revolve([(0.0, 0.60), (0.23, 0.60), (0.20, 0.70), (0.12, 0.76), (0.0, 0.78)], 48, c, zt))
    add("steel", cyl_vf((c[0], c[1], zt + 0.78), (c[0], c[1], zt + 0.95), 0.07, 24))
    add("ring", revolve([(0.0, 0.95), (0.13, 0.95), (0.13, 0.99), (0.0, 0.99)], 32, c, zt))
    # fuel manifold ring where the kerosene enters the wall, at the bottom of the cooled part
    rm = PROF(-0.62) + HW + CD + JK + 0.035
    tor = []
    for k in range(65):
        a = 2 * math.pi * k / 64
        tor.append((c[0] + rm * math.cos(a), c[1] + rm * math.sin(a), zt - 0.62))
    add("steel", tube_vf(tor[:-1] + [tor[0]], 0.032, 14))
    # turbopump on the +x side (rotated with the engine), its gas generator and the black exhaust duct
    ca, sa = math.cos(rot), math.sin(rot)

    def P(dx, dy, dz):
        return (c[0] + dx * ca - dy * sa, c[1] + dx * sa + dy * ca, zt + dz)
    add("pump", cyl_vf(P(0.40, -0.30, 0.42), P(0.40, 0.26, 0.42), 0.12, 32))
    for yy in (-0.27, -0.05, 0.16):
        add("ring", cyl_vf(P(0.40, yy, 0.42), P(0.40, yy + 0.04, 0.42), 0.135, 32))
    add("pump", cyl_vf(P(0.40, 0.26, 0.42), P(0.40, 0.36, 0.42), 0.075, 24))
    add("steel", tube_vf([P(0.40, -0.30, 0.42), P(0.40, -0.40, 0.48), P(0.36, -0.42, 0.70), P(0.30, -0.40, 0.95),
                          P(0.25, -0.38, 1.10)], 0.07, 18))                   # oxygen inlet from above
    add("steel", tube_vf([P(0.30, 0.00, 0.30), P(0.22, -0.02, 0.45), P(0.15, -0.02, 0.62)], 0.045, 16))
    add("steel", tube_vf([P(0.40, 0.10, 0.30), P(0.36, 0.14, 0.0), P(0.32, 0.10, -0.40), P(0.24, 0.06, -0.62)],
                         0.035, 14))                                          # kerosene down to the manifold
    add("pump", cyl_vf(P(0.24, 0.24, 0.10), P(0.24, 0.24, 0.36), 0.055, 24))  # gas generator
    duct = [P(0.40, 0.36, 0.42), P(0.46, 0.42, 0.30), P(0.50, 0.40, 0.0), P(0.52, 0.34, -0.40),
            P(0.56, 0.26, -0.90), P(0.60, 0.20, -1.40), P(0.62, 0.18, -1.62)]
    pts = np.array([np.array(duct[0]) + (np.array(duct[1]) - np.array(duct[0])) * s for s in np.linspace(0, 1, 4)][:-1]
                   + [np.array(duct[i]) + (np.array(duct[i + 1]) - np.array(duct[i])) * s
                      for i in range(1, len(duct) - 1) for s in np.linspace(0, 1, 6)[:-1]] + [np.array(duct[-1])])
    add("duct", tube_vf(pts, 0.06, 20))
    for sg in (-1, 1):                                                        # steering actuators
        add("steel", cyl_vf(P(-0.05, 0.28 * sg, 0.30), P(-0.05, 0.46 * sg, 1.05), 0.03, 14))


# ---------------------------------------------------------------- the rocket, pad and tower
def rocket_parts():
    parts = []
    add = lambda mk, vf: parts.append((mk, *vf))  # noqa: E731
    ax = AX
    R = R_ROCKET
    zb = Z_HS
    # nine engines: eight on a ring, one in the middle; the one at 135 deg is the target (detailed)
    pos = [(ax[0] + RING * math.cos(math.radians(a)), ax[1] + RING * math.sin(math.radians(a)), a)
           for a in range(0, 360, 45)] + [(ax[0], ax[1], 0.0)]
    for x, y, a in pos:
        det = abs(x - ENG_C[0]) < 1e-6 and abs(y - ENG_C[1]) < 1e-6
        engine(parts, (x, y), Z_T, detail=det, rot=0.0 if det else math.radians(a))
    # heat shield with holes around the nozzles, quilted blankets (boots) round each one
    add("shield", plate_with_holes(ax, R - 0.02, [(x, y, 0.36) for x, y, _ in pos], zb - 0.06, zb + 0.02))
    for x, y, _ in pos:
        add("blanket", revolve([(0.34, -0.05), (0.36, -0.05), (0.36, 0.05), (0.30, 0.12), (0.26, 0.12)], 40,
                               (x, y), Z_T - 0.30))
    # skirt around the engine bay (black) and the first-stage skin (white): walls 4 cm thick (stylised)
    tw = 0.04
    add("black", revolve([(R - tw, zb - 0.06), (R, zb - 0.06), (R, zb + 2.2), (R - tw, zb + 2.2)], 128))
    for k in range(4):                                                         # octaweb beams
        a = math.radians(22.5 + 45 * k)
        add("struct", obox_vf((ax[0], ax[1], zb + 0.55), (2 * R - 0.1, 0.12, 0.35), a))
    add("struct", revolve([(0.6, zb + 0.3), (0.75, zb + 0.3), (0.75, zb + 0.9), (0.6, zb + 0.9)], 64, ax))
    z1, z2, z3, z4 = zb + 2.2, zb + 18.0, zb + 40.0, zb + 42.0                 # RP-1 | common dome | LOX | top
    add("white", revolve([(R - tw, z1), (R, z1), (R, z4), (R - tw, z4)], 128, ax))
    # domes (elliptical shells, 4 cm): kerosene tank bottom (convex down), common bulkhead (convex down),
    # oxygen tank top (convex up)
    def dome(zr, h, sign, mk):
        n = 24
        th = np.linspace(0, math.pi / 2, n)
        outer = [((R - tw) * math.cos(t), zr + sign * h * math.sin(t)) for t in th]
        inner = [((R - tw) * math.cos(t) * 0.985, zr + sign * (h - tw) * math.sin(t) + sign * 0.0) for t in th]
        poly = [(R - tw, zr)] + outer[1:] + [(0.0, zr + sign * h)] + [(0.0, zr + sign * (h - tw))] + inner[::-1][1:]
        poly = [(max(0.0, r), z) for r, z in poly]
        add(mk, revolve(poly, 96, ax))
    dome(z1 + 1.0, 1.0, -1, "alu")
    dome(z2, 1.0, -1, "alu")
    dome(z3, 1.0, +1, "alu")
    # the oxygen pipe (downcomer) from the common dome through the kerosene to the engine bay
    rp = 0.30
    add("alu", revolve([(rp - 0.02, zb + 1.0), (rp, zb + 1.0), (rp, z2 - 1.0 + 0.04), (rp - 0.02, z2 - 1.0 + 0.04)],
                       64, ax))
    add("lox", revolve([(0.0, zb + 1.0 + GAP), (rp - 0.02 - GAP, zb + 1.0 + GAP), (rp - 0.02 - GAP, z2 - 1.0 + 0.02),
                        (0.0, z2 - 1.0 + 0.02)], 64, ax))
    # kerosene: from the bottom dome up to 0.4 m under the common dome's low point; ring round the pipe
    zf0 = z1 + 1.0
    n = 24
    th = np.linspace(0, math.pi / 2, n)
    bot = [((R - tw) * math.cos(t) * 0.985 - GAP, zf0 - (1.0 - tw) * math.sin(t) + GAP) for t in th]
    bot = [(max(rp + GAP, r), z) for r, z in bot if r > rp + GAP]
    top_z = z2 - 1.0 - 0.4
    poly = [(rp + GAP, bot[-1][1]), (rp + GAP, top_z), (R - tw - GAP, top_z)] + [(r, z) for r, z in bot]
    add("fuel_bulk", revolve(poly, 96, ax))
    # liquid oxygen: fills the common dome's bowl and the tank up to 1 m under the top
    lo = [((R - tw) * math.cos(t) * 0.985 - GAP, z2 - (1.0 - tw) * math.sin(t) + 0.0 + 0.002) for t in th]
    poly = [(0.0, z2 - 1.0 + tw + 0.002)] + [(r, z + 0.0) for r, z in lo[::-1][1:]] + [(R - tw - GAP, z3 - 1.0),
                                                                                      (0.0, z3 - 1.0)]
    poly = [(max(0.0, r), z) for r, z in poly]
    add("lox", revolve(poly, 96, ax))
    for k in range(3):                                                         # helium bottles in the oxygen
        a = math.radians(30 + 120 * k)
        cx, cy = ax[0] + 0.9 * math.cos(a), ax[1] + 0.9 * math.sin(a)
        add("copv", revolve([(0.0, -0.95)] + [(0.28 * math.cos(t), -0.65 - 0.3 * math.sin(t)) for t in
                                               np.linspace(0, math.pi / 2, 8)[::-1][:-1]] +
                            [(0.28, -0.65), (0.28, 0.65)] + [(0.28 * math.cos(t), 0.65 + 0.3 * math.sin(t))
                                                             for t in np.linspace(0, math.pi / 2, 8)[1:-1]] +
                            [(0.0, 0.95)], 32, (cx, cy), z3 - 2.6))
    # landing legs (folded) and grid fins
    for k in range(4):
        a = math.radians(45 + 90 * k)
        cx, cy = ax[0] + (R + 0.10) * math.cos(a), ax[1] + (R + 0.10) * math.sin(a)
        add("black", obox_vf((cx, cy, zb + 5.0), (0.16, 0.9, 9.4), a))
        add("black", obox_vf((ax[0] + (R + 0.24) * math.cos(a), ax[1] + (R + 0.24) * math.sin(a), zb + 0.9),
                             (0.3, 0.5, 1.2), a))
    for k in range(4):
        a = math.radians(90 * k)
        cx, cy = ax[0] + (R + 0.75) * math.cos(a), ax[1] + (R + 0.75) * math.sin(a)
        for i in range(6):
            off = -0.55 + 0.22 * i
            add("steel", obox_vf((cx + off * -math.sin(a), cy + off * math.cos(a), z4 - 1.4), (1.2, 0.03, 1.15), a))
        for i in range(6):
            add("steel", obox_vf((cx, cy, z4 - 1.95 + 0.22 * i), (1.2, 1.15, 0.03), a))
    # interstage (black), second stage (white, with its two tanks), payload fairing with a satellite inside
    z5, z6, z7, z8 = z4, z4 + 6.0, z4 + 14.5, z4 + 27.5
    add("black", revolve([(R - tw, z5), (R, z5), (R, z6), (R - tw, z6)], 128, ax))
    add("white", revolve([(R - tw, z6), (R, z6), (R, z7), (R - tw, z7)], 128, ax))
    add("alu", revolve([(0.0, z6 + 4.0), (R - tw - GAP, z6 + 4.0), (R - tw - GAP, z6 + 4.05), (0.0, z6 + 4.05)],
                       96, ax))
    add("fuel_bulk", revolve([(0.0, z6 + 0.6), (R - tw - GAP, z6 + 0.6), (R - tw - GAP, z6 + 3.6), (0.0, z6 + 3.6)],
                             96, ax))
    add("lox", revolve([(0.0, z6 + 4.4), (R - tw - GAP, z6 + 4.4), (R - tw - GAP, z7 - 0.8), (0.0, z7 - 0.8)], 96,
                       ax))
    og = [(R, z7)] + [(R * math.cos(t) ** 0.6 if t < math.pi / 2 - 1e-6 else 0.0, z7 + 6.0 + 7.0 * math.sin(t))
                      for t in np.linspace(0, math.pi / 2, 20)]
    poly = [(R, z7), (R, z7 + 6.0)] + og[2:] + [(0.0, z8 - 0.04)] + [
        (max(0.0, r - tw), z - tw) for r, z in og[2:][::-1]] + [(R - tw, z7 + 6.0), (R - tw, z7)]
    add("white", revolve(poly, 128, ax))
    add("gold", box_vf((ax[0] - 0.9, ax[1] - 0.9, z7 + 1.2), (ax[0] + 0.9, ax[1] + 0.9, z7 + 4.4)))
    add("solar", box_vf((ax[0] - 0.95, ax[1] - 0.8, z7 + 1.6), (ax[0] - 0.9 - GAP * 0 - 0.001, ax[1] + 0.8,
                                                                    z7 + 4.2)))
    add("solar", box_vf((ax[0] + 0.901, ax[1] - 0.8, z7 + 1.6), (ax[0] + 0.95, ax[1] + 0.8, z7 + 4.2)))
    add("steel", cyl_vf((ax[0], ax[1], z7 + 4.4), (ax[0], ax[1], z7 + 4.9), 0.35, 24))
    add("struct", revolve([(0.9, z7 + 0.1), (1.3, z7 + 0.1), (0.95, z7 + 1.2), (0.6, z7 + 1.2)], 64, ax))
    # dark bands (paint) round the first stage
    for zz in (zb + 2.2, zb + 18.2):
        add("black", revolve([(R + 0.001, zz), (R + 0.012, zz), (R + 0.012, zz + 0.5), (R + 0.001, zz + 0.5)], 128,
                             ax))
    # ---- the pad: concrete with a flame trench running out to +x, a steel launch mount, the hold-down clamps
    px0, px1, py0, py1 = ax[0] - 12.0, ax[0] + 12.0, ax[1] - 12.0, ax[1] + 12.0
    tx0, ty = ax[0] - 3.5, 3.2
    add("concrete", box_vf((px0, py0, FLOOR), (px1, py1, FLOOR + 1.0)))
    add("concrete", box_vf((px0, py0, FLOOR + 1.0), (tx0, py1, PAD_TOP)))
    add("concrete", box_vf((tx0, py0, FLOOR + 1.0), (px1, ax[1] - ty, PAD_TOP)))
    add("concrete", box_vf((tx0, ax[1] + ty, FLOOR + 1.0), (px1, py1, PAD_TOP)))
    add("scorch", box_vf((tx0 + 0.01, ax[1] - ty + 0.01, FLOOR + 1.0), (px1, ax[1] + ty - 0.01, FLOOR + 1.08)))
    mount_r0, mount_r1 = 2.4, 3.1
    add("mount", revolve([(mount_r0, PAD_TOP), (mount_r1, PAD_TOP), (mount_r1, PAD_TOP + 0.9),
                          (mount_r0, PAD_TOP + 0.9)], 96, ax))
    for k in range(8):                                                         # mount legs on the trench walls
        a = math.radians(22.5 + 45 * k)
        x, y = ax[0] + 2.75 * math.cos(a), ax[1] + 2.75 * math.sin(a)
        if abs(y - ax[1]) < ty + 0.3 and x > tx0 - 0.3:
            continue
        add("mount", box_vf((x - 0.3, y - 0.3, FLOOR + 1.0), (x + 0.3, y + 0.3, PAD_TOP)))
    for k in range(4):                                                         # hold-down clamps
        a = math.radians(45 + 90 * k)
        x, y = ax[0] + 2.05 * math.cos(a), ax[1] + 2.05 * math.sin(a)
        add("clamp", obox_vf((x, y, PAD_TOP + 1.9), (0.5, 0.4, 2.0), a))
    # ---- the tower: a square steel lattice beside the rocket with a swing arm
    tc = (ax[0] - 9.0, ax[1] + 9.0)
    hw = 1.6
    top = 37.0
    for sx in (-1, 1):
        for sy in (-1, 1):
            add("tower", box_vf((tc[0] + sx * hw - 0.18, tc[1] + sy * hw - 0.18, PAD_TOP),
                                (tc[0] + sx * hw + 0.18, tc[1] + sy * hw + 0.18, top)))
    zz = PAD_TOP + 3.0
    k = 0
    while zz < top - 0.5:
        for (a, b) in (((-1, -1), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1))):
            pa = np.array([tc[0] + a[0] * hw, tc[1] + a[1] * hw, zz])
            pb = np.array([tc[0] + b[0] * hw, tc[1] + b[1] * hw, zz])
            add("tower", cyl_vf(pa, pb, 0.08, 8))
            add("tower", cyl_vf(pa + np.array([0, 0, 0.1]), pb + np.array([0, 0, 2.9]), 0.05, 8))
        zz += 3.0
        k += 1
    for za in (top - 14.0, -8.0):
        add("tower", box_vf((tc[0] + hw, tc[1] - 0.6, za), (ax[0] - R - 0.6, tc[1] + 0.6, za + 0.5)))
    add("tower", box_vf((tc[0] - hw - 0.3, tc[1] - hw - 0.3, top), (tc[0] + hw + 0.3, tc[1] + hw + 0.3, top + 0.6)))
    return parts



# ---------------------------------------------------------------- fire and steam (glow shells, drawn by emission)
def plume_parts():
    """(material key, verts, faces): the nine exhaust jets, the merged column into the trench, the fire running out
    of the trench, and the steam cloud beyond it."""
    parts = []
    add = lambda mk, vf: parts.append((mk, *vf))  # noqa: E731
    ax = AX
    z_exit = Z_T - 1.77
    pos = [(ax[0] + RING * math.cos(math.radians(a)), ax[1] + RING * math.sin(math.radians(a)))
           for a in range(0, 360, 45)] + [ax]
    for x, y in pos:
        # bright core with shock diamonds, then the orange jet
        add("jet_core", revolve([(0.0, 0.0)] + [(0.40 * (1 - s) + 0.06 * s + 0.05 * math.sin(s * 14) ** 2, -1.4 * s)
                                               for s in np.linspace(0, 1, 30)] + [(0.0, -1.4)], 32, (x, y),
                                z_exit - 0.002))
        add("jet", revolve([(0.0, 0.0)] + [(0.455 + 0.25 * s ** 0.8, -2.6 * s) for s in np.linspace(0, 1, 24)]
                           + [(0.0, -2.6)], 32, (x, y), z_exit - 0.001))
    # the merged column down into the trench
    add("column", revolve([(0.0, z_exit - 0.6)] + [(2.0 + 0.9 * s, z_exit - 0.6 - (z_exit - FLOOR - 1.6) * s)
                                                   for s in np.linspace(0, 1, 16)] + [(0.0, FLOOR + 1.0)], 48, ax))
    # fire running out of the trench (+x) and lifting as it leaves the pad
    path = [(ax[0], ax[1], FLOOR + 2.6), (ax[0] + 3.0, ax[1], FLOOR + 2.3), (ax[0] + 7.0, ax[1], FLOOR + 2.3),
            (ax[0] + 11.0, ax[1], FLOOR + 2.6), (ax[0] + 15.0, ax[1], FLOOR + 3.8), (ax[0] + 19.0, ax[1], FLOOR + 6.5),
            (ax[0] + 23.0, ax[1], FLOOR + 10.5)]
    pts, rad = [], []
    for i in range(len(path) - 1):
        for s in np.linspace(0, 1, 8)[:-1]:
            pts.append(np.array(path[i]) + (np.array(path[i + 1]) - np.array(path[i])) * s)
    pts.append(np.array(path[-1]))
    n = len(pts)
    rad = [1.6 + 4.4 * (k / (n - 1)) ** 1.3 for k in range(n)]
    add("trench_fire", tube_vf(pts, rad, 32))
    add("trench_core", tube_vf(pts[:n - 10], [r * 0.5 for r in rad[:n - 10]], 24))
    # steam: a cloud of round puffs rising beyond the pad
    g = np.random.default_rng(7)
    for k in range(110):
        u = g.uniform(0, 1)
        x = ax[0] + 21.0 + 16.0 * u + g.normal(0, 1.2)
        y = ax[1] + g.normal(0, 3.0 + 7.0 * u)
        z = FLOOR + 6.0 + 26.0 * u ** 1.2 + g.normal(0, 2.0)
        r = 3.0 + 6.5 * u + g.uniform(0, 2.0)
        add("steam_hot" if u < 0.45 else "steam", ell_vf((x, y, z), (r, r * 0.9, r * 0.85), 24, 12))
    return parts

if __name__ == "__main__":
    import time
    t0 = time.time()
    P = rocket_parts()
    nv = sum(len(v) for _, v, _ in P)
    nf = sum(len(f) for _, _, f in P)
    print("parts", len(P), "verts", nv, "faces", nf, "time", round(time.time() - t0, 1))
    print("T", T, "cell", CELL, "axis", AX, "Z_HS", Z_HS)
    from collections import Counter
    print(Counter(mk for mk, _, _ in P))
