"""Post-production for the "Why do golf balls have dimples?" Short: grade + bloom, captions & counters in the Shorts
safe zone, original music + clean (noise-free) sound effects + processed voice, loudness -14 LUFS, H.264 1080x1920.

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


def label_at(img, text, p, t, alpha, accent=ICE, dy=-120, dx=0, lead=False):
    x, y = project(p, t)
    if lead and alpha > 0.01:                     # leader line + dot from the chip to the exact spot
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        dr = ImageDraw.Draw(layer)
        a = int(255 * alpha)
        lx, ly = x + dx, y + dy
        for col_, w_ in (((0, 0, 0, a // 2), 8), ((*accent, a), 4)):
            dr.line([(lx, ly), (x, y)], fill=col_, width=w_)
        dr.ellipse([x - 9, y - 9, x + 9, y + 9], fill=(*accent, a), outline=(0, 0, 0, a // 2), width=2)
        img.alpha_composite(layer)
    x += dx
    x = min(max(x, SAFE[0] + 140), SAFE[2] - 140)
    pill(img, text, x, y + dy, 46, alpha=alpha, accent=accent)


HOT = (255, 90, 70)
GREEN = (110, 230, 120)
CYAN = (90, 220, 255)


def pop(t, t0, k=0.2):
    return 1 + k * math.exp(-max(0.0, t - t0) / 0.12) * (t > t0)


def lab(v):
    return T.LO + np.array(v, float)


def overlays(img, t):
    """Big, readable labels (>= 44 px), max 2 text elements at once; labels stay above the caption block."""
    S = T.SHOTS
    i = T.shot_index(t)
    end = lambda: S[i][1] + 0.3  # noqa: E731
    if i == T.S_HIT:                              # the claim on screen from frame 0
        a = 1 - T.smoother((t - (S[i][1] - 0.2)) / 0.2)
        big(img, "2× FARTHER", "WHY THE DIMPLES?", a, color=AMBER)
    if i == T.LOOP_I:
        big(img, "2× FARTHER", "WHY THE DIMPLES?", T.smoother((t - (T.T_WHYL[0] - 0.05)) / 0.25), color=AMBER)
    if i in (T.S_TRAJ, T.S_FLY):
        ps = T.flight(1.0, T.CARRY_S, T.APEX_S, T.Y_S)
        pd = T.flight(1.0, T.CARRY_D, T.APEX_D)
        ud, us = T.flight_u(t)
        label_at(img, "SMOOTH", ps, t, clamp((us - 0.97) / 0.03) * window(t, S[i][0], end(), 0.1), CYAN, -150)
        label_at(img, "DIMPLED", pd, t, clamp((ud - 0.97) / 0.03) * window(t, S[i][0], end(), 0.1), AMBER, -150)
        tw = T.T_TWICE0 if i == T.S_TRAJ else T.T_TWICE
        text_block(img, [["2×"]], CX, 430, 170, colors={0: AMBER}, alpha=window(t, tw[0] - 0.05, end(), 0.1),
                   scale=pop(t, tw[0] - 0.05, 0.25))
    if i == T.S_WHY:
        text_block(img, [["WHY?"]], CX, 430, 150, colors={0: AMBER},
                   alpha=window(t, T.T_WHY[0] - 0.05, T.T_REAL[0] - 0.1, 0.1), scale=pop(t, T.T_WHY[0] - 0.05, 0.25))
        text_block(img, [["THE", "AIR"]], CX, 430, 150, colors={1: CYAN},
                   alpha=window(t, T.T_AIR0[0] - 0.05, end(), 0.1), scale=pop(t, T.T_AIR0[0] - 0.05, 0.25))
    if i == T.S_SMOOTH:
        sep = lab(T.wake_sep_pt(T.SEP_SMOOTH))
        label_at(img, "PEELS OFF", sep, t, window(t, T.T_PEELS[0] - 0.05, T.T_HUGE[0] - 0.1, 0.1), CYAN, -230, -40,
                 lead=True)
        label_at(img, "HUGE WAKE", lab((3.4, 0.0, 0.0)), t, window(t, T.T_HUGE[0] - 0.05, end(), 0.1), AMBER, -330)
    if i == T.S_DRAG:
        label_at(img, "LOW PRESSURE", lab((3.0, 0.0, 0.0)), t, window(t, T.T_LOW[0] - 0.05, end(), 0.1), HOT, -330)
        text_block(img, [["DRAG"]], CX, 430, 150, colors={0: HOT},
                   alpha=window(t, T.T_PULLS[0] - 0.05, end(), 0.1), scale=pop(t, T.T_PULLS[0] - 0.05, 0.25))
    if i == T.S_DIMPLE:
        text_block(img, [["THIN", "CHURNING", "LAYER"]], CX, 430, 104, colors={1: AMBER},
                   alpha=window(t, T.T_THIN[0] - 0.05, end(), 0.1), scale=pop(t, T.T_THIN[0] - 0.05, 0.2))
    if i == T.S_CLING:
        sep = lab(T.wake_sep_pt(T.SEP_DIMPLED))
        label_at(img, "CLINGS ON", sep, t, window(t, T.T_CLINGS[0] - 0.05, T.T_BACK[0] - 0.1, 0.1), GREEN, -230, 60,
                 lead=True)
        label_at(img, "SMALLER WAKE", lab((3.0, 0.0, 0.0)), t, window(t, T.T_BACK[0] - 0.05, end(), 0.1), GREEN, -300)
    if i == T.S_COMPARE:
        label_at(img, "SMOOTH", T.TOP_O + np.array([-1.0, 0.0, 0.0]), t, window(t, S[i][0], end(), 0.1), CYAN, -170)
        label_at(img, "DIMPLED", T.BOT_O + np.array([-1.0, 0.0, 0.0]), t, window(t, S[i][0], end(), 0.1), AMBER, 170)
        text_block(img, [["DRAG", "½"]], CX, 430, 150, colors={0: GREEN, 1: GREEN},
                   alpha=window(t, T.T_HALF[0] - 0.05, end(), 0.1), scale=pop(t, T.T_HALF[0] - 0.05, 0.25))


# ---------------------------------------------------------------- image finishing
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


def echo(x, taps=((0.11, 0.30), (0.23, 0.18), (0.37, 0.10), (0.53, 0.05))):
    """A few clean, deterministic echoes (no noise-based reverb)."""
    out = x.copy()
    for d, g in taps:
        k = int(d * SR)
        out[k:] += g * x[:-k]
    return out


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
    """Music + clean effects as one exact loop period. RULES: no noise anywhere (no hiss, no noise bursts, no beds)."""
    n = int(round(T.DUR * SR))
    ext = n + int(6 * SR)
    music = np.zeros(ext)
    sfx = np.zeros(ext)

    def add(buf, t0, sig, g=1.0):
        i = int(t0 * SR)
        j = min(ext, i + len(sig))
        buf[i:j] += g * sig[: j - i]

    chords = [[38, 54, 57, 62], [35, 54, 59, 62], [31, 55, 59, 62], [33, 52, 57, 61],
              [38, 54, 57, 62], [35, 54, 59, 62], [31, 55, 59, 64], [33, 52, 57, 64]]   # D Bm G A | D Bm G A
    bar = T.DUR / 8
    for k in range(8):
        t0 = k * bar
        ch = chords[k]
        for m in ch[1:]:
            v = pad_voice(note_hz(m), bar + 1.6, bright=2.5)
            add(music, t0, v * env(len(v), 0.6, 1.2), 0.04)
        st = np.arange(int(2.2 * SR)) / SR
        add(music, t0, np.sin(2 * np.pi * note_hz(ch[0]) * st) * np.exp(-st * 1.0) * env(len(st), 0.01, 0.4), 0.26)
        arp = [ch[1] + 12, ch[2] + 12, ch[3] + 12, ch[2] + 24]
        for e in range(4):
            add(music, t0 + e * bar / 4, keys(note_hz(arp[e % 4]), 0.9) * np.exp(-np.arange(int(0.9 * SR)) / SR * 3), 0.025)
    music = fold(echo(music), n)

    # ---- clean event sounds (sines only)
    def thump(f0=110, f1=38, d=1.1):
        st = np.arange(int(d * SR)) / SR
        f = f1 + (f0 - f1) * np.exp(-st * 8)
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-st * 4.5) * env(len(st), 0.002, 0.2)

    def ping(f=1250, d=1.2):
        st = np.arange(int(d * SR)) / SR
        return np.sin(2 * np.pi * f * st) * np.exp(-st * 3.0) * env(len(st), 0.005, 0.3)

    def sweep(d, f0, f1):
        st = np.arange(int(d * SR)) / SR
        f = f0 * (f1 / f0) ** (st / d)
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * st / d) ** 2

    def click(f=2400):
        st = np.arange(int(0.05 * SR)) / SR
        return np.sin(2 * np.pi * f * st) * np.exp(-st * 120)

    def whistle(d, f0, f1):
        """A ball flying: a soft gliding tone with a gentle vibrato."""
        st = np.arange(int(d * SR)) / SR
        f = (f0 + (f1 - f0) * st / d) * (1 + 0.01 * np.sin(2 * np.pi * 6 * st))
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(len(st), 0.08, 0.4)

    S = T.SHOTS
    last = len(S) - 1
    # the strike (frame 0 and again at the loop end): a deep thump + a bright "tock" of the face
    for t0 in (0.0, T.DUR):
        add(sfx, t0, thump(160, 50, 1.0), 0.8)
        add(sfx, t0, ping(1900, 0.25), 0.25)
        add(sfx, t0, ping(2850, 0.18), 0.12)
    add(sfx, 0.25, sweep(1.3, 900, 500), 0.08)                        # the ball leaves the face
    # tracer flights: two gliding tones, the smooth one stops early (lands), the dimpled one goes on
    for i_ in (T.S_TRAJ, T.S_FLY):
        a, b = S[i_][0], S[i_][1]
        span = (b - a) - 0.35
        ls = span * (1 - (1 - 1 / 1.55) ** (1 / 1.6))                 # flight_u: smooth ball lands here
        add(sfx, a, whistle(ls, 700, 420), 0.05)
        add(sfx, a, whistle(span, 980, 560), 0.05)
        add(sfx, a + ls, thump(220, 110, 0.3), 0.25)                 # smooth ball lands
        add(sfx, a + span, thump(220, 110, 0.3), 0.3)               # dimpled ball lands
    # lab
    add(sfx, T.T_WHY[0] - 0.05, thump(140, 60, 0.5), 0.35)
    add(sfx, T.T_AIR0[0] - 0.05, sweep(0.8, 400, 1200), 0.06)
    add(sfx, T.T_PEELS[0] - 0.05, sweep(0.6, 1400, 600), 0.06)       # air peels off
    add(sfx, T.T_HUGE[0] - 0.05, ping(660, 1.2), 0.08)
    add(sfx, T.T_LOW[0] - 0.05, thump(90, 40, 1.2), 0.4)             # low pressure
    add(sfx, T.T_PULLS[0] - 0.05, sweep(0.7, 500, 220), 0.08)        # pulled backward
    add(sfx, T.T_STIR[0] - 0.05, ping(1568, 0.8), 0.05)
    for k in range(6):                                                # tiny swirls rolling over the dimples
        add(sfx, T.T_CHURNING[0] - 0.05 + 0.13 * k, click(2000 + 180 * k), 0.06)
    add(sfx, T.T_CLINGS[0] - 0.05, sweep(0.8, 600, 1300), 0.05)
    add(sfx, T.T_BACK[0] - 0.05, ping(1318, 0.9), 0.06)
    add(sfx, T.T_HALF[0] - 0.05, thump(140, 60, 0.5), 0.3)
    for k, f_ in enumerate((1046, 1318, 1568)):                       # drag halves: a rising chime
        add(sfx, T.T_HALF[0] + 0.08 * k, ping(f_, 1.0), 0.05)
    for k_ in range(1, len(S)):                                       # every cut: a soft clean tick
        if k_ != last:
            add(sfx, S[k_][0] - 0.02, click(1700), 0.10)
    sfx = fold(echo(sfx, ((0.09, 0.2), (0.19, 0.1))), n)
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
        proper = {}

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
