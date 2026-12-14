# LOOK.md: what professional anime avatars do

Sources: `SOURCES.md`. Free VRoid models rendered with our own tools (`v3/tools/light_test.sh`: look views and
the eight-light face test, EEVEE + MToon, one sun). Booth product images (Manuka, Kikyo, Shinano, Karin) for the
current paid-avatar finish. Numbers from `v3/tools/measure_mesh.py` (rest pose, world space).

## Measured on the free VRoid models (our render setup)

| Model | Body tris / pieces | Face tris / pieces | Hair tris / pieces | Total |
|---|---|---|---|---|
| AvatarSample_E | 11,880 / 80 | 3,150 / 52 | 11,676 / 213 | 26,706 |
| Base_Female | 11,646 / 179 | 3,158 / 34 | (none) | 14,804 |
| Twist sample | 12,814 / 108 | 7,056 / 32 | 16,600 / 152 | 36,470 |
| **v2 (ours, for contrast)** | 5,528 / 43 (+ outfit 36,770 / 73) | 9,534 / 73 | 31,092 / 82 | 82,924 |

Roughness (vertex offset from its neighbours' average along the normal, divided by the mean edge length):

| Model | Body p90 / p99 | Face p90 / p99 | Hair p90 / p99 |
|---|---|---|---|
| AvatarSample_E | 0.251 / 0.427 | 0.262 / 0.630 | 0.496 / 0.771 |
| Base_Female | 0.251 / 0.407 | 0.264 / 0.601 | — |
| Twist sample | 0.221 / 0.387 | 0.160 / 0.430 | 0.469 / 0.518 |
| **v2 (ours)** | **0.398 / 0.728** | 0.169 / 0.420 | 0.397 / 0.641 |

v2's body was 60–80% rougher than any benchmark body; its face and hair were inside the benchmark range.

### Thresholds for v3 (common-sense check, "Smoothness")

- Body skin and garments: p90 ≤ 0.26, p99 ≤ 0.45 (benchmark bodies, which include their clothes, top out at 0.251 / 0.427).
- Face: p90 ≤ 0.27, p99 ≤ 0.65.
- Hair: p90 ≤ 0.50, p99 ≤ 0.78.
- And never higher after a shape change than before it.

### Pieces: the count is not the problem

VRoid hair is 152–213 separate pieces and still reads clean. What makes it clean: every strand is a smooth,
regular strip; strands overlap in coherent layers that follow one flow; all strands share one gradient texture;
outlines are thin. So the v3 rule is "smooth strips in coherent layers, one hair texture", not a piece limit.
v2's 82 pieces looked choppy because of projected pixels and bumpy fitted surfaces, not because of the count.

### Eight-light test: what the benchmark faces do

`renders/*/eight_light.png` (face three-quarter view, sun every 45° around the head at 35° elevation):

- **Front, front-left, back-left, back:** even. The whole face is in one tone (lit, or all shade colour when lit
  from behind). No shapes on the cheeks.
- **Side lights (left, right) and front-right:** one clean shade band on the far cheek, a notch from the nose, and
  a band along the jaw. Even the professional VRoid faces do this under MToon in Blender.
- **So the test fails** when our face shows shade shapes the benchmark faces do not show under the same light:
  any shape on the cheeks under front or front-left light, blobs or several islands on one cheek, a jagged
  lit/shade edge, or a jaw band under front light. Always render the benchmark sheet next to ours.

## Checklist (from all benchmarks)

Face

- [ ] The face takes light evenly under front and three-quarter light (eight-light test above).
- [ ] Cheeks are not convex: the roundness is in the outline (short, wide lower face, soft U from the front).
- [ ] Small nose: a tiny point or highlight, almost no geometry shading. Small mouth close to the nose.
- [ ] Blush is a soft gradient patch under the eyes, never a hard-edged shape.

Eyes (the biggest quality signal in every Booth image)

- [ ] Layered: eye white, iris with a vertical gradient (darker top, bright bottom), pupil, at least two
  highlights (one big, one small), upper lash line with a thick wing, thin lower lash line.
- [ ] Clean decals with crisp edges; no noise, no projected pixels.
- [ ] Lids, lashes and highlights move with the blink; the iris never pokes through closed lids.

Hair

- [ ] Smooth strips or clumps in coherent layers following one flow; tapered soft tips; a few thin flyaways.
- [ ] One gradient texture: darker roots and inner layer, lighter tips, an "angel ring" highlight band.
- [ ] Full, soft silhouette; the inner layer is darker than the outer layer, which gives depth.

Skin and body

- [ ] Warm, pinkish shade colour (not grey). Soft pink tint on knees, elbows and knuckles is common.
- [ ] Smooth surfaces: roughness inside the thresholds above.

Outfit

- [ ] Clean panels with modelled edges and folds; details (seams, buttons, zips) crisp and attached.
- [ ] Knit or quilting from broad modelled bands or a normal map, not many separate pieces.
- [ ] Layered garments never show the layer under them except where designed.

Rendering

- [ ] Outlines thin and continuous, coloured as a dark tint of the surface (dark brown on skin and hair), not
  pure black everywhere.
- [ ] Flat colours with soft gradients; no texture noise; no baked lighting or line fragments.

Rig and expressions (Booth avatars advertise these)

- [ ] 30+ facial expressions, including droopy/sharp eye variants; manga marks as overlays (VRoid and Booth
  models both do this).
- [ ] Full-body rig with fingers; poses in the product images (arms up, crouch, sitting) deform cleanly.

## Budget for v3

About 45,000 triangles: body and face about 15,000 (the VRoid base level), hair about 15,000 (the VRoid samples
use 11,700–16,600), outfit about 15,000. Raise only with a written reason in `v3/review/log.md`.
