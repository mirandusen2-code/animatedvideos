# Rules ledger

Every new Short must pass every rule here. `CRITIQUE_PROMPT.md` adds rules after each video; the source
video is in brackets. Check them off in the video's `UPLOAD.md` QA section.

## First second
- [ ] Frame 0: the hero fills at least 40 % of the frame height (or 80 % of the width for a wide object), is the brightest thing on screen, and is already in action (fire, impact, burst). (Everest: the mountain was small and grey in a dark frame)
- [ ] Frame 0 has near-white next to near-black and one saturated hero colour. (Everest, cloud)
- [ ] One big number or claim on screen from frame 0, at most 2 short lines. (moon)
- [ ] Voice starts by frame 3; a sound hit on frame 0. (moon)
- [ ] Frame 0 downscaled to 180 × 320 still reads instantly. (Everest)

## Retention
- [ ] A cut or a big visible change at least every 2.5 s; no set longer than ~4 s. (cloud, Everest: the pillar waited 2 s for the weight)
- [ ] No dark-on-dark shots: every shot has a clear bright area. (Everest: the "sunlight runs out" shot was dark blue on black)
- [ ] Each shot shows the thing the voice says *at that moment*. (cloud)

## Picture
- [ ] Sharp: no motion blur, grain or upscaling. (moon)
- [ ] The hero never leaves the frame by accident; frame big impacts so the object stays whole. (Everest: the 8-ton weight filled the frame)
- [ ] Particles (dust, smoke) stay subtle: alpha ≤ 0.15, never solid blobs. (Everest)
- [ ] Labels ≥ 44 px, numbers ≥ 96 px, inside the safe zone. (cloud)

## Words and sound
- [ ] Captions chunked by meaning (`|` in the script), synced to the words. (cloud)
- [ ] Every number on screen matches the voice and the research exactly (no 35,880 for 35,876). (Everest)
- [ ] Voice ~8 % faster than default; no repeated phrases. (moon)
- [ ] Loop in picture and voice: the last line flows grammatically into the first, checked with Whisper on two looped plays. (moon)
- [ ] Loudness −14 LUFS; no clicks at the seam. (moon)

## Habits (passed five videos in a row)
- Facts from two sources in `RESEARCH.md`; US units.
- Deliver mp4 + srt + 3 thumbnails + UPLOAD.md.

## Added after user feedback (diamond video)
- [ ] Voice speed like the lightning video (atempo 1.08); never speed up further to fit a length: cut words instead. (user)
- [ ] Sound follows the picture: every visible event (impact, spark, molecule, pencil stroke, light sweep) gets its own sound at its exact time, driven by the same event list in `timeline.py` as the scene. (user, lightning video) ~~Ambience beds follow the set on screen~~ REVOKED (user, rocket video: no rumble, no beds).

