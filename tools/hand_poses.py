"""Hand-gesture pose library for the VRoid rig: builds each common VTuber gesture as a static pose of the arms, hands
and fingers, exports it as a VRM Animation (.vrma) and can render a preview of it.

Run: Blender -b v3/work/s5_expr15.blend -P v3/tools/hand_poses.py -- OUTDIR [--preview=DIR] [--only=NAME,NAME]
     [--blend=DIR] [--eevee]
Each gesture becomes OUTDIR/<name>.vrma: a 1 s hold (HOLD_FRAMES at the scene's 24 fps) with rotation tracks for the
upper arms, forearms, hands and fingers only, so an app can lay it over face and body tracking. --preview renders
DIR/<name>.png (front) and DIR/<name>_3q.png (three-quarter from her right). --blend saves the posed scene to
DIR/<name>.blend (for render.py or a look in the UI). Every gesture prints a REPORT line: how far the hand missed its
target, how deep any hand vertex sinks into the face, torso, hair or the other hand, and wrist and forearm angles.

How a pose is built: a finger shape (SHAPES: degrees per joint) curls the fingers; the hand is then placed rigidly so
that one landmark (a fingertip, pad, palm point, picked from the body mesh, not a bone tip) lands on a target (a point
in space, a point on the skin found by a ray, or a point on the other hand), turned so that the finger direction and
palm normal follow the table; a two-bone IK puts the elbow toward a hint and gives the forearm the hand's twist (the
wrist only bends). Contact checks then push the hand out of the face, torso, hair or the other hand until no vertex is
more than CONTACT_TOLERANCE inside.

Conventions: the character faces -Y, her left is +X, the rest pose is a T-pose with palms down. The tables use
lateral coordinates: x points outward on that hand's side (her left hand: +X, her right hand: -X); y and z are world.
A hand has F (finger direction, along the metacarpals), T (thumb side) and N (palm normal, the way the palm faces); at
rest F = (1, 0, 0), T = (0, -1, 0) and N = (0, 0, -1) in lateral coordinates. One-hand gestures use her right hand;
her left hand then hangs relaxed (IDLE).
"""
import json
import math
import struct
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

SIGN = {"L": 1.0, "R": -1.0}  # side -> world x sign of "outward"
DIGITS = ("Index", "Middle", "Ring", "Little")
FINGERS = ("Thumb",) + DIGITS
REST_F, REST_T, REST_N = Vector((1, 0, 0)), Vector((0, -1, 0)), Vector((0, 0, -1))
THUMB_TOWARD = Vector((0.5, 0.8, -0.2))  # thumb flexion moves its tip back across the fingers, a little under the palm
HOLD_FRAMES = 25  # 1 s at 24 fps
CONTACT_TOLERANCE = 0.0005  # m a hand vertex may sit inside a surface after the push-out
CONTACT_GAP = 0.001  # m between a touching landmark and the surface it is aimed at
ELBOW_SWING = 60  # degrees the elbow may move around the shoulder-wrist line from its hint to untwist the forearm
EXPORTED_PARTS = ("UpperArm", "LowerArm", "Hand", "Thumb", "Index", "Middle", "Ring", "Little")  # VRM human bones kept

FIST = (75, 95, 65)
SHAPES = {  # finger -> (MCP, PIP, DIP curl[, spread]) in degrees, + toward the palm / toward the thumb side;
    # Thumb -> (flex, abduct, flex 2, flex 3[, twist]): flex moves it across the palm (THUMB_TOWARD), abduct out of the
    # palm plane toward the palm side. "touch" solves the thumb so its pad lands on another landmark (plus an offset).
    "relaxed": {"Index": (12, 18, 8), "Middle": (16, 24, 10), "Ring": (20, 28, 12), "Little": (24, 30, 14),
                "Thumb": (10, 15, 10, 5)},
    "flat": {"Index": (0, 0, 0, -2), "Middle": (0, 0, 0), "Ring": (0, 0, 0, 2), "Little": (0, 0, 0, 4),
             "Thumb": (-5, 5, 0, 0)},
    "cupped": {"Index": (8, 12, 6, -2), "Middle": (8, 12, 6), "Ring": (9, 12, 6, 2), "Little": (10, 12, 6, 4),
               "Thumb": (0, 12, 6, 0)},
    "open": {"Index": (0, 0, 0, 12), "Middle": (0, 0, 0), "Ring": (2, 0, 0, -10), "Little": (4, 0, 0, -20),
             "Thumb": (-25, 0, 0, 0)},
    "fist": {**{digit: FIST for digit in DIGITS}, "Thumb": (50, 0, 45, 45)},
    "thumbs_up": {**{digit: FIST for digit in DIGITS}, "Thumb": (-35, 15, 0, 0)},
    "peace": {"Index": (0, 0, 0, 10), "Middle": (0, 0, 0, -8), "Ring": FIST, "Little": FIST,
              "Thumb": (55, 10, 40, 40)},
    "point": {"Index": (0, 0, 0), "Middle": FIST, "Ring": FIST, "Little": FIST, "Thumb": (45, 0, 45, 40)},
    "gun": {"Index": (0, 0, 0), "Middle": FIST, "Ring": FIST, "Little": FIST, "Thumb": (-30, 10, 0, 0)},
    "horns": {"Index": (0, 0, 0, 5), "Middle": FIST, "Ring": FIST, "Little": (0, 0, 0, -10),
              "Thumb": (55, 10, 45, 40)},
    "love_you": {"Index": (0, 0, 0, 5), "Middle": FIST, "Ring": FIST, "Little": (0, 0, 0, -10),
                 "Thumb": (-30, 0, 0, 0)},
    "ok": {"Index": (35, 65, 40), "Middle": (5, 5, 0, 0), "Ring": (8, 8, 4, -8), "Little": (12, 10, 5, -16),
           "Thumb": (30, 20, 20, 10), "touch": ("Index_pad", (0, 0, 0))},
    "finger_heart": {"Index": (75, 40, 10), "Middle": FIST, "Ring": FIST, "Little": FIST,
                     "Thumb": (-10, 20, 5, 0), "touch": ("Index_side", (0, 0, 0.003))},
    "pinch": {"Index": (40, 45, 20), "Middle": FIST, "Ring": FIST, "Little": FIST,
              "Thumb": (20, 20, 10, 5), "touch": ("Index_pad", (0, 0, -0.012))},
    "cat": {"Index": (35, 85, 55), "Middle": (35, 85, 55), "Ring": (38, 85, 55), "Little": (40, 85, 55),
            "Thumb": (30, 20, 20, 20)},
    "heart_half": {"Index": (55, 50, 20, -2), "Middle": (60, 55, 20), "Ring": (65, 60, 20, 2),
                   "Little": (70, 60, 20, 4), "Thumb": (-20, 25, 0, 0)},
}

