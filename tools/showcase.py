"""Showcase video for the finished model: a choreographed 24 s clip in a small room set that shows her face,
expressions, hand gestures and hair physics, paced like a VTuber model-reveal clip.

Run from the project root (two passes: the spring simulation must run in frame order, the renders need not):
  Blender -b v3/out/pink_vtuber.blend -P v3/tools/showcase.py -- simulate OUTDIR
  Blender -b v3/out/pink_vtuber.blend -P v3/tools/showcase.py -- render OUTDIR [--frames=FIRST-LAST] [--scale=PERCENT]
  ffmpeg -framerate 30 -i OUTDIR/frames/%04d.png -vf "fade=in:0:15,fade=out:st=23.2:d=0.8" -c:v libx264
         -pix_fmt yuv420p -crf 16 OUTDIR/showcase.mp4
simulate poses the rig from the timeline below for every frame, runs the VRM 1.0 look-at and spring bones (two 1/60 s
steps per frame, as a 60 Hz VTuber app would) and saves every bone's pose to OUTDIR/poses.npy. render builds the set,
reads that file and writes OUTDIR/frames/NNNN.png, so several render runs can split the frames between them.

Conventions as in render.py: she faces -Y, her left is +X. Body angles: yaw + turns her head to her left, pitch + nods
down, roll + tilts toward her left, twist / lean / bend do the same for the spine, turn spins her whole body to her
left, shrug lifts both shoulders. Camera azimuth 0 is in front of her and + moves toward her left.
"""
import math
import sys
from pathlib import Path

import bpy
import numpy
from mathutils import Matrix, Quaternion, Vector

FPS = 30
SECONDS = 24.0
FRAMES = int(SECONDS * FPS)
SETTLE_STEPS = 150  # 1/60 s spring steps before frame 0, so the hair starts at rest under gravity
WINDOW = (-1.35, 1.55, 1.75)  # where she looks when she gazes out of the window (camera left, behind her)

# Tracks: lists of (start seconds, seconds to arrive, value). Each value holds until the next key, which eases in.
BODY = [  # spine, head and whole-body angles in degrees
    (0.0, 0, {"yaw": -32, "pitch": -7, "roll": -3, "twist": -6}),
    (2.15, 0.55, {"yaw": 0, "pitch": 0, "roll": 4}),
    (3.0, 0.5, {"roll": -8, "lean": -3}),
    (5.2, 0.45, {"pitch": 13, "roll": -6, "shrug": 7, "bend": 4, "bob": 1}),
    (6.9, 0.45, {"pitch": -3, "roll": 3}),
    (7.6, 0.5, {"roll": -14, "lean": -3, "yaw": -4}),
    (9.6, 0.4, {"roll": -2}),
    (10.0, 1.1, {"turn": 120, "twist": -30, "yaw": -62, "roll": -8, "pitch": 3}),
    (12.4, 1.15, {"turn": 360}),
    (13.6, 0.45, {"turn": 360, "roll": 9, "bend": 5}),
    (16.4, 0.5, {"turn": 360, "roll": 10, "bend": 7, "yaw": 3}),
    (18.5, 0.45, {"turn": 360, "roll": -5, "bend": 6, "wobble": 1}),
    (20.4, 0.45, {"turn": 360, "roll": 6}),
    (22.7, 0.6, {"turn": 360, "roll": 7, "pitch": 3}),
]
ARMS = [  # gesture names (hand_poses.GESTURES plus the ones added in main)
    (0.0, 0, "rest"),
    (3.0, 0.3, "hand_low"),  # every raise goes through hand_low: straight from rest the arm flung out sideways first
    (3.3, 0.4, "wave"),
    (5.15, 0.5, "giggle"),
    (6.9, 0.5, "rest"),
    (7.4, 0.3, "hand_low"),
    (7.7, 0.4, "peace"),
    (9.5, 0.5, "rest"),
    (13.6, 0.3, "ganbaru"),  # fists up in front first: straight from rest the arms flapped out to the sides
    (13.9, 0.4, "hand_heart"),
    (16.4, 0.5, "nya"),
    (18.4, 0.5, "cheek_squish"),
    (20.2, 0.5, "rest"),
    (20.9, 0.3, "hand_low"),
    (21.2, 0.4, "wave"),
    (22.55, 0.3, "hand_low"),  # elbow stays bent while the arm comes down, instead of swinging out straight
    (22.85, 0.45, "rest"),
]
WAVE = [(0.0, 0, 0.0), (3.65, 0.3, 1.0), (5.0, 0.2, 0.0), (21.4, 0.3, 1.0), (22.5, 0.2, 0.0)]  # forearm sway amount
FACE = [  # expression weights (VRM 1.0 presets by add-on name, or custom expression names)
    (0.0, 0, {"relaxed": 0.25}),
    (2.35, 0.2, {"surprised": 0.45}),
    (2.75, 0.35, {"happy": 0.65}),
    (5.2, 0.25, {"happy": 1.0, "aa": 0.45}),
    (6.9, 0.35, {"happy": 0.55}),
    (7.7, 0.25, {"relaxed": 0.5, "blink_right": 1.0}),  # happy would block the wink, as in VRM apps
    (8.9, 0.2, {"happy": 0.6}),
    (10.1, 0.3, {"relaxed": 0.6}),
    (12.4, 0.3, {"happy": 0.7}),
    (13.8, 0.3, {"happy": 0.85}),
    (16.5, 0.3, {"CatMouth": 1.0, "relaxed": 0.4}),  # with happy the open smile shows through the cat mouth
    (18.45, 0.3, {"Pout": 0.9, "Blush": 1.0}),
    (20.3, 0.3, {"happy": 0.75}),
    (22.7, 0.5, {"relaxed": 0.8}),
]
BLINKS = [1.2, 2.25, 4.9, 9.35, 10.15, 12.3, 15.4, 18.1, 20.1, 23.0]
TALK = [  # (start, viseme, weight, seconds): "hel-lo!" and "bye-bye!"
    (3.72, "ee", 0.55, 0.13), (3.9, "oh", 0.8, 0.26), (21.5, "aa", 0.7, 0.12), (21.66, "ih", 0.5, 0.1),
    (21.82, "aa", 0.7, 0.12), (21.98, "ih", 0.5, 0.14),
]
GAZE = [(0.0, 0, (*WINDOW, 0.0)), (2.1, 0.25, (0, 0, 0, 1.0)), (19.3, 0.3, (-0.6, -1.5, 1.2, 0.0)),
        (19.9, 0.3, (0, 0, 0, 1.0))]  # (point, share that follows the camera instead)
