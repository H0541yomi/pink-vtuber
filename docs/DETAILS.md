# Pink Claw-Clip Girl, v3: VTuber avatar

A full-body anime VTuber avatar built in VRoid Studio and finished in Blender. She is 1.58 m tall, about 6.9 heads, with sakura-pink half-up hair held by a straight off-white claw clip, big aqua eyes and a cute, round face. She wears an open white puffer jacket with a hood, a cream button cardigan over a white camisole, a high-waisted black mini skirt, black thigh-highs, a thin black choker and black penny loafers. The vibe is "cute girlfailure": clumsy but pretty.

`HANDOFF.md` is the process this version followed. `log.md` records every round, and `RETROSPECTIVE.md` covers the owner's notes from the webcam test and what to change for the next model.

![hero](../out/renders/hero.png)

## Files

| File | What it is | Use it in |
|---|---|---|
| `out/pink_vtuber.vrm` | VRM 1.0 | VNyan, Warudo, VMagicMirror, XR Animator, three-vrm and other VRM 1.0 apps |
| `out/pink_vtuber_vrm0.vrm` | VRM 0.x copy | VSeeFace (reads only VRM 0.x) and older apps |
| `out/pink_vtuber.blend` | Rigged Blender source with packed textures (Blender 5.3 + VRM add-on) | editing |
| `out/hand_poses/*.vrma` | 29 hand gestures as VRM Animation files | VMagicMirror, XR Animator, VRM Posing Desktop (see `hand_poses.md`) |
| `out/renders/` | Turnaround, expression, pose, range-of-motion and hand-gesture sheets, hero shot, thumbnail | review |
| `out/showcase.mp4` | 24 s showcase clip (1920×1080, 30 fps, no audio): greeting wave, giggle, wink with peace sign, a spin that shows the claw clip and hair physics, hand heart, cat paws, cheek squish, goodbye wave | sharing |

## What the rig does

- **Skeleton:** VRoid's humanoid skeleton, 54 humanoid bones including fingers and eyes. Full-body tracking moves the arms, legs, spine, neck and head.
- **Look-at:** the eye bones turn the eyes (in 8-12 degrees of travel), from a point between the eyes.
- **Expressions (VRM 1.0 presets):** neutral, happy, angry, sad, relaxed, surprised, A/I/U/E/O lip sync, blink, blink left, blink right. In VRM 0.x the same as clips (Joy, Sorrow, Fun, ...), plus Surprised as an extra clip, because 0.x has no surprised preset.
  - **Blink:** the lids meet in the middle (about 60 % of the way down), as in hand-animated VTuber blinks, and the brow dips a little. A wink moves only its own eye. Reference and measurements: `s5_retro/expressiveness_research.md`.
  - Happy blocks blinking (the eyes are already smiling shut); the emotions fade lip sync instead of stacking a second mouth on it.
- **Extras:** Blush, Pout, Smug, Panic, Fangs; manga marks from the approved expression sheet (EyesX `><`, Tears, Sweat, CatMouth ω, WavyMouth), and combinations from the same sheet (Flustered, Crying, Embarrassed). Marks and Blush are on/off, because a half-size mark floats.
- **Perfect sync:** all 52 ARKit blend shapes, named as ARKit names them (`eyeBlinkLeft`, `jawOpen`, `mouthLeft`, ...), as shape keys and as expressions (1.0) or clips (0.x). `mouthLeft`/`mouthRight` slide the mouth 6 mm and lift that corner, for side smirks and pouts. `mouthFrownLeft/Right` turn the corners down with the lips shut.
- **Hand gestures:** 16 one-hand (peace, thumbs up, finger heart, OK, point, ...) and 13 two-hand (hand heart, double peace, praying, cheek squish, ...) poses in `out/hand_poses/`, solved against this model's mesh so fingertips meet. They move only the arms and fingers, so face and head tracking stay live.
- **Hair physics:** 48 spring chains (plus 2 small bust chains). The scalp part of each strand is held, gravity starts below the skull, and the rest shape is the shape the hair settles to with the arms down, so the hair hangs the same in every app. The strand behind her right ear is tucked in and narrowed, so it lies with the hair beside it instead of looping out from it.
- **Hair collisions:** 613 collider spheres. They follow the body, the cardigan and the jacket, and sit as a thin shell just outside the cloth (6 mm on the jacket, 8 mm on the cardigan), so hair rests on the clothes, not in them. Hair is pushed by the hands and arms first and by the face last: a hand can push the bangs aside, and the hair always ends up outside the face.
- **Skirt physics:** 12 chains of 2 bones, colliding with the thighs, hips, hands and forearms.
- **VRM 0.x:** the same expressions, look-at and colliders. VRM 0.x allows one stiffness, gravity and drag per chain, so in 0.x the scalp part of each strand is fixed to the head and the hanging part swings with the 1.0 settings of that part.
- **Size:** 63,498 triangles (hair 32,450, body 11,558, face 9,912, jacket 5,184), under the 70,000 target (VRChat PC "Good"). 8 meshes, 27 MToon materials, 17 of them with outlines. VRM 1.0 file 26 MB, VRM 0.x 26 MB, `.blend` 11 MB.
- **Metadata:** title "Pink Claw-Clip Girl", author "Owner", CC0 (free for everyone).