IDLE = {"shape": "relaxed", "anchor": "wrist", "at": (0.175, -0.03, 0.89), "fingers": (0.1, -0.15, -1),
        "palm": (-1, 0.2, 0), "elbow": (0.3, 0.4, -1), "touch": ("torso",)}


def face(x, z, toward=(0, 1, 0), gap=CONTACT_GAP):
    """Target on the face skin: the first hit of a ray aimed at lateral x and height z on the face, coming from the
    front (or along toward), lifted off the skin by gap."""
    start = Vector((x, -0.035, z)) - Vector(toward).normalized() * 0.5
    return {"surface": "face", "from": tuple(start), "toward": toward, "gap": gap}


GESTURES = {  # name -> {side: hand spec}; a hand spec: shape, anchor landmark, at (lateral point or surface target),
    # fingers / palm (lateral directions; palm "surface" faces into the surface hit, "hand" onto the other hand), or
    # align (landmark pair, direction) instead of fingers; elbow (pole hint); touch (surfaces the hand must not sink
    # into: face, torso, hair, midline = the mirrored other hand, hand:L); push ({surface: lateral direction} to back
    # out of that surface, default its normal).
    "peace": {"R": {"shape": "peace", "anchor": "palm", "at": (0.15, -0.14, 1.40), "fingers": (0.1, 0, 1),
                    "palm": (0, -1, 0), "elbow": (1, 0.3, -1)}},
    "thumbs_up": {"R": {"shape": "thumbs_up", "anchor": "wrist", "at": (0.10, -0.24, 1.18),
                        "fingers": (-0.25, -0.95, 0), "palm": (-1, 0, 0), "elbow": (1, 0.5, -1)}},
    "finger_heart": {"R": {"shape": "finger_heart", "anchor": "wrist", "at": (0.13, -0.17, 1.32),
                           "fingers": (0, 0, 1), "palm": (0.6, -0.8, 0), "elbow": (1, 0.3, -1)}},
    "ok": {"R": {"shape": "ok", "anchor": "palm", "at": (0.16, -0.16, 1.32), "fingers": (0.1, 0, 1),
                 "palm": (0, -1, 0), "elbow": (1, 0.3, -1)}},
    "point": {"R": {"shape": "point", "anchor": "wrist", "at": (0.12, -0.25, 1.22), "fingers": (0.3, -1, 0.2),
                    "palm": (-0.7, 0, -0.7), "elbow": (1, 0.3, -1)}},
    "point_up": {"R": {"shape": "point", "anchor": "palm", "at": (0.15, -0.15, 1.38), "fingers": (0, 0, 1),
                       "palm": (-0.4, -1, 0), "elbow": (1, 0.3, -1)}},
    "wave": {"R": {"shape": "open", "anchor": "palm", "at": (0.22, -0.06, 1.45), "fingers": (0.15, 0, 1),
                   "palm": (0, -1, 0), "elbow": (1, 0.2, -0.6)}},
    "fist": {"R": {"shape": "fist", "anchor": "wrist", "at": (0.14, -0.15, 1.18), "fingers": (0, 0, 1),
                   "palm": (0, 1, 0), "elbow": (1, 0.3, -1)}},
    "finger_gun": {"R": {"shape": "gun", "anchor": "wrist", "at": (0.14, -0.22, 1.22), "fingers": (0.7, -1, 0.15),
                         "palm": (-1, 0, 0), "elbow": (1, 0.3, -1)}},
    "cat_paw": {"R": {"shape": "cat", "anchor": "wrist", "at": (0.13, -0.15, 1.38), "fingers": (0.1, -1, -0.3),
                      "palm": (0, 0.3, -1), "elbow": (1, 0.3, -1), "swing": 0}},
    "rock_horns": {"R": {"shape": "horns", "anchor": "wrist", "at": (0.15, -0.14, 1.30), "fingers": (0.1, 0, 1),
                         "palm": (0, 1, 0), "elbow": (1, 0.3, -1)}},
    "love_you": {"R": {"shape": "love_you", "anchor": "palm", "at": (0.15, -0.14, 1.36), "fingers": (0.1, 0, 1),
                       "palm": (0, -1, 0), "elbow": (1, 0.3, -1)}},
    "pinch": {"R": {"shape": "pinch", "anchor": "wrist", "at": (0.14, -0.20, 1.30), "fingers": (0, -0.7, 0.7),
                    "palm": (-1, 0, 0), "elbow": (1, 0.3, -1)}},
    "shush": {"R": {"shape": "point", "anchor": "Index_pad2", "at": face(0.0, 1.405), "fingers": (0, 0.45, 0.9),
                    "palm": (0, 0.9, -0.45), "elbow": (0.6, 0.2, -1), "touch": ("face",)}},
    "salute": {"R": {"shape": "flat", "anchor": "Index_tip", "at": face(0.07, 1.49), "fingers": (-0.5, 0.25, 0.4),
                     "palm": (0, -0.6, -0.8), "elbow": (1, 0, 0.2), "touch": ("face", "hair")}},
    "thinking": {"R": {"shape": "gun", "anchor": "Thumb_pad", "at": {"surface": "face", "from": (0.02, -0.05, 1.25),
                                                                     "toward": (0, 0, 1), "gap": CONTACT_GAP},
                       "fingers": (0.2, -0.2, 1), "palm": (-0.5, -1, 0), "elbow": (0.5, -0.2, -1),
                       "touch": ("face", "torso"), "push": {"torso": (0, -1, 0)}}},
    "hand_heart": {side: {"shape": "heart_half", "anchor": "Index_tip", "at": (0.001, -0.25, 1.28),
                          "align": (("Index_tip", "Thumb_tip"), (0, 0, -1)), "palm": (-0.7, -0.7, 0),
                          "elbow": (1, 0.3, -1), "touch": ("midline",)} for side in "LR"},
    "double_peace": {side: {"shape": "peace", "anchor": "palm", "at": (0.15, -0.14, 1.40), "fingers": (0.1, 0, 1),
                            "palm": (0, -1, 0), "elbow": (1, 0.3, -1)} for side in "LR"},
    "double_finger_heart": {side: {"shape": "finger_heart", "anchor": "wrist", "at": (0.13, -0.17, 1.32),
                                   "fingers": (0, 0, 1), "palm": (0.6, -0.8, 0), "elbow": (1, 0.3, -1)}
                            for side in "LR"},
    "double_thumbs_up": {side: {"shape": "thumbs_up", "anchor": "wrist", "at": (0.13, -0.24, 1.18),
                                "fingers": (-0.25, -0.95, 0), "palm": (-1, 0, 0), "elbow": (1, 0.5, -1)}
                         for side in "LR"},
    "praying": {side: {"shape": "flat", "anchor": "palm", "at": (0.001, -0.20, 1.30), "fingers": (0, -0.15, 1),
                       "palm": (-1, 0, 0), "elbow": (0.6, 0.2, -1), "touch": ("midline",)} for side in "LR"},
    "clap": {side: {"shape": "flat", "anchor": "palm", "at": (0.001, -0.25, 1.15), "fingers": (0, -0.7, 0.7),
                    "palm": (-1, 0, 0), "elbow": (0.6, 0.2, -1), "touch": ("midline",)} for side in "LR"},
    "cheek_squish": {side: {"shape": "cupped", "anchor": "heel", "at": face(0.03, 1.38), "fingers": (0.35, 0.25, 1),
                            "palm": "surface", "elbow": (0.3, -0.3, -1), "touch": ("face", "torso"),
                            "push": {"torso": (0, -1, 0)}} for side in "LR"},
    "chin_rest": {side: {"shape": "cupped", "anchor": "heel", "at": {"surface": "face", "from": (0.012, -0.06, 1.25),
                                                                      "toward": (0, 0, 1), "gap": CONTACT_GAP},
                         "fingers": (0.55, -0.3, 0.8), "palm": (-0.5, 0, 1), "elbow": (0.3, -0.3, -1),
                         "touch": ("face", "torso", "midline"), "push": {"torso": (0, -1, 0)}} for side in "LR"},
    "cover_mouth": {side: {"shape": "cupped", "anchor": "Index_pad2", "at": face(0.02, 1.398),
                           "fingers": (-0.5, -0.1, 0.85), "palm": "surface", "elbow": (0.3, -0.3, -1),
                           "touch": ("face", "midline")} for side in "LR"},
    "heart_over_chest": {
        "L": {"shape": "cupped", "anchor": "palm", "at": {"surface": "torso", "from": (0.07, -0.5, 1.20),
                                                           "toward": (0, 1, 0), "gap": CONTACT_GAP},
              "fingers": (-0.5, 0, 0.85), "palm": "surface", "elbow": (0.6, 0, -1), "touch": ("torso",)},
        "R": {"shape": "cupped", "anchor": "palm", "at": {"hand": "L", "landmark": "back", "gap": CONTACT_GAP},
              "fingers": (-0.7, 0, 0.7), "palm": "hand", "elbow": (0.2, -0.3, -1), "touch": ("torso", "hand:L")}},
    "nya": {side: {"shape": "cat", "anchor": "wrist", "at": (0.12, -0.15, 1.38), "fingers": (0.1, -1, -0.3),
                   "palm": (0, 0.3, -1), "elbow": (1, 0.3, -1), "swing": 0} for side in "LR"},
    "ganbaru": {side: {"shape": "fist", "anchor": "wrist", "at": (0.10, -0.20, 1.12), "fingers": (0, 0, 1),
                       "palm": (0, 1, 0), "elbow": (0.6, 0.3, -1)} for side in "LR"},
    "maru": {side: {"shape": "flat", "anchor": "Middle_tip", "at": (0.001, -0.03, 1.64),
                    "fingers": (-1, 0, -0.35), "palm": (-0.3, 0, -1), "elbow": (1, 0.1, 0.2),
                    "touch": ("midline",)} for side in "LR"},
}

