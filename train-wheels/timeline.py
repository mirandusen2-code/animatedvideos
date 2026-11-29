"""Shot timeline for "How trains steer without a steering wheel", derived from the narration timing.

The train world runs on its own clock (tc): frame 0 is tc = 0; the loop shot runs at negative tc with the same camera
rule (linear in tc), the same train position and the same periodic pebble kicks, so it flows straight into frame 0.
Picture and sound read the same event functions below. Units: feet.
"""
import json
import math
import os
import re

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TIMING = json.load(open(os.path.join(HERE, "vo", "timing.json")))
L = {k: tuple(v) for k, v in TIMING["lines"].items()}
WORDS = TIMING["words"]

FPS = 30
NFRAMES = round((L["loop"][1] + 0.07) * FPS)
DUR = NFRAMES / FPS

WORLD_O = (0.0, 0.0, 0.0)
LAB_O = (20000.0, 0.0, 0.0)            # straight test track along +x through LAB_O
CURVE_O = (20300.0, 0.0, 0.0)          # curved test track: starts at CURVE_O heading +x, turns left about (0, RC)


def W(line, word, n=0):
    a, b = L[line]
    k = 0
    for s, e, w, *_ in WORDS:
        if a - 0.01 <= s <= b + 0.01 and re.sub(r"[^a-z0-9]", "", w.lower()).startswith(word.lower()):
            if k == n:
                return s, e
            k += 1
    raise KeyError((line, word, n))


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def smoother(x):
    x = clamp(x)
    return x * x * x * (x * (6 * x - 15) + 10)


def lerp(a, b, x):
    return a + (b - a) * x


def lerpv(a, b, x):
    return tuple(lerp(p, q, x) for p, q in zip(a, b))


def add(*v):
    return tuple(float(sum(c)) for c in zip(*v))


# ---------------------------------------------------------------- geometry shared by picture and overlays
GAUGE = 4.708                 # 4 ft 8.5 in
R0 = 1.5                      # wheel radius at the nominal tread point (36 in wheel)
K_CONE = 0.5                  # tread taper drawn in the lab (exaggerated; real ~1:20)
RC = 24.0                     # lab curve radius (centreline)
ARC = math.pi / 2             # lab curve: a quarter circle
D_EQ = R0 * GAUGE / (2 * K_CONE * RC)       # outward shift where the coned wheelset rolls the curve without slip
RW = 700.0                    # world track radius (a big circle, run counter-clockwise)
CANT = 0.5                    # outer rail raised 6 in
V_TRAIN = 70.0                # ft/s (~48 mph)
V_CAM = 64.0
S_NOSE0 = 0.0                 # arc position of the loco nose at tc = 0
CAM_LEAD = 13.0               # the hook camera rides this far ahead of the nose at tc = 0

# ---------------------------------------------------------------- word times
T_TRAINS, T_STEER, T_CURVES, T_NO, T_STEERING, T_USING, T_TRICK, T_HIDDEN, T_WHEELS = (
    W("hook", w) for w in ("trains", "steer", "curves", "no", "steering", "using", "trick", "hidden", "wheels"))
T_WHY, T_HARD, T_BOTH, T_LOCKED, T_SOLID, T_AXLE, T_ALWAYS, T_TURN, T_TOGETHER = (
    W("why", w) for w in ("why", "hard", "both", "locked", "solid", "axle", "always", "turn", "together"))
T_CURVE, T_OUTER, T_LONGER, T_OUTERW, T_FARTHER = (
    W("curve", "curve"), W("curve", "outer"), W("curve", "longer"), W("curve", "outer", 1), W("curve", "farther"))
T_FLAT, T_SKID, T_SCREECH, T_BEND1 = (W("skid", w) for w in ("flat", "skid", "screech", "bend"))
T_CONES, T_WIDE, T_INSIDE, T_NARROW, T_OUTSIDE = (W("cone", w) for w in ("cones", "wide", "inside", "narrow", "outside"))
T_SLIDES, T_OUTWARD, T_WIDEP, T_INNER, T_NARROWP = (
    W("shift", "slides"), W("shift", "outward"), W("shift", "wide"), W("shift", "inner"), W("shift", "narrow"))
T_WIDER, T_MORE, T_EVERY, T_STEERS, T_BEND2 = (W("steer", w) for w in ("wider", "more", "every", "steers", "bend"))
T_STRAIGHT, T_SAME, T_CENTERED, T_FLANGES, T_HARDLY, T_TOUCH = (
    W("center", w) for w in ("straight", "same", "centered", "flanges", "hardly", "touch"))
T_THATS, T_HOW = W("loop", "that"), W("loop", "how")