CAMERA = [  # (azimuth deg, distance m, height m, aim height m, focal length mm, f-stop)
    (0.0, 0, (-14, 2.55, 1.30, 1.22, 45, 2.4)),
    (0.1, 2.6, (-8, 2.15, 1.34, 1.27, 48, 2.2)),
    (2.9, 0.9, (0, 1.95, 1.38, 1.30, 50, 2.0)),
    (5.1, 0.7, (4, 1.6, 1.42, 1.35, 55, 2.0)),
    (7.3, 0.7, (6, 1.35, 1.44, 1.40, 58, 3.2)),
    (9.8, 1.2, (30, 2.1, 1.38, 1.28, 50, 2.2)),
    (12.6, 1.0, (8, 1.9, 1.38, 1.30, 50, 2.0)),
    (14.0, 2.0, (0, 1.6, 1.38, 1.30, 55, 1.8)),
    (16.3, 0.6, (-4, 1.45, 1.43, 1.37, 55, 4.0)),  # hands near the face need a deeper focus
    (18.3, 0.6, (0, 1.25, 1.45, 1.40, 60, 4.0)),
    (20.2, 0.8, (2, 1.75, 1.40, 1.32, 55, 2.0)),
    (22.6, 1.4, (-4, 2.1, 1.38, 1.29, 50, 2.2)),
]

SPINE_SHARES = [("J_Bip_C_Spine", 0.35), ("J_Bip_C_Chest", 0.35), ("J_Bip_C_UpperChest", 0.3)]
HEAD_SHARES = [("J_Bip_C_Neck", 0.4), ("J_Bip_C_Head", 0.6)]
ANGLES = {  # body angle -> (world axis, [(bone, share)])
    "twist": ((0, 0, 1), SPINE_SHARES), "lean": ((0, 1, 0), SPINE_SHARES), "bend": ((1, 0, 0), SPINE_SHARES),
    "yaw": ((0, 0, 1), HEAD_SHARES), "pitch": ((1, 0, 0), HEAD_SHARES), "roll": ((0, 1, 0), HEAD_SHARES),
}