rig = bpy.data.objects["Armature"]
rest_matrix = {bone.name: bone.matrix_local.copy() for bone in rig.data.bones}


def lateral(side, vector):
    """Convert a point or direction between lateral and world coordinates (the same flip both ways): x is mirrored
    for her right side."""
    return Vector((vector[0] * SIGN[side], vector[1], vector[2]))


def bone(side, part):
    """Name of a VRoid humanoid bone on one side, e.g. bone("L", "Index1") -> "J_Bip_L_Index1"."""
    return f"J_Bip_{side}_{part}"


def hand_bones(side):
    """The hand bone and every finger bone of one side, parents before children."""
    return [bone(side, "Hand")] + [bone(side, f"{finger}{joint}") for finger in FINGERS for joint in "123"]


def skin_weights(obj, bone_names=None):
    """Per-vertex skinning weights of a mesh as {vertex index: [(bone name, weight)]}, normalized, optionally only for
    vertices that carry at least half their weight on bone_names."""
    names = {group.index: group.name for group in obj.vertex_groups}
    weights = {}
    for vertex in obj.data.vertices:
        pairs = [(names[element.group], element.weight) for element in vertex.groups
                 if element.weight > 0 and names[element.group] in rest_matrix]
        total = sum(weight for _, weight in pairs)
        if total <= 0:
            continue
        if bone_names is not None and sum(weight for name, weight in pairs if name in bone_names) < 0.5 * total:
            continue
        weights[vertex.index] = [(name, weight / total) for name, weight in pairs]
    return weights


