"""Write the .srt for the long video from the level timeline (there is no narration: these are the on-screen texts)."""
import string
import sys
import levels as L


def ts(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


starts = {li: a for li, a, b in L.HOLDS}
ends = [starts[i + 1] if i + 1 < len(L.LEVELS) else L.T_END_CARD for i in range(len(L.LEVELS))]
blocks = []
for li, lv in enumerate(L.LEVELS):
    a, b = starts[li], ends[li]
    lines = [string.capwords(lv[2].lower())] + lv[3] + [lv[4]]
    step = (b - a) / len(lines)
    for k, s in enumerate(lines):
        blocks.append((a + k * step, a + (k + 1) * step - 0.05, s))
blocks.append((L.T_END_CARD + 0.5, L.DUR, "The bottom: a quark, smaller than anything we have ever measured.\n"
               f"{L.NCUTS} cuts from a rocket firing on its pad."))
with open(sys.argv[1], "w") as fh:
    for i, (a, b, s) in enumerate(blocks, 1):
        fh.write(f"{i}\n{ts(a)} --> {ts(b)}\n{s}\n\n")
print(len(blocks), "cues")
