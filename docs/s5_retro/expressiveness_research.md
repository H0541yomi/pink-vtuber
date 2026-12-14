# VTuber expressiveness research: findings

_Measured by a research subagent from frame sheets cut out of the five videos. The sheets and downloads were scratch files and are not kept; re-download a video and step through the cited timestamps to check a number._

Measurements are pixel rows and columns read from the frames (sheet names below refer to those scratch sheets). "Eye height" means the eye opening at its center column, from the bottom of the upper lash to the top of the lower lid line.

## Sources

| # | Link | What it is |
|---|---|---|
| 1 | https://youtu.be/s88GJzgzwnE | Live2D VTuber (逢瀬夢々) running the "こんな感じテスト" self-intro meme: hair, eye close-up, ears, lips, body. 30 fps. |
| 2 | https://x.com/_Mari_Art/status/1838325793874722870 | Mari, 3D wireframe head with improved face tracking (perfect-sync style). 30 fps. |
| 3 | https://x.com/ocuuda/status/1957215167705428213 | 3D anime eyes in Blender with drivers: gaze, blinks, winks. About 25 fps (variable). |
| 4 | https://x.com/ocuuda/status/1957521345086124256 | The same artist's 3D mouth close-up with a fixed camera: grins, side-pouts, munching. 25 fps. |
| 5 | https://youtu.be/oOIztBXox60 | "Lapwing" VRChat avatar with a face-tracking add-on: blinks, laughs, winks, body motion. 60 fps. |
| extra | https://www.youtube.com/watch?v=t-bNzaUiVw8 | "Live2D_瞬き" blink loop. A counterexample: the upper lid does nearly all the travel. |

All five sources downloaded with plain yt-dlp. No mirror or browser was needed.

---

## 1. Blink

### Meet-in-the-middle example (YouTube, confirmed from frames)

**https://www.youtube.com/watch?v=s88GJzgzwnE&t=5s**: eye close-up "おめめは？", closing at 5.14–5.41 s.
- Sheets: `s1_eye_closeup_4.4-6.0s_native.png`, `s1_wink_5.10-5.45s_zoom.png`.
- At the center column (x≈330 src): the open eye runs from the upper lash at about y418 to the lower lid at about y622, so the eye height is ≈204 px. The closed lash line sits at y527–567.
  - The **upper lid travels ≈62 %** of the eye height.
  - The **lower lid rises ≈35 %**. The red lower lash line and the lower half of the iris disappear under skin.
  - The two lids meet ≈60 % of the way down.
- Shape of the closed line: an **arch (∩)**. It is flat across the middle (y520–567 at x=300/330/360) and its ends drop to the lower corners, so it reads as a soft happy close.
- Timing at 30 fps:
  - 5.107 s: open.
  - 5.140 s: half closed. The upper lid is at ≈40 % and the iris bottom is already cut off by the lower lid at ≈85 %.
  - 5.174–5.340 s: closed for 6 frames (held: this is a wink-length close).
  - 5.374 s: half open.
  - 5.407 s: open.
  - So closing takes 2 frames and opening takes 2 frames.
- Brows are hidden by the bangs. Blush and cheek hatching do not change.

### Source 3 (ocuuda eyes, 3D rig): clearest both-eye blink

The post is on X, so links cannot carry a timestamp. The blinks are at **0:25.2** and **0:31.6**. Sheets: `s3_blink_25s_native.png`, `s3_blink_25s_ruler.png`, `s3_blink_31s_bothEyes.png`.
- Measured eye height at the center column ≈146 px.
  - **Upper lid travels 58–60 %.** At x=240: lash band 506–532 → 592–617. At x=700: 509–529 → 599–614.
  - **Lower lid rises 26–36 %.** At x=240: 679–688 → 621–641. At x=700: 674–682 → ≈636.
  - The closed line sits ≈60 % down the eye.
- Shape of the closed line: nearly flat, with a slight downward sag in the middle. The outer-corner lash wing flicks out and down. The double-eyelid crease stays visible above the line. The lower lashes vanish. A soft pink shadow appears along the closed lid (31.68–31.76 s).
- **Brows drop with the blink.** The brow band moves from y408–456 to y446–497: **≈40 px, or ≈27 % of the eye height**. The brows move frame-for-frame with the lids, ease back over 2 frames, and return when the eye reopens.
- Timing at ≈25 fps:
  - 31.60 s: open.
  - 31.64 s: ≈30 % closed. The upper lid has moved down 35 px and the lower lid up 16 px.
  - 31.68–31.76 s: closed for 3 frames.
  - 31.80 and 31.84 s: opening, 2 frames.
  - 31.88 s: open.
  - That is ≈7 frames, about 0.28 s: **fast close (1–2 frames), short hold, slightly slower open (2–3 frames).** The 25.2 s blink matches: 1-frame close, 2 frames closed, 2 frames half, then open.

