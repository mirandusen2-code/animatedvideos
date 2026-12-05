"""Shot timeline for "Why do golf balls have dimples?", derived from the narration timing.

The strike runs on its own clock: real time tau = SLOW * tc, where tc = t in the hook shot and tc = t - DUR in the
loop shot, so the loop flows straight into frame 0 (the moment of greatest squash). Picture and sound read the same
event functions below. Units: feet.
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

LAB_O = (5000.0, 0.0, 0.0)            # wind-tunnel studio
COURSE_O = (0.0, 0.0, 0.0)            # tee at the origin, target line along +x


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


# ---------------------------------------------------------------- word times
T_GOLF, T_DIMPLES0, T_FLY0, T_TWICE0, T_SMOOTH0 = (W("hook", w) for w in ("golf", "dimples", "fly", "twice", "smooth"))
T_WHY, T_LITTLE, T_DENTS, T_HELP, T_REAL, T_ENEMY, T_AIR0 = (
    W("why", w) for w in ("why", "little", "dents", "help", "real", "enemy", "air"))
T_SMOOTHB, T_AIR1, T_PEELS, T_EARLY, T_HUGE, T_SWIRLING, T_WAKE1 = (
    W("smooth", w) for w in ("smooth", "air", "peels", "early", "huge", "swirling", "wake"))
T_WAKE2, T_LOW, T_PRESSURE, T_PULLS, T_BACKWARD = (W("drag", w) for w in ("wake", "low", "pressure", "pulls", "backward"))
T_DIMPLES, T_STIR, T_NEXT, T_THIN, T_CHURNING, T_LAYER = (
    W("dimples", w) for w in ("dimples", "stir", "next", "thin", "churning", "layer"))
T_CHURN2, T_CLINGS, T_LONGER, T_WRAPS, T_FARTHER, T_BACK = (
    W("cling", w) for w in ("churning", "clings", "longer", "wraps", "farther", "back"))
T_SHRINKS, T_DRAG, T_DROPS, T_HALF, T_AND, T_FLIES, T_TWICE = (
    W("result", "shrinks"), W("result", "drag"), W("result", "drops"), W("result", "half"), W("result", "and"),
    W("result", "flies"), W("result", "twice"))
T_THATS, T_WHYL = W("loop", "that"), W("loop", "why")

# ---------------------------------------------------------------- shot cut times
C1 = T_TWICE0[0] - 0.08                     # strike -> tracer view: twice as far
C2 = L["hook"][1] + 0.12                    # -> lab: why would dents help?
C3 = L["why"][1] + 0.12                     # -> smooth ball: air peels off, big wake
C4 = L["smooth"][1] + 0.12                  # -> low pressure wake, drag arrow
C5 = L["drag"][1] + 0.12                    # -> dimples macro: thin churning layer
C6 = L["dimples"][1] + 0.12                 # -> dimpled ball: flow clings, wake shrinks
C7 = L["cling"][1] + 0.12                   # -> both balls compared: drag halves
C8 = T_AND[0] - 0.06                        # -> tracer view: flies twice as far
C9 = L["result"][1] + 0.12                  # -> loop: the club swinging in, just before frame 0


def _shots():
    return [(0.0, C1, "course"), (C1, C2, "course"), (C2, C3, "lab"), (C3, C4, "lab"), (C4, C5, "lab"),
            (C5, C6, "lab"), (C6, C7, "lab"), (C7, C8, "lab"), (C8, C9, "course"), (C9, DUR, "course")]


SHOTS = _shots()
S_HIT = 0
S_TRAJ, S_WHY, S_SMOOTH, S_DRAG, S_DIMPLE, S_CLING, S_COMPARE, S_FLY = range(1, 9)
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


# ---------------------------------------------------------------- the strike (real scale)
RB = 0.07                     # ball radius (1.68 in diameter)
TEE_H = 0.10                  # ball bottom this high above the turf
BALL_Z = TEE_H + RB
SLOW = 0.004                  # slow motion: 1 s on screen = 4 ms of real time
VC = 150.0                    # club head speed, ft/s (~100 mph)
VB = 235.0                    # ball speed, ft/s (~160 mph)
LAUNCH = math.radians(12.0)
DIR = np.array([math.cos(LAUNCH), 0.0, math.sin(LAUNCH)])
TC0, TC1 = -0.00025, 0.00020  # contact window (real s); greatest squash at tau = 0
SQ = 0.17


def strike_tc(t):
    return t - DUR if shot_index(t) == LOOP_I else t


def squash(tau):
    if TC0 < tau < TC1:
        return SQ * math.sin(math.pi * (tau - TC0) / (TC1 - TC0))
    return 0.0


def ball_travel(tau):
    d = TC1 - TC0
    if tau <= TC0:
        return 0.0
    if tau <= TC1:
        return VB * (tau - TC0) ** 2 / (2 * d)
    return VB * d / 2 + VB * (tau - TC1)


def ball_pos(tau):
    return np.array([0.0, 0.0, BALL_Z]) + DIR * ball_travel(tau)


def face_x(tau):
    """x of the club face (plane facing +x), measured at ball height."""
    if tau <= TC0:
        return -RB + VC * (tau - TC0)
    if tau <= TC1:
        return ball_pos(tau)[0] - RB * (1 - squash(tau))
    return ball_pos(TC1)[0] - RB + 0.75 * VC * (tau - TC1)


def cam_hit(tc):
    """Low camera ahead of the tee, beside the target line, looking back at the strike; linear in tc."""
    b = ball_pos(SLOW * tc)                                  # follow the ball so it stays big after it leaves the face
    loc = (b[0] + 0.50, -0.40 - 0.03 * max(tc, 0.0), b[2] + 0.04)
    tgt = (b[0] - 0.02, 0.0, b[2] + 0.01)
    return loc, tgt, 55.0


# ---------------------------------------------------------------- flights on the course (tracer view)
CARRY_D, APEX_D = 750.0, 95.0          # dimpled: ~250 yd carry
CARRY_S, APEX_S = 375.0, 48.0          # smooth: about half as far
Y_S = 10.0                             # the smooth ball flies a little to the right


def flight(u, carry, apex, y=0.0):
    """Position along a drag-shaped flight (steeper descent), u in 0..1."""
    u = clamp(u)
    x = carry * (1 - (1 - u) ** 1.35) / 1.0
    z = apex * 4 * u * (1 - u) * (1 + 0.35 * (u - 0.5)) + BALL_Z
    return np.array([x, y * u, max(z, 0.07)])


def flight_u(t):
    """Progress of both flights in the tracer shots (same clock for both balls; the smooth one lands earlier)."""
    i = shot_index(t)
    if i not in (S_TRAJ, S_FLY):
        return 0.0, 0.0
    t0, t1 = SHOTS[i][0], SHOTS[i][1]
    span = (t1 - t0) - 0.35
    ud = clamp((t - t0) / span)
    ud = 1 - (1 - ud) ** 1.6
    return clamp(ud * 1.0), clamp(ud * 1.55)          # dimpled, smooth (lands at ~65 % of the time)


def cam_course(t):
    i = shot_index(t)
    x = shot_x(t)
    u = smoother(x) * 0.6 + 0.4 * x
    loc = lerpv((-55.0, -14.0, 16.0), (-45.0, -12.0, 20.0), u)
    tgt = lerpv((330.0, 2.0, 38.0), (360.0, 2.0, 34.0), u)
    return loc, tgt, 24.0


# ---------------------------------------------------------------- the wind tunnel (2D flow slice in the x-z plane)
RL = 1.0                                       # lab ball radius
LO = np.array(LAB_O)
TOP_O = LO + np.array([0.0, 0.0, 2.45])        # compare shot: smooth ball on top
BOT_O = LO + np.array([0.0, 0.0, -2.45])       # dimpled ball below
U_FLOW = 2.4                                   # flow speed on screen (ball radii per second)

SEP_SMOOTH = 82.0                              # separation angle from the front stagnation point (deg)
SEP_DIMPLED = 118.0
WAKE_SMOOTH = 1.18                             # far wake half-width (ball radii)
WAKE_DIMPLED = 0.55
DRAG_SMOOTH = 2.3                              # drag arrow lengths (ft): about half for the dimpled ball
DRAG_DIMPLED = 1.15


def flow_params(t):
    """(separation angle deg, wake half-width, drag arrow length, ball kind) for the single lab ball."""
    i = shot_index(t)
    if i == S_CLING:
        m = smoother((t - T_CLINGS[0] + 0.05) / max(0.6, T_FARTHER[1] - T_CLINGS[0]))
        return (lerp(SEP_SMOOTH, SEP_DIMPLED, m), lerp(WAKE_SMOOTH, WAKE_DIMPLED, m),
                lerp(DRAG_SMOOTH, DRAG_DIMPLED, m), "dimpled")
    if i == S_DIMPLE:
        return SEP_DIMPLED, WAKE_DIMPLED, DRAG_DIMPLED, "dimpled"
    return SEP_SMOOTH, WAKE_SMOOTH, DRAG_SMOOTH, ("dimpled" if i == S_WHY else "smooth")


def body_half(x, sep_deg, wake_w, r=RL):
    """Half-thickness of the ball plus its separated wake (the region the outer flow goes around)."""
    th = math.radians(sep_deg)
    xs = -r * math.cos(th)
    bs = r * math.sin(th)
    if x <= -r:
        return 0.0
    if x <= xs:
        return math.sqrt(max(0.0, r * r - x * x))
    u = x - xs
    # leave the surface along its tangent, then relax towards the far wake width
    slope = -xs / max(bs, 1e-6) * 1.0 if sep_deg > 90 else 0.25
    lw = 1.1 * r
    return max(0.0, bs + (wake_w * r - bs) * (1 - math.exp(-u / lw)) + slope * u * math.exp(-u / (0.5 * r)) * 0.0)


def wake_sep_pt(sep_deg, r=RL, side=1):
    th = math.radians(sep_deg)
    return np.array([-r * math.cos(th), 0.0, side * r * math.sin(th)])


XS_GRID = np.linspace(-6.0, 9.0, 361)


def stream_z(z0, sep_deg, wake_w, r=RL):
    """z(x) of the streamline that starts far upstream at height z0 (sign kept), on XS_GRID."""
    b = np.array([body_half(x, sep_deg, wake_w, r) for x in XS_GRID])
    b2 = b * b
    k = np.exp(-0.5 * (np.arange(-30, 31) * (XS_GRID[1] - XS_GRID[0]) / (0.22 * r)) ** 2)
    k /= k.sum()
    bs2 = np.convolve(np.pad(b2, 30, mode="edge"), k, mode="valid")
    bs2 = np.maximum(bs2, b2)
    return np.sign(z0) * np.sqrt(z0 * z0 + bs2 * (1.0 + 0.10 * np.exp(-abs(z0) / r)))


def lab_cam(t):
    i = shot_index(t)
    x = shot_x(t)
    u = smoother(x) * 0.6 + 0.4 * x
    o = LO
    if i == S_WHY:
        return tuple(o + lerpv((-2.6, -6.2, 0.9), (-1.6, -5.2, 0.5), u)), tuple(o + np.array([0.2, 0.0, 0.0])), 28.0
    if i in (S_SMOOTH, S_DRAG):
        a = lerpv((1.2, -10.5, 0.8), (1.6, -9.6, 0.4), u) if i == S_SMOOTH else lerpv((1.8, -9.6, 0.2), (2.0, -9.0, 0.0), u)
        return tuple(o + np.array(a)), tuple(o + np.array([1.4, 0.0, 0.0])), 24.0
    if i == S_DIMPLE:
        # profile view along the top of the ball: the dimples show as scallops on the silhouette,
        # the churning layer as a thin bright band just above it, dark grid behind
        a = lerpv((-0.05, -2.3, 1.08), (0.15, -2.1, 1.06), u)
        return tuple(o + np.array(a)), tuple(o + np.array([0.05, 0.0, 0.93])), 32.0
    if i == S_CLING:
        a = lerpv((1.4, -9.8, 0.6), (1.6, -9.4, 0.2), u)
        return tuple(o + np.array(a)), tuple(o + np.array([1.4, 0.0, 0.0])), 24.0
    if i == S_COMPARE:
        a = lerpv((1.7, -19.5, 0.3), (1.9, -18.6, 0.0), u)
        return tuple(o + np.array(a)), tuple(o + np.array([1.7, 0.0, 0.0])), 26.0
    raise ValueError(i)


def camera(t):
    i = shot_index(t)
    if i in (S_HIT, LOOP_I):
        return cam_hit(strike_tc(t))
    if i in (S_TRAJ, S_FLY):
        return cam_course(t)
    return lab_cam(t)


def shake(t):
    return 0.0


if __name__ == "__main__":
    print("NFRAMES", NFRAMES, "DUR", round(DUR, 2))
    for k, s in enumerate(SHOTS):
        print(k, s[2], round(s[0], 2), round(s[1], 2), int(math.ceil(s[0] * FPS - 1e-9)))
