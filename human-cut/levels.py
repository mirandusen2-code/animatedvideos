"""Level table and cut timeline for "Cutting a Human in Half Until the Smallest Thing".

The box starts 2 m tall around a 6 ft figure. Cut k (1-based) splits along axis (k-1) % 3 (x, y, z in turn), so the
box's longest edge halves every third cut: size(c) = 2 m * 2^-floor(c/3). 350 cuts reach the Planck length.
Everything here is pure Python (no bpy): the scene, the overlays and the sound all read the same timeline.
"""
import math

FPS = 30
S0 = 2.0                      # starting box edge (m)
PLANCK = 1.616e-35
NCUTS = 350                   # 3 * log2(2 / 1.616e-35) = 349.4

# key, first cut index c0 (cuts done when the level starts), title, fact lines (swap mid-level), why line, kind,
# background (top, bottom) colours, seconds per cut
LEVELS = [
    ("human", 0, "A HUMAN", ["About 6 feet tall, 37 trillion cells", "206 bones hold it all up"],
     "Everything you are is built from smaller parts.", "mesh", ((0.98, 0.93, 0.88), (0.93, 0.84, 0.78)), 1.15),
    ("thigh", 6, "THE THIGH", ["The biggest muscles in your body", "Wrapped around one long bone"],
     "Muscles pull on bones: that's how you move.", "mesh", ((0.99, 0.90, 0.88), (0.94, 0.80, 0.78)), 1.1),
    ("femur", 12, "THE THIGH BONE", ["The longest, strongest bone you have", "Hard outside, soft inside"],
     "A hollow tube is light but hard to bend.", "field", ((0.97, 0.93, 0.86), (0.90, 0.84, 0.74)), 1.05),
    ("spongy", 18, "SPONGY BONE", ["A honeycomb of thin struts", "Strong where the forces push"],
     "Struts grow along the lines of stress.", "field", ((0.97, 0.92, 0.88), (0.91, 0.80, 0.76)), 1.05),
    ("marrow", 24, "RED MARROW", ["Your blood factory", "About 2 million red blood cells made every second"],
     "Old blood cells wear out, so new ones never stop.", "field", ((0.98, 0.88, 0.88), (0.92, 0.74, 0.76)), 1.0),
    ("cells", 36, "MARROW CELLS", ["Young blood cells packed together", "Each one on its way to the blood"],
     "They squeeze into the blood through tiny gaps.", "field", ((0.97, 0.88, 0.92), (0.89, 0.75, 0.84)), 1.0),
    ("stem", 48, "A STEM CELL", ["It can become any kind of blood cell", "Red cells, white cells, platelets"],
     "One stem cell can make millions of blood cells.", "mesh", ((0.95, 0.88, 0.95), (0.86, 0.76, 0.88)), 1.1),
    ("rbc", 51, "A RED BLOOD CELL", ["No nucleus: it's pushed out to make room", "Lives about 120 days"],
     "The dimpled disc shape lets it bend through capillaries.", "mesh",
     ((0.99, 0.87, 0.86), (0.93, 0.72, 0.72)), 1.1),
    ("inside", 57, "INSIDE THE CELL", ["Packed with hemoglobin", "About 270 million molecules in one cell"],
     "Hemoglobin is what carries oxygen.", "field", ((0.98, 0.86, 0.84), (0.91, 0.70, 0.68)), 0.95),
    ("hemo", 81, "ONE HEMOGLOBIN", ["Four chains, four iron atoms", "Each iron grabs one oxygen molecule"],
     "That's how your lungs' oxygen reaches every cell.", "mesh", ((0.98, 0.89, 0.82), (0.92, 0.76, 0.66)), 1.1),
    ("heme", 87, "THE HEME", ["A flat ring with iron in the middle", "Rings like this make blood red"],
     "The ring holds the iron just right to grab oxygen.", "mesh", ((0.98, 0.91, 0.80), (0.92, 0.80, 0.62)), 1.1),
    ("iron", 96, "ONE IRON ATOM", ["26 electrons around a tiny nucleus", "The same iron as in a nail"],
     "Iron came from dying stars.", "mesh", ((0.93, 0.92, 0.98), (0.80, 0.80, 0.93)), 1.1),
    ("empty", 105, "ALMOST EMPTY SPACE", ["The nucleus is 30,000 times smaller than the atom",
                                         "If the atom were a stadium, the nucleus would be a pea"],
     "Matter is almost all empty space.", "field", ((0.90, 0.92, 0.98), (0.75, 0.80, 0.93)), 0.55),
    ("nucleus", 141, "THE IRON NUCLEUS", ["26 protons and 30 neutrons", "Almost all of the atom's mass"],
     "The strong force glues them together.", "mesh", ((0.99, 0.92, 0.88), (0.94, 0.80, 0.74)), 1.1),
    ("proton", 147, "ONE PROTON", ["Three quarks, held by gluons", "Two up quarks, one down quark"],
     "Gluons pull harder the farther quarks get apart.", "mesh", ((0.99, 0.90, 0.92), (0.94, 0.76, 0.82)), 1.1),
    ("quark", 156, "A QUARK", ["Smaller than any experiment can measure", "Maybe it has no size at all"],
     "Nobody has ever pulled a single quark out.", "mesh", ((0.97, 0.88, 0.94), (0.88, 0.74, 0.88)), 1.0),
    ("unknown", 177, "NOBODY KNOWS WHAT'S DOWN HERE", ["Past halfway: 173 cuts to go", "No experiment can see this small",
                                                     "Smaller than anything ever measured"],
     "Physics has no tested answer below here.", "field", ((0.92, 0.89, 0.98), (0.80, 0.76, 0.94)), 0.36),
    ("strings", 326, "STRINGS?", ["One unproven idea: tiny vibrating strings"],
     "Different vibrations would be different particles.", "field", ((0.90, 0.90, 0.99), (0.76, 0.77, 0.95)), 0.9),
    ("foam", 338, "QUANTUM FOAM?", ["Here space itself may start to bubble"],
     "At this scale, gravity and quantum physics collide.", "field", ((0.95, 0.95, 1.0), (0.84, 0.84, 0.96)), 1.0),
    ("smallest", 347, "THE SMALLEST PIECE", ["Barely bigger than the Planck length", "One more cut?"],
     "Below this, length itself may stop making sense.", "field", ((0.96, 0.96, 1.0), (0.86, 0.86, 0.96)), 1.4),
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
        if LEVELS[li][0] == "unknown":            # accelerate through the unknown, slow down again near strings
            u = (k - LEVELS[li][1]) / (326 - LEVELS[li][1])
            d = 0.75 - 0.45 * math.sin(math.pi * min(1.0, u))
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
