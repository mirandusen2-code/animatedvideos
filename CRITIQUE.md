# Critique of "I Cut a Firing Rocket in Half 177 Times" (run of CRITIQUE_PROMPT.md)

Long-form box-cut video (2:34, no voice), so the Shorts-only checks (voice by frame 3, captions, loop) do not apply.

**First-second test: FAIL.** Frame 0: a thin white rocket on its pad inside an 80 m glass box, a small fire glow and
a steam cloud. The rocket is ~45 % of the frame height but only ~3 % of the width, it is not the brightest thing (the
box edges and the steam are), and the fire is mostly hidden by the pad and the steam. At 180 × 320 it reads as
"a box with a stick in it".

| # | Axis | Score | Evidence |
|---|---|---|---|
| 1 | Hook | 4 | Frame 0 as above; the first real "wow" (nine burning engines cut open) arrives at 0:11. |
| 2 | Retention | 7 | A cut every ~0.65 s keeps it moving, but 0:39–0:49 (cooling channel) is ten seconds of near-identical flat slabs, and 1:54–2:07 (empty space) is one blue cloud. |
| 3 | Clarity | 8 | Every chapter has a title, a fact and a WHY line; the jump from "cooling channel" to "copper grains" needs the copper block (fixed) to read as "we are now inside the metal". |
| 4 | Visual quality | 6 | Engines, chamber, grain map and crystal look good. Glass faces, glows and steam edges carry visible sample grain at 8 spp (the denoiser does not clean alpha). The hot gas at the wall levels is a flat yellow sheet. |
| 5 | Motion design | 8 | Clean knife cuts, halves fly off, cross-fades between levels; no pops. |
| 6 | Typography | 8 | Counter, size and ladder readable; the left panel text is small at phone size. |
| 7 | Sound | 3 | User: "haal die ruis weg". The engine bed (brown noise + hiss + crackle) and the noise-burst whoosh on every cut were heard as noise; a replacement "clean low rumble" was also rejected. Now: music + a clean tone and thump per cut only. |
| 8 | Story | 8 | Rocket → engine → wall → metal → atom → quark is a real journey; the fire-to-copper turn (the fuel cools the wall) is the twist. |
| 9 | Accuracy | 9 | Stylised generic rocket (no brand); public specs, NASA reports, ASM Handbook, NIST, CODATA. |
| 10 | Packaging | 8 | Thumbnail 1 (nine engines cut open with flames) is strong; the title is a proven format. |

**Top 5 problems (by impact on views):**
1. **Noise in the sound** (user feedback, twice). Root cause: I built "ambience" from random noise (brown noise roar,
   hiss, crackle, white-noise whoosh) because the rule said every visible event needs a sound. Fix: no
   noise-generated sound at all; event sounds are clean tones or clean samples, and no continuous beds or rumbles.
2. **Weak frame 0.** Root cause: the box-cut format frames the whole bounding box, and a 70 m rocket is a thin needle
   in a cube. Fix: pick heroes that fill a cube (or start the film on a close-up of the most dramatic part and pull
   back) and check frame 0 at 180 × 320 before the full render.
3. **Empty boxes at cuts 48–51.** Root cause: a clipped mesh only shows surfaces inside the box; when the box sits
   wholly inside one solid there is nothing to show. Found only on the full render (48 frames redone). Fix: for
   every chain box, test in the pose script whether any surface crosses it; fill or move the target if not.
4. **Grain in glass, glows and steam.** Root cause: Cycles' denoiser cleans colour, not alpha; low-alpha layers keep
   8-spp noise. Fix: denoise alpha in post (or render those layers at higher spp) and check a 2× crop of a glow
   frame before the full render.
5. **Flat yellow hot gas at small scales.** Root cause: the flame noise is sized in metres, so in a 1 cm box it is
   one flat colour that clips to yellow. Fix: emissive textures get detail at every level's scale (a second noise
   tied to the box size) and a saturated orange rim.

**What worked and must be kept:** the per-cut culled collections (fast mesh levels), the EBSD grain map as the
bridge from machine to material, and one WHY line per chapter.

# Note: "Why Is the Ocean Salty?" voice redone

User feedback: the voice was bad (rubberband-slowed). Re-voiced with the round-windows recipe (Chatterbox, michael
reference, exaggeration 0.55, cfg 0.45, atempo 1.08, best of up to 8 takes, Whisper-checked), re-timed the whole
picture to the new voice and re-rendered all 1007 frames (33.6 s). Every frame re-checked; −14.1 LUFS; seam diff 4.8.

# Critique of "How Do Trains Turn With No Steering Wheel?" (run of CRITIQUE_PROMPT.md)

**First-second test: PASS.** Frame 0: a train leaning into a curve, headlights on, ballast flying past the lens,
"NO STEERING / SO HOW DO TRAINS TURN?" on screen.

