"""Per-frame geometry of the cut (pure Python, shared by the scene, the overlays and the sound).

Units:
- level units: the box at the start of a level is about 1 unit on a side, centred on the origin; each level's content
  is modelled in these units (so float precision never runs out, even 100 halvings down).
- display units: what the camera sees; a cube box at rest is BASE units on a side, standing on the floor (z = 0).
Every cut keeps the half that holds the level's target point (so the camera dives toward the next level's subject).
"""
import bisect
import json
import math
import os

import levels as L

# Phases already rendered per cut (from the first, slower timeline). A retimed cut snaps each frame's phase to the
# nearest rendered one when it is within SNAP, so the faster timeline reuses those images; others render fresh.
_PI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "phase_index.json")
PHASES = {int(k): v for k, v in json.load(open(_PI)).items()} if os.path.exists(_PI) else {}
SNAP = 0.02


def snap_phase(k, ph):
    v = PHASES.get(k)
    if not v:
        return ph
    i = bisect.bisect_left(v, ph)
    best = min((v[j] for j in (i - 1, i) if 0 <= j < len(v)), key=lambda p: abs(p - ph))
    gap = max((b - a for a, b in zip(v, v[1:])), default=0.0)       # this cut's own frame step in phase
    return best if abs(best - ph) <= max(SNAP, 0.55 * gap) else ph

BASE = 1.0

# The phone, its inside, the board and the chip are one model (built in scene.py in phone units: 1 = 16 cm, centred
# on the phone). All four levels dive to the same world point: the active side of the silicon die in the main chip.
T_WORLD = (-0.0105 / 0.16, 0.00041 / 0.16, 0.0442 / 0.16)
CHAIN = ("phone", "inside", "board", "chip")

# where each other level dives (level units); None = alternate sides
TARGETS = {
    "die": (-0.11, 0.07, 0.43),
    "core": (0.13, -0.09, 0.44),
    "stack": (0.06, 0.03, 0.05),
    "wires": (0.04, -0.06, 0.05),
    "transistors": (0.04, 0.0225, 0.06),
    "fet": (0.02, -0.06, 0.17),
    "gate": (0.011, 0.007, 0.12),
    "crystal": (0.0021, -0.0013, 0.0017),
    "atom": (0.0013, -0.0011, 0.0008),
    "inner": (0.0013, -0.0011, 0.0008),
    "empty": (0.0013, -0.0011, 0.0008),
    "nucleus": (0.11, 0.08, 0.12),
    "proton": (0.1, -0.12, 0.08),
    "quark": (0.0011, -0.0007, 0.0009),
}


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def ease_in(x):
    x = min(1.0, max(0.0, x))
    return x * x


def level_dims(c, li):
    """Box dims after c cuts, in the units of level li."""
    c0 = L.LEVELS[li][1]
    return tuple(d * 2.0 ** (c0 / 3.0) for d in L.dims_at(c))


def _centres():
    """Centre of the kept box (level units) after every cut, the side kept at each cut, and for the chain levels the
    world (phone-unit) centre and scale of each level's units."""
    cen = {}
    side = {}
    origin = {}
    w_c, w_s = (0.0, 0.0, 0.0), 1.0
    for li, lv in enumerate(L.LEVELS):
        c0 = lv[1]
        c1 = L.LEVELS[li + 1][1] if li + 1 < len(L.LEVELS) else L.NCUTS
        if lv[0] in CHAIN:
            if li > 0:
                prev_end = cen[(li - 1, c0)]
                w_c = tuple(w_c[i] + prev_end[i] * w_s for i in range(3))
                w_s = 2.0 ** (-c0 / 3.0)                  # phone units per level unit (box = 1 at c0)
            origin[lv[0]] = (w_c, w_s)
            tgt = tuple((T_WORLD[i] - w_c[i]) / w_s for i in range(3))
        else:
            tgt = TARGETS.get(lv[0])
        cc = [0.0, 0.0, 0.0]
        cen[(li, c0)] = tuple(cc)
        for k in range(c0 + 1, c1 + 1):
            a = (k - 1) % 3
            d = level_dims(k - 1, li)[a]
            if tgt is not None:
                s = 1 if tgt[a] >= cc[a] else -1
            else:
                s = L.CUTS[k - 1][5]
            if a == 2 and tgt is None:
                s = -1                                   # free levels keep the bottom half (it stays on the floor)
            cc[a] += s * d / 4.0
            cen[(li, k)] = tuple(cc)
            side[k] = s
    return cen, side, origin


CEN, SIDE, ORIGIN = _centres()


def zoom(c_eff, li):
    """Display units per level unit."""
    return BASE * 2.0 ** ((c_eff - L.LEVELS[li][1]) / 3.0)


def rest_centre(dims_disp):
    return (0.0, 0.0, dims_disp[2] / 2.0)