body = bpy.data.objects["Body"]
HAND_VERTICES = {side: skin_weights(body, set(hand_bones(side))) for side in "LR"}


def find_landmarks(side):
    """Pick the body-mesh vertices that stand for fingertips, pads, nails and palm points on one hand, so contacts are
    aimed at the skin rather than at bone tips (the distal bones stop 13 mm short of the fingertip). Returns
    {name: (bone name, rest world position)}; "wrist" is the hand bone's head."""
    by_bone = {}
    for index, pairs in HAND_VERTICES[side].items():
        name, _ = max(pairs, key=lambda pair: pair[1])
        by_bone.setdefault(name, []).append(lateral(side, body.matrix_world @ body.data.vertices[index].co))
    landmarks = {}

    def keep(name, bone_name, position):
        """Store one landmark, converting its lateral rest position back to world coordinates."""
        landmarks[name] = (bone_name, lateral(side, position))

    for finger in FINGERS:
        for joint in "23":
            bone_name = bone(side, f"{finger}{joint}")
            head = lateral(side, rest_matrix[bone_name].translation)
            direction = lateral(side, rest_matrix[bone_name].to_3x3() @ Vector((0, 1, 0))).normalized()
            palm_side = THUMB_TOWARD.normalized() if finger == "Thumb" else REST_N
            radial = REST_T
            points = by_bone[bone_name]

            def along(point):
                """Distance of a point along the bone from its head."""
                return (point - head).dot(direction)

            middle = 0.010 if joint == "3" else rig.data.bones[bone_name].length * 0.5
            suffix = "" if joint == "3" else "2"
            keep(f"{finger}_pad{suffix}", bone_name, max(points, key=lambda point: point.dot(palm_side)
                                                          - 3 * abs(along(point) - middle)))
            keep(f"{finger}_nail{suffix}", bone_name, max(points, key=lambda point: -point.dot(palm_side)
                                                           - 3 * abs(along(point) - middle)))
            keep(f"{finger}_side{suffix}", bone_name, max(points, key=lambda point: point.dot(radial)
                                                           - 3 * abs(along(point) - middle)))
            if joint == "3":
                keep(f"{finger}_tip", bone_name, max(points, key=along))
    hand_name = bone(side, "Hand")
    head = lateral(side, rest_matrix[hand_name].translation)
    points = by_bone[hand_name] + by_bone.get(bone(side, "Middle1"), [])

    def near(point, x, y):
        """Horizontal distance from a point to (x, y), lateral coordinates."""
        return math.hypot(point.x - x, point.y - y)

    keep("palm", hand_name, max(points, key=lambda point: -point.z - near(point, head.x + 0.04, 0.022)))
    keep("back", hand_name, max(points, key=lambda point: point.z - near(point, head.x + 0.04, 0.022)))
    keep("heel", hand_name, max(points, key=lambda point: -point.z - near(point, head.x + 0.012, 0.025)))
    keep("knuckle", hand_name, max(points, key=lambda point: point.z - near(point, head.x + 0.064, 0.022)))
    landmarks["wrist"] = (hand_name, rest_matrix[hand_name].translation.copy())
    return landmarks


LANDMARKS = {side: find_landmarks(side) for side in "LR"}


def rotation_about(bone_name, world_axis, degrees):
    """Pose-basis rotation of degrees about an axis given in the rest armature frame (the bone's own frame follows
    its parents, so a curl stays a curl whatever the arm does)."""
    local_axis = (rest_matrix[bone_name].to_3x3().inverted() @ world_axis).normalized()
    return Matrix.Rotation(math.radians(degrees), 4, local_axis)


def rest_direction(bone_name):
    """Unit direction of a bone at rest, armature space."""
    return (rest_matrix[bone_name].to_3x3() @ Vector((0, 1, 0))).normalized()


def thumb_bases(side, values):
    """Pose bases of the three thumb bones for (flex, abduct, flex 2, flex 3[, twist]) in degrees."""
    flex, abduct, flex2, flex3, *rest = values
    twist = rest[0] if rest else 0.0
    toward = lateral(side, THUMB_TOWARD)
    palm = lateral(side, REST_N)
    bases = {}
    for joint, degrees in (("1", flex), ("2", flex2), ("3", flex3)):
        name = bone(side, f"Thumb{joint}")
        direction = rest_direction(name)
        basis = rotation_about(name, direction.cross(toward), degrees)
        if joint == "1":
            basis = (rotation_about(name, direction.cross(palm), abduct) @ basis
                     @ rotation_about(name, direction, twist))
        bases[name] = basis
    return bases


def finger_bases(side, shape):
    """Pose bases of every finger bone for a named shape (without solving a thumb touch)."""
    bases = {}
    palm, thumb_side = lateral(side, REST_N), lateral(side, REST_T)
    for digit in DIGITS:
        curls = SHAPES[shape].get(digit, (0, 0, 0))
        spread = curls[3] if len(curls) > 3 else 0.0
        for joint, degrees in zip("123", curls[:3]):
            name = bone(side, f"{digit}{joint}")
            direction = rest_direction(name)
            basis = rotation_about(name, direction.cross(palm), degrees)
            if joint == "1":
                basis = rotation_about(name, direction.cross(thumb_side), spread) @ basis
            bases[name] = basis
    bases.update(thumb_bases(side, SHAPES[shape].get("Thumb", (0, 0, 0, 0))))
    return bases


def rest_hand_poses(side, bases):
    """Armature-space pose matrices of the hand and finger bones with the hand itself at rest."""
    hand_name = bone(side, "Hand")
    poses = {hand_name: rest_matrix[hand_name]}
    for finger in FINGERS:
        parent = hand_name
        for joint in "123":
            name = bone(side, f"{finger}{joint}")
            poses[name] = poses[parent] @ rest_matrix[parent].inverted() @ rest_matrix[name] @ bases[name]
            parent = name
    return poses


