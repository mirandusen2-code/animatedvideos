"""Shot timeline for "Why is the ocean salty?", derived from the narration timing.

The city runs on its own clock (tc): frame 0 is tc = 0; the loop shot runs at negative tc with the same camera
(linear in tc), the same salt level and the same periodic grain sprays, so it flows straight into frame 0.
Picture and sound read the same event functions below.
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

CITY_O = (0.0, 0.0, 0.0)
DIO_O = (20000.0, 0.0, 0.0)
ROCK_O = (30000.0, 0.0, 0.0)
JUG_O = (40000.0, 0.0, 0.0)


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


# ---------------------------------------------------------------- word times
T_DRIED, T_OCEAN, T_SALT0, T_BURY, T_LAND, T_EARTH, T_500, T_DEEP = (
    W("hook", w) for w in ("dried", "ocean", "salt", "bury", "land", "earth", "500", "deep"))
T_WHY, T_SEA, T_SALTY, T_BLAME, T_ROCKS = (W("why", w) for w in ("why", "sea", "salty", "blame", "rocks"))
T_RAINW, T_SLIGHTLY, T_ACIDIC, T_SLOWLY, T_DISSOLVES, T_FREES, T_THEIRSALT = (
    W("rain", w) for w in ("rain", "slightly", "acidic", "slowly", "dissolves", "frees", "salt"))
T_RIVERS, T_CARRY, T_TOSEA, T_SOLITTLE, T_TASTE, T_FRESH = (
    W("river", "rivers"), W("river", "carry"), W("river", "sea"), W("river", "little"), W("river", "taste"),
    W("river", "fresh"))
T_DEADSEA, T_DEAD, T_WATER, T_ESCAPES, T_EVAP, T_CANT = (
    W("deadend", "sea"), W("deadend", "dead"), W("deadend", "water"), W("deadend", "escapes"),
    W("deadend", "evaporating"), W("deadend", "can"))
T_MILLIONS, T_YEARS, T_PILED, T_ALMOST, T_HALF, T_CUP, T_EVERY, T_GALLON = (
    W("pileup", w) for w in ("millions", "years", "piled", "almost", "half", "cup", "every", "gallon"))
T_STOPPED, T_RISING, T_SINKS, T_SEAFLOOR, T_FAST, T_ARRIVES = (
    W("balance", w) for w in ("stopped", "rising", "sinks", "seafloor", "fast", "arrives"))
T_THATS, T_WHYL = W("loop", "that"), W("loop", "why")

# ---------------------------------------------------------------- shot cut times
C1 = T_BURY[0] - 0.08                        # hook close-up -> aerial: 500 ft of salt over all the land
C2 = L["hook"][1] + 0.12                     # -> diorama: why is the sea salty? blame the rocks
C3 = L["why"][1] + 0.12                      # -> macro: rain dissolves the rock and frees its salt
C4 = L["rain"][1] + 0.12                     # -> diorama: the river carries a little salt to the sea
C5 = L["river"][1] + 0.12                    # -> the sea: a dead end, water evaporates, salt stays
C6 = L["deadend"][1] + 0.12                  # -> time-lapse: millions of years, the salt piles up
C7 = T_ALMOST[0] - 0.12                      # -> kitchen: half a cup in every gallon
C8 = L["pileup"][1] + 0.12                   # -> the sea floor: salt sinks in as fast as it arrives
C9 = L["balance"][1] + 0.12                  # -> loop: the city, just before frame 0

# rock events
T_RAIN0 = C3 - 0.35                          # drops already falling as the shot opens
T_HERODROP = T_DISSOLVES[0] - 0.02           # the hero drop hits the boulder centre ("dissolves")
T_FREE_HERO = T_FREES[0] + 0.02              # its salt pops out ("frees")
ROCK_T1 = C4

# kitchen events
CUP_HALF_Z = 0.26 + 0.77                     # inner radius 1.73 in -> 1 cup (14.4 in^3) = 1.54 in of salt
CUP_FULL_Z = 0.26 + 1.54
T_POUR0 = C7 + 0.15
T_POUR1 = T_CUP[1] + 0.05                    # the cup reaches the half line on "cup"

# city: the salt level rises; streams of salt pour down
LEV0, LEV_RATE = 280.0, 14.0                 # ft at tc = 0, ft/s
STREAM_XY = [(-118, -312), (70, 190), (-470, 320), (360, -90), (-760, -40), (620, 520), (180, 980)]
STREAM_R = [16, 30, 25, 22, 26, 30, 36]


def _shots():
    D, R, J = DIO_O, ROCK_O, JUG_O
    return [
        # t0, t1, set, loc0, loc1, tgt0, tgt1, lens
        (0.0, C1, "city", None, None, None, None, 20),
        (C1, C2, "city", (-640, -1080, 720), (-560, -960, 700), (0, 250, 380), (0, 250, 470), 24),
        (C2, C3, "dio", add(D, (1, -52, 15)), add(D, (-13, -29, 17)), add(D, (1, 0, 3)), add(D, (-16, 0, 10)), 22),
        (C3, C4, "rock", add(R, (0.3, -17, 13.5)), add(R, (0.6, -13.5, 11.0)), add(R, (0, 1.5, 5.0)),
         add(R, (0, 0.5, 5.0)), 35),
        (C4, C5, "dio", add(D, (-20, -14, 27)), add(D, (-5, -17, 25)), add(D, (-12, 1, 8)), add(D, (3, 3, 1.5)), 24),
        (C5, C6, "dio", add(D, (18, -36, 3)), add(D, (17, -31, 9)), add(D, (17, 0, -2.5)), add(D, (16, 0, 5)), 24),
        (C6, C7, "dio", add(D, (16, -31, -2)), add(D, (16, -26, -3)), add(D, (16, 0, -4)), add(D, (16, 0, -4)), 28),
        (C7, C8, "jug", add(J, (-1.4, -36, 10)), add(J, (2.2, -19, 6.5)), add(J, (-1.4, 0, 5.0)), add(J, (2.8, -3.5, 2.0)),
         45),
        (C8, C9, "dio", add(D, (19, -25, -5.5)), add(D, (20, -21, -6.8)), add(D, (19, 0, -8.4)), add(D, (20, 0, -8.8)),
         24),
        (C9, DUR, "city", None, None, None, None, 20),
    ]


SHOTS = _shots()
S_WIDE, S_WHY, S_RAIN, S_RIVER, S_DEAD, S_PILE, S_JUG, S_BAL = range(1, 9)
SET_OF = [s[2] for s in SHOTS]
LOOP_I = len(SHOTS) - 1


def shot_index(t):
    for i, s in enumerate(SHOTS):
        if t < s[1]:
            return i
    return len(SHOTS) - 1


# ---------------------------------------------------------------- city
def city_state(t):
    """(tc, salt level in ft)."""
    i = shot_index(t)
    if i == S_WIDE:
        x = smoother((t - C1) / (T_DEEP[1] - C1))
        return t, lerp(340.0, 500.0, x)
    tc = t - DUR if i == LOOP_I else t
    return tc, LEV0 + LEV_RATE * tc


CAM0_LOC = np.array([-300.0, -560.0, LEV0 + 26.0])
CAM0_VEL = np.array([7.0, 16.0, LEV_RATE + 1.5])
CAM0_TGT = np.array([-10.0, 0.0, 345.0])


def cam0(tc):
    """Hook camera, riding just above the rising salt; linear in tc, so the loop shot flows into frame 0."""
    return tuple(CAM0_LOC + CAM0_VEL * tc), tuple(CAM0_TGT + np.array([0.0, 0.0, 9.0]) * tc), 20.0


# ---------------------------------------------------------------- diorama
def dio_state(t):
    i = shot_index(t)
    st = dict(sun=1.05, cloud=0.25 * t, rain=0.0, salt=0.32, sink=None, sed=0.0, riv=1.0, vap=0.0)
    if i == S_WHY:
        st["rain"] = smoother((t - T_ROCKS[0] + 0.3) / 0.5)
    elif i == S_RIVER:
        st["rain"] = 1.0
    elif i == S_DEAD:
        st["rain"] = 0.6
        st["vap"] = smoother((t - T_ESCAPES[0] + 0.1) / 0.45)
    elif i == S_PILE:
        x = (t - C6) / (C7 - C6)
        st.update(rain=0.6, vap=1.0, sun=1.05 + 7.5 * x * x, cloud=0.25 * t + 6 * x,
                  salt=lerp(0.32, 1.0, smoother(x * 1.15)))
    elif i == S_BAL:
        x = (t - C8) / (C9 - C8)
        st.update(vap=0.7, salt=1.0, sink=(t - C8), sed=lerp(0.25, 1.0, smoother(x)))
    return st


# ---------------------------------------------------------------- kitchen
def cup_fill(t):
    """Salt height in the measuring cup (inches above its floor)."""
    return (CUP_HALF_Z - 0.26) * smoother((t - T_POUR0) / (T_POUR1 - T_POUR0)) if t > T_POUR0 else 0.0


def pouring(t):
    return T_POUR0 < t < T_POUR1 + 0.1


# ---------------------------------------------------------------- cameras
def camera(t):
    i = shot_index(t)
    t0, t1, _s, p0, p1, a0, a1, lens = SHOTS[i]
    if i in (0, LOOP_I):
        tc, _lev = city_state(t)
        return cam0(tc)
    x = clamp((t - t0) / (t1 - t0))
    u = smoother(x) * 0.6 + 0.4 * x
    return lerpv(p0, p1, u), lerpv(a0, a1, u), lens


def shake(t):
    return 0.0


if __name__ == "__main__":
    print("NFRAMES", NFRAMES, "DUR", round(DUR, 2))
    for k, s in enumerate(SHOTS):
        print(k, s[2], round(s[0], 2), round(s[1], 2), int(math.ceil(s[0] * FPS - 1e-9)))