# ---------------------------------------------------------------- shot cut times
C1 = T_USING[0] - 0.08                       # chase -> wheel close-up: "using a trick hidden in their wheels"
C2 = L["hook"][1] + 0.12                     # -> lab: one solid axle, both wheels turn together
C3 = L["why"][1] + 0.12                      # -> lab curve from above: the outer rail is longer
C4 = L["curve"][1] + 0.12                    # -> flat wheels skid and spark
C5 = L["skid"][1] + 0.12                     # -> coned wheels, front view
C6 = L["cone"][1] + 0.12                     # -> in the curve: slides outward, big / small rolling circle
C7 = L["shift"][1] + 0.12                    # -> it steers itself around the bend
C8 = L["steer"][1] + 0.12                    # -> straight track: self-centering, flange gap
C9 = L["center"][1] + 0.12                   # -> loop: the train, just before frame 0


# ---------------------------------------------------------------- world: train on the big circle
def arc_pt(s, n=0.0, z=0.0):
    """Point at arc length s along the centreline, n ft to the left (towards the centre), z ft up."""
    a = s / RW
    r = RW - n
    return np.array([r * math.cos(a), r * math.sin(a), z])


def arc_dir(s):
    a = s / RW
    return np.array([-math.sin(a), math.cos(a), 0.0])


def cant_z(n):
    """Track surface lift at lateral offset n (outer rail at n = -GAUGE/2 raised CANT)."""
    return CANT * (0.5 - n / GAUGE)


def world_tc(t):
    i = shot_index(t)
    return t - DUR if i == LOOP_I else t


def nose_s(tc):
    return S_NOSE0 + V_TRAIN * tc


def _shots():
    return [
        # t0, t1, set
        (0.0, C1, "world"),
        (C1, C2, "world"),
        (C2, C3, "lab"),
        (C3, C4, "lab"),
        (C4, C5, "lab"),
        (C5, C6, "lab"),
        (C6, C7, "lab"),
        (C7, C8, "lab"),
        (C8, C9, "lab"),
        (C9, DUR, "world"),
    ]


SHOTS = _shots()
S_WHEEL, S_WHY, S_CURVE, S_SKID, S_CONE, S_SHIFT, S_STEER, S_CENTER = range(1, 9)
SET_OF = [s[2] for s in SHOTS]
LOOP_I = len(SHOTS) - 1


def shot_index(t):
    for i, s in enumerate(SHOTS):
        if t < s[1]:
            return i
    return len(SHOTS) - 1


def shot_x(t):
    i = shot_index(t)
    t0, t1 = SHOTS[i][0], SHOTS[i][1]
    return clamp((t - t0) / (t1 - t0))


# ---------------------------------------------------------------- lab: the wheelset state per shot
def curve_pt(alpha, n=0.0, z=0.0):
    """Lab curve: angle alpha along the arc (0 at the start), n ft to the left of the centreline."""
    r = RC - n
    return np.array(CURVE_O) + np.array([r * math.sin(alpha), RC - r * math.cos(alpha), z])


def lab_state(t):
    """Wheelset in the lab: dict(track='straight'|'curve', pos=(x,y) of the axle centre on the track plane,
    heading, shift (lateral, + = left), spin (rad), kind='cone'|'flat')."""
    i = shot_index(t)
    t0 = SHOTS[i][0]
    a = t - t0
    st = dict(track="straight", kind="cone", shift=0.0, heading=0.0, x=0.0, y=0.0, spin=0.0, alpha=None)
    if i == S_WHY:
        s = 4.0 * a
        st.update(x=s, spin=s / R0)
    elif i == S_CURVE:
        st.update(track="curve", alpha=0.0, spin=0.0)
    elif i == S_SKID:
        al = min(ARC * 0.85, 0.20 * a)
        st.update(track="curve", kind="flat", alpha=al, spin=al * RC / R0)
    elif i == S_CONE:
        st.update(spin=0.35 * a)
    elif i == S_SHIFT:
        x = smoother((t - T_SLIDES[0] + 0.05) / 0.7)
        st.update(track="curve", alpha=0.0, shift=-D_EQ * x, spin=0.35 * a)
    elif i == S_STEER:
        al = min(ARC * 0.92, 0.17 * a)
        st.update(track="curve", alpha=al, shift=-D_EQ, spin=al * RC / R0)
    elif i == S_CENTER:
        u = max(0.0, t - (T_STRAIGHT[0] + 0.3))
        s = 6.0 * a
        st.update(x=s, spin=s / R0, shift=-0.27 * math.exp(-u / 1.1) * math.cos(2 * math.pi * u / 1.9))
    return st


def rolling_radius(side, shift, kind="cone"):
    """side +1 = left wheel, -1 = right wheel; shift + = wheelset moved left."""
    k = K_CONE if kind == "cone" else 0.0
    return R0 + k * side * shift


def axle_frame(t):
    """(centre xyz, heading, roll) of the lab wheelset."""
    st = lab_state(t)
    rl = rolling_radius(+1, st["shift"], st["kind"])
    rr = rolling_radius(-1, st["shift"], st["kind"])
    roll = math.asin((rl - rr) / GAUGE)
    zc = 0.5 * (rl + rr)
    if st["track"] == "curve":
        al = st["alpha"]
        p = curve_pt(al, st["shift"], zc)
        hd = al
    else:
        p = np.array(LAB_O) + np.array([st["x"], st["shift"], zc])
        hd = 0.0
    return p, hd, roll


