"""Level table and cut timeline for "Cutting a Smartphone in Half Until a Quark".

The box starts 16 cm on a side around a phone. Cut k (1-based) splits along axis (k-1) % 3 (x, y, z in turn), so the
box's longest edge halves every third cut: size(c) = 16 cm * 2^-floor(c/3). 150 cuts reach a quark (1.4e-16 m).
Every level is a real, detailed structure: no long stretch of nothing (the one empty stretch, between the atom's
inner shells and its nucleus, is raced through like the fast run in the reference).
Everything here is pure Python (no bpy): the scene, the overlays and the sound all read the same timeline.
"""
import math

FPS = 30
S0 = 0.16                     # starting box edge (m)
NCUTS = 150                   # 0.16 m * 2^-50 = 1.4e-16 m, inside a proton, at the quark level
PLANCK = 1.616e-35

# key, first cut index c0 (cuts done when the level starts), title, fact lines (swap mid-level), why line, kind,
# background (top, bottom) colours, seconds per cut (x TEMPO)
LEVELS = [
    ("phone", 0, "A SMARTPHONE", ["About 6 inches of glass, metal and chips",
                                  "Millions of times faster than Apollo 11's computer"],
     "Everything it does happens in parts too small to see.", "mesh",
     ((0.94, 0.95, 0.98), (0.82, 0.85, 0.93)), 1.1),
    ("inside", 6, "INSIDE THE PHONE", ["Most of the space is battery", "The brain sits on a board smaller than a card"],
     "A battery stores energy in thin layers packed tight.", "mesh", ((0.95, 0.94, 0.98), (0.84, 0.82, 0.93)), 1.1),
    ("board", 12, "THE LOGIC BOARD", ["Hundreds of parts packed on both sides",
                                      "Some are smaller than a grain of sand"],
     "Tiny capacitors smooth the power so the chips don't glitch.", "mesh",
     ((0.90, 0.97, 0.92), (0.76, 0.90, 0.80)), 1.1),
    ("chip", 18, "THE MAIN CHIP", ["Memory is stacked right on top", "Hundreds of solder balls connect it"],
     "Short wires make signals faster and save power.", "mesh", ((0.96, 0.95, 0.90), (0.87, 0.86, 0.76)), 1.1),
    ("die", 24, "THE SILICON DIE", ["Over 15 billion transistors", "A slice of almost perfectly pure silicon"],
     "Pure silicon lets tiny switches control the current exactly.", "field",
     ((0.94, 0.93, 0.99), (0.80, 0.78, 0.95)), 1.1),
    ("core", 30, "A CPU CORE", ["Billions of steps every second", "Fast memory blocks sit right beside it"],
     "Keeping data close is what makes it fast.", "field", ((0.92, 0.96, 0.99), (0.78, 0.87, 0.96)), 1.1),
    ("stack", 36, "15 LAYERS OF COPPER", ["Over 15 layers of wiring above the switches",
                                          "Thick on top, thinner and thinner below"],
     "Wires cross in separate layers, so they never touch.", "field",
     ((0.99, 0.94, 0.89), (0.94, 0.81, 0.71)), 1.1),
    ("wires", 45, "THE FINEST WIRES", ["Fewer than 100 atoms wide", "Thousands of times thinner than a hair"],
     "Thinner wires let more transistors fit in the same space.", "field",
     ((0.99, 0.95, 0.91), (0.93, 0.83, 0.75)), 1.1),
    ("transistors", 54, "TRANSISTORS", ["Rows of tiny switches, side by side", "Each flips billions of times a second"],
     "On and off is all a computer needs: 1 and 0.", "field", ((0.92, 0.95, 0.99), (0.78, 0.84, 0.95)), 1.1),
    ("fet", 60, "ONE TRANSISTOR", ["Current flows through a thin silicon fin",
                                   "The gate wraps around it on three sides"],
     "The gate's voltage opens or closes the path.", "mesh", ((0.93, 0.97, 0.96), (0.78, 0.90, 0.88)), 1.1),
    ("gate", 66, "THE GATE", ["Its insulator is only a few atoms thick", "Thinner than the wall of a cell"],
     "A thinner insulator gives the gate a stronger grip.", "mesh", ((0.97, 0.94, 0.99), (0.87, 0.80, 0.95)), 1.1),
    ("crystal", 72, "A SILICON CRYSTAL", ["Atoms in a perfect repeating pattern", "Every atom holds 4 neighbours"],
     "A perfect pattern lets electrons move in a predictable way.", "mesh",
     ((0.92, 0.95, 0.99), (0.76, 0.83, 0.95)), 1.1),
    ("atom", 84, "ONE SILICON ATOM", ["14 electrons in 3 shells", "The 4 outer ones make all the bonds"],
     "Those 4 bonds are why silicon forms crystals.", "mesh", ((0.93, 0.92, 0.98), (0.80, 0.80, 0.93)), 1.1),
    ("inner", 93, "THE INNER SHELLS", ["2 electrons pulled in very close", "The nucleus is still 10,000 times smaller"],
     "The nucleus pulls the inner electrons hardest.", "mesh", ((0.92, 0.91, 0.98), (0.78, 0.78, 0.92)), 1.1),
    ("empty", 99, "ALMOST EMPTY SPACE", ["Nothing but faint electron haze", "An atom is 99.9999999999% empty"],
     "Matter feels solid because electrons repel each other.", "field",
     ((0.90, 0.92, 0.98), (0.75, 0.80, 0.93)), 0.55),
    ("nucleus", 132, "THE NUCLEUS", ["14 protons and 14 neutrons", "99.97% of the atom's mass"],
     "The strong force holds them together, beating the protons' push.", "mesh",
     ((0.99, 0.92, 0.88), (0.94, 0.80, 0.74)), 1.1),
    ("proton", 138, "ONE PROTON", ["Two up quarks and one down quark", "Most of its mass is energy, not quarks"],
     "E = mc²: the energy of the gluons becomes mass.", "mesh", ((0.99, 0.90, 0.92), (0.94, 0.76, 0.82)), 1.1),
    ("quark", 144, "A QUARK", ["No one has measured any size", "If it has one, it's under 1/1,000 of a proton"],
     "This is the smallest thing we know of.", "mesh", ((0.97, 0.88, 0.94), (0.88, 0.74, 0.88)), 1.25),
]
KEYS = [lv[0] for lv in LEVELS]

LEVEL_HOLD = 2.0              # still frames at the start of a level while its title fades in
INTRO = 1.4                   # first cut after this (frame 0 already shows the figure and the title)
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
            d = 0.62 - 0.32 * math.sin(math.pi * min(1.0, u))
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
