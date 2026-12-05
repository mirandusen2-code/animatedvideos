"""Post-production for "Cutting a Firing Rocket in Half Until the Smallest Thing": studio gradient per level, the rendered
box (RGBA) on top, level cross-fades, the counter / size / title / fact / why / scale bar, the end card, original
music and sound effects (a slice + thump on every cut), loudness -14 LUFS, H.264 1280x720 30 fps.

Usage: python3 post.py <render_dir> <out.mp4> [--preview f1,f2,...] [--from s --to s]
"""
import math
import os
import subprocess
import sys
import wave

import numpy as np
from scipy import ndimage
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import levels as L  # noqa: E402
import pose as P  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1280, 720
FONT_DIR = os.path.join(HERE, "..", "viral-hooks", "fonts")
INK = (246, 247, 252)
SUB = (170, 178, 200)
AMBER = (240, 150, 30)
WHITE = (255, 255, 255)
_f = {}


def font(size, kind="Black"):
    k = (int(size), kind)
    if k not in _f:
        _f[k] = ImageFont.truetype(os.path.join(FONT_DIR, f"Montserrat-{kind}.otf"), k[0])
    return _f[k]


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


# ---------------------------------------------------------------- timeline helpers
LEVEL_T0 = {}
for li, a, b in L.HOLDS:
    LEVEL_T0[li] = a
LEVEL_T1 = {li: (LEVEL_T0[li + 1] if li + 1 in LEVEL_T0 else L.T_END_CARD) for li in LEVEL_T0}


def level_at(t):
    li = 0
    for k, t0 in LEVEL_T0.items():
        if t >= t0:
            li = max(li, k)
    return li


def key_path(d, key):
    return os.path.join(d, "r_" + "_".join(str(x) for x in key) + ".png")


# ---------------------------------------------------------------- background
_bg = {}


def background(li):
    if li not in _bg:
        top, bot = L.LEVELS[li][6]
        y = np.linspace(0, 1, H)[:, None, None]
        a = np.array(top)[None, None] * (1 - y) + np.array(bot)[None, None] * y
        # soft light pool behind the box
        yy, xx = np.mgrid[0:H, 0:W]
        pool = np.exp(-(((xx - W * 0.5) / (W * 0.45)) ** 2 + ((yy - H * 0.5) / (H * 0.55)) ** 2))[..., None]
        a = a + 0.09 * pool
        _bg[li] = np.clip(a * 255, 0, 255).astype(np.float32) * np.ones((1, W, 1), np.float32)
    return _bg[li]


def load_render(d, key):
    p = key_path(d, key)
    if not os.path.exists(p):
        return None
    a = np.asarray(Image.open(p).convert("RGBA")).astype(np.float32)
    al = a[..., 3]
    # the shadow catcher leaves a faint veil inside the render border: lift it and fade it near the border edges
    ys, xs = np.nonzero(al > 0)
    if len(xs):
        x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
        dark = a[..., :3].max(-1) < 30
        lifted = np.clip((al - 10) / 245 * 255, 0, 255)
        al = np.where(dark, lifted, al)
        fx = np.ones(W, np.float32)
        fy = np.ones(H, np.float32)
        ramp = 70.0
        if x0 > 0:
            fx = np.minimum(fx, np.clip((np.arange(W) - x0) / ramp, 0, 1))
        if x1 < W - 1:
            fx = np.minimum(fx, np.clip((x1 - np.arange(W)) / ramp, 0, 1))
        if y0 > 0:
            fy = np.minimum(fy, np.clip((np.arange(H) - y0) / ramp, 0, 1))
        if y1 < H - 1:
            fy = np.minimum(fy, np.clip((y1 - np.arange(H)) / ramp, 0, 1))
        edge = fy[:, None] * fx[None, :]
        al = np.where(dark, al * edge, al)
    a[..., 3] = al
    return deglass(a)


def deglass(a):
    """The glass faces and soft shadows are thin, low-alpha layers that carry sample noise; smooth only those
    (premultiplied, away from solid content) so the solid objects and the edge lines stay razor sharp."""
    al = a[..., 3]
    pm = a.copy()
    pm[..., :3] *= al[..., None] / 255.0
    sm = ndimage.gaussian_filter(pm, sigma=(2.0, 2.0, 0))
    # protect fully opaque content (solid objects, edge lines) and a 3 px rim around it
    solid = ndimage.maximum_filter((al > 247).astype(np.uint8), size=7) > 0
    m = np.clip((247 - al) / 30.0, 0, 1) * (~solid)
    out = pm * (1 - m[..., None]) + sm * m[..., None]
    alo = out[..., 3]
    rgb = out[..., :3] / np.maximum(alo[..., None], 1e-3) * 255.0
    res = np.concatenate([np.clip(rgb, 0, 255), alo[..., None]], -1)
    return bilateral(res.astype(np.float32))


