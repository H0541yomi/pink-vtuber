# Retrospective: v3, notes for future models

Written 2026-12-13, after the owner approved Step 5 and left notes from a webcam test in XR Animator. This file records the notes, what was done about each one, why the hair clipped through the body, and what to change in the workflow for the next model. `HANDOFF.md` is the process; `RETRO.md` covers v1 and v2. Evidence images are in `v3/review/s5_retro/`.

Terms used here:

- **Spring bone:** a bone that the VRM app moves with simple physics (stiffness pulls it back to its rest direction, gravity pulls it down, drag slows it). Hair and skirt hang on chains of spring bones. Every VTuber app runs these; it is the only hair physics in the VRM format.
- **Joint:** the tip of one spring bone. In VRM, **only joints collide**, and only with collider spheres (or capsules). The hair surface between and beside the joints is not checked.
- **Collider sphere:** an invisible sphere fixed to a body bone that pushes joints out of it.
- **Ribbon:** a hair strand as VRoid builds it: a flat card a few cm wide with the bone chain down its middle.
- **Replay:** a recorded XR Animator tracking session (`face2_60.json`, 2,693 frames at 60 frames per second, about 45 s of head, arm and hand motion) played back on a model in Blender, counting hair inside the clothes every 15 frames.

## The owner's notes

1. Blinks: the eyelids should meet in the middle, not the top lid falling onto the bottom one. Study other VTubers' blinks and cite a video with a timestamp.
2. The mouth should be more expressive, for example moving to the side.
3. Sometimes the hair clips through the body. This is the only bug to fix; document why it happened. The hair should collide with the body and clothes so this never happens. Hands should be able to move hair (adjusting bangs), but hands should not collide with the face.
4. Study five videos: https://youtu.be/s88GJzgzwnE, https://x.com/_Mari_Art/status/1838325793874722870, https://x.com/ocuuda/status/1957215167705428213, https://x.com/ocuuda/status/1957521345086124256, https://youtu.be/oOIztBXox60.
5. Try to implement the expressiveness upgrades, without heavy rework of earlier steps.
6. Hands should be more expressive: list common one-hand and two-hand gestures (finger heart, hand heart) and implement or document them.

## 1. Hair clipping through the clothes (fixed, with limits)

### What the owner saw

In XR Animator, with the head tilted toward a shoulder, back hair showed as ragged pink patches cutting through the jacket shoulders, and a front lock dived under the cardigan's V-neck edge (the arrow in the owner's screenshot, `v3/review/s5_retro/owner_screenshot.png`).

### Why it happened

VRM hair physics cannot test the hair surface against the clothes. It moves each joint and pushes it out of nearby collider spheres. Everything else follows from that, plus these mistakes in how this model's springs were set up (1-5 were in the approved build; 6-8 appeared while fixing them):

