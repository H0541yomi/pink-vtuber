"""Measure a VRoid export's body proportions against the locked targets (refs/anatomy/ANATOMY.md, section 3).

Works on the skin only (materials whose name contains "_SKIN"), so clothes and hair do not count; export with
"Delete Transparent Meshes" off so the skin under the clothes exists. Heights are fractions of the stature
(soles 0, skull top 1); widths are in metres at the model's own scale and also rescaled to 1.58 m.
With --drawing=JSON (from measure_drawing_body.py), it also prints the landmarks found the drawing's way, as
fractions of the chin-to-sole length, next to the drawing's values.
Run: blender -b MODEL.blend --python-exit-code 1 -P v3/tools/measure_body.py -- [--drawing=B1.json] [OUT.json]
"""
import json
import os
import sys

import bpy
import numpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from body_landmarks import landmarks  # noqa: E402

STATURE = 1.58
HEIGHT_TARGETS = {"chin": 0.855, "eye line": 0.912, "acromion": 0.805, "bust apex": 0.740, "waist": 0.645,
                  "hip max": 0.535, "crotch": 0.530, "knee": 0.305, "ankle": 0.045}
WIDTH_TARGETS = {"head": 0.155, "neck": 0.072, "shoulder joints": 0.230, "bust": 0.245, "waist": 0.230,
                 "hip": 0.325, "thigh": 0.140, "mid-thigh": 0.115, "knee": 0.085, "calf": 0.088, "ankle": 0.054,
                 "foot length": 0.215, "hand length": 0.152, "chest depth": 0.215, "waist depth": 0.165}


def skin_vertices(obj):
    """World positions of the vertices of an object's skin polygons."""
    skin_slots = {index for index, material in enumerate(obj.data.materials) if material and "_SKIN" in material.name}
    indices = {vertex for polygon in obj.data.polygons if polygon.material_index in skin_slots
               for vertex in polygon.vertices}
    return [obj.matrix_world @ obj.data.vertices[index].co for index in indices]


def material_vertices(obj, word):
    """World positions of the vertices of polygons whose material name contains word."""
    slots = {index for index, material in enumerate(obj.data.materials) if material and word in material.name}
    indices = {vertex for polygon in obj.data.polygons if polygon.material_index in slots
               for vertex in polygon.vertices}
    return [obj.matrix_world @ obj.data.vertices[index].co for index in indices]


def skin_edges(obj):
    """World-space end points of the edges of an object's skin polygons, as two (N, 3) arrays."""
    skin_slots = {index for index, material in enumerate(obj.data.materials) if material and "_SKIN" in material.name}
    edges = {tuple(sorted(key)) for polygon in obj.data.polygons if polygon.material_index in skin_slots
             for key in polygon.edge_keys}
    matrix = obj.matrix_world
    positions = numpy.array([tuple(matrix @ vertex.co) for vertex in obj.data.vertices])
    pairs = numpy.array(sorted(edges))
    return positions[pairs[:, 0]], positions[pairs[:, 1]]


def section(edges, z):
    """Points where the mesh surface crosses the horizontal plane at height z, as an (N, 3) array."""
    start, end = edges
    crossing = (start[:, 2] - z) * (end[:, 2] - z) < 0
    start, end = start[crossing], end[crossing]
    blend = ((z - start[:, 2]) / (end[:, 2] - start[:, 2]))[:, None]
    return start + blend * (end - start)


def depth(edges, z):
    """Y extent (front to back) of the torso's cross-section at height z (crossing points with |x| < 0.2)."""
    points = section(edges, z)
    ys = points[numpy.abs(points[:, 0]) < 0.2, 1]
    return float(ys.max() - ys.min()) if len(ys) else 0.0


def width(edges, z, low_x=-1.0, high_x=1.0):
    """X extent of the cross-section at height z, keeping crossing points with low_x < x < high_x."""
    points = section(edges, z)
    xs = points[(points[:, 0] > low_x) & (points[:, 0] < high_x), 0]
    return float(xs.max() - xs.min()) if len(xs) else 0.0


def chin_height(face_points, head_y):
    """Lowest point of the chin: the lowest midline face-skin point at least 3 cm in front of the head bone (the
    face looks toward -Y). VRoid's face mesh meets the neck behind and above the chin, so this is the chin bottom."""
    return min(point.z for point in face_points if abs(point.x) < 0.004 and point.y < head_y - 0.03)


