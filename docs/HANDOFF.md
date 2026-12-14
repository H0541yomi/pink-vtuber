# Handoff: v3, a rebuild from the references

Written 2026-12-08 for a fresh session. This file has everything the next iteration needs: the goal, the locked design, the owner's rules, what to keep from v1 and v2, the steps with their gates, and how to operate VRoid Studio. `RETRO.md` has the evidence for what went wrong in v2. Read this file first, then `RETRO.md`.

Terms used here:

- **VRM:** the avatar file format VTuber apps load. Export both VRM 1.0 and VRM 0.x.
- **MToon (toon shading):** the VRM shader. It splits each surface into a lit tone and a shade tone with a hard edge, and draws an outline around each mesh piece.
- **Blend shape (shape key):** a stored change of the mesh, such as a closed eye, that an app mixes in from 0% to 100%.
- **ARKit 52 ("perfect sync"):** the 52 face blend shapes that face tracking drives by name.
- **IoU (intersection over union):** how much the model's silhouette overlaps a drawing's. 1.0 means identical.
- **Calibrated camera:** an orthographic Blender camera placed so that a render lines up pixel for pixel with one reference drawing.
- **Range of motion (ROM):** posing every joint to its limits to find bad deformation.

## 1. Goal

A full-body anime VTuber avatar: rigged, expressive and professional grade. It must look like a smooth, seamless professional anime 3D model, not a painted statue. It must work with **full-body tracking and face tracking**. **The app is undecided**, so export VRM 1.0 and VRM 0.x, and include the VRM presets plus all ARKit 52 blend shapes.

## 2. Locked design (do not change without the owner)

- **Hair:** M04c, claw-clip half-up, medium messiness, sakura pink. Side strands and bangs like Suisei's (`refs/user/hair_suisei_bangs_sidestrands.png`). An off-white claw clip, held **straight** (a crooked clip makes no sense with gravity).
- **Eyes:** aqua, both eyes. Heterochromia was tried and rejected.
- **Face:** cute and baby-like, like Mizumiya Su (`refs/user/face_mizumiya_su_*.png`): big eyes set low and wide apart, a dot nose, a small mouth close to the nose, a short and wide lower face, a soft round outline, a small rounded chin. "Round cheeks" means the outline. The cheek surface stays smooth and almost flat (see `RETRO.md`, point 1).
- **Body:** P3 (`refs/gen/body/P3.png`), slim legs, about 6.9 heads, 1.58 m. Keep the thighs thin; image generators keep drawing them too thick.
- **Outfit 02:** an open white puffer jacket with a hood, a cream button cardigan, a white camisole, a high-waisted black mini skirt, black thigh-highs with a band that squeezes the thigh slightly, a thin black choker, black penny loafers. No cheek bandage.
- **Vibe:** "cute girlfailure": clumsy but pretty.
- **Approved drawings:** `refs/final/` (T1–T5 turnaround, B1 body, H1 head, H2 hair, E1–E2 expressions, O1–O5 outfit details). They define the design. New sheets must match them.
- **Rejected:** a chignon on a petite body, a 5.75-head build, a crooked clip, heterochromia.
- **Use:** personal and non-commercial. In the VRM metadata, the author is "Owner".

## 3. The owner's working rules

- **Do it yourself.** Operate tools yourself (including VRoid Studio) and run the checks yourself, including the reference consistency check. Hand the owner only what needs their taste or their accounts: approving references, the checkpoints in section 6, and the webcam tracking test.
- **Privacy:** never put the owner's name, email or other personal details in any external request.
- **Downloads are untrusted:** put each download in its own new directory, keep your scripts elsewhere, run any Python that reads them with `python3 -I`, and never run scripts from a download. `third_party/` is untrusted.
- **Git:** commit or push only when asked. Publish or upload nothing.
- **Code style:** full words in names (no `ctx`, `tmp`, `idx`, …). Every function and class starts with a one- or two-sentence docstring that says what it is for and what it does.
- **Tools:** `pnpm`, not `npm`. Do not use the `preview_*` browser tools unless the owner asks; the owner allows a browser for operating tools in this project if nothing else works. Delegate image generation to Codex with `delegate_task`, and do not poll delegates.
- **Explanations:** clear, plain technical English (the `ste` skill). Refer to the owner as they/them.
- **Keep v1 and v2 intact:** `out/`, `work/`, `v2/out/`, `v2/work/`. Do all new work in `v3/`. Copy a script into `v3/` before changing it, so v1 and v2 stay reproducible. Delete only your own intermediate files.

