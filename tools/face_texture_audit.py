"""Audit mouth texture placement and eye alpha without saving a modified model.

Run: Blender -b INPUT.blend --python-exit-code 1 -P v3/tools/face_texture_audit.py -- OUTPUT_DIRECTORY
"""

import json
from pathlib import Path
import sys

import bpy
import numpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import face_checkpoint


def mouth_stroke_audit(face):
    """Map dark mouth texels to surface points and measure their lip-boundary distance and motion."""
    mesh = face.data
    material_index = next(number for number, material in enumerate(mesh.materials) if "Face_00_SKIN" in material.name)
    material = mesh.materials[material_index]
    image = material.vrm_addon_extension.mtoon1.pbr_metallic_roughness.base_color_texture.index.source
    width, height = image.size
    pixels = numpy.array(image.pixels[:]).reshape(height, width, 4)
    rows, columns = numpy.indices((height, width))
    region = ((columns > 0.42 * width) & (columns < 0.58 * width) &
              (rows > 0.20 * height) & (rows < 0.28 * height))
    marked = region & (pixels[:, :, 1] < 0.7) & (pixels[:, :, 0] < 0.9)
    selected_rows, selected_columns = numpy.nonzero(marked)
    points = numpy.column_stack(((selected_columns + 0.5) / width, (selected_rows + 0.5) / height))
    mesh.calc_loop_triangles()
    texture_coordinates = mesh.uv_layers.active.data
    basis = numpy.array([face.matrix_world @ point.co for point in mesh.shape_keys.key_blocks["Basis"].data])
    mouth_open = numpy.array([face.matrix_world @ point.co for point in mesh.shape_keys.key_blocks["Fcl_MTH_A"].data])
    mapped = []
    deformed = []
    polygons = set()
    matched_texels = set()
    for triangle in mesh.loop_triangles:
        if triangle.material_index != material_index:
            continue
        corners = numpy.array([texture_coordinates[number].uv[:] for number in triangle.loops])
        if numpy.any(corners.max(axis=0) < points.min(axis=0)) or numpy.any(corners.min(axis=0) > points.max(axis=0)):
            continue
        first, second, third = corners
        denominator = ((second[1] - third[1]) * (first[0] - third[0]) +
                       (third[0] - second[0]) * (first[1] - third[1]))
        if abs(denominator) < 1e-12:
            continue
        first_weight = ((second[1] - third[1]) * (points[:, 0] - third[0]) +
                        (third[0] - second[0]) * (points[:, 1] - third[1])) / denominator
        second_weight = ((third[1] - first[1]) * (points[:, 0] - third[0]) +
                         (first[0] - third[0]) * (points[:, 1] - third[1])) / denominator
        weights = numpy.column_stack((first_weight, second_weight, 1 - first_weight - second_weight))
        selected = (weights >= -1e-8).all(axis=1)
        if selected.any():
            mapped.extend(weights[selected] @ basis[list(triangle.vertices)])
            deformed.extend(weights[selected] @ mouth_open[list(triangle.vertices)])
            matched_texels.update(numpy.flatnonzero(selected).tolist())
            polygons.add(int(triangle.polygon_index))
    mapped = numpy.array(mapped)
    deformed = numpy.array(deformed)
    counts = {}
    for polygon in mesh.polygons:
        if polygon.material_index == material_index:
            for edge in polygon.edge_keys:
                counts[edge] = counts.get(edge, 0) + 1
    boundaries = [edge for edge, count in counts.items() if count == 1]
    starts = basis[[edge[0] for edge in boundaries]]
    ends = basis[[edge[1] for edge in boundaries]]
    segments = ends - starts
    lengths_squared = numpy.sum(segments * segments, axis=1)
    distances = []
    for point in mapped:
        progress = numpy.sum((point - starts) * segments, axis=1) / numpy.maximum(lengths_squared, 1e-16)
        nearest = starts + numpy.clip(progress, 0, 1)[:, None] * segments
        distances.append(float(numpy.linalg.norm(nearest - point, axis=1).min()) * 1000)
    motions = numpy.linalg.norm(deformed - mapped, axis=1) * 1000
    return {
        "material": material.name, "texture": image.name,
        "method": "Dark mouth texel centers in the native lip UV region, barycentrically mapped to skin triangles.",
        "dark_texels": len(points), "texels_on_surface": len(matched_texels),
        "skin_polygons": sorted(polygons), "surface_samples": len(mapped),
        "neutral_surface_bounds_m": [mapped.min(axis=0).tolist(), mapped.max(axis=0).tolist()],
        "distance_to_skin_boundary_mm": {"median": float(numpy.median(distances)), "maximum": max(distances)},
        "motion_for_A_100_percent_mm": {"minimum": float(motions.min()), "median": float(numpy.median(motions)),
                                         "maximum": float(motions.max()),
                                         "fraction_over_0_1_mm": float(numpy.mean(motions > 0.1))},
        "interpretation": "Review motion and boundary distance with mouth contact sheets; a lip seam is not an extra mouth.",
    }


def main():
    """Write UV evidence and render eye material isolation variants in background Blender."""
    output_directory = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    output_directory.mkdir(parents=True, exist_ok=True)
    face = bpy.data.objects["Face"]
    face_checkpoint.reset_expressions()
    report = {"mouth_stroke": mouth_stroke_audit(face), "input_saved": False}
    camera, sunlight, target, height = face_checkpoint.configure_scene(1200)
    white_index = next(number for number, material in enumerate(face.data.materials) if "EyeWhite" in material.name)
    white_vertices = {number for polygon in face.data.polygons if polygon.material_index == white_index for number in polygon.vertices}
    points = [face.matrix_world @ face.data.vertices[number].co for number in white_vertices]
    camera.data.ortho_scale = 1.25 * (max(point.x for point in points) - min(point.x for point in points))
    target = Vector((0, target.y, (min(point.z for point in points) + max(point.z for point in points)) / 2))
    face_checkpoint.point_camera(camera, target, (0, -1, 0))
    face_checkpoint.point_sun(sunlight, (0, -1, 0.7))
    bpy.context.scene.render.resolution_y = 500
    face_checkpoint.render_image(output_directory / "eyes_current.png")
    material = next(material for material in face.data.materials if "FaceEyeline" in material.name)
    extension = material.vrm_addon_extension.mtoon1
    original_mode = extension.alpha_mode
    original_cutoff = extension.alpha_cutoff
    report["eyeline"] = {"material": material.name, "alpha_mode": original_mode,
                          "surface_render_method": material.surface_render_method,
                          "alpha_cutoff": float(original_cutoff), "samples": bpy.context.scene.eevee.taa_render_samples}
    extension.alpha_mode = "MASK"
    extension.alpha_cutoff = 0.5
    face_checkpoint.render_image(output_directory / "eyes_alpha_mask.png")
    extension.alpha_mode = original_mode
    extension.alpha_cutoff = original_cutoff
    base_colour = extension.pbr_metallic_roughness.base_color_factor[:]
    extension.pbr_metallic_roughness.base_color_factor = (base_colour[0], base_colour[1], base_colour[2], 0)
    face_checkpoint.render_image(output_directory / "eyes_eyeline_hidden.png")
    extension.pbr_metallic_roughness.base_color_factor = base_colour
    (output_directory / "texture_audit.json").write_text(json.dumps(report, indent=2) + "\n")
    print("TEXTURE AUDIT", output_directory)


if __name__ == "__main__":
    main()
