# How hair hangs: the rules the v3 hair is built and checked against

The owner (2026-12-12): the hair kept failing because it was modelled to please image verifiers, not on how hair
flows. Example: hair32's top "bunches/expands awkwardly" from the front; hair14's top is much thinner. This file
is the model of hair physics that every hair change must follow. `v3/tools/hair_flow.py` measures rules R1-R5 on
the strands.

## Physics, with sources

- **Bending length.** Gravity bends a single hair over about 5 cm: ℓ = (A / λg)^(1/3), where A is the bending
  stiffness, λ the mass per length and g gravity. The Rapunzel number Ra = L / ℓ compares a hair's length L with
  that length. A 25 cm ponytail (Ra ≈ 5) has a shape "dominated by gravity". Only near the clamp (the first ~2 cm)
  does elasticity matter.
  - Source: Goldstein, Warren & Ball, "The shape of a ponytail and the statistical physics of hair fiber bundles",
    PRL 108, 078101 (2012), https://ar5iv.arxiv.org/html/1204.0371
  - Consequence: our long hair (50-80 cm, Ra 10-16) goes where gravity and its supports put it. Only short pieces
    (fringe, ahoge, the ends sticking out of the clip; under ~20 cm, Ra < 4) are stiff enough to keep a shape of
    their own.
- **Tension.** The weight of all the hair below a point pulls on it. The same paper's shape equation carries the
  term (L − s): the hair below position s. So the top of a strand is pulled straight and close to the head. The tip
  carries nothing, so natural waves and curl show most toward the tips.
- **Clamped hair starts again.** In a ponytail, the clamp sets the starting angle and the starting width (the same
  paper's boundary conditions R(0) = Rc, R'(0) = tan θc). Hair leaving a clip is a new root: the clip may hold it
  out, and from there gravity takes over.
- **Volume** comes from hairs pushing each other apart (random curvature gives a "swelling pressure", same paper).
  It does not come from hair floating away from the head. Hair stacks in layers on the scalp: hair from higher up
  lies on hair from lower down. Lee & Ko (2001, "Natural hairstyle modeling and animation") build volume this way,
  with collision layers around the head. That paper could not be fetched (the copies were 403 or behind bot
  protection), so its details are not checked here.
- **Static shape** = gravity + bending stiffness + natural curl + collisions, solved as an elastic rod at rest.
  - Source: Bertails et al., "Predicting natural hair shapes by solving the statics of flexible rods", Eurographics
    2005 short paper, https://diglib.eg.org/handle/10.2312/egs.20051029. Only the abstract could be read.
- **Drawing guides say the same.**
  - "Hair, whatever its nature, starts from the skull and then falls". It "grows straight out of the scalp and
    curves as it becomes longer and heavier". Strands look different "whether they are resting on something,
    being pulled, or floating". Source: https://dessindigo.com/en/blog/how-to-draw-hair
  - The hairline "anchors the hair", and the crown is "where most of the hair's weight usually rests". Source:
    https://www.pencilkings.com/?p=1607

## The rules

| Rule | What real hair does | What the checker measures (limit) | Kind |
|---|---|---|---|
| R1 held or hanging | Above the head's widest point (z 1.47, at the ears), long hair either lies on the scalp in a thin layer or hangs straight down from where it left the head (or the clip). Nothing holds hair further out. | For each long-strand point above z 1.47, past its first 5 cm (the root keeps its growth direction), take the smaller of two distances: outside the head surface, and outside the *hanging envelope* (at each compass sector around the head's axis, the furthest the head or the clip reaches at that height or above). Limit 2.5 cm. | hard |
| R2 front outline | Hair falls from its outermost point, so below the widest point the front outline stays put or widens. It never bulges and then pinches back in (a mushroom). | Front-view half-width of all strands in the 10 cm below z 1.47 against the widest above. Limit 0.5 cm inward. | hard |
| R3 gravity | Past its root (or the clip) a long strand only goes down. | Climb of z after the first 5 cm past the root or clip. Limit 1 cm. | hard |
| R4 smooth bends | Long hair bends smoothly under its weight. Tight corners read as kinks and twist VRoid's ribbon. Free tips may curl tighter. | Bend radius at each control point of a long strand below z 1.47, last 10 cm free. Limit 2 cm. | warn |
| R5 flow together | Neighbouring strands run the same way. A strand that turns away is a flyaway or a loop. | Below z 1.30 (under the shoulder split), angle between a strand and the mean direction of other strands within 3 cm, last 10 cm free. Limit 40°. | warn |
| R6 rests below the head | Below the head's widest point long hair hangs from whatever holds it up (head, clip, shoulders, back, chest) and lies on it in a few layers. Nothing holds a cone of hair away from her back. | Distance of each long-strand point below z 1.47 outside the hanging envelope of the head, the clip (1 cm around where strands enter) and the garment surface (`s4_garments3_collision.npz`). Limit 3.5 cm. hair14-34 fail it: their back strands flared up to 14 cm off her back. | hard |

