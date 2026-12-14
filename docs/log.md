# v3 review log

Every iteration: what changed, scores, common-sense check results, unanchored review findings.
Plan: `HANDOFF.md` (steps 0-6). Evidence for v2's problems: `RETRO.md`.

## Step 0: setup (2026-12-08)

- Created `v3/` with `benchmark/`, `refs/`, `vroid/`, `work/`, `out/`, `review/`.
- v1 (`out/`, `work/`) and v2 (`v2/out/`, `v2/work/`) untouched.

## Step 1: benchmarks (2026-12-08)

- Rendered the three free VRoid models with our tools: `v3/benchmark/renders/{avatar_sample_e,base_female,twist_sample}/`
  (`look.png`, `look_face.png`, `eight_light.png`). Booth product images for Manuka, Kikyo, Shinano, Karin.
- Measured triangles, pieces and roughness: `v3/benchmark/LOOK.md`. Smoothness thresholds set from the benchmark
  bodies (p90 ≤ 0.26, p99 ≤ 0.45). v2's body was 0.398 / 0.728, 60–80% rougher than any benchmark.
- Finding that changes a HANDOFF assumption: VRoid hair is 152–213 pieces and reads clean, so the piece count is
  not the cause of the choppy look. Rule changed to "smooth strips in coherent layers, one hair texture".
- Finding: the benchmark faces also show one clean shade band under side light in MToon. The eight-light test
  compares against the benchmark under the same light instead of failing every shade shape.
- Gate: LOOK.md exists, benchmark renders exist in our render setup. PASS.

## Step 2: references, round 1 (2026-12-08)

- Three Codex image agents (built-in image_gen) made the missing sheets from `v3/refs/BRIEF.md`:
  `v3/refs/turnaround/` (flat and line turnaround, palette), `v3/refs/face/` (face sheet, eyes, eye parts,
  blink, mouths), `v3/refs/build/` (hair clump maps, claw clip, garment flats, loafer, hands). Each folder has
  the agent's NOTES.md with prompts and self-reported defects.
- Wrote `v3/check_references.py` and validated it before trusting it: landmark images
  (`v3/refs/consistency/*_landmarks.png`) checked by eye; body-yaw error on the front, side and back views
  ≤ 1.5° (proxy = v2 model silhouettes every 5°, `v3/refs/proxy/`). Fixed along the way: a backdrop gradient
  (face_front) broke the threshold segmentation (now a border flood fill with floating tolerance); hole
  filling turned ahoge loops into blobs that set the skull top (now the first row wider than 6% of the figure);
  a stray outline row biased the face choker row (now the longest dark band); knee heights cannot be measured
  on smoothly tapering stockings (dropped); the clip colour rule caught skin (tightened from measured pixels).
- Round 1 results (`v3/refs/consistency.md`): front, side, back PASS (heights within 2%, palette matches,
  choker and clip present, 5 buttons in front; q45/side show 4, the top one under a hair lock).
  FAIL: q45 drawn at −39° (body −39.3°, head −38.8°), bq135 at −122.3° (no iris visible), face_front's eye
  line 2.1% of the head span lower than face_q45/face_side.
- Accepted without regeneration: `blink.png` does not show outer-first closure (3 tries failed); the rule is
  enforced on the model by the 25/50/75% blink check instead. Hair clump numbers do not correspond across views
  (agent note); the clump maps are used as shape guidance only.
- Round 2: one Codex agent regenerating flat/line q45 and bq135 and face q45/side into `v3/refs/regen/`;
  `check_references.py --candidates=v3/refs/regen` scores them before anything is replaced.
- Round 2 results (`check_references.py --candidates=v3/refs/regen`, `v3/refs/consistency_candidates.md`):
  q45 now PASS (body −43.8°, head −45.4°); face_q45 PASS (−42.2°), and with it face_front PASS. Still
  FAIL: bq135 −114.0° (worse than round 1's −122.3°); face_side eye line 643 px vs median 590 (the round-1
  face_side also fails against the new median: 563). q45 still shows 4 of 5 buttons (top one under hair).
- Round 3 (running): one Codex agent with the checker in its loop, into `v3/refs/regen3/`: bq135 guided by the
  proxy silhouette at exactly −135°, face_side with the iris at row 592 (580–604) on the round-1 framing, q45
  with all five buttons.

## Step 3: VRoid Studio base, setup (2026-12-08)

- VRoid Studio 2.17.1 installed and operated through the shell loop (`v3/vroid/gui.sh`, `v3/vroid/cycle.py`;
  screenshots in `v3/vroid/screens/`). No login needed.
- `.vroid` format: ZIP; `v1model/data.bin` is a schema-less protobuf. Each slider is a message
  {1: name, 2: float} inside a parameter list (field 2); weight 0 = field absent. The same names also appear in
  "transferable group" descriptors (field 3) that the app does not change. GUI Eye Size X = 0.5 wrote exactly
  eyeSizeX = 0.5. `v3/vroid_parameters.py` edits copies; its output for eyeSizeX = 0.5 is byte-identical to the
  app's own save, and an edited file (Eye Size Y 0.25, Leg Length 0.4) opens in the app with those values.
  Newer sliders (Head Tip, Neck Thickness/Width, Chest Prominence, …) are stored under SHA-1-like names; map
  them by setting distinct values in the GUI and diffing when needed.
- VRM export (GUI only): "Delete Transparent Meshes" must be unticked, or the skin under the clothes is
  deleted (19,527 → 23,566 polygons with the full body). `cycle.py export NAME` does the whole export with
  screen checks; author field "Owner".
- Body measuring: `v3/tools/measure_body.py` (skin-only cross-sections, chin from the midline profile) and
  `v3/tools/measure_drawing_body.py` + `body_landmarks.py` (same landmark definitions on a front drawing,
  as fractions of chin-to-sole length because hair hides the skull top).
- Calibration exports (`cal1`, `cal2`): Head Size +0.1 = head ×1.18 (+1 = ×2.77, linear); Body Size −1 =
  ×0.475; Shoulder Width −1 = joints ×0.81; Foot Size −1 = ×0.70; Hand Size −1 = ×0.80; Leg Length +1 ≈
  +0.11 m crotch height. "Waist Width" changes the hips (Japanese 腰), not the narrow waist; VRoid has no
  narrow-waist or thigh slider, so those go to Blender (step 4).
- Default female with Leg Length 0.4: 6.82 heads, crotch 0.527 of stature (ANATOMY target 0.530), thigh
  0.138 m at 1.58 m scale (cap 0.140). Solving for 6.9 heads and crotch 0.530: Leg Length ≈ 0.47, head
  unchanged, Body Size ≈ −0.078 for 1.58 m.
- Open taste question for the owner: B1 and P3 agree on a very slim torso (bust 0.13, waist 0.095 of
  chin-to-sole length, about a 13 cm wide waist at 1.58 m); ANATOMY's estimate is 23 cm; VRoid's default
  is 17 cm.

## Step 3: face fit and eye decals (2026-12-08, late)

- Variant loop: `v3/vroid/variant.sh NAME BASE.vroid name=value ...` (copy with new sliders, open, export,
  import, measure) and `v3/vroid/measure_variant.sh NAME` (export and measure what is open). About 1.5 min
  per variant. Fixes on the way: Unity drops a fast burst of wheel events (scroll.py now spaces 3-line steps
  by 50 ms); the export screen's Reduce Polygons panel may be collapsed (cycle.py checks both layouts); the
  save panel remembers the last folder of any file dialog (cycle.py now goes to v3/vroid/ with Cmd+Shift+G).
- Measurement fixes (`v3/tools/face_landmarks*.py`): the drawn "eye top" was the thin eyelid crease, now the
  first ink run at least 0.8 % of the head thick (the lash); VRoid's lower eyeline is too light for ink, so
  the eye bottom is the last non-skin row below the iris (both sides); brows are the mask component nearest
  where a brow sits, above the crease (pink-aware on the model); face widths ignore the ears (points behind
  the head bone minus 1 cm).
- Slider rates measured (per 1.0, mm at a 233 mm head): eyePosDown −11.6 (eye down), eyePosIn ≈ 7 (inward),
  gazeDownward 13.6 (iris down inside the eye), eyeSizeY +8.4 height (top 5.2 up, bottom 3.2 down), eyeSizeX
  +6.8 white width, eyebrowDown −11.2, eyebrowGather 12.6 inward, mouthUp 8.2, noseUp 12, headNarrow
  (0.80/0.85/0.90/0.95 widths −12.7/−11.3/−9.7/−6.3, eyes ~10 % inward), facelineUp (−0.8/−4.6/−9.8/−9.4).
  "Sunken Cheeks" (chinFullCheeked) widens the lower face; facelineBackward does nothing in the front view;
  "Fem Outlines" raises the chin and widens the face. No slider moves the ears vertically.
- Result `face8` = `pink.vroid` sliders: eyeSizeX 1.0, eyeSizeY 0.46, eyePosDown 0.59, eyePosIn 0.13,
  gazeDownward 0.07, eyebrowDown 0.15, eyebrowSeparate 0.43, mouthUp 0.83, noseUp 0.26, chinRoundness 0.5,
  headNarrow 0.5, facelineDown 0.36, headScaleMag 0.007 (6.90 heads). Against face_front: nose, mouth, irises,
  eye top/bottom, whites and brows within 1.6 mm; face widths +2.6/+0.1/−2.8/−0.1 mm. Residuals: ears sit
  9–19 mm higher than drawn (Blender, step 4), lash inner end 3–5 mm.
- Blink check `v3/tools/blink_check.py` (renders 0/25/50/75/100 %, open area per inner/outer third): PASS on
  face8 and on the textured export; the eye closes evenly (inner corner never first), closed frame has no gap.
  VRoid's sliders kept the blink working, as HANDOFF assumed.
- Palette sampled into `v3/refs/palette.json` (24 materials + outline).
- Eye decals `v3/tools/eye_textures.py` (inputs: `v3/tools/uv_world.py` dump of the eye/brow UV triangles
  with front-view positions): upper lash, lower lash and brow are the eye-parts sheet shapes, fitted onto the
  face sheet marks (affine ECC; lower lash by its ends and lowest point, thinned, fading toward the inner
  corner); crease = smooth quadratic stroke through the drawn crease; iris, pupil, highlights procedural
  (iris ellipse from the face sheet, layout and colours from the eye sheet, line colours from the palette).
  Imported into VRoid (Eyes, Eye Highlights, Eyebrows, Eyeliner: import layer, hide default layer, colour
  calibration off for brows and eyeliner; saved as new custom items) and saved in `pink.vroid`
  (`pink_before_eye_textures.vroid` is the copy before). VRoid embeds re-encoded PNGs in data.bin.
  Export `pink_eyes1.vrm` shows them; outer lash end now within 1.2 mm of the drawing.

## Step 3: outfit, budget, face shading, Blender checks (2026-12-09)

- Outfit in VRoid (`pink.vroid`; copies `pink_before_outfit.vroid`, `pink_before_face_shading.vroid`):
  camisole = VRoid's skin-overlay inner top (it takes the skin's pink shade colour; the cardigan and puffer
  cover it, fix its shade texture in step 4); skirt = the only skirt template, "Mini Skirt (Pencil Skirt)",
  base #333333 / shade #232323; socks preset black thigh-highs; Loafers template, base #4D4B4B / shade
  #333232. No choker template (neck templates are ties and bows): choker goes to Blender with the claw clip.
  Hair: wavy Back preset is the nearest to M04c; colours already palette (main #FA9BC1, highlight #FDC7E0).
- GUI notes: hex fields have a fixed "#" and take 6 characters; clear with Backspace, type, Return (Cmd+A does
  nothing). `gui.sh type` now uses System Events. The export screen keeps its reduction settings; typing "0"
  into a reduction field does not recompute (leave and re-enter the screen). `cycle.py` retries the "Reduce
  Polygons" expand click.
- Budget: default export 48,448 tris (hair 26,868). Export "Hair" reduction 50 → 39,876 (hair 18,900; 75 gives
  only 39,322). "Hair Smoothness" at any value above 0 cuts hair to ~1.2k and straightens the waves: keep 0.
  About 5k left for puffer, cardigan, clip and choker against the ~45k budget.
- Eight-light test failed on `pink_outfit2`: hard shade islands on the nose and cheek under side and back light,
  like the VRoid 2.x default (twist_sample). Cause: Look → Shading → Face (Area −0.8, Hardness 0.9) exports as
  MToon shift 0.71 / toony 0.91. VRoid's mapping (fits all three exports exactly): toony = 1 − (1 − area)(1 −
  hardness)/2, shift = toony − 1 − area. Set Area −0.9, Hardness 0.001 → shift −0.049 / toony 0.051, the
  avatar_sample_e benchmark's values. `pink_outfit4`: even face under all eight lights, PASS
  (`v3/review/step3_outfit4/eight_light_vs_benchmark.png`).
- `face_landmarks_model.py` now hides the hair mesh in its measuring render (the hair covered the eye corners).
  `pink_outfit4` face metrics unchanged from face8 (all within 2.6 mm except the inner lash ends, 5 mm).
  Blink check PASS. Floor PASS (lowest vertex 0.0 mm). Smoothness PASS (body 0.216/0.385, face 0.145/0.426,
  hair 0.352/0.496 vs limits 0.26/0.45, 0.27/0.65, 0.50/0.78).
