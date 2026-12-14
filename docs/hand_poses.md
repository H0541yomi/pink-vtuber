# Hand gesture poses (VRM Animation)

Static arm + hand + finger poses for `out/pink_vtuber.vrm`, one `.vrma` file per gesture.

- Files: `v3/out/hand_poses/<name>.vrma` (29 files)
- Previews: `v3/review/s5_hands/<name>.png` (front) and `<name>_3q.png` (three-quarter)
- Contact sheets: `v3/review/s5_hands/sheet_one_hand.png`, `v3/review/s5_hands/sheet_two_hands.png`
- Generator: `v3/tools/hand_poses.py`

Regenerate (single Blender process, about 2 minutes):

```sh
/Applications/Blender.app/Contents/MacOS/Blender -b v3/work/s5_expr15.blend \
  -P v3/tools/hand_poses.py -- v3/out/hand_poses --preview=v3/review/s5_hands --eevee
# one pose only: add --only=hand_heart,ok
```

## What is in each file

- One pose, held for 1 s (25 frames at 24 fps). Loop it or hold the last frame.
- 36 rotation tracks: both UpperArm, LowerArm, Hand and all finger bones. No hips, spine, neck, head, legs or expressions. An app that layers the clip over face tracking keeps the head and face live.
- One-hand poses use her **right** hand. The left arm hangs relaxed at her side in the same clip. If the app should keep tracking the free arm, delete the left-arm tracks or use a per-bone mask in the app.
- The arms are solved by IK against this model's own mesh. Touch points (fingertips, palm on cheek, and so on) are exact only on this model.

## Gesture list

All 29 gestures below are implemented. "Contact" is the measured gap at the touch point in the evaluated pose (0 mm means skin on skin). Sinking into face, torso or the other hand is 0.0 mm for every pose, except `heart_over_chest` (0.2 mm hand into hand).

### One hand (right hand)

| Gesture | File | Notes |
|---|---|---|
| Peace sign (V) | `peace.vrma` | Palm to camera, beside the face |
| Thumbs up | `thumbs_up.vrma` | |
| Finger heart (Korean) | `finger_heart.vrma` | Thumb pad crosses the index side (0.5 mm). Weakest read: see limits |
| OK sign | `ok.vrma` | Thumb and index ring closes (0.4 mm) |
| Point (forward) | `point.vrma` | |
| Point up ("one" / idea) | `point_up.vrma` | Added |
| Wave / open palm | `wave.vrma` | Static open palm. A real wave needs a loop clip |
| Fist | `fist.vrma` | |
| Finger gun | `finger_gun.vrma` | |
| Cat paw | `cat_paw.vrma` | Curled fingers, wrist bent down |
| Rock / horns | `rock_horns.vrma` | |
| "I love you" (ILY) | `love_you.vrma` | Added. Horns with thumb out |
| Pinch ("a little bit") | `pinch.vrma` | Added. 12 mm gap between thumb and index, on purpose |
| Shush (finger to lips) | `shush.vrma` | Index pad on the lips, 0.0 mm |
| Salute | `salute.vrma` | Index tip rests on the bangs at the brow (hair 0 mm, skin 28 mm behind the hair) |
| Thinking (hand under chin) | `thinking.vrma` | Added. Thumb pad under the chin, 0.2 mm |

### Two hands

| Gesture | File | Notes |
|---|---|---|
| Hand heart | `hand_heart.vrma` | Index and middle tips meet at the top, thumb tips meet at the bottom (0.5 mm) |
| Double peace | `double_peace.vrma` | |
| Double finger heart | `double_finger_heart.vrma` | Same hand shape as `finger_heart`, mirrored |
| Double thumbs up | `double_thumbs_up.vrma` | Added |
| Praying / thanks | `praying.vrma` | Palms together at the chest (0.5 mm) |
| Clap | `clap.vrma` | Palms together, more forward (0.6 mm) |
| Cheek squish | `cheek_squish.vrma` | Palm heels on the cheeks at the jaw (0.1 mm) |
| Chin rest | `chin_rest.vrma` | Both hands under the chin (1.1 mm) |
| Hands covering mouth | `cover_mouth.vrma` | Fingers on the mouth (0.2 mm), eyes stay visible |
| Heart over chest | `heart_over_chest.vrma` | Left palm on the chest (2 mm through the jacket), right hand on top of the left |
| "Nya" double cat paws | `nya.vrma` | |
| Ganbaru (double fist pump) | `ganbaru.vrma` | Added |
| Maru (arms circle over head, "OK") | `maru.vrma` | Added. Middle fingertips meet above the head (2 mm) |

Not made: animated gestures (waving, clapping motion, "nya" paw swipes, finger wiggle). They need keyframed loops, not a static pose. The same builder can produce them by posing two or more keys per gesture.

## Verification

- **Mesh contact**: the script poses the skinned mesh and measures sinking against face, torso, hair and the other hand. Result above: no pose sinks in; all touch gestures reach their target.
- **Visual check**: all 29 front and three-quarter previews checked. No fingers bent backward, no thumb through a palm, two-hand contacts meet.
- **Blender re-import**: `bpy.ops.import_scene.vrma` on `hand_heart`, `ok`, `shush`, `finger_heart`, `maru`, `heart_over_chest`. Bone tail error after import: 0.00 mm over the 36 bones.
- **three-vrm**: `@pixiv/three-vrm` 3.6.1 + `@pixiv/three-vrm-animation` 3.6.1 (three 0.187) in Node loaded all 29 files with `createVRMAnimationClip` (36 tracks, 1.00 s each). Bone world positions for `hand_heart`, `peace`, `cheek_squish` and `ok` match Blender within 0.00 mm. Script: `/tmp/v3scratch/hands/web/check.mjs`.