def bilateral(a):
    """Remove the sample speckle of the glows: find areas whose fine detail is noise (high-frequency energy spread
    over an area, but no coherent edge once smoothed) and blur only there. Lines, silhouettes and patterns stay sharp."""
    pm = a.copy()
    pm[..., :3] *= a[..., 3:4] / 255.0
    sm = ndimage.gaussian_filter(pm, sigma=(2.0, 2.0, 0))
    hp = pm - ndimage.gaussian_filter(pm, sigma=(1.0, 1.0, 0))
    e = np.sqrt(ndimage.gaussian_filter((hp ** 2).sum(-1), 3.0))
    gy, gx = np.gradient(ndimage.gaussian_filter(pm, sigma=(2.5, 2.5, 0)), axis=(0, 1))
    g = np.sqrt((gx ** 2 + gy ** 2).sum(-1))
    m = np.clip((e - 5.0) / 6.0, 0, 1) * np.clip((14.0 - g) / 6.0, 0, 1)
    m = ndimage.gaussian_filter(m, 1.0)
    out = pm * (1 - m[..., None]) + sm * m[..., None]
    al = out[..., 3]
    rgb = out[..., :3] / np.maximum(al[..., None], 1e-3) * 255.0
    return np.concatenate([np.clip(rgb, 0, 255), al[..., None]], -1).astype(np.float32)


def over(bg, fg):
    if fg is None:
        return bg
    al = fg[..., 3:4] / 255.0
    return bg * (1 - al) + fg[..., :3] * al


# ---------------------------------------------------------------- text helpers
def text(d, xy, s, size, kind="Black", fill=INK, anchor="la", alpha=1.0, shadow=False):
    f = font(size, kind)
    col = (*fill, int(255 * alpha))
    if shadow:
        d.text((xy[0], xy[1] + 2), s, font=f, fill=(0, 0, 0, int(60 * alpha)), anchor=anchor)
    d.text(xy, s, font=f, fill=col, anchor=anchor)


def wrap(s, f, width):
    words, lines, cur = s.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if f.getlength(t) <= width:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def size_label(d, cx, cy, m, alpha):
    """Size with a real superscript exponent for the scientific notation."""
    s = L.fmt_size(m)
    f = font(40, "Black")
    if "× 10^" in s:
        mant, rest = s.split("× 10^")
        exp, unit = rest.split(" ")
        fs = font(24, "Black")
        parts = [(mant + "× 10", f, 0), (exp, fs, -16), (" " + unit, f, 0)]
    else:
        parts = [(s, f, 0)]
    wtot = sum(p[1].getlength(p[0]) for p in parts)
    x = cx - wtot / 2
    for s_, f_, dy in parts:
        d.text((x, cy + dy), s_, font=f_, fill=(*INK, int(255 * alpha)), anchor="ls")
        x += f_.getlength(s_)
    text(d, (cx, cy + 22), "SIZE", 15, "ExtraBold", AMBER, anchor="mm", alpha=alpha)


BOTTOM = L.size_at(L.NCUTS)
SCALE_TICKS = [("ROCKET", 70.0), ("ENGINE", 2.5), ("CHANNEL", 1e-3), ("GRAIN", 6e-5), ("ATOM", 2.6e-10),
               ("NUCLEUS", 1e-14), ("QUARK", BOTTOM)]


def scale_y(m):
    lo, hi = math.log10(BOTTOM), math.log10(L.S0)
    return 120 + (hi - math.log10(max(m, BOTTOM))) / (hi - lo) * 470


def halo(img, draw_fn, strength=0.8):
    """Draw text with a soft light glow behind it, so it stays readable when a tall box reaches up behind it."""
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(lay, "RGBA"))
    a = np.asarray(lay)[..., 3].astype(np.float32)
    g = ndimage.gaussian_filter(ndimage.maximum_filter(a, size=7), 5.0)
    glow = Image.new("RGBA", img.size, (6, 8, 18, 0))
    glow.putalpha(Image.fromarray(np.clip(g * strength, 0, 255).astype(np.uint8)))
    img.alpha_composite(glow) if img.mode == "RGBA" else img.paste(glow, (0, 0), glow)
    img.paste(lay, (0, 0), lay)


