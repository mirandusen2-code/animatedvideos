"""Three thumbnail candidates (1080x1920). Usage: python3 thumbnails.py <frames_dir> <out_dir>"""
import os
import sys

from PIL import Image

import post
import timeline as T

frames, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
F_TRAIN = 6                                           # the whole train leaning into the curve, headlights on
F_CONE = int((T.T_NARROW[0] + 0.6) * T.FPS)           # the coned wheels with their ghost cones
F_STEER = int((T.T_STEERS[0] + 0.6) * T.FPS)          # the wheelset steering itself, trails glowing
for name, f, lines, colors, y in [
    ("thumb_how_trains_turn", F_TRAIN, [["HOW DO TRAINS"], ["TURN?"]], {1: post.AMBER}, 1250),
    ("thumb_cone_wheels", F_CONE, [["TRAIN WHEELS"], ["ARE CONES"]], {1: post.AMBER}, 1250),
    ("thumb_no_steering", F_STEER, [["NO STEERING"], ["WHEEL?"]], {0: post.AMBER}, 560),
]:
    img = post.finish(Image.open(os.path.join(frames, f"f_{f:04d}.png")).convert("RGB"), f / T.FPS)
    post.text_block(img, lines, post.CX, y, 124, colors=colors)
    img.convert("RGB").save(os.path.join(out, f"{name}.png"))
    print("saved", name, f)