rig = bpy.data.objects["Armature"]
scene = bpy.context.scene


def ease(share):
    """Smoothstep easing, so every move starts and stops gently instead of at constant speed."""
    share = min(1.0, max(0.0, share))
    return share * share * (3 - 2 * share)


def sample(track, time, mix):
    """Value of a track at a time: each key's value holds, and the next key moves to its value over its window."""
    value = track[0][2]
    for start, seconds, target in track[1:]:
        if time < start:
            break
        value = mix(value, target, ease((time - start) / seconds) if seconds > 0 else 1.0)
    return value


def mix_numbers(first, second, share):
    """Blend two numbers, tuples of numbers or {name: number} dicts (a missing name counts as 0)."""
    if isinstance(first, dict):
        return {key: first.get(key, 0.0) * (1 - share) + second.get(key, 0.0) * share for key in {*first, *second}}
    if isinstance(first, tuple):
        return tuple(a * (1 - share) + b * share for a, b in zip(first, second))
    return first * (1 - share) + second * share


def mix_rotations(first, second, share):
    """Blend two {bone: local rotation} poses bone by bone (a missing bone is at rest)."""
    blended = {}
    for bone in {*first, *second}:
        start, end = first.get(bone, Quaternion()), second.get(bone, Quaternion())
        if start.dot(end) < 0:  # q and -q are the same rotation; take the short way round
            end = -end
        blended[bone] = start.slerp(end, share)
    return blended


def wiggle(time, speed, phase=0.0):
    """Smooth pseudo-random motion in -1..1 (three detuned sines), for breathing, sway and a handheld camera."""
    return (math.sin(time * speed + phase) * 0.5 + math.sin(time * speed * 2.31 + phase * 1.7) * 0.3
            + math.sin(time * speed * 4.13 + phase * 0.6) * 0.2)


def local_rotation(bone_name, axis, degrees):
    """A bone's local pose rotation that turns it by degrees about a world (rest armature) axis."""
    rest = rig.data.bones[bone_name].matrix_local.to_3x3()
    turn = Matrix.Rotation(math.radians(degrees), 3, Vector(axis))
    return (rest.inverted() @ turn @ rest).to_quaternion()


def body_rotations(angles, time):
    """Spine, neck, head and shoulder rotations for a set of body angles, plus breathing, idle sway and the laugh bob
    and the cute side-to-side wobble when those angles are on."""
    angles = dict(angles)
    angles["pitch"] = angles.get("pitch", 0) + 1.6 * wiggle(time, 0.9, 1.0) + angles.get("bob", 0) * 2.5 * math.sin(
        time * 2 * math.pi * 3.6)
    angles["yaw"] = angles.get("yaw", 0) + 2.0 * wiggle(time, 0.6, 2.0)
    angles["roll"] = angles.get("roll", 0) + 1.5 * wiggle(time, 0.7, 3.0) + angles.get("wobble", 0) * 6 * math.sin(
        time * 2 * math.pi * 1.1)
    angles["bend"] = angles.get("bend", 0) + 0.6 * math.sin(time * 2 * math.pi / 3.6)  # breathing
    rotations = {}
    for name, (axis, shares) in ANGLES.items():
        for bone_name, share in shares:
            # yaw is applied after pitch and roll, so they act about the turned head
            rotation = local_rotation(bone_name, axis, angles.get(name, 0) * share)
            current = rotations.get(bone_name, Quaternion())
            rotations[bone_name] = rotation @ current if name in ("yaw", "twist") else current @ rotation
    shrug = angles.get("shrug", 0) + angles.get("bob", 0) * 2 * math.sin(time * 2 * math.pi * 3.6) + 0.5 * math.sin(
        time * 2 * math.pi / 3.6)
    rotations["J_Bip_L_Shoulder"] = local_rotation("J_Bip_L_Shoulder", (0, 1, 0), -shrug)
    rotations["J_Bip_R_Shoulder"] = local_rotation("J_Bip_R_Shoulder", (0, 1, 0), shrug)
    return rotations, angles.get("turn", 0)


