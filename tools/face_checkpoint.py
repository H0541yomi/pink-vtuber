"""Render and package a read-only face checkpoint from a Blender model.

Run with system Python, which needs Pillow already installed:
python3 -I v3/tools/face_checkpoint.py INPUT.blend OUTPUT_DIRECTORY

The tool invokes background Blender with a failing Python exit code, writes all
evidence below the output directory, and never saves the input Blender file.
"""

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys

try:
    import bpy
except ModuleNotFoundError:
    bpy = None


EXPRESSION_NAMES = (
    ("A", "aa"), ("I", "ih"), ("U", "ou"), ("E", "ee"), ("O", "oh"),
    ("happy", "happy"), ("sad", "sad"), ("angry", "angry"),
    ("relaxed", "relaxed"), ("surprised", "surprised"),
    ("blink", "blink"), ("blink_left", "blink_left"), ("blink_right", "blink_right"),
)
LIGHT_DIRECTIONS = (
    ("front", (0, -1, 0.7)), ("front_left", (0.71, -0.71, 0.7)),
    ("left", (1, 0, 0.7)), ("back_left", (0.71, 0.71, 0.7)),
    ("back", (0, 1, 0.7)), ("back_right", (-0.71, 0.71, 0.7)),
    ("right", (-1, 0, 0.7)), ("front_right", (-0.71, -0.71, 0.7)),
)
CHECK_WEIGHTS = (0.0, 0.25, 0.5, 0.75, 1.0)


