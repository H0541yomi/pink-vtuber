"""Blink check for a VRoid export (HANDOFF sections 3 and 7): render the eyes at 0, 25, 50, 75 and 100 % of the
blink shape key, measure how much eye white and iris stays visible in the inner and outer third of each eye, and fail
when an in-between frame has the inner corner shut while the outer part is open, or the closed frame leaves a gap.

Run: Blender -b MODEL.blend --python-exit-code 1 -P v3/tools/blink_check.py -- OUT_PREFIX [--key=Fcl_EYE_Close]
Writes OUT_PREFIX.png (the frames as rendered, for the owner) and OUT_PREFIX.json (the areas).
"""
import json
import os
import sys

import bpy
import numpy as np

WEIGHTS = (0.0, 0.25, 0.5, 0.75, 1.0)
MASK_COLOURS = {"EyeWhite": (0.0, 1.0, 0.0), "EyeIris": (0.0, 0.0, 1.0), "EyeHighlight": (0.0, 0.0, 1.0)}


def material_points(obj, word):
    """World positions of the vertices of polygons whose material name contains word."""
    slots = {index for index, material in enumerate(obj.data.materials) if material and word in material.name}
    indices = {vertex for polygon in obj.data.polygons if polygon.material_index in slots for vertex in polygon.vertices}
    return [obj.matrix_world @ obj.data.vertices[index].co for index in indices]


def emission(name, colour):
    """A flat emission material, so a mask render shows the part in one exact colour."""
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    nodes.clear()
    light = nodes.new("ShaderNodeEmission")
    light.inputs["Color"].default_value = (*colour, 1.0)
    output = nodes.new("ShaderNodeOutputMaterial")
    material.node_tree.links.new(light.outputs["Emission"], output.inputs["Surface"])
    return material


def render(path):
    """Render the scene camera to path and return the pixels as an RGB array (rows from the top)."""
    scene = bpy.context.scene
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(path)
    width, height = image.size
    pixels = np.array(image.pixels[:], dtype=np.float32).reshape(height, width, 4)[::-1, :, :3]
    bpy.data.images.remove(image)
    return pixels


def main():
    """Render the blink frames, measure them and write the sheet and the numbers."""
    arguments = sys.argv[sys.argv.index("--") + 1:]
    prefix = arguments[0]
    key_name = next((argument.split("=", 1)[1] for argument in arguments if argument.startswith("--key=")),
                    "Fcl_EYE_Close")
    face = bpy.data.objects["Face"]
    key = face.data.shape_keys.key_blocks[key_name]
    whites = material_points(face, "EyeWhite")
    low_x, high_x = min(point.x for point in whites), max(point.x for point in whites)
    low_z, high_z = min(point.z for point in whites), max(point.z for point in whites)
    scene = bpy.context.scene
    size = 1.25 * (high_x - low_x)
    camera = bpy.data.objects.new("_BlinkCam", bpy.data.cameras.new("_BlinkCam"))
    scene.collection.objects.link(camera)
    camera.data.type, camera.data.ortho_scale = "ORTHO", size
    camera.location = (0.0, -5.0, (low_z + high_z) / 2)
    camera.rotation_euler = (1.5707963, 0.0, 0.0)
    sun = bpy.data.objects.new("_BlinkSun", bpy.data.lights.new("_BlinkSun", "SUN"))
    sun.data.energy = 3.0
    sun.rotation_euler = camera.rotation_euler
    scene.collection.objects.link(sun)
    scene.camera = camera
    engines = {item.identifier for item in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}
    scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engines else "BLENDER_EEVEE"
    scene.render.resolution_x, scene.render.resolution_y = 1000, 400
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "Standard"

    originals = [slot.material for slot in face.material_slots]
    masks = {word: emission(f"_Mask{word}", colour) for word, colour in MASK_COLOURS.items()}
    folder = os.path.dirname(os.path.abspath(prefix))
    frames, numbers = [], {"key": key_name, "frames": []}
    extents = None
    for weight in WEIGHTS:
        key.value = weight
        for slot, original in zip(face.material_slots, originals):
            slot.material = original
        frames.append(render(os.path.join(folder, "_blink_frame.png")))
        for slot, original in zip(face.material_slots, originals):
            word = next((word for word in MASK_COLOURS if original and word in original.name), None)
            if word:
                slot.material = masks[word]
        mask_pixels = render(os.path.join(folder, "_blink_mask.png"))
        visible = ((mask_pixels[:, :, 1] > 0.8) | (mask_pixels[:, :, 2] > 0.8)) & (mask_pixels[:, :, 0] < 0.3)
        if extents is None:  # eye extents from the open frame; the image centre is the face midline
            extents = {}
            for name, columns in (("right", range(0, 500)), ("left", range(500, 1000))):
                used = [column for column in columns if visible[:, column].any()]
                extents[name] = (min(used), max(used))
        frame = {"weight": weight}
        for name, (first, last) in extents.items():
            third = (last - first + 1) / 3
            outer_slice = slice(first, int(first + third)) if name == "right" else slice(int(last - third) + 1, last + 1)
            inner_slice = slice(int(last - third) + 1, last + 1) if name == "right" else slice(first, int(first + third))
            frame[name] = {"inner": int(visible[:, inner_slice].sum()), "outer": int(visible[:, outer_slice].sum()),
                           "total": int(visible[:, first:last + 1].sum())}
        numbers["frames"].append(frame)
    for slot, original in zip(face.material_slots, originals):
        slot.material = original
    key.value = 0.0
    for path in ("_blink_frame.png", "_blink_mask.png"):
        os.remove(os.path.join(folder, path))

    failures = []
    open_total = {name: numbers["frames"][0][name]["total"] for name in extents}
    for frame in numbers["frames"]:
        for name in extents:
            areas = frame[name]
            if 0 < frame["weight"] < 1 and areas["inner"] == 0 and areas["outer"] > 0:
                failures.append(f"{name} eye at {frame['weight']:.0%}: inner corner shut while the outer part is open")
            if frame["weight"] == 1 and areas["total"] > 0.005 * open_total[name]:
                failures.append(f"{name} eye at 100%: {areas['total']} px still open (gap)")
    numbers["failures"] = failures
    with open(f"{prefix}.json", "w") as handle:
        json.dump(numbers, handle, indent=1)

    sheet = np.concatenate(frames, axis=0)
    height, width = sheet.shape[:2]
    image = bpy.data.images.new("_BlinkSheet", width, height)
    rgba = np.concatenate([sheet, np.ones((height, width, 1), dtype=np.float32)], axis=2)[::-1]
    image.pixels[:] = rgba.ravel()
    image.filepath_raw, image.file_format = f"{prefix}.png", "PNG"
    image.save()
    for frame in numbers["frames"]:
        print("BLINK", f"{frame['weight']:.0%}",
              *(f"{name} inner {frame[name]['inner']} outer {frame[name]['outer']} total {frame[name]['total']}"
                for name in extents))
    print("BLINK RESULT", "FAIL: " + "; ".join(failures) if failures else "PASS")


main()