def overlays(img, t):
    d = ImageDraw.Draw(img, "RGBA")
    st = L.state(t)
    c = st["c"]
    # counter
    cut_t = None
    for k, a, m, b, ax, side in L.CUTS:
        if k == c:
            cut_t = m
    pop = 1.0 + 0.10 * math.exp(-max(0.0, t - cut_t) * 14) if cut_t is not None else 1.0
    f = font(int(64 * pop), "Black")

    def counter(dd):
        dd.text((W / 2, 70), f"{c:,}", font=f, fill=(*INK, 255), anchor="ms")
        text(dd, (W / 2, 92), "CUTS", 15, "ExtraBold", AMBER, anchor="mm")
    halo(img, counter)
    # size (longest edge of the kept box)
    size_label(d, W / 2, 668, L.size_at(c), 1.0)
    # scale bar on the right
    x = W - 70
    d.line([(x, scale_y(L.S0)), (x, scale_y(BOTTOM))], fill=(*SUB, 120), width=2)
    for name, m in SCALE_TICKS:
        y = scale_y(m)
        d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=(*SUB, 200))
        text(d, (x - 12, y), name, 12, "ExtraBold", SUB, anchor="rm", alpha=0.85)
    y = scale_y(L.size_at(c))
    d.polygon([(x + 8, y), (x + 24, y - 9), (x + 24, y + 9)], fill=(*AMBER, 255))
    # title, fact, why (left)
    def left(dd):
        li = level_at(t)
        t0, t1 = LEVEL_T0[li], LEVEL_T1[li]
        a_in = 1.0 if li == 0 else ease((t - t0 - 0.15) / 0.45)        # frame 0 already shows the title
        a_out = ease((t1 - t) / 0.3)
        al = a_in * a_out
        if al > 0.01:
            lv = L.LEVELS[li]
            x0 = 56
            y0 = 210
            dd.rectangle([x0, y0 - 22, x0 + 36, y0 - 17], fill=(*AMBER, int(255 * al)))
            tf = font(40, "Black")
            lines = wrap(lv[2], tf, 360)
            for i, ln in enumerate(lines):
                text(dd, (x0, y0 + 40 * i), ln, 40, "Black", INK, alpha=al)
            yy = y0 + 40 * len(lines) + 14
            facts = lv[3]
            k = min(len(facts) - 1, int((t - t0) / max(0.1, (t1 - t0)) * len(facts)))
            fk0 = t0 + (t1 - t0) * k / len(facts)
            fa = al * (1.0 if (li == 0 and k == 0) else ease((t - fk0 - 0.1) / 0.35)) * ease((t0 + (t1 - t0) * (k + 1) / len(facts) - t) / 0.25 + (k == len(facts) - 1) * 9)
            ff = font(21, "SemiBold")
            for i, ln in enumerate(wrap(facts[k], ff, 340)):
                text(dd, (x0, yy + 27 * i), ln, 21, "SemiBold", SUB, alpha=fa)
            nf = len(wrap(facts[k], ff, 340))
            wy = yy + 27 * nf + 18
            wa = al * ease((t - t0 - 1.6) / 0.4)
            if wa > 0.01 and (t1 - t0) > 2.5:
                fw = font(19, "ExtraBold")
                wl = wrap("WHY: " + lv[4], fw, 330)
                for i, ln in enumerate(wl):
                    text(dd, (x0, wy + 25 * i), ln, 19, "ExtraBold", AMBER, alpha=wa)
    halo(img, left, 0.6)


