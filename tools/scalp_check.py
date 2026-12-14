"""Check that the hair hides the scalp: real hair lies on the scalp in layers, so from behind and from the sides no
skin shows between strands above the ears. VRoid paints the scalp a darker pink, so a gap reads as a dark stripe
(hair35: the gathered strands sank into the skull and the side of the head looked striped).

Renders the assembled model flat (Workbench, one colour per object: hair pink, everything else white) from behind
and from both sides with orthographic cameras, and counts the white pixels above HAIRLINE_Z (the head's widest
point; EAR_TOP_Z from the sides) and behind FACE_Y (the side views see the face in front of that). Fails if more than SCALP_LIMIT of the head
area there shows.

Run: blender -b MODEL.blend --python-exit-code 1 -P v3/tools/scalp_check.py -- OUT_PREFIX
Writes OUT_PREFIX_back.png, OUT_PREFIX_left.png, OUT_PREFIX_right.png (visible scalp red) and prints one line.
"""
import math
import sys

import bpy
import numpy

HAIRLINE_Z = 1.47  # world z of the head's widest point; below it the neck and the hair's own fall take over
EAR_TOP_Z = 1.495  # world z of the ear tops: the side views count only above them (ears are skin, not scalp)
FACE_Y = 0.01  # world y; in the side views only the head behind this counts (the face and ear fronts are skin)
SCALP_LIMIT = 0.01  # share of the head area above HAIRLINE_Z that may show skin
FRAME = (0.0, 0.02, 1.55)  # world point the cameras look at
SCALE = 0.30  # metres across each render
PIXELS = 600  # render size
COVERS = ("Hair", "HairTwist", "ClawClip")  # objects drawn pink: hair and what sits on it; everything else is skin


def view(scene, camera, name, location, rotation, out_prefix):
    """Render one view and return (visible scalp pixels, head pixels above the hairline) after writing the
    marked image."""
    camera.location, camera.rotation_euler = location, rotation
    scene.render.filepath = f"{out_prefix}_{name}.png"
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(scene.render.filepath)
    pixels = numpy.array(image.pixels[:]).reshape(PIXELS, PIXELS, 4)[::-1]  # top row first
    bpy.data.images.remove(image)
    rows = numpy.arange(PIXELS)[:, None]
    columns = numpy.arange(PIXELS)[None, :]
    world_z = FRAME[2] + (PIXELS / 2 - rows) / PIXELS * SCALE
    across = (columns - PIXELS / 2) / PIXELS * SCALE  # metres right of the frame centre in the image
    area = numpy.broadcast_to(world_z > (HAIRLINE_Z if name == "back" else EAR_TOP_Z), (PIXELS, PIXELS)).copy()
    if name == "left":  # camera on her left (+x): her back (+y) is on the image right
        area &= FRAME[1] + across > FACE_Y
    elif name == "right":  # camera on her right (-x): her back is on the image left
        area &= FRAME[1] - across > FACE_Y
    drawn = pixels[..., 3] > 0.5
    white = drawn & (pixels[..., :3].min(axis=2) > 0.9)
    scalp = white & area
    head = drawn & area
    marked = pixels.copy()
    marked[scalp] = [1.0, 0.0, 0.0, 1.0]
    out = bpy.data.images.new(f"scalp_{name}", PIXELS, PIXELS, alpha=True)
    out.pixels.foreach_set(marked[::-1].ravel().astype(numpy.float32))
    out.filepath_raw = scene.render.filepath
    out.file_format = "PNG"
    out.save()
    return int(scalp.sum()), int(head.sum())


def main():
    """Colour the objects, render the three views, print the share of scalp showing and exit 1 over the limit."""
    out_prefix = sys.argv[sys.argv.index("--") + 1]
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "FLAT"
    scene.display.shading.color_type = "OBJECT"
    scene.render.film_transparent = True
    scene.render.resolution_x = scene.render.resolution_y = PIXELS
    scene.render.resolution_percentage = 100
    for obj in scene.objects:
        if obj.type == "MESH":
            obj.color = (1.0, 0.45, 0.65, 1.0) if obj.name in COVERS else (1.0, 1.0, 1.0, 1.0)
    camera_data = bpy.data.cameras.new("scalp_camera")
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = SCALE
    camera = bpy.data.objects.new("scalp_camera", camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    x, y, z = FRAME
    views = (("back", (x, y + 1.0, z), (math.pi / 2, 0.0, math.pi)),
             ("left", (x + 1.0, y, z), (math.pi / 2, 0.0, math.pi / 2)),
             ("right", (x - 1.0, y, z), (math.pi / 2, 0.0, -math.pi / 2)))
    scalp, head = 0, 0
    for name, location, rotation in views:
        shown, area = view(scene, camera, name, location, rotation, out_prefix)
        scalp, head = scalp + shown, head + area
        print(f"SCALP {name}: {shown} of {area} head pixels show skin ({100.0 * shown / max(area, 1):.2f} %)")
    share = scalp / max(head, 1)
    print(f"SCALP {'PASS' if share <= SCALP_LIMIT else 'FAIL'}: {100.0 * share:.2f} % of the head above z "
          f"{HAIRLINE_Z} shows skin (limit {100.0 * SCALP_LIMIT:.1f} %)")
    sys.exit(0 if share <= SCALP_LIMIT else 1)


main()