def landmark_position(side, name, poses):
    """World position of a hand landmark given armature-space pose matrices of its bone."""
    bone_name, position = LANDMARKS[side][name]
    return poses[bone_name] @ rest_matrix[bone_name].inverted() @ position


def solve_thumb(side, shape, bases):
    """Turn the thumb so its pad lands on the shape's touch landmark (plus a lateral offset in the rest hand frame):
    coordinate descent on (flex, abduct, flex 2, flex 3), with a small pull toward the table's starting values so the
    thumb stays natural. Returns the residual distance in m."""
    target_name, offset = SHAPES[shape]["touch"]
    start = list(SHAPES[shape]["Thumb"])[:4]
    target = landmark_position(side, target_name, rest_hand_poses(side, bases)) + lateral(side, offset)
    limits = ((-45, 70), (-20, 70), (-15, 80), (-15, 85))

    def cost(values):
        """Squared pad-to-target distance plus the pull toward the starting values."""
        trial = dict(bases)
        trial.update(thumb_bases(side, values))
        pad = landmark_position(side, "Thumb_pad", rest_hand_poses(side, trial))
        return (pad - target).length_squared + 2e-9 * sum((a - b) ** 2 for a, b in zip(values, start))

    values, best = list(start), cost(start)
    for step in (8.0, 4.0, 2.0, 1.0, 0.5, 0.25):
        improved = True
        while improved:
            improved = False
            for index in range(4):
                for delta in (step, -step):
                    trial = list(values)
                    trial[index] = min(max(trial[index] + delta, limits[index][0]), limits[index][1])
                    trial_cost = cost(trial)
                    if trial_cost < best:
                        values, best, improved = trial, trial_cost, True
    bases.update(thumb_bases(side, values))
    pad = landmark_position(side, "Thumb_pad", rest_hand_poses(side, bases))
    return (pad - target).length, values


def frame_rotation(local_primary, local_secondary, world_primary, world_secondary):
    """Rotation that takes local_primary exactly onto world_primary and local_secondary as close as it can get to
    world_secondary (both pairs orthonormalized)."""
    def basis(primary, secondary):
        """Orthonormal 3x3 whose columns are primary, the part of secondary across it, and their cross product."""
        first = Vector(primary).normalized()
        second = (Vector(secondary) - first * first.dot(secondary)).normalized()
        return Matrix((first, second, first.cross(second))).transposed()
    return basis(world_primary, world_secondary) @ basis(local_primary, local_secondary).transposed()


def build_bvh(objects, keep_polygon):
    """BVH tree of the given meshes in their current posed shape, keeping only polygons keep_polygon(polygon, material
    name, vertex weights) accepts."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points, polygons = [], []
    for obj in objects:
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        slots = [slot.material.name if slot.material else "" for slot in obj.material_slots]
        weights = skin_weights(obj)
        offset = len(points)
        points.extend(obj.matrix_world @ vertex.co for vertex in mesh.vertices)
        for polygon in mesh.polygons:
            material = slots[polygon.material_index] if slots else ""
            if keep_polygon(polygon, material, weights):
                polygons.append(tuple(offset + index for index in polygon.vertices))
        evaluated.to_mesh_clear()
    return BVHTree.FromPolygons(points, polygons)


ARM_WORDS = ("Shoulder", "Arm", "Hand", "Thumb", "Index", "Middle", "Ring", "Little")


def not_arm(polygon, weights):
    """True when no vertex of the polygon is moved noticeably by an arm, hand or finger bone (sleeves and hands are
    left out of the face and torso surfaces)."""
    return all(sum(weight for name, weight in weights.get(index, []) if any(word in name for word in ARM_WORDS))
               < 0.3 for index in polygon.vertices)


SURFACES = {
    "face": build_bvh([bpy.data.objects["Face"]],
                      lambda polygon, material, weights: "Face_00_SKIN" in material or "FaceMouth" in material),
    "torso": build_bvh([bpy.data.objects[name] for name in ("Puffer", "Cardigan", "Body", "Choker", "Skirt")],
                       lambda polygon, material, weights: "Lining" not in material and not_arm(polygon, weights)),
    "hair": build_bvh([bpy.data.objects["Hair"]], lambda polygon, material, weights: True),
}


def posed_hand_points(side, poses):
    """World positions of one hand's skin vertices under the given pose matrices (linear blend skinning, as the
    armature modifier does; bones not in poses stay at rest)."""
    skinning = {}
    points = []
    for index, pairs in HAND_VERTICES[side].items():
        rest_position = body.matrix_world @ body.data.vertices[index].co
        total = Vector((0, 0, 0))
        for name, weight in pairs:
            if name not in skinning:
                skinning[name] = poses[name] @ rest_matrix[name].inverted() if name in poses else Matrix.Identity(4)
            total += weight * (skinning[name] @ rest_position)
        points.append(total)
    return points


def crossings(tree, point, direction, reach=0.5):
    """Number of times a ray from point along direction crosses a surface within reach."""
    count, origin = 0, point
    while True:
        location, _, _, distance = tree.ray_cast(origin, direction, reach)
        if location is None:
            return count
        count += 1
        origin = location + direction * 1e-5


PARITY_RAYS = (Vector((0.31, 0.22, 0.93)).normalized(), Vector((-0.7, 0.6, -0.39)).normalized())


def depth_inside(points, tree, reach=0.03, closed=False):
    """Deepest distance (m) of any point inside a surface: nearest face within reach, on its inner side. For a closed
    surface (a hand) the point must also be inside by ray parity in two directions, since at sharp creases between
    fingers the nearest face can face away from an outside point."""
    deepest = 0.0
    for point in points:
        location, normal, _, distance = tree.find_nearest(point, reach)
        if location is None or (point - location).dot(normal) >= 0 or distance <= deepest:
            continue
        if closed and not all(crossings(tree, point, direction) % 2 for direction in PARITY_RAYS):
            continue
        deepest = distance
    return deepest


def hand_tree(side, poses):
    """BVH of one posed hand's skin, for checking the other hand against it."""
    points = posed_hand_points(side, poses)
    order = {index: position for position, index in enumerate(HAND_VERTICES[side])}
    polygons = [tuple(order[index] for index in polygon.vertices) for polygon in body.data.polygons
                if all(index in order for index in polygon.vertices)]
    return BVHTree.FromPolygons(points, polygons)


