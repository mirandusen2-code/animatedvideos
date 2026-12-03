# Upload: "Cutting a Phone in Half Until the Smallest Thing"

Long-form video (not a Short): 1280x720, 30 fps, about 2:18. No narration; the facts are on screen and in the srt.

## Title (recommended)
**I Cut a Phone in Half 150 Times**

Alternatives (A/B-test after 1–2 days):
1. What's Inside Your Phone? (150 Cuts Deep)
2. Cutting a Smartphone in Half Until There's Nothing Left
3. From Your Phone to a Quark in 150 Cuts

## Description
Take a smartphone and cut it in half. Then cut the piece in half again. And again. After 6 cuts you are inside the
phone, after 18 at the main chip, after 24 on the silicon die with over 15 billion transistors, after 36 in 15 layers of
copper wiring, and after 60 at one single transistor, about 150 nanometres across. Keep going through the gate, the
silicon crystal and one silicon atom (almost entirely empty space) down to its nucleus, a proton and finally a quark,
smaller than anything anyone has ever measured.

Every cut is a clean cross-section of a stylized 3D phone; no real brand or model.

Chapters:
0:00 A smartphone
0:05 Inside the phone
0:11 The logic board
0:17 The main chip
0:23 The silicon die
0:29 A CPU core
0:35 15 layers of copper
0:44 The finest wires
0:52 Transistors
0:58 One transistor
1:04 The gate
1:10 A silicon crystal
1:20 One silicon atom
1:28 The inner shells
1:34 Almost empty space
1:50 The nucleus
1:56 One proton
2:02 A quark

Sources: IRDS 2022 / IEEE (FinFET and wiring dimensions, 15+ metal layers); chip makers' public transistor counts
for current phone processors (15+ billion); NIST (silicon: 14 electrons, Si-28 with 14 neutrons, lattice constant
0.543 nm); CODATA 2018 (proton radius 0.84 fm); ZEUS/H1 limits on quark size (< ~10^-18 m).

#science #technology #physics #scale

## Tags
cutting in half, smartphone, what's inside a phone, how small can you go, transistor, microchip, silicon, cpu,
atoms, quarks, scale of the universe, nanotechnology, science facts, mind blowing facts, 3d animation, mindblown 3d

## Pinned comment
At which cut did your phone stop being a phone? 📱🔪

## Thumbnails (1280×720, made by `thumbnails.py` from the clean 3D render, no upscaling)
| File | Text | When to use |
|---|---|---|
| `thumb1.jpg` | I CUT A PHONE IN HALF 150 TIMES | **Recommended** |
| `thumb2.jpg` | 60 CUTS LATER: ONE TRANSISTOR | The "how small already?" angle |
| `thumb3.jpg` | WHAT'S INSIDE YOUR CHIP? | Curiosity angle, the copper wiring inside the chip |

## Files
- `cutting-a-phone-in-half-until-the-smallest-thing.mp4`: the video.
- `cutting-a-phone-in-half-until-the-smallest-thing.srt`: every on-screen text with times (`make_srt.py`).
- `thumb1.jpg`, `thumb2.jpg`, `thumb3.jpg`.
- Source: `scene.py` (Blender), `pose.py`, `levels.py`, `post.py` (overlay + sound + encode), `render_all.sh`.

## QA
- 4131 frames, 1280x720, 30 fps, 2:17.7, H.264 crf 17 + AAC 192 kb/s; 2185 unique Cycles renders (8 spp + OIDN, no motion blur, no upscaling).
- Contact sheets every 2.5 s checked, every chapter: content visible at every level, no clipping holes, no black floor blots.
- Loudness -16.8 LUFS integrated, true peak -2.0 dBFS; every cut has a slice + thump.
- blackdetect: no black frames. Segment seams (every 600 frames): no jumps or repeated frames.
- End card fixed: the number is the size of the last slice; the quark inside is smaller still (no measured quark size exists).
- Known trade-off: "Almost empty space" (1:34-1:50) is deliberately a cube of faint electron haze, the point of the chapter.
