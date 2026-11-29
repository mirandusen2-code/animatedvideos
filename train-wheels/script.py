# key, spoken text, caption text (| = chunk break by meaning, CAPS = highlight), pause after (s)
# The last line flows into the first: "And that's how | trains steer around curves..."
LINES = [
 ("hook", "Trains steer around curves with no steering wheel, using a trick hidden in their wheels.",
  "TRAINS | STEER | around CURVES | with NO | STEERING WHEEL, | using a TRICK | HIDDEN | in their WHEELS.", 0.3),
 ("why", "Why is that hard? Both wheels are locked to one solid axle, so they always turn together.",
  "WHY | is that HARD? | BOTH WHEELS | are LOCKED | to ONE | SOLID AXLE, | so they ALWAYS | TURN TOGETHER.", 0.3),
 ("curve", "But in a curve, the outer rail is longer, so the outer wheel has farther to go.",
  "But in a CURVE, | the OUTER RAIL | is LONGER, | so the OUTER WHEEL | has FARTHER | to GO.", 0.3),
 ("skid", "With flat wheels, one wheel would have to skid, and the train would screech around the bend.",
  "With FLAT | WHEELS, | one wheel | would have to | SKID, | and the train | would SCREECH | around the BEND.", 0.3),
 ("cone", "So train wheels are shaped like cones: wide on the inside, narrow on the outside.",
  "So TRAIN WHEELS | are SHAPED | like CONES: | WIDE | on the INSIDE, | NARROW | on the OUTSIDE.", 0.3),
 ("shift", "In a curve, the axle slides outward, so the outer wheel rolls on its wide part, and the inner wheel on its narrow part.",
  "In a CURVE, | the AXLE | SLIDES OUTWARD, | so the OUTER WHEEL | rolls on its | WIDE PART, | and the INNER WHEEL | on its | NARROW PART.", 0.3),
 ("steer", "A wider wheel covers more track with every turn, so the axle steers itself around the bend.",
  "A WIDER WHEEL | covers MORE TRACK | with EVERY TURN, | so the AXLE | STEERS ITSELF | around the BEND.", 0.3),
 ("center", "On straight track, the same trick keeps it centered, so the flanges hardly ever touch the rail.",
  "On STRAIGHT | TRACK, | the SAME TRICK | keeps it | CENTERED, | so the FLANGES | HARDLY EVER | TOUCH | the RAIL.", 0.3),
 ("loop", "And that's how", "And THAT'S HOW", 0.0),
]