def resolve_target(side, spec, poses):
    """World target point and the outward surface normal there (None for a point in space) for a hand spec's "at"."""
    at = spec["at"]
    if isinstance(at, dict) and "surface" in at:
        origin = lateral(side, at["from"])
        direction = lateral(side, at["toward"]).normalized()
        location, normal, _, _ = SURFACES[at["surface"]].ray_cast(origin, direction, 2.0)
        if location is None:
            raise ValueError(f"ray for {spec} missed the {at['surface']}")
        normal = normal if normal.dot(direction) < 0 else -normal
        return location + normal * at["gap"], normal
    if isinstance(at, dict) and "hand" in at:
        other = at["hand"]
        back = landmark_position(other, at["landmark"], poses)
        outward = -(poses[bone(other, "Hand")].to_3x3() @ rest_matrix[bone(other, "Hand")].to_3x3().inverted()
                    @ lateral(other, REST_N)).normalized()
        return back + outward * at["gap"], outward
    return lateral(side, at), None


def hand_vector(side, name, rest_poses):
    """A direction in the rest hand frame: "F", "T", "N", or the vector between two landmarks."""
    if isinstance(name, tuple):
        return landmark_position(side, name[1], rest_poses) - landmark_position(side, name[0], rest_poses)
    return lateral(side, {"F": REST_F, "T": REST_T, "N": REST_N}[name])


def place_hand(side, spec, bases, target, normal, poses):
    """Rigid transform that carries the rest hand (with its fingers already shaped) so the anchor landmark sits on
    target and the hand is turned as the spec asks."""
    rest_poses = rest_hand_poses(side, bases)
    primary_name, primary_direction = spec.get("align", ("F", spec.get("fingers")))
    primary_world = lateral(side, primary_direction)
    palm = spec["palm"]
    if palm == "surface":
        palm_world = -normal
    elif palm == "hand":
        palm_world = -normal
    else:
        palm_world = lateral(side, palm)
    rotation = frame_rotation(hand_vector(side, primary_name, rest_poses), hand_vector(side, "N", rest_poses),
                              primary_world, palm_world).to_4x4()
    anchor = landmark_position(side, spec["anchor"], rest_poses)
    return Matrix.Translation(target) @ rotation @ Matrix.Translation(-anchor)


def solve_arm(side, hand_matrix, pole):
    """Two-bone IK from the shoulder to the wrist: the elbow bends toward the pole (a world direction), the upper arm
    rolls so the elbow hinges in that plane, the forearm takes the hand's twist and the wrist only bends. Returns
    ({bone: pose matrix}, reach shortfall in m)."""
    upper, lower, hand = bone(side, "UpperArm"), bone(side, "LowerArm"), bone(side, "Hand")
    shoulder = rest_matrix[upper].translation
    upper_length = (rest_matrix[lower].translation - shoulder).length
    lower_length = (rest_matrix[hand].translation - rest_matrix[lower].translation).length
    reach = hand_matrix.translation - shoulder
    distance = min(max(reach.length, abs(upper_length - lower_length) + 1e-4), upper_length + lower_length - 1e-4)
    toward = reach.normalized()
    across = (pole - toward * pole.dot(toward)).normalized()
    cosine = (upper_length ** 2 + distance ** 2 - lower_length ** 2) / (2 * upper_length * distance)
    elbow = shoulder + upper_length * (toward * cosine + across * math.sqrt(max(0.0, 1 - cosine ** 2)))
    wrist = shoulder + toward * distance
    upper_axis = (elbow - shoulder).normalized()
    forearm = (wrist - elbow).normalized()
    bend = forearm - upper_axis * forearm.dot(upper_axis)
    bend = bend.normalized() if bend.length > 0.15 else -across
    upper_rotation = Matrix((upper_axis.cross(bend), upper_axis, bend)).transposed()
    hand_rotation = hand_matrix.to_3x3().normalized()
    hand_axis = hand_rotation @ Vector((0, 1, 0))
    lower_rotation = hand_axis.rotation_difference(forearm).to_matrix() @ hand_rotation
    poses = {upper: Matrix.Translation(shoulder) @ upper_rotation.to_4x4(),
             lower: Matrix.Translation(elbow) @ lower_rotation.to_4x4(),
             hand: Matrix.Translation(wrist) @ hand_rotation.to_4x4()}
    return poses, reach.length - distance


def chain_angles(side, poses):
    """Wrist bend and forearm twist (degrees) of a solved arm, for the report: bend is the angle between forearm and
    hand axes, twist the forearm's roll relative to a pure elbow hinge (0 = palm facing in with the elbow at 90)."""
    upper, lower, hand = (poses[bone(side, part)].to_3x3() for part in ("UpperArm", "LowerArm", "Hand"))
    wrist = math.degrees((lower @ Vector((0, 1, 0))).angle(hand @ Vector((0, 1, 0))))
    relative = (upper.inverted() @ lower).to_quaternion()
    twist = math.degrees(2 * math.atan2(relative.y, relative.w))
    twist = (twist + 180) % 360 - 180
    return wrist, twist