def end_card(t, last_img):
    u = t - L.T_END_CARD
    a = np.asarray(last_img).astype(np.float32)
    k = ease(u / 1.2)
    dark = np.array([30, 32, 40], np.float32)
    a = a * (1 - 0.82 * k) + dark * 0.82 * k
    img = Image.fromarray(a.astype(np.uint8)).convert("RGBA")
    d = ImageDraw.Draw(img, "RGBA")
    al = ease((u - 0.6) / 0.6)
    text(d, (W / 2, 250), "THE BOTTOM: A QUARK", 46, "Black", WHITE, anchor="mm", alpha=al)
    f, fs = font(58, "Black"), font(30, "Black")
    e = math.floor(math.log10(BOTTOM))
    s1, s2, s3 = f"{BOTTOM / 10 ** e:.1f} × 10", f"{e}", " m"
    wt = f.getlength(s1) + fs.getlength(s2) + f.getlength(s3)
    x = W / 2 - wt / 2
    for s_, f_, dy in ((s1, f, 0), (s2, fs, -26), (s3, f, 0)):
        d.text((x, 335 + dy), s_, font=f_, fill=(255, 190, 70, int(255 * al)), anchor="ls")
        x += f_.getlength(s_)
    text(d, (W / 2, 372), "the last slice. The quark inside is smaller still.", 22, "SemiBold", (200, 204, 220),
         anchor="mm", alpha=al)
    a2 = ease((u - 1.6) / 0.6)
    text(d, (W / 2, 450), f"{L.NCUTS} CUTS", 40, "Black", WHITE, anchor="mm", alpha=a2)
    text(d, (W / 2, 490), "from a rocket firing on its pad.", 22, "SemiBold", (200, 204, 220), anchor="mm", alpha=a2)
    return img


# ---------------------------------------------------------------- frames
FRAME_KEY = [P.frame_pose(f / L.FPS) for f in range(L.NFRAMES)]
LAST_RENDER = {}


def compose(d, f):
    t = f / L.FPS
    p = FRAME_KEY[f]
    if p["end"]:
        return None
    li = p["li"]
    bg = background(li)
    img = over(bg.copy(), load_render(d, p["key"]))
    # level change: cross-fade from the previous level's last picture, with a soft white bloom
    hl = level_at(t)
    t0 = LEVEL_T0[hl]
    if hl > 0 and t0 <= t < t0 + 0.6:
        prev_li = hl - 1
        c0 = L.LEVELS[hl][1]
        pk = None
        for ff in range(f - 1, max(0, f - 400), -1):
            if FRAME_KEY[ff]["li"] == prev_li:
                pk = FRAME_KEY[ff]["key"]
                break
        if pk is not None:
            prev = over(background(prev_li).copy(), load_render(d, pk))
            u = ease((t - t0) / 0.6)
            img = prev * (1 - u) + img * u
            flash = math.sin(math.pi * u) * 0.22
            img = img * (1 - flash) + 255 * flash
    out = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).convert("RGBA")
    overlays(out, t)
    return out.convert("RGB")


def render_frame(d, f, cache):
    t = f / L.FPS
    if t >= L.T_END_CARD:
        if "last" not in cache:
            fl = int(L.T_END_CARD * L.FPS) - 1
            cache["last"] = compose(d, fl)
        return end_card(t, cache["last"]).convert("RGB")
    return compose(d, f)


# ---------------------------------------------------------------- sound
SR = 44100


def env(n, a, r):
    e = np.ones(n)
    ka, kr = min(n, int(a * SR)), min(n, int(r * SR))
    if ka:
        e[:ka] = np.linspace(0, 1, ka)
    if kr:
        e[-kr:] *= np.linspace(1, 0, kr)
    return e


def lowpass(x, k):
    return np.convolve(x, np.ones(k) / k, mode="same")