## Added after the diamond video
- [ ] A glowing/burning hero keeps a saturated rim (clearly orange/red) with only the core near-white; check the hue at 180 × 320. (diamond: the hot gem read peach)
- [ ] In every shot the object the voice names fills ≥ 25 % of the frame height. (diamond: the ring's stone was ~8 %)
- [ ] A set longer than 3 s gets a clear change of scale or angle halfway. (diamond: the CO2 shot)
- [ ] Emissive heroes keep surface detail (facet edges, normal-based variation). (diamond)
- [ ] post.py asserts label ≥ 44 px and number ≥ 96 px font sizes. (diamond)

## Added after the glass-drop video
- Swinging or moving props stay fully inside the camera frustum while the voice talks about them; check the
  arc in a low-res preview of the key frames before the full render.
- An impact shows contact for ≥ 2 frames; the rebound is smaller than the prop.
- Before a fast camera move, props that are done move out of the way, so nothing crosses the lens.
- The hook shot ends ≤ 0.5 s after its action ends (or re-frames on what is left).
- Check the loop line with Whisper on its own and across the seam; rephrase words that merge ("snip it" → "snippet").

## Added after user feedback (glass-drop video)
- [ ] Frame 0 shows the hero *breaking apart* mid-action: shattering, bursting, exploding into pieces/particles
  that fly toward the camera (the glass drop's head bursting into glitter is the reference). Pick topics and
  story orders where this destruction moment exists, and loop the video so the ending leads back into it. (user)

## Added after the popcorn video
- Print the camera path for every frame of the loop shot before rendering; any time curve evaluated at negative
  time needs a bounded, C1-smooth extension (no exponentials flying off).
- Caption chunks ≤ 3 words or ≤ 18 characters, so they never shrink.
- Labels stay ≥ 120 px above the caption block.
- A key motion (flip, jump, swing) fills ≥ 35 % of the frame height while it happens.
- Every shot shows a new on-screen event at least every 1 s.

## Added after the DART video
- The subject the voice names fills ≥ 10 % of the frame height, or the shot pushes in to that size within 1 s.
- The second shot (right after the hook) keeps moving: real camera travel or a new event at least every 1 s.
- Project the hero's bounding box per frame and keep it out of the caption band (y ≈ 1300–1540).
- The hero's mean luminance after grading is ≥ 0.25; add a rim light on dark-sky shots.
- A hard cut at the loop seam is allowed only if the same title spans the seam and the motion direction continues.

## Added after user feedback (DART video)
- [ ] Every video explains **WHY** they do it: who does this, and what they want to get out of it (DART: test
  whether we can push a killer asteroid off course; NIF: build a clean power source like the Sun). Give the
  WHY its own spoken line within the first 25 % of the video, with its own picture, and repeat it in the
  description. (user)

## Added after the laser-fusion video
- In a close shot, plan a visible event (flash, spark, label pop) at least every 1 s; list the events per shot before rendering.
- A flash or glow may cover the hero for ≤ 0.3 s; glow alpha ≤ 0.5 over the subject a label names.
- Time one frame per set before the full render; if > 60 s, compare SPP 12 vs 24 (after OIDN) and profile the costliest objects.
- A simplified science claim in the voice gets its full version in one sentence of the description.

## Added after the chicken-gun video
- A label must point at the thing it names in every frame it is shown: check its projected anchor on the rendered frame, not only the world point (points behind other objects still project onto them).
- The hero object must be visible when the voice or a label names it; never let a prop (sabot, case, cover) hide it at that moment.
- After a re-render that moves a shot boundary or a camera, recompute which frames belong to the shot (`shot_index`) and delete all of them, including the boundary frame, before rendering.

## Added after the round-windows video
- A flat decal or glass disk on a curved hull sits further out than the chord sagitta, and a decal or crack on a hull that swells is offset more than the swell; otherwise it sinks under the skin and flickers.
- Avoid large transparent sheets parallel to the view direction; time any volume (water, fog) render on one frame before the full run.
- Debris that flies at the camera must miss the lens by more than its own size: print the closest approach of every hero piece before rendering.
- After changing a hero motion that also plays at the loop end, re-render the loop-end frames too, then check the seam pixel diff.
- Keep scratch disk free: delete old frame folders before a new render; a full disk corrupts frames silently.

## Added after the grape-plasma video
- When a size is shown next to a ruler ("½ INCH = GRAPE SIZE"), the object next to the ruler must match it on screen; if the real object is bigger, say "about" in the script and scale the prop, not the claim.
- Emissive "energy" shots (hotspots, glowing rays) can bloom to white as the intensity ramps; check the last frames of the ramp at full size, not only the contact sheet.
- Dark translucent props (water beads) on a dark turntable need a saturated colour and a rim light to read at phone size.
- Full renders run in 2-hour chunks and can survive a container restart: keep frames in the scratchpad, verify every PNG with PIL before resuming.

## Added after the Mentos-geyser video
- Subtitles keep brand names capitalized (Mentos, Diet Coke): map them in write_srt, do not lowercase every all-caps word.
- A thumbnail needs action and contrast: a quiet texture shot (plain craters) loses to the same set with something happening (bubbles bursting).
- Renders of ~1000 frames at 1080×1920 take 6–8 h here (15–50 s/frame); plan for several 2 h resumes and check the last PNG after every stop.
- Captions sit over the lower third: keep the key object of a lab shot (e.g. the candies at the bottom of the bottle) above that band.

## Added after the salty-ocean video
- ~~Slow the voice with rubberband~~ REVOKED (user: the salty-ocean voice was "really bad"). Voice = the round-windows recipe: Chatterbox with michael_ref.wav, exaggeration 0.55, cfg 0.45, atempo 1.08, VO_PAUSE 0.8. Never time-stretch the voice slower and never switch to the default Chatterbox voice.
- Run Whisper on the final sped-up clip of every line (not only the raw take) and regenerate until every key word is heard.
- Generate 3 takes per line and keep the best by Whisper match, confidence and stall time; listen to the winner.
- A camera that ends close to a large untextured surface turns it into a blur at full size: check the last frame of every move at full resolution, not only the contact sheet.
- Object labels near the bottom of the frame must sit above the caption band: check every label against the caption box on the sheets.
- In subtitles, lowercase single-letter "A" too (keep "I"); read the SRT once before delivering.
- A thumbnail with a number: the number is the biggest text.

## Added after the train-wheels video
- After the voice is final, preview every label at full size: chips clamped to the safe column can land on top of each other.
- A label for a gap or contact point gets a leader line to the exact spot; a floating chip is ambiguous.

## Added after user feedback (rocket-cut video)
- [ ] **No noise in the sound, ever.** No white/brown/pink-noise beds, hiss, crackle or noise-burst whooshes, and no
  continuous rumble or ambience bed. Event sounds are clean tones or clean recorded samples; music stays. Check: the
  energy above 3 kHz outside the event hits is at least 40 dB below the mix. (user: "haal die ruis weg", "ik wil niet
  schoon laag gerommel")

## Added after the rocket-cut video
- Frame 0 of a box-cut film: the hero fills the cube (not a thin needle); downscale frame 0 to 180 × 320 before the full render.
- Box-cut chains: test in the pose script that every chain box contains a surface; a box wholly inside one solid renders empty.
- Glass, glows and steam: check a 2× crop of one frame per level for alpha grain before the full render; denoise alpha in post if needed.
- Emissive textures get detail at every level's scale and keep a saturated rim; never a flat clipped yellow.
