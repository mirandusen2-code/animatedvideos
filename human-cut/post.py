"""Post-production for "Cutting a Human in Half Until the Smallest Thing": studio gradient per level, the rendered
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
INK = (24, 28, 48)
SUB = (78, 84, 104)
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
        a = a + 0.06 * pool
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


SCALE_TICKS = [("HUMAN", 1.8), ("BONE", 0.05), ("CELL", 1e-5), ("MOLECULE", 1e-8), ("ATOM", 2.5e-10),
               ("NUCLEUS", 1e-14), ("PROTON", 1.7e-15), ("PLANCK", L.PLANCK)]


def scale_y(m):
    lo, hi = math.log10(L.PLANCK), math.log10(2.0)
    return 120 + (hi - math.log10(max(m, L.PLANCK))) / (hi - lo) * 470


def halo(img, draw_fn, strength=0.8):
    """Draw text with a soft light glow behind it, so it stays readable when a tall box reaches up behind it."""
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(lay, "RGBA"))
    a = np.asarray(lay)[..., 3].astype(np.float32)
    g = ndimage.gaussian_filter(ndimage.maximum_filter(a, size=7), 5.0)
    glow = Image.new("RGBA", img.size, (255, 250, 245, 0))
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
    d.line([(x, scale_y(2.0)), (x, scale_y(L.PLANCK))], fill=(*SUB, 120), width=2)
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
    text(d, (W / 2, 250), "THE PLANCK LENGTH", 46, "Black", WHITE, anchor="mm", alpha=al)
    f, fs = font(58, "Black"), font(30, "Black")
    s1, s2, s3 = "1.6 × 10", "-35", " m"
    wt = f.getlength(s1) + fs.getlength(s2) + f.getlength(s3)
    x = W / 2 - wt / 2
    for s_, f_, dy in ((s1, f, 0), (s2, fs, -26), (s3, f, 0)):
        d.text((x, 335 + dy), s_, font=f_, fill=(255, 190, 70, int(255 * al)), anchor="ls")
        x += f_.getlength(s_)
    text(d, (W / 2, 372), "the smallest length that makes sense", 22, "SemiBold", (200, 204, 220), anchor="mm", alpha=al)
    a2 = ease((u - 1.6) / 0.6)
    text(d, (W / 2, 450), f"{L.NCUTS} CUTS", 40, "Black", WHITE, anchor="mm", alpha=a2)
    text(d, (W / 2, 490), "from a 6-foot human. You cannot cut any further.", 22, "SemiBold", (200, 204, 220),
         anchor="mm", alpha=a2)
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
            flash = math.sin(math.pi * u) * 0.35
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


CUT_GAIN = 1.0          # per-cut sounds at full level
SFX_NORM = 0.7172       # fixed sfx scale (the peak before CUT_GAIN), so turning cuts down never lifts the rest


def make_audio():
    n = int(L.DUR * SR) + SR
    music = np.zeros((n, 2))
    sfx = np.zeros((n, 2))
    rng = np.random.default_rng(1)

    def add(buf, t0, sig, g=1.0, pan=0.0):
        i = int(t0 * SR)
        if i >= n:
            return
        j = min(n, i + len(sig))
        lgain, rgain = math.cos((pan + 1) * math.pi / 4), math.sin((pan + 1) * math.pi / 4)
        buf[i:j, 0] += g * lgain * sig[: j - i] * 1.41
        buf[i:j, 1] += g * rgain * sig[: j - i] * 1.41

    def thump(f0=90, f1=34, d=0.45):
        st = np.arange(int(d * SR)) / SR
        fr = f1 + (f0 - f1) * np.exp(-st * 18)
        return np.sin(2 * np.pi * np.cumsum(fr) / SR) * np.exp(-st * 7) * env(len(st), 0.002, 0.1)

    def shing(d=0.32, seed=0):
        r = np.random.default_rng(seed)
        st = np.arange(int(d * SR)) / SR
        nz = r.standard_normal(len(st))
        hp = nz - lowpass(nz, 6)
        ring = sum(a * np.sin(2 * np.pi * f * st + r.uniform(0, 6)) * np.exp(-st * dk)
                   for f, a, dk in ((3150, 0.5, 14), (5230, 0.35, 18), (7410, 0.25, 24), (2210, 0.3, 11)))
        return (0.6 * hp * np.exp(-st * 30) + 0.5 * ring) * env(len(st), 0.001, 0.05)

    def swish(d=0.22, seed=0):
        r = np.random.default_rng(seed)
        x = r.standard_normal(int(d * SR))
        x = x - lowpass(x, 3)
        st = np.arange(len(x)) / SR
        return x * (st / d) ** 2.5 * 0.6

    def whoosh(d=0.5, seed=0):
        r = np.random.default_rng(seed)
        x = lowpass(r.standard_normal(int(d * SR)), 14)
        st = np.arange(len(x)) / SR
        return x / (np.abs(x).max() + 1e-9) * np.sin(np.pi * st / d) ** 2

    def tock(f=900, d=0.08):
        st = np.arange(int(d * SR)) / SR
        return np.sin(2 * np.pi * f * st) * np.exp(-st * 60)

    def bell(f, d=2.5):
        st = np.arange(int(d * SR)) / SR
        x = sum(a * np.sin(2 * np.pi * f * r_ * st) * np.exp(-st * k) for r_, a, k in
                ((1, 1.0, 1.6), (2.76, 0.4, 3.0), (5.4, 0.2, 5.0), (8.93, 0.08, 8.0)))
        return x * env(len(st), 0.002, 0.4)

    def pad(f, d):
        st = np.arange(int(d * SR)) / SR
        x = sum(np.sin(2 * np.pi * f * (1 + dt) * h * st + h) / h * math.exp(-h / 2.5)
                for dt in (-0.004, 0.0, 0.004) for h in range(1, 6))
        return x / 6 * env(len(st), min(1.5, d / 3), min(1.5, d / 3))

    # ---- sound effects: every cut
    cut = np.zeros((n, 2))                       # the per-cut sounds, kept on their own so they can be turned down
    for k, a, m, b, axis, side in L.CUTS:
        dur = b - a
        fast = dur < 0.6
        sp = (0.25 if axis == 1 else -0.25) * (1 if side > 0 else -1)
        add(cut, m - (0.20 if not fast else 0.12), swish(0.22 if not fast else 0.13, k), 0.18 if not fast else 0.08, sp)
        add(cut, m - 0.005, shing(0.32 if not fast else 0.18, k), 0.11 if not fast else 0.035, sp)   # half: softer metal
        if not fast:                                                           # soft tap, no drum beat in fast runs
            add(cut, m, thump(110 + rng.uniform(-8, 8), 45, 0.25), 0.15)
        if not fast:
            add(cut, m + 0.05, whoosh(0.45, 1000 + k), 0.10, -sp)                 # the half slides away
            add(cut, a + 0.92 * dur, tock(700 + 40 * (k % 4)), 0.05)              # the kept half settles
    sfx += CUT_GAIN * cut
    # ---- level changes: a rising swell into a soft bell
    for li, t0, t1 in L.HOLDS[1:]:
        sw = whoosh(0.8, 77 + li)
        add(sfx, t0 - 0.55, sw * np.linspace(0, 1, len(sw)), 0.16)
        add(sfx, t0, bell(880 * 2 ** ((li % 5) / 12), 2.5), 0.10)
    # end: low boom and a long bell
    add(sfx, L.T_END_CARD, thump(70, 28, 2.5), 0.35)
    add(sfx, L.T_END_CARD + 0.3, bell(440, 5.0), 0.15)

    # ---- music: an ambient pad; the bell melody climbs as the scale shrinks
    beat = 60 / 72
    prog = [(57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62)]      # Am F C G
    tt = 0.0
    bar = 0
    while tt < L.T_END_CARD + 4:
        ch = prog[bar % 4]
        for note in ch:
            add(music, tt, pad(440 * 2 ** ((note - 12 - 69) / 12), beat * 4 + 1.5), 0.05)
        add(music, tt, pad(440 * 2 ** ((ch[0] - 24 - 69) / 12), beat * 4 + 1.0), 0.07)
        for e in range(4):
            t_e = tt + e * beat
            st = L.state(min(t_e, L.T_END_CARD - 0.01))
            depth = st["c"] / L.NCUTS                                     # 0 human ... 1 Planck
            base = 60 + int(round(depth * 24))
            scale = [0, 3, 5, 7, 10, 12]
            nt = base + scale[(bar * 4 + e * 3) % len(scale)]
            if nt % 12 not in (0, 2, 3, 5, 7, 8, 10):
                nt += 1
            add(music, t_e, bell(440 * 2 ** ((nt - 69) / 12), 1.6), 0.045, pan=0.4 * math.sin(e))
        tt += beat * 4
        bar += 1
    # gentle room for both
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
    write_wav(mw, music / (np.abs(music).max() + 1e-9) * 0.8)
    write_wav(sw, sfx / SFX_NORM * 0.9)
    filt = ("[1:a]volume=0.027,aecho=0.8:0.7:60|180:0.25|0.15[mu];"
            "[2:a]highshelf=f=2500:g=-8,lowpass=f=9000,aecho=0.8:0.5:40:0.12[fx];"
            "[mu][fx]amix=inputs=2:normalize=0,volume=10.2dB,alimiter=limit=0.35:level=false:attack=2:release=60,loudnorm=I=-19:TP=-2:LRA=11,volume=0.6,aresample=44100[a]")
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