def make_audio():
    """Sound modelled on the reference (measured band by band, REFERENCE_ANALYSIS.md section 7):
    per cut a short airy 'shk' on the blade pass plus a deep sub-bass swell that is the loudest band but is felt
    more than heard; underneath a soft sustained pad whose pitch rises as the scale shrinks; no bells, no echo.
    Returns (music, sfx) at their final relative levels (mixed 1:1, then one linear gain)."""
    n = int(L.DUR * SR) + SR
    music = np.zeros((n, 2))
    sfx = np.zeros((n, 2))
    rng = np.random.default_rng(1)

    def add(buf, t0, sig, g=1.0, pan=0.0):
        i = int(t0 * SR)
        if i >= n or i + len(sig) <= 0:
            return
        j = min(n, i + len(sig))
        k0 = max(0, -i)
        i = max(i, 0)
        lgain, rgain = math.cos((pan + 1) * math.pi / 4), math.sin((pan + 1) * math.pi / 4)
        buf[i:j, 0] += g * lgain * sig[k0:k0 + j - i] * 1.41
        buf[i:j, 1] += g * rgain * sig[k0:k0 + j - i] * 1.41

    def shk(d, seed):
        """the blade passing: a short airy noise burst, bright but soft"""
        r = np.random.default_rng(seed)
        x = r.standard_normal(int(d * SR))
        x = x - lowpass(x, 6)                                    # keep the air, drop the body
        st = np.arange(len(x)) / SR
        return x * np.minimum(1, st / 0.012) * np.exp(-st * 28)

    def sub(d, f0=62.0, f1=40.0):
        """the felt hit: a sine that glides down and decays over most of the gap to the next cut"""
        st = np.arange(int(d * SR)) / SR
        fr = f1 + (f0 - f1) * np.exp(-st * 6)
        ph = 2 * np.pi * np.cumsum(fr) / SR
        return (np.sin(ph) + 0.15 * np.sin(2 * ph)) * np.minimum(1, st / 0.015) * np.exp(-st * 3.2) * env(len(st), 0, 0.08)

    def pad(f, d):
        """a soft sustained tone: few, weak harmonics, slow fade in and out (no attack)"""
        st = np.arange(int(d * SR)) / SR
        x = sum(np.sin(2 * np.pi * f * (1 + dt) * h * st + h) * a
                for dt in (-0.003, 0.0, 0.003) for h, a in ((1, 1.0), (2, 0.25), (3, 0.08)))
        return x / 4 * env(len(st), min(1.2, d / 3), min(1.6, d / 3))

    # ---- every cut: shk on the blade pass, sub swell on contact
    for k, a, m, b, axis, side in L.CUTS:
        gap = max(0.3, b - a)
        sp = (0.3 if axis == 1 else -0.3) * (1 if side > 0 else -1)
        add(sfx, m - 0.03, shk(0.16, k), 0.20, sp)
        add(sfx, m, sub(min(1.2, gap + 0.25), 60 + rng.uniform(-4, 4)), 0.50)
    # ---- level change: the music breathes out (handled below) and a soft low swell carries the new title
    for li, t0, t1 in L.HOLDS[1:]:
        add(sfx, t0, sub(1.6, 55, 36), 0.35)
    add(sfx, L.T_END_CARD, sub(4.0, 50, 30), 0.5)

    # ---- the engines: a deep roar with crackle while fire is on screen (loudest outside the rocket, a muffled
    # rumble inside the engine, gone once the cuts are inside the copper)
    tt = np.arange(n) / SR
    lvl = np.zeros(n)
    fire = {"rocket": 1.0, "booster": 0.85, "engines": 0.9, "engine": 0.75, "chamber": 0.65, "throat": 0.55,
            "wall": 0.40, "channel": 0.25}
    for li, t0, t1 in L.HOLDS:
        key = L.LEVELS[li][0]
        t_end = L.HOLDS[li + 1][1] if li + 1 < len(L.HOLDS) else L.T_END_CARD
        lvl[(tt >= t0) & (tt < t_end)] = fire.get(key, 0.0)
    k = int(0.8 * SR)
    lvl = np.convolve(lvl, np.ones(k) / k, mode="same")                  # smooth level changes
    wn = rng.standard_normal(n)
    brown = np.cumsum(wn)
    brown -= np.convolve(brown, np.ones(4410) / 4410, mode="same")        # drop the DC drift (high-pass ~10 Hz)
    roar = lowpass(brown, 30)
    roar /= np.abs(roar).max() + 1e-9
    hiss = wn - lowpass(wn, 3)
    hiss = lowpass(hiss, 2)
    crack = (rng.random(n) < 0.0009) * rng.standard_normal(n)
    crack = np.convolve(crack, np.exp(-np.arange(300) / 40.0), mode="same")
    flick = 1 + 0.25 * lowpass(rng.standard_normal(n), 2000) * 20
    bed = (0.9 * roar + 0.05 * hiss + 0.35 * crack) * np.clip(flick, 0.5, 1.5)
    bed *= lvl
    sfx[:, 0] += 0.32 * bed
    sfx[:, 1] += 0.32 * np.roll(bed, 220)

    # ---- music: sustained chords, the voicing climbs as the scale shrinks (smaller = higher)
    beat = 60 / 70
    prog = [(57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62)]      # Am F C G
    tt = 0.0
    bar = 0
    while tt < L.DUR:
        st_ = L.state(min(tt, L.T_END_CARD - 0.01))
        depth = st_["c"] / L.NCUTS
        up = int(round(depth * 12))                                     # up to one octave higher at the Planck end
        ch = prog[bar % 4]
        for note in ch:
            add(music, tt, pad(440 * 2 ** ((note + up - 69) / 12), beat * 4 + 1.6), 0.090)
        add(music, tt, pad(440 * 2 ** ((ch[0] - 12 - 69) / 12), beat * 4 + 1.6), 0.050)
        # slow melody: two soft long tones per bar, an octave above the chord
        for e in (0, 2):
            nt = ch[(bar + e) % 3] + 12 + up
            add(music, tt + e * beat, pad(440 * 2 ** ((nt - 69) / 12), beat * 2.4), 0.040, pan=0.3 * (1 if e else -1))
        tt += beat * 4
        bar += 1
    # breaths: the music dips at each level change, like the reference's short drop-outs
    gain = np.ones(n)
    for li, t0, t1 in L.HOLDS[1:]:
        i0, i1 = int((t0 - 0.3) * SR), int((t0 + 1.2) * SR)
        if 0 <= i0 < i1 <= n:
            gain[i0:i1] = 1 - 0.55 * np.sin(np.linspace(0, np.pi, i1 - i0))
    e0 = int(L.T_END_CARD * SR)
    gain[e0:] *= np.linspace(1, 0, n - e0) ** 0.7                       # the end card fades out
    music *= gain[:, None]
    return music, sfx


