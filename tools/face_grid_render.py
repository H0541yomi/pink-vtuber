"""Render the model head at yaw 0/45/90/180 for grid-overlay comparison with the reference drawings, and project the
model's face landmarks into each render's pixels, so tools/face_grid.py can line the two up.

Orthographic camera, rotated only about the vertical axis through the head (yaw 0 = camera in front, 45 and 90 = camera
on her left, +X side, so the nose points to viewer left as in the drawings). Two transparent renders per yaw: "hairline"
(hair strands hidden, base hair cap shown) and "bald" (strands and cap both gone). Flat even light: white world plus one
sun along the view direction.
Run: blender -b v3/work/pink_face3.blend --python-exit-code 1 -P v3/tools/face_grid_render.py -- OUT_DIR
Writes OUT_DIR/model_yawYYY_{bald,hairline}.png and OUT_DIR/model_landmarks.json (pixel coordinates per yaw/variant).
"""
import json
import math
import sys

import bpy
import bmesh
from mathutils import Vector

RESOLUTION = 1600
ORTHO_SCALE = 0.40  # metres across the frame; 1600 px gives roughly 340 px between the eye line and the chin
YAWS = (0, 45, 90, 180)


def material_points(obj, word):
    """World positions of the vertices of polygons whose material name contains word."""
    slots = {index for index, material in enumerate(obj.data.materials) if material and word in material.name}
    indices = {vertex for polygon in obj.data.polygons if polygon.material_index in slots for vertex in polygon.vertices}
    return [obj.matrix_world @ obj.data.vertices[index].co for index in indices]


def centroid(points):
    """Mean of a list of vectors."""
    return sum(points, Vector()) / len(points)


def measure_landmarks():
    """3D landmark positions (world metres) of the model, for both the capped and the bald head."""
    face, body = bpy.data.objects["Face"], bpy.data.objects["Body"]
    rig = next(obj for obj in bpy.data.objects if obj.type == "ARMATURE")
    head_y = (rig.matrix_world @ rig.data.bones["J_Bip_C_Head"].head_local).y
    skin = material_points(face, "_SKIN") + [p for p in material_points(body, "_SKIN") if p.y > head_y - 0.15 and p.z > 1.3]
    cap = material_points(body, "Hair")
    face_skin = material_points(face, "_SKIN")
    chin = min((p for p in face_skin if abs(p.x) < 0.004 and p.y < head_y - 0.03), key=lambda p: p.z)
    irises = [centroid([p for p in material_points(face, "EyeIris") if p.x * sign > 0]) for sign in (1, -1)]
    eye_z = sum(p.z for p in irises) / 2
    mouth = centroid(material_points(face, "FaceMouth"))
    nose = min((p for p in face_skin if abs(p.x) < 0.004 and mouth.z < p.z < eye_z), key=lambda p: p.y)
    brow = centroid(material_points(face, "FaceBrow"))
    front_cap = [p for p in cap if abs(p.x) < 0.006 and p.y < head_y - 0.02 and p.z > eye_z]
    hairline = min(front_cap, key=lambda p: p.z)
    ears = [p for p in face_skin if p.x > 0.082]
    landmarks = {
        "eye line": Vector((0, irises[0].y, eye_z)), "iris left": irises[0], "iris right": irises[1],
        "chin tip": chin, "nose tip": nose, "mouth": mouth, "brow": Vector((0, brow.y, brow.z)),
        "hairline": hairline, "skull top bald": max(skin, key=lambda p: p.z),
        "skull top hairline": max(skin + cap, key=lambda p: p.z),
        "ear top": max(ears, key=lambda p: p.z), "ear bottom": min(ears, key=lambda p: p.z),
    }
    return landmarks, head_y


def project(point, target, yaw):
    """Pixel [x, y] of a world point in the orthographic yaw camera looking at target."""
    angle = math.radians(yaw)
    right = Vector((math.cos(angle), math.sin(angle), 0))
    offset = point - target
    return [RESOLUTION / 2 + offset.dot(right) / ORTHO_SCALE * RESOLUTION,
            RESOLUTION / 2 - offset.z / ORTHO_SCALE * RESOLUTION]


def setup_scene():
    """Flat even lighting and a transparent EEVEE film; returns the camera and the sun."""
    scene = bpy.context.scene
    for obj in scene.objects:
        if obj.type == "LIGHT":
            obj.hide_render = True
    camera = bpy.data.objects.new("_GridCamera", bpy.data.cameras.new("_GridCamera"))
    camera.data.type, camera.data.ortho_scale = "ORTHO", ORTHO_SCALE
    camera.data.clip_start, camera.data.clip_end = 0.01, 100
    sun = bpy.data.objects.new("_GridSun", bpy.data.lights.new("_GridSun", "SUN"))
    sun.data.energy = 2.0
    scene.collection.objects.link(camera)
    scene.collection.objects.link(sun)
    world = scene.world or bpy.data.worlds.new("_GridWorld")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (1, 1, 1, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0
    scene.camera = camera
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = scene.render.resolution_y = RESOLUTION
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "Standard"
    return camera, sun


def render_view(camera, sun, target, yaw, path):
    """Put the camera and the view-aligned sun at yaw about the vertical axis and render one PNG."""
    angle = math.radians(yaw)
    direction = Vector((math.sin(angle), -math.cos(angle), 0))
    camera.location = target + direction * 10
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    sun.rotation_euler = camera.rotation_euler
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def remove_cap():
    """Delete the faces of every hair-named material from the non-strand meshes (this session only, never saved)."""
    for obj in bpy.data.objects:
        if obj.type != "MESH" or obj.name.startswith("Hair"):
            continue
        slots = {index for index, material in enumerate(obj.data.materials) if material and "Hair" in material.name}
        if not slots:
            continue
        mesh = bmesh.new()
        mesh.from_mesh(obj.data)
        bmesh.ops.delete(mesh, geom=[f for f in mesh.faces if f.material_index in slots], context="FACES")
        mesh.to_mesh(obj.data)
        mesh.free()


def main():
    """Measure the landmarks, then render hairline and bald views at every yaw."""
    out_directory = sys.argv[sys.argv.index("--") + 1]
    for obj in bpy.data.objects:
        obj.hide_render = obj.hide_render or obj.name.startswith("Hair")
    landmarks, head_y = measure_landmarks()
    target = Vector((0, head_y, (landmarks["skull top bald"].z + landmarks["chin tip"].z) / 2))
    camera, sun = setup_scene()
    result = {"resolution": RESOLUTION, "ortho_scale": ORTHO_SCALE, "views": {}}
    for yaw in YAWS:
        result["views"][str(yaw)] = {name: [round(value, 1) for value in project(point, target, yaw)]
                                      for name, point in landmarks.items()}
    for variant in ("hairline", "bald"):
        if variant == "bald":
            remove_cap()
        for yaw in YAWS:
            render_view(camera, sun, target, yaw, f"{out_directory}/model_yaw{yaw:03d}_{variant}.png")
    result["landmarks_mm"] = {name: [round(value * 1000, 1) for value in point] for name, point in landmarks.items()}
    with open(f"{out_directory}/model_landmarks.json", "w") as handle:
        json.dump(result, handle, indent=1)
    print("GRID LANDMARKS", json.dumps(result["landmarks_mm"]))


main()
