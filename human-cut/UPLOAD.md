# Upload: "Cutting a Human in Half Until the Smallest Thing"

Long-form video (not a Short): 1280x720, 30 fps, about 3:59. No narration; the facts are on screen and in the srt.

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
0:05 The thigh
0:11 The thigh bone
0:17 Spongy bone
0:23 Red marrow
0:33 Marrow cells
0:42 A stem cell
0:46 A red blood cell
0:52 Inside the cell
1:08 One hemoglobin molecule
1:14 The heme
1:22 One iron atom
1:31 Almost empty space
1:49 The iron nucleus
1:55 One proton
2:03 A quark
2:18 Nobody knows what's down here
3:29 Strings?
3:38 Quantum foam?
3:45 The smallest piece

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
- `cutting-a-human-in-half-until-the-smallest-thing-v6.mp4`: the video.
- `cutting-a-human-in-half-until-the-smallest-thing.srt`: every on-screen text with times (`make_srt.py`).
- `thumb1.jpg`, `thumb2.jpg`, `thumb3.jpg`.
- Source: `scene.py` (Blender), `pose.py`, `levels.py`, `post.py` (overlay + sound + encode), `render_all.sh`.

## QA
- 1280x720, 30 fps, 7161 frames, 3:58.7; H.264 (crf 17) + AAC 192k; v6 follows the user's reference video for tempo and sound. Tempo: one cut every ~0.68 s (measured from the reference's blade-pass hits: steady 0.66-0.70 s), a 2.0 s still at each new level, and the fast run in 'nobody knows' like the reference's. Existing renders are reused by snapping each frame's phase to the nearest rendered phase (pose.py, phase_index.json); 98 new renders; no repeated frames. Sound rebuilt band by band to the reference: per cut a soft airy 'shk' plus a deep sub-bass swell (the loudest band, felt more than heard), a quiet sustained pad whose pitch rises as the scale shrinks, music dips at each level change, no bells, no echo. Measured during action vs the reference: sub -16.7 vs -16.4 dB, mid -31.1 vs -30.3, high -39.1 vs -38.9. Loudness -16.2 LUFS (reference -16.4), true peak -2.2 dBFS (reference -2.6).
- 5949 unique Cycles renders, all present and readable; no black frames (blackdetect).
- Whole video checked on contact sheets every 4 s (76 frames): every level, the level cross-fades, the counter,
  ladder, size label and the end card. Text stays readable when a box or a falling half passes behind it (glow halo).
- Built in 15 parallel segments of 600 frames: frame difference at every seam is within the normal range of its
  neighbours (no jump, no repeated or dropped frame); the largest frame-to-frame changes are the cut-off halves
  falling away, as in the reference.
- Frame 0 shows the figure, the title and the first fact; every cut has its whoosh + chop; level changes get a hit.
- Known minor points: faint speckle on the edges of the quark shells; the marrow cells read a little bright.
