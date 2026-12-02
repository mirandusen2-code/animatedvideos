"""Three 1280x720 thumbnails from full-resolution preview frames (no upscaling).
The overlay (counter, panel, ladder, size) is painted out by interpolating the smooth background, then big text goes on."""
import os
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import post as P
from post import font

SRC = sys.argv[1]          # render folder (hc_frames)
OUT = os.path.dirname(os.path.abspath(__file__))
SHIFT = 230


def scene(frame):
    """Background + 3D render only (no overlay), with the render moved right to give the text its own space."""
    p = P.FRAME_KEY[frame]
    r = P.load_render(SRC, p["key"])
    r = np.concatenate([np.zeros_like(r[:, :SHIFT]), r[:, :-SHIFT]], 1)
    img = P.over(P.background(p["li"]).copy(), r)
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))


def stroke_text(d, xy, s, size, fill, sw=0, anchor="la"):
    d.text(xy, s, font=font(size, "Black"), fill=fill, anchor=anchor, stroke_width=sw, stroke_fill=(20, 22, 40))


def make(frame, name, lines, accent):
    img = scene(frame)
    # soft light glow behind the text block
    glow = Image.new("L", img.size, 0)
    ImageDraw.Draw(glow).rectangle((10, 160, 520, 560), fill=150)
    glow = glow.filter(ImageFilter.GaussianBlur(60))
    img = Image.composite(Image.new("RGB", img.size, (255, 252, 246)), img, glow)
    d = ImageDraw.Draw(img)
    y = 170
    for s, size, col in lines:
        stroke_text(d, (50, y), s, size, col if col != "A" else accent)
        y += int(size * 1.08)
    img.save(os.path.join(OUT, name), quality=95)
    print(name)


INK = (24, 26, 44)
make(97, "thumb1.jpg", [("I CUT A", 84, INK), ("HUMAN", 130, "A"), ("IN HALF", 84, INK), ("350 TIMES", 96, "A")],
     (235, 120, 30))
make(3601, "thumb2.jpg", [("97 CUTS", 96, "A"), ("LATER:", 84, INK), ("ONE IRON", 84, INK), ("ATOM", 120, "A")],
     (235, 120, 30))
make(8073, "thumb3.jpg", [("WHAT'S AT", 84, INK), ("THE BOTTOM", 96, INK), ("OF YOU?", 120, "A")],
     (90, 90, 220))
