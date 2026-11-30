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

