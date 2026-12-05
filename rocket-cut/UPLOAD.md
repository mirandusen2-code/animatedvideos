# Upload: "Cutting a Firing Rocket in Half Until the Smallest Thing"

Long-form video (not a Short): 1280x720, 30 fps, about 2:34. No narration; the facts are on screen and in the srt.

## Title (recommended)
**I Cut a Firing Rocket in Half 177 Times**

Alternatives (A/B-test after 1–2 days):
1. What's Inside a Rocket Engine? (177 Cuts Deep)
2. Cutting a Rocket in Half Until There's Nothing Left
3. From a Rocket on the Pad to a Quark in 177 Cuts

## Description
A rocket stands on its pad, all nine engines at full power, held down by clamps (a static fire). Cut it in half. Then
cut the piece in half again. And again. After 6 cuts you are in the kerosene tank, after 12 at the nine engines,
after 18 inside one combustion chamber burning at over 3,000 °C, after 39 in one cooling channel of its copper wall,
where the fuel itself keeps the engine from melting. Keep going through the copper's crystals, the tangles left by
every firing, the chromium that keeps it strong, one copper atom (almost entirely empty space), its nucleus, a
proton and finally a quark, smaller than anything anyone has ever measured.

Every cut is a clean cross-section of a stylised 3D rocket: no real brand or model. Wall layers, grain colours
(orientation map colours) and cluster sizes are drawn to scale where possible and simplified where needed.

Chapters:
0:00 A rocket on the pad, engines firing
0:11 Nine engines, then one
0:25 The throat and the cooled wall
0:39 One cooling channel
0:49 Copper grains
1:08 Dislocations
1:18 Chromium clusters
1:32 A copper crystal, one copper atom
1:48 Inner shells and almost empty space
2:07 The nucleus and a proton
2:19 A quark

Sources: public specifications of current kerosene/oxygen medium-lift rockets (height ~70 m, nine engines,
~7,600 kN sea-level thrust, ~97 bar chamber pressure, turbopump ~36,000 rpm); NASA Glenn and NASA technical reports
on regeneratively cooled chambers (channels ~1 mm, hot walls under 1 mm, copper alloy liners, thermal fatigue of the
hot wall); ASM Handbook (copper: face-centred cubic, a = 0.3615 nm, annealing twins; CuCrZr precipitate hardening);
NIST (copper: 29 electrons, Cu-63 with 34 neutrons); CODATA 2018 (proton radius 0.84 fm); ZEUS/H1 limits on quark
size (< ~10^-18 m).

#science #rocket #engineering #physics

## Tags
cutting in half, rocket, rocket engine, static fire, what's inside a rocket, how small can you go, combustion chamber,
regenerative cooling, copper, atoms, quarks, scale of the universe, science facts, mind blowing facts, 3d animation,
mindblown 3d

## Pinned comment
At which cut did you stop recognising the rocket? 🚀🔪

## Thumbnails (1280×720, made by `thumbnails.py` from the clean 3D render, no upscaling)
| file | frame | picture | text |
|---|---|---|---|
| `thumb1.jpg` (recommended) | 457 (0:15) | the nine engines cut open, flames inside the nozzles | I CUT A ROCKET IN HALF 177 TIMES |
| `thumb2.jpg` | 558 (0:19) | one engine in cross-section: turbopump, chamber, nozzle, flame | WHAT'S INSIDE A ROCKET ENGINE? |
| `thumb3.jpg` | 862 (0:29) | the flame running along the thin wall at the throat | THE FLAME IS 3,000 °C. THE WALL SURVIVES. |

## Files
- `cutting-a-firing-rocket-in-half-until-the-smallest-thing.mp4`: the video.
- `cutting-a-firing-rocket-in-half-until-the-smallest-thing.srt`: every on-screen text with times (`make_srt.py`).
- `thumb1.jpg`, `thumb2.jpg`, `thumb3.jpg`.
- Source: `world.py` (the rocket model), `scene.py` (Blender), `pose.py`, `levels.py`, `post.py` (overlay + sound +
  encode), `render_all.sh`.

## QA
- Every unique pose (2,531 renders, 1280×720, Cycles 8 spp + denoiser, no motion blur, no upscaling) was checked on
  contact sheets per level and at every cut phase; the whole film was checked on a sheet with one frame every 2.5 s.
- Found and fixed: at cuts 48–51 the box lies wholly inside the 0.9 mm copper hot wall, and the clipped mesh rendered
  as an empty box. Those boxes now hold a solid copper block; the 48 affected frames were rendered again and checked.
- Video: H.264, 4,625 frames, 30 fps, 2:34.2. No black frames (blackdetect). Segment seams at every 600 frames show
  no jump beyond the normal motion.
- Sound: a slice + thump on every cut, an engine-roar bed under the fire chapters, pads. Integrated loudness
  -16.6 LUFS, true peak -2.2 dBFS, LRA 5.0 LU.
- Subtitles: 77 cues, matching every on-screen title, fact and WHY line.
- Known limits: in the first frame the rocket is small in its 80 m box (the attention comes from the fire, steam
  and the first cut 1 s in); at the wall and channel chapters the hot gas is a smooth glow because its texture is
  much larger than the box.