"Long" = at least 4 bending lengths (20 cm). Shorter pieces (fringe, ahoge, clip ends) are stiff enough to hold
their own shape. A strand's part past the clip counts by its own length.

R4 and R5 only warn because hair14, which the owner approved, has a few such strands (bend radius 1.6 cm; 55°
at the hair's bottom edge). They list strands to look at, not reasons to stop.

## How to build hair that follows them (rules for v3/tools/hair_strands.py)

1. Never move hair outward, away from the head, above the widest point. Volume comes only from layers lying on
   layers. Hair26-32 used `--puff=0.03` (3 cm sideways at the temples). It failed R1 and R2: 4.8 cm out, then
   2.8 cm back in. This is the owner's "bunches/expands from the top".
2. Hair pulled to the clip is under tension and lies flat on the hair beneath it (SWEEP_LIFT 0.05 radii, about 5 mm;
   hair26-32 used 1.5 cm).
3. A short free end may stand out from its support for about one bending length. After that gravity arcs it over
   and down (clip ends rise about 3 cm and fall again; hair26-32's rose the whole 11 cm, a spike that failed R3).
4. Waves start small near the top and grow toward the tips (WAVE_GROW). Neighbours wave nearly in step.
5. Below the head, strands hang straight down from where they leave a support, then rest on the shoulders, chest or
   back (drape, drape_front), at most SETTLE_LAYER (3 cm) outside them (`--settle`, R6). The pull-in is spread over
   about a bending length (SETTLE_SMOOTHING), so hair bends onto the shoulder instead of kinking.
6. A half-up is a section of hair under tension:
   - Every strand on the back of the head above the clip goes into the clip (`sweep` with a high release). The hair
     that shows below the clip is laid under the gathered layer above it (`under:`), as if it grew below the part.
   - Each side enters the clip as a fan: strands released higher enter higher (`clip_entry`), never all at one point
     (hair26-33: every strand of a side met one point, a thin rope).
   - The same hair squeezes from a wide strip of scalp into the clip's width, so its layer thickens beside the clip
     (BUNDLE_DEPTH 1 cm; hair from furthest round the head lies outermost) and thins again where the jaws press it.
   - The gathered ends hang from the clip and lie on the hair under them (`rest_tails`), not in a curtain behind it.
   - No twisted rope (HairTwist): a claw clip shows the gathered hair, not a cord across the head.

## Workflow for every hair round

1. Edit the recipe or tool and build the `.vroid` (`v3/work/hairNN_recipe/build.sh`). Its last line runs
   `hair_flow.py`: R1-R3 and R6 must pass. Look at the R4-R5 strands and the plot (`v3/review/hair_flow/hairNN.png`).
2. VRoid round: open, regenerate hair bones, export (see log.md).
3. Assemble, finish and render. Then `v3/tools/scalp_check.py` on the finished .blend: no more than 1 % of the head
   above the ears may show skin from behind or the sides (hair lies on the scalp in layers; VRoid paints the scalp a
   darker pink, so a gap reads as a stripe). hair33 0.3 %, hair35 2.2 % (gathered strands sunk into the skull).
4. Run a blind naturalness A/B on model-only renders (new version vs the last good one, labels shuffled).
5. Then the drawing verifier. The drawing never overrides R1-R3 or R6.
   Before a VRoid round, `hair_flow.py --layers=OUT.png` draws the centre lines as ribbons sorted by depth from
   behind and from the side (which strand covers which). It cannot predict skin gaps: VRoid's ribbons are 3-4 cm
   wide and placed by their own rules, so only the render (scalp_check) can.


## Measured (strand centre lines, front half-width in cm by height)

| z | 1.58 | 1.56 | 1.54 | 1.52 | 1.50 | 1.48 | 1.46 | 1.44 | 1.42 | 1.40 |
|---|---|---|---|---|---|---|---|---|---|---|
| head | 6.7 | 8.0 | 8.7 | 8.9 | 8.9 | 8.7 | 9.6 | 9.3 | 8.0 | 5.8 |
| hair14 (approved) | 8.1 | 9.1 | 10.0 | 9.9 | 9.4 | 10.0 | 10.7 | 12.9 | 12.8 | 14.3 |
| hair32 (rejected top) | 9.9 | 11.9 | 12.8 | 13.2 | 13.6 | 13.1 | 11.9 | 11.3 | 10.7 | 11.6 |
| hair33 | 8.2 | 9.2 | 10.0 | 9.9 | 10.1 | 10.2 | 10.1 | 10.4 | 10.7 | 11.6 |

Checker results:
- hair14: R1-R3 pass; R4 warns on 5 strands, R5 on 9.
- hair26: fails R1-R3.
- hair32: fails R1-R3 (R1 worst 5.5 cm, R2 2.8 cm back in, R3 3.2 cm climb at the clip ends).
- hair33: R1-R3 pass (R1 worst 2.2 cm, the same front lock as hair14); R4 warns on 1 strand, R5 on 3.
