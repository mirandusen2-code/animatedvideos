# Upload: "Cutting a Human in Half Until the Smallest Thing"

Long-form video (not a Short): 1280x720, 30 fps, about 5:01. No narration; the facts are on screen and in the srt.

## Title (recommended)
**I Cut a Human in Half 350 Times**

Alternatives (A/B-test after 1–2 days):
1. Cutting a Human in Half Until the Planck Length
2. What's at the Bottom of You? (350 Cuts)
3. From Your Body to the Smallest Length There Is

## Description
Take a 6-foot human and cut it in half. Then cut the piece in half again. And again. After 6 cuts you are inside
the thigh, after 24 in the red marrow where about 2 million red blood cells are made every second, after 81 at a single
hemoglobin molecule, and after 96 at one iron atom, which is almost entirely empty space. Keep going through the
nucleus, a proton and a quark, past anything an experiment has ever measured, and after 350 cuts you reach the
Planck length: 1.6 × 10^-35 m, the smallest length that may make physical sense.

The figure is an anonymous stylized 3D character. Every cut is a clean cross-section; nothing gory.

Chapters:
0:00 A human
0:08 The thigh
0:16 The thigh bone and spongy bone
0:32 Red marrow and marrow cells
1:00 A stem cell
1:05 A red blood cell
1:37 One hemoglobin molecule
1:46 The heme
1:57 One iron atom
2:09 Almost empty space
2:30 The iron nucleus
2:39 One proton
2:50 A quark
3:13 Nobody knows what's down here
4:24 Strings?
4:36 Quantum foam?
4:47 The smallest piece

Sources: Bianconi et al. 2013, Annals of Human Biology (≈37 trillion cells); NIH / NCI SEER training modules (206 bones,
red marrow); standard hematology references (≈2 million red cells per second, 120-day life, ≈270 million
hemoglobin molecules per cell); NIST (iron: 26 electrons, Fe-56 with 30 neutrons); CODATA 2018 (Planck length
1.616 × 10^-35 m); ZEUS/H1 limits on quark size (< ~10^-19 m).

#science #physics #biology #scale

## Tags
cutting in half, planck length, how small can you go, human body, scale of the universe, atoms, quarks, string theory,
quantum foam, red blood cell, hemoglobin, iron atom, science facts, mind blowing facts, 3d animation, mindblown 3d

## Pinned comment
At which cut would you have stopped? 🔪

## Chapters note
The chapter times above are taken from the level timeline (`levels.py`, `HOLDS`); the srt has a cue for every
on-screen title, fact and "why" line.

## Thumbnails (1280×720, made by `thumbnails.py` from the clean 3D render, no upscaling)
| File | Text | When to use |
|---|---|---|
| `thumb1.jpg` | I CUT A HUMAN IN HALF 350 TIMES | **Recommended** |
| `thumb2.jpg` | 97 CUTS LATER: ONE IRON ATOM | The "how small already?" angle |
| `thumb3.jpg` | WHAT'S AT THE BOTTOM OF YOU? | Curiosity angle, strings level |

## Files
- `cutting-a-human-in-half-until-the-smallest-thing-v4.mp4`: the video.
- `cutting-a-human-in-half-until-the-smallest-thing.srt`: every on-screen text with times (`make_srt.py`).
- `thumb1.jpg`, `thumb2.jpg`, `thumb3.jpg`.
- Source: `scene.py` (Blender), `pose.py`, `levels.py`, `post.py` (overlay + sound + encode), `render_all.sh`.

## QA
- 1280x720, 30 fps, 9044 frames, 5:01.5; H.264 (crf 17) + AAC 192k; loudness -24.5 LUFS integrated, true peak -6.3 dBFS (v4: everything 40 % quieter than v3, on user request) (on user request, quieter than YouTube's -14 so it is comfortable on a phone). Background music (pad + bell melody) at volume 0.027, 26 dB under its first level. Knife 'shing' halved and the effects softened (high shelf -8 dB above 2.5 kHz, low-pass 9 kHz): energy above 2 kHz is 11 dB lower than v2. v4 file name so players do not show a cached older version. On user request the sound is much calmer: music bed -16 dB (volume 0.09), the low thump per cut is a soft tap only on slow cuts, and the fast cut runs have no thump and quieter shings, so there is no 'du-dum' drum beat any more (bass in the fast part 11.7 dB lower than the first version).
- 5949 unique Cycles renders, all present and readable; no black frames (blackdetect).
- Whole video checked on contact sheets every 4 s (76 frames): every level, the level cross-fades, the counter,
  ladder, size label and the end card. Text stays readable when a box or a falling half passes behind it (glow halo).
- Built in 15 parallel segments of 600 frames: frame difference at every seam is within the normal range of its
  neighbours (no jump, no repeated or dropped frame); the largest frame-to-frame changes are the cut-off halves
  falling away, as in the reference.
- Frame 0 shows the figure, the title and the first fact; every cut has its whoosh + chop; level changes get a hit.
- Known minor points: faint speckle on the edges of the quark shells; the marrow cells read a little bright.
