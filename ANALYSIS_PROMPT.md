# Prompt: frame-by-frame analysis of a reference video

Use this whenever the user hands over a reference video (mp4 via the uploader page, or a URL). The goal is to know the
video well enough to rebuild its format from scratch, and to say which parts make it work.

## 0. Get the file
- URL: `python3 tools/analyze_short.py <url> <out>` (title, channel, stills; the video only with cookies).
- Upload: the "Video naar Claude" page -> `ArtifactData list uploads` -> `Artifact read path=<asset id>` per piece ->
  `python3 tools/join_upload.py <doc.json> <dir> <out.mp4>` (every piece SHA-256 checked).

## 1. Measure every frame (machine pass)
Run `python3 tools/analyze_short.py <mp4> <out> --every 2` and `python3 tools/frame_metrics.py <mp4> <out>`:
- per frame: brightness, motion (difference to the previous frame), scene-change score, dominant hue, saturation;
- per audio frame: loudness (RMS), spectral centroid (bright/dark), onsets (hits), and which band is busy
  (sub/bass/mid/high), so music, voice and effects can be told apart;
- cuts, shot lengths, the rhythm of repeated events (e.g. one knife cut every N seconds), and how that rhythm changes;
- transcript with word times (or: "no narration"), words per minute, pauses;
- on-screen text per shot (OCR), and how it changes (counters, units, labels).

## 2. Look at every frame (human pass)
- Read every contact sheet in order; nothing may be skipped. Note for each sheet what happens, what changes, what repeats.
- At every cut, at every rhythm change and at the first 3 s and the last 5 s: look at full-resolution frames.
- For one typical cycle (e.g. one cut of the knife), look at all frames at full frame rate: anticipation, contact,
  separation, camera move, reveal of the next level, text update, sound hit.

## 3. Describe the format
1. Premise in one sentence, and the promise of the first second.
2. Structure: the levels/chapters in order, with time stamps and how long each lasts; where the pace changes and why.
3. The repeating unit: what one cycle contains, frame by frame, with timings (in frames and seconds).
4. Camera: lens feel, angle, moves, how it hands over from one level to the next.
5. Art direction: backgrounds per chapter (colours as hex), materials, lighting, the hero object, the tool (knife).
6. On-screen graphics: every element (counter, size, title, fact line, scale bar), position, font feel, colours,
   animation in/out, how numbers are formatted (units, scientific notation).
7. Sound: music (tempo, mood, instruments, does it change per chapter), sound effects (which event gets which sound,
   sync to the frame), narration (voice, tempo) or none, loudness, mix.
8. Facts: every claim on screen, checked; mistakes or simplifications noted.
9. Ending and loop: how it ends, the final card, whether it loops.
10. Quality notes: what is excellent, what is weak (motion blur, repeats, sag in the middle, unreadable text).

## 4. Turn it into a build plan
- What to copy (the mechanics that make it work), what to change (our rules: sharp frames, no motion blur,
  captions in the safe zone, every event its own sound, US units where relevant, explain WHY).
- A level list for our version, with sizes, durations, colours and the fact line of each level.
- Technical recipe: scene sets, the cut cycle as a reusable function, the counter/size/scale-bar overlays,
  the sound recipe, the render budget (frames x seconds per frame).

## Rules
- Never guess what a frame shows: look. Never invent numbers: measure.
- Real people are never shown being cut, harmed or killed; use an anonymous body or object.
- Write the result to `<project>/REFERENCE_ANALYSIS.md`.