def main():
    """Measure the export and print a table of values, targets and differences; optionally write JSON."""
    arguments = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    body = bpy.data.objects["Body"]
    face = bpy.data.objects["Face"]
    armature = next(obj for obj in bpy.data.objects if obj.type == "ARMATURE")
    bone = {bone.name: armature.matrix_world @ bone.head_local for bone in armature.data.bones}
    body_points = skin_vertices(body)
    face_points = skin_vertices(face)
    all_points = body_points + face_points
    soles = min(point.z for point in body_points)
    crown = max(point.z for point in all_points)
    stature = crown - soles
    chin = chin_height(face_points, bone["J_Bip_C_Head"].y)
    head_height = crown - chin

    def fraction(z):
        """Height as a fraction of the stature."""
        return (z - soles) / stature

    heights = {"chin": chin, "knee": bone["J_Bip_L_LowerLeg"].z, "ankle": bone["J_Bip_L_Foot"].z}
    irises = material_vertices(face, "EyeIris")
    heights["eye line"] = sum(point.z for point in irises) / len(irises)
    shoulder_x = bone["J_Bip_L_UpperArm"].x
    heights["acromion"] = max(point.z for point in body_points if abs(point.x - shoulder_x) < 0.01)
    hips_z = bone["J_Bip_C_Hips"].z
    heights["crotch"] = min(point.z for point in body_points if abs(point.x) < 0.004 and point.z < hips_z + 0.05)
    edges = skin_edges(body)
    head_edges = tuple(numpy.vstack(pair) for pair in zip(edges, skin_edges(face)))
    chest_band = [point for point in body_points if 0.03 < abs(point.x) < 0.12
                  and soles + 0.65 * stature < point.z < soles + 0.80 * stature]
    heights["bust apex"] = min(chest_band, key=lambda point: point.y).z

    step = 0.005
    torso_levels = [heights["crotch"] + 0.02 + step * index
                    for index in range(int((heights["bust apex"] - heights["crotch"] - 0.04) / step))]
    torso_widths = [(width(edges, z, -0.2, 0.2), z) for z in torso_levels]
    waist_width, heights["waist"] = min(item for item in torso_widths if item[1] > hips_z)
    hip_width, heights["hip max"] = max(item for item in torso_widths if item[1] < heights["waist"])

    knee, ankle = heights["knee"], heights["ankle"]
    calf_levels = [knee - step * index for index in range(int((knee - ankle) / step))]
    widths = {
        "head": width(head_edges, crown - 0.25 * head_height),
        "neck": width(edges, (chin + bone["J_Bip_C_Neck"].z) / 2, -0.1, 0.1),
        "shoulder joints": 2 * shoulder_x,
        "bust": width(edges, heights["bust apex"], -0.2, 0.2),
        "waist": waist_width,
        "hip": hip_width,
        "thigh": width(edges, heights["crotch"] - 0.03, 0.002),
        "mid-thigh": width(edges, soles + 0.415 * stature, 0.002),
        "knee": width(edges, knee, 0.002),
        "calf": max(width(edges, z, 0.002) for z in calf_levels),
        "ankle": width(edges, ankle, 0.002),
        "chest depth": depth(edges, heights["bust apex"]),
        "waist depth": depth(edges, heights["waist"]),
    }
    foot = [point for point in body_points if point.z < soles + 0.08 and point.x > 0.004]
    widths["foot length"] = max(point.y for point in foot) - min(point.y for point in foot)
    widths["hand length"] = max(point.x for point in body_points) - bone["J_Bip_L_Hand"].x

    scale = STATURE / stature
    report = {"stature": stature, "head height": head_height, "heads": stature / head_height,
              "heights": {name: fraction(z) for name, z in heights.items()},
              "widths at 1.58 m": {name: value * scale for name, value in widths.items()}}
    print(f"BODY stature={stature:.4f} m  head={head_height:.4f} m  heads={stature / head_height:.2f} (target 6.90)"
          f"  scale to 1.58 m = {scale:.4f}")
    for name, target in HEIGHT_TARGETS.items():
        value = report["heights"][name]
        print(f"BODY height {name:16s} {value:.3f}  target {target:.3f}  diff {value - target:+.3f}")
    for name, target in WIDTH_TARGETS.items():
        value = report["widths at 1.58 m"][name]
        print(f"BODY width  {name:16s} {value:.3f}  target {target:.3f}  diff {value - target:+.3f}")
    length = chin - soles
    report["drawing-style landmarks"] = landmarks(
        lambda fraction: width(edges, soles + fraction * length, -0.2, 0.2) / length,
        lambda fraction: width(edges, soles + fraction * length, 0.002) / length,
        (heights["crotch"] - soles) / length)
    drawing_path = next((argument.split("=", 1)[1] for argument in arguments if argument.startswith("--drawing=")), None)
    if drawing_path:
        with open(drawing_path) as handle:
            drawing = json.load(handle)
        model = report["drawing-style landmarks"]
        for kind in ("heights", "widths"):
            for name, value in drawing[kind].items():
                print(f"VS B1 {kind[:-1]:6s} {name:8s} model {model[kind][name]:.4f}  drawing {value:.4f}"
                      f"  ratio {model[kind][name] / value:.3f}")
    outputs = [argument for argument in arguments if not argument.startswith("--")]
    if outputs:
        with open(outputs[0], "w") as handle:
            json.dump(report, handle, indent=1)


main()