def write_wav(path, x):
    pcm = (np.clip(x, -1, 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def render_seg(args):
    d, seg_dir, a, b = args
    cache = {}
    tmp = f"{seg_dir}/{a:05d}.tmp.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(L.FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p",
           "-threads", "1", tmp]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(a, b):
        ff.stdin.write(render_frame(d, f, cache).tobytes())
    ff.stdin.close()
    if ff.wait() != 0:
        raise RuntimeError(f"segment {a} failed")
    os.rename(tmp, f"{seg_dir}/{a:05d}.mp4")
    return a


def main():
    d, out = sys.argv[1], sys.argv[2]
    cache = {}
    if "--preview" in sys.argv:
        for f in [int(v) for v in sys.argv[sys.argv.index("--preview") + 1].split(",")]:
            render_frame(d, f, cache).save(f"{out}_{f:05d}.png")
        return
    music, sfx = make_audio()
    mw, sw = out + ".music.wav", out + ".sfx.wav"
    pk = max(np.abs(music + sfx).max(), 1e-9)                           # one common scale keeps the balance
    write_wav(mw, music / pk * 0.45)
    write_wav(sw, sfx / pk * 0.45)
    gain_db = float(os.environ.get("MIX_GAIN_DB", "6.8"))
    filt = (f"[1:a][2:a]amix=inputs=2:normalize=0,volume={gain_db}dB,"
            "alimiter=limit=0.75:level=false:attack=5:release=80,aresample=44100[a]")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(L.FPS), "-i", "-", "-i", mw, "-i", sw, "-filter_complex", filt, "-map", "0:v", "-map", "[a]",
           "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
           "-t", str(L.DUR), "-movflags", "+faststart", out]
    if "--remux" in sys.argv:                # new sound on the finished picture: copy the video stream as is
        src = sys.argv[sys.argv.index("--remux") + 1]
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-i", mw, "-i", sw, "-filter_complex", filt,
                        "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                        "-t", str(L.DUR), "-movflags", "+faststart", out], check=True)
        os.remove(mw)
        os.remove(sw)
        return
    seg_dir = out + ".segs"
    os.makedirs(seg_dir, exist_ok=True)
    CH = 600
    starts = list(range(0, L.NFRAMES, CH))
    todo = [a for a in starts if not os.path.exists(f"{seg_dir}/{a:05d}.mp4")]
    from multiprocessing import Pool
    with Pool(int(os.environ.get("JOBS", "4"))) as pool:
        for a in pool.imap_unordered(render_seg, [(d, seg_dir, a, min(a + CH, L.NFRAMES)) for a in todo]):
            print("seg done", a, flush=True)
    lst = f"{seg_dir}/list.txt"
    with open(lst, "w") as fh:
        for a in starts:
            fh.write(f"file '{a:05d}.mp4'\n")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-i", mw, "-i", sw,
           "-filter_complex", filt, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
           "-t", str(L.DUR), "-movflags", "+faststart", out]
    subprocess.run(cmd, check=True)
    os.remove(mw)
    os.remove(sw)
    print("done:", out)


if __name__ == "__main__":
    main()
