# key, spoken text, caption text (| = chunk break by meaning, CAPS = highlight), pause after (s)
# The last line flows into the first: "And that's why | a golf ball's dimples make it fly..."
LINES = [
 ("hook", "A golf ball's dimples make it fly twice as far as a smooth ball.",
  "A GOLF BALL'S | DIMPLES | make it FLY | TWICE AS FAR | as a SMOOTH BALL.", 0.3),
 ("why", "Why would little dents help? Because the real enemy is the air.",
  "WHY | would LITTLE DENTS | HELP? | Because the REAL ENEMY | is the AIR.", 0.3),
 ("smooth", "Around a smooth ball, the air peels off early and leaves a huge, swirling wake.",
  "Around a SMOOTH BALL, | the AIR | PEELS OFF | EARLY | and leaves a HUGE, | SWIRLING WAKE.", 0.3),
 ("drag", "That wake is low pressure, so it pulls the ball backward.",
  "That WAKE | is LOW PRESSURE, | so it PULLS | the BALL | BACKWARD.", 0.3),
 ("dimples", "Dimples stir the air right next to the ball into a thin, churning layer.",
  "DIMPLES | STIR the AIR | right NEXT | to the BALL | into a THIN, | CHURNING LAYER.", 0.3),
 ("cling", "That churning air clings on longer, and wraps farther around the back.",
  "That CHURNING AIR | CLINGS ON | LONGER, | and WRAPS FARTHER | around the BACK.", 0.3),
 ("result", "So the wake shrinks, drag drops by about half, and the ball flies twice as far.",
  "So the WAKE | SHRINKS, | DRAG DROPS | by about HALF, | and the BALL | FLIES | TWICE AS FAR.", 0.3),
 ("loop", "And that's why", "And THAT'S WHY", 0.0),
]
