"""Post-production for the "Why is the ocean salty?" Short: grade + bloom, captions & counters in the Shorts
safe zone, original music + sound effects + processed voice, loudness -14 LUFS, H.264 1080x1920.

Usage: python3 post.py <frames_dir> <out.mp4> [--preview f1,f2,...]   (preview writes PNGs only)
Also writes <out>.srt (subtitles).
"""
import json
import math
import os
import re
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import timeline as T  # noqa: E402
from script import LINES  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1080, 1920
FONT_DIR = os.path.join(HERE, "..", "viral-hooks", "fonts")
AMBER = (255, 181, 71)
ICE = (127, 216, 255)
WHITE = (255, 255, 255)
INK = (8, 12, 24)
# Shorts safe zone: top 250 px (search bar), bottom 420 px (title/channel), right ~200 px (buttons)
# Measured on a real phone screenshot of a published Short (YouTube crops ~46 px per side on tall phones):
# top ~260 px = status/search icons, right x>880 (y 1050-1760) = like/comment/share, bottom from y~1580 =
# channel name + title. Everything essential stays inside this column:
SAFE = (92, 300, 860, 1540)
CX = (SAFE[0] + SAFE[2]) / 2                         # 476: centre of the safe column
TIMING = json.load(open(os.path.join(HERE, "vo", "timing.json")))
L = T.L
_f = {}


def font(size, kind="Black"):
    k = (int(size), kind)
    if k not in _f:
        _f[k] = ImageFont.truetype(os.path.join(FONT_DIR, f"Montserrat-{kind}.otf"), k[0])
    return _f[k]


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def back_out(x):
    x = clamp(x)
    c = 1.7
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


def window(t, a, b, fade=0.18):
    return clamp((t - a) / fade) * clamp((b - t) / fade)