def camera_placement(time):
    """Camera location, aim point (before following her head), focal length and f-stop at a time, with a slight
    handheld drift."""
    azimuth, distance, height, aim_height, lens, fstop = sample(CAMERA, time, mix_numbers)
    azimuth = math.radians(azimuth)
    location = Vector((distance * math.sin(azimuth), -distance * math.cos(azimuth), height))
    location += Vector((wiggle(time, 0.8, 4.0), 0, wiggle(time, 0.7, 5.0))) * 0.006
    return location, Vector((0, 0, aim_height)), lens, fstop


def pose_at(time, gestures):
    """Pose the whole rig for a time: body and arms from the tracks, the waving forearm, the whole-body turn and the
    gaze target that the look-at follows."""
    rotations, turn = body_rotations(sample(BODY, time, mix_numbers), time)
    arms = sample([(start, seconds, gestures[name]) for start, seconds, name in ARMS], time, mix_rotations)
    rig.matrix_world = Matrix.Rotation(math.radians(turn), 4, "Z")
    for bone_name, rotation in {**arms, **rotations}.items():
        rig.pose.bones[bone_name].rotation_quaternion = rotation
    bpy.context.view_layer.update()
    sway = sample(WAVE, time, mix_numbers)
    if sway > 0.001:  # the forearm swings side to side about the elbow, toward and away from her head
        forearm = rig.pose.bones["J_Bip_R_LowerArm"]
        current = forearm.matrix
        head = current.translation.copy()
        swing = Matrix.Rotation(math.radians(16 * sway * math.sin(time * 2 * math.pi * 2.3)), 4, Vector((0, 1, 0)))
        forearm.matrix = Matrix.Translation(head) @ swing @ Matrix.Translation(-head) @ current
        bpy.context.view_layer.update()
    *point, follow = sample(GAZE, time, mix_numbers)
    camera_location = camera_placement(time)[0]
    bpy.data.objects["_Gaze"].location = Vector(point).lerp(camera_location, follow)
    from bl_ext.blender_org.vrm.editor.vrm1.property_group import Vrm1LookAtPropertyGroup
    Vrm1LookAtPropertyGroup.update_all_previews(bpy.context)
    bpy.context.view_layer.update()


def build_gestures():
    """Every gesture the ARMS track uses, as {bone: local rotation} for the arm, hand and finger bones, solved once by
    hand_poses.py (contacts with the face and the other hand included)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import hand_poses
    hand_poses.GESTURES["rest"] = {}
    hand_poses.GESTURES["hand_low"] = {"R": {"shape": "relaxed", "anchor": "wrist", "at": (0.2, -0.14, 1.08),
                                             "fingers": (0.1, -0.6, 0.6), "palm": (-1, 0, 0), "elbow": (1, 0.3, -1)}}
    hand_poses.GESTURES["giggle"] = {  # one hand hiding a laugh, fingertips at the lips
        "R": {**hand_poses.GESTURES["cover_mouth"]["R"], "at": hand_poses.face(-0.005, 1.398), "touch": ("face",)}}
    gestures = {}
    for name in {name for _, _, name in ARMS}:
        hand_poses.apply_gesture(name)
        gestures[name] = {pose_bone.name: pose_bone.rotation_quaternion.copy() for pose_bone in rig.pose.bones
                          if pose_bone.name.startswith("J_Bip_") and any(
                              word in pose_bone.name for word in hand_poses.ARM_WORDS[1:])}
    for pose_bone in rig.pose.bones:
        pose_bone.matrix_basis = Matrix.Identity(4)
    return gestures


def add_empty(name):
    """An empty object linked to the scene (gaze target and focus point)."""
    empty = bpy.data.objects.get(name) or bpy.data.objects.new(name, None)
    if empty.name not in scene.collection.objects:
        scene.collection.objects.link(empty)
    return empty


def simulate(output):
    """Pose every frame in order with the springs running, and save all bone poses and the body turn."""
    from bl_ext.blender_org.vrm.editor.spring_bone1 import handler
    gestures = build_gestures()
    extension = rig.data.vrm_addon_extension
    extension.spec_version = "1.0"
    extension.vrm1.look_at.enable_preview = True
    extension.vrm1.look_at.preview_target_bpy_object = add_empty("_Gaze")
    extension.spring_bone1.enable_animation = True
    for spring in extension.spring_bone1.springs:
        for joint in spring.joints:
            joint.animation_state.initialized_as_tail = False
    pose_at(0.0, gestures)
    for _ in range(SETTLE_STEPS):
        handler.update_pose_bone_rotations(bpy.context, 1.0 / 60.0)
    names = [pose_bone.name for pose_bone in rig.pose.bones]
    poses = numpy.zeros((FRAMES, len(names), 4, 4), numpy.float32)
    for frame in range(FRAMES):
        for half in ((1, 2) if frame else ()):
            pose_at((frame - 1 + half / 2) / FPS, gestures)
            handler.update_pose_bone_rotations(bpy.context, 1.0 / 60.0)
        if frame == 0:
            pose_at(0.0, gestures)
        bpy.context.view_layer.update()
        for index, pose_bone in enumerate(rig.pose.bones):
            poses[frame, index] = numpy.array(pose_bone.matrix_basis)
        if frame % 60 == 0:
            print("SIMULATED", frame, flush=True)
    numpy.save(output / "poses.npy", poses)
    (output / "bones.txt").write_text("\n".join(names))


def material(name, color, emission=0.0, roughness=0.8):
    """A plain principled material (optionally glowing) for the set."""
    result = bpy.data.materials.new(name)
    result.use_nodes = True
    shader = result.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = roughness
    if emission:
        shader.inputs["Emission Color"].default_value = (*color, 1)
        shader.inputs["Emission Strength"].default_value = emission
    return result


def add_box(name, size, location, surface, rotation=(0, 0, 0)):
    """A box mesh of the given size (m) for the set: walls, floor, window frame, shelf."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=location, rotation=rotation)
    box = bpy.context.active_object
    box.name = name
    box.scale = size
    box.data.materials.append(surface)
    return box