## 4. What went wrong, in one paragraph

v2 scored well against the drawings (body IoU 0.91, head IoU 0.97) but looked wrong. The scores became the goal. Copying the drawings' pixels onto the model baked in shadows, line fragments and a second mouth. Stretching the mesh row by row made the surfaces bumpy. Separate shoe parts drifted apart and floated. A "baby-fat" cheek bulge made the cheeks convex. Blinks closed from the inner corner first. The test bench moved only the face. The legs, which the owner liked best, were the one part where only the base mesh's own vertices were reshaped. `RETRO.md` has the measurements and images.

## 5. What to keep and what to drop

### Keep (the process)

1. **The owner approves the references before modelling.** Generate the references in stages and lock each one: identity, then outfit, then hair, then body. This kept the v1 images consistent.
2. **Proportions in numbers** (6.9 heads at 1.58 m), not trusted to generated images. The anatomy notes are in `refs/anatomy/ANATOMY.md`.
3. **Calibrated cameras and review sheets** (the method from The Ranger): an orthographic camera per drawing, and a sheet with the drawing above the render and the silhouette difference below. Use them to measure proportions, outlines and feature positions. They are checks, not the goal.
4. **Measure the drawings before setting any rule** (as for the hair-colour statistics in v2).
5. **Score every iteration** and log it in `v3/review/log.md`: what changed, the scores, the common-sense check results and the visual review findings.
6. **Modular stages:** one script per stage, each reading the previous stage's file. Give each part a written contract, and now add quality rules to it (section 7).
7. **Fresh-eyes reviews,** now unanchored (section 7).
8. **Deliverables:** VRM 1.0, VRM 0.x, a `.blend` with packed textures, renders (turnaround, expressions, poses, hero, thumbnail), a README and the review log.

### Keep (the technique)

- The VRoid skeleton (`J_Bip_*` bones) and VRoid's face blend shapes (`Fcl_*`). VRoid `_L` names mean the character's left, which is +X. The character faces −Y.
- Reshape with smooth, skin-weight-blended scaling (`parts/body.py`). This made the legs good.
- Every shape change moves the mesh, all its shape keys and the bones together, so expressions and springs keep working.
- Spring colliders come from the real garment surfaces: a column of small spheres along the jacket and hood. Each joint's hit radius is at most its gap at rest. Spring bones move with every shape change.
- `parts/rig.py`: the ARKit 52 builder from VRoid keys, the VRM 1.0 and 0.x expressions, springs, colliders, look-at and metadata.
- `parts/export.py`: VRM 1.0 and 0.x export, re-import, and a PASS/FAIL check (humanoid bones, expressions, springs, MToon materials), with two patches for Blender 5.3's glTF exporter.
- `tools/render.py`: check renders with poses, expressions, springs and shape keys. Extend it with range-of-motion poses and in-between expression frames.
- `v2/calib.py`, `v2/calib_search.py`, `v2/prep_reference.py`, `v2/landmarks.py`, `v2/render_views.py`, `v2/compare.py`: cameras, masks, landmarks, review renders and scores.
- `demo/`: the browser test bench for expression sliders and webcam face tracking (three-vrm and MediaPipe).

### Drop

- **Projection as the final texture.** Do not copy the drawings' pixels onto the model. Colour comes from a palette and clean, painted details. The drawings may only show where things go.
- **Per-vertex fitting** (`v2/fit.py`'s row-by-row edge stretch) and warp fields that push surfaces (`parts/face.py`'s cheek bulge).
- **Hair made of 82 thin ribbons.** The outfit made of 73 separate pieces with floating trims.
- **Whole-head IoU as the face metric.** Score the face's features instead (section 7).
- **A 90,000-triangle budget.** Use about 45,000 in total. Raise it only with a written reason.
- **Checking expressions only at 0% and 100%,** and a test bench that moves only the face.