def choose_pole(side, spec, hand_matrix):
    """Elbow pole for a hand placement: the spec's elbow hint turned about the shoulder-wrist line (within ELBOW_SWING
    degrees, or the spec's swing) to where the forearm needs the least twist and the wrist no extreme bend, with a
    small cost for leaving the hint; a forearm turned 150 degrees or a wrist bent past 60 skins badly."""
    hint = lateral(side, spec.get("elbow", (0.6, 0.3, -1))).normalized()
    axis = hand_matrix.translation - rest_matrix[bone(side, "UpperArm")].translation
    best, best_cost = hint, None
    swing = spec.get("swing", ELBOW_SWING)
    for degrees in range(-swing, swing + 1, 10):
        pole = Matrix.Rotation(math.radians(degrees), 3, axis) @ hint
        arm_poses, _ = solve_arm(side, hand_matrix, pole)
        wrist, twist = chain_angles(side, arm_poses)
        cost = abs(twist) + 0.5 * abs(degrees) + 3 * max(0.0, wrist - 60)
        if best_cost is None or cost < best_cost:
            best, best_cost = pole, cost
    return best


def pose_side(side, spec, poses, notes):
    """Shape, place and push out one hand, adding its arm and finger pose matrices to poses."""
    bases = finger_bases(side, spec["shape"])
    if "touch" in SHAPES[spec["shape"]]:
        residual, values = solve_thumb(side, spec["shape"], bases)
        notes.append(f"{side}.thumb={residual * 1000:.1f}mm({','.join(f'{value:.0f}' for value in values)})")
    target, normal = resolve_target(side, spec, poses)
    pushes = {surface: lateral(side, direction).normalized() for surface, direction in spec.get("push", {}).items()}
    touch = spec.get("touch", ())
    for attempt in range(8):
        hand_matrix = place_hand(side, spec, bases, target, normal, poses) @ rest_matrix[bone(side, "Hand")]
        arm_poses, shortfall = solve_arm(side, hand_matrix, choose_pole(side, spec, hand_matrix))
        trial = dict(poses)
        trial.update(arm_poses)
        for name, basis in bases.items():
            parent = rig.data.bones[name].parent.name
            trial[name] = trial[parent] @ rest_matrix[parent].inverted() @ rest_matrix[name] @ basis
        points = posed_hand_points(side, trial)
        depths = {}
        for surface in touch:
            if surface == "midline":
                depths[surface] = max(0.0, max(-lateral(side, point).x for point in points))
            elif surface.startswith("hand:"):
                depths[surface] = depth_inside(points, hand_tree(surface[5:], poses), closed=True)
            else:
                depths[surface] = depth_inside(points, SURFACES[surface])
        deepest = max(depths.values(), default=0.0)
        if deepest <= CONTACT_TOLERANCE:
            break
        surface = max(depths, key=depths.get)
        direction = pushes.get(surface, lateral(side, (1, 0, 0)) if surface == "midline" else normal)
        target = target + (direction if direction is not None else lateral(side, (1, 0, 0))) * (
            deepest + 0.5 * CONTACT_TOLERANCE)
    poses.update(trial)
    wrist, twist = chain_angles(side, trial)
    notes.append(f"{side}.reach={shortfall * 1000:.0f}mm {side}.wrist={wrist:.0f} {side}.twist={twist:.0f} "
                 + " ".join(f"{side}.{surface}={depth * 1000:.1f}mm" for surface, depth in depths.items())
                 + f" {side}.pushes={attempt}")
    return bases


def apply_gesture(name):
    """Pose the rig for a gesture (both arms: the unlisted one hangs relaxed) and return the report notes."""
    for pose_bone in rig.pose.bones:
        pose_bone.matrix_basis = Matrix.Identity(4)
    specs = dict(GESTURES[name])
    for side in "LR":
        specs.setdefault(side, IDLE)
    poses, notes = {}, []
    finger_basis = {}
    for side in sorted(specs, key=lambda side: "hand" in str(specs[side].get("at"))):
        finger_basis.update(pose_side(side, specs[side], poses, notes))
    for side in "LR":
        for part in ("UpperArm", "LowerArm", "Hand"):
            name = bone(side, part)
            parent = rig.data.bones[name].parent.name
            parent_pose = poses.get(parent, rest_matrix[parent])
            basis = rest_matrix[name].inverted() @ rest_matrix[parent] @ parent_pose.inverted() @ poses[name]
            rig.pose.bones[name].rotation_quaternion = basis.to_quaternion()
    for bone_name, basis in finger_basis.items():
        rig.pose.bones[bone_name].rotation_quaternion = basis.to_quaternion()
    bpy.context.view_layer.update()
    for side in "LR":  # the exporter drops a track whose local rotation is identity; nudge (0.2 deg) so none is
        for bone_name in [bone(side, part) for part in ("UpperArm", "LowerArm")] + hand_bones(side):
            pose_bone = rig.pose.bones[bone_name]
            local = pose_bone.parent.matrix.inverted() @ pose_bone.matrix
            if local.to_quaternion().angle < 0.002:  # float32: smaller angles read as exactly 0
                pose_bone.rotation_quaternion = pose_bone.rotation_quaternion @ Matrix.Rotation(
                    0.003, 3, "X").to_quaternion()
                bpy.context.view_layer.update()
    return notes


def nearest_gap(points, tree, reach=0.05):
    """Smallest distance (m) from any point to a surface, within reach (reach when nothing is that close)."""
    distances = [tree.find_nearest(point, reach)[3] for point in points]
    return min((distance for distance in distances if distance is not None), default=reach)