def build_set():
    """A small, soft room behind her: a pastel wall with a bright window on the camera's left, a string of warm
    fairy lights, a plant and a wooden floor, lit by a warm key, a cool window rim light and a pale ambient."""
    wall = material("_Wall", (0.42, 0.32, 0.40), roughness=0.9)
    add_box("_BackWall", (7, 0.1, 4), (0, 1.75, 2), wall)
    add_box("_SideWall", (0.1, 6, 4), (-2.6, -1, 2), wall)
    add_box("_Floor", (7, 7, 0.1), (0, -1, -0.05), material("_Wood", (0.42, 0.29, 0.22), roughness=0.6))
    sky = bpy.data.materials.new("_Sky")
    sky.use_nodes = True
    nodes, links = sky.node_tree.nodes, sky.node_tree.links
    nodes.clear()
    coordinates = nodes.new("ShaderNodeTexCoord")
    separate = nodes.new("ShaderNodeSeparateXYZ")
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.98, 0.93, 0.90, 1)
    ramp.color_ramp.elements[1].color = (0.62, 0.78, 0.98, 1)
    emission = nodes.new("ShaderNodeEmission")
    emission.inputs["Strength"].default_value = 1.15
    output = nodes.new("ShaderNodeOutputMaterial")
    links.new(coordinates.outputs["Generated"], separate.inputs[0])
    links.new(separate.outputs["Z"], ramp.inputs[0])
    links.new(ramp.outputs[0], emission.inputs[0])
    links.new(emission.outputs[0], output.inputs[0])
    add_box("_Window", (1.5, 0.02, 1.7), (-1.45, 1.69, 1.75), sky)
    frame_paint = material("_Frame", (0.95, 0.94, 0.93), roughness=0.5)
    for name, size, location in (("_FrameTop", (1.6, 0.06, 0.06), (-1.45, 1.66, 2.6)),
                                 ("_FrameBottom", (1.7, 0.16, 0.06), (-1.45, 1.62, 0.9)),
                                 ("_FrameLeft", (0.06, 0.06, 1.76), (-2.22, 1.66, 1.75)),
                                 ("_FrameRight", (0.06, 0.06, 1.76), (-0.68, 1.66, 1.75)),
                                 ("_FrameMiddle", (0.04, 0.05, 1.7), (-1.45, 1.66, 1.75)),
                                 ("_FrameRail", (1.5, 0.05, 0.04), (-1.45, 1.66, 1.95))):
        add_box(name, size, location, frame_paint)
    bulb = material("_Bulb", (1.0, 0.72, 0.42), emission=1.3)  # brighter clips to white in the Standard view
    for index in range(40):  # two drooping strands across the wall, above her head in the medium shots
        along = index / 39
        x = -0.55 + 3.2 * along
        sag = 0.2 * math.sin(math.pi * ((along * 2) % 1.0))
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.016, segments=10, ring_count=6,
                                             location=(x, 1.68, 2.02 - sag))
        bpy.context.active_object.data.materials.append(bulb)
    pot = material("_Pot", (0.80, 0.76, 0.70), roughness=0.5)
    base = Vector((1.3, 1.3, 0.0))
    bpy.ops.mesh.primitive_cylinder_add(radius=0.17, depth=0.62, location=base + Vector((0, 0, 0.31)))
    bpy.context.active_object.data.materials.append(pot)
    leaf = material("_Leaf", (0.10, 0.26, 0.12), roughness=0.55)
    stem = material("_Stem", (0.16, 0.30, 0.12), roughness=0.6)
    for index in range(16):  # stems fanning out of the pot on a golden-angle spiral, each ending in a broad leaf
        angle = index * 2.4
        rise = 0.35 + 0.65 * ((index * 7) % 16) / 15
        tip = base + Vector((math.cos(angle) * 0.42 * (1.2 - rise), math.sin(angle) * 0.3 * (1.2 - rise),
                             0.62 + 1.05 * rise))
        start = base + Vector((0, 0, 0.6))
        middle = (start + tip) / 2
        bpy.ops.mesh.primitive_cylinder_add(radius=0.006, depth=(tip - start).length, location=middle)
        bpy.context.active_object.rotation_euler = (tip - start).to_track_quat("Z", "Y").to_euler()
        bpy.context.active_object.data.materials.append(stem)
        outward = (tip - start).normalized()
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.15, segments=16, ring_count=8, location=tip + outward * 0.1)
        blade = bpy.context.active_object
        blade.scale = (0.62, 1.0, 0.06)  # long along the stem, thin
        blade.rotation_euler = outward.to_track_quat("Y", "Z").to_euler()
        blade.data.materials.append(leaf)
    for name, direction, energy, color in (("_Key", (-0.5, -1.0, 0.75), 3.0, (1.0, 0.96, 0.93)),
                                           ("_Rim", (-0.8, 1.0, 0.55), 2.2, (0.82, 0.88, 1.0))):
        light = bpy.data.objects.new(name, bpy.data.lights.new(name, "SUN"))
        light.data.energy = energy
        light.data.color = color
        light.data.angle = math.radians(8)
        scene.collection.objects.link(light)
        light.rotation_euler = (-Vector(direction)).to_track_quat("-Z", "Y").to_euler()
    world = scene.world or bpy.data.worlds.new("_World")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.78, 0.74, 0.80, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0