## 6. Steps

Each step ends at a gate. A gate passes when the step's checks pass, the common-sense check passes (section 7), and the unanchored visual review finds nothing it cannot accept. Never accept a better score that fails a check. Stop fitting when the error is smaller than the disagreement between the drawings.

### Step 0: Set up

1. Read this file, `RETRO.md`, `v2/README.md` and the memory notes for this project.
2. Create `v3/` with `benchmark/`, `refs/`, `vroid/`, `work/`, `out/` and `review/`. Start `v3/review/log.md`.

### Step 1: Look benchmarks (industry-standard models)

The owner has no favourite models, so use these industry standards for the general look. Use them only as visual targets. Copy nothing from them.

| Benchmark | What to study |
|---|---|
| VRoid Studio's official sample avatars (some are CC0, such as AvatarSample_D–G on OpenGameArt; `third_party/vroid_avatarsample_e/` is one) | The baseline VRM anime look: layered eyes (white, iris, highlight, lashes) on a nearly flat face, hair made of clean strips with gradient textures, clean flat textures |
| Popular VRChat avatars sold on Booth: Manuka (STUDIO JINGO), Kikyo and Shinano (Ponderonium Laboratory), Karin (Komado). Product-page images only; these are paid models | Today's standard finish for anime avatars: face construction, eye layers, hair clumps, layered outfits, painted textures |
| Unity-chan (Unity Technologies Japan, free under the Unity-Chan License) | A classic cel-shaded game character with clean topology |
| Genshin Impact and Honkai: Star Rail characters (screenshots and official videos) | The top end of anime toon rendering. The face stays evenly lit as the light moves (these games use a special face-shadow texture instead of the mesh's own shading). Smooth outlines and flat colours with soft shade bands |
| Hololive 3D models, for example Hoshimachi Suisei's (stream screenshots) | What a professional VTuber model looks like live. Suisei is also the hair reference |

1. Save screenshots in `v3/benchmark/`, each source in its own subdirectory, with `SOURCES.md` listing where each came from.
2. Render the free models you have, starting with `third_party/vroid_avatarsample_e/AvatarSample_E.vrm`, with the same lights and cameras as our model. Measure their roughness and face shading so the thresholds in section 7 come from real professional models.
3. Write `v3/benchmark/LOOK.md`: a checklist of what the benchmarks do. Examples: the face takes light evenly; the outlines are continuous; the hair is 20–40 smooth clumps; the textures are flat colours with soft gradients and no noise.

**Gate:** `LOOK.md` exists, and the free benchmark renders exist in our render setup.

### Step 2: References

1. **Generate the missing sheets** with Codex (`delegate_task`), using `refs/final/` as the identity anchor. Ask for plain backgrounds, flat even lighting, orthographic views and the same scale in every view.
   - A new turnaround: front, exact 45°, side, back 45° and back, arms at 45°. Make one version in flat colours (no lighting, no highlights) and one with line art only.
   - A palette sheet: base, shade and highlight colour for every material, and the outline colour.
   - A face sheet at about twice H1's resolution: front, exact 45°, side, a three-quarter view from slightly below, and the top. Hair pulled back as in H1.
   - An eye sheet: open, half-closed and closed, with the closed-eye curve; the iris, highlights, lashes and brows drawn flat.
   - A mouth sheet: closed neutral (slight smile), A, I, U, E, O, open laugh and a fang smile, with the teeth, tongue and inner-mouth colours; front and three-quarter.
   - A blink sequence: open, three-quarter, half, quarter, closed. The outer corner closes first.
   - A hair clump map: the hairstyle as 20–40 numbered clumps, in front, side, back and top views; the claw clip from three sides.
   - Garment construction drawings: front, back and side flats of the puffer (with its quilting lines), the cardigan, the camisole and the skirt; the loafer from the side, top, back, front and sole.
   - A hand sheet: relaxed, open and fist, palm and back.
2. **Check the consistency yourself** with a script, `v3/check_references.py`. Write the results to `v3/refs/consistency.md`. A view fails when:
   - its yaw, found by the silhouette search in `v2/calib_search.py` with a proxy model, is more than 5° from its label, or its head and body yaws differ by more than 5°. (In v1, T2 was labelled 35° but drawn at −17.5°, with the head at about 50°.)
   - the heights of the eyes, chin, shoulders, waist, crotch, knees or ankles differ from the other views by more than 2% of the body height, after the soles and the skull top are aligned.
   - the scale is different at the head and at the feet (perspective).
   - the palette differs from the palette sheet (compare each region's mean colour).
   - a design element is missing or changed: the claw clip, the choker, the number of buttons, the hem heights.
3. Regenerate the failing views and check again.
4. Show the owner the new sheets with the consistency table.

**Gate:** every view passes the consistency check, and the owner approves the sheets.

### Step 3: Base model in VRoid Studio

VRoid Studio is pixiv's free anime avatar editor. Its sliders change the face and body without breaking the rig. Section 8 explains how to operate it.

1. **Install** VRoid Studio (section 8) and run the smoke test.
2. **Create the model** from a female preset:
   - **Body:** set the sliders to the locked proportions: 1.58 m, about 6.9 heads, slim legs, P3's bust and waist.
   - **Face:** match the face sheet. Assumption to verify: VRoid's face sliders change the face and its expressions together, so a blink still closes the reshaped eye. Check the in-between frames anyway, because extreme slider values can leave a gap.
   - **Eyes:** import the iris, highlight and lash designs from the eye sheet as texture layers.
   - **Hair:** start from the presets nearest to M04c and adjust them toward the clump map. VRoid has no claw clip; model the clip in Blender (step 4).
   - **Clothes:** use VRoid's templates where one fits (skirt, thigh-highs, loafers, camisole). Colour them from the palette sheet.
3. **Save** the project as `v3/vroid/pink.vroid`. Keep a copy before every scripted edit.
4. **Export** VRM 1.0 into `v3/vroid/`. Keep the full body under the clothes. (The pixiv sample we used in v1 had no skin under its shirt, because its export had deleted it, and our garments need that skin.)
5. **Check** the export in Blender:
   - proportions and outlines against the new turnaround, with calibrated cameras;
   - the face metrics, the eight-light test, and the in-between frames (section 7);
   - the common-sense check.

   Iterate with VRoid's sliders until the checks pass.
6. **Owner checkpoint:** a face turntable and an expression video (make the video with `ffmpeg` from `tools/render.py` frames).

**Gate:** the checks pass, and the owner approves the face.

**Fallback:** if VRoid Studio cannot be operated reliably, use `third_party/vroid_base_female/Base_Female.vrm` in Blender. Reshape the face by moving its existing edge loops, and the body with `parts/body.py`'s smooth scaling. Do not hand GUI work to the owner, unless it is a login or a permission prompt.

### Step 4: Blender: outfit, hair finishing, textures

1. Import the VRoid export into `v3/work/` with the VRM add-on.
2. **Garments that VRoid lacks** (the puffer with its hood, the cardigan; anything VRoid could not match):
   - Build each garment as one continuous shell from its construction drawings.
   - Fit it to the body with an offset and smoothing.
   - Shape it with broad changes (a lattice or a few handles), not per-vertex moves.
   - Add trims, seams, buttons and zips as separate pieces snapped onto the shell's surface. They move with the shell.
   - Transfer weights from the body, then smooth them.
3. **Claw clip:** a separate mesh on the head bone, sitting on the hair, straight.
4. **Textures:**
   - palette colours with soft painted gradients;
   - a designed shade colour per MToon material;
   - clean decals for the iris, lashes, blush and clip;
   - the puffer's quilting as broad modelled bands or a normal map, not as many separate pieces.

   Every material gets an assigned palette colour. No material keeps a default colour.
5. **Budget:** about 45,000 triangles in total. For example: body and face 15,000, hair 15,000, outfit 15,000. If VRoid's parts are over budget, reduce them in VRoid's export settings first.

**Gate:** the common-sense check, the review sheet against the turnaround, and a close-up visual review from random angles.

### Step 5: Rig and tracking

1. **Humanoid:** VRoid's skeleton and mapping, T-pose rest, all 55 VRM 1.0 humanoid bones, including the toes and fingers. Map the jaw bone if the face uses it.
2. **Expressions:**
   - the VRM presets;
   - the ARKit 52 shapes (adapt `parts/rig.py` to the new face);
   - the extras from v1: Blush, Pout, Smug, Panic, Fangs;
   - the manga marks from `refs/final/E2_expressions.png`: `><` eyes, tears, sweat drop, cat mouth, wavy mouth.

   Rebuild the marks on the new face. Check 25%, 50% and 75% of every eye and mouth shape.
3. **Springs and colliders:**
   - hair, skirt and the hood drawstrings if any;
   - colliders on the thighs for the skirt, on the arms, and along the jacket.

   Run the spring settle test with `tools/render.py --springs=N`.
4. **Range of motion** (full-body tracking needs it). Add these poses to `tools/render.py` and render a sheet:
   - arms: up, forward, back, crossed;
   - elbows and wrists bent; fingers in a fist and spread;
   - spine: bent forward, back and sideways, and twisted;
   - legs: a walking stride, a high knee, a squat, a kneel, sitting on a chair, crossed legs;
   - the head turned.

   A pose fails on any of these: a garment cuts into the body, a joint collapses, a wrist twists flat, the skirt cuts into the thighs when sitting, or the hair cuts into the body.
5. **Tracking tests:**
   - **Full body and face:** XR Animator (free, runs in the browser at https://sao.animetheme.com/XR_Animator.html). It drives a VRM from a webcam (body, hands and ARKit-style face) or from a recorded video. Run a recorded clip yourself for a repeatable test, then ask the owner for a five-minute webcam test.
   - **Expressions:** the `demo/` bench, with its sliders and face tracking.

**Gate:** the range-of-motion sheet passes, the in-between checks pass, the XR Animator tests pass, and the owner approves.

### Step 6: Export and deliver

1. Export VRM 1.0 and VRM 0.x with a copy of `parts/export.py` in `v3/`. Both re-import checks must print PASS.
2. Write `v3/out/pink_vtuber.blend` with packed textures.
3. Make the renders with a copy of `tools/final_renders.sh`: turnaround, expressions, poses, range of motion, hero, thumbnail.
4. Write `v3/README.md`: the files, what the rig does, the scores, the checks and the known limitations.
5. Run the final unanchored review, then report to the owner. Report every visible defect, not only the scores.

## 7. Verifiers

### The common-sense check (run at every gate)

| Check | Fails when |
|---|---|
| Floor | Any vertex is more than 1 mm below the floor in the rest pose. |
| Attachment | A trim, seam, button, zip or strap is more than 2 mm from its parent surface. |
| Floating pieces | A render from any of 24 directions shows a piece not connected to the body or its garment. |
| Intersections | A garment cuts into the body or another garment, in the rest pose or a range-of-motion pose. |
| Smoothness | Roughness rises after a shape change, or exceeds the benchmark models' level. Roughness is a vertex's distance from the average of its neighbours, along the normal, divided by the average edge length; compare the 90th and 99th percentiles. |
| Symmetry | Left and right parts differ by more than 2 mm, where the design is symmetric. |
| Features | An expression render does not show exactly one mouth, two eyes and two brows. The skin texture contains no feature strokes. |
| Blinks | At 25%, 50% or 75%, the inner corner is shut while the outer part is open. |
| Colours | A material has no assigned palette colour. |
| Budget | A part exceeds its triangle or piece budget. |

### Face metrics (replace whole-head IoU)

- **Outline:** the jaw and cheek outline distance in millimetres, in the front, 45° and side views of the face sheet.
- **Features:** the positions of the eye corners, iris centres, brows, nose and mouth against the face sheet, in millimetres.
- **Eight-light test:** render the face with a sun from eight directions. Hard shade shapes on the cheeks or jaw fail. Calibrate against the benchmark faces.

### Unanchored visual review (can veto any gate)

- The reviewer gets renders from random angles, poses, expressions and lights, next to a benchmark model rendered the same way. The reviewer does not see the drawings or the scores.
- The reviewer answers two questions: "What could not exist on a real object?" and "What would a professional 3D artist fix first?"
- Fix each finding at the stage that caused it, or the owner accepts it in writing.

### Scores (checks, not goals)

- The calibrated-camera IoU and colour error per view, as in v2. The Ranger finished at an IoU of 0.80–0.88.
- Do not push the scores past the disagreement between the drawings themselves.

## 8. Operating VRoid Studio

**Facts checked on 2026-12-08:**

- VRoid Studio is free, from https://vroid.com/en/studio (also on Steam, app 1486350). The newest version found was 2.12.0 (the App Store listing dates it March 2026; confirm on the download page). Its macOS requirements are macOS 11 or later, Apple M1 or later, 16 GB of RAM and 10 GB of disk. This Mac has an Apple M5, 24 GB of RAM and 435 GB free. It is not installed yet.
- VRoid Studio has no command line and no scripting API. Its interface is drawn by Unity, so macOS accessibility cannot see its buttons. The export to VRM (0.x and 1.0) is a menu action in the window.
- A `.vroid` project file is a ZIP archive. A third-party tool ("VRoid Parameter Clipboard" on Booth) copies face, body and clothing parameters between `.vroid` files by editing the unzipped data, so slider values can be edited outside the app. The layout of the files inside is not documented; inspect our own saved file.
- This session's process (T3 Code → claude → shell) has the screen recording and accessibility permissions. Both checks returned true, through `CGPreflightScreenCaptureAccess` and `AXIsProcessTrusted`, called with Python `ctypes`. Swift scripts fail on this Mac because the compiler and SDK versions differ.
- Tools: `cliclick` 5.1 (in `/opt/homebrew/bin`), `screencapture`, `osascript`, `ffmpeg`. The screen is 1512 × 982 points, which is 3024 × 1964 pixels (Retina, scale 2).
- The Claude computer-use tools are not available in this harness. Use the shell loop below instead.

**Install:**

1. Download the macOS build into a new empty directory, for example `~/Downloads/vroid-studio-2026-12/`.
2. Before opening it, check the signature with `codesign -dv --verbose=2` and `spctl -a -vv` on the app.
3. Copy it to `/Applications`.
4. On the first launch, accept the terms of use. Skip any pixiv or VRoid Hub login. If a login is required, ask the owner; never enter their credentials yourself.

**The control loop** (screenshot, look, click, check):

```sh
# Bring the app forward and read its window frame in points (check the process name with:
# osascript -e 'tell application "System Events" to get name of every process whose background only is false')
osascript -e 'tell application "VRoid Studio" to activate'
osascript -e 'tell application "System Events" to tell process "VRoid Studio" to get {position, size} of window 1'
# Capture only that window's rectangle (x,y,w,h in points). The PNG is in pixels, twice the points.
screencapture -x -R 0,25,1512,957 v3/vroid/screens/step.png
# Click, drag, type and press keys in points: point = window origin + pixel / 2
cliclick c:700,400                     # click
cliclick dd:600,500 dm:650,500 du:700,500   # drag a slider
cliclick t:"1.58" kp:return            # type, then press Return
```

- Read every screenshot before the next action, and check that the last action did what was intended.
- Fix the window's position and size first, so coordinates repeat between sessions.
- **The loop moves the owner's real mouse.** Tell the owner before a GUI session, and prefer times when they are away. Capture only the VRoid Studio window, never the whole screen.
- Save the project after every few changes, and keep each session's screenshots in `v3/vroid/screens/` for the log.

**Headless edits:**

1. Save a project in the app.
2. Unzip a copy into `v3/vroid/unzipped/` and find the parameter files (face, body and clothing values).
3. Write `v3/vroid_parameters.py` to set values in a copy, zip it again, and open the result in the app to confirm it loads and shows the new values.
4. Use the GUI loop only for what files cannot do: opening, presets, texture imports and the export.

## 9. Gotchas (from v1 and v2)

- **Blender 5.3 headless:** `B=/Applications/Blender.app/Contents/MacOS/Blender; $B -b FILE.blend -P script.py -- args`. Add `--python-exit-code 1` so script errors fail the command.
- **New shape keys:** `shape_key_add()` gives a new key the value 1.0. Set every key to 0 before saving. In rigged files, the VRM add-on drives expression-bound keys back to 0.
- **MToon node groups:** the VRM add-on treats a material as MToon only if its output node group is named exactly "VRM Add-on MToon 1.0 Output Revision 1". Appending parts creates ".001" copies, and those materials silently export as PBR. Point the copies back at the original; `parts/export.py` fails its check on non-MToon materials.
- **Outlines:** MToon outline previews are per-material geometry-nodes modifiers. Joining objects drops them. Call `bpy.ops.vrm.refresh_mtoon1_outline(create_modifier=True)` after joins, and never apply those modifiers.
- **Lights:** MToon renders everything in its shade colour when the scene has no light. Review renders need a sun along the view direction.
- **World space:** the VRoid Body object's transform is a 180° turn about Z. `BVHTree.FromObject` works in local space, so ray casts came out mirrored. Build BVH trees from `matrix_world @ vertex.co`.
- **Materials:** `mesh.materials.clear()` resets every polygon's material index to 0. Rebuild the slots first, then write the indices.
- **UV maps:** the VRM add-on's MToon texture nodes read the active render UV map.
- **Springs:** a joint that starts inside a collider is thrown outward on the first frame. Size the colliders from the real surfaces, and clamp each joint's hit radius to its gap at rest.
- **Re-packing images:** re-packing an edited image keeps the old bytes. Load the saved PNG fresh and `user_remap` it.
- **Shell:** zsh does not split an unquoted `$var` into words; use `${=var}`. Codex's shell `python3` has no OpenCV (`cv2`); run those scripts with the default `python3`.
- **Python scratch scripts:** never name a script after a standard-library module. A scratch `inspect.py` broke `import cv2` when Python ran from its directory.
- **`__pycache__`:** importing `v2/compare.py` creates `v2/__pycache__`. Delete it afterward.

## 10. File map

| Path | What it is | In v3 |
|---|---|---|
| `refs/final/` | The approved v1 drawings | The design anchor |
| `refs/user/` | The owner's original inspiration images | Face, hair, proportion and outfit targets |
| `refs/anatomy/ANATOMY.md` | Body proportion notes | Keep |
| `parts/base.py`, `parts/body.py` | VRoid base import and smooth proportion scaling | Keep the method; adapt if the base comes from VRoid Studio |
| `parts/face.py` | Face warps, iris texture, blush, manga marks | Drop the warps; reuse the mark and blush ideas |
| `parts/hair.py`, `parts/outfit_*.py` | Hair ribbons and many-piece garments | Drop |
| `parts/assemble.py`, `parts/rig.py`, `parts/export.py` | Assembly, rig, export with checks | Copy and adapt |
| `parts/CONTRACT.md` | The parts contract | Rewrite with the quality rules in section 7 |
| `v2/calib*.py`, `v2/prep_reference.py`, `v2/landmarks.py`, `v2/render_views.py`, `v2/compare.py` | Cameras, masks, landmarks, scores | Copy and adapt |
| `v2/fit.py`, `v2/bake.py`, `v2/project.py`, `v2/prepare_physics.py` | Per-vertex fit and projection | Drop (`bake.py`'s position maps may help to place decals) |
| `tools/render.py`, `tools/final_renders.sh` | Check renders and final sheets | Extend |
| `demo/` | Browser test bench | Keep |
| `RETRO.md`, `v2/review/retro/` | What went wrong in v2, with evidence | Read once |