1. **The collider spheres sat under the cloth.** They were sized to touch the cloth from inside, up to 6 mm below it. Hair resting on the jacket therefore rested a few mm inside the cloth, which shows as ragged patches.
2. **The hair's rest shape was settled in the T-pose.** The jacket front sits differently with the arms out, so the front locks were baked pushed forward, and with no gravity above the shoulders they kept that shape.
3. **One 8 cm skin sphere stuck 3 cm out in front of the throat,** through the resting front locks, which threw them forward.
4. **The front lock's rest shape dipped under the cardigan's V-neck edge** (the owner's arrow). The step that pushes resting hair out of the clothes skipped the cardigan, because pushing along the cardigan's face directions at its open edge had sent the locks into the collarbone skin.
5. **Each sphere follows one bone, but the cloth follows several.** Raising an arm lifts the jacket shoulder above the spheres that are fixed to the chest bone.
6. **A nape strand got trapped between the neck and the hood.** A back strand's first bone is 11 cm long and hung with low stiffness. Once the jacket spheres grew outward (fix 1 below), the gap between the neck colliders and the hood colliders closed. In a big head tilt the bone swung about 65 degrees forward and its tip landed in that gap; both sides pushed it in, so it stayed there and wrapped around the neck for the rest of the session. In the replay this made everything after the first big tilt worse than the approved build. (Found by saving the model state at frame 1605 and listing each joint: joints sat 6-13 mm inside the neck collider.)
7. **A cardigan sphere levered a front lock forward.** Stiffness holds each joint at its rest direction relative to the joint above it, so a push on an upper joint swings the whole stiff lock below it. The first joint of front lock 03 rested 9 mm inside a cardigan sphere; the rest-shape bake pushed it out, and the lock stood 3-4 cm off her chest in profile (`v3/review/s5_retro/hair_profile.png`, middle).
8. **A thick jacket shell flung a side strand.** With the jacket spheres grown 12 mm, side strand 14 landed on top of the hood bulge when she turned her head and stuck out sideways in the air (`hair_shell_head_turn.png`, left). The same lever as 7: its upper joint perched on the bulge and stiffness held the joints below it out.

And the format limit behind all of them: **the ribbon 1-3 cm beside a joint is never checked.** Where a wide lock lies tilted on a curved surface, its edge can cut in while every joint is outside.

### What changed (`v3/tools/stage5_springs.py`)

| Cause | Fix | Name in the code |
|---|---|---|
| 1 | Clothes spheres grow outward so they form a shell just outside the cloth: 6 mm on the jacket, 8 mm on the cardigan. No sphere grows into a resting joint | `SHELL`, `grow_shell` |
| 2 | The rest shape is settled with the arms down, as tracking apps hold her | `bake_settled_rest`, `ARMS_DOWN` |
| 3 | Skin spheres shrink off resting joints again | `SHRINK_SURFACES` |
| 4 | Hair under the cardigan is pushed out along the skin's outward direction, which is defined even at the open V edge | `UNDER` in `seat_hair` |
| 5 | Not fixed (see below) | |
| 6 | After the rest-shape bake, the root bone of every hanging strand gets the stiffness of hair lying on the scalp, as the scalp holds it. (Stiffening it before the bake kept the roots at their T-pose direction.) | `hold_roots` |
| 7 | Cardigan spheres also shrink off resting joints, so no resting joint starts inside one | `SHRINK_SURFACES` |
| 8 | The jacket shell is 6 mm, not 12 mm. 9 mm still flung the strand; 0 mm let hair sink into the hood | `SHELL` |
| hands | Every hair strand checks the arm and hand colliders first and the face colliders last, so a hand can sweep the bangs but the last push always puts hair outside the face | `hands_first` |

Hands do not collide with the face: VRM has no body-to-body collision, so the tracked hand goes where the tracking puts it. Only hair reacts to the hands. This was checked in the collider order of every hair strand; it was not tested with a recorded "adjust the bangs" motion.

### Result

Full replay of the recorded session, approved build (`s5_expr15`) against the final one (`s5_expr22`, hair from `s5_springs40`). "Front" counts hair inside the clothes in front of the neck, where the camera sees it.

| | Approved build | Final build |
|---|---|---|
| Jacket: sampled frames with hair >3 mm inside, front | 141 of 180 | 67 of 180 |
| Jacket: deepest | 62.7 mm | 34.9 mm |
| Jacket: hair vertices inside, front (sum) | 3,243 | 1,253 |
| Jacket: hair vertices >3 mm inside, back (sum) | 17,715 | 3,162 |
| Cardigan: frames | 180 of 180 | 140 of 180 |
| Cardigan: deepest | 69.7 mm | 32.4 mm |
| Cardigan: front (sum) | 8,850 | 3,074 |
| Skin: front (sum) | 3,920 | 1,215 |

An intermediate build (`s5_springs33`: 12 mm jacket shell, cardigan spheres not shrunk) scored better on paper (jacket back 1,793, cardigan front 2,126), but it had the forward lock (cause 7) and the flung strand (cause 8). The final build gives up some of those numbers to look natural, the owner's standing rule.

In Step 6 the final review found one more strand problem: the strand behind her right ear hung 2 cm outside the hair beside it, and its leaf-shaped ribbon reached 4.5 cm past its bones, so from behind it bowed out like a wire loop. Its root now turns 14 degrees in, it settles again on its own, and its ribbon is pulled in to half its spread (`TUCK` in `stage5_springs.py`). The table's final column includes that fix. The lesson is the same as above: a wide ribbon far from its bones is something the springs cannot place, so design strands narrow in VRoid.

Images in `v3/review/s5_retro/`:

- `hair_replay_frames.png`: the same replay frames on both builds;
- `hair_profile.png`: the forward lock (cause 7) and its fix;
- `hair_shell_head_turn.png`: the flung strand (cause 8) and its fix;
- `hair_xr_animator.png`: XR Animator close-ups.

### What is left, and why

- **A hand pressing a front lock onto the chest** pushes its edge a few mm under the cardigan or jacket edge. The lock is squeezed between the hand and the chest colliders; the chest wins, but the ribbon edge is not checked.
- **Raising an arm** lifts the jacket shoulder above its spheres (cause 5), and shoulder hair shows through there.
- **Back hair on the hood ridge.** After some moves the back hair rests on top of her right shoulder and the hood rim cuts into it (replay frame 2655 in `hair_replay_frames.png`, about 20 hair vertices per frame on average, against about 100 in the approved build). A thicker jacket shell fixes this but brings back the flung strand (cause 8). Narrower strands would fix both.
- **Wide locks at garment edges.** The front and side locks (chains 03, 04, 36, 37) are 3-4 cm wide cards; their edges dip at the V-neck and lapels in big moves.
- **"Fully simulated" hair is not possible in a VRM.** No VRM app simulates the hair surface against the clothes. Options, from cheapest:
  1. Narrower strands and more chains (best done in VRoid, see below).
  2. Capsule colliders shaped like the garment; VRM 0.x (VSeeFace) has no capsules, so they work only in VRM 1.0 apps.
  3. The newer `VRMC_springBone_extended_collider` extension (plane colliders, colliders that keep joints inside); app support is uneven, so check each target app first.
  4. App-specific cloth physics (for example Unity cloth in a Warudo or VNyan mod). It does not travel with the VRM file.

## 2. Blink (done)

### What other VTubers do

Reference: **https://www.youtube.com/watch?v=s88GJzgzwnE&t=5s** (eye close-up, the blink at 5.14-5.41 s). Measured from the frames:

- the **upper lid travels about 62 %** of the eye height and the **lower lid rises about 35 %**; they meet about 60 % of the way down;
- the closed line is an arch: flat across the middle, with its ends sweeping down to the corners;
- closing takes 2 frames at 30 fps and opening takes 2 frames.

The 3D eye rig in https://x.com/ocuuda/status/1957215167705428213 (blinks at 0:25.2 and 0:31.6) agrees: upper lid 58-60 %, lower lid 26-36 %, and **the brows drop about 27 % of the eye height** with each blink. A VRoid-style counterexample (the upper lid does 95 % of the travel, like our old blink): https://www.youtube.com/watch?v=t-bNzaUiVw8&t=1s. Full notes: `v3/review/s5_retro/expressiveness_research.md`.

### What changed (`v3/tools/stage5_expressions.py`, `meet_in_middle`)

All three blink shapes (`Fcl_EYE_Close`, `_L`, `_R`, which drive VRM `blink` and ARKit `eyeBlinkLeft/Right`) now lift everything below VRoid's closed line by 40 % of the eye height, so the lids meet about 60 % down (`BLINK_MEET`). The lift is shaped per column, so the closed line keeps its arch. At half weight the eye reads as a squint, not a droop. The brow on the closing side dips 12 % of the eye height (`BLINK_BROW`), less than the reference's 27 % to keep it subtle; raise `BLINK_BROW` if it reads too weak. A wink lifts only its own eye. Image: `v3/review/s5_retro/blink.png`.

## 3. Mouth (done: side movement)

From https://x.com/ocuuda/status/1957521345086124256 (side pout at 0:06.3-0:07.4) and https://x.com/_Mari_Art/status/1838325793874722870 (0:04.7, 0:08.5, 0:13.2): a side mouth slides about 20-26 % of its width, narrows, and raises the corner on that side by 12-15 % of its width.

`mouthLeft`/`mouthRight` (ARKit, used by perfect-sync apps) now slide the mouth 6 mm (was 4 mm), pull the far corner in 3 mm, and lift the near corner 2.5 mm. Image: `v3/review/s5_retro/mouth.png`.

## 4. Hand gestures (done: 29 poses)

`v3/review/hand_poses.md` has the full list, the files, and how each VTuber app can trigger them. Each gesture is a `.vrma` (VRM Animation) file in `v3/out/hand_poses/`, solved against this model's own mesh so fingertips meet.

- **One hand (16):** peace sign, thumbs up, finger heart, OK, point, point up, open palm, fist, finger gun, cat paw, rock horns, "I love you", pinch, shush, salute, thinking.
- **Two hands (13):** hand heart, double peace, double finger heart, double thumbs up, praying, clap, cheek squish, chin rest, covering the mouth, heart over chest, "nya" cat paws, ganbaru fists, maru (arms circle over the head).

Best app path: VMagicMirror loads `.vrma` directly and triggers them by hotkey or typed word. VRM Posing Desktop can send them to VSeeFace, VNyan or Warudo over the VMC protocol. Limits: the finger heart reads best from three-quarter view (a front view would need a 177 degree forearm twist); a clip and live hand tracking fight over the same bones unless the app masks or blends them; animated gestures (a real wave) need looping clips.

## 5. Expressiveness ideas not done yet

From the video study, ranked by value for effort. These need new or reworked face shapes, so they belong in Step 5.2 of the next model:

1. Asymmetric smile and frown per corner (`mouthSmileLeft/Right` lift only their own corner 3-4 mm).
2. Independent brows per side (`browDownLeft/Right`, `browInnerUp`, `browOuterUpLeft/Right`), for a raised eyebrow or a skeptical look.
3. Squint and joy eyes: the lower lid rising 30-40 % into a crescent.
4. Lids that follow the gaze: looking up raises the upper lid about 12-15 %; looking down lowers it.
5. Vowel mouth shapes as distinct drawings (a small round "o", a wide bowl "a") instead of one shape scaled.
6. Motion: a head roll with winks and smirks, a head dip on laughs; ponytail lag of about 0.2-0.3 s.

## 6. Workflow changes for the next model

1. **Design the hair for spring physics in VRoid (Step 3).** Keep strands near the body 2-2.5 cm wide or narrower, give wide sheets more chains, and keep nape strands short or clear of any hood. Physics can only push joints, so a narrow strand is the only way to keep its edges out of the clothes.
2. **Record a real tracking session at the start of Step 5 and replay it after every change.** Use the whole session, not a segment: a 3-second segment said one build was better, while the full 45 s showed it trapping hair after a big head tilt and staying worse for the rest of the session.
3. **Build colliders as a shell just outside the cloth,** and settle the hair's rest shape in the pose the apps use (arms down).
4. **Give the scalp end of every hanging strand real stiffness.** Gravity should act below the base of the skull, not at the root.
5. **Look for traps, not only depth.** A joint squeezed between two collider groups stays there. Check joints against every pair of nearby groups (neck and hood, chest and arm).
6. **Watch for levers.** A push on an upper joint swings the whole stiff strand below it. Keep every resting joint clear of every sphere, and after any collider change render the idle profile and both head turns, not only the clipping counts.
7. **Build the meet-in-the-middle blink, the brow dip and side mouth shapes in Step 5.2,** and check them against a reference video with timestamps before the gate.
8. **Make the gesture library part of Step 5,** as VRM Animation files solved against the model's mesh, with a contact check for touching gestures.
9. **Delegate independent research** (video measurements, app support tables, gesture poses) to subagents while the main work continues.
