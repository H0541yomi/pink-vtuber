# Blink study (motion reference only)

Frame times use 60 fps (1 frame = 16.7 ms). Strip labels: `#frame` and ms from the first frame of that strip.

## Sources

| Id | Clip | Type | Frame rate (verified) |
|---|---|---|---|
| Biboo | https://www.youtube.com/watch?v=-ASGOqc3YXs "Koseki Bijou - Face Tracking Showcase" (hololive 3D). Frame n = n/60 s from clip start. | 3D, 1280x720 | 60 fps, no duplicate frames |
| Finny | https://www.youtube.com/watch?v=PE0OBmuN9FE "Live2D Showcase - Finny (v.2.0)". Frame n = 3.0 s + n/60 s. | Live2D, 1280x720 | 60 fps, no duplicate frames |

Two other 60 fps showcases (Tele, Shoto) were rejected: they are 30 fps content in a 60 fps container, and the face is small.

## Blinks measured

| Strip | Source | Time | Last open → blink → open | Closing | Fully closed | Opening | Total |
|---|---|---|---|---|---|---|---|
| `blink_strip_1.png` | Biboo | #682–#690 (11.37 s) | #682 open; #683 ~25% open; #684–687 closed; #688 ~25%; #689 ~80%; #690 ~95% | 2 fr, 33 ms (the lid drops ~75% in the first frame) | 4 fr, 67 ms | 3 fr, 50 ms | ~8 fr, ~133 ms |
| `blink_strip_2.png` | Biboo | #703–#711 (11.73 s) | #704 ~25%; #705–708 closed; #709 ~30%; #710 ~65%; #711 open | 2 fr, 33 ms | 4 fr, 67 ms | 3 fr, 50 ms | ~8 fr, ~133 ms |
| `blink_strip_3.png` | Finny | #101–#124 (4.68–5.08 s) | iris pixels disappear #104–#115, back at #116 | ~4–5 fr, ~75 ms | ~11 fr, ~180 ms (thin slit, not a line) | ~9 fr, ~150 ms (slow start) | ~24 fr, ~400 ms |
| `blink_strip_4.png` | Finny | #177–#189 (5.95–6.2 s) | iris count 879 (#178) → 248 → 0 (#180–184), back at #185 | 4 fr, 67 ms | 4 fr, 67 ms | ~5 fr, ~83 ms | ~13 fr, ~217 ms |

- The two Biboo blinks have identical timing, so they are probably auto-blink or one canned curve.
- Finny's blink A is a long, sleepy blink. Treat it as a slow variant, not the default.
- **Default to copy:** about 130–200 ms total, close ≈ 2–4 frames, hold ≈ 4 frames, open ≈ 3–5 frames at 60 fps.

## Observations

1. **Upper lid.** It moves down almost straight. The open arch flattens, so the half-closed lid is a flat or slightly sagging line, and it does not bulge upward (Biboo #683/#688; Finny #179–181). Most of the eye height is crossed in 1–2 frames.
2. **Lower lid.**
   - Biboo: essentially static (≲10% of eye height; the lower lash/crescent barely moves).
   - Finny: the lower rim rises visibly, roughly 20–25% of eye height, so the slit meets slightly above the original lower lid. Uncertain: Finny's camera pans and the head is tilted.
   - Overall the upper lid does ≥75% of the work.
3. **Which part closes first.** There is no clear lateral wipe. In both clips the lid line stays roughly parallel and drops as a whole, with the middle leading slightly in Finny. Uncertain: I could not separate the inner-corner and outer-corner timing at this resolution.
4. **Iris.** It is covered from the top by the lid. It is not squashed. In Biboo's half-closed frames only the lower crescent of the iris (with its cyan and pink highlights) shows, at the same size and position. Pupil and highlight are cut off, never scaled.
5. **Closed shape.**
   - Biboo: a thick, nearly flat lash line, tilted slightly up toward the outer corner. The lashes form this line, with a small outer flick. It sits at the old lower-lid level. Faint crease lines appear in the lid skin above it only while closed.
   - Finny: a thin dark line with a slight downward arc (smile-shaped), a thin slit rather than a hairline, with the lashes bunched along it.
   - Neither shows an upward arc.
6. **Easing.** Close is fast and open is slower. Biboo is 2 frames close vs 3 open; Finny B is 4 vs 5; Finny A is 5 vs 9. The first frame of the close covers most of the distance, and the open eases out, with the last 10–20% slow.
7. **Anticipation (uncertain).** In Biboo blink 1, #682 (the frame before the drop) looks slightly wider than the earlier open frames, with a darker iris. It may be a shader or tracking artifact, so do not rely on it.
8. **Brows and face.** No visible eyebrow or mouth motion during any blink in either clip. Biboo's brow is hidden by hair. Finny's brow line and mouth stay put, apart from camera motion. Uncertain: head motion and camera pans make small facial shifts hard to isolate.

## Caveats

- Eye openness was read by eye from the strips, plus iris-colour pixel counts for Finny. Percent-open values are ±15%.
- Biboo's eye is only ~35 px wide at 720p, and her other eye is hidden by hair.
- Both are showcase reels, so the blinks may be tracked from a performer rather than hand-authored.

## Owner direction (2026-12-09)

The lower lid also rises to meet the upper lid; the upper lid does not travel all the way down by itself. For step 5,
close with both lids: the upper lid does most of the travel (about two thirds) and the lower lid rises about one third,
so the closed line sits above the open eye's lower lid (closer to Finny than to Biboo). Keep the closed line flat or
slightly smile-shaped, never an upward arc.
