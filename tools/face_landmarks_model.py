"""Find the model's face landmarks from its VRoid face materials, normalised like v3/tools/face_landmarks.py does for
the drawing (y = 0 at the top of the head including the flat hair cap, y = 1 at the chin, x from the midline toward
her left, both in head heights), so the two can be compared feature by feature.

Iris centres come from the EyeIris material, eye corners from the extremes of the eyeline material, brows from the
brow material, the mouth from the mouth material, the nose from the most forward midline skin point, the face widths
from cross-sections of the face skin. With --picture=PNG it also renders the front face with the landmarks' pixel
positions in the JSON ("pixels"), for a visual check.
Run: blender -b MODEL.blend --python-exit-code 1 -P v3/tools/face_landmarks_model.py -- OUT.json [--picture=PNG]
"""
import json
import sys

import bpy
from mathutils import Vector


def material_points(obj, word):
    """World positions of the vertices of polygons whose material name contains word."""
    slots = {index for index, material in enumerate(obj.data.materials) if material and word in material.name}
    indices = {vertex for polygon in obj.data.polygons if polygon.material_index in slots for vertex in polygon.vertices}
    return [obj.matrix_world @ obj.data.vertices[index].co for index in indices]


def section_width(obj, word, z, max_y):
    """X extent where polygons of the named material cross the plane at height z, in front of max_y (0 when none).

    The front limit keeps the ears, which sit behind the head bone, out of the cheek width."""
    slots = {index for index, material in enumerate(obj.data.materials) if material and word in material.name}
    positions = [obj.matrix_world @ vertex.co for vertex in obj.data.vertices]
    xs = []
    for polygon in obj.data.polygons:
        if polygon.material_index not in slots:
            continue
        for first, second in polygon.edge_keys:
            start, end = positions[first], positions[second]
            if (start.z - z) * (end.z - z) < 0:
                blend = (z - start.z) / (end.z - start.z)
                if start.y + blend * (end.y - start.y) < max_y:
                    xs.append(start.x + blend * (end.x - start.x))
    return max(xs) - min(xs) if xs else 0.0


def centroid(points):
    """Mean of a list of vectors."""
    return sum(points, Vector()) / len(points)


def main():
    """Measure the landmarks, write JSON and optionally render the check picture."""
    arguments = sys.argv[sys.argv.index("--") + 1:]
    face, body = bpy.data.objects["Face"], bpy.data.objects["Body"]
    armature = next(obj for obj in bpy.data.objects if obj.type == "ARMATURE")
    head_y = (armature.matrix_world @ armature.data.bones["J_Bip_C_Head"].head_local).y
    skin = material_points(face, "_SKIN")
    top = max(point.z for point in material_points(body, "Hair") + material_points(body, "_SKIN") + skin)
    chin = min(point.z for point in skin if abs(point.x) < 0.004 and point.y < head_y - 0.03)
    head = top - chin

    def normalise(x, z):
        """Normalised [x, y] of a world position."""
        return [round(x / head, 4), round((top - z) / head, 4)]

    landmarks = {"head mm": round(head * 1000, 2), "chin": normalise(0.0, chin)}
    raw = {"chin": (0.0, chin)}
    for name, sign in (("left", 1), ("right", -1)):
        iris = centroid([point for point in material_points(face, "EyeIris") if point.x * sign > 0])
        lines = [point for point in material_points(face, "FaceEyeline") if point.x * sign > 0]
        outer = max(lines, key=lambda point: point.x * sign)
        inner = min(lines, key=lambda point: point.x * sign)
        brow = centroid([point for point in material_points(face, "FaceBrow") if point.x * sign > 0])
        for part, point in (("iris", iris), ("outer", outer), ("inner", inner), ("brow", brow)):
            landmarks[f"{part} {name}"] = normalise(point.x, point.z)
            raw[f"{part} {name}"] = (point.x, point.z)
    mouth_points = material_points(face, "FaceMouth")
    mouth = centroid(mouth_points)
    landmarks["mouth"] = normalise(mouth.x, mouth.z)
    landmarks["mouth width"] = round((max(p.x for p in mouth_points) - min(p.x for p in mouth_points)) / head, 4)
    eye_z = (raw["iris left"][1] + raw["iris right"][1]) / 2
    nose = min((point for point in skin if abs(point.x) < 0.004 and mouth.z < point.z < eye_z), key=lambda p: p.y)
    landmarks["nose"] = normalise(nose.x, nose.z)
    raw.update({"mouth": (mouth.x, mouth.z), "nose": (nose.x, nose.z)})
    landmarks["face width"] = {f"{fraction:.2f}": round(section_width(face, "_SKIN", top - fraction * head, head_y - 0.01) / head, 4)
                               for fraction in (0.80, 0.85, 0.90, 0.95)}

    picture = next((argument.split("=", 1)[1] for argument in arguments if argument.startswith("--picture=")), None)
    if picture:
        scene = bpy.context.scene
        size, centre_z = 1.4 * head, top - 0.55 * head
        camera = bpy.data.objects.new("_FaceCam", bpy.data.cameras.new("_FaceCam"))
        scene.collection.objects.link(camera)
        camera.data.type, camera.data.ortho_scale = "ORTHO", size
        camera.location = (0.0, -5.0, centre_z)
        camera.rotation_euler = (1.5707963, 0.0, 0.0)
        sun = bpy.data.objects.new("_FaceSun", bpy.data.lights.new("_FaceSun", "SUN"))
        sun.data.energy = 3.0
        sun.rotation_euler = camera.rotation_euler
        scene.collection.objects.link(sun)
        scene.camera = camera
        for obj in bpy.data.objects:  # the hair mesh hides the eye corners; the landmarks need them visible
            obj.hide_render = obj.hide_render or obj.name.startswith("Hair")
        scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in {item.identifier for item in
            bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items} else "BLENDER_EEVEE"
        scene.render.resolution_x = scene.render.resolution_y = 1000
        scene.render.resolution_percentage = 100
        scene.render.filepath = picture
        bpy.ops.render.render(write_still=True)
        landmarks["pixels"] = {name: [round(500 + x / size * 1000, 1), round(500 - (z - centre_z) / size * 1000, 1)]
                               for name, (x, z) in raw.items()}
        landmarks["pixels"]["face width rows"] = {
            key: round(500 - (top - float(key) * head - centre_z) / size * 1000, 1) for key in landmarks["face width"]}
        landmarks["pixels"]["face width px"] = {key: value * head / size * 1000
                                                for key, value in landmarks["face width"].items()}
        landmarks["camera"] = {"size": size, "centre_z": centre_z, "top": top, "head": head}
        landmarks["picture"] = picture
    with open(arguments[0], "w") as handle:
        json.dump(landmarks, handle, indent=1)
    print("FACE LANDMARKS", json.dumps({key: value for key, value in landmarks.items() if key != "pixels"}))


main()
