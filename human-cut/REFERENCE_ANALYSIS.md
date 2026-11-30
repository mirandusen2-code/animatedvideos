# Reference analysis: "Cutting the Universe in Half Until the Planck Length" (Quantum Slice)

Made with `ANALYSIS_PROMPT.md`: every frame measured (`tools/frame_metrics.py`, 31,441 frames), every 2 s looked at
(7 contact sheets), one cut cycle looked at frame by frame (12 fps strip, 58-62 s), titles read every 3 s (OCR),
sound read as a spectrogram and per-frame band levels. Source: user upload, 1280x720, 60 fps, h264 + aac, 8:44.

## 1. Premise
A kitchen cleaver halves the observable universe again and again: 615 cuts, from 93 billion light-years down to the
Planck length (1.6 x 10^-35 m). The promise is in the title; the first frame is the whole universe as a sphere.

## 2. Structure (41 levels, one continuous take, no editing cuts)
| time | level (title / fact line) |
|---|---|
| 0:00 | THE OBSERVABLE UNIVERSE: 93 billion light-years across / inside: hundreds of billions of galaxies |
| 0:12 | THE COSMIC WEB: galaxies line up in threads around giant empty voids |
| 0:24 | OUR SUPERCLUSTER: Laniakea, home to about 100,000 galaxies / every glowing dot is a group of galaxies |
| 0:39 | THE LOCAL GROUP: the Milky Way, Andromeda and dozens of dwarf galaxies |
| 0:57 | THE MILKY WAY: about 100,000 light-years across, at least 100 billion stars |
| 1:12 | OUR SPIRAL ARM: we live 26,000 light-years from the center |
| 1:27 | OUR STELLAR NEIGHBORHOOD: every dot is another sun / the nearest star is 4.2 light-years away |
| 1:42 | THE OORT CLOUD: thought to hold trillions of icy comets |
| 1:57 | INTERSTELLAR SPACE: almost nothing for trillions of km / Voyager 1 is out here |
| 2:12 | THE SOLAR SYSTEM: eight planets around one star / Neptune needs 165 years for one orbit |
| 2:36 | A PALE BLUE DOT: that tiny dot is home |
| 2:45 | THE MOON'S ORBIT: the Moon circles Earth at 384,000 km |
| 3:06 | PLANET EARTH: 12,742 km across |
| 3:15 | INSIDE THE EARTH: the core is as hot as the surface of the Sun |
| 3:24 | THE CRUST: the solid ground is only about 35 km thick |
| 3:36 | MOUNTAINS: half of the air lies below 5.5 km |
| 3:51 | A FOREST: Earth has about 3 trillion trees |
| 4:06 | ONE TREE: a big oak can carry 200,000 leaves |
| 4:18 | IN THE CROWN: every leaf is a small solar panel |
| 4:33 | ONE LEAF: 9 cm long, a quarter of a millimeter thick |
| 4:45 | LEAF VEINS: pipes for water and sugar / a slice through the leaf: layers of cells |
| 5:00 | HALFWAY THERE: the width of a thick human hair, 307 cuts to go |
| 5:12 | PLANT CELLS: each one is a tiny chemical factory |
| 5:18 | A CHLOROPLAST: here sunlight is turned into sugar / inside: stacks of membranes |
| 5:33 | THYLAKOID MEMBRANES: the colored dots are proteins that catch light |
| 5:51 | CHLOROPHYLL: the molecule that makes leaves green |
| 6:06 | ONE CARBON ATOM: six electrons around a tiny nucleus |
| 6:21 | ALMOST EMPTY SPACE: the nucleus is tens of thousands of times smaller / if the atom were a stadium, the nucleus would be a pea |
| 6:39 | THE NUCLEUS: six protons and six neutrons |
| 6:48 | ONE PROTON: three quarks, held together by gluons |
| 7:00 | A QUARK: at least 1,000 times smaller than a proton / maybe it has no size at all |
| 7:27 | NOBODY KNOWS WHAT'S DOWN HERE: no experiment can see this / smaller than anything ever measured / trillions of times smaller than a quark |
| 8:06 | STRINGS?: one unproven idea: everything is made of tiny vibrating strings |
| 8:18 | QUANTUM FOAM?: here space itself may start to bubble |
| 8:27 | THE SMALLEST PIECE: barely bigger than the Planck length. One more cut? |
| 8:34 | End card (dark): THE PLANCK LENGTH 1.6 x 10^-35 m / the smallest length that makes sense / 615 CUTS / you cannot cut any further |

Pacing: a level lasts 9-27 s (median ~13 s). Familiar, visual levels get more time (Milky Way, solar system,
Moon, quark), empty stretches go fast. 7:27-8:04 ("nobody knows") is a deliberate acceleration: motion energy climbs
from 6 to 17 and sound hits from ~35 to 94 per 10 s, a rapid-fire run of cuts through featureless space.

## 3. The repeating unit: one cut (~1.1-1.2 s, 66-72 frames at 60 fps), looked at frame by frame
1. Hold (0-0.9 s): the block sits still, camera drifts slightly.
2. Wind-up (~0.25 s): the cleaver enters from off-frame, each cut from a different side (top-left, top-right, below),
   because each cut is along a different axis (x, y, z in turn).
