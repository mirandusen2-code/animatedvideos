"""Level table and cut timeline for "Cutting a Firing Rocket in Half Until the Smallest Thing".

The box starts 80 m on a side around a rocket on its pad, engines running (a static fire). Cut k (1-based) splits along
axis (k-1) % 3 (x, y, z in turn), so the box's longest edge halves every third cut: size(c) = 80 m * 2^-floor(c/3).
177 cuts reach a quark (1.4e-16 m). The cuts dive into one engine's combustion chamber wall, through the cooling
channels and the copper liner, into one copper atom.
Everything here is pure Python (no bpy): the scene, the overlays and the sound all read the same timeline.
"""
import math

FPS = 30
S0 = 80.0                     # starting box edge (m)
NCUTS = 177                   # 80 m * 2^-59 = 1.4e-16 m, inside a proton, at the quark level
PLANCK = 1.616e-35

# key, first cut index c0 (cuts done when the level starts), title, fact lines (swap mid-level), why line, kind,
# background (top, bottom) colours, seconds per cut (x TEMPO)
NIGHT = ((0.15, 0.19, 0.34), (0.03, 0.04, 0.10))
FIRE = ((0.30, 0.13, 0.08), (0.07, 0.03, 0.03))
METAL = ((0.10, 0.22, 0.26), (0.02, 0.05, 0.07))
ATOMC = ((0.12, 0.12, 0.32), (0.03, 0.03, 0.10))
LEVELS = [
    ("rocket", 0, "A ROCKET, ENGINES FIRING", ["A static fire: full power, held down by clamps",
                                               "About 70 m tall, over 90% of it propellant"],
     "Testing on the ground catches problems before launch day.", "mesh", NIGHT, 1.1),
    ("booster", 6, "THE BOOSTER", ["Two giant tanks: kerosene and liquid oxygen",
                                   "The oxygen is colder than -180 °C"],
     "Chilled to a liquid, oxygen packs into a much smaller tank.", "mesh",
     ((0.14, 0.20, 0.36), (0.03, 0.05, 0.11)), 1.1),
    ("engines", 12, "NINE ENGINES", ["Together: about 7,600 kN of thrust",
                                     "They burn over 2 tonnes of propellant a second"],
     "With nine, the rocket can still fly if one engine fails.", "mesh", FIRE, 1.1),
    ("engine", 15, "ONE ENGINE", ["Its turbopump spins 36,000 times a minute",
                                  "The bell-shaped nozzle is open at the bottom"],
     "The pump forces fuel in at high pressure: more thrust from a small engine.", "mesh", FIRE, 1.1),
    ("chamber", 18, "THE COMBUSTION CHAMBER", ["Kerosene and oxygen burn at over 3,000 °C",
                                               "Pressure: about 100 times the air around you"],
     "That's hot enough to melt the chamber's own metal.", "mesh",
     ((0.34, 0.12, 0.06), (0.08, 0.02, 0.02)), 1.1),
    ("throat", 24, "THE THROAT", ["The narrowest point: the gas hits the speed of sound",
                                  "It leaves the nozzle at about 10,000 km/h"],
     "Squeezing the gas through a narrow neck makes it race out faster.", "mesh", FIRE, 1.1),
    ("wall", 30, "THE COOLED WALL", ["Hundreds of tiny channels inside the wall",
                                     "The fuel flows through them before it burns"],
     "The cold fuel carries the heat away, so the wall survives.", "mesh",
     ((0.24, 0.14, 0.10), (0.05, 0.03, 0.03)), 1.1),
    ("channel", 39, "ONE COOLING CHANNEL", ["About 1 mm wide, full of rushing kerosene",
                                            "A copper wall thinner than a coin holds off the flame"],
     "Copper moves heat faster than almost any other metal.", "mesh",
     ((0.26, 0.16, 0.10), (0.06, 0.03, 0.03)), 1.1),
    ("grains", 51, "COPPER GRAINS", ["The copper is a mosaic of tiny crystals",
                                     "Each colour: crystals pointing a different way"],
     "Many small grains make the metal tough instead of brittle.", "field", METAL, 1.1),
    ("cells", 60, "INSIDE ONE GRAIN", ["Every firing heats and cools the wall",
                                       "That builds up tangles inside the crystal"],
     "This slow wear is why engines are inspected between flights.", "field", METAL, 1.1),
    ("disloc", 72, "DISLOCATIONS", ["Lines where rows of atoms are out of step",
                                    "Bending copper moves billions of them"],
     "They slide easily, which is why copper bends instead of shattering.", "field",
     ((0.12, 0.20, 0.30), (0.02, 0.04, 0.08)), 1.1),
    ("clusters", 84, "CHROMIUM CLUSTERS", ["A pinch of chromium in the copper",
                                           "It gathers in clusters a few nm wide"],
     "They pin the dislocations, so the hot copper stays strong.", "field",
     ((0.14, 0.18, 0.30), (0.03, 0.04, 0.08)), 1.1),
    ("crystal", 102, "A COPPER CRYSTAL", ["Atoms stacked like oranges at a market",
                                         "Each atom touches 12 neighbours"],
     "A sea of free electrons flows between them, carrying the heat.", "mesh", ATOMC, 1.1),
    ("atom", 111, "ONE COPPER ATOM", ["29 electrons around a tiny nucleus",
                                      "Its outermost electron roams free in the metal"],
     "That roaming electron is why copper conducts so well.", "mesh", ATOMC, 1.1),
    ("inner", 120, "THE INNER SHELLS", ["28 electrons packed in close",
                                        "The nucleus is still thousands of times smaller"],
     "The 29 protons pull the inner electrons in hard.", "mesh", ((0.14, 0.11, 0.32), (0.03, 0.03, 0.10)), 1.1),
    ("empty", 126, "ALMOST EMPTY SPACE", ["Nothing but faint electron haze", "An atom is 99.9999999999% empty"],
     "Matter feels solid because electrons repel each other.", "field",
     ((0.08, 0.08, 0.22), (0.01, 0.01, 0.05)), 0.5),
    ("nucleus", 159, "THE NUCLEUS", ["29 protons and 34 neutrons", "99.97% of the atom's mass"],
     "The strong force holds them together, beating the protons' push.", "mesh",
     ((0.32, 0.10, 0.12), (0.08, 0.02, 0.04)), 1.1),
    ("proton", 165, "ONE PROTON", ["Two up quarks and one down quark", "Most of its mass is energy, not quarks"],
     "E = mc²: the energy of the gluons becomes mass.", "mesh", ((0.30, 0.08, 0.20), (0.07, 0.02, 0.06)), 1.1),
    ("quark", 171, "A QUARK", ["No one has measured any size", "If it has one, it's under 1/1,000 of a proton"],
     "This is the smallest thing we know of.", "mesh", ((0.22, 0.08, 0.30), (0.05, 0.02, 0.08)), 1.25),
]
KEYS = [lv[0] for lv in LEVELS]