def face_weights(time):
    """Shape-key weights of every VRM expression at a time: the FACE track, blinks and talking, with each
    expression's blink and mouth overrides applied as VRM apps do (block: off while it is on, blend: scaled down)."""
    weights = dict(sample(FACE, time, mix_numbers))
    blink = 0.0
    for start in BLINKS:  # 2 frames shut, a short hold, then 4 frames open
        since = time - start
        if 0 <= since < 0.067:
            blink = max(blink, since / 0.067)
        elif 0.067 <= since < 0.12:
            blink = 1.0
        elif 0.12 <= since < 0.25:
            blink = max(blink, 1 - (since - 0.12) / 0.13)
    weights["blink"] = blink
    for start, viseme, weight, seconds in TALK:
        since = time - start
        if 0 <= since < seconds + 0.08:
            envelope = min(1.0, since / 0.05) * min(1.0, (seconds + 0.08 - since) / 0.08)
            weights[viseme] = max(weights.get(viseme, 0.0), weight * envelope)
    expressions = rig.data.vrm_addon_extension.vrm1.expressions
    for name, weight in list(weights.items()):
        expression = getattr(expressions.preset, name, None)
        if expression is None or weight <= 0:
            continue
        for override, group in ((expression.override_blink, ("blink", "blink_left", "blink_right")),
                                (expression.override_mouth, ("aa", "ih", "ou", "ee", "oh"))):
            for other in group:
                if other != name and other in weights:
                    weights[other] *= 0.0 if override == "block" else (1 - weight) if override == "blend" else 1.0
    return weights