def evaluated_check(name):
    """Measure the final posed meshes (depsgraph, not the solver's skinning) as one report string: for the face and
    torso the deepest hand vertex inside and the closest approach of the gesturing hands (so a touch is a gap of a
    millimetre or two, not a float), and for the two hands how deep one sinks into the other and how close they come."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = body.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    hands = {side: [body.matrix_world @ mesh.vertices[index].co for index in HAND_VERTICES[side]] for side in "LR"}
    evaluated.to_mesh_clear()
    gesturing = [point for side in GESTURES[name] for point in hands[side]]
    parts = []
    for surface in ("face", "torso"):
        depth = max(depth_inside(hands[side], SURFACES[surface]) for side in "LR")
        parts.append(f"{surface}={1000 * depth:.1f}mm(gap {1000 * nearest_gap(gesturing, SURFACES[surface]):.1f})")
    order = {index: position for position, index in enumerate(HAND_VERTICES["L"])}
    polygons = [tuple(order[index] for index in polygon.vertices) for polygon in body.data.polygons
                if all(index in order for index in polygon.vertices)]
    left_tree = BVHTree.FromPolygons(hands["L"], polygons)
    parts.append(f"hands={1000 * depth_inside(hands['R'], left_tree, closed=True):.1f}mm"
                 f"(gap {1000 * nearest_gap(hands['R'], left_tree):.1f})")
    return hands, " ".join(parts)


def keep_arm_tracks(path):
    """Rewrite a .vrma so its animation keeps only upper arm, forearm, hand and finger rotation tracks (the exporter
    writes every humanoid bone, which would pin the head, spine and legs to the rest pose over tracking)."""
    data = path.read_bytes()
    json_length = struct.unpack_from("<I", data, 12)[0]
    document = json.loads(data[20:20 + json_length])
    binary_chunk = data[20 + json_length:]
    human_bones = document["extensions"]["VRMC_vrm_animation"]["humanoid"]["humanBones"]
    kept_nodes = {entry["node"] for human_name, entry in human_bones.items()
                  if any(part in human_name for part in EXPORTED_PARTS)}
    animation = document["animations"][0]
    channels, samplers = [], []
    for channel in animation["channels"]:
        if channel["target"]["node"] in kept_nodes and channel["target"]["path"] == "rotation":
            samplers.append(animation["samplers"][channel["sampler"]])
            channels.append({**channel, "sampler": len(samplers) - 1})
    animation["channels"], animation["samplers"] = channels, samplers
    text = json.dumps(document, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    header = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(text) + len(binary_chunk))
    path.write_bytes(header + struct.pack("<II", len(text), 0x4E4F534A) + text + binary_chunk)
    return len(channels)


def export_vrma(path):
    """Key the current arm and finger pose as a HOLD_FRAMES hold, write it with the VRM add-on's VRMA exporter, then
    keep only the arm tracks. Returns the number of tracks kept."""
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, HOLD_FRAMES
    bpy.context.view_layer.objects.active = rig
    for side in "LR":
        for bone_name in [bone(side, part) for part in ("UpperArm", "LowerArm")] + hand_bones(side):
            rig.pose.bones[bone_name].keyframe_insert("rotation_quaternion", frame=1)
    result = bpy.ops.export_scene.vrma(filepath=str(path), armature_object_name=rig.name)
    action = rig.animation_data.action
    rig.animation_data.action = None
    bpy.data.actions.remove(action)
    if result != {"FINISHED"}:
        raise RuntimeError(f"VRMA export of {path} returned {result}")
    return keep_arm_tracks(path)


def render_preview(hands, path, direction, eevee):
    """Render the posed scene with an orthographic camera framed on the given hands' points and the face."""
    scene = bpy.context.scene
    face_object = bpy.data.objects["Face"]
    corners = [face_object.matrix_world @ Vector(corner) for corner in face_object.bound_box]
    points = corners + [point for side_points in hands for point in side_points]
    low = Vector((min(point.x for point in points), 0, min(point.z for point in points)))
    high = Vector((max(point.x for point in points), 0, max(point.z for point in points)))
    center = (low + high) / 2
    center.y = -0.05
    camera = bpy.data.objects.get("_HandCam") or bpy.data.objects.new("_HandCam", bpy.data.cameras.new("_HandCam"))
    if camera.name not in scene.collection.objects:
        scene.collection.objects.link(camera)
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = max(high.x - low.x, high.z - low.z) * 1.25
    camera.data.clip_start, camera.data.clip_end = 0.01, 100
    camera.location = center + Vector(direction).normalized() * 5
    camera.rotation_euler = (center - camera.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = camera
    scene.render.resolution_x = scene.render.resolution_y = 1000
    scene.render.resolution_percentage = 100
    scene.render.filepath = str(path)
    scene.render.image_settings.file_format = "PNG"
    if eevee:
        scene.render.engine = "BLENDER_EEVEE"
        if not any(obj.type == "LIGHT" for obj in scene.objects):
            sun = bpy.data.objects.new("_HandSun", bpy.data.lights.new("_HandSun", "SUN"))
            sun.data.energy = 3.0
            scene.collection.objects.link(sun)
            sun.rotation_euler = (-Vector((-0.45, -1.0, 0.75))).to_track_quat("-Z", "Y").to_euler()
    else:
        scene.render.engine = "BLENDER_WORKBENCH"
        scene.display.shading.light = "STUDIO"
        scene.display.shading.color_type = "TEXTURE"
        scene.display.shading.show_cavity = True
        scene.display.shading.cavity_type = "WORLD"
    bpy.ops.render.render(write_still=True)


def main():
    """Parse the command line, then pose, export, check and optionally render every requested gesture."""
    arguments = sys.argv[sys.argv.index("--") + 1:]
    output = Path(arguments[0])
    options = dict(argument[2:].split("=", 1) for argument in arguments[1:] if "=" in argument)
    names = options["only"].split(",") if "only" in options else list(GESTURES)
    output.mkdir(parents=True, exist_ok=True)
    for name in names:
        notes = apply_gesture(name)
        hands, check = evaluated_check(name)
        tracks = export_vrma(output / f"{name}.vrma")
        print("REPORT", name, f"tracks={tracks}", check, " ".join(notes), flush=True)
        if "preview" in options:
            preview = Path(options["preview"])
            preview.mkdir(parents=True, exist_ok=True)
            shown = [hands[side] for side in GESTURES[name]]
            render_preview(shown, preview / f"{name}.png", (0, -1, 0), "--eevee" in arguments)
            render_preview(shown, preview / f"{name}_3q.png", (-0.8, -1, 0.15), "--eevee" in arguments)
        if "blend" in options:
            Path(options["blend"]).mkdir(parents=True, exist_ok=True)
            bpy.ops.wm.save_as_mainfile(filepath=str(Path(options["blend"]) / f"{name}.blend"), copy=True)


if __name__ == "__main__":
    main()