LEVEL_HOLD = 2.0              # still frames at the start of a level while its title fades in
INTRO = 1.0                   # first cut after this (frame 0 already shows the figure and the title)
TEMPO = 0.62                  # measured on the reference: steady ~0.66-0.70 s per cut (was ~1.1 s)
END_CARD = 7.0                # dark end card


def size_at(c):
    """Longest edge of the kept box after c cuts (m)."""
    return S0 * 2.0 ** (-math.floor(c / 3))


def dims_at(c):
    """Box dimensions (x, y, z) after c cuts, as fractions of the starting box."""
    n = [(c + 2 - i) // 3 for i in range(3)]          # cuts made along each axis
    return tuple(2.0 ** -k for k in n)


def level_of_cut(c):
    """Level index for the state after c cuts."""
    i = 0
    for k, lv in enumerate(LEVELS):
        if c >= lv[1]:
            i = k
    return i


# ---------------------------------------------------------------- the timeline: one entry per cut
def _build():
    cuts = []                     # (cut number k (1-based), t_start, t_contact, t_end, axis, keep_side)
    holds = []                    # (level index, t_start, t_end)
    t = INTRO
    holds.append((0, 0.0, INTRO))
    for k in range(1, NCUTS + 1):
        li = level_of_cut(k - 1)
        if k - 1 == LEVELS[li][1] and li > 0:
            holds.append((li, t, t + LEVEL_HOLD))
            t += LEVEL_HOLD
        d = max(0.45, LEVELS[li][7] * TEMPO)       # reference pace: one cut every ~0.68 s
        if LEVELS[li][0] == "empty":              # race through the empty stretch like the reference's fast run
            u = (k - LEVELS[li][1]) / (LEVELS[li + 1][1] - LEVELS[li][1])
            d = 0.50 - 0.30 * math.sin(math.pi * min(1.0, u))
        cuts.append((k, t, t + 0.55 * d, t + d, (k - 1) % 3, 1 if (k * 7) % 5 < 3 else -1))
        t += d
    return cuts, holds, t


CUTS, HOLDS, T_LAST = _build()
T_END_CARD = T_LAST + 1.2
DUR = T_END_CARD + END_CARD
NFRAMES = int(round(DUR * FPS))


def state(t):
    """Everything the picture needs at time t.
    Returns dict: c (cuts completed, counter value), cut (index into CUTS of the active cut or None),
    phase in [0,1] through the active cut, level index, end (bool)."""
    if t >= T_END_CARD:
        return dict(c=NCUTS, cut=None, phase=0.0, level=len(LEVELS) - 1, end=True)
    c = 0
    active = None
    for i, (k, a, m, b, ax, side) in enumerate(CUTS):
        if t >= m:
            c = k
        if a <= t < b:
            active = i
    ph = 0.0
    if active is not None:
        k, a, m, b, ax, side = CUTS[active]
        ph = (t - a) / (b - a)
    lvl = level_of_cut(c if active is None else CUTS[active][0] - 1)
    return dict(c=c, cut=active, phase=ph, level=lvl, end=False)


def fmt_size(m):
    """Size label in sensible units (feet/inches at human scale, then metric, then scientific)."""
    if m >= 0.3:
        ft = m / 0.3048
        return f"{m:.2f} m ({ft:.1f} ft)" if m < 10 else f"{m:,.0f} m"
    if m >= 0.01:
        return f"{m * 100:.1f} cm ({m / 0.0254:.1f} in)"
    for unit, f in (("mm", 1e-3), ("µm", 1e-6), ("nm", 1e-9), ("pm", 1e-12), ("fm", 1e-15)):
        if m >= f:
            v = m / f
            return f"{v:.3g} {unit}" if v < 100 else f"{v:.0f} {unit}"
    e = math.floor(math.log10(m))
    return f"{m / 10 ** e:.1f} × 10^{e} m"


if __name__ == "__main__":
    print("cuts", len(CUTS), "duration", round(DUR, 1), "s", NFRAMES, "frames")
    for li, a, b in HOLDS:
        print(f"{a:7.2f}  {LEVELS[li][2]:32s} size {fmt_size(size_at(LEVELS[li][1]))}")
    print("end card", round(T_END_CARD, 2), "final size", fmt_size(size_at(NCUTS)))