def apply_face(weights, base_values):
    """Set the face shape keys to their rest values plus every weighted expression's binds (binary expressions snap
    at 0.5, as VRM apps do)."""
    expressions = rig.data.vrm_addon_extension.vrm1.expressions
    values = dict(base_values)
    for name, weight in weights.items():
        expression = getattr(expressions.preset, name, None) or next(
            (custom for custom in expressions.custom if custom.custom_name == name), None)
        if expression is None or weight <= 0:
            continue
        if expression.is_binary:
            weight = 1.0 if weight > 0.5 else 0.0
        for bind in expression.morph_target_binds:
            key = (bind.node.mesh_object_name, bind.index)
            values[key] = min(1.0, values.get(key, 0.0) + bind.weight * weight)
    for (object_name, index), value in values.items():
        bpy.data.objects[object_name].data.shape_keys.key_blocks[index].value = value


def render(output, first, last, scale):
    """Build the set and render frames first..last from the saved poses with EEVEE."""
    poses = numpy.load(output / "poses.npy")
    names = (output / "bones.txt").read_text().split("\n")
    build_set()
    extension = rig.data.vrm_addon_extension
    extension.spring_bone1.enable_animation = False
    extension.vrm1.look_at.enable_preview = False
    camera = bpy.data.objects.new("_ShowCam", bpy.data.cameras.new("_ShowCam"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    focus = add_empty("_Focus")
    camera.data.dof.use_dof = True
    camera.data.dof.focus_object = focus
    camera.data.clip_start = 0.05
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 48
    scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
    scene.render.resolution_percentage = scale
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"
    scene.render.image_settings.file_format = "PNG"
    base_values = {}
    for expression in [*(getattr(rig.data.vrm_addon_extension.vrm1.expressions.preset, name) for name in (
            "happy", "angry", "sad", "relaxed", "surprised", "aa", "ih", "ou", "ee", "oh", "blink", "blink_left",
            "blink_right")), *rig.data.vrm_addon_extension.vrm1.expressions.custom]:
        for bind in expression.morph_target_binds:
            key = bpy.data.objects[bind.node.mesh_object_name].data.shape_keys.key_blocks[bind.index]
            base_values[(bind.node.mesh_object_name, bind.index)] = key.value
    (output / "frames").mkdir(exist_ok=True)
    for frame in range(first, min(last, FRAMES - 1) + 1):
        time = frame / FPS
        turn = sample(BODY, time, mix_numbers).get("turn", 0)
        rig.matrix_world = Matrix.Rotation(math.radians(turn), 4, "Z")
        for index, name in enumerate(names):
            rig.pose.bones[name].matrix_basis = Matrix(poses[frame, index].tolist())
        apply_face(face_weights(time), base_values)
        bpy.context.view_layer.update()
        head = rig.matrix_world @ rig.pose.bones["J_Bip_C_Head"].head
        eyes = rig.matrix_world @ (
            (rig.pose.bones["J_Adj_L_FaceEye"].head + rig.pose.bones["J_Adj_R_FaceEye"].head) / 2)
        location, aim, lens, fstop = camera_placement(time)
        aim = Vector((head.x * 0.7, head.y * 0.7, aim.z + (head.z - 1.40) * 0.7))
        camera.location = location
        direction = (aim - location).normalized()
        rotation = direction.to_track_quat("-Z", "Y")
        handheld = Matrix.Rotation(math.radians(0.25 * wiggle(time, 1.1, 6.0)), 3, "X") @ Matrix.Rotation(
            math.radians(0.25 * wiggle(time, 0.9, 7.0)), 3, "Y")
        camera.rotation_euler = (rotation.to_matrix() @ handheld).to_euler()
        camera.data.lens = lens
        camera.data.dof.aperture_fstop = fstop
        focus.location = eyes
        scene.render.filepath = str(output / "frames" / f"{frame:04d}.png")
        bpy.ops.render.render(write_still=True)
        print("RENDERED", frame, flush=True)


def main():
    """Parse the command line and run the simulate or render pass."""
    arguments = sys.argv[sys.argv.index("--") + 1:]
    mode, output = arguments[0], Path(arguments[1])
    options = dict(argument[2:].split("=", 1) for argument in arguments[2:] if argument.startswith("--"))
    output.mkdir(parents=True, exist_ok=True)
    if mode == "simulate":
        simulate(output)
    else:
        first, _, last = options.get("frames", f"0-{FRAMES - 1}").partition("-")
        render(output, int(first), int(last), int(options.get("scale", 100)))


main()