**WHY test: PASS.** Spoken at 5.0 s ("Why is that hard? Both wheels are locked to one solid axle…") over a cut to the lab
wheelset with a big "WHY?", the axle glowing on "solid axle" and "1 TURN = 1 TURN".

| # | Axis | Score | Evidence |
|---|---|---|---|
| 1 | Hook | 9 | Everyday mystery (trains have no steering wheel) + a dramatic leaning train on frame 0. |
| 2 | Retention | 8 | 10 shots in 44.7 s; each lab shot adds a new glowing element (rails, sparks, cones, rings, trails). |
| 3 | Clarity | 9 | Problem (solid axle, longer outer rail) → failure (skid) → trick (cones) → mechanism (slide outward, wide vs narrow) → result (steers itself, self-centers). No loose ends. |
| 4 | Visual quality | 8 | Clean lab look, crisp steel; the world shots are simpler (flat grass, plain trees). |
| 5 | Motion design | 8 | Wheelset rolls, slides and steers along the real curve geometry; damped centering on the straight. |
| 6 | Typography | 9 | Short pills on the parts, leader line for GAP, "SKID!" / "CONES" / "STEERS ITSELF" pops. |
| 7 | Voice and sound | 9 | Back to the round-windows voice after the user called the slowed salty-ocean voice bad; every word heard by Whisper; rumble, shriek, shimmer, swoosh, chime on events. |
| 8 | Story | 9 | Question → WHY → problem → failure → solution → proof → loop "And that's how → trains steer…". |
| 9 | Accuracy | 9 | Practical Engineering, Scientific American, Wikipedia, Feynman; exaggerated taper and "hardly ever" stated on screen / in the description. |
| 10 | Packaging | 8 | Three thumbnails: the train question, the cone reveal, the self-steering axle. |

**Fixed during QA:** voice redone in the round-windows recipe (user feedback on the salty-ocean voice), whole video re-rendered
to the new timing; "Y part" heard by Whisper in the sped-up shift line → 8 takes, kept the one heard as "wide part";
curve labels stacked on each other → moved along the rails; WIDE/NARROW stacked on the clamped right wheel → moved to the left
wheel; NARROW PART touched WIDE PART → lifted; GAP label floated above the flange → placed beside the rail with a leader line;
"SHAPE EXAGGERATED" chip below the 44 px minimum → 46 px; train thumbnail too tight → wider frame.

# Critique of "Why Is the Ocean Salty?" (run of CRITIQUE_PROMPT.md)

**First-second test: PASS.** Frame 0: a city half buried under a salt blizzard, crystals blowing at (and past) the lens,
"500 FT OF OCEAN SALT" on screen. At 180 × 320 it reads as "a city drowning in salt".

**WHY test: PASS.** Spoken at 5.9 s ("Why is the sea so salty? Blame the rocks.") over a cut to the diorama of mountain,
river and sea with a big "WHY?", then rain clouds gathering on "rocks".

| # | Axis | Score | Evidence |
|---|---|---|---|
| 1 | Hook | 9 | Well-known question + an impossible picture (a city under 500 ft of salt) on frame 0. |
| 2 | Retention | 8 | 10 shots in 36.7 s across four sets (city, diorama, boulder macro, kitchen); the sea shots are calmer. |
| 3 | Clarity | 9 | One idea per shot, no loose ends: acid rain → salt freed → river carries a little → sea is a dead end → piles up → half a cup per gallon → stops rising (in = out). |
| 4 | Visual quality | 8 | Crisp city and blizzard; the diorama land is smooth and plain at close range. |
| 5 | Motion design | 8 | Rising salt, rain drops freeing salt, river cubes flowing in, vapor rising, salt filling the sea, the cup filling. |
| 6 | Typography | 9 | Short pills on the objects, year counter, "DEAD END", "IN = OUT"; captions in the safe zone. |
| 7 | Voice and sound | 9 | Calmer, clearer voice (best of 3 takes, slowed 0.85, not sped up); rain, plops, babble, swell, pour, ding on events. |
| 8 | Story | 9 | Claim → WHY → source → transport → trap → build-up → size → balance → loop "And that's why, → if you dried up the ocean…". |
| 9 | Accuracy | 9 | USGS, NOAA, WHOI, UNESCO; vents named in the description; cubes described as a stylization. |
| 10 | Packaging | 9 | Salt-blizzard city frame with a big "500 FT"; question and buried-tower alternatives. |

**Fixed during QA:** river shot ended on a blurry green slope filling 2/3 of the frame → higher camera that shows the
salty river flowing into the salty sea; "SALT STAYS" pill overlapped the "CAN'T." caption → moved up into the sea; SRT
capitalized "half A cup" → single-letter "A" lowercased; "500 FT" thumbnail line smaller than its subline → the number is
now the biggest text.