### Source 2 (Mari, 3D tracking)

Blink at 0:00.93–0:01.17. Sheet: `s2_blink_0.9-1.35s_native.png`.
- The close happens in 1 frame (0.933 s → 0.967 s).
- Closed for 3 frames (0.967–1.033 s).
- Half open for 3 frames (1.067–1.133 s).
- Open at 1.167 s. Total ≈7 frames, ≈0.23 s.
- The closed line is low, ≈75–80 % down, so the upper lid does most of the travel. The eyelid skin and crease are modelled above the line.
- The head moves (dips and comes closer) during the blink.

### Source 5 (Lapwing, VRChat)

Blink at **https://www.youtube.com/watch?v=oOIztBXox60&t=16s** (16.17–16.47 s). Sheet: `s5_blink_15.9-16.5s_30fps.png`.
- Closes in ≤2 frames at 60 fps (16.174 → 16.207 s) and stays closed about 0.07 s.
- Then it **reopens slowly to a half-lidded "sleepy" eye**: 16.307–16.474 s, with the upper lid at ≈40 %.
- The closed line is low and curved downward (∪). The head nods down during the blink.

### Counterexample (VRoid-like)

https://www.youtube.com/watch?v=t-bNzaUiVw8&t=1s, 1.17–1.60 s. Sheet: `blink_tbNz_1.15-1.65s_native.png`.
- The upper lash goes from 473–526 to 630–666 and the lower lid stays at about 670. That is **≈95 % upper-lid travel and ≈7 % lower**, with a ∪-shaped closed line sitting on the lower lid. This is the same look as `Fcl_EYE_Close`.
- Timing: 2 frames to close, ≈5 frames held, a half-open frame, then the eye widens over about 4 more frames (1.467–1.60 s), which reads as a small "settle".

### Blink summary

| | Upper lid | Lower lid | Closed line | Close / hold / open (frames at 25–30 fps) | Extras |
|---|---|---|---|---|---|
| s1 Live2D | 62 % | 35 % | arch ∩, ≈60 % down | 2 / held / 2 | none visible (bangs) |
| s3 3D rig | 58–60 % | 26–36 % | flat, slight sag | 1–2 / 2–3 / 2–3 | brows −27 % of eye height, lid shadow |
| s2 3D tracked | ≈80 % | ≈20 % | low, flat | 1 / 3 / 3 | head dip |
| s5 VRChat | ≈75 % | small | low ∪ | ≤1 / 2 / slow to half-lid | head nod |
| VRoid now | 100 % | 0 % | on the lower lid | n/a | none |

---

## 2. Mouth

### Source 4 (ocuuda mouth, fixed camera; full-grin width ≈340 px)

- Neutral grin: x≈116–461, center ≈290.
- **Side pout, 0:06.3–0:07.4.** The opening shrinks to about 110–160 px (⅓–½ of the width) and slides right. The opening's center moves to ≈378, which is **+88 px ≈ 26 % of the mouth width**. A thin closed lip line trails back toward the far corner. The shape is a small leaf/teardrop with the open end at the corner.
- **Smirk, 0:10.9–0:11.7.** Width 191 px (56 %). Center moves +64 px (≈19 %). The **right corner sits 43 px higher than the left**: 13 % of the full width, or 22 % of the current width. The mouth reads as a slanted wedge.
- **Mirrored smirk, 0:12.1–0:13.0.** Center −15 to −20 px. The left corner sits 45–50 px higher.
- **Munch, 0:13.3–0:14.2.** Wide open with the tongue showing. Center −30 px (9 %), tilted.
- **Full range of the mouth center: 260 → 363 px = 103 px ≈ 30 % of the mouth width.**
- Transitions snap.
  - 13.20 → 13.28 s: closed to fully open in 2 frames.
  - 14.28 → 14.32 s: back to the grin in 1 frame.
  - 6.24 → 6.28 s: grin to pout in 1–2 frames.
- Closed-mouth lines are never straight. They curve as a smile (1.0–1.5 s), and at 16–17 s they slant with one end lower.

### Source 2 (Mari, tracked)

Sheets: `s2_mouth_10fps_full.png`, `s2_mouth_asym_zoom.png`. Positions are measured against the nose tip because the head moves.
- Closed-mouth width is 150–190 px. It narrows about 20 % when shifted.
- **0:04.7, 0:08.5, 0:13.2:** the mouth center moves +30–40 px (**18–25 % of its width**). The **corner on that side rises 18–25 px (12–15 % of width)**.
- **0:16.6:** mirrored. −25 px (≈17 %), with the left corner up ≈25 px.
- Open shapes:
  - 0:07.9: skewed oval shifted ≈7 % left, with the tongue pushed to the other side.
  - 0:02.5, 0:06.6, 0:11.5, 0:19.8: rounded "o"/"a" shapes with a visible upper-teeth line.
  - 0:17.0–0:17.8: tongue out.