## Checks (last run on the final build)

| Check | Result |
|---|---|
| Export round trip (re-import each file, count bones, expressions, springs, materials) | VRM 1.0 PASS, VRM 0.x PASS |
| Floor: no vertex below the floor at rest | PASS (lowest vertex 0.0 mm) |
| Rest-pose intersections (garments, clip, choker against the body and each other) | 0 |
| Scalp showing between strands (limit 1 %) | 0.08 % |
| Blink: inner corner never shut while the outer part is open (25/50/75 %) | PASS |
| Blink fully closed: no eye white or iris showing | about 10 px of eye white at each outer corner in a 1000 px close-up (a 1-2 px fleck in an app); see limitations |
| Eight-light face test: no hard shade shapes on cheeks or jaw | PASS (`not included, see log.md`) |
| Every material has a palette colour | PASS |
| Silhouette against the approved turnaround (IoU, a check, not a goal; measured on the Step 4 build, before the hair's rest shape was settled by its physics) | front 0.716, 45 deg 0.743, side 0.838, back 45 deg 0.824, back 0.717 |
| Webcam tracking in XR Animator, VRM 1.0 and 0.x | front locks rest on the cardigan inside the jacket; no flipped or stuck strands |
| Recorded 45 s tracking session replayed in Blender: hair inside the jacket, front, deeper than 3 mm | 67 of 180 sampled frames (approved Step 5 build: 141); deepest 34.9 mm (was 62.7) |

The silhouette IoU is lower than v2's because v3 follows the drawings' look, not their exact outline: the puffy jacket and the hair are fuller than the line art, and the owner's rule is that a natural look beats a literal match.

## Known limitations

- **Hair can still touch through the clothes in a few places.** VRM physics tests only points along each strand, not the hair surface, so:
  - a hand pressing a front lock onto the chest pushes its edge a few mm under the cardigan or jacket edge;
  - raising an arm lifts the jacket shoulder above its colliders (they follow one bone, the cloth follows several), and shoulder hair can show through;
  - after some moves, back hair can rest on the hood ridge over her right shoulder, where the hood rim cuts into it. A thicker collider shell fixes this but makes a side strand stick out in head turns;
  - bending forward more than about 45 degrees shows the jacket through the back hair (30 degrees is clean).
  `RETROSPECTIVE.md` explains each cause and the options (narrower strands designed in VRoid, capsule colliders in VRM 1.0 apps, app-side cloth).
- **Hands do not collide with the face.** VRM has no body-to-body collision; a tracked hand goes where the tracking puts it.
- **Skirt:** 12 chains of 2 bones. It looks stiff with crossed legs or a high knee, and it flares at the landings of jumping jacks, as a real skirt does. When she sits at seat height, the body's underwear texture shows between the thighs, as with a real miniskirt.
- **Hand gestures:** the finger heart reads best from a three-quarter view (straight on would need a 177 degree forearm twist). A gesture and live hand tracking fight over the same bones unless the app masks or blends them. Wave and clap are still poses; a real wave needs a looping clip.
- **Small visual items the owner accepted at Step 4:** small dark slivers at VRoid strand tips on the half-up, the clip standing about 1 cm off a groove in the reduced hair (its teeth touch the hair), side hair covering the lower edge of the clip when she looks down, and smooth tube-shaped sleeves.
- **Camisole in shadow:** the camisole is painted on the body texture (it is not a separate garment), so in shadow it takes the skin's pink shade tone and can read as a pale skin-coloured patch in the V-neck. Nothing passes through the cardigan there.
- **Choker when she looks down:** the choker stays visible below the jaw line at the sides of the neck, as a real one does; it never cuts into the skin (0 overlaps in the look-down test).
- **Closed eye:** a tiny white fleck of eye white shows at the outer corner of a fully closed eye, under the tip of the lash (about 1-2 px in an app, visible only in close-ups). It comes from the meet-in-the-middle blink; VRoid's own closed eye has none. Scaling or tapering the lift did not remove it.
- **Face details:** VRoid's surprised eye shows a little eye white past the lashes at the inner corners; the brows show through gaps in the bangs (they sit on the skin); `tongueOut` is a simple toon lobe; `jawForward` and `noseSneer` barely show from the front.
- **Expressiveness not built yet** (ideas from the video study, `RETROSPECTIVE.md` section 5): asymmetric smile per corner, independent brows per side, crescent "joy" eyes, lids that follow the gaze, distinct vowel mouth shapes.

## Rebuild

> The intermediate `.blend`/`.vroid` files (about 6 GB) are not in this repo. To change the model, open `out/pink_vtuber.blend`. The commands below show how the model was built and are the reference for the scripts.

Each step is a script that reads the previous `.blend` and writes the next one; `log.md` records the exact arguments of every round.

1. **VRoid Studio** (`vroid/`): base body, face and hair. The hair strands are written by `tools/hair_strands.py` into the `.vroid` project (recipes in `work/hair*_recipe/`), then VRoid exports the VRM (`vroid/cycle.py` drives the app).
2. **Import and assemble:** `tools/import_vrm.py` (VRM to `.blend`), `tools/stage4_upper.py` and `tools/stage4_skirt.py` (jacket, cardigan, skirt), `tools/assemble.py` (garments onto a fresh import).
3. **Finish:** `tools/stage4_finish.py` (claw clip, choker, legs, ears, palette, outlines).
4. **Rig:** `tools/stage5_weights.py` (garment skinning), `tools/stage5_springs.py` (hair springs, colliders, rest-shape bake), `tools/stage5_skirt.py` (skirt bones and springs), `tools/stage5_expressions.py` (blink, marks, ARKit 52, expressions).
5. **Deliver:** `tools/stage6_vrm0.py` (VRM 0.x data and metadata), `tools/final_renders.sh` (renders and thumbnail), `tools/export.py` (both VRM files and the packed `.blend`, with the round-trip check).

```sh
B=/Applications/Blender.app/Contents/MacOS/Blender
$B -b work/s5_weights2.blend --python-exit-code 1 -P tools/stage5_springs.py -- work/s5_springs40.blend
$B -b work/s5_springs40.blend --python-exit-code 1 -P tools/stage5_skirt.py -- work/s5_skirt25.blend
$B -b work/s5_skirt25.blend --python-exit-code 1 -P tools/stage5_expressions.py -- work/s5_expr22.blend
$B -b work/s5_expr22.blend --python-exit-code 1 -P tools/stage6_vrm0.py -- work/s6_vrm0.blend
bash tools/final_renders.sh work/s6_vrm0.blend out/renders
$B -b -P tools/export.py -- --source=work/s6_vrm0.blend --output=out/pink_vtuber.vrm
```

Showcase video (`tools/showcase.py`; the timeline of poses, gestures, expressions and camera moves is at the top of the file):

```sh
$B -b out/pink_vtuber.blend -P tools/showcase.py -- simulate OUTDIR      # poses + hair physics, in frame order (~7 min)
$B -b out/pink_vtuber.blend -P tools/showcase.py -- render OUTDIR --frames=0-359   # run several in parallel
ffmpeg -framerate 30 -i OUTDIR/frames/%04d.png -vf "fade=in:0:15,fade=out:st=23.2:d=0.8" -c:v libx264 -pix_fmt yuv420p -crf 16 out/showcase.mp4
```

Check tools: `tools/render.py` (views, test poses, `--expression=NAME`, `--springs=N`, `--hits=` clipping count), `tools/rom_sheet.sh` (range-of-motion sheet), `tools/blink_check.py`, `tools/scalp_check.py`, `tools/hair_flow.py` (hair hangs from something), `tools/turnaround_check.py`. `../demo/` is a browser bench (three-vrm) with expression sliders and webcam face tracking.

## Credits and license

- Made with VRoid Studio (pixiv Inc.) and Blender with the VRM add-on. The garments, clip, choker, expressions, marks, rig settings and textures were made by this project's Blender scripts.
- **License:** CC0 (public domain). Free for everyone: personal, commercial, modify, redistribute. The VRM metadata says the same.
