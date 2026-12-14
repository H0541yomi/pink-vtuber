"""Dump the eye and brow triangles of a VRoid export's Face mesh with their UVs and front-view positions, plus the eye
openings' outlines ("EyeHole"), so texture decals can be placed where the face sheet shows them and the lower lid line
can follow the model's real lid (eye_textures.py). Positions are normalised like the face
landmarks: x across in head heights, y down from the head top in head heights (top and head from the landmark JSON).

Run: Blender -b MODEL.blend -P v3/tools/uv_world.py -- MODEL.face_raw.json OUT.json
"""
import json
import sys

import bpy

WORDS = ("EyeIris", "EyeHighlight", "EyeWhite", "FaceBrow", "FaceEyelash", "FaceEyeline")


def eye_hole_segments(face, top, head):
    """The outline of each eye opening, so the lower lid line can follow the model's real lid: boundary edges of the
    face skin polygons around the eyes, as [[x, y], [x, y]] segments in the same normalised front coordinates."""
    mesh = face.data
    skin_slots = {index for index, material in enumerate(mesh.materials) if material and "Face_00_SKIN" in material.name}
    edge_count = {}
    for polygon in mesh.polygons:
        if polygon.material_index in skin_slots:
            for key in polygon.edge_keys:
                edge_count[key] = edge_count.get(key, 0) + 1
    segments = []
    for key, count in edge_count.items():
        if count != 1:  # a boundary edge belongs to one skin polygon only
            continue
        points = [[(face.matrix_world @ mesh.vertices[index].co).x / head,
                   (top - (face.matrix_world @ mesh.vertices[index].co).z) / head] for index in key]
        if all(0.5 < y < 0.8 and 0.02 < abs(x) < 0.32 for x, y in points):  # the eye band, not the neck or mouth
            segments.append(points)
    return segments


def main():
    """Write {material word: [[u, v, x, y], ...] per triangle corner} for the eye and brow materials."""
    arguments = sys.argv[sys.argv.index("--") + 1:]
    camera = json.load(open(arguments[0]))["camera"]
    top, head = camera["top"], camera["head"]
    face = bpy.data.objects["Face"]
    uv = face.data.uv_layers.active.data
    positions = [face.matrix_world @ vertex.co for vertex in face.data.vertices]
    result = {}
    for index, material in enumerate(face.data.materials):
        word = next((word for word in WORDS if material and word in material.name), None)
        if not word:
            continue
        triangles = []
        for polygon in face.data.polygons:
            if polygon.material_index != index:
                continue
            loops = list(polygon.loop_indices)
            for corner in range(1, len(loops) - 1):
                triangles.append([[uv[loop].uv[0], uv[loop].uv[1],
                                   positions[face.data.loops[loop].vertex_index].x / head,
                                   (top - positions[face.data.loops[loop].vertex_index].z) / head]
                                  for loop in (loops[0], loops[corner], loops[corner + 1])])
        result[word] = triangles
    result["EyeHole"] = eye_hole_segments(face, top, head)
    with open(arguments[1], "w") as handle:
        json.dump(result, handle)
    print("UV WORLD", {word: len(triangles) for word, triangles in result.items()})


main()