### Source 1 (Live2D)

Sheets: `s1_mouth_7.3-9.0s_native.png`, `s1_mouth_zoom_7.45-8.65s.png`, `s1_mouth_zoom_12.2-15.9s.png`, `s1_lowerface_compare.png`. The lips demo starts at https://www.youtube.com/watch?v=s88GJzgzwnE&t=7s. Each talking shape is a different drawing, not an open/close scale:

| Time | Shape | Description |
|---|---|---|
| 7.47–7.57 s | small "o" | narrow, about half the "a" width, taller than wide |
| 7.64–7.84 s | "a" | wide bowl: flat top lip with an upper-teeth strip, round deep bottom |
| 7.91–7.97 s | "u" | small round |
| 8.04–8.30 s | closed pout | pursed lips with a raised center notch |

- 12.2–14.6 s: a small "へ" frown line.
- **https://www.youtube.com/watch?v=s88GJzgzwnE&t=14s**, 14.7–15.8 s: a **lopsided open grin**, tilted about 20° with the raised corner on the turned side. Its center sits about 60–70 % of its own width off the nose line. Part of that offset is head-turn parallax and part is extra exaggeration.

### Source 5

Sheet: `s5_expressions_4.6_10.3_11.6s.png`.
- https://www.youtube.com/watch?v=oOIztBXox60&t=11s (11.6 s): a lopsided toothy grin. One side is open wider and that corner is raised.
- 10.3 s: a small closed smile, slightly off-center, during a wink.

---

## 3. Other expressiveness

### Brows
- Source 3: brows drop about 27 % of the eye height on each blink (above). They also **rise and arch when the eyes look up** (2.0–5.0 s; `s3_gaze_lids_compare.png`).
- Source 2 (`s2_brows_squint_compare.png`):
  - 4.5 s: asymmetric. One brow slants down toward the nose and the other stays up (skeptical).
  - 13.7 s: one brow high with its inner end raised (a raised eyebrow).
  - 18.2 s: both slant down (angry glare).
  - 2.0 s: both up (surprise).

### Eye shapes
- **Squint and half-lid.**
  - Source 2, 15.0 s: the upper lid covers ≈35–40 % of the iris and the lower lid rises a little (smug look).
  - Source 2, 18.2 s: the upper lid is ≈30 % down, with angry brows.