def frame_pose(t):
    """Dict with: level li, counter c, kept box {centre, dims, rel, zoom}, gone box (or None), knife (or None),
    flash, key (render cache key: identical keys render identical images)."""
    st = L.state(t)
    if st["end"]:
        return dict(end=True, li=st["level"], c=st["c"], key=("end",))
    if st["cut"] is None:
        c = st["c"]
        li = L.level_of_cut(c)
        z = zoom(c, li)
        dd = tuple(d * z for d in level_dims(c, li))
        box = dict(centre=rest_centre(dd), dims=dd, rel=CEN[(li, c)], zoom=z, cbox=c)
        return dict(end=False, li=li, c=c, kept=box, gone=None, knife=None, key=("rest", c), phase=None)
    k, a0, m, b0, axis, _ = L.CUTS[st["cut"]]
    ph = snap_phase(k, st["phase"])
    li = L.level_of_cut(k - 1)
    s = SIDE[k]
    rel_old = CEN[(li, k - 1)]
    rel_new = CEN[(li, k)]
    z0 = zoom(k - 1, li)
    d_old = level_dims(k - 1, li)
    dd_old = tuple(d * z0 for d in d_old)
    c_old = rest_centre(dd_old)
    PC = 0.55                                        # contact
    knife = None
    if 0.28 <= ph <= 0.80:
        knife = dict(axis=axis, side=s, u=(ph - 0.28) / (PC - 0.28), dims=dd_old, centre=c_old)
    if ph < PC:
        box = dict(centre=c_old, dims=dd_old, rel=rel_old, zoom=z0, cbox=k - 1)
        key = ("rest", k - 1) if knife is None else ("cut", k, round(ph, 4))
        return dict(end=False, li=li, c=k - 1, kept=box, gone=None, knife=knife, key=key, phase=ph)
    # after contact: the kept half eases back to the centre while the camera zooms in; the other half slides away
    half = list(dd_old)
    half[axis] /= 2.0
    off = [0.0, 0.0, 0.0]
    off[axis] = s * dd_old[axis] / 4.0
    kept_c0 = tuple(c_old[i] + off[i] for i in range(3))
    gone_c0 = tuple(c_old[i] - off[i] for i in range(3))
    u = ease((ph - 0.66) / 0.34)
    z = z0 * 2.0 ** (u / 3.0)
    dd_new = tuple(h * z / z0 for h in half)
    kept_c1 = rest_centre(dd_new)
    kc = tuple(kept_c0[i] + (kept_c1[i] - kept_c0[i]) * u for i in range(3))
    # the kept half is scaled about its own centre; the contact gap is a small push apart
    gap = 0.04 * ease((ph - PC) / 0.06) * (1 - u)
    kc = tuple(kc[i] + (s * gap if i == axis else 0.0) for i in range(3))
    kept = dict(centre=kc, dims=dd_new, rel=rel_new, zoom=z, cbox=k)
    g = ease_in((ph - PC) / 0.30)
    gone = None
    if g < 1.0:
        dirv = [0.0, 0.0, 0.0]
        dirv[axis] = -s
        if axis == 2:                               # the top half lifts away and drifts back
            dirv = [0.35, 0.55, 1.0] if s < 0 else [0.35, 0.55, -1.0]
        dist = 0.04 + 3.2 * g
        gc = tuple(gone_c0[i] + dirv[i] * dist for i in range(3))
        rel_g = list(rel_old)
        rel_g[axis] -= s * d_old[axis] / 4.0
        gone = dict(centre=gc, dims=tuple(half), rel=tuple(rel_g), zoom=z0, fade=g, cbox=k, flip=True)
    return dict(end=False, li=li, c=k, kept=kept, gone=gone, knife=knife, key=("cut", k, round(ph, 4)), phase=ph)


if __name__ == "__main__":
    import collections
    keys = collections.OrderedDict()
    for f in range(L.NFRAMES):
        p = frame_pose(f / L.FPS)
        keys.setdefault(p["key"], f)
    print("frames", L.NFRAMES, "unique renders", len(keys))
    for t in (0.5, 1.6, 1.9, 2.1, 2.4):
        p = frame_pose(t)
        print(t, p["key"], p.get("kept", {}).get("centre"), p.get("kept", {}).get("dims"), bool(p.get("gone")), bool(p.get("knife")))


FREE = ("empty",)


def anchored(bx, li):
    """For the scale-free levels: box centre and dims in units of an anchor box re-set every 12 cuts (keeps the
    numbers well inside float precision), and the zoom inside that anchor (log2) for the octave blend."""
    c0 = L.LEVELS[li][1]
    cb = bx["cbox"]
    ca = c0 + 12 * ((cb - c0) // 12)
    sc = 2.0 ** (ca / 3.0)
    rel = [0.0, 0.0, 0.0]
    for j in range(ca + 1, cb + 1):
        a = (j - 1) % 3
        s = SIDE[j]
        if bx.get("flip") and j == cb:
            s = -s
        rel[a] += s * L.dims_at(j - 1)[a] * sc / 4.0
    dims = tuple(d * sc for d in L.dims_at(cb))
    c_eff = c0 + 3.0 * math.log2(bx["zoom"] / BASE)
    return tuple(rel), dims, (c_eff - ca) / 3.0