def local_to_world(p, hd, v):
    c, s = math.cos(hd), math.sin(hd)
    return np.array([p[0] + c * v[0] - s * v[1], p[1] + s * v[0] + c * v[1], p[2] + v[2]])


def contact_pt(t, side):
    """Wheel-rail contact point of one lab wheel (world)."""
    st = lab_state(t)
    p, hd, _r = axle_frame(t)
    return local_to_world(np.array([p[0], p[1], 0.0]), hd, (0.0, side * GAUGE / 2 - st["shift"], 0.0))


# sparks under the skidding wheel
def sparking(t):
    return shot_index(t) == S_SKID and t > T_SKID[0] - 0.1


# ---------------------------------------------------------------- cameras
def _look(loc, tgt, lens):
    return tuple(float(v) for v in loc), tuple(float(v) for v in tgt), lens


def cam_world(tc):
    """Hook camera: rides beside the outer rail ahead of the loco nose, looking back at it; linear in tc."""
    sc = S_NOSE0 + CAM_LEAD + V_CAM * tc
    loc = arc_pt(sc, -(GAUGE / 2 + 8.0), 6.0)
    tgt = arc_pt(nose_s(tc) - 6.0, 0.5, 6.5)
    return _look(loc, tgt, 20.0)


def bogie_s(tc):
    return nose_s(tc) - 12.0          # leading bogie centre of the loco


def camera(t):
    i = shot_index(t)
    x = shot_x(t)
    u = smoother(x) * 0.6 + 0.4 * x
    if i in (0, LOOP_I):
        return cam_world(world_tc(t))
    if i == S_WHEEL:
        tc = world_tc(t)
        sb = bogie_s(tc)
        sw = sb + 4.25                                     # leading wheelset
        loc = arc_pt(sw + lerp(7.0, 4.0, u), -(GAUGE / 2 + lerp(7.5, 5.0, u)), lerp(2.3, 1.8, u))
        tgt = arc_pt(sw + 0.4, -GAUGE / 2, lerp(1.2, 0.9, u))
        return _look(loc, tgt, lerp(32.0, 38.0, u))
    if i == S_CURVE:
        c = np.array(CURVE_O)
        return _look(c + lerpv((2.0, -18.0, 25.0), (6.0, -15.0, 23.0), u), c + lerpv((9.0, 6.5, 0.0), (11.0, 8.0, 0.0), u),
                     22.0)
    p, hd, _r = axle_frame(t)
    pg = np.array([p[0], p[1], 0.0])
    if i == S_WHY:
        loc = local_to_world(pg, hd, lerpv((9.0, -9.5, 4.2), (6.5, -7.0, 3.2), u))
        return _look(loc, local_to_world(pg, hd, (0.0, 0.0, 1.3)), 24.0)
    if i == S_SKID:
        loc = local_to_world(pg, hd, lerpv((-6.0, -13.0, 6.0), (-3.0, -11.5, 4.5), u))
        return _look(loc, local_to_world(pg, hd, (0.5, 0.6, 0.6)), 24.0)
    if i in (S_CONE, S_SHIFT):
        if i == S_CONE:
            c = np.array(LAB_O) + np.array([0.0, 0.0, 0.0])
            loc = c + np.array(lerpv((10.5, -1.0, 2.6), (9.5, -0.5, 2.2), u))
            return _look(loc, c + np.array([0.0, 0.0, 1.2]), 16.0)
        c0 = curve_pt(0.0)
        loc = c0 + np.array(lerpv((-8.5, -5.5, 3.6), (-7.5, -4.8, 3.2), u))
        return _look(loc, c0 + np.array([0.6, 0.3, 1.0]), 20.0)
    if i == S_STEER:
        loc = local_to_world(pg, hd, lerpv((-8.0, -12.0, 10.0), (-6.0, -10.0, 8.0), u))
        return _look(loc, local_to_world(pg, hd, (2.0, 0.0, 0.5)), 22.0)
    if i == S_CENTER:
        loc = local_to_world(pg, hd, lerpv((8.5, -6.0, 1.6), (7.0, -4.6, 1.2), u))
        return _look(loc, local_to_world(pg, hd, (0.0, -1.2, 0.6)), 24.0)
    raise ValueError(i)


def shake(t):
    return 0.0


if __name__ == "__main__":
    print("NFRAMES", NFRAMES, "DUR", round(DUR, 2), "D_EQ", round(D_EQ, 3))
    for k, s in enumerate(SHOTS):
        print(k, s[2], round(s[0], 2), round(s[1], 2), int(math.ceil(s[0] * FPS - 1e-9)))