- References: round-3 q45 (−44.1°, PASS), bq135 (−126.7°, better than −122.3°, still outside 5°) and
  face_side (PASS) moved into place; replaced files in `v3/refs/round2_replaced/`. face_q45's eye line is now
  21 px off the median (tolerance 19.2). The turnaround comparison uses each view's measured body yaw.
- New `v3/tools/turnaround_check.py`: renders the A-pose at each drawing's measured yaw, normalises drawing and
  render like check_references (skull top to soles = 1000 rows, legs centred), scores IoU (all / head / legs)
  and leg landmark rows. `pink_outfit4`: head IoU 0.81–0.87; whole figure 0.60–0.73 (no puffer or cardigan
  yet). Differences, all for step 4: skirt hem at row 560 vs drawn 490 (pencil skirt, too long, not A-line);
  stocking tops at 580 vs 544; hair ends at the chest, drawn to the waist and hips (VRoid's back hair is
  ~20 freehand guide groups; stretch the hair below the shoulders in Blender with its spring bones).

## Step 3: owner feedback round 1, style closer to the drawings (2026-12-09)

Owner: "looks normalish and could pass as a model, but does not match the reference's stylisation"; "weird eye bags
near the eye"; prefers fixes in VRoid. Copy before edits: `pink_before_style.vroid`. Export `pink_style2.vrm`.

- Eye bags: our lower-lash decal (the eye-parts sheet's arc with downward ticks, placed where the face sheet draws its
  lid) sat 1–3 mm below the model's real eye opening and read as a grey bag. `eye_textures.py` now draws the lower lid
  as one thin tapered stroke hugging the bottom of the model's own opening (`uv_world.py` dumps the skin's eye-hole
  outline as "EyeHole"), fading out before the inner corner. Imported as a new Eyeliner layer (old layer hidden),
  item overwritten.
