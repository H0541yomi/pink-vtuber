# Pink Claw-Clip Girl: free VTuber avatar

idk man all the stuff below is AI generated slop, just look at the video and ask your model to set it up if you want

I also posted this for anyone who wants to copy my workflow

Full-body anime VTuber model: sakura-pink half-up hair in a claw clip, aqua eyes, white puffer jacket, cream cardigan, black mini skirt. Built in VRoid Studio, finished in Blender with Python scripts. 1.58 m, 63k triangles, hair + skirt physics, 52 ARKit blendshapes, 29 hand gestures.

**License: CC0.** Free for everyone. Use, edit, stream, sell, redistribute. No credit needed.

![hero](out/renders/hero.png)

![showcase](out/showcase.gif)

24 s showcase: wave, giggle, wink, spin with hair physics, hand heart, cat paws. [Full quality mp4](out/showcase.mp4).

## Use the model

1. Download a file from `out/`:
   - `pink_vtuber.vrm`: VRM 1.0. For VNyan, Warudo, VMagicMirror, XR Animator, three-vrm.
   - `pink_vtuber_vrm0.vrm`: VRM 0.x. For VSeeFace and older apps.
2. Load it in your tracking app. Webcam face tracking works through the 52 ARKit blendshapes ("Perfect Sync").
3. Optional: `out/hand_poses/*.vrma` are 29 hand gestures (see `docs/hand_poses.md`). `out/showcase.mp4` shows what she can do.

## Edit the model

Open `out/pink_vtuber.blend` in Blender 5.3 with the [VRM add-on](https://vrm-addon-for-blender.info/en/). Export with File > Export > VRM.

## Try it in a browser

Needs Node and pnpm. Face tracking via webcam.

```sh
cd demo
pnpm install
pnpm dev
```

Open the URL it prints. Sliders for every expression, webcam toggle for tracking.

## Run the build scripts (reference)

Scripts in `tools/` are Blender Python (`blender -b file.blend -P tools/script.py -- args`). The build order and exact commands are in `docs/DETAILS.md` ("Rebuild"). Intermediate files are not included, so treat them as a recipe, not a one-command rebuild.

## Learnings

Start with `docs/RETROSPECTIVE.md`: what worked, what broke in the webcam test, and what to change next time. Other docs:

| File | Content |
|---|---|
| `docs/DETAILS.md` | Full rig spec, checks, known limitations |
| `docs/RETROSPECTIVE.md` | Lessons and next-model changes |
| `docs/HANDOFF.md` | The step-by-step process followed |
| `docs/log.md` | Every build round and its arguments |
| `docs/hair_flow.md`, `docs/hand_poses.md`, `docs/s5_retro/`, `docs/blink_study/` | Topic notes (hair, hands, expressions, blinking) |
| `benchmark/` | Which commercial models were studied for look and why (no files included) |