3. Contact (1 frame): the blade is through; the counter ticks (+1) on that exact frame; a sound hit lands on it.
4. Separation (~0.3 s): one half slides away and leaves frame; the kept half stays.
5. Reframe (~0.4 s): the camera eases in so the kept half fills the frame at the same size again.
6. The size line changes only when the longest edge halves (every third cut), e.g. 177,415 ly stays for two cuts, then 88,707 ly.
   This is correct maths: 3 x log2(93 billion ly / 1.6e-35 m) = 616 cuts.
New level: the motion stops for ~1.5-2 s (motion energy 0.0 in a regular pattern every 12-16 s), the title + fact
line fade in at the left, the content of the block changes to the next world (galaxies, planet, tree, cells, atom...).

## 4. Camera
One isometric-ish three-quarter view from above (~35 deg down), long lens, no rotation in the whole video; the
world stays in the same place and only scale changes. Soft studio floor (no horizon), soft contact shadow under the block.

## 5. Art direction
- Background: a single soft-gradient studio colour per chapter, shifting slowly (hue from per-frame data):
  space lilac/blue (hue ~250 -> 210), Earth/nature pale green (hue ~130 -> 90), cells green, atoms ice blue -> pale
  peach (hue ~345 at the nucleus), quarks pink/red, the unknown violet (hue ~240-260), end card dark grey.
- The hero is always a block (glass-edged cube or cuboid) with the world inside: volumetric deep-blue space with
  star dots, purple glowing cosmic-web filaments, a planet with a lava interior, soil layers with grass, leaves,
  green cell walls, striped thylakoid stacks, glowing electron cloud, red/white nucleon balls, blue/pink plasma noise,
  white-blue foam cells.
- The cleaver: a realistic chef's cleaver (steel blade, black handle, three rivets). It has motion blur.
- Materials are soft and clean (no grit); emission glows bloom gently.

## 6. On-screen graphics (all in a fixed layout, 16:9)
- Top centre: the cut counter, big white bold number ("473") with a small amber spaced label "CUTS".
- Bottom centre: the size, white bold ("88,707 ly", "4.8 x 10^-21 m") with a small amber "SIZE"; units change
  with scale (billion ly -> million ly -> ly -> AU -> million km -> km -> m -> cm -> mm -> um -> nm -> pm -> fm ->
  scientific notation).
- Left: a short amber rule, the level title in white bold caps (2-3 lines), one grey fact line below; fades in at
  each new level, can swap the fact line mid-level.
- Right: a vertical scale bar from UNIVERSE to PLANCK with ticks (GALAXY, SUN, EARTH, HUMAN, CELL, ATOM, PROTON) and a
  yellow arrow that moves down with the current size. It shows progress at a glance.
- End card: dark, "THE PLANCK LENGTH / 1.6 x 10^-35 m / the smallest length that makes sense / 615 CUTS / you cannot
  cut any further" over a faint image of the last block.

## 7. Sound (no narration)
- Every cut: a broadband "shing/whoosh" (noise up to 16 kHz) as the blade passes, plus a sub-bass thump (20-80 Hz,
  the loudest band) on the contact frame. ~1 hit per cut; 1,704 onsets in total.
- Music: an ambient pad with slow melodic tones (300-1,800 Hz), ~60-90 bpm feel; in the space chapter it is bass
  heavy (centroid ~750 Hz), in nature it gets lighter and brighter (centroid ~1,300 Hz), in the atom/quantum chapter
  high bell-like arpeggios climb in pitch as the scale shrinks (centroid up to 2,400 Hz), then long falling glides in
  "nobody knows". So the music's pitch follows the scale: smaller = higher.
- Short drop-outs (silence) at some level changes act as breaths.
- Loudness -16.4 LUFS integrated, LRA 7.8 LU, true peak -2.6 dBFS (quieter than our -14 Shorts standard).

## 8. Facts (spot-checked)
93 billion ly, Laniakea ~100,000 galaxies, 26,000 ly to the centre, 4.2 ly to Proxima, 384,000 km, 12,742 km,
3 trillion trees (Crowther 2015), half the air below 5.5 km, crust ~35 km (continental): all correct. The cut count
matches the maths. "As hot as the surface of the Sun" is right (~5,200-6,000 C vs ~5,500 C).

## 9. Ending and loop
No loop: it ends on the dark end card with ~10 s of fading sound. Long-form, not built to replay.

## 10. What works, what is weak
Works: one simple promise; a counter that always moves; the scale bar as a progress bar; every level a new world;
the size line in real units; music pitch rising as things shrink; calm, clean, satisfying.
Weak: first 5 s are slow for a Short (a still sphere); the cleaver's motion blur smears frames; some fact lines are
grey and small; nothing explains WHY (it is a tour, not an explanation); the long empty "nobody knows" stretch.

## 11. Our version: "Cutting a Human in Half Until the Smallest Thing"
Rules: an anonymous, stylised anatomy model (no real person, no gore: clean coloured cross-sections like a museum
model); sharp frames (no motion blur); every cut its own sound; a WHY line per level; US units next to metric at
human scale (feet/inches), metric below that.

Path (bones -> marrow -> blood): a human (6 ft) -> the thigh -> the thigh bone (femur) -> spongy bone -> red
marrow, where blood is made -> a stem cell -> a red blood cell (no nucleus, 270 million hemoglobin) -> one
hemoglobin -> the heme group -> one iron atom (why blood is red) -> almost empty space -> the iron nucleus
(26 protons, 30 neutrons) -> one proton -> a quark -> nobody knows -> the Planck length.
Cuts: 3 x log2(1.8 m / 1.6e-35 m) = about 349.
