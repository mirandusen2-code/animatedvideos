"""Three thumbnail candidates (1080x1920). Usage: python3 thumbnails.py <frames_dir> <out_dir>"""
import os
import sys

from PIL import Image

import post
import timeline as T

frames, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
F_HIT = 0                                             # the squashed ball on the club face, grass and dew flying
F_MACRO = int((T.T_THIN[0] + 0.33) * T.FPS)           # dimples in profile with the thin glowing layer
F_COMPARE = int((T.T_HALF[0] + 0.33) * T.FPS)         # smooth vs dimpled wakes side by side
for name, f, lines, colors, y in [
    ("thumb_why_dimples", F_HIT, [["WHY THE"], ["DIMPLES?"]], {1: post.AMBER}, 1250),
    ("thumb_dents_fly_farther", F_MACRO, [["DENTS = 2×"], ["FARTHER"]], {0: post.AMBER}, 560),
    ("thumb_drag_half", F_COMPARE, [["HALF THE"], ["DRAG"]], {1: post.GREEN}, 1520),
]:
    img = post.finish(Image.open(os.path.join(frames, f"f_{f:04d}.png")).convert("RGB"), f / T.FPS)
    post.text_block(img, lines, post.CX, y, 124, colors=colors)
    img.convert("RGB").save(os.path.join(out, f"{name}.png"))
    print("saved", name, f)