Code to play one in three-vrm:

```js
import { VRMAnimationLoaderPlugin, createVRMAnimationClip } from "@pixiv/three-vrm-animation";
loader.register((parser) => new VRMAnimationLoaderPlugin(parser));
const gltf = await loader.loadAsync("hand_poses/hand_heart.vrma");
const clip = createVRMAnimationClip(gltf.userData.vrmAnimations[0], vrm);
mixer.clipAction(clip).setLoop(THREE.LoopRepeat).play();
```

## How VTuber apps can trigger them

| App | Loads `.vrma`? | How to trigger | Notes |
|---|---|---|---|
| **VMagicMirror** | Yes, since v3.4.0 (marked experimental) | Put files in `Documents\VMagicMirror_Files\Motions`. Pick them in **Word to Motion**. Trigger by typing a word, by keyboard or gamepad, or by hotkey | Best fit. v4.0.1 (2025-06) added a loop option for VRMA. [docs](https://malaybaku.github.io/VMagicMirror/en/tips/use_vrma), [changelog](https://malaybaku.github.io/VMagicMirror/en/changelog) |
| **XR Animator** | Yes, import and export since v0.33.2 (2025-12); fixes up to v0.37.0 (2026-11) | Load as a motion file. It can also send the result to other apps over VMC | No documented per-gesture hotkey found. [releases](https://github.com/ButzYung/SystemAnimatorOnline/releases) |
| **VRM Posing Desktop** (Steam) | Yes (VRM 1.0, `.vrma`) | Switch poses with shortcut keys; send the pose over the VMC protocol to VSeeFace, VNyan, Warudo, Unity and others | Use it as a "pose sender" for apps that cannot read `.vrma`. [store](https://store.steampowered.com/app/1895630/VRM/) |
| **VNyan** | Not built in | Third-party plugin **VNyan-PoseStudio** imports VRMA/BVH/VMD and toggles poses with hotkeys. Without it: receive poses over VMC (up to 4 receivers) and trigger with node graphs | [PoseStudio](https://github.com/alienware377/VNyan-PoseStudio), [VNyan](https://suvidriel.itch.io/vnyan) |
| **Warudo** | No documented `.vrma` import | Receive over VMC (default port 39539) from VRM Posing Desktop or XR Animator. Or convert to a Unity animation in a Warudo mod and trigger it with a blueprint (key press → play animation). The "Generate Key Binding Blueprint" button only covers expressions | [VMC](https://docs.warudo.app/docs/mocap/vmc), [character](https://docs.warudo.app/docs/assets/character), [motion player](https://docs.warudo.app/docs/assets/motion-player) |
| **VSeeFace** | No | Receive over VMC (for example VroidPoser or VRM Posing Desktop, which switch poses by hotkey). Or bake a Unity animation into a `.vsfavatar` (VSeeFace SDK, Unity 2019.4.31f1, UniVRM 0.89) and trigger it with an expression hotkey | [SDK](https://github.com/emilianavt/VSeeFaceSDK), [VroidPoser](https://github.com/NeilioClown/VroidPoser) |
| **Web / own app** (three-vrm) | Yes | Load with `@pixiv/three-vrm-animation` and bind to any key or chat command | See code above |

More apps that read `.vrma`: [vrm.dev/en/vrma](https://vrm.dev/en/vrma/). A third-party list ([shapeweld](https://shapeweld.com/tools/vrm-animations)) also says Warudo and VNyan do not list `.vrma` support.

Usual trigger types:

1. **Hotkey or Stream Deck** → app plays the clip (VMagicMirror, VNyan + PoseStudio, VRM Posing Desktop, Warudo blueprint).
2. **VMC protocol** → a pose app sends bone rotations to the main app. The main app must let the VMC source drive arms and fingers.
3. **Hand tracking gesture** → a detected hand shape fires a hotkey. VTube Studio does this for Live2D models ([wiki](https://github.com/DenchiSoft/VTubeStudio/wiki/Hand-Tracking)). For VRM apps we found no documented built-in gesture-to-clip trigger, so this needs a custom node graph, blueprint or plugin. When tracking is on, the tracked hands win unless the app blends the clip on top.

## What cannot be supported, and why

- **Apps without `.vrma` import** (Warudo, VSeeFace, VNyan without a plugin). They need a VMC sender or a conversion to a Unity animation. We did not make Unity `.anim` or asset bundles: that needs the Unity project of each app's SDK.
- **Live hand tracking at the same time.** The clip and the tracker both drive the same arm and finger bones. Most apps let one source win per bone. You get the pose only while tracking is off for that hand, or where the app has a blend or mask option.
- **Exact contact on other models.** The clip stores bone rotations. On another VRM with different arm length, hand size or head size, fingertips may miss each other or the hands may sink into the face. Re-run the script on that model's `.blend` to fit it.
- **Hair.** Hair is not part of the contact solve (only `salute` checks it). With spring bones on, locks near the face can pass through the hands in `cheek_squish`, `cover_mouth` and `shush`.
- **Finger heart facing the camera.** Showing the crossed thumb and index fully to the front would need about 177° of forearm twist, which a human arm cannot do. The pose turns the hand about 104° instead, so the heart reads from the three-quarter view better than straight on.
- **Body and head motion.** The clips do not tilt the head or lean the body (no spine or head tracks), so an app's own tracking keeps those. Gestures that usually include a head tilt (`cheek_squish`, `thinking`) look stiffer without it.
- **Bulky sleeves.** The puffer jacket sleeves limit how close the elbows can come to the body. In `heart_over_chest` the right hand covers most of the left.