- **Smile eyes.**
  - Source 1 at 1.94 s and 2.67 s: ∩ arcs, ^ ^ (`s1_face_0-3.2s_15fps.png`).
  - Source 5 at 4.1–5.0 s (laugh): crescent eyes, with the lower lid pushed up so the eye opening is about ⅓ of normal (`s5_motion_3.5-6.0s_10fps.png`, link https://www.youtube.com/watch?v=oOIztBXox60&t=4s).
- **Wink.** Source 5 at 10.0–10.9 s (https://www.youtube.com/watch?v=oOIztBXox60&t=10s): the head rolls about 15–20° toward the winking side.
- **Gaze-coupled lids** (source 3, `s3_gaze_lids_compare.png`, column x=240):
  - Looking up (2.0–5.0 s): the upper lid rises ≈20 px, about 14 % of the eye height, and the brows rise.
  - Looking far sideways (7.0 s): the lower lid drops ≈20 px (about 14 %) and the eye widens.
  - **The iris squashes into a narrow ellipse** in the corners (7.0 s, 12.0 s).
  - The star highlight stays near a fixed spot in the socket instead of following the iris.
- **Highlights.**
  - Source 1: sparkly multi-highlight irises.
  - Source 3: a star highlight plus a small catch-light.

### Cheeks and manga marks
- Source 1: permanent blush with hatch lines and cloud/sparkle stickers on the cheek.
- Source 3: a pink lid shadow appears while the eye is closed.
- **Source 5: a sweat-drop mark** on the cheek with a pout, at 15.9–16.5 s (`s5_blink_15.9-16.5s_30fps.png`, `work/s5_16.png`).

### Head, body and hair (source 5, `s5_motion_*`)
- Laugh, 3.9–5.9 s: hand to the mouth, head tilt about 15°, the **head dips and the shoulders rise during the laugh** (4.5–5.2 s), then the head tips back up with the smile (5.6–5.9 s).
- Blink, 16.2 s: the head nods down.
- 9.0–9.7 s (https://www.youtube.com/watch?v=oOIztBXox60&t=9s): a big side lean and turn. The **ponytail swings out almost horizontally, lags the head by about 0.2–0.3 s, and settles over about 0.5 s**. It flips again at 12.5–12.9 s and 19.5 s.
- 11.2–12.3 s: leans toward the camera while pointing. The head tilt holds at 10–20° for whole expressions instead of staying level.
- Source 1: head turns with parallax, and small tilts accompany the smile (0–2.7 s).

---

## 4. Recommendations for the VRM (ranked)

Reference: the eye height is H; the mouth width W is 25 mm.

1. **Rebuild the blink (`Fcl_EYE_Close`, VRM `blink`, ARKit `eyeBlinkLeft/Right`).**
   - Move the **upper lid ≈60 % of H** and **raise the lower lid ≈35–40 % of H**. They meet ≈60 % down from the top.
   - Draw the closed line flat across the middle, with its ends sweeping down to the corners (the s1 arch) or a very slight sag (s3). Hide the lower lashes in the closed state.
   - Keep the upper-lid crease visible.
   - Partial weights must look right too: at 0.5, the upper lid should be ≈30 % down and the lower lid ≈18 % up, so a tracked half-blink reads as a squint and not as a droop.
2. **Brow follow on blink.** Drive `Fcl_BRW_*` down by **≈25 % of H** whenever the blink weight is above 0.6, ramping linearly. Apply it per side so winks only pull one brow.
3. **`mouthLeft`/`mouthRight`.**
   - Translate **≈6 mm (24 % of W)** instead of 4 mm (16 %).
   - Narrow the mouth ≈15–20 % toward that side.
   - **Raise that corner ≈3 mm (12 % of W)**.
   - Optionally add a 1.3–1.5× tracking gain, because webcam values rarely reach 1.0.
4. **Asymmetric smiles and smirks.** `mouthSmileLeft/Right` should each lift only their own corner, by about 3–4 mm (12–15 % of W), and pull it out about 1 mm. `mouthFrownLeft/Right` should drop each corner by about 2 mm. Never let a closed mouth rest perfectly straight: give the neutral pose a slight smile curve.
5. **Brows.**
   - `browDownLeft/Right`: lower ≈25 % of H and slant the inner end down.
   - `browInnerUp`: raise the inner ends ≈30 % of H.
   - `browOuterUpLeft/Right`: raise ≈20 %.
   - Keep the left and right sides independent (s2 at 4.5 s and 13.7 s).
6. **Squint and joy eyes.**
   - `eyeSquintLeft/Right`: lower lid up ≈30–40 % of H, bowed into a crescent, with `cheekSquint` raising the cheek.
   - VRM `happy`/`joy`: ∩ arcs at mid-height.
   - `eyeWide`: upper lid up ≈15 %.
7. **Gaze-coupled lids.**
   - Blend in `eyeLookUp` → upper lid +12–15 % H plus a little brow up.
   - `eyeLookDown` → upper lid −15–20 % H.
   - `eyeLookOut/In` → lower lid −10 %.
   - Optional: squash the iris horizontally ≈20–30 % at extreme side gaze.
8. **Vowel visemes as distinct shapes.**

   | Viseme | Shape |
   |---|---|
   | `aa` | wide bowl: flat upper lip with a teeth strip, round bottom |
   | `oh` | about 50 % of W wide and taller than wide |
   | `ou` | small round, about 35 % of W |
   | `ee` | wide and flat |
   | `ih` | flat slit with teeth |

   Add a pout shape (pursed, with a center notch). Visemes should snap in 1–2 frames rather than lerping slowly.
9. **Blink timing**, if you animate auto-blinks: close in about 40–60 ms, hold 60–100 ms, open over 100–170 ms with an ease-out. Sometimes reopen to a 60 % half-lid and hold ≈150 ms (the s5 "sleepy" reopen). Add a small head dip (2–3°) on some blinks.
10. **Motion polish.**
    - Couple head roll (10–20°) to winks, laughs and smirks.
    - Dip the head and raise the shoulders on laughs.
    - Add spring bones on the ponytail/chignon with ≈0.2–0.3 s lag and ≈0.5 s settle.
    - Add optional sweat-drop and blush toggles as expression shapes.

## Blockers
- Some YouTube downloads returned HTTP 403 even with alternate player clients: the Live2D JUKU blink tutorial `ewkcJDcJZYI`, `lQxHD_chlwI` and `6pa8leI8vMs`. Other short videos downloaded fine.
- Other blink candidates were not usable. `N9XzCfmuT9M` (Live2D showcase) only has fast smile-closes mixed with head motion, so it was not measurable. `K91eFZiqeIE`, `cz6r4FeetNI` and `sF0RcDT0YsM` were off-target or too small.