# ---------------------------------------------------------------- text helpers
def text_block(img, lines, cx, cy, size, alpha=1.0, scale=1.0, colors=None, kind="Black", maxw=None):
    """Centred multi-line text with outline + soft shadow. lines: list of lists of words.
    colors: dict word-index -> colour. Shrinks to fit the safe column."""
    if alpha <= 0.01:
        return
    maxw = maxw or (SAFE[2] - SAFE[0])
    size = int(size * scale)
    while True:
        f = font(size, kind)
        widths = [f.getlength(" ".join(l)) for l in lines]
        if max(widths) <= maxw or size < 30:
            break
        size -= 4
    lh = size * 1.1
    sw = max(4, size // 10)
    pad = sw * 3
    layer = Image.new("RGBA", (int(maxw + 2 * pad), int(lh * len(lines) + 2 * pad)), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    k = 0
    for i, (words, wdt) in enumerate(zip(lines, widths)):
        x = layer.width / 2 - wdt / 2
        y = pad + i * lh
        for w in words:
            c = (colors or {}).get(k, WHITE)
            d.text((x + size * 0.05, y + size * 0.07), w, font=f, fill=(0, 0, 0, 140), stroke_width=sw,
                   stroke_fill=(0, 0, 0, 140))
            d.text((x, y), w, font=f, fill=c, stroke_width=sw, stroke_fill=INK)
            x += f.getlength(w + " ")
            k += 1
    if alpha < 1:
        layer.putalpha(layer.getchannel("A").point(lambda v: int(v * alpha)))
    x0, y0 = int(cx - layer.width / 2), int(cy - layer.height / 2)
    assert x0 + pad >= SAFE[0] - 2 and x0 + layer.width - pad <= SAFE[2] + 2, "text outside safe zone"
    img.alpha_composite(layer, (x0, y0))


def number(img, text, cx, cy, size, color, alpha=1.0, suffix=""):
    """Counter with fixed-width digits (no horizontal jitter while it counts) + optional unit."""
    if alpha <= 0.01:
        return
    f = font(size)
    cell = max(f.getlength(d) for d in "0123456789")
    widths = [cell if ch.isdigit() else f.getlength(ch) for ch in text]
    gap = f.getlength(" ")
    total = sum(widths) + (gap + f.getlength(suffix) if suffix else 0)
    sw = max(4, size // 10)
    layer = Image.new("RGBA", (int(total + 6 * sw), int(size * 1.6)), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    x, y = 3 * sw, layer.height / 2
    for ch, w_ in zip(text, widths):
        for dx, dy, fill, stroke in ((size * 0.05, size * 0.07, (0, 0, 0, 140), (0, 0, 0, 140)), (0, 0, color, INK)):
            d.text((x + w_ / 2 + dx, y + dy), ch, font=f, fill=fill, anchor="mm", stroke_width=sw, stroke_fill=stroke)
        x += w_
    if suffix:
        x += gap
        for dx, dy, fill, stroke in ((size * 0.05, size * 0.07, (0, 0, 0, 140), (0, 0, 0, 140)), (0, 0, WHITE, INK)):
            d.text((x + dx, y + dy), suffix, font=f, fill=fill, anchor="lm", stroke_width=sw, stroke_fill=stroke)
    if alpha < 1:
        layer.putalpha(layer.getchannel("A").point(lambda v: int(v * alpha)))
    img.alpha_composite(layer, (int(cx - layer.width / 2), int(cy - layer.height / 2)))


def pill(img, text, cx, cy, size=40, fg=WHITE, bg=(10, 16, 32, 200), alpha=1.0, accent=None):
    """Label chip (>= 56 px tall, <= 4 words)."""
    assert size >= 44, "label text must be >= 44 px"
    if alpha <= 0.01:
        return
    f = font(size, "ExtraBold")
    tw = f.getlength(text)
    h = max(56, int(size * 1.6))
    wdt = tw + size * 1.4
    layer = Image.new("RGBA", (int(wdt) + 4, h + 4), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([2, 2, wdt, h], radius=h / 2, fill=bg, outline=(*(accent or ICE), 255), width=3)
    d.text((wdt / 2 + 1, h / 2 + 2), text, font=f, fill=fg, anchor="mm")
    if alpha < 1:
        layer.putalpha(layer.getchannel("A").point(lambda v: int(v * alpha)))
    x0 = int(min(max(cx - layer.width / 2, SAFE[0]), SAFE[2] - layer.width))
    y0 = int(min(max(cy - layer.height / 2, SAFE[1]), SAFE[3] - layer.height))
    img.alpha_composite(layer, (x0, y0))


def project(p, t):
    """World point -> output pixel, using the same camera as Blender (portrait, sensor fit on height)."""
    loc, tgt, lens = T.camera(t)
    loc, tgt, p = np.array(loc), np.array(tgt), np.array(p)
    f = tgt - loc
    f /= np.linalg.norm(f)
    r = np.cross(f, [0, 0, 1])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    d = p - loc
    z = d @ f
    vh = 18.0 / lens
    return W / 2 + (d @ r / z) / (vh * 9 / 16) * W / 2, H / 2 - (d @ u / z) / vh * H / 2


# ---------------------------------------------------------------- captions (1-3 words, active word amber)
def line_of(t):
    """Index of the narration line a word belongs to."""
    starts = sorted(v[0] for v in L.values())
    return sum(1 for s0 in starts if s0 <= t + 0.06)


def caption_groups():
    """Caption chunks as written in the script ('|' marks), never across narration lines."""
    words = TIMING["words"]
    groups, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        last_of_line = i + 1 == len(words) or line_of(words[i + 1][0]) != line_of(w[0])
        if (len(w) > 4 and w[4]) or last_of_line:
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    out = []
    for i, g in enumerate(groups):
        t0, t1 = g[0][0], g[-1][1]
        if i == 0:
            t0 = 0.0                               # on screen from frame 0: no empty flash at the loop
        if i + 1 < len(groups):
            t1 = max(t1, min(groups[i + 1][0][0], t1 + 0.5))
        else:
            t1 = T.DUR + 1                         # last chunk stays until the loop restarts
        out.append((t0, t1, g))
    return out


GROUPS = caption_groups()


def draw_captions(img, t):
    for t0, t1, g in GROUPS:
        if t0 <= t < t1:
            words = [w[2].upper() for w in g]
            colors = {}
            for i, w in enumerate(g):
                if w[0] <= t < w[1] + 0.05:
                    colors[i] = AMBER
                elif w[3]:
                    colors[i] = ICE
            s = 0.88 + 0.12 * back_out((t - t0) / 0.14)
            # one line if it fits at full size, else two (decided once per group, so the pop-in never re-wraps)
            f = font(72)
            lines = [words] if f.getlength(" ".join(words)) <= 700 else [words[:2], words[2:]]
            text_block(img, lines, CX, SAFE[3] - 95, 72, scale=s, colors=colors, maxw=700)
            return


# ---------------------------------------------------------------- counters / labels
def fmt(n):
    return f"{int(n):,}"


def big(img, value, unit, alpha, pop=1.0, color=AMBER, size=132):
    assert size >= 96, "numbers must be >= 96 px"
    text_block(img, [[value]], CX, 420, size, alpha=alpha, scale=pop, colors={0: color})
    pill(img, unit, CX, 530, 46, alpha=alpha, accent=color)


def label_at(img, text, p, t, alpha, accent=ICE, dy=-120):
    x, y = project(p, t)
    x = min(max(x, SAFE[0] + 140), SAFE[2] - 140)
    pill(img, text, x, y + dy, 46, alpha=alpha, accent=accent)


HOT = (255, 90, 70)


def reticle(img, p, t, r_world, alpha, color=AMBER):
    """Corner brackets around a world point (target lock)."""
    if alpha <= 0.01:
        return
    x, y = project(p, t)
    loc, tgt, lens = T.camera(t)
    d = np.linalg.norm(np.array(p) - np.array(loc))
    r = max(46.0, r_world / d / (18.0 / lens) * H / 2 * 1.25)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dr = ImageDraw.Draw(layer)
    k = r * 0.4
    a = int(255 * alpha)
    for sx in (-1, 1):
        for sy in (-1, 1):
            cx, cy = x + sx * r, y + sy * r
            for col_, w_ in (((0, 0, 0, a // 2), 9), ((*color, a), 5)):
                dr.line([(cx, cy - sy * k), (cx, cy), (cx - sx * k, cy)], fill=col_, width=w_)
    img.alpha_composite(layer)


def bars(img, rows, y0, alpha):
    """Horizontal comparison bars: rows = [(label, value_text, fraction, color), ...]."""
    if alpha <= 0.01:
        return
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    f = font(46, "ExtraBold")
    x0, x1 = SAFE[0] + 20, SAFE[2] - 20
    for k, (lab, val, frac, colr) in enumerate(rows):
        y = y0 + k * 118
        d.text((x0, y), lab, font=f, fill=(255, 255, 255, 255), anchor="ls", stroke_width=5, stroke_fill=INK)
        d.text((x1, y), val, font=f, fill=(*colr, 255), anchor="rs", stroke_width=5, stroke_fill=INK)
        d.rounded_rectangle([x0, y + 14, x1, y + 50], radius=18, fill=(10, 16, 32, 190))
        if frac > 0.005:
            d.rounded_rectangle([x0, y + 14, x0 + max(36, (x1 - x0) * frac), y + 50], radius=18, fill=(*colr, 255))
    if alpha < 1:
        layer.putalpha(layer.getchannel("A").point(lambda v: int(v * alpha)))
    img.alpha_composite(layer)


def pop(t, t0, k=0.2):
    return 1 + k * math.exp(-max(0.0, t - t0) / 0.12) * (t > t0)


GREEN = (110, 230, 120)
CO = np.array(T.CITY_O)
DO = np.array(T.DIO_O)
RO = np.array(T.ROCK_O)
JO = np.array(T.JUG_O)
TOWER_TOP = CO + np.array([0, 0, 505.0])
MOUNTAIN = DO + np.array([-18.0, 1.0, 21.0])
RIVER_PT = DO + np.array([-4.0, 1.0, 4.0])
VAPOR_PT = DO + np.array([17.0, 0.0, 11.0])
SEA_PT = DO + np.array([17.0, -8.0, -3.5])
FLOOR_PT = DO + np.array([20.0, -8.0, -8.6])
HERO_DROP = RO + np.array([0.0, 1.0, 5.9])
JUG_PT = JO + np.array([-5.5, 0.0, 13.2])
CUP_PT = JO + np.array([3.8, -3.5, 2.9])


def years(t):
    """Time-lapse counter: 0 -> 100,000,000 years, accelerating."""
    x = T.clamp((t - T.C6 - 0.1) / (T.C7 - T.C6 - 0.2))
    return 1e8 * x ** 2.2


def overlays(img, t):
    """Big, readable labels (>= 44 px), max 2 text elements at once; labels stay above the caption block."""
    S = T.SHOTS
    i = T.shot_index(t)
    last = len(S) - 1
    if i in (0, T.S_WIDE):                       # the hook: 500 FT OF OCEAN SALT on screen from frame 0
        a = 1 - T.smoother((t - (T.T_BURY[0] - 0.1)) / 0.2)
        big(img, "500 FT", "OF OCEAN SALT", a, color=AMBER)
        if i == T.S_WIDE:
            label_at(img, "40-STORY TOWER", TOWER_TOP, t, window(t, T.T_LAND[0] - 0.05, T.T_500[0] - 0.1, 0.1), ICE, -70)
            big(img, "500 FEET", "OF SALT, EVERYWHERE", window(t, T.T_500[0] - 0.05, S[i][1] + 0.3, 0.1), color=AMBER,
                pop=pop(t, T.T_500[0] - 0.05))
    if i == last:
        big(img, "500 FT", "OF OCEAN SALT", T.smoother((t - (T.T_WHYL[0] - 0.05)) / 0.25), color=AMBER)
    if i == T.S_WHY:
        text_block(img, [["WHY?"]], CX, 430, 150, colors={0: AMBER},
                   alpha=window(t, T.T_WHY[0] - 0.05, T.T_BLAME[0] - 0.15, 0.1), scale=pop(t, T.T_WHY[0] - 0.05, 0.25))
        label_at(img, "ROCKS", MOUNTAIN, t, window(t, T.T_ROCKS[0] - 0.05, S[i][1] + 0.3, 0.1), AMBER, -80)
    if i == T.S_RAIN:
        pill(img, "RAIN: SLIGHTLY ACIDIC", CX, 430, 52, alpha=window(t, T.T_ACIDIC[0] - 0.1, T.T_FREES[0] - 0.15, 0.1),
             accent=ICE)
        a = window(t, T.T_FREES[0] - 0.05, S[i][1] + 0.3, 0.1)
        reticle(img, HERO_DROP, t, 1.4, a, AMBER)
        label_at(img, "SALT, SET FREE", HERO_DROP, t, a, AMBER, -230)
    if i == T.S_RIVER:
        label_at(img, "A LITTLE SALT", RIVER_PT, t, window(t, T.T_SOLITTLE[0] - 0.1, T.T_TASTE[0] - 0.1, 0.1), AMBER, -90)
        pill(img, "TASTES FRESH", CX, 430, 54, alpha=window(t, T.T_TASTE[0] - 0.05, S[i][1] + 0.3, 0.1), accent=GREEN)
    if i == T.S_DEAD:
        text_block(img, [["DEAD END"]], CX, 430, 132, colors={0: HOT},
                   alpha=window(t, T.T_DEAD[0] - 0.05, T.T_WATER[0] - 0.1, 0.1), scale=pop(t, T.T_DEAD[0] - 0.05))
        label_at(img, "WATER ESCAPES", VAPOR_PT, t, window(t, T.T_ESCAPES[0] - 0.05, S[i][1] + 0.3, 0.1), ICE, -40)
        label_at(img, "SALT STAYS", SEA_PT, t, window(t, T.T_CANT[0] - 0.1, S[i][1] + 0.3, 0.1), AMBER, -250)
    if i == T.S_PILE:
        a = window(t, S[i][0] + 0.05, S[i][1] + 0.3, 0.1)
        text_block(img, [[fmt(years(t))]], CX, 420, 110, alpha=a, colors={0: AMBER})
        pill(img, "YEARS", CX, 520, 46, alpha=a, accent=AMBER)
    if i == T.S_JUG:
        label_at(img, "1 GALLON OF SEAWATER", JUG_PT, t, window(t, S[i][0] + 0.1, S[i][1] + 0.3, 0.1), ICE, -60)
        label_at(img, "1/2 CUP OF SALT", CUP_PT, t, window(t, T.T_HALF[0] - 0.05, S[i][1] + 0.3, 0.1), AMBER, -170)
    if i == T.S_BAL:
        pill(img, "SALT SINKS INTO THE FLOOR", CX, 430, 50,
             alpha=window(t, T.T_SINKS[0] - 0.05, T.T_FAST[0] - 0.15, 0.1), accent=AMBER)
        text_block(img, [["IN = OUT"]], CX, 430, 132, colors={0: GREEN},
                   alpha=window(t, T.T_FAST[0] - 0.05, S[i][1] + 0.3, 0.1), scale=pop(t, T.T_FAST[0] - 0.05))


# ---------------------------------------------------------------- image finishing
RNG = np.random.default_rng(5)
YY, XX = np.mgrid[0:H, 0:W]
VIGNETTE = (1 - 0.32 * np.clip(((XX - W / 2) / (W * 0.62)) ** 2 + ((YY - H / 2) / (H * 0.62)) ** 2, 0, 1) ** 1.3)[..., None]


def finish(src, t):
    if src.size == (W, H):
        img = src                                   # rendered at full resolution: no upscale needed
    else:
        img = src.resize((W, H), Image.LANCZOS).filter(ImageFilter.UnsharpMask(radius=2.2, percent=55, threshold=2))
    a = np.asarray(img).astype(np.float32) / 255.0
    # bloom: blur of the bright parts at quarter resolution
    small = img.resize((W // 4, H // 4), Image.BILINEAR)
    s = np.asarray(small).astype(np.float32) / 255.0
    lum = s.max(axis=2, keepdims=True)
    bright = np.clip((lum - 0.74) / 0.26, 0, 1) * s
    bl = Image.fromarray((bright * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(14))
    bl2 = Image.fromarray((bright * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(40))
    bloom = (np.asarray(bl.resize((W, H), Image.BILINEAR)).astype(np.float32) * 0.55 +
             np.asarray(bl2.resize((W, H), Image.BILINEAR)).astype(np.float32) * 0.45) / 255.0
    a = 1 - (1 - a) * (1 - 0.42 * bloom)                      # screen blend
    a = a * VIGNETTE
    # subtle grade: cool shadows, warm highlights
    lum = a.mean(axis=2, keepdims=True)
    a = a + (0.015 * (1 - lum)) * np.array([-0.4, 0.1, 0.6]) + (0.02 * lum) * np.array([0.5, 0.2, -0.4])
    # film grain
    # (no film grain: the image must stay perfectly clean)
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).convert("RGBA")


HI_RES_DIR = os.environ.get("HI_RES_FRAMES", "")   # optional dir with full-resolution re-renders


def source_frame(frames, f):
    hi = os.path.join(HI_RES_DIR, f"f_{f:04d}.png") if HI_RES_DIR else ""
    return hi if hi and os.path.exists(hi) else os.path.join(frames, f"f_{f:04d}.png")


def render_frame(frames, f):
    t = f / T.FPS
    src = Image.open(source_frame(frames, f)).convert("RGB")
    img = finish(src, t)
    overlays(img, t)
    draw_captions(img, t)
    return img.convert("RGB")


# ---------------------------------------------------------------- audio
SR = 44100


def note_hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def reverb(x, seconds=2.4, mix=0.35, seed=0):
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    tt = np.arange(n) / SR
    ir = rng.standard_normal(n) * np.exp(-tt * 6.0 / seconds)
    ir = np.convolve(ir, np.ones(8) / 8, mode="same")         # darker tail
    ir /= np.sqrt((ir ** 2).sum())
    m = len(x) + n
    nfft = 1 << (m - 1).bit_length()
    wet = np.fft.irfft(np.fft.rfft(x, nfft) * np.fft.rfft(ir, nfft), nfft)[: len(x)]
    return (1 - mix) * x + mix * wet * 0.6


def env(n, a, r):
    e = np.ones(n)
    ka, kr = min(n, int(a * SR)), min(n, int(r * SR))
    e[:ka] = np.linspace(0, 1, ka)
    e[-kr:] *= np.linspace(1, 0, kr)
    return e


def pad_voice(freq, dur, bright=4.0):
    tt = np.arange(int(dur * SR)) / SR
    out = np.zeros_like(tt)
    for det in (-0.004, 0.0, 0.0045):
        f = freq * (1 + det)
        for h in range(1, 9):
            out += np.sin(2 * np.pi * f * h * tt + h) * (1 / h) * math.exp(-h / bright)
    return out / 3


def keys(freq, dur=1.6):
    tt = np.arange(int(dur * SR)) / SR
    x = (np.sin(2 * np.pi * freq * tt) + 0.35 * np.sin(2 * np.pi * 2 * freq * tt) * np.exp(-tt * 3)
         + 0.12 * np.sin(2 * np.pi * 3 * freq * tt) * np.exp(-tt * 6))
    return x * np.exp(-tt * 2.2) * env(len(tt), 0.005, 0.2)


def fold(x, n):
    """Wrap everything that rings on past the loop point back onto the start (circular buffer)."""
    out = x[:n].copy()
    k = n
    while k < len(x):
        seg = x[k:k + n]
        out[:len(seg)] += seg
        k += n
    return out


def make_music_and_sfx():
    """Music + effects as one exact loop period: tails past the end continue at the start."""
    n = int(round(T.DUR * SR))
    ext = n + int(6 * SR)
    music = np.zeros(ext)
    sfx = np.zeros(ext)

    def add(buf, t0, sig, g=1.0):
        i = int(t0 * SR)
        j = min(ext, i + len(sig))
        buf[i:j] += g * sig[: j - i]

    # bright, curious bed: C Am F G | C Am F G -> back to C at the loop. Exactly 8 bars per loop.
    chords = [[36, 52, 55, 60], [33, 52, 57, 60], [29, 53, 57, 60], [31, 50, 55, 59],
              [36, 52, 55, 60], [33, 52, 57, 60], [29, 53, 57, 62], [31, 50, 55, 62]]   # C Am F G | C Am F G
    bar = T.DUR / 8
    for k in range(8):
        t0 = k * bar
        ch = chords[k]
        for m in ch[1:]:
            v = pad_voice(note_hz(m), bar + 1.6, bright=2.5)
            add(music, t0, v * env(len(v), 0.6, 1.2), 0.04)
        st = np.arange(int(2.2 * SR)) / SR
        add(music, t0, np.sin(2 * np.pi * note_hz(ch[0]) * st) * np.exp(-st * 1.0) * env(len(st), 0.01, 0.4), 0.26)
        for e in range(8):                                   # pulsing low eighths (tension)
            st2 = np.arange(int(0.25 * SR)) / SR
            add(music, t0 + e * bar / 8, np.sin(2 * np.pi * note_hz(ch[0] + 12) * st2) * np.exp(-st2 * 14), 0.05)
        arp = [ch[1] + 12, ch[2] + 12, ch[3] + 12, ch[2] + 24]
        for e in range(4):
            add(music, t0 + e * bar / 4, keys(note_hz(arp[e % 4]), 0.9) * np.exp(-np.arange(int(0.9 * SR)) / SR * 3), 0.025)
    music = fold(reverb(music, 3.4, 0.5, seed=1), n)            # no fades: the loop is circular

    # --- sound effects (only key moments)
    # --- sound effects (only key moments)
    def thump(f0=110, f1=38, d=1.1, g=1.0):
        st = np.arange(int(d * SR)) / SR
        f = f1 + (f0 - f1) * np.exp(-st * 8)
        return g * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-st * 4.5) * env(len(st), 0.002, 0.2)

    def clink(f=1180, d=0.6):
        st = np.arange(int(d * SR)) / SR
        x = sum(a * np.sin(2 * np.pi * f * r * st) * np.exp(-st * dk) for r, a, dk in
                ((1.0, 0.5, 7), (2.3, 0.3, 9), (3.6, 0.15, 12)))
        return x * env(len(st), 0.001, 0.1)

    def shimmer(d=2.2):
        st = np.arange(int(d * SR)) / SR
        x = sum(np.sin(2 * np.pi * f * st + p) for f, p in ((1175, 0), (1480, 1), (1760, 2), (2217, 3)))
        return x / 4 * np.sin(np.pi * st / d) ** 2

    def swoosh(d=0.6, seed=6, up=True):
        rng = np.random.default_rng(seed)
        x = rng.standard_normal(int(d * SR))
        for _ in range(3):
            x = np.convolve(x, np.ones(10) / 10, mode="same")
        st = np.arange(len(x)) / SR
        f = (300 + 900 * st / d) if up else (900 - 700 * st / d)
        tone = 0.25 * np.sin(2 * np.pi * np.cumsum(f) / SR)
        return (x / (np.abs(x).max() + 1e-9) + tone) * np.sin(np.pi * st / d) ** 2

    def pulse_swish(d=0.45, seed=20):
        rng = np.random.default_rng(seed)
        x = rng.standard_normal(int(d * SR))
        for _ in range(4):
            x = np.convolve(x, np.ones(14) / 14, mode="same")
        st = np.arange(len(x)) / SR
        return x / (np.abs(x).max() + 1e-9) * np.sin(np.pi * st / d) ** 3

    def snap(d=0.25, seed=21):
        rng = np.random.default_rng(seed)
        st = np.arange(int(d * SR)) / SR
        x = rng.standard_normal(len(st)) * np.exp(-st * 40)
        return x + 0.6 * np.sin(2 * np.pi * 220 * st) * np.exp(-st * 25)

    def chomp(d=0.35, seed=22):
        rng = np.random.default_rng(seed)
        x = rng.standard_normal(int(d * SR))
        x = np.convolve(x, np.ones(30) / 30, mode="same")
        st = np.arange(len(x)) / SR
        return x / (np.abs(x).max() + 1e-9) * np.exp(-st * 18) + 0.7 * thump(160, 60, d)

    def plop(f0=260, f1=90, d=0.18):
        st = np.arange(int(d * SR)) / SR
        f = f1 + (f0 - f1) * np.exp(-st * 30)
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-st * 22) * env(len(st), 0.002, 0.03)

    def squelch(d=0.5, seed=31):
        rng = np.random.default_rng(seed)
        x = rng.standard_normal(int(d * SR))
        x = np.convolve(x, np.ones(25) / 25, mode="same")
        st = np.arange(len(x)) / SR
        wob = 1 + 0.6 * np.sin(2 * np.pi * 9 * st)
        return x / (np.abs(x).max() + 1e-9) * wob * np.sin(np.pi * st / d) ** 2

    def drip(f=1400):
        st = np.arange(int(0.12 * SR)) / SR
        ff = f * (1 + 1.5 * st / 0.12)
        return np.sin(2 * np.pi * np.cumsum(ff) / SR) * np.exp(-st * 40)

    def rumble(d=0.8, seed=33):
        rng = np.random.default_rng(seed)
        x = rng.standard_normal(int(d * SR))
        for _ in range(4):
            x = np.convolve(x, np.ones(40) / 40, mode="same")
        st = np.arange(len(x)) / SR
        return x / (np.abs(x).max() + 1e-9) * np.sin(np.pi * st / d)

    def beep(f=1760, d=0.12):
        st = np.arange(int(d * SR)) / SR
        return np.sin(2 * np.pi * f * st) * env(len(st), 0.004, 0.04)

    def boom(d=2.0):
        st = np.arange(int(d * SR)) / SR
        f = 30 + 60 * np.exp(-st * 3)
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-st * 1.8) * env(len(st), 0.005, 0.3)

    def splash_snd(d=1.4, seed=40):
        rng = np.random.default_rng(seed)
        x = rng.standard_normal(int(d * SR))
        x = x - np.convolve(x, np.ones(6) / 6, mode="same") * 0.6
        st = np.arange(len(x)) / SR
        return x / (np.abs(x).max() + 1e-9) * np.exp(-st * 3.2) * env(len(st), 0.003, 0.2)

    def bubbles(d=2.4, seed=41):
        rng = np.random.default_rng(seed)
        out_ = np.zeros(int(d * SR))
        for _ in range(40):
            t0 = rng.uniform(0, d - 0.2)
            b_ = plop(rng.uniform(300, 900), rng.uniform(120, 300), 0.12) * rng.uniform(0.3, 1.0) * (1 - t0 / d)
            i = int(t0 * SR)
            out_[i:i + len(b_)] += b_[: len(out_) - i]
        return out_

    def ping(f=1250, d=1.6):
        st = np.arange(int(d * SR)) / SR
        return np.sin(2 * np.pi * f * st) * np.exp(-st * 3.0) * env(len(st), 0.005, 0.3)

    def hiss(d, seed=50, lp=6):
        rng = np.random.default_rng(seed)
        x = rng.standard_normal(int(d * SR))
        x = x - np.convolve(x, np.ones(lp) / lp, mode="same") * 0.5
        return x / (np.abs(x).max() + 1e-9) * env(int(d * SR), 0.15, 0.25)

    def crackle(d, seed=51, rate=14):
        rng = np.random.default_rng(seed)
        out_ = np.zeros(int(d * SR))
        for _ in range(int(d * rate)):
            i = int(rng.uniform(0, d - 0.05) * SR)
            k = rng.standard_normal(int(0.012 * SR)) * np.exp(-np.arange(int(0.012 * SR)) / SR * 400)
            out_[i:i + len(k)] += k * rng.uniform(0.3, 1.0)
        return out_

    def whoomp(d=1.4):
        w_ = np.concatenate([swoosh(0.5, 52, up=False), np.zeros(int((d - 0.5) * SR))])
        th = thump(150, 45, d)
        n_ = min(len(w_), len(th))
        return 0.6 * w_[:n_] + 0.9 * th[:n_]

    # ---- every sound comes from what is on screen at that moment (same event lists as the picture)
    S = T.SHOTS
    last = len(S) - 1
    tt = np.arange(ext) / SR

    def curve(fn, smooth=0.02):
        """Sample an envelope function of t on a 10 ms grid, wrapping past the loop point."""
        g = np.arange(0, ext / SR, 0.01)
        v = np.array([fn(x % T.DUR) for x in g])
        k = max(1, int(smooth / 0.01))
        v = np.convolve(v, np.ones(k) / k, mode="same")
        return np.interp(tt, g, v)

    rng_ = np.random.default_rng(70)
    noise = rng_.standard_normal(ext)

    def tinkles(d, seed, rate, f_lo=2500, f_hi=7000, decay=2.2):
        """Glass powder: many tiny high pings whose density dies away."""
        r = np.random.default_rng(seed)
        out_ = np.zeros(int(d * SR))
        for _ in range(int(d * rate)):
            t0 = d * r.random() ** decay
            st_ = np.arange(int(0.08 * SR)) / SR
            k = np.sin(2 * np.pi * r.uniform(f_lo, f_hi) * st_) * np.exp(-st_ * r.uniform(40, 90))
            i = int(t0 * SR)
            out_[i:i + len(k)] += k[: len(out_) - i] * r.uniform(0.2, 1.0)
        return out_

    def clang(d=1.8):
        st = np.arange(int(d * SR)) / SR
        x = sum(a * np.sin(2 * np.pi * f * st + p) * np.exp(-st * dk) for f, a, p, dk in
                ((523, 0.5, 0, 3.0), (1187, 0.35, 1, 4.0), (1906, 0.25, 2, 5.5), (2843, 0.18, 3, 7.0), (3720, 0.1, 4, 9.0)))
        return x * env(len(st), 0.001, 0.3)

    def pop_snd(seed, g=1.0, pitch=1.0):
        """The pop: a sharp burst of escaping steam (bright noise snap) + a small body thump."""
        r = np.random.default_rng(seed)
        st_ = np.arange(int(0.35 * SR)) / SR
        x = r.standard_normal(len(st_)) * np.exp(-st_ * 55)
        x = x - np.convolve(x, np.ones(4) / 4, mode="same") * 0.5
        body = thump(260 * pitch, 90 * pitch, 0.35)
        return g * (0.9 * x / (np.abs(x).max() + 1e-9) + 0.6 * body[: len(x)])

    def foam_whoosh(d=0.9, seed=110):
        r = np.random.default_rng(seed)
        x = r.standard_normal(int(d * SR))
        for _ in range(3):
            x = np.convolve(x, np.ones(8) / 8, mode="same")
        st_ = np.arange(len(x)) / SR
        return x / (np.abs(x).max() + 1e-9) * np.exp(-st_ * 4) * env(len(st_), 0.01, 0.2)

    def burst_at(t0, seed, g=1.0):
        add(sfx, t0 + 0.08, pop_snd(seed, 0.9), 0.55 * g)
        add(sfx, t0 + 0.08, crackle(0.25, seed + 1, 200), 0.25 * g)
        add(sfx, t0 + 0.1, foam_whoosh(0.9, seed + 2), 0.18 * g)

    def rocks(d, seed, rate=60):
        """Rock debris: dull low knocks and grit."""
        return crackle(d, seed, rate) * 0.6 + tinkles(d, seed + 1, rate * 0.5, 400, 1400, 1.6) * 0.5

    def zap(d=0.6, f0=2400, f1=300, seed=300):
        """Laser shot: a fast falling sweep + a bright buzz."""
        st_ = np.arange(int(d * SR)) / SR
        f = f1 + (f0 - f1) * np.exp(-st_ * 9)
        x = np.sin(2 * np.pi * np.cumsum(f) / SR) + 0.35 * np.sign(np.sin(2 * np.pi * np.cumsum(f * 0.5) / SR))
        return x * np.exp(-st_ * 5) * env(len(st_), 0.002, 0.1)

    def hum(d, f=55):
        st_ = np.arange(int(d * SR)) / SR
        x = sum(np.sin(2 * np.pi * f * h * st_) / h for h in (1, 2, 3, 5))
        return x * env(len(st_), 0.08, 0.2)

    def sweep(d, f0, f1):
        st_ = np.arange(int(d * SR)) / SR
        f = f0 * (f1 / f0) ** (st_ / d)
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(len(st_), 0.05, 0.15)

    def blast_at(t0, seed, g=1.0):
        """The capsule bursts: crack, boom, glassy shards and a plasma hiss."""
        add(sfx, t0, snap(0.3, seed), 0.45 * g)
        add(sfx, t0, boom(2.2), 0.55 * g)
        add(sfx, t0 + 0.02, tinkles(1.8, seed + 1, 160, 2500, 8000, 1.8), 0.16 * g)
        add(sfx, t0 + 0.05, hiss(1.6, seed + 2, 5) * np.linspace(1.0, 0.2, int(1.6 * SR)), 0.1 * g)
        for k, tw in enumerate((0.3, 0.7, 1.1)):                   # shards flying past the lens
            add(sfx, t0 + tw, swoosh(0.4, seed + 3 + k, up=False), 0.11 * g)

    def honk(f=420, d=0.22):
        st_ = np.arange(int(d * SR)) / SR
        ff = f * (1 + 0.15 * np.sin(np.pi * st_ / d))
        ph = np.cumsum(ff) / SR
        x = np.sign(np.sin(2 * np.pi * ph)) * 0.5 + np.sin(4 * np.pi * ph) * 0.3
        x = np.convolve(x, np.ones(6) / 6, mode="same")
        return x * env(len(st_), 0.02, 0.06)

    def chirp(f=2600, d=0.18):
        st_ = np.arange(int(d * SR)) / SR
        ff = f * (1 - 0.35 * st_ / d) + 300 * np.sin(2 * np.pi * 30 * st_)
        return np.sin(2 * np.pi * np.cumsum(ff) / SR) * env(len(st_), 0.01, 0.06)

    def poof(d=0.7, seed=500):
        r = np.random.default_rng(seed)
        x = r.standard_normal(int(d * SR))
        for _ in range(5):
            x = np.convolve(x, np.ones(18) / 18, mode="same")
        st_ = np.arange(len(x)) / SR
        return x / (np.abs(x).max() + 1e-9) * np.exp(-st_ * 5) * env(len(st_), 0.004, 0.1)

    def cannon(seed):
        """Air cannon: a deep pneumatic boom + a hiss of escaping air."""
        return boom(2.0)[: int(2.0 * SR)] * 0.8 + np.pad(hiss(1.2, seed, 4) * np.linspace(1, 0, int(1.2 * SR)),
                                                          (0, int(0.8 * SR)))[: int(2.0 * SR)] * 0.5

    def impact_at(t0, seed, g=1.0, glass=False):
        add(sfx, t0, thump(150, 45, 1.0), 0.6 * g)
        add(sfx, t0, snap(0.25, seed), 0.45 * g)
        add(sfx, t0 + 0.01, poof(0.8, seed + 1), 0.35 * g)
        add(sfx, t0 + 0.02, crackle(0.35, seed + 2, 120), 0.18 * g)
        if glass:
            add(sfx, t0, tinkles(2.0, seed + 3, 220, 2500, 8000, 1.6), 0.3 * g)
            add(sfx, t0, clang(1.0), 0.08 * g)
        for k, tw in enumerate((0.25, 0.6)):                       # feathers fly past the lens
            add(sfx, t0 + tw, swoosh(0.45, seed + 4 + k, up=False), 0.1 * g)

    def jet(d, seed=600):
        r = np.random.default_rng(seed)
        x = r.standard_normal(int(d * SR))
        for _ in range(6):
            x = np.convolve(x, np.ones(30) / 30, mode="same")
        st_ = np.arange(len(x)) / SR
        return (x / (np.abs(x).max() + 1e-9) * 0.7 + 0.25 * np.sin(2 * np.pi * 96 * st_)) * env(len(x), 0.15, 0.15)

    # ---- every sound comes from what is on screen at that moment (same clocks as the picture)
    def lowpass(x, k):
        for _ in range(3):
            x = np.convolve(x, np.ones(k) / k, mode="same")
        return x

    def wind(d, seed, k=20):
        r = np.random.default_rng(seed)
        x = lowpass(r.standard_normal(int(d * SR)), k)
        return x / (np.abs(x).max() + 1e-9)

    def tear(d=1.6, seed=900):
        """Metal ripping: dense crackle + a falling screech + low boom."""
        st = np.arange(int(d * SR)) / SR
        cr = crackle(d, seed, 260) * np.exp(-st * 2.2)
        f = 900 * np.exp(-st * 1.5) + 180
        scr = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-st * 2.5) * (1 + 0.5 * np.sin(2 * np.pi * 31 * st))
        return 0.8 * cr + 0.25 * scr + 0.9 * boom(d)[: len(st)]

    def groan(d=1.2, f0=70, seed=901):
        st = np.arange(int(d * SR)) / SR
        r = np.random.default_rng(seed)
        f = f0 * (1 + 0.15 * np.sin(2 * np.pi * 1.3 * st) + 0.05 * lowpass(r.standard_normal(len(st)), 400) * 20)
        x = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * 0.3 + np.sin(2 * np.pi * np.cumsum(f * 2.01) / SR)
        return lowpass(x, 6) * np.sin(np.pi * st / d) ** 2

    S = T.SHOTS
    last = len(S) - 1

    def fizz(d, seed, bright=3):
        """Carbonation: dense tiny pops over a soft hiss."""
        return 0.6 * hiss(d, seed, bright) + 0.5 * crackle(d, seed + 1, 900) * env(int(d * SR), 0.05, 0.2)

    def roar(d, seed, strength):
        """The geyser: a wide foamy whoosh-roar following the jet strength curve."""
        r = np.random.default_rng(seed)
        x = r.standard_normal(int(d * SR))
        lo = lowpass(x, 9)
        hi = x - lowpass(x, 4)
        st_ = np.arange(len(x)) / SR
        s = np.array([strength(v) for v in st_[::441]])
        s = np.interp(st_, st_[::441], s)
        y = (0.75 * lo / (np.abs(lo).max() + 1e-9) + 0.35 * hi / (np.abs(hi).max() + 1e-9)) * s
        return y + 0.4 * crackle(d, seed + 1, 500) * s

    def patter(d, seed, rate=70):
        """Soda and foam raining down on the grass."""
        return lowpass(crackle(d, seed, rate), 3) * 2.0 * env(int(d * SR), 0.3, 0.4)

    def clack(seed, f=2100):
        r = np.random.default_rng(seed)
        st_ = np.arange(int(0.06 * SR)) / SR
        return (np.sin(2 * np.pi * f * r.uniform(0.9, 1.1) * st_) * np.exp(-st_ * 90) +
                r.standard_normal(len(st_)) * np.exp(-st_ * 160) * 0.5)

    def ratchet(d, seed, rate=18):
        out_ = np.zeros(int(d * SR))
        for k in range(int(d * rate)):
            c = clack(seed + k, 3200)
            i = int(k / rate * SR)
            out_[i:i + len(c)] += c[: len(out_) - i]
        return out_

    def creak(d, seed):
        st_ = np.arange(int(d * SR)) / SR
        r = np.random.default_rng(seed)
        f = 140 * (1 + 0.25 * np.sin(2 * np.pi * 2.3 * st_) + 0.1 * lowpass(r.standard_normal(len(st_)), 600) * 20)
        x = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * 0.4 + np.sin(2 * np.pi * np.cumsum(f * 3) / SR) * 0.3
        return lowpass(x, 5) * np.sin(np.pi * st_ / d) ** 2

    def bloop_up(d=0.6, f0=180, f1=700):
        st_ = np.arange(int(d * SR)) / SR
        f = f0 * (f1 / f0) ** (st_ / d) * (1 + 0.05 * np.sin(2 * np.pi * 14 * st_))
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(len(st_), 0.03, 0.12)

    def collapse(d=0.3):
        st_ = np.arange(int(d * SR)) / SR
        f = 900 * np.exp(-st_ * 9) + 120
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-st_ * 9) * env(len(st_), 0.002, 0.05)

    def dense_bubbles(d, seed, rate=60, lo=300, hi=1400):
        r = np.random.default_rng(seed)
        out_ = np.zeros(int(d * SR))
        for _ in range(int(d * rate)):
            t0 = r.uniform(0, d - 0.15)
            b_ = plop(r.uniform(lo, hi), r.uniform(100, 300), 0.1) * r.uniform(0.3, 1.0)
            i = int(t0 * SR)
            out_[i:i + len(b_)] += b_[: len(out_) - i]
        return out_

    S = T.SHOTS
    last = len(S) - 1

    def gate(shots, fade=0.04):
        return curve(lambda x: 1.0 if T.shot_index(x) in shots else 0.0, fade)

    def bed(seed, k):
        return lowpass(np.random.default_rng(seed).standard_normal(ext), k)

    def norm_(x):
        x = np.pad(x, (0, max(0, ext - len(x))))[:ext]           # full-length beds
        return x / (np.abs(x).max() + 1e-9)

    # ---- the city (hook, aerial, loop: one continuous take across the seam): pouring salt + crystal hiss
    city = gate((0, T.S_WIDE, last))
    pour = norm_(bed(3000, 7)) * 0.8 + norm_(crackle(ext / SR, 3001, 700)) * 0.35
    sfx += pour * city * 0.22
    hero = gate((0, last))
    whoosh_bed = norm_(bed(3002, 20)) * (1 + 0.6 * np.sin(2 * np.pi * tt / 1.6))
    sfx += whoosh_bed * hero * 0.12                                   # crystals streaming past the lens
    sfx += norm_(tinkles(ext / SR, 3003, 30, 2500, 7000, 1.0)) * hero * 0.06
    rumble_bed = norm_(bed(3004, 60))
    sfx += rumble_bed * city * 0.18
    add(sfx, T.C1 - 0.1, swoosh(0.8, 3005, up=False), 0.14)
    dw = S[T.S_WIDE][1] - T.C1
    add(sfx, T.C1, sweep(dw, 60, 140) * np.linspace(0.3, 1, int(dw * SR)), 0.05)   # the level climbs
    add(sfx, T.T_500[0] - 0.05, boom(1.8), 0.4)
    add(sfx, T.T_500[0] - 0.05, thump(110, 40, 0.9), 0.3)
    # ---- WHY: a thump; rain begins on "rocks" with a far thunder roll
    add(sfx, T.T_WHY[0] - 0.05, thump(140, 60, 0.5), 0.3)
    rain_on = curve(lambda x: T.dio_state(x)["rain"] if T.SET_OF[T.shot_index(x)] == "dio" else 0.0, 0.1)
    rain_bed = norm_(hiss(ext / SR, 3100, 3)) * 0.7 + norm_(crackle(ext / SR, 3101, 400)) * 0.3
    sfx += rain_bed * rain_on * 0.09
    add(sfx, T.T_ROCKS[0] - 0.1, rumble(1.6, 3102), 0.25)
    # ---- macro: every raindrop that lands is a splat; the hero drop is bigger; the freed salt glints
    g = np.random.default_rng(41)
    g.uniform(-7, 7, 40)
    g.uniform(-4, 8, 40)
    drop_t = T.T_RAIN0 + np.sort(g.uniform(0, 1, 40)) * (T.ROCK_T1 - T.T_RAIN0 - 0.4)
    drop_t[0] = T.T_HERODROP
    dr = S[T.S_RAIN][1] - S[T.S_RAIN][0]
    add(sfx, S[T.S_RAIN][0], hiss(dr + 0.1, 3200, 3), 0.05)
    for k, td in enumerate(drop_t):
        if S[T.S_RAIN][0] <= td < S[T.S_RAIN][1]:
            gg = 0.32 if k == 0 else 0.1
            add(sfx, td, plop(900 if k else 600, 200, 0.12), gg)
            add(sfx, td, splash_snd(0.25 if k else 0.5, 3210 + k), gg * 0.5)
    add(sfx, T.T_FREE_HERO, shimmer(1.0), 0.07)
    for k in range(4):
        add(sfx, T.T_FREE_HERO + 0.05 * k, clink(2400 + 300 * k, 0.3), 0.05)
    # ---- the river: babbling water; a small ping for "a little salt"
    river = gate((T.S_RIVER,), 0.08)
    babble = norm_(bed(3300, 4)) * (1 + 0.5 * np.sin(2 * np.pi * 3.1 * tt) * np.sin(2 * np.pi * 0.7 * tt))
    sfx += babble * river * 0.12 + norm_(dense_bubbles(ext / SR, 3301, 25, 500, 1500)) * river * 0.05
    add(sfx, T.T_SOLITTLE[0] - 0.05, ping(1568, 0.9), 0.05)
    add(sfx, T.T_TASTE[0] - 0.05, clink(1800, 0.4), 0.05)
    # ---- the sea: slow swell; DEAD END thud; vapour rises (airy upward sweeps); salt can't (a dull bump)
    sea = gate((T.S_DEAD, T.S_PILE), 0.08)
    swell = norm_(bed(3400, 40)) * (0.6 + 0.4 * np.sin(2 * np.pi * tt / 3.2))
    sfx += swell * sea * 0.16
    add(sfx, T.T_DEAD[0] - 0.05, thump(90, 35, 1.0), 0.45)
    add(sfx, T.T_DEAD[0] - 0.05, clang(1.2), 0.04)
    dv = S[T.S_DEAD][1] - T.T_ESCAPES[0]
    for k in range(3):
        add(sfx, T.T_ESCAPES[0] + 0.25 * k, swoosh(0.7, 3410 + k, up=True), 0.08)
    add(sfx, T.T_ESCAPES[0], hiss(dv + 0.2, 3420, 6), 0.04)
    add(sfx, T.T_CANT[0] - 0.05, thump(200, 120, 0.3), 0.25)
    add(sfx, T.T_CANT[0] + 0.1, thump(180, 110, 0.3), 0.15)
    # ---- time-lapse: the counter whirs faster and faster, salt crystals tinkle in
    dp = T.C7 - T.C6
    add(sfx, T.C6, sweep(dp, 200, 1600) * np.linspace(0.2, 1, int(dp * SR)), 0.04)
    for k in range(40):
        tk = T.C6 + 0.1 + (dp - 0.25) * (k / 40) ** (1 / 2.2)
        add(sfx, tk, clack(3500 + k, 2400), 0.05)
    add(sfx, T.C6, tinkles(dp, 3430, 90, 2500, 8000, 0.6), 0.06)
    # ---- the kitchen: salt pours into the cup; a ding at the half line
    pour_j = curve(lambda x: 1.0 if T.pouring(x) else 0.0, 0.05)
    sfx += norm_(crackle(ext / SR, 3500, 1400)) * pour_j * 0.12 + norm_(bed(3501, 3)) * pour_j * 0.08
    add(sfx, T.T_POUR1, ping(1760, 1.2), 0.08)
    # ---- the sea floor: muffled water, soft settling taps, a balance ding-ding on "as fast as"
    flo = gate((T.S_BAL,), 0.08)
    sfx += norm_(bed(3600, 80)) * flo * 0.14
    for k in range(10):
        add(sfx, T.C8 + 0.3 + 0.38 * k, plop(240, 90, 0.18), 0.06)
    add(sfx, T.T_FAST[0] - 0.05, ping(1318, 1.0), 0.06)
    add(sfx, T.T_FAST[0] + 0.2, ping(1318, 1.0), 0.06)
    for k_ in range(1, len(S)):                                               # every cut: a short air swish
        if k_ != last:
            add(sfx, S[k_][0] - 0.12, pulse_swish(0.35, 80 + k_), 0.07)
    sfx = fold(reverb(sfx, 2.2, 0.35, seed=2), n)
    return music, sfx


def write_wav(path, x):
    pcm = (np.clip(x, -1, 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


# ---------------------------------------------------------------- subtitles
def write_srt(path):
    def ts(x):
        h, m = int(x // 3600), int(x % 3600 // 60)
        s = x % 60
        return f"{h:02d}:{m:02d}:{int(s):02d},{int((s % 1) * 1000):03d}"
    out = []
    wt = TIMING["words"]
    k = 0
    for i, (key, spoken, cap, _p) in enumerate(LINES, 1):
        n = len([w for w in cap.split() if w != "|"])
        a, b = wt[k][0], wt[k + n - 1][1]                 # measured start of first word, end of last word
        k += n
        proper = {"EARTH": "Earth"}

        def norm(w):
            m = re.match(r"^(\W*)(.*?)(\W*)$", w)
            pre, core, post_ = m.groups()
            if core.isupper() and (len(core) > 1 or core == "A"):
                core = proper.get(core, core.lower())
            return pre + core + post_
        words = [norm(w) for w in cap.split() if w != "|"]
        text = " ".join(words)
        text = text[0].upper() + text[1:]
        text = re.sub(r"([.?!]) (\w)", lambda m_: m_.group(1) + " " + m_.group(2).upper(), text)
        out.append(f"{i}\n{ts(a)} --> {ts(b)}\n{text}\n")
    open(path, "w").write("\n".join(out))


def main():
    frames, out = sys.argv[1], sys.argv[2]
    if "--preview" in sys.argv:
        for f in [int(v) for v in sys.argv[sys.argv.index("--preview") + 1].split(",")]:
            render_frame(frames, f).save(f"{out}_{f:04d}.png")
        return
    music, sfx = make_music_and_sfx()
    n = len(music)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", os.path.join(HERE, "vo", "vo_raw.wav"), "-ac", "1",
                          "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    voice = fold(np.frombuffer(raw, np.float32).astype(float), n)
    # Mix three loop periods back to back and keep the middle one: echo tails, ducking and compressor
    # state then carry straight across the loop point, exactly as when the Short replays.
    mw, sw, vo = out + ".music.wav", out + ".sfx.wav", out + ".voice.wav"
    write_wav(mw, np.tile(music / (np.abs(music).max() + 1e-9) * 0.8, 3))
    write_wav(sw, np.tile(sfx / (np.abs(sfx).max() + 1e-9) * 0.8, 3))
    write_wav(vo, np.tile(voice / (np.abs(voice).max() + 1e-9) * 0.89, 3))
    filt = (
        # voice: clean, close and dry (no room echo)
        "[1:a]aformat=sample_rates=44100:channel_layouts=mono,highpass=f=80,"
        "equalizer=f=200:t=q:w=1.0:g=1.5,equalizer=f=3500:t=q:w=1.0:g=1.5,equalizer=f=8000:t=q:w=1.5:g=-1.0,"
        "deesser=i=0.3,acompressor=threshold=-20dB:ratio=2.5:attack=10:release=150:makeup=2,"
        "alimiter=limit=0.9,asplit=2[v1][v2];"
        # music ~6 dB under the voice and ducked further while he speaks
        "[2:a]volume=0.27[mu];[mu][v1]sidechaincompress=threshold=0.03:ratio=6:attack=25:release=420[md];"
        "[3:a]volume=0.42[fx];"
        "[v2][md][fx]amix=inputs=3:normalize=0,aformat=channel_layouts=stereo,"
        f"loudnorm=I=-14:TP=-1.5:LRA=11,aresample=44100,atrim=start_sample={n}:end_sample={2 * n},asetpts=PTS-STARTPTS[a]")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(T.FPS), "-i", "-", "-i", vo, "-i", mw, "-i", sw, "-filter_complex", filt,
           "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "slow", "-crf", "19",
           "-pix_fmt", "yuv420p", "-ar", "44100", "-c:a", "aac", "-b:a", "192k", "-t", str(T.DUR),
           "-movflags", "+faststart", out]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(T.NFRAMES):
        ff.stdin.write(render_frame(frames, f).tobytes())
        if f % 100 == 0:
            print(f"post {f}/{T.NFRAMES}", flush=True)
    ff.stdin.close()
    ff.wait()
    for p_ in (mw, sw, vo):
        os.remove(p_)
    write_srt(os.path.splitext(out)[0] + ".srt")
    print("done:", out)


if __name__ == "__main__":
    main()