- Skin: VRoid default peach (#FAEBDE / dark #EFBAA3) → pink-white #FEE6E4 / #F5C4C4 / light #FFF5F4, like the drawings.
- Blush: Cheeks colour #FFDDD0 (invisible) → #F3AEC1 (palette blush shade); now a visible soft patch.
- Mouth: Mouth Corners 0.4 (the drawings' slight closed smile).
- Hair: main #FFADC2, highlight #F8D7E2 (white streaks gone); each hair material got a flat #FFB0C4 base layer at
  60 % over VRoid's dark gradient texture (lighter, flatter like the drawings, strand variation kept) and shade
  colour #E6A5BC (was white, so the hair never shaded). Hair outline 0 → 0.05: dark line art on the strands as in
  the drawings. Edited hair saved as custom Front/Back/Side/Ahoge items. Note: changing the panel's Highlight Color
  after a texture edit resets the material's shade layers; set colours inside the texture editor instead.
- Front hair: kept the original preset; the side-parted preset was the closest to Suisei, but its parting reads
  heavier than the drawing. (Bangs shape is a taste call; ask the owner.)
- Checks on `pink_style2`: face metrics unchanged (all within 2.6 mm except the inner lash ends, 5 mm); blink PASS;
  eight-light PASS (`v3/review/style2/light/eight_light.png`); 40,612 tris (hair 19,636); smoothness body
  0.216/0.385, face 0.145/0.426, hair 0.354/0.495, all within limits.
- What VRoid cannot reach (step 4, Blender): the drawings' thin, many-strand hair with flyaways, the hair length
  (waist), the claw-clip half-up and its twisted bows, the choker; the drawn eye has heavier lash mass and a bigger
  catch-light, which a texture pass can still push.

## Owner feedback round 2: references and face shape (2026-12-09 afternoon)

Owner on the step 2 sheets: face_side and face_q45 have a torso that does not turn with the head (fine: use only the
head from them). Mouth: O opens too tall; no fang reference and no fangs on the model; laugh mouth good, but a laugh
also moves the eyes and brows. Blink sheet good, but study a real VTuber blink video. Turnaround good except
flat_q45: her left eye (image right) faces the camera; at 45 degrees it should face a bit to the side. Do not use our
own model renders as the 45-degree guide (too low quality); use anime illustrations. Face on the model: the reference
is sharper and longer; the iris should fill more of the eye with less white, and be taller than wide; suggested a
bald face reference. Delegated: Codex round 4 (`v3/refs/regen4/`: bald face front/q45/side, 7-panel mouth sheets
without fang and with a smaller O, laugh full-face sheets, flat_q45/line_q45 eye fix); a blink-video study
(`v3/review/blink_study/`).

- Finding: `v3/refs/face/face_front.png` (the sheet the model was fitted to) is rounder than the approved H1. Measured
  hair-independently (units of iris spacing S, down from the eye line; scratch tool shape_metrics.py): H1 nose 0.348,
  mouth 0.692, chin 1.171, brow 0.611 above, hair top 1.996 above; widths at 0.6/0.75/0.9 of eye-to-chin 1.415/1.09/
  0.558. Face sheet and old model: chin 1.02–1.05, mouth 0.56–0.58, widths 1.53/1.21/0.66.
- Slider rates found: chinSharp no visible effect from the front; chinSlim 0.5 = chin +0.05 S and widths −6/−8/−12/
  −13 mm (V shape); facelineDown 0.36→0.7 no length change; headNarrow pulls the eyes inward too (bad for width per
  S); chinOutlineFemale 0.6 shortens the chin and widens the face (bad); eyebrowUp ≈ 25 mm per 1.0 (twice
  eyebrowDown's rate); eyeIrisScaleYMag 0.6 makes the iris reach lash to lower lid (lower lid clips it).
- New face `pink_face2` (= probe_face_f; copy before: `pink_before_face2.vroid`): eyePosDown 0.59→0.12, eyebrowDown
  0.15→0 + eyebrowUp 0.31, noseUp 0.26→0.47, mouthUp 0.83→0.22, chinSlim 0.7, eyeSizeX 1.0→0.75, eyeIrisScaleYMag
  0.6, eyeIrisScaleXMag 0.25. Against H1: nose 0.349, mouth 0.695, chin 1.185, brow 0.611, hair top 1.996; widths
  1.486/1.11/0.541 (cheeks 5 % wide). Comparison sheets `v3/review/style2/face_shape_vs_H1.png`, `eyes_vs_H1.png`.
  Face metrics against face_front.png no longer apply (target is H1, then the bald sheet).
- Checks `pink_face2`: blink PASS; eight-light PASS (`v3/review/face2/light/eight_light.png`); 40,612 tris;
  smoothness face 0.144/0.427 (unchanged elsewhere).
- Round 4 references in place (old sheets in `v3/refs/round3_replaced/`; list in `v3/refs/face/NOTES.md`): 7-panel
  mouth sheets (small O, no fang), laugh full-face front/q45, bald face front/q45/side, flat_q45/line_q45 with only the
  new eye band merged into the old image. The full regenerated flat_q45 moved the outlines (body yaw −57); the merge
  keeps them. check_references: q45 PASS; bq135 (−126.7) and face_q45 eye line (564 vs 585) still FAIL, as before.
- Blink study (`v3/review/blink_study/NOTES.md`, Biboo hololive 3D and Finny Live2D videos): blink 130–200 ms at 60 fps
  (close 2–4 frames, closed 4, open 3–5); fast close, slower eased open; the upper lid drops straight down and covers
  the iris from the top (no squash); the lower lid barely moves; closed shape flat or a slight downward arc; no clear
  corner order; brows still. Apply in step 5 (blink timing and shape keys).
- Bald front sheet against H1: chin 1.185 (mark 1.159), widths at 0.6/0.75/0.9: 1.385/1.031/0.49; iris 0.35 wide,
  0.40 tall. face2 was 5–10 % wider than the bald sheet below the cheeks.
- Slider rates: chinRoundness 0.5→0 = chin +0.05 S, widths 1.486/1.11/0.541 → 1.425/0.996/0.466 (narrower, sharper V);
  chinUp 0.3 = chin back up to 1.19; earScaleShrink 0.5 + earLieDown 0.5 = smaller ears that stick out less.
- New face `pink_face3` (= probe_face_h; probe_face_f kept): chinRoundness 0, chinUp 0.3, earScaleShrink 0.5,
  earLieDown 0.5. Nose 0.35, mouth 0.70, chin 1.19 (H1 1.17, bald 1.19); widths 1.47/1.07/0.51 (H1 1.42/1.09/0.56);
  iris 0.34 wide, 0.40 tall (bald 0.35/0.40). Sheet `v3/review/face3/face_shape_vs_refs.png`. Checks: blink PASS;
  eight-light by eye: smooth, no convex cheek shading (`v3/review/face3/light/eight_light.png`).
- VRoid had unsaved edits of unknown origin on pink.vroid (title showed `*`, Undo enabled). The file on disk equalled
  probe_face_f, so I chose Don't Save.

### Owner feedback round 3: rendered detail and face grid (2026-12-09 evening)

Owner: H1 has much more rendered detail than the model's eyes; match the detail of the references. Also check the
forehead (looks short), widths at more heights, and overlay a grid on references and model at several angles.
Delegated the grid tool (Claude subagent); did the eye detail myself.

- Eye detail from H1 (colours sampled on H1's front head; `v3/tools/eye_textures.py` rewritten, output
  `v3/work/eye_textures3/`, imported as new VRoid layers `v3/vroid/textures/{iris,highlight,eyewhite,eyeline}3.png`,
  old layers hidden, items overwritten; backup `v3/vroid/pink_before_eyes3.vroid`):
  - iris: H1 profile, grey-teal top (92,112,120) to light aqua (180,212,210), 12 % darker sides, soft bottom glow,
    faint ring in the lower half, narrow outlined pupil (0.12 x 0.27 of the iris half sizes), soft dark rim;
  - highlights: large shine on the nose side, faint circle (40 %) on the outer side, dot above the pupil, dash at the
    lower outer edge, mirrored between the eyes (the old layout was not mirrored);
  - eye white: new layer, off-white with H1's mauve-grey shadow under the lid (fades out at 22–34 % of the opening
    depth), faint pink corners. VRoid's default white had a shadow too, but above the visible opening;
  - upper lash: rebuilt along the model's own eye opening (uv_world "EyeHole", top edge smoothed): band thickness
    0.20–0.23 of the eye width over the outer half, tapering from t 0.6 to the inner corner (H1 × 1.45, because the
    UV frame is the older, wider eye); long thin tail; two flicks; thin dark line down the outer edge; dark
    brown-grey edges (46,34,37) with a lighter inside (80,68,72); the band fits inside VRoid's eyeline mesh;
  - lower lid pink-brown (160,105,110), crease pink-brown (200,132,134).
- Cheek detail (`v3/tools/cheek_texture.py`, finds the blush, nose and mouth on the exported face texture; layer
  `v3/vroid/textures/cheeks3.png` in VRoid's Cheeks item): six thin "/" hatch strokes per blush, a white sparkle on
  the upper outer side, a white dot on the nose tip and a soft one under the lower lip.
- Export `pink_face5` (= saved pink.vroid). Blink PASS (`v3/review/face5/blink.png`). Known issue: the closed eye is a
  thick dark almond, heavier than before because the lash band is thicker; the closed shape comes from VRoid's blink
  blend shape and is planned for redo in step 5 (blink study: a flat line or a slight downward arc).
- VRoid marks a project as edited right after opening it (title `*`, Undo enabled); that explains the "unsaved edits
  of unknown origin" earlier.
- Face grid (delegated; `v3/tools/face_grid_render.py` + `v3/tools/face_grid.py`, hand-picked reference landmarks in
  `v3/refs/face/grid_landmarks.json`; sheets reference | model | 50 % blend on a 0.1 D grid, D = eye line to chin):
  face3 in `v3/review/face_grid/`, face6 in `v3/review/face_grid_face6/`. Eye line, brow, nose, mouth and chin rows
  agree in front and side. Findings on face3: hairline 0.12–0.17 D too low (brow to hairline 0.42 D vs H1
  0.54–0.59); skull top within 0.02–0.06 D of H1 (so the skull is not short), 0.05–0.09 D taller than the bald
  sheets; ears start about 0.2 D higher than H1 and the span across them is 8 % wider; the back of the skull is about
  0.07 D deeper than H1 in profile; H1's three-quarter head is nearer 40° than 45° (a rigid horizontal shift).
- Hairline raised by 0.15 D (13.3 mm) at the forehead, fading toward the ears (`v3/tools/hairline_texture.py`: moves
  the HairBack cap texture's front edge toward the crown, keeping VRoid's zigzag tips; layer
  `v3/vroid/textures/hairback3.png` in VRoid's Base Hair texture, default layer hidden). Export `pink_face6`
  (= saved pink.vroid). On the grid the hairline now sits on H1's hairline row at the front, and the temple edge is
  within about 0.05 D in profile. The grid's numeric hairline still reads 0.42 D because it measures the cap's mesh
  vertices, not the texture edge.
- Not fixable with VRoid sliders (no ear position or skull depth slider): ears 0.1–0.2 D too high, skull back
  0.07 D deep. Planned for step 4 in Blender (move the ear region down with a smooth falloff; the bun covers the
  skull back).
- Sheets for the owner: `v3/review/face6/face_vs_H1.png`, `v3/review/face6/eyes_vs_H1.png`.

## Owner feedback round 4: blink, lash texture, waist, bangs (2026-12-09 evening)

- Blink: both lids close. The lower lid rises to meet the upper lid (about one third of the travel); recorded in
  `v3/review/blink_study/NOTES.md` for step 5.
- Lash texture (owner: "not enough texture"). H1's lash pixels are warm brown (5th percentile 41,30,33; median
  81,58,60), ours were grey (80,68,72) and flat. `eye_textures.py` now colours the lash with a dark edge (40,29,32),
  a fill shaded from (62,44,47) at the eye to (88,63,66) at the band's top, and three thin lighter strands
  (136,98,101) along the band (`LASH_STRANDS`, `LASH_STRAND_WIDTH`). Output `v3/work/eye_textures4/`; only
  `eyeline4.png` was imported (new top Eyeliner layer, the eye3 layer hidden, item overwritten). Export
  `pink_face7` (= saved pink.vroid). Sheets: `v3/review/face7/lash_vs_H1.png` (Blender) and `vroid_closeup.png`
  (VRoid's own viewport: strands visible; the faint outer highlight renders smoothly there, so the speckle in the
  Blender renders is Blender-only).
- Waist: `v3/review/waist/vroid_vs_B1.png` (B1 front and side next to VRoid screenshots, same height). Awaits the
  owner's choice.
- Bangs: owner keeps the centre part (the current front hair preset). No change.
- VRoid viewport camera: right-drag orbits and is very sensitive (about 20 points per 40 degrees of yaw; 150 points
  vertical flips to a top or bottom view); middle-drag pans; the wheel zooms toward the pivot and stops at a
  minimum. cliclick has no right or middle drag: `/tmp/v3scratch/rdrag.py` posts them through CoreGraphics.
- Bangs correction (owner): the old front hair was side-swept; the target is the drawings' fringe with a clump
  hanging in the middle. Tried every Front preset on the model (contact sheet `/tmp/v3scratch/presets/sheet.png`);
  picked the closest (centre clump between the eyes, strands parted around it, side locks). The preset brought a
  new hair material (material 3) without the round-1 edits, so its crown rendered darker: added the flat
  `hair_flat.png` layer at 60 % and shade colour #E6A5BC again, saved as a new custom Front item. Export
  `pink_face9` (= saved pink.vroid). Sheet `v3/review/face9/bangs_vs_drawing.png`. Still heavier and longer
  than the drawing's fine strands; thin them in step 4 with the rest of the hair.
- Waist: owner keeps VRoid's (about 17 cm). No change.
- cycle.py: clicks now hover, then press and release (Unity drops many instant clicks); the export waits up to
  15 s for the save panel after the dialog's Export (VRoid processes for several seconds first). Note: the
  `shot()` helper re-activates VRoid, which closes open popup menus; capture with plain `screencapture` while a
  menu is open.

## Hair verifiers: fringe length and stray strands (2026-12-09 night)

- Owner asked for verifiers on the hair (their read: the middle clump reaches too far down). Method: drawing and
  render scaled and shifted so the pupil centres coincide (unit = pupil distance, PD; 0 = pupil line, negative =
  above); fresh subagents get only the sheets and a neutral brief (list every hair difference, read the fringe
  off the grid), never our hypothesis. Two verifiers per round, one for the final check.
- Round 1 (face9), both verifiers agree: the middle clump's tip depth matched T1 (model +0.07 to +0.09, drawing
  +0.08 to +0.13); what was off was the fringe over the eyes (2 strands per eye down to the pupil line, drawing at
  the lash line, -0.25), the far iris in three-quarter view (26 % covered vs 4 %), and stiff stray strands
  splaying out at cheek height (front, x +-1.45 to +-2.0).
- New tool `v3/tools/hair_strands.py`: lists and edits hair-editor strands in data.bin (control points are
  fixed32 floats, so edits keep every length; frame fitted to the pink_face9 hair mesh, 5.6 mm median). Edits:
  tip (shorten along the curve to a height in PD, resampling positions, normals and surface u/v), lift, tuck
  (pull sides inside the other strands' outline).
- Applied to pink.vroid -> `pink_hair12` (VRoid opens and exports it; = saved pink.vroid; copy before:
  `pink_before_hair_strands.vroid`): 8 fringe strands over the eyes end at -0.30 (control point; renders at the
  lash line); the 3 inner-corner strands at -0.25; the 3 centre strands 0.035 PD shorter (compromise: T1's tip is
  0.1 lower than T2's); 6 back strands (groups 15 and 21) tucked inside the outline. Round 2 showed a 0.07 lift
  made the front clump too short and left the far iris covered by the inner-corner strands; hence the final mix.
- Final verifier: iris 0 % covered in front (was 5-8 %), far iris 5-10 % in three-quarter (was 26 %); middle tip
  +0.04 (drawing centre tip 0.0, wisps to +0.11); whiskers gone. Sheets `v3/review/hair12/`.
- Remaining, agreed by every round (step 4): head outline narrow at the temples and too little far-side volume
  (0.25-0.5 PD), no half-up twist or clip, ears covered, flat opaque ribbons instead of thin see-through
  strands, sparse fringe over the viewer's-right eye (the preset has one fewer strand there), side-lock spikes over
  the cheeks, a detached back strand on the far jaw in three-quarter view (strand 1, closes when the far side
  gains volume).
- Note: the custom Front item in VRoid's library still has the unedited strands; re-applying it undoes this.

## Step 3 gate passed; step 4 started (2026-12-09 night)

- Owner approved the face. Step 3 base = `pink.vroid` / export `pink_hair12`.
- Note: VRoid was restarted, so its export screen lost the Hair reduction (pink_hair12 has hair 26.7k, total
  46.3k tris). Set Hair reduction 50 again for the final export (was ~19k).
- Step 4 plan:
  - Upper garments (cardigan with 5 buttons, open hooded puffer): delegated as `v3/tools/stage4_upper.py` →
    `v3/work/s4_upper.blend`, review in `v3/review/s4_upper/`; budget 7k tris; body unchanged, so it builds on
    pink_hair12.
  - Hair in VRoid via `hair_strands.py`: length to the waist, temple volume, ear shown on the clip side,
    swept-back top toward the clip; then claw clip, twist and choker in Blender.
  - Skirt (A-line, shorter), thigh-high band higher, camisole shade, inner mouth colour, ears; final budget check.

## Step 4: upper garments in; hair lengthened to the hips and draped over the puffer (2026-12-10 night)

- Upper garments (delegate): `v3/tools/stage4_upper.py` → `v3/work/s4_upper.blend`, sheets `v3/review/s4_upper/`.
  Cardigan 1,880 + Puffer 4,576 tris; rest-pose intersections 0 (were 115/204/455); puffer shells symmetric; hood
  rebuilt as a padded cushion. Open: test-pose intersections at the inner elbow (90°) and armpit (60° arms-down)
  need corrective shapes or sleeve compression; sleeves slimmer and less balloon-like than the drawings; the hood
  barely shows above the shoulders from the front.
- New `v3/tools/assemble.py`: puts the garments onto a fresh VRoid import (re-rigs to the new armature, remaps
  the copies of Face/Armature/colliders the garments drag in). New `v3/tools/collision_surface.py`: rest-pose
  body/cardigan/puffer surface as oriented points (`v3/work/s4_upper_collision.npz`).
- `hair_strands.py` gained `extend:UUID=M` (insert a wavy piece at 70 % of the strand, move the curled tip down,
  scale the strand's mesh division count with its length) and `--collide=` (densify below z 1.45, push 2 cm
  outside the garments, carry pushes down so hair hangs off the hood, smooth). VRoid opens strands with added
  control points. It does NOT regenerate hair bones: after extending, Edit Hair Bounce → Back → Auto-generate Bone
  Group (14) → close → Overwrite → save. Then the bones reach z 0.85 (116 hair bones).
- Drawn hair bottom measured on the normalised turnaround: rows 392-423 (z ≈ 0.95-0.99), V-shaped in the back
  view (|x| 0.158 m ends at row 330); front locks end near row 255-290. (The earlier note "row ~490" was wrong.)
- `pink_hair14.vroid` = pink.vroid + 65 extensions (per-strand drop from scratch `hips_args.py`: tip height by
  final sideways offset, centre z 0.945, front locks z 1.17, ±1.5 cm ragged) + drape over s4_upper. Export
  `pink_hair14.vrm`, assembled `v3/work/s4_hair14.blend`. Hair bottom rows 411-416 (drawing 392-423), V bottom,
  no control point inside the garments.
- Triangles: full hair 45.9k (was 26.7k before lengthening). VRoid export sliders (live count): Hair 50 → hair
  31k; Hair 100 → 30k; Hair 100 + Smoothness 50 → 21.9k (exported `pink_hair14_r50`); + Smoothness 70 → 14.5k
  (`pink_hair14_r70`). Both reduced versions facet the crown silhouette; decide at the final export (try Hair 0
  with Smoothness only, or less division scaling on the extended strands). The Hair slider also cuts VRoid's scalp
  piece in the Body mesh (12,452 → 11,434). Sliders reset to 0 afterwards.
- Hair still to do: front locks heavier than the drawing (2-3 thin locks a side there), temple volume, ear on the
  clip side, swept-back top toward the clip, cheek spikes, sparse viewer's-right fringe; then clip, twist, choker.

## Step 4: hair rounds 15-26 with independent verifiers; clip, twist, choker; hair outline (2026-12-11 early)

- Process: every round = `hair_strands.py` edit → VRoid bone regeneration + export → `assemble.py` →
  `stage4_finish.py` → `turnaround_check.py` → `hair_sheet.py` → two independent verifiers (neutral brief,
  drawing | model tiles scaled to PD = 150 px, guide lines every 0.25 PD, red = anchor, green = pupils).
- New `v3/tools/hair_sheet.py` (head sheets; `--body` gives torso and leg sheets scaled by figure height, guides
  every 2.5 %). New `v3/tools/stage4_finish.py` (delegate): ClawClip 768, HairTwist 864, Choker 224 tris,
  thigh-high band raised, ears lowered, palette shades, inner mouth; all intersections 0.
- `hair_strands.py` gained: `sweep:` (half-up: keep the strand to a release height, arc around the hair
  ellipsoid into the clip, round the corner, hang or `:up` spray), side-frame fix for `tip:`, `hang:` (front
  locks fall straight below the chin), `push:` (fringe forward, cheek strands back), `--from=` (strand geometry
  from another project, so extensions can be redone), `--puff=` (temple width), `--clump=` (long strands gathered
  into locks), depth waves (WAVE_DEPTH), 4 control points per wave, wave phase tied to sideways position so
  neighbours wave together.
- `pink_base15.vroid` = strand base without Bottoms (the skirt comes from Blender). Current hair:
  `pink_hair26.vroid/.vrm`, rebuilt by `v3/work/hair26_recipe/build.sh` (checked: reproduces the strands).
- HairTwist: loose loops removed (strand spray gives the loose ends); rope longer (half-length 8.5 cm, 3 turns).
- Hair outline: VRoid's 0.5 mm outline is ~1 px at review scale, so the strands merged into one pink mass.
  `stage4_finish.py` now sets the hair outline to 1.2 mm in palette "hair outline" (175, 65, 105, sampled from
  the drawings' line art), lighting mix 0. Lock edges now read like the drawings.
- Head IoU front/q45/side/bq135/back: hair19 0.874/0.859/0.881/0.824/0.866 → hair26 0.920/0.888/0.867/0.852/0.913.
- Verifiers now agree these match: crown height and width, fringe length and profile stand-off, ahoge position,
  half-up with clip at back centre and right height, ear visible in side and q45, back depth in profile.
- Still open (agreed by 2+ verifiers): the lower back hair reads as one sheet, not ~12 separate S-wave locks;
  no puffy bow-shaped bunches beside the clip; outer hair spreads sideways over the shoulders (wings) instead of
  falling in front of them; sidelock in front of the ear too wide in profile; front lock tips curl into
  ringlets and stand ~0.6 PD forward on the puffer; hair missing beside the neck in front view (collar shows).
  Tried and dropped: `forward` move of side strands (strands passed through the puffer shoulder and the drape
  threw them out sideways).

## Step 4: skirt in, whole-model verifiers, legs/shoes/clip/choker fixes, budget decision (2026-12-10)

- Skirt (delegate): `v3/tools/stage4_skirt.py` → `v3/work/s4_garments.blend` (Cardigan, Puffer, Skirt), plain
  black A-line, 1,440 tris, review `v3/review/s4_skirt/`. Full model with it: `v3/work/s4_finish26.blend`
  (review `v3/review/s4_finish26/`), 84,694 tris.
- Whole-model verifiers (two, neutral brief, `hair_sheet.py --body` sheets + head sheets):
  - Garments: hood missing (drawn: padded hood framing the neck in front, 16.5-24 % of the height, to ±11 %,
    draping to 27 % behind); cardigan hem 2 % short (31.8 vs 33.9 %, so a 3.1 % white band shows); buttons
    faint; collar too tall behind the neck and lapel-like in front; no zip teeth or snaps; long ribbed cuffs
    instead of short gathered ones; quilting fainter and sides boxier. Skirt length, flare and seams match.
  - Legs: shin a straight tube (drawn: calf peaks higher, slim ankle; up to 17 % wider than drawn at 79-89 %);
    loafers too low and flat; clip 0.64 vs 0.76 PD tall, thin prongs; choker thin and grey.
- `hair_sheet.py` bug: the drawn front irises break into fragments, so the old 3x3 closing found pieces and
  measured the drawing's PD 6 % short, which scaled every drawing head panel 6 % too big (all earlier hair
  sheets). Fixed: fragments within IRIS_MERGE px merge, centre = mean of their teal pixels. Drawing irises now
  sit on the green guide lines.
- `stage4_finish.py`: `reshape_legs` (LEG_PROFILE, widths about each leg's centre line from measured
  drawing/model width ratios; after: within ~5 % at most heights, was up to 17 %), `raise_shoes`
  (SHOE_STRETCH 1.2; 1.35 overshot the heel counter and spiked the front tab), clip 0.064 m tall with five
  thicker teeth, CLIP_ROW 0.074, choker 12 mm (was 8) and palette choker near-black (34, 32, 33).
- Choker row: the model's neck base sits ~2 cm higher on the figure than drawn, so the cardigan neck band pushes
  the band up to row ~0.160 (target 0.167), as before. Accepted: it keeps the drawn skin gap above the collar.
- Camisole shade: not visible in the review renders (reads white), and the longer cardigan covers most of it. Left.
- Budget decision: 45k is not reachable without faceted hair (hair alone 54.5k at full resolution; VRoid Hair
  reduction + Smoothness faceted the crown; thinning only the long strands' length divisions would save ≤ 8k,
  because most hair triangles are cross-section, not length). New target: ≤ 70k total (VRChat PC "Good" limit;
  desktop VTuber apps and the three-vrm bench handle it). Plan: final VRoid export with Hair reduction 50 and
  no Smoothness (log: hair ~31k → total ~63k); check the crown silhouette.
- "Delete Transparent Meshes" stays off: our garments come from Blender, so VRoid would not delete skin under
  them anyway, and the full body is safer in poses. The budget allows it.
- Skirt materials: after assembly they pointed at a copied MToon node group, so MToon was off with a white base
  factor (the VRM would have shown a white PBR skirt). `stage4_finish.py` MATERIALS now covers Skirt_Shell
  (palette skirt) and Skirt_Lining (new palette "skirt lining", the skirt highlight grey); every material in the
  finished file has MToon enabled.
- Garments round 2 (delegate): `stage4_upper.py` → `v3/work/s4_upper2.blend` → `s4_base15b.blend` →
  `stage4_skirt.py` → `v3/work/s4_garments2.blend` (reviews `v3/review/s4_upper2/`, `v3/review/s4_skirt2/`).
  Hood round the neck from near one zip edge to the other (top 15.7 %, front ends 24.3 %, width ±12.4 %, bag
  bottom 27.1 %; drawn 16.5 / 24 / ±11 / 27), collar lowered (top 16.0 %), cardigan hem 33.9 % (drawn 33.9),
  buttons 1.6 cm with a painted rim and holes. Cardigan 2,028 + Puffer 4,928 tris. Rest 0 intersections; the
  A-pose armpit pairs were there before (corrective shapes later).
- Hair 27: `hang()` keeps a hung lock no further forward than at HANG_TOP (the tip curl stood ~4 cm off the
  chest), re-draped on `v3/work/s4_garments2_collision.npz` (`COLLISION=... build.sh v3/vroid/pink_hair27.vroid`),
  VRoid bones regenerated, export `pink_hair27.vrm` → `s4_hair27s.blend` → `v3/work/s4_finish27.blend`
  (85,564 tris), review `v3/review/s4_finish27/` (verifier sheets in `sheets/`). In profile the front locks now
  lie on the chest.
- Buttons read as white dots: the finish "fit" mode took the detail map's dark rim (57 % of texels) as the
  dominant colour and scaled it up to the near-white palette base, erasing the rim. New colour mode "detail"
  (texture kept, factors = palette base and shade). An MToon outline cannot draw that rim: on a flat disc the
  normals face the camera, so the hull hides behind the button.
- Verifiers, round 2 (corrected sheets):
  - Garments, biggest gaps: in side/q45 the open jacket's front edges stand 2-4 % too far forward (a straight
    wall hiding the cardigan; drawn edges fall back to -5.5 % at the chest); cardigan V too narrow (±1.9 vs ±3.1 %)
    with its point 1.2 % low and only a sliver of camisole (drawn: cami with a straight top at 21.4 %); no zip
    teeth; sleeves not balloon-shaped; collar snaps 4 % high and pale; quilting flat; pockets faint; jacket
    colour slightly cool. Match: skirt, cami band, layering, jacket width and hem band, hood bulk in profile.
  - Legs/face/accessories: legs now within 0.3 % in front and back; choker thickness and height match; back clip
    size, colour and five teeth match. Gaps: neck ~0.97 vs 0.70 PD wide (choker 45 % wider); chin 0.14 PD lower
    and jaw wider than the turnaround front (the face was fitted to H1 and approved by the owner, so left);
    clip 0.4 PD further back in profile and reads as a thin C; loafer strap, toe seam and sole band missing,
    small tab sticking up; mouth fainter; flat ear; legs straight where the drawing's shins angle out (pose).

## Step 4: hair rework for natural flow (hair28-32), jacket opened for the front locks (2026-12-10)

- Owner: hair27 "looks way worse ... unnatural, perhaps from following the image too literally"; hair26's straight
  front locks and hair14's look are good; thin and shorten the front locks a bit, or reshape the jacket to make room.
- Cause (diff against the hair14-era tool): hair26/27 used 2x the wave size (WAVE_AMPLITUDE 0.025), in-out depth
  waves (WAVE_DEPTH 0.012, flat ribbons twisted and showed edges), 4 points per 10 cm wave (corners) and --clump.
  hair27 also draped the front locks over the new hood, which shoved them sideways and up.
- `hair_strands.py`: WAVE_AMPLITUDE 0.012, WAVE_DEPTH 0 (hair14 values); WAVE_LENGTH 0.14, EXTEND_STEP 0.02,
  WAVE_GROW 0.25 (waves grow from nothing below the shoulders toward the tips), phase jitter +-0.6 rad; new
  `drape_front` for hung locks (only forward, to FRONT_CLEARANCE 1.5 cm in front of the garment front, never back up
  or sideways, never tucks under a bulge). Tried and dropped: forward-only normal push (shot locks 15 cm off the
  chest) and push with x fixed (lifted the locks up the hood).
- Recipes `v3/work/hair29_recipe` .. `hair32_recipe` (each build.sh lists its changes); no --clump; front locks
  staggered (3.87/3.67/3.48 pd below the pupils, z 1.16-1.19); four right-side outer strands now swept like their
  left mirrors (the right shoulder carried a cape of hair). Ending the locks on the hood-to-bust slope (z 1.19-1.24)
  made them look like they float; past the bust they hang straight.
- Jacket: the padded puffer front edge sat at |x| 6.8-7.8 cm, right under the front locks, 3-4 cm in front of the
  cardigan. `stage4_upper.py` front_edge now |x| 0.09 from the chest up (s4_upper3 → s4_base15c → stage4_skirt →
  `v3/work/s4_garments3.blend`, collision `s4_garments3_collision.npz`); rest 0 intersections. hair32 locks held
  to |x| <= 0.065, on the cardigan.
- Current: `pink_hair32.vroid/.vrm` → `v3/work/s4_finish32.blend` (78,776 tris at full hair; finish intersections
  0), review `v3/review/s4_finish32/` (`hair_versions.png`: hair14/26/27/32).
- Blind verifiers (model only, neutral brief): 28 > 27 > 26; 30 > 28; 31 > 30 (waves read as continuous locks);
  32 > 31. Open (noticeable): front locks still ~2-3 cm off the chest in profile, thin outer back strands bow out in
  C loops, open jacket panels hang as stiff parallel slabs. Drawing verifier (on hair28): ahoge ~1/3 of the drawn
  size, half-up reads as a cap (gathered layer thin), clip spikes vs drawn soft loops.
- `v3/vroid/cycle.py open` now checks the window title: an open that silently failed exported hair30 as hair31
  (outputs deleted, redone). pink_hair28.vroid was renamed to hair29 before its VRoid round (hair28 exists only
  as .vrm/.blend/review).

## Step 4: hair checked against how hair hangs (hair33), new hair_flow.py (2026-12-12)

- Owner: wider jacket OK, front-lock length OK. From the front the hair "bunches/expands awkwardly from the top of
  her head"; hair14's top is much thinner. The root cause, in the owner's words: modelling to please image
  verifiers instead of thinking about how hair flows. Asked for a physics model of hair flow built from outside
  sources, and tooling around it.
- Measured (strand centre lines, front half-width): hair32 stood 4.8 cm outside the head at the temples (z 1.50:
  13.6 cm vs head 8.9) and pinched 2.8 cm back in below the ears. hair14: 9.4-10.0 cm, widening only downward. The
  cause was `--puff=0.03` (3 cm sideways from crown to ears, added in hair20-26 to match the drawings' width), plus
  swept arcs lifted 1.5 cm off the hair.
- New `v3/review/hair_flow.md`: the physics with sources (Goldstein, Warren & Ball 2012: bending length ≈ 5 cm,
  long hair dominated by gravity, the clamp as a new root, volume from hair pushing on hair; Bertails et al. 2005;
  drawing guides), rules R1-R5, build rules and the round workflow.
- New `v3/tools/hair_flow.py`: checks the strands of a .vroid against R1-R5 before the VRoid round. R1 held or
  hanging, R2 front outline, R3 gravity are hard; R4 smooth bends and R5 flow together warn. `--plot` draws the
  strands front and side with the faults in red (`v3/review/hair_flow/`). It has a self-check on made-up hair.
  Head surface: `collision_surface.py --head` (new flag) → `v3/work/head_surface.npz`.
- Results: hair14 passes R1-R3 (calibration); hair26 and hair32 fail R1-R3; hair33 passes R1-R3 (R1 worst 2.2 cm,
  R2 0 cm back in, R3 0 cm), warns R4 on 1 strand and R5 on 3. Front half-width now matches hair14 from the crown
  to the ears (z 1.58-1.50: 8.2/9.2/10.0/9.9/10.1 vs 8.1/9.1/10.0/9.9/9.4 cm).
- `hair_strands.py`: SWEEP_LIFT 0.15 → 0.05 (pulled hair lies flat); clip ends (`sweep:...:up`) rise about 3 cm,
  then arc over and fall, instead of standing 9 cm up (they failed R3). Recipe `v3/work/hair33_recipe/build.sh`
  drops `--puff` and ends with the hair-flow check. Output `v3/vroid/pink_hair33.vroid` (not yet through VRoid).
- `v3/vroid/cycle.py`: every click, drag and keystroke first checks that VRoid Studio is the front app
  (`require_front`). The first hair33 open stopped when the owner's T3 Code window was in front; one earlier click
  may have landed in its sidebar. No keystrokes were sent.
- hair33 VRoid round done (bones regenerated, `pink_hair33.vrm`), assembled `v3/work/s4_finish33.blend`
  (finish intersections 0), review `v3/review/s4_finish33/` (`hair_14_32_33.png`: hair14 re-rendered on the
  current garments, hair32 and hair33, front/back/side; `sheets/` drawing sheets).
- Blind naturalness A/B (hair33 vs hair32, labels shuffled): hair33 wins, medium confidence. Front, three-quarter,
  back three-quarter and back go to hair33 because its head sits close to the skull; hair32's temples were "boxy
  bulges ... like bow wings". Side goes narrowly to hair32 because its band reads as hair pulled back. Open in hair33:
  - noticeable: the half-up reads as thin ropes on the hair, with nothing visibly gathered to the clip, and wire-like
    loops above it;
  - noticeable: the outermost back strands hook outward at the ends like bent wire;
  - noticeable: the front locks float forward over the chest in profile;
  - minor: a split down the middle of the back, gaps between locks;
  - minor: the temples are a little flat.
- Drawing verifier: the front and back outline width now matches the drawing within 0.05-0.1 PD at the crown, ears,
  cheeks and jaw; the temples are 0.15-0.25 PD narrower per side (accepted: the owner wants hair14's slim top).
  Major gaps: the half-up sweep (the drawing has diagonal strands into puffy bundles, back outline ±1.6 vs ±1.35);
  S-wave locks (owner prefers natural); the side lock in front of the ear covers the cheek in profile (drawn as a
  narrow lock). Noticeable: no tuft above the clip, the clip pokes out behind the hair in profile, the back of the
  head is 0.25-0.45 PD too deep in profile, the ahoge is small, the fringe is a curtain of wide clumps.

## Step 4: hair34-36, a real half-up (2026-12-12)

- Owner (on hair33): "agree with hair clip observation, it feels like there's not enough hair there now. please
  iterate." Keep looping without asking until nothing looks wrong.
- hair34: 14 more outer back strands gathered from the crown into the clip (`gather34_args.txt`, released at
  1.55-1.60, higher at the back). The back strands under the part are laid under (`under:`, pressed to the head
  above the clip, so they show only below it). Each side enters the clip as a fanned bundle (`clip_entry`) that
  thickens beside the clip (`BUNDLE_DEPTH`, cross-section conserved), and the tails fan wider (TAIL_SPREAD 0.07).
  The half-up reads as gathered bundles. Faults: the tails hung at one depth from the clip, a curtain 1-3 cm off
  the back hair; the shortened HairTwist read as a bow tie.
- HairTwist removed from `stage4_finish.py`: it was a cord built in Blender, not hair. The strands now enter the clip
  themselves. The review closeup "twist" became "clip profile".
- Found: every hair since hair14 stood 7-14 cm off her back below the shoulders (a cone of hair nothing holds up;
  b1a440a8 at y 0.22 at z 1.2, the jacket back at 0.12-0.14). New rule R6 in `hair_flow.py`: below the head's
  widest point a strand lies at most 3.5 cm outside the hanging envelope of head, clip and garments. hair14-34 all
  fail it.
- hair35: `--settle` pulls every long strand below the head to at most 3 cm outside its supports (smoothed, so the
  shoulders do not kink), and `rest_tails` lays the gathered tails on the hair under them. R1-R3, R5 and R6 pass
  (R6 3.3 cm); R4 warns 1.5 cm on two inner strands at the shoulder (accepted). The outer back ends no longer hook
  outward. Finish: clip lift 13.3 mm, intersections 0.
- hair35 showed dark stripes on the side of the head. A depth render proved them bare scalp: `under` pressed strands
  to radius 0.97, into the skull. New `v3/tools/scalp_check.py` renders hair pink and everything else white and
  counts the visible scalp above the hairline (limit 1 %): hair33 0.31 % PASS, hair35 2.15 % FAIL.
- hair36: `under` stops 4 mm outside the head (UNDER_CLEARANCE, per point, with the --settle head surface),
  UNDER_RADIUS 0.985, GATHER_FLOOR 1.01, and the bundle beside the clip bulges as one mass. The four `:up` ends are
  now plain tails: each was one ribbon arcing over the clip and read as a wire loop from behind (hair33-35
  close_01). R1-R3, R5, R6 pass; R4 warns as hair35.
- Kept as is, by physics: the front locks lie on the padded jacket front (drape_front, 1.5 cm clearance), so in
  profile they run diagonally from the jaw to the bust like a rope over a pulley; the side bangs lie on the cheek,
  so in profile they cover it between eye and ear (the drawing's profile shows a narrower lock there, but its front
  view frames the face the same way the model does).
- hair36 VRoid round: Cmd+S no longer saved in VRoid (title kept `*`, file unchanged); the hamburger menu > Save
  works (`/tmp/v3scratch/regen_bones.py` now clicks it). Finish: clip lift 14.3 mm, intersections 0. No wire loops.
- hair36 scalp_check still FAIL 1.70 % (sides 3.2 / 1.8 %). hair14, hair26, hair32 show 0 % on the sides; hair34-36
  2-4 %. Cause: hair34's gather lifted the six side-most gathered strands (698ec94a/79ea0aa2, 693bf257/f277452e,
  0ef4c1e1/aadd3768) off the side of the head at 1.55-1.575; in hair33 they hung over that spot. The 4 mm under
  clearance was not the cause. Measured on the VRoid mesh: ribbon half-widths vary from 4 to 40 mm (median about
  15 mm), so centre-line spacing cannot predict gaps.
- Blind naturalness A/B (A = hair33, B = hair36, shuffled): B wins, medium confidence (front tie, side tie, q45,
  bq135 and back to B: only B's half-up reads as gathered hair; A's twist "wings" and wire strands are the biggest
  faults). B's faults: noticeable, the lower hair is a flat slab with a straight back edge in profile; noticeable,
  slit gaps in the gathered section; minor, smooth helmet-like crown, a small tangle mid-back, ears show below the
  gathered section.
- Drawing verifier on hair36 (sheets): also the flat sheet with a vertical back edge (drawing widens from 2.75 PD at
  the nape to 3.74 at y 3.0). The rest are known drawing-literal gaps the owner declined or accepted: wider outline
  and hair over the shoulders, S-wave locks, rolled half-up sections, loose curls above the clip, the parted fringe,
  the narrow lock in front of the ear, the clip 0.45 PD too far back in profile.
- hair37 (recipe `v3/work/hair37_recipe`): the part is lower at the sides (the six side strands released at
  1.515-1.54), as a half-up parts near the top of the ear at the sides. `hair_strands.py`: after the settle the long
  hair waves 5 mm in and out with neighbours in step (`wave_in_depth`, DEPTH_WAVE), the settle layer is 5 mm thinner
  where those waves grow in (crests end where hair36's hair was), and the last 8 cm of each long strand stands off
  up to 2 cm (`flare_tips`: free ends carry almost no weight and follow their own curl); R6 allows the same at the
  tips. A first try smoothed the path inside the settle; it cut inside the shoulder bend and pinched the outline
  (R2 0.8 cm), so it was dropped. hair37: R1-R3, R5, R6 pass (R6 3.2 cm), R4 warns 1.3 cm on three inner strands.
- Correction to the hair37 entry: `flare_tips` and the R6 tip allowance were removed again in hair39 (below).
- hair37 result: R1-R3, R5, R6 pass; scalp_check PASS 0.38 % (sides fixed by the lower part); clip lift 14.7 mm,
  intersections 0. New fault: the tip flare and depth waves also hit the short side locks beside the face (out from
  the body is forward there), so wisps stood in front of the face and hid the eye in profile (hair_sheet: "side: no
  iris found").
- hair38: depth waves and tip flare only on strands ending below LONG_TIP (z 1.30). Scalp 0.38 %. Blind A/B vs
  hair36: hair38, low-medium (crinkled centre, spiky ends). Drawing verifier: the profile edge is still straight.
- hair39: the depth waves are 8 mm and in step across the whole back (DEPTH_PHASE_WIDTH; hair38's per-strand phases
  crossed neighbours and still left a straight edge), and no tip flare (read as spiky). R1-R3, R5, R6 pass (R6
  3.2 cm), R4 warns 1.5 cm (43e69963, fcf33039, accepted). Scalp 0.38 %, clip lift 14.7 mm. Blind A/B vs hair38:
  hair39, medium. Left: the gathered section reads as a band and the clip does not read as holding it.
- hair40 (rejected): the gathered sides squeezed into the clip (CLIP_ENTRY_RISE (-0.014, 0.010), BUNDLE_DEPTH 0.014)
  and the tails settling over 8 cm (TAIL_REST_DROP 0.08, no measurable effect: the tails leave the clip at the
  depth of the hair under them). Clip lift 18.8 mm. Blind A/B: hair39, low. Reverted.
- Clip (stage4_finish `build_clip`): the bars followed a fixed 7 cm arc lifted clear of the highest hair under them.
  The hair below the clip hangs straight while the head curves in, so the arc's lower end sat on it and the centre
  stood 15 mm off the hair: in profile the background showed between the teeth. The arc's radius (7-30 cm) and tilt
  are now fitted to the hair under the bars (least mean gap, clearance kept). hair39 re-finished (s4_finish39c):
  lift 6.0 mm (tilt -0.1, radius 0.3 m), intersections 0. Blind A/B vs hair39: 39c, medium ("teeth go into the
  gathered knot"; the old clip "hovers").
- hair41: the hung front locks lie flat on the garment front: below the chin each lock's ribbon turns to face
  forward, across the lock where it slopes (drape_front normals; hair39 kept the cheek's sideways normal). Blind A/B
  vs 39c: hair41, low-medium (locks "cohesive, weighted"; hair39's split into threads).
- hair42 (rejected): taut gathered strands (SWEEP_SAG 0.004, BUNDLE_DEPTH 0.006) to flatten the "pouch" under the
  clip. Blind A/B: hair41, low (hair42 read as a smooth dome the clip rests on). Reverted with a note.
- hair43: FRONT_CLEARANCE 0.015 -> 0.006 (flat ribbons need no room for their width). Thin locks still floated
  2-4 cm in front of the chest in profile. Tracing the exported mesh found the cause: the Side hair group's 12
  strands (the four hung locks 14efb4dd b570c646 0727ee56 dd19a8da and eight short side strands) are stored in head
  axes pitched 20 degrees, not in the head axes `hair_strands.py` assumed since pink_hair12 (a translation-only fit,
  7 mm, made while those strands were short). Their meshes were their guides rotated 20 degrees about the
  left-right axis (2.4 mm median fit per lock); every drape for those locks landed 2-4 cm off.
- `hair_strands.py`: SIDE_ROTATION and a new SIDE_ORIGIN (fit of all 12 guides to their ribbons in pink_hair43,
  4.3 mm median); `all_strands` hands Side strands out in the head frame and `apply` stores them back (round trip
  exact on all 96 strands; `write_vector` keeps components under 1e-9 absent). `hair_flow.py` gets the true shapes
  through `all_strands`: rechecked that way, hair43 FAILS R6 (5.4 cm, the four locks), so R6 would have caught the
  floating locks all along.
- hair44 = hair43's recipe built with the fixed frame. The four locks drape on the chest; the eight short side
  strands barely move (their edits are relative). R1-R3, R5, R6 pass; R4 warns as before; scalp 0.39 %; clip lift
  6.0 mm; intersections 0; floating hair in front of the jacket: 6 tip vertices per lock at most (hair43: 33).
  Blind A/B vs hair41: hair44, medium-high ("follows the jacket front"; hair41's strands "peel forward and hang in
  the air").
- VRoid loop: `v3/vroid/cycle.py regen PROJECT.vroid` regenerates the hair bones and saves, checking each screen
  (Hairstyle tab loaded, Back panel, Edit Bones, the Close dialog) before clicking and that the file's time
  changed. It replaced a blind click script after a click landed while the Hairstyle tab was loading, picked the
  bald preset and saved a bald pink_hair38.vroid (rebuilt from its recipe).
- Stopping point for the half-up: hair44. Left as is: the gathered section reads as a smooth shelf over the hanging
  hair (hair40 and hair42 tried it both ways and lost the blind review; toon shading of a smooth layer), pointed
  ribbon ends (the drawing's style), thin side strands behind the ear over the neck, a perspective-only dark gap
  below the clip in the side view, and the clip standing out from the hair (it reads as attached).

## Step 4: garments rounds 4-5, camisole, front locks, hood (hair45-46) (2026-12-12)

- Owner: hair44 "lgtm go next step". Garment drawing verifier (body sheets of s4_finish44, neutral brief), biggest
  gaps: hood not reading (flat 2 cm roll and 3 cm bag, white on white), cardigan V too narrow and low with only a
  sliver of camisole, buttons lower and closer than drawn, no visible zip teeth, pockets faint, snaps faint and
  misplaced, quilting lines faint and too close, rib stripes too dark. Owner-accepted and left: the jacket front
  edges wider apart (and so standing forward in profile), hair over the shoulders, the loafers, the choker width.
- Camisole (`stage4_finish.py straighten_camisole`): VRoid's inner top is a scooped tank top (scoop to z 1.235).
  Skin texels on the chest below CAMISOLE_ROW 0.214 (z 1.262) and within 8.5 cm of the centre are painted the
  camisole colour with a 1 mm edge: a straight top like T1 (9,557 texels).
- `stage4_upper.py` round 4 (s4_upper4 -> s4_base15d -> s4_garments4): V-neck edge from a profile measured on T1
  (point 24.3 %, 3.4 cm either side at the camisole top, 4.5 cm at 19.3 %; the grid still eats one column per row
  so the V cannot reach the armholes); buttons 8.8 mm radius, spacing now 2.0 % like the drawing; seam lines in the
  puffer texture about twice as dark and a 1.4 mm jacket outline (the drawings outline every seam); zip teeth as
  their own 5 mm strip with a tooth texture repeating every 4 mm (material Puffer_Teeth); snaps with a ringed
  texture (Puffer_Snaps), two per collar tab (T1 9.3 %/20.7 % and 6.8 %/22.4 %), at the waist and on the hem band;
  pocket welts outlined in their own texture island; softer cardigan ribs. `refs/palette.json` zipper darker
  (base 165,164,168; O1's teeth read 163). stage4_finish maps Puffer_Teeth and Puffer_Snaps ("detail" mode).
- Round 4 review: V-neck, camisole, buttons, zip teeth read like the drawing; still: hood (major), pockets read as
  zip pockets (the dark opening strip), waist snap on the pocket's end, quilting at 28.6/33.4/38.2 % (drawn
  24.6/30/36.5 %), faceted puffs.
- hair45: hair44's front-lock tips sank up to 12 mm into the cardigan. VRoid builds a hung lock's mesh up to 17 mm
  behind its guide, and the guide sat 6 mm off. FRONT_CLEARANCE 0.006 -> 0.016: no lock vertex inside the cardigan
  at the bust (was 31 of 71 at z 1.20-1.22). Recipe `v3/work/hair45_recipe`.
- Round 5 (s4_upper5 -> s4_base15e -> s4_garments5, collision s4_garments5_collision.npz): hood roll 2.4-3.6 cm
  thick and bag 4.5 cm (was 2-2.4 and 3), both rim edges outlined; quilting seams at rows 12/9/5 (25.0/29.8/36.1 %);
  pocket opening strip dropped (outlined flap only); snaps 6.5 mm, waist snap 1.3 cm from the zip. Rest
  intersections 0; pose intersections as before (sleeve/armpit).
- hair46 = hair45 draped on garments5. The thicker roll left 4 mm-radius corners where strands met its top (R4).
  `drape()` now ends with `round_bends` (outward-only smoothing: a point moves to its neighbours' midpoint only
  when that is further from the body axis, so nothing sinks back). R1-R6 all pass (R4 tightest 2.4 cm; first pass
  since the rule was added). Scalp 0.35 %, clip lift 5.9 mm, intersections 0. Back view light gaps in the hair
  1,040 px (hair45 854).
- VRoid loop: `cycle.py export` clicks Export again when the settings dialog does not appear (the first click after
  the export screen opens is sometimes lost). A failed `open` let a chained export write hair45's hair as
  pink_hair46.vrm; those outputs were deleted and rebuilt (run the steps with pipefail).
- Blind A/B hair45 vs hair46: hair45, high ("white holes across the upper back and shoulders" in hair46; its hood
  shows only as "two hard bumps at the tops of the shoulders"). Garment verifier on hair46: hood a boxy hump with
  square corners standing 1.2-2.5 % above the drawn soft roll (partly the raised A-pose shoulders); blurred grey
  crease smudges on the collar and upper chest; pocket outlines open from q45 and side; buttons faint; an extra
  waist snap on her left (T1 and O1 have one, on her right). Quilting heights now match (25.3/30.2/36.6 %).
- Round 6 (s4_upper6 -> s4_base15f -> s4_garments6): the hood rim is a smooth bell over 6 rows (`rim_fractions`,
  rim 5.2 cm wide; the half-circle over 4 rows rose from the lining like a wall), thick where it shows (3.4 cm at
  the shoulders, 2.4-3.2 at the front) and back to 2.6 cm roll and 3 cm bag at the centre back under the hair;
  crisp seam and hood lines (no wide soft shadow); thicker closed pocket outlines and a flatter flap; one waist snap
  (her right); darker button rims and holes.
- hair47 = hair46's recipe on garments6. R1-R6 pass (R4 2.9 cm). Scalp 0.35 %, clip 5.9 mm, intersections 0,
  78,024 tris at full hair. The holes at the top of the back are gone; the light-gap count rises (1,258 px) from
  jacket showing between separate locks lower down.
- Blind A/B hair45 vs hair47: hair45, medium-high (hair47: stiff hood lumps standing up at the shoulders and
  poking through the hair edges; the 4-row puffs left the chest a flat panel with two lines). Garment verifier on
  hair47: hood two pointed bumps ~2 % above the drawn soft roll; neckline sides vertical above the V (drawn: nearly
  straight V, +-3.2 % at 20 %, +-4.0 % at 18 %, point 23.3 %); camisole flat where the drawing scoops (20.7 % at the
  sides, 21.6 % at the centre); pocket two loose strokes ~0.8 % low; hem band a fine knit rib ~0.8 % high (drawn:
  gathered elastic); no visible zip pull; cardigan has a separate ribbed hem band the drawing lacks; buttons ~14 %
  small.
- Round 7 (s4_upper7 -> s4_base15g -> s4_garments7): hood roll even and lower (2.0-2.5 cm, rim 4.6 cm wide, rim
  1 cm closer to the neck over the shoulders, round 4's bag); 3-row puffs with seams on rows 12/9/6/3 (24.6 and
  30 % lines kept); cardigan V edge from the flat drawing (offset for the placket and neck band) and no separate hem
  band; camisole a shallow parabola scoop (`CAMISOLE_SIDE_ROW` 0.207 at 4.5 cm out, 0.216 at the centre); buttons
  1.0 cm radius with darker rims; jacket hem 1 cm lower with soft gathered folds on the band and cuffs; pocket flap
  16 mm wide, 9 mm higher, 13 path points (5 let the strip sink under the puffs), crisp outline; zip pull an outlined
  13 mm tab on her left (the 6 mm grey strip on her right vanished on the teeth); waist snap 0.9 cm in, pocket top
  end 6 mm out (the snap sat on the pocket corner). Skirt-stage pose intersections unchanged from round 6.
- hair48 = hair47's recipe on garments7. R1-R6 pass (R6 3.3 cm). Scalp 0.35 %, clip 5.8 mm, intersections 0.
- Blind A/B hair45 vs hair48: **hair48, medium** (first build to beat hair45: its hair hangs under its own weight,
  hair45's mid-back is crimped and cross-hatched). hair48 flaws: hem band and cuffs striped like a barcode, the
  jacket flares at the 1 cm lower hem, the pocket's lower end wraps round the side and reads as a hanging loop,
  a notch where hair crosses the hood rim (side). Garment verifier on hair48: hood still lapel-like panels with
  corners ~1.5 % above the drawn roll (accepted: thicker rolls lost two blind reviews); quilting has an extra seam at
  39 % that cuts the drawn tall bottom puff; band and cuffs not narrower than the body; collar snaps read as dark
  holes; pocket outline faint. Its "U-shaped neckline" is the front locks' inner edges: the V edge is where
  drawn (5.3-5.8 cm out at z 1.28-1.29) but under the locks, which stay clear of the jacket's front edge by design.
- Round 8 (s4_upper8 -> s4_base15h -> s4_garments8): the drawing's quilting rows again (seams 12/9/5/1, tall bottom
  puff) with puffs 1.2 cm and darker seams; hem band clearance 2.7/2.9 cm under the 3.4 cm bottom puff and cuffs
  1.1 cm under a 2.0 cm sleeve end (gathered tubes the body puffs over); band and cuff texture `gathered()` (two
  fine rib sets of unrelated counts, low contrast); snaps light with a thin rim, collar-tab snaps 7.2 mm and lifted;
  pocket flap 18 mm, raised 2.8 mm, darker outline, lower end 8 mm further in. Skirt-stage pose intersections same
  or fewer (idle 168, was 180).
- hair49 = hair48's recipe on garments8. R1-R6 pass. Scalp 0.35 %, clip 5.8 mm, intersections 0.
- Blind A/B hair48 vs hair49: **hair49, medium-low** (gathered hem band the body hangs over, tapered cuffs, raised
  pockets; its tall bottom puff read as a flat slab). Round 9 (s4_upper9 -> s4_base15i -> s4_garments9): a torso
  puff bulges in proportion to its rows (`puff_rows`, against 3), so the 4-row bottom puff bulges 1.6 cm. hair50 =
  the recipe on garments9: R1-R6 pass, scalp 0.35 %, intersections 0.

## Step 4: final reduced build and gate (2026-12-13)

- Export: hair50 with VRoid Hair reduction (slider landed on 52), no Smoothness: `v3/vroid/pink_hair50_r50.vrm`
  (`cycle.py export NAME 50` drags the slider, screenshots `cycle_reduction`, then drags it back to 0). Same
  13 materials, 24 spring chains, 115 joints as the full export.
- Build: import -> `s4_hair50_r50s.blend` (garments9) -> `v3/work/s4_finish50_r50.blend`, review
  `v3/review/s4_finish50_r50`. The reduced hair's crown measures 2.9 mm lower (skull top 1.603 vs 1.6059), which
  moved the clip and choker rows; `stage4_finish.py --top=1.6059` keeps the full-resolution frame. The choker search
  now tries up to 11 steps up (the round-7 V-neck's back neckline is where the choker starts).
- Triangles 62,026 (Body 11,558, Face 8,280, Hair 32,450, Puffer 5,184, Cardigan 2,002, Skirt 1,440, clip 888,
  choker 224): under the 70k target. Scalp 0.33 %. Clip lift 10.2 mm at its centre line (5.8 at full hair): the
  reduced strands leave a groove there; the teeth meet the hair and the side view matches the full build.
- Common-sense check: floor 0 mm; rest-pose intersections 0 (garments, clip, choker); every material has a palette
  colour; trims seated 0.8-1.3 mm on their parent (buttons on the placket); asymmetries only where designed (one
  zip pull, one waist snap, the placket overlap); shells smooth (puffer 0.21/0.29, cardigan 0.11/0.21, skirt outer
  0.09/0.15), whole objects over the p99 line only from hard trims and pleat creases (puffer 0.54, skirt p90 0.35,
  clip 0.51/0.65). Open for step 5: range-of-motion intersections at the armpit and inner elbow (arms down 60,
  arms forward, elbows 90) and skirt-puffer at idle/sit, and spring-settled front locks passing under the jacket's
  front edge (no jacket colliders yet; HANDOFF step 5.3).
- Turnaround IoU unchanged from hair44-50 (front 0.716, q45 0.743, side 0.838, bq135 0.824, back 0.717).
- Unanchored review (`/tmp` scratch: 10 seeded random setups of angle, pose, expression and light, springs 90,
  next to avatar_sample_e). Findings and where they belong:
  - Step 5 (springs, colliders, weights): hair through the jacket after the spring settle (front locks swing under
    the jacket's front edge, back hair into the back with arms up; the colliders are still the body's), the skirt
    ignoring the thighs when sitting, the cardigan through the jacket shoulders with arms up, a nape strand and the
    bang tips into the skin after the settle, a thigh notch at the hip when sitting.
  - Step 4, fixed: a torn ear top (spike and dark notch, 5 of 10 renders). Not the offsets (capping and averaging
    them over the ear's edges, `EAR_OFFSET_SMOOTHING`, changed nothing visible): the ear always sat with its top
    inside the hair, and the full 6-7 mm drop brought its tip out through a strand's edge. The top now moves 40 %
    of the drop, the lobe all of it (`EAR_TOP_HOLD` 0.6): ear top -0.198 D (drawings -0.224 to -0.076), bottom
    0.477 D; clean in the same render.
  - Step 4, tried and reverted: doubling the sleeve rings (`refine_sleeve_rings`, +1.2k tris) did not change the
    "bottle" outline, which comes from the gathered cuff and shallow puffs, not the ring count.
  - Step 4, minor, for the owner to accept: VRoid strand tips that show as small dark slivers on the half-up
    (also at full resolution), the clip standing ~1 cm off the reduced hair's centre groove (teeth touch), the
    sleeves' smooth-tube outline.
- Final: `v3/work/s4_finish50_r50.blend` (review `v3/review/s4_finish50_r50`), 62,026 tris, floor 0 mm, rest
  intersections 0, scalp 0.33 %, IoU front 0.716 / q45 0.743 / side 0.838 / bq135 0.824 / back 0.717.
- **Step 4 gate: PASS** (owner, 2026-12-13, after the approval images in `v3/review/s4_finish50_r50/approval/`).
  The owner accepted the three minor items (strand-tip slivers on the half-up, the clip ~1 cm off the reduced
  hair's centre groove, the sleeves' smooth-tube outline) and asked that the hair physics collision be fixed in
  step 5: spring-settled hair must not pass through the jacket or into the skin (front locks under the jacket's
  front edge, back hair into the back with arms up, nape and bang tips into the skin).

## Step 5: rig and tracking (started 2026-12-13)

- Must fix (owner): hair spring collisions against the jacket, hood and body (HANDOFF 5.3: colliders from the real
  garment surfaces, each joint's hit radius at most its gap at rest). Check with `render.py --springs=N` on the
  gate setups (`/tmp/v3scratch/gate4/configs.txt` style: seeded random angle, pose, expression, light).

### 5.3 Hair springs (s5_springs1 to s5_springs12)

- `v3/tools/stage5_weights.py`: the jacket's 1,033 vertices weighted to the neck move to the upper chest, so a head
  turn no longer twists the jacket.
- `v3/tools/stage5_springs.py` builds the hair physics (see its docstring):
  - seats the hair off the jacket (6 mm), face and neck at rest;
  - splits hair bones below the root into pieces of at most 4.5 cm, +140 joints;
  - adds 496 sphere colliders built from the jacket, cardigan, neck and face surfaces, in 102 regional groups, each
    hair chain using only the groups within 5 cm of where its joints go (73,218 joint x collider checks per frame);
  - clamps every joint's hit radius to its gap at rest (smallest 5 mm).
- `v3/tools/render.py`:
  - `--hits` and `--mark` count and paint hair crossing other meshes;
  - the test pose is eased in over 0.5 s;
  - `lookright` pose added.
- **Render bug found:** every `--springs` render before this (including the Step 4 approval images) ran a few extra
  spring steps while rendering, on a stale state. That crumpled hair into knots and flung strands out. `render.py` now
  stops the springs before rendering and clears the saved spring state first.
- Findings that set the physics:
  - Split pieces with the bone's stiffness divided by the piece count folded up to 102 degrees in a head turn. Pieces
    in series need n x stiffness and drag 0.6 to swing like the whole bone (tips rose 30 cm otherwise, 18 cm unsplit).
  - Splitting the root bone put joints at the nape between the neck and hood colliders, which pinned them; root bones
    stay whole.
  - With zero gravity a spring keeps the modelled shape relative to the head, so in a 45 degree turn the back hair
    swung over the shoulder and was pushed 30 cm sideways. Gravity 0.6 on hair below the shoulders keeps it on the
    back; at rest the tips settle about 2 cm lower.
  - Colliders are placed from the hair settled by the springs in 6 poses (T-pose, arms down with head level, turned
    either way, nodding, looking up), not the rigid hair.
- Result (s5_springs12, `--hits` after 90 steps; Step 4 build in brackets):
  - lock tips through the jacket in gate setups 0, 4, 5, 8: gone;
  - head turn 45 degrees + 10 degree tilt: back hair hangs on the back, no flare; small jacket specks show through her
    back hair from behind (Step 4: large patches). Cause: VRM springs swing bones but never untwist them, so a strand
    lying flat on the back turns on edge with the head and one edge dips up to 17 mm into the puffs; and the long root
    bones at the nape sweep through the hood collar.
  - rest Puffer 116 crossing triangles, 7 deeper than 3 mm, max 4.1 mm; lookleft Puffer 1693 / 283 / 16.7 mm
    (Step 4 lookleft 1664 at springs 0; with its springs the locks went 4-5 cm into the cardigan).
- Tried and dropped: spheres 3 mm under the surface instead of 6 (806 colliders, -20 % crossings); 3 cm pieces (more
  crossings); gravity on all hair joints or with VRoid stiffness (more crossings).

### 5.3 Skirt springs (s5_skirt1 to s5_skirt9) and the collider-group fix

- **Before:** the skirt was skinned to the hips and thighs only. Sitting left it standing upright round the hips and
  the thighs passed straight through it (fail).
- `v3/tools/stage5_skirt.py` (see its docstring) builds the skirt physics on top of the hair build:
  - 12 spring chains of 2 bones from the hip line to the hem (chain 0 at the centre front);
  - where the skirt hangs within 2 cm of a thigh (40 to 115 degrees round its side, below the hip joint) that thigh
    carries the cloth with the chains;
  - 55 sphere colliders on the hips and thighs, from the skin the skirt reaches in 6 leg poses, plus 10 "bridge"
    spheres hung on the thighs that fill the groove between them;
  - stiffness 0.3, gravity 0.15, drag 0.6. Every skirt chain uses every skirt collider group (2,340 checks per frame).
  - the lining's rows above the hip line are removed (hidden there; see the fold band below).
- **Collider-group bug (also in the hair tool):** each chain was given the collider groups that come within 5 cm of
  its joints, but the joints were measured in the test poses and the spheres at rest. Spheres on bones that move (a
  thigh 10 to 20 cm when sitting, a sleeve when the arms come down) were never given to the chains. Now each joint is
  carried into the sphere's bone frame before measuring. Hair rebuilt as s5_springs13: same 496 spheres, 75,897
  checks per frame (was 73,218), crossing counts unchanged in all 9 test poses.
- Findings that set the skirt physics:
  - Front chains rooted at 0.95 m started inside the thighs when she sat and escaped between the legs; they now root
    at 0.99 m at the front.
  - Chains slid off the round thigh tops into the groove between the thighs and crossed into an X. The bridge spheres
    stop that; at first they were as deep as the nearest skin (the inner thigh) and left a 2 cm groove, so they are
    now as deep as the thigh's front.
  - Even with the bridge, the side chains slid off the outside of the thigh and the thigh came up through the skirt
    between them and the front chains lying on the lap. The thigh now carries the cloth that hugs it.
  - At stiffness 1.0 the pull back to hanging straight slid chains off the thigh tops. At 0.1 a fast hip twist (25
    degrees each way at 1 Hz) swung the hem 9 cm behind the hips; at 0.3 it is 8 cm and still within 0.5 s.
  - Sitting showed a jagged grey band across the skirt: the lining's rows are twice as far apart as the shell's, and
    where the skirt folds at the chain roots a lining row cut across the fold and through the shell.
- Result (s5_skirt9): sitting, the skirt lies across the lap and over the thigh tops; standing it renders as before
  (101 px differ in a three-quarter render). Gate setups 0 to 9 clean.
- `render.py` gained the leg poses stride, highknee, squat, kneel and crosslegs (for 5.4).

### 5.1 Humanoid and 5.4 range of motion (s5_skirt9)

- 5.1: 54 of 55 VRM 1.0 humanoid bones mapped; only the optional jaw is missing, and the face opens its mouth with
  shape keys, not a jaw bone. Rest pose is a T-pose (arms along +X). The hood has no drawstrings, so no spring for them.
- 5.4: `render.py --pose=` covers every HANDOFF pose: armsup, forward, armsback, crossed, elbows, wave, wrists,
  wristtwist, fist, spread; bendforward, bendback, bendside, twist, lookleft, lookright; sit, stride, highknee, squat,
  kneel, crosslegs. `bash v3/tools/rom_sheet.sh BLEND OUTDIR` renders all of them front and back three-quarter with
  springs settled (90 steps) and tiles them. Sheets: `v3/review/s5_rom2/rom_sheet_1..3.png`.
- Changes made while reviewing:
  - fist: the thumb pointed down past the fingers; it now folds across them (bend axis and 30/30/40 degrees);
  - bendback was 30 degrees (15 + 15): the wide front locks lay flat across the jacket as a stripe. 20 degrees is a
    lean back in a chair; the locks hang into the cardigan.
- Accepted: crossed arms push the puffy sleeves into the jacket front (garment on garment; skinning cannot keep two
  puffy layers apart); squat shows the underwear between the thighs from the front (as cloth would).

### 5.2 Expressions (`v3/tools/stage5_expressions.py`, s5_expr1 to s5_expr4)

- Ported from v1 (parts/face.py, parts/rig.py) onto the VRoid face: blush overlay, manga marks (Mark_EyeX, Mark_Tears,
  Mark_Sweat, Mark_MouthCat, Mark_MouthWavy), the 52 ARKit keys, and 65 VRM 1.0 custom expressions (52 ARKit + Pout,
  Smug, Panic, Fangs, Blush, EyesX, Tears, Sweat, CatMouth, WavyMouth, Flustered, Crying, Embarrassed). VRoid's presets
  keep their keys and get v1's rules: happy blocks blink; the five emotions fade lip sync.
- `render.py --expression=NAME[:WEIGHT]` plays an expression at a weight, as an app would (binary ones snap at 0.5).
- Changes after the first face renders (s5_expr1):
  - `><` eyes: v1 hid the closed lash line under a skin-coloured patch. Here the lash line still showed above the
    marks and the patch stuck out over the hair at the eye corners. The Mark_EyeX key now folds the eyelash and
    eyeline into the head instead, so only skin is left under the marks: no patch to colour-match.
  - The marks sat under the blush overlay, which tinted the `><` strokes red. All marks now sit above it.
  - Tears read as a loop on a string: the drop's outline crossed the stream. The stream now widens into the drop,
    both outlines sit under both fills, and the fill is light blue instead of near-white.
  - Blush is binary: its overlay rises through the skin, so at half weight it z-fights with it.
- Weight sweep: 68 expressions (13 presets, 52 ARKit, Pout, Panic, Fangs) at 25/50/75/100 % in the face view. No
  breaks except mouthClose alone, which draws a ring at the lips; ARKit only sends it with jawOpen, and
  jawOpen + mouthClose at 50 % and 100 % gives closed lips with the jaw down, as it should.

### 5.5 Tracking tests (first pass, on s5_expr4)

- Export: `v3/tools/export.py` (copy of parts/export.py, v3 paths). VRM 1.0 re-import PASS: 8 meshes, 52 springs,
  561 colliders, 65 custom expressions. VRM 0.x FAIL as expected (no 0.x clips or springs yet; Step 6 converts them).
- Bench: `v3/demo/` (copy of demo/, serves v3/out). Driven headless with Chrome for Testing and playwright-core
  (scratch scripts, not in the repo):
  - sliders: three-vrm loads 83 expressions and 322 spring joints; every extra, mark, the blush and the presets
    render as in Blender (no z-fighting, marks above the blush, tears and sweat drop in front of the skin);
  - face tracking from a recorded clip, fed as Chrome's fake webcam: 30 s of a sign-language interpreter (public
    domain, White House video on Wikimedia Commons, cropped to the face). Head turns and tilts, squints, brows,
    pucker and open mouth follow the clip; no broken marks or clipping in 10 sampled frames.
- XR Animator (browser, local file dropped onto the page, nothing uploaded): the VRM replaces the demo model; Streamer
  mode with a 38 s jumping-jacks clip (CC BY 3.0, Wikimedia Commons) as the webcam drives the full body. Arms
  overhead and out to the sides, sleeves keep their shape, the skirt flares on the jumps, the hair swings. Face
  calibration needs a bigger face than this clip has; skipped with X.

### 5.3 Hair physics fixed in motion (s5_springs13 to s5_springs20, s5_expr5 to s5_expr11)

The owner's Step 4 sign-off asked for the hair physics collisions to be fixed here. Problems found in the range-of-motion
renders, and what fixed each (all in `v3/tools/stage5_springs.py`):
- Back hair held its modelled shape relative to the head: looking down swung it out behind her as one stiff block,
  leaning back or looking up tipped a nape strand (chain 11) forward over the shoulder. Gravity now starts at the base
  of the skull (HANG_BONE = J_Bip_C_Head) instead of the shoulders, and hanging joints keep a quarter of their
  stiffness (HANG_STIFFNESS = 0.25), so gravity wins and the hair hangs from the nape.
- With gravity winning, the settled hair no longer matched the modelled mesh: its ends sank into the jacket's lower
  puffs. bake_settled_rest makes the shape the springs settle to at rest the new rest shape (bones and mesh, largest
  move 6.2 cm), and the seating step then runs on that shape. Idle crossings with the jacket: 133 -> 30, none deep.
- Softened front locks slid off the curve of the bust (it peaks right under them) and hung outside the jacket's front
  edge with twisted tips. Gravity along the lock, pressing into the chest, and stiffness/gravity ramps were tried; each
  either kept the slide or made the locks fly up. Front locks (FRONT_MARGIN: tip 4 cm in front of the neck) now hang
  only below the shoulders and keep their stiffness, as before. Cost: looking up 20 degrees still lifts them 2-3 cm.
- VRoid's automatic bone groups gave one chain (15) the strands of a 15 cm wide part of the back hair, up to 8.6 cm
  from its bones; in a head turn it swung them as one board into the jacket, half of all deep crossings in every head
  pose. divide_wide_chains gives strands centred more than 2.5 cm from their chain chains of their own: 10 new
  chains (chain 15 -> 3, plus chain 18 and fringe chains 31-35). Look left / right deep crossings 248 / 240 -> 164 / 154.
- Torso twists added to the footprint poses and footprints settle 4 s instead of 1.5 s: no change in crossings
  (kept, they cost only build time).

Left as is, judged in close-ups without the red marks:
- Head turns and looking up still cross the hood roll at the nape (hair roots squeezed between head and hood, which
  cannot move aside) and some underlayer strand edges. They sit under the outer hair and do not show.
- Bending forward 45 degrees crosses the hood heavily (3000 triangles); bending that far is rare when streaming.
- Chain 11 (crown to the left shoulder) swings out sideways for about 2 s after a nod or turn, then hangs straight.
- The rest shape is the physics-settled one: from behind the back hair hangs a little straighter and narrower at the
  ends than the approved Step 4 renders, which held the modelled flare. Front and side match.
- Scalp coverage on the baked rest: 0.08 % (limit 1 %).

- XR Animator with the jumping-jacks clip (s5_expr11): a strand from the crown (chain 11) whipped up over her head on
  the jumps. A simulated 12 cm bounce in Blender showed the same (rise 17 cm; the s5_expr4 build was worse, 33 cm): its
  9 cm root bone across the scalp had VRoid's stiffness 0.17 and pivoted. The joints of hanging hair that lie on the
  head now get at least SCALP_STIFFNESS = 1.0 (6 joints). s5_expr12: chain 11 no longer rises, XR Animator shows no
  flips, twist deep crossings 28 -> 3, nothing else changed.

Final build of this round: `v3/work/s5_expr12.blend`, VRM 1.0 re-import PASS (62 springs, 579 colliders).
Range of motion sheet: `v3/review/s5_rom4/rom_sheet_1..3.png` (now with lookup and lookdown).

### 5.3-5.4 Review fixes (s5_springs22, s5_skirt19, s5_expr15)
Unanchored review of s5_expr12 (ROM sheet s5_rom4, expression sweeps, bench, XR Animator), each claim checked:
- **mouthFrownLeft/Right opened the lips into an orange wedge: fixed.** They used VRoid's Fcl_MTH_Sorrow, which is a
  small open mouth. Now a procedural corner-down move (3 mm) of both lips at that corner (`mouth_corner_L/R`), so the
  mouth stays shut. Renders: closed line, corner turned down, both sides together read as a frown.
- **Hair across the face in mocap: fixed.** Jump test (hips bounced 12 cm at 1.5 Hz): front locks rose 15 cm.
  Not drag (0.15 to 0.6 all gave 12-14 cm) and not colliders; the locks' upper joints had no gravity, and VRM gravity
  and stiffness are a push per step, far weaker against inertia than real gravity. `RESPONSE` 2 / `FRONT_RESPONSE` 3
  scale both stiffness and gravity: their balance (the resting shape) is unchanged, the hair keeps up with the body.
  Front-lock rise 15 cm -> 2.5 cm. Rest bake 0.061 m (was 0.062), ROM crossing counts within noise, bend back much
  better (Puffer max 25.7 -> 3.9 mm). XR Animator: locks no longer curl over the face (s5_approval/2_mocap_hair.png).
- **Skirt "fins" by the hands in XR Animator: not hands.** Bone dump from inside XR Animator: in the fin frames every
  chain, back ones too, swings out 15-40 degrees at once (the skirt lifting at a jump landing); calm frames ~10. Blender
  jumps, low frame rates and static leg poses do not reproduce it. Kept: a skirt flares in jumping jacks; the fold at
  the chain roots is the 12 x 2-bone resolution. Skirt chains now also collide with VRoid's hand and forearm colliders
  (`ARM_GROUPS`), which they lacked (HANDOFF 5.3 asks for arm colliders).
- **Test poses fixed in render.py:** crossed arms (her left hand stuck out past the right arm) now fold each hand to
  the other arm; the fist thumb (hung below the fist like a thumbs-down; its bend axis was not mirrored for the right
  hand) now tucks across the fingers.
- **Kept as is:** eye white past the lashes at the inner corners in surprised / eyeWide (VRoid's own surprised eye);
  brows "through the bangs" (they are on the skin, seen in gaps); tongueOut is a toon lobe; jawForward and noseSneer
  show no change from the front (forward / tiny moves on a toon face); bend forward 60 degrees still tears the back
  hair over the jacket (wide strands roll against the back, which a spring chain cannot correct; splitting chains at
  1.5 cm and a bend footprint pose changed nothing; 30 degrees is clean); thigh twist inward 30 degrees folds the skirt
  side panels behind the front panel; crossed legs and high knee show the stiff 12-chain skirt; sitting at seat height
  shows the body's underwear texture between the thighs (a miniskirt does).
- Final build of this round: `v3/work/s5_expr15.blend`, VRM 1.0 re-import PASS, `v3/out/pink_vtuber.vrm`.
  Range of motion sheet: `v3/review/s5_rom5/rom_sheet_1..3.png`.

### 5.3 Owner's XR Animator notes: hair clipping fix, blink, mouth, hand gestures (s5_springs24 to s5_springs35)
Owner approved Step 5 with notes (`v3/RETROSPECTIVE.md` has them in full, with the causes and the workflow advice).
Test: a recorded XR Animator session (`face2_60.json`, 2,693 frames, 45 s, head, arms and hands) replayed in Blender
with the springs stepped at 1/60 s, hair inside each garment counted every 15 frames (front = ahead of the neck).
- **Collider shell** (`SHELL`, springs24 6 mm, springs27 12/8 mm): clothes spheres grow outward so the hair rests
  outside the cloth, not up to 6 mm in it. Shoulder patches in a 3 s segment: jacket front 1,205 -> 603.
- **Front locks pushed forward:** traced to the rest bake in the T-pose and an 8 cm skin sphere 3 cm in front of the
  throat. Bake and seat now run with the arms down (`ARMS_DOWN`); skin spheres shrink off resting joints again.
- **Lock 04 under the cardigan's V edge at rest** (the owner's arrow): the seat skipped the Cardigan. Now seated along
  the skin's outward normal (`UNDER`): 3 rest vertices (19.7 mm) -> 0; replay chain 04 in the cardigan 933 -> 390.
- **Nape strands trapped between neck and hood** (springs31): the full replay was worse than the approved build after
  frame ~900 (a big head tilt), though the 3 s segment was better. Saved state at frame 1605: chains 15a/15b wrapped
  round the neck, joints 6-13 mm inside the neck collider, their 11 cm root bones swung 65 degrees forward. Root
  joints of hanging chains now keep `SCALP_STIFFNESS` (springs33). Frames 700-1700: jacket front 2,867 -> 393,
  cardigan 4,512 -> 952, jacket back 11,522 -> 662. Tried and dropped: root stiffness 0.5 (springs35: similar look,
  more crossings), jacket shell 6 mm (springs34: more crossings), fanning wide chains into more chains (springs26:
  tore the sheets, 516k checks per frame), seating against the cardigan's faces (diverged).
- **Hands:** arm and hand groups are checked first and face groups last for every hair spring (`hands_first`).
- **Full replay, s5_expr15 (approved) -> s5_springs33:** jacket front frames >3 mm 141 -> 60 of 180, deepest 62.7 ->
  38.2 mm, front sum 3,243 -> 1,225, back 17,715 -> 1,793; cardigan frames 180 -> 110, deepest 69.7 -> 33.1 mm,
  front 8,850 -> 2,126; skin front 3,920 -> 957. 150k collider checks per frame.
- **Left:** a hand pressing a front lock onto the chest (its edge dips under the V or lapel by a few mm), the jacket
  shoulder rising above its spheres when an arm is raised to the face (spheres follow one bone), wide front locks at
  garment edges (ribbon edges are not checked in VRM).
- **Blink** (`meet_in_middle`): the lids meet about 60 % down (lower lid lifted 40 % of the eye height, arch kept),
  brow dips 12 %; one-eye keys move only their own eye (VRoid's _L/_R keys nudge the other eye; a side counts only if
  it travels over 5 mm). **mouthLeft/Right:** 6 mm slide, far corner in 3 mm, near corner up 2.5 mm.
- **Hand gestures:** 29 `.vrma` poses (16 one-hand, 13 two-hand), `v3/review/hand_poses.md`.

### 5.3 Final hair build after the owner's notes (s5_springs36 to s5_springs39, s5_skirt24, s5_expr21)
The range-of-motion sheet for springs33 (`v3/review/s5_rom6/`) showed two regressions against the approved build: front
lock 03/36 standing 3-4 cm off her chest in profile, and side strand 14 sticking out sideways in head turns.
- **Root stiffness after the bake** (`hold_roots`, springs36): stiffening roots before the rest-shape bake kept them at
  their T-pose direction. Same trap fix, frames 700-1700 jacket front 393 -> 359.
- **Forward lock:** a bake trace showed joint Hair2_03 resting 9 mm inside a cardigan sphere; pushing it out levered
  the stiff lock forward. `grow_shell` (springs37) stops shells growing into resting joints; cardigan spheres now also
  shrink off resting joints (`SHRINK_SURFACES`, springs38). Profile back to the approved shape
  (`v3/review/s5_retro/hair_profile.png`).
- **Flung strand:** chain 14's upper joint perched on the 12 mm jacket shell over the hood; stiffness held the rest
  of the strand out in the air. Jacket shell 0 mm (springs39a): natural, but 1,544 jacket crossings in lookleft;
  T-pose bake (39b): still flung; 9 mm (39d): still flung; **6 mm (39c, adopted as springs39): no fling**
  (`v3/review/s5_retro/hair_shell_head_turn.png`).
- **Full replay, s5_expr15 (approved) -> s5_springs39:** jacket front frames >3 mm 141 -> 66 of 180, deepest 62.7 ->
  44.9 mm, front sum 3,243 -> 1,202, back 17,715 -> 3,153; cardigan frames 180 -> 140, deepest 69.7 -> 32.4 mm, front
  8,850 -> 3,074; skin front 3,920 -> 1,215. (springs33 scored lower on cardigan and jacket back but had both
  regressions above.)
- **Left:** back hair resting on the hood ridge over her right shoulder after some moves (replay frame 2655, 742
  crossing vertices, max 14.6 mm; a thicker shell fixes it but flings strand 14).
- **Build:** s5_springs39 -> s5_skirt24 -> s5_expr21 (wink fix: a one-eye key counts a side only if it moves over half
  as far as the closing eye) -> `s5_test21.vrm`, CHECK 1.0 PASS (0.x check fails as expected until Step 6).
- **Checks on s5_expr21:** range-of-motion sheets `v3/review/s5_rom7/` (no flung strand in either head turn, profile
  as approved), XR Animator close-ups on the same webcam clip (`v3/review/s5_retro/hair_xr_animator.png`).
  `v3/out/pink_vtuber.vrm` is now `s5_test21.vrm`. Deleted this round's interim builds (springs24-32, 34-37,
  skirt20-23, expr16-20, test16-20); kept springs33 and springs38 as comparison points.
- **Owner approved** the hair fix, the expressiveness work and the retrospective (2026-12-13). Next: Step 6.

## Step 6: Export and deliver

### 6.1 VRM 0.x data, checks, unanchored review

- **`v3/tools/stage6_vrm0.py`** (new): fills the VRM 0.x data from the 1.0 data (83 blend-shape clips, 62 bone groups,
  143 collider groups, 613 colliders, look-at) and sets the metadata for both specs (title "Pink Claw-Clip Girl",
  author "Owner", personal non-commercial use by the author only, no redistribution, no modification). Export check on
  s5_expr21 -> s6_vrm0: CHECK 1.0 PASS, CHECK 0.0 PASS. XR Animator close-ups of the 0.x file: clean (it faces -Z in
  glTF like v1's 0.x file; players turn 0.x files).
- **Checks on s6_vrm0:** floor 0.0 mm; rest overlaps 0 for every garment, trim and hair pair; scalp 0.08 %;
  eight-light face test PASS; blink 25/50/75 % PASS. Fully closed: `blink_check` counts about 250 px per eye in its
  opaque mask, mostly iris that never renders; the real leak is a white fleck of about 10 px under each lash tail at
  the outer corner (pad, rigid weights, pushing the white back and scaling the lift did not remove it). Documented.
- **Unanchored review** (12 seeded setups, seed 20261214, against the avatar_sample_e benchmark,
  `/tmp/v3scratch/s8/review/`). Findings, each checked:
  1. A strand loop at her right shoulder blade from behind (setups 4 and the idle back views): **fixed**, see 6.2.
  2. Choker over the jaw looking down (setup 2): not clipping, 0 Body x Choker overlaps in the look-down pose; the
     choker shows below the jaw line at the side of the neck, as a real one does. Documented.
  3. Hair over the clip looking down (setups 3, 7): the same in the approved Step 4 model, with and without physics.
     Documented with the Step 4 accepted items.
  4. "Skin through the top" (setups 5, 8): the camisole is painted on the body texture and takes the skin's shade
     tone in shadow. Not clipping. Documented.
  5. Collar under the chin, a stroke on the jacket shoulder, faceted reduced-hair edges in close-ups: small, left.

### 6.2 Strand 14 loop (s5_springs40, s5_skirt25, s5_expr22, s6_vrm0)

- **Cause:** the strand behind her right ear (chain 14) hung plumb 2 cm outside the hair beside it, 1.3 cm further
  back since the 6 mm jacket shell, and its leaf-shaped ribbon reached 4.5 cm out past its bones (the springs move only
  the bones). From behind it bowed out and came back in like a wire loop. The approved Step 5 build had a smaller one.
- **Fix in `stage5_springs.py` (TUCK):** after the roots are held, the strand's root turns 14 degrees in, only that
  strand settles again (settling every strand again with held roots sank the front locks' tips 19 mm into the
  cardigan: rejected), and its ribbon is pulled in to half its sideways spread from the bones (`narrow_ribbon`), before
  the seating step. Tried 22 and 30 degrees: no further change (the jacket colliders set where it hangs). Without the
  narrowing the loop stayed in the crossed-arms view.
- **Checks:** every other strand's rest shape identical to s5_springs39 (0.0 mm); rest overlaps 0; idle hits
  Puffer 28 pairs, 0 deeper than 3 mm; Cardigan 74 / 4 / 9.1 mm (same as before); crossed arms the same as before;
  head turn left: deepest 23.5 mm (was 17.3) at the known hood-ridge spot over her right shoulder.
- **Replay** (180 sampled frames): jacket front frames >3 mm 67 (was 66), 1 mm sum 1253 (1202), back 3162 (3153);
  deepest real hit 34.9 mm (was 44.9; frame 2640, strand 14, went 44.9 -> 4.6 mm). One 62.4 mm reading at frame 1770
  is a head-weighted vertex on the head 7 cm from the nearest jacket face (the sign test is unreliable that far from
  an open garment), not a hit. Cardigan and skin unchanged.

### 6.3 Final renders and export

- **Renders** (`v3/tools/final_renders.sh` on s6_vrm0): `v3/out/renders/` turnaround, expressions (28), poses (6),
  range of motion (3 sheets, same as the approved `s5_rom7` apart from strand 14), hand gestures, hero, thumbnail.
- **Export** (`v3/tools/export.py`): CHECK 1.0 PASS, CHECK 0.0 PASS. `pink_vtuber.vrm` 26.4 MB,
  `pink_vtuber_vrm0.vrm` 26.3 MB, `pink_vtuber.blend` 10.9 MB with all 33 textures packed; 63,498 triangles.
- **XR Animator** on both final files, same webcam clip: load, track, front locks on the cardigan, no stuck strands.
- Deleted superseded builds: s5_skirt24, s5_expr21, s5_test21 (.blend, .vrm, _vrm0.vrm), s6_test (.blend, .vrm,
  _vrm0.vrm) and this round's .blend1 backups. Kept s5_springs39 as the comparison point for the strand-14 fix.

## Showcase video (2026-12-14)

- Owner asked for a choreographed showcase clip, with https://youtu.be/oOIztBXox60 as the reference (a 26 s face-tracking
  avatar reveal: looks away, notices the camera, laughs behind a hand, winks with a head tilt, a big turn that swings
  the hair, waves, close-ups).
- New tool `tools/showcase.py`: timeline tracks (body angles, gestures from `hand_poses.py`, VRM expressions, blinks,
  visemes, gaze, camera), simulated in frame order with the VRM 1.0 springs and look-at, then rendered with EEVEE
  in a small room set (pastel wall, window, fairy lights, plant), depth of field and a slight handheld drift.
- Round 1: wall washed out, plant read as floating leaves, wink blocked (happy blocks blink, as in VRM apps), arms
  swung the long way round (slerp without the shortest-path flip), finger heart unreadable and out of focus.
- Round 2: set and slerp fixed; arms still flapped out between rest and the hand heart; the finger heart still read as
  a fist (the forearm twist limit noted in `hand_poses.md`), so it became "nya" (cat paws + CatMouth + relaxed;
  CatMouth with happy shows the open smile through it).
- Round 3: intermediate poses (ganbaru before the heart, hand_low before every raise and after the last wave) so the
  elbow bends first; fairy lights dimmed (they clipped to white); f/4 for the hands-near-face close-ups.
- Final: `out/showcase.mp4`, 24 s, 1920x1080, 30 fps, no audio, 12 MB. No single-frame pops (frame-difference check).
  Visible model limits in it: the cardigan shows through the jacket at her raised right arm (peace sign), and hair
  crosses the jacket front during the spin.
