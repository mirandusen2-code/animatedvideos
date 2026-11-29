"""Three thumbnail candidates (1080x1920). Usage: python3 thumbnails.py <frames_dir> <out_dir>"""
import os
import sys

from PIL import Image

import post
import timeline as T

frames, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
F_DEAD = int((T.T_CANT[0] + 0.3) * T.FPS)          # the sea cut-away: vapour rising, salt staying
F_WIDE = int((T.T_500[0] - 0.2) * T.FPS)           # the aerial: only the tower top above the salt
for name, f, lines, colors, y in [
    ("thumb_ocean_salt", 0, [["500 FT"], ["OF OCEAN SALT"]], {0: post.AMBER}, 1180),
    ("thumb_why_salty", F_DEAD, [["WHY IS THE"], ["SEA SALTY?"]], {1: post.AMBER}, 560),
    ("thumb_buried", F_WIDE, [["BURIED"], ["IN SALT"]], {1: post.AMBER}, 1250),
]:
    img = post.finish(Image.open(os.path.join(frames, f"f_{f:04d}.png")).convert("RGB"), f / T.FPS)
    if name == "thumb_ocean_salt":                  # the number is the punch: big, the rest smaller under it
        post.text_block(img, [lines[0]], post.CX, y, 230, colors={0: post.AMBER})
        post.text_block(img, [lines[1]], post.CX, y + 230, 96)
    else:
        post.text_block(img, lines, post.CX, y, 124, colors=colors)
    img.convert("RGB").save(os.path.join(out, f"{name}.png"))
    print("saved", name, f)