def file_digest(path):
    """Return the source digest so a checkpoint records exactly which file it reviewed."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def reset_expressions():
    """Clear every shape key so each checkpoint starts from the same neutral shape."""
    for object_value in bpy.data.objects:
        if object_value.type == "MESH" and object_value.data.shape_keys:
            for key in object_value.data.shape_keys.key_blocks:
                key.value = 0.0


def expression_bindings(rig, name):
    """Resolve the actual VRM preset bindings rather than guessing shape key names."""
    preset = getattr(rig.data.vrm_addon_extension.vrm1.expressions.preset, name)
    result = []
    for binding in preset.morph_target_binds:
        object_value = bpy.data.objects[binding.node.mesh_object_name]
        key = object_value.data.shape_keys.key_blocks[binding.index]
        result.append((object_value, key, float(binding.weight)))
    return result


def set_expression(bindings, weight, reset=True):
    """Apply one preset at a fractional strength while retaining its configured weights."""
    if reset:
        reset_expressions()
    for object_value, key, binding_weight in bindings:
        key.value = min(1.0, key.value + weight * binding_weight)
    bpy.context.view_layer.update()


def configure_scene(size):
    """Match the existing render.py face camera and one-sun benchmark setup."""
    from mathutils import Vector

    scene = bpy.context.scene
    dependency_graph = bpy.context.evaluated_depsgraph_get()
    corners = []
    for object_value in bpy.data.objects:
        if object_value.type != "MESH" or object_value.hide_render or object_value.name.startswith("_"):
            continue
        evaluated = object_value.evaluated_get(dependency_graph)
        corners.extend(evaluated.matrix_world @ Vector(corner) for corner in evaluated.bound_box)
    low = Vector(tuple(min(point[axis] for point in corners) for axis in range(3)))
    high = Vector(tuple(max(point[axis] for point in corners) for axis in range(3)))
    center = (low + high) / 2
    height = high.z - low.z
    target = Vector((center.x, center.y, high.z - min(height * 0.088, 0.15)))
    camera = bpy.data.objects.new("_FaceCheckpointCamera", bpy.data.cameras.new("_FaceCheckpointCamera"))
    scene.collection.objects.link(camera)
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 0.34
    camera.data.clip_start = 0.01
    camera.data.clip_end = 100
    scene.camera = camera
    for object_value in scene.objects:
        if object_value.type == "LIGHT":
            object_value.hide_render = True
    sunlight = bpy.data.objects.new("_FaceCheckpointSun", bpy.data.lights.new("_FaceCheckpointSun", "SUN"))
    scene.collection.objects.link(sunlight)
    sunlight.data.energy = 3.0
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = size
    scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "Standard"
    return camera, sunlight, target, height


def point_camera(camera, target, direction):
    """Place the camera at a fixed distance while retaining the same face framing."""
    from mathutils import Vector

    camera.location = target + Vector(direction).normalized() * 10
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()


def point_sun(sunlight, direction):
    """Set the sun direction using the same convention as the eight-light benchmark."""
    from mathutils import Vector

    sunlight.rotation_euler = (-Vector(direction)).to_track_quat("-Z", "Y").to_euler()


def render_image(path):
    """Render a PNG evidence frame without changing or saving the source model."""
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def export_face_textures(face, output_directory):
    """Copy face base textures and skin normal textures for a direct stroke inspection."""
    texture_directory = output_directory / "textures"
    texture_directory.mkdir(exist_ok=True)
    result = []
    for material_index, material in enumerate(face.data.materials):
        for node in material.node_tree.nodes:
            if node.type != "TEX_IMAGE" or node.image is None:
                continue
            if "BaseColorTexture" not in node.name and not ("SKIN" in material.name and "NormalTexture" in node.name):
                continue
            kind = "base" if "BaseColorTexture" in node.name else "normal"
            filename = f"material_{material_index:02d}_{kind}.png"
            copied_image = node.image.copy()
            copied_image.filepath_raw = str(texture_directory / filename)
            copied_image.file_format = "PNG"
            copied_image.save()
            bpy.data.images.remove(copied_image)
            result.append({"material": material.name, "image": node.image.name, "kind": kind,
                           "file": f"textures/{filename}"})
    return result


def make_emission_material(name, colour):
    """Create a flat mask material for counting exposed eye surfaces."""
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    material.node_tree.nodes.clear()
    emission = material.node_tree.nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = (*colour, 1.0)
    output = material.node_tree.nodes.new("ShaderNodeOutputMaterial")
    material.node_tree.links.new(emission.outputs["Emission"], output.inputs["Surface"])
    return material


def eye_visibility_masks(face, rig, camera, target, output_directory):
    """Measure open eye pixels for blink and smile at the five required strengths."""
    import numpy

    scene = bpy.context.scene
    originals = list(face.data.materials)
    mask_materials = {
        "EyeWhite": make_emission_material("_CheckpointWhiteMask", (0, 1, 0)),
        "EyeIris": make_emission_material("_CheckpointIrisMask", (0, 0, 1)),
        "EyeHighlight": make_emission_material("_CheckpointHighlightMask", (0, 0, 1)),
    }
    for slot, original in zip(face.material_slots, originals):
        for name, material in mask_materials.items():
            if name in original.name:
                slot.material = material
                break
    point_camera(camera, target, (0, -1, 0))
    extents = None
    measurements = []
    for preset_name in ("blink", "blink_left", "blink_right", "happy"):
        bindings = expression_bindings(rig, preset_name)
        for weight in CHECK_WEIGHTS:
            set_expression(bindings, weight)
            path = output_directory / "masks" / f"{preset_name}_{round(weight * 100):03d}.png"
            render_image(path)
            rendered = bpy.data.images.load(str(path), check_existing=False)
            width, height = rendered.size
            pixels = numpy.array(rendered.pixels[:], dtype=numpy.float32).reshape(height, width, 4)[::-1, :, :3]
            bpy.data.images.remove(rendered)
            visible = ((pixels[:, :, 1] > 0.8) | (pixels[:, :, 2] > 0.8)) & (pixels[:, :, 0] < 0.3)
            if extents is None:
                extents = {}
                for name, first, last in (("right", 0, width // 2), ("left", width // 2, width)):
                    columns = numpy.flatnonzero(visible[:, first:last].any(axis=0)) + first
                    if not len(columns):
                        raise RuntimeError(f"No visible eye pixels found for the {name} eye")
                    extents[name] = (int(columns.min()), int(columns.max()))
            frame = {"preset": preset_name, "weight": weight, "file": str(path.relative_to(output_directory))}
            for name, (first, last) in extents.items():
                third = (last - first + 1) / 3
                outside = slice(first, int(first + third)) if name == "right" else slice(int(last - third) + 1, last + 1)
                inside = slice(int(last - third) + 1, last + 1) if name == "right" else slice(first, int(first + third))
                frame[name] = {"inner": int(visible[:, inside].sum()), "outer": int(visible[:, outside].sum()),
                               "total": int(visible[:, first:last + 1].sum())}
            measurements.append(frame)
    failures = []
    for preset_name in ("blink", "blink_left", "blink_right", "happy"):
        frames = [frame for frame in measurements if frame["preset"] == preset_name]
        sides = ("left",) if preset_name == "blink_left" else (("right",) if preset_name == "blink_right" else ("left", "right"))
        for frame in frames:
            for name in sides:
                if 0 < frame["weight"] < 1 and frame[name]["inner"] == 0 and frame[name]["outer"] > 0:
                    failures.append(f"{preset_name} {frame['weight']}: {name} inner corner closes first")
                if frame["weight"] == 1 and frame[name]["total"] > 0.005 * frames[0][name]["total"]:
                    failures.append(f"{preset_name} 1.0: {name} leaves visible eye pixels")
    for slot, original in zip(face.material_slots, originals):
        slot.material = original
    reset_expressions()
    return {"method": "Original blink_check.py emission-mask thresholds; 0.5% maximum closed/open area.",
            "resolution": [scene.render.resolution_x, scene.render.resolution_y],
            "frames": measurements, "failures": failures}


def render_skin_only(face, output_directory):
    """Hide eye, brow and mouth feature materials to expose strokes baked into skin."""
    originals = list(face.data.materials)
    transparent = bpy.data.materials.new("_CheckpointTransparent")
    transparent.use_nodes = True
    transparent.node_tree.nodes.clear()
    shader = transparent.node_tree.nodes.new("ShaderNodeBsdfTransparent")
    output = transparent.node_tree.nodes.new("ShaderNodeOutputMaterial")
    transparent.node_tree.links.new(shader.outputs["BSDF"], output.inputs["Surface"])
    for slot, original in zip(face.material_slots, originals):
        if "SKIN" not in original.name:
            slot.material = transparent
    render_image(output_directory / "skin_only.png")
    for slot, original in zip(face.material_slots, originals):
        slot.material = original


def render_checkpoint(arguments):
    """Generate the model views, expression samples, eye masks and a machine-readable manifest."""
    source_path = Path(arguments.source).resolve()
    output_directory = Path(arguments.output).resolve()
    output_directory.mkdir(parents=True, exist_ok=True)
    if Path(bpy.data.filepath).resolve() != source_path:
        bpy.ops.wm.open_mainfile(filepath=str(source_path))
    source_digest = file_digest(source_path)
    reset_expressions()
    rig = next(object_value for object_value in bpy.data.objects if object_value.type == "ARMATURE")
    face = bpy.data.objects["Face"]
    camera, sunlight, target, height = configure_scene(arguments.size)
    neutral_sun = (-0.45, -1.0, 0.75)
    point_sun(sunlight, neutral_sun)
    textures = export_face_textures(face, output_directory)
    scene = bpy.context.scene
    scene.render.resolution_x = 1000
    scene.render.resolution_y = 1000
    for name, direction in (("face", (0, -1, 0)), ("facethree", (0.6, -1, 0.05)), ("faceside", (1, 0, 0))):
        point_camera(camera, target, direction)
        render_image(output_directory / "looks" / f"{name}.png")
    point_camera(camera, target, (0.6, -1, 0.05))
    for name, direction in LIGHT_DIRECTIONS:
        point_sun(sunlight, direction)
        render_image(output_directory / "lights" / f"{name}.png")
    point_sun(sunlight, neutral_sun)
    scene.render.resolution_x = arguments.size
    scene.render.resolution_y = arguments.size
    for frame_number in range(72):
        angle = math.radians(frame_number * 5)
        point_camera(camera, target, (math.sin(angle), -math.cos(angle), 0))
        render_image(output_directory / "turntable" / f"{frame_number:04d}.png")
    expression_manifest = []
    for label, preset_name in EXPRESSION_NAMES:
        bindings = expression_bindings(rig, preset_name)
        if not bindings:
            raise RuntimeError(f"Preset has no morph bindings: {preset_name}")
        expression_manifest.append({"label": label, "preset": preset_name,
                                    "bindings": [{"object": object_value.name, "key": key.name, "weight": binding_weight}
                                                 for object_value, key, binding_weight in bindings]})
        for sample_number in range(9):
            weight = sample_number / 8
            set_expression(bindings, weight)
            point_camera(camera, target, (0, -1, 0))
            render_image(output_directory / "expressions" / f"{label}_{sample_number:02d}_front.png")
            if sample_number % 2 == 0:
                point_camera(camera, target, (0.6, -1, 0.05))
                render_image(output_directory / "expressions" / f"{label}_{sample_number:02d}_three.png")
        print(f"CHECKPOINT expression {label}", flush=True)
    mixed = []
    for label, preset_name in EXPRESSION_NAMES[:5]:
        set_expression(expression_bindings(rig, "happy"), 0.5)
        set_expression(expression_bindings(rig, preset_name), 0.5, reset=False)
        point_camera(camera, target, (0.6, -1, 0.05))
        filename = f"mixed/happy_050_{label}_050.png"
        render_image(output_directory / filename)
        mixed.append({"happy": 0.5, "mouth": label, "weight": 0.5, "file": filename})
    point_sun(sunlight, (0, -1, 0.7))
    masks = eye_visibility_masks(face, rig, camera, target, output_directory)
    reset_expressions()
    render_skin_only(face, output_directory)
    if source_digest != file_digest(source_path):
        raise RuntimeError("Source file changed while the checkpoint was running")
    manifest = {
        "source": str(source_path), "source_sha256": source_digest,
        "source_saved_or_modified": False, "gate_status": "not_approved",
        "blender_version": bpy.app.version_string,
        "render": {"engine": scene.render.engine, "view_transform": scene.view_settings.view_transform,
                   "sun_energy": 3.0, "camera_orthographic_scale_m": 0.34,
                   "camera_target_m": list(target), "model_height_m": height,
                   "light_views": [name for name, direction in LIGHT_DIRECTIONS],
                   "benchmark_camera_and_lights": "v3/tools/render.py and v3/tools/light_test.sh"},
        "expressions": expression_manifest, "expression_weights": [number / 8 for number in range(9)],
        "three_quarter_weights": list(CHECK_WEIGHTS), "mixed_expressions": mixed,
        "textures": textures, "eye_visibility": masks,
        "review": {"status": "requires_visual_review_and_owner_checkpoint",
                   "reference_drawings_read": False, "face_fit_scores_read": False,
                   "limitations": ["Mask test detects exposed eye materials, not every possible surface intersection.",
                                   "Mouth and skin feature counts require the contact sheets and texture inspection.",
                                   "This face checkpoint does not approve the complete Step 3 gate."]},
    }
    (output_directory / "review.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print("CHECKPOINT renders complete", flush=True)


def make_sheet(entries, destination, columns=5, tile_size=280):
    """Build a labeled contact sheet from evidence images without modifying those images."""
    from PIL import Image, ImageDraw, ImageFont

    padding = 12
    header = 30
    rows = math.ceil(len(entries) / columns)
    sheet = Image.new("RGB", (columns * (tile_size + padding) + padding,
                              rows * (tile_size + header + padding) + padding), "white")
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 18)
    except OSError:
        font = ImageFont.load_default()
    for number, (label, path) in enumerate(entries):
        image = Image.open(path).convert("RGBA")
        background = Image.new("RGBA", image.size, "white")
        background.alpha_composite(image)
        thumbnail = background.convert("RGB")
        thumbnail.thumbnail((tile_size, tile_size), Image.Resampling.LANCZOS)
        column = number % columns
        row = number // columns
        left = padding + column * (tile_size + padding)
        top = padding + row * (tile_size + header + padding)
        draw.text((left, top + 3), label, font=font, fill=(20, 20, 20))
        sheet.paste(thumbnail, (left + (tile_size - thumbnail.width) // 2,
                               top + header + (tile_size - thumbnail.height) // 2))
    sheet.save(destination)


def make_expression_video(output_directory):
    """Create a labeled expression movie using actual rendered interpolation samples."""
    from PIL import Image, ImageDraw, ImageFont

    movie_directory = output_directory / "expression_video_frames"
    movie_directory.mkdir(exist_ok=True)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 28)
    except OSError:
        font = ImageFont.load_default()
    frame_number = 0
    for label, preset_name in EXPRESSION_NAMES:
        samples = [0, 0, *range(1, 9), 8, 8, *range(7, -1, -1)]
        for sample_number in samples:
            original = Image.open(output_directory / "expressions" / f"{label}_{sample_number:02d}_front.png").convert("RGB")
            frame = Image.new("RGB", (original.width, original.height + 54), "white")
            frame.paste(original, (0, 54))
            ImageDraw.Draw(frame).text((20, 12), f"{label}   {sample_number / 8:.0%}", fill=(20, 20, 20), font=font)
            frame.save(movie_directory / f"{frame_number:04d}.png")
            frame_number += 1
    encode_video(movie_directory, output_directory / "expressions.mp4", 12)


def encode_video(frame_directory, destination, frames_per_second):
    """Encode evidence frames as broadly compatible H.264 video using installed ffmpeg."""
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-framerate", str(frames_per_second),
                    "-i", str(frame_directory / "%04d.png"), "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", str(destination)], check=True)


def package_checkpoint(arguments):
    """Create videos and labeled sheets, and link the existing benchmark evidence."""
    output_directory = Path(arguments.output).resolve()
    benchmark_directory = Path(arguments.benchmarks).resolve()
    encode_video(output_directory / "turntable", output_directory / "turntable.mp4", 12)
    make_expression_video(output_directory)
    make_sheet([(f"yaw {number * 5} degrees", output_directory / "turntable" / f"{number:04d}.png")
                for number in range(0, 72, 6)], output_directory / "turntable.png", columns=4, tile_size=320)
    for group, expressions in (("mouths", EXPRESSION_NAMES[:5]), ("emotions", EXPRESSION_NAMES[5:10]),
                               ("blinks", EXPRESSION_NAMES[10:])):
        for view in ("front", "three"):
            make_sheet([(f"{label} {number / 8:.0%}", output_directory / "expressions" / f"{label}_{number:02d}_{view}.png")
                        for label, preset_name in expressions for number in range(0, 9, 2)],
                       output_directory / f"{group}_{view}.png", tile_size=260)
    make_sheet([(name, output_directory / "lights" / f"{name}.png") for name, direction in LIGHT_DIRECTIONS],
               output_directory / "eight_light.png", columns=4, tile_size=400)
    make_sheet([(f"happy 50% + {label} 50%", output_directory / "mixed" / f"happy_050_{label}_050.png")
                for label, preset_name in EXPRESSION_NAMES[:5]], output_directory / "mixed.png", tile_size=320)
    comparison_entries = []
    for name, direction in LIGHT_DIRECTIONS:
        comparison_entries.append((f"Current / {name}", output_directory / "lights" / f"{name}.png"))
        for benchmark_name in ("base_female", "avatar_sample_e", "twist_sample"):
            path = benchmark_directory / benchmark_name / "tiles" / f"light_{name}.png"
            if path.exists():
                comparison_entries.append((f"{benchmark_name} / {name}", path))
    make_sheet(comparison_entries, output_directory / "light_comparison.png", columns=4, tile_size=320)
    manifest_path = output_directory / "review.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["artifacts"] = {"turntable_video": "turntable.mp4", "expression_video": "expressions.mp4",
                             "turntable_sheet": "turntable.png", "light_sheet": "eight_light.png",
                             "light_comparison": "light_comparison.png", "benchmark_root": str(benchmark_directory),
                             "expression_sheets": [f"{group}_{view}.png" for group in ("mouths", "emotions", "blinks")
                                                   for view in ("front", "three")]}
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"CHECKPOINT packaged {output_directory}", flush=True)


def main():
    """Launch background Blender, then package the checkpoint with installed local tools."""
    argument_values = sys.argv[sys.argv.index("--") + 1:] if bpy is not None else sys.argv[1:]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("output")
    parser.add_argument("--blender", default="/Applications/Blender.app/Contents/MacOS/Blender")
    parser.add_argument("--size", type=int, default=720)
    parser.add_argument("--benchmarks", default="v3/benchmark/renders")
    parser.add_argument("--package-only", action="store_true")
    arguments = parser.parse_args(argument_values)
    if bpy is not None:
        render_checkpoint(arguments)
        return
    if arguments.size % 2:
        parser.error("Video frame size must be even")
    output_directory = Path(arguments.output).resolve()
    output_directory.mkdir(parents=True, exist_ok=True)
    if not arguments.package_only:
        command = [arguments.blender, "-b", str(Path(arguments.source).resolve()), "--python-exit-code", "1",
                   "-P", str(Path(__file__).resolve()), "--", str(Path(arguments.source).resolve()),
                   str(output_directory), "--size", str(arguments.size)]
        with (output_directory / "render.log").open("w") as logfile:
            process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for line in process.stdout:
                logfile.write(line)
                if "CHECKPOINT" in line or "Error" in line or "Traceback" in line:
                    print(line.rstrip(), flush=True)
            result = process.wait()
        if result:
            raise SystemExit(f"Blender failed ({result}); see {output_directory / 'render.log'}")
    package_checkpoint(arguments)


if __name__ == "__main__":
    main()
