"""Check renders of any part or assembled .blend, framed on whatever meshes are visible.

Run: blender -b FILE.blend -P tools/render.py -- OUT.png VIEW [KEY=VALUE ...] [--silhouette] [--eevee] [--hide=NAME,NAME]
VIEW: front | side | back | three | backthree | face | faceside | facethree | faceback | top | bust | hands | feet
KEY=VALUE sets any shape key with that name (or ending in ".NAME") on every mesh (e.g. Fcl_EYE_Close=1).
--silhouette renders flat white on a transparent background (for tools/overlay.py).
--only=NAME (with --silhouette) keeps mesh NAME white and paints every other mesh black, so the mask is the visible
part of that mesh (e.g. hair not hidden by the body).
--pose=NAME poses the VRoid skeleton (J_Bip_* bones) before rendering: apose, idle, armsup, forward, armsback, crossed,
elbows, wrists, wristtwist, fist, spread, wave, bendforward, bendback, bendside, twist, lookleft, lookright, lookup,
lookdown, sit (on a chair), stride, highknee, squat, kneel, crosslegs (see ARMS, LEGS, SPINE).
--expression=NAME[:WEIGHT] adds a VRM 1.0 expression (preset like happy, or custom like Flustered) at WEIGHT (default
1; a binary expression snaps to 0 or 1 at 0.5, as VRM apps do); repeatable.
--springs=N then runs N steps (1/60 s) of the VRM 1.0 spring-bone simulation (hair/skirt settle). The --pose is eased
in from the rest pose over the first POSE_RAMP steps, as tracking moves a body, instead of jumping in one frame.
--sun=X,Y,Z (with --eevee) lights the scene with one sun shining from direction X,Y,Z toward the model and hides
every other light (the eight-light face-shading test).
--hits=A:B,C prints "HITS A B N" for each listed mesh B: the number of overlapping triangle pairs between the posed
(and spring-settled) meshes A and B, measured before --yaw (e.g. --hits=Hair:Puffer,Cardigan,Body,Face). Only A
triangles the springs move count (a vertex at least half weighted to spring-joint bones), so hair roots that sit inside
the scalp by design do not; B faces of the eye decorations (eyeline, eyelash, eye white, iris, brow) and of the
scalp hair cap (HairBack, in the Body) do not either: hair is drawn over the eyeline flicks and lies on the cap.
The line ends with "deep=N max=M": N vertices of those crossing A triangles lie more than 3 mm inside B (nearest-face
test within 3 cm, not at B's open edges) and M is the deepest, in mm. Only crossing triangles are tested: the
nearest-face test misreads hair above a rolled collar (the collar's underside faces down). Shallow crossings hide under the toon outline; deep ones show.
--mark=A:B,C paints those A triangles (the ones --hits counts) red, so a render shows where hair cuts into B or C.
--yaw=DEG turns the whole model about the world Z axis by DEG before framing, so the fixed cameras see it from any
angle. Same convention as v2/calib.py: 0 = camera in front, -90 = camera on her left (+X side).
v3 copy of tools/render.py.
"""
import math
import sys
import bpy
from mathutils import Matrix, Quaternion, Vector


def aim(rig, bone_name, direction):
    """Rotate a pose bone about its head (armature space) so it points along direction."""
    pose_bone = rig.pose.bones[bone_name]
    bpy.context.view_layer.update()
    current = pose_bone.matrix
    head = current.translation.copy()
    axis = (current.to_3x3() @ Vector((0, 1, 0))).normalized()
    rotation = axis.rotation_difference(Vector(direction).normalized()).to_matrix().to_4x4()
    pose_bone.matrix = Matrix.Translation(head) @ rotation @ Matrix.Translation(-head) @ current
    bpy.context.view_layer.update()


def turn(rig, bone_name, axis, degrees):
    """Rotate a pose bone about its head around a world axis."""
    pose_bone = rig.pose.bones[bone_name]
    bpy.context.view_layer.update()
    current = pose_bone.matrix
    head = current.translation.copy()
    rotation = Matrix.Rotation(math.radians(degrees), 4, Vector(axis))
    pose_bone.matrix = Matrix.Translation(head) @ rotation @ Matrix.Translation(-head) @ current
    bpy.context.view_layer.update()


IDLE_ARMS = ((0.25, 0.03, -1), (0.1, -0.3, -1))
CLEAR_ARMS = ((0.45, 0.05, -0.9), (0.35, -0.2, -0.92))  # out from the hips, so the leg poses test the legs alone
FORWARD_ARMS = ((0.1, -1, -0.05), (0.1, -1, -0.05))
ARMS = {  # pose -> (upper arm, lower arm) directions for her left arm; the right arm mirrors x
    "apose": ((0.71, 0, -0.71), None), "armsup": ((0.3, 0, 1), None), "forward": ((0.1, -1, -0.05), None),
    "armsback": ((0.25, 0.75, -0.6), None), "elbows": ((0.25, 0.03, -1), (0.15, -0.45, 0.88)),
    "wave": ((0.9, 0, 0.45), (0.25, -0.15, 1)),
    "wrists": FORWARD_ARMS, "wristtwist": FORWARD_ARMS, "fist": FORWARD_ARMS, "spread": FORWARD_ARMS,
    **{leg_pose: CLEAR_ARMS for leg_pose in ("stride", "highknee", "squat", "kneel", "crosslegs")},
}
LEGS = {  # pose -> [(side, upper leg direction, lower leg direction)]; stride and high knee move her left leg
    "sit": [(side, (0, -1, -0.05), (0, 0.05, -1)) for side in ("L", "R")],
    "stride": [("L", (0, -0.57, -0.82), (0, -0.15, -1)), ("R", (0, 0.34, -0.94), (0, 0.64, -0.77))],
    "highknee": [("L", (0, -0.98, 0.17), (0, 0.17, -0.98))],
    "squat": [("L", (0.3, -0.95, 0.05), (0, 0.45, -0.89)), ("R", (-0.3, -0.95, 0.05), (0, 0.45, -0.89))],
    "kneel": [(side, (0, -0.1, -1), (0, 1, -0.05)) for side in ("L", "R")],
    "crosslegs": [("L", (-0.3, -0.95, 0.12), (0.05, 0.15, -1)), ("R", (0, -1, -0.05), (0, 0.05, -1))],
}
SPINE = {  # pose -> [(bone, world axis, degrees)]; +x bends forward, +y leans to her left, +z twists to her left
    "bendforward": [("J_Bip_C_Spine", (1, 0, 0), 25), ("J_Bip_C_Chest", (1, 0, 0), 20),
                    ("J_Bip_C_UpperChest", (1, 0, 0), 15)],
    "bendback": [("J_Bip_C_Spine", (1, 0, 0), -10), ("J_Bip_C_Chest", (1, 0, 0), -10)],  # leaning back in a chair
    "bendside": [("J_Bip_C_Spine", (0, 1, 0), 15), ("J_Bip_C_Chest", (0, 1, 0), 15)],
    "twist": [("J_Bip_C_Spine", (0, 0, 1), 20), ("J_Bip_C_Chest", (0, 0, 1), 20)],
    "lookleft": [("J_Bip_C_Neck", (0, 0, 1), 25), ("J_Bip_C_Head", (0, 0, 1), 20), ("J_Bip_C_Head", (0, 1, 0), 10)],
    "lookright": [("J_Bip_C_Neck", (0, 0, 1), -25), ("J_Bip_C_Head", (0, 0, 1), -20),
                  ("J_Bip_C_Head", (0, 1, 0), -10)],
    "lookup": [("J_Bip_C_Neck", (1, 0, 0), -10), ("J_Bip_C_Head", (1, 0, 0), -10)],
    "lookdown": [("J_Bip_C_Neck", (1, 0, 0), 15), ("J_Bip_C_Head", (1, 0, 0), 15)],
}
FIST = {"1": 75, "2": 95, "3": 65}  # degrees per finger joint toward the palm
FIST_THUMB = {"1": 50, "2": 45, "3": 45}  # toward the palm and across it, so the thumb wraps the fingers (at 30 it
# hung below the fist like a thumbs-down)
FIST_THUMB_TOWARD = (0.5, 0.8, -0.2)  # her left thumb tip moves this way (back across the fingers, under the palm)
SPREAD = {"Index": 14, "Middle": 0, "Ring": -10, "Little": -22}  # degrees, + toward the thumb side


def bend_local(rig, bone_name, world_axis, degrees):
    """Set a bone's pose rotation to degrees about an axis given in the rest armature frame (so a finger curls
    toward its own palm whatever the arm is doing)."""
    bone = rig.data.bones[bone_name]
    local_axis = (bone.matrix_local.to_3x3().inverted() @ Vector(world_axis)).normalized()
    rig.pose.bones[bone_name].matrix_basis = Matrix.Rotation(math.radians(degrees), 4, local_axis)


def hand_pose(rig, name):
    """Curl the fingers into a fist or fan them apart. At rest the palms face down (-Z) and the fingers point out
    along X; a finger curls about (its direction x palm normal) and fans about (its direction x forward)."""
    for side in ("L", "R"):
        for finger in ("Thumb", "Index", "Middle", "Ring", "Little"):
            for joint in ("1", "2", "3"):
                bone_name = f"J_Bip_{side}_{finger}{joint}"
                bone = rig.data.bones.get(bone_name)
                if bone is None:
                    continue
                direction = (bone.tail_local - bone.head_local).normalized()
                if name == "fist" and finger == "Thumb":
                    toward = Vector(FIST_THUMB_TOWARD) * Vector((1 if side == "L" else -1, 1, 1))  # mirrored
                    bend_local(rig, bone_name, direction.cross(toward), FIST_THUMB[joint])
                elif name == "fist":
                    bend_local(rig, bone_name, direction.cross(Vector((0, 0, -1))), FIST[joint])
                elif name == "spread" and joint == "1" and finger != "Thumb":
                    bend_local(rig, bone_name, direction.cross(Vector((0, -1, 0))), SPREAD[finger])
                elif name == "spread" and finger == "Thumb" and joint == "1":
                    bend_local(rig, bone_name, direction.cross(Vector((0, 0, -1))), -15)


def apply_pose(name):
    """Named test poses for checking deformation (character faces -Y, her left is +X): the Step 5 range-of-motion set
    plus the review poses."""
    rig = next(obj for obj in bpy.data.objects if obj.type == "ARMATURE")
    upper, lower = ARMS.get(name, IDLE_ARMS)
    for side, sign in (("L", 1), ("R", -1)):
        if name == "crossed":  # forearms folded across the chest, her left arm over her right, each hand at the
            # other arm (with the forearms straight across, her left hand stuck out past her right arm)
            aim(rig, f"J_Bip_{side}_UpperArm", (sign * 0.3, -0.55, -0.78))
            aim(rig, f"J_Bip_{side}_LowerArm", (-0.8, -0.35, 0.35) if side == "L" else (0.8, -0.2, 0.25))
            continue
        aim(rig, f"J_Bip_{side}_UpperArm", (sign * upper[0], upper[1], upper[2]))
        if lower is not None and not (name == "wave" and side == "R"):
            aim(rig, f"J_Bip_{side}_LowerArm", (sign * lower[0], lower[1], lower[2]))
        if name == "wave" and side == "R":
            aim(rig, "J_Bip_R_UpperArm", (-0.25, 0.03, -1))
        if name == "wrists":  # her left wrist bent back (hand up), her right bent forward (hand down)
            aim(rig, f"J_Bip_{side}_Hand", (sign * 0.1, -0.35, 0.93 * sign))
        if name == "wristtwist":  # forearm turned 90 degrees palm up (left) and 90 degrees the other way (right)
            turn(rig, f"J_Bip_{side}_Hand", (sign * lower[0], lower[1], lower[2]), 90 * sign)
    for side, upper_leg, lower_leg in LEGS.get(name, []):
        aim(rig, f"J_Bip_{side}_UpperLeg", upper_leg)
        aim(rig, f"J_Bip_{side}_LowerLeg", lower_leg)
    for bone_name, axis, degrees in SPINE.get(name, []):
        turn(rig, bone_name, axis, degrees)
    if name in ("fist", "spread"):
        hand_pose(rig, name)
        bpy.context.view_layer.update()


arguments = sys.argv[sys.argv.index("--") + 1:]
output_path, view = arguments[0], arguments[1]
flags = [argument for argument in arguments[2:] if argument.startswith("--")]
settings = [argument for argument in arguments[2:] if "=" in argument and not argument.startswith("--")]
scene = bpy.context.scene

hidden = set()
for flag in flags:
    if flag.startswith("--hide="):
        hidden.update(flag.split("=", 1)[1].split(","))
for obj in bpy.data.objects:
    if obj.name in hidden:
        obj.hide_render = True

def apply_expression(name, weight=1.0):
    """Add one VRM 1.0 expression (preset such as "happy", or a custom name such as "Flustered") at weight to the
    shape keys, weighted as in the rig's expression data, so renders show exactly what a VRM app plays."""
    rig = next(obj for obj in bpy.data.objects if obj.type == "ARMATURE")
    expressions = rig.data.vrm_addon_extension.vrm1.expressions
    expression = getattr(expressions.preset, name, None) or next(
        custom for custom in expressions.custom if custom.custom_name == name)
    if expression.is_binary:
        weight = 1.0 if weight > 0.5 else 0.0
    for bind in expression.morph_target_binds:
        key = bpy.data.objects[bind.node.mesh_object_name].data.shape_keys.key_blocks[bind.index]
        key.value = min(1.0, key.value + bind.weight * weight)


for flag in flags:
    if flag.startswith("--pose="):
        apply_pose(flag.split("=", 1)[1])


POSE_RAMP = 30  # spring steps (0.5 s) over which a --pose is eased in from the rest pose


def settle_springs(steps):
    """Run the VRM add-on's VRM 1.0 spring-bone simulation for steps x 1/60 s so hair and skirt hang under
    gravity and colliders, as a VTuber app would show them. The posed (non-spring) bones are eased in from rest over
    the first POSE_RAMP steps, so colliders sweep the hair as a real movement would."""
    from bl_ext.blender_org.vrm.editor.spring_bone1 import handler
    rig = next(obj for obj in bpy.data.objects if obj.type == "ARMATURE")
    rig.data.vrm_addon_extension.spec_version = "1.0"
    rig.data.vrm_addon_extension.spring_bone1.enable_animation = True
    for spring in rig.data.vrm_addon_extension.spring_bone1.springs:
        for joint in spring.joints:
            joint.animation_state.initialized_as_tail = False  # start from the rest shape, not a saved state
    joint_bones = {joint.node.bone_name for spring in rig.data.vrm_addon_extension.spring_bone1.springs
                   for joint in spring.joints}
    posed = {pose_bone: pose_bone.matrix_basis.to_quaternion() for pose_bone in rig.pose.bones
             if pose_bone.name not in joint_bones and pose_bone.matrix_basis != Matrix.Identity(4)}
    for step in range(steps):
        if step <= POSE_RAMP:
            share = 0.5 - 0.5 * math.cos(math.pi * step / POSE_RAMP)
            for pose_bone, target in posed.items():
                pose_bone.matrix_basis = Quaternion().slerp(target, share).to_matrix().to_4x4()
            bpy.context.view_layer.update()
        handler.update_pose_bone_rotations(bpy.context, 1.0 / 60.0)
        bpy.context.view_layer.update()
    # The add-on also steps the springs on frame changes; left on, the render itself runs extra steps on a stale
    # state and crumples the hair into knots that no VRM app shows.
    rig.data.vrm_addon_extension.spring_bone1.enable_animation = False


for flag in flags:
    if flag.startswith("--springs="):
        settle_springs(int(flag.split("=", 1)[1]))

def spring_moved_vertices(obj):
    """Indices of a mesh's vertices that the spring bones move: at least half their weight on spring-joint bones."""
    rig = next(item for item in bpy.data.objects if item.type == "ARMATURE")
    joint_bones = {joint.node.bone_name for spring in rig.data.vrm_addon_extension.spring_bone1.springs
                   for joint in spring.joints}
    joint_groups = {group.index for group in obj.vertex_groups if group.name in joint_bones}
    return {vertex.index for vertex in obj.data.vertices
            if sum(element.weight for element in vertex.groups if element.group in joint_groups) >= 0.5}


def overlap_pairs(first, second):
    """Overlapping triangle pairs (first polygon index, second polygon index) between two meshes as they are posed now
    (modifiers and armature applied): only first-mesh triangles the springs move, and no second-mesh eye decorations."""
    from mathutils.bvhtree import BVHTree
    depsgraph = bpy.context.evaluated_depsgraph_get()
    moved = spring_moved_vertices(first)
    trees, kept = [], []
    for obj in (first, second):
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        slots = [slot.material.name if slot.material else "" for slot in obj.material_slots]
        if obj is first:
            indices = [polygon.index for polygon in mesh.polygons if moved.intersection(polygon.vertices)]
        else:
            indices = [polygon.index for polygon in mesh.polygons if not slots or not any(
                part in slots[polygon.material_index] for part in ("Eye", "Brow", "HairBack"))]
        trees.append(BVHTree.FromPolygons([obj.matrix_world @ vertex.co for vertex in mesh.vertices],
                                          [tuple(mesh.polygons[index].vertices) for index in indices]))
        kept.append(indices)
        evaluated.to_mesh_clear()
    return [(kept[0][a], kept[1][b]) for a, b in trees[0].overlap(trees[1])]


def inside_depths(first, second, candidates, reach=0.03):
    """Depth (m) of every candidate first-mesh vertex that lies inside the posed second mesh: nearest second-mesh face
    within reach, on the inner side of it, and not nearest to one of its open edges (where inside is undefined)."""
    from mathutils.bvhtree import BVHTree
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = second.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    slots = [slot.material.name if slot.material else "" for slot in second.material_slots]
    faces = [polygon for polygon in mesh.polygons if not slots or not any(
        part in slots[polygon.material_index] for part in ("Eye", "Brow", "HairBack", "Lining"))]
    points = [second.matrix_world @ vertex.co for vertex in mesh.vertices]
    uses = {}
    for polygon in faces:
        for key in polygon.edge_keys:
            uses[key] = uses.get(key, 0) + 1
    open_edges = [[(points[a], points[b]) for a, b in polygon.edge_keys if uses[(a, b)] == 1] for polygon in faces]
    tree = BVHTree.FromPolygons(points, [tuple(polygon.vertices) for polygon in faces])
    evaluated.to_mesh_clear()
    first_evaluated = first.evaluated_get(depsgraph)
    first_mesh = first_evaluated.to_mesh()
    depths = []
    for index in candidates:
        point = first.matrix_world @ first_mesh.vertices[index].co
        location, normal, face, distance = tree.find_nearest(point, reach)
        if location is None or (point - location).dot(normal) >= 0.0:
            continue
        on_edge = False
        for start, end in open_edges[face]:
            axis = end - start
            along = max(0.0, min(1.0, (location - start).dot(axis) / max(axis.length_squared, 1e-12)))
            on_edge = on_edge or (start + axis * along - location).length < 2e-4
        if not on_edge:
            depths.append(distance)
    first_evaluated.to_mesh_clear()
    return depths


def mark_red(obj, polygon_indices):
    """Give these polygons of a mesh a flat red emission material, for --mark."""
    material = bpy.data.materials.new("_MarkRed")
    material.use_nodes = True
    nodes = material.node_tree.nodes
    nodes.clear()
    emission = nodes.new("ShaderNodeEmission")
    emission.inputs[0].default_value = (1.0, 0.0, 0.0, 1.0)
    output = nodes.new("ShaderNodeOutputMaterial")
    material.node_tree.links.new(emission.outputs[0], output.inputs[0])
    obj.data.materials.append(material)
    for index in polygon_indices:
        obj.data.polygons[index].material_index = len(obj.data.materials) - 1


for flag in flags:
    if flag.startswith(("--hits=", "--mark=")):
        source, _, targets = flag.split("=", 1)[1].partition(":")
        found = set()
        for target in targets.split(","):
            if source in bpy.data.objects and target in bpy.data.objects:
                pairs = overlap_pairs(bpy.data.objects[source], bpy.data.objects[target])
                found.update(first for first, _ in pairs)
                if flag.startswith("--hits="):
                    first = bpy.data.objects[source]
                    candidates = {vertex for polygon, _ in pairs for vertex in first.data.polygons[polygon].vertices}
                    depths = inside_depths(first, bpy.data.objects[target], candidates)
                    deep = [depth for depth in depths if depth > 0.003]
                    print("HITS", source, target, len(pairs), f"deep={len(deep)}",
                          f"max={1000 * max(depths, default=0.0):.1f}")
        if flag.startswith("--mark=") and found:
            mark_red(bpy.data.objects[source], found)

for flag in flags:
    if flag.startswith("--yaw="):
        turn_matrix = Matrix.Rotation(math.radians(float(flag.split("=", 1)[1])), 4, "Z")
        for obj in bpy.data.objects:
            if obj.parent is None and obj.type in {"ARMATURE", "MESH", "EMPTY"}:
                obj.matrix_world = turn_matrix @ obj.matrix_world
        bpy.context.view_layer.update()

# shape keys last: the spring simulation resets expression-bound keys to the expressions' (zero) previews
for setting in settings:
    name, value = setting.split("=", 1)
    for obj in bpy.data.objects:
        keys = obj.data.shape_keys if obj.type == "MESH" and obj.data.shape_keys else None
        for key in keys.key_blocks if keys else []:
            if key.name == name or key.name.endswith("." + name):
                key.value = float(value)
for flag in flags:
    if flag.startswith("--expression="):
        name, _, weight = flag.split("=", 1)[1].partition(":")
        apply_expression(name, float(weight or 1.0))

bpy.context.view_layer.update()
depsgraph = bpy.context.evaluated_depsgraph_get()
corners = []
for obj in bpy.data.objects:
    if obj.type != "MESH" or obj.hide_render or obj.name.startswith("_"):
        continue
    evaluated = obj.evaluated_get(depsgraph)
    corners.extend(evaluated.matrix_world @ Vector(corner) for corner in evaluated.bound_box)
low = Vector((min(c.x for c in corners), min(c.y for c in corners), min(c.z for c in corners)))
high = Vector((max(c.x for c in corners), max(c.y for c in corners), max(c.z for c in corners)))
center = (low + high) / 2
height = high.z - low.z
head_center = Vector((center.x, center.y, high.z - min(height * 0.088, 0.15)))  # low enough to keep the chin

frames = {  # view -> (camera direction from target, target, ortho scale, (width, height))
    "front": ((0, -1, 0), center, height * 1.08, (800, 1300)),
    "side": ((1, 0, 0), center, height * 1.08, (800, 1300)),
    "back": ((0, 1, 0), center, height * 1.08, (800, 1300)),
    "three": ((0.7, -1, 0.08), center, height * 1.08, (800, 1300)),
    "backthree": ((0.7, 1, 0.08), center, height * 1.08, (800, 1300)),
    "top": ((0, 0, 1), center, max(high.x - low.x, high.y - low.y) * 1.15, (1000, 1000)),
    "face": ((0, -1, 0), head_center, 0.34, (1000, 1000)),
    "faceside": ((1, 0, 0), head_center, 0.34, (1000, 1000)),
    "facethree": ((0.6, -1, 0.05), head_center, 0.34, (1000, 1000)),
    "faceback": ((0, 1, 0.05), head_center, 0.34, (1000, 1000)),
    "bust": ((0.25, -1, 0.05), Vector((center.x, center.y, high.z - height * 0.2)), height * 0.42, (1000, 1000)),
    "hands": ((0, -1, 0), Vector((center.x, center.y, low.z + height * 0.47)), high.x - low.x, (1400, 700)),
    "feet": ((0.6, -1, 0.3), Vector((center.x, center.y, low.z + 0.07)), 0.45, (1000, 1000)),
    "lap": ((0.3, -1, 0.8), Vector((center.x, center.y, low.z + height * 0.55)), height * 0.4, (1000, 1000)),
}
direction, target, ortho_scale, (width, height_pixels) = frames[view]
if view in ("face", "faceside", "facethree", "faceback") and height < 0.5:  # isolated head/hair part: frame the whole thing
    target, ortho_scale = center, max(high.x - low.x, high.z - low.z, high.y - low.y) * 1.15
camera = bpy.data.objects.get("_CheckCam") or bpy.data.objects.new("_CheckCam", bpy.data.cameras.new("_CheckCam"))
if camera.name not in scene.collection.objects:
    scene.collection.objects.link(camera)
camera.data.type = "ORTHO"
camera.data.ortho_scale = ortho_scale
camera.data.clip_start = 0.01
camera.data.clip_end = 100
camera.location = Vector(target) + Vector(direction).normalized() * 10
camera.rotation_euler = (Vector(target) - camera.location).to_track_quat("-Z", "Y").to_euler()
scene.camera = camera
scene.render.resolution_x, scene.render.resolution_y = width, height_pixels
scene.render.resolution_percentage = 100
scene.render.filepath = output_path
scene.render.image_settings.file_format = "PNG"

if "--silhouette" in flags:
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.film_transparent = True
    scene.render.image_settings.color_mode = "RGBA"
    scene.display.shading.light = "FLAT"
    scene.display.shading.color_type = "SINGLE"
    scene.display.shading.single_color = (1, 1, 1)
    scene.display.shading.show_object_outline = False
    only = next((flag.split("=", 1)[1] for flag in flags if flag.startswith("--only=")), None)
    if only:
        scene.display.shading.color_type = "OBJECT"
        for obj in bpy.data.objects:
            obj.color = (1, 1, 1, 1) if obj.name == only else (0, 0, 0, 1)
elif "--eevee" in flags:
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.film_transparent = False
    sun_flag = next((flag for flag in flags if flag.startswith("--sun=")), None)
    if sun_flag:  # single test light: hide the file's own lights, then add one sun from the given direction
        for obj in scene.objects:
            if obj.type == "LIGHT":
                obj.hide_render = True
        sun = bpy.data.objects.new("_TestSun", bpy.data.lights.new("_TestSun", "SUN"))
        sun.data.energy = 3.0
        scene.collection.objects.link(sun)
        sun_direction = Vector(tuple(float(part) for part in sun_flag.split("=", 1)[1].split(",")))
        sun.rotation_euler = (-sun_direction).to_track_quat("-Z", "Y").to_euler()
    elif not any(obj.type == "LIGHT" for obj in scene.objects):  # key light from the front, upper left of camera
        sun = bpy.data.objects.new("_CheckSun", bpy.data.lights.new("_CheckSun", "SUN"))
        sun.data.energy = 3.0
        scene.collection.objects.link(sun)
        sun.rotation_euler = (-Vector((-0.45, -1.0, 0.75))).to_track_quat("-Z", "Y").to_euler()
    if "--studio" in flags:  # presentation renders: pale backdrop, soft rim light from behind, 2x resolution
        world = scene.world or bpy.data.worlds.new("_StudioWorld")
        scene.world = world
        world.use_nodes = True
        world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.80, 0.78, 0.82, 1.0)
        world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0
        rim = bpy.data.objects.new("_StudioRim", bpy.data.lights.new("_StudioRim", "SUN"))
        rim.data.energy = 1.5
        scene.collection.objects.link(rim)
        rim.rotation_euler = (-Vector((0.6, 1.0, 0.5))).to_track_quat("-Z", "Y").to_euler()
        scene.render.resolution_percentage = 200
        scene.view_settings.view_transform = "Standard"
else:
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.display.shading.show_cavity = True
    scene.display.shading.cavity_type = "WORLD"
bpy.ops.render.render(write_still=True)
print("RENDERED", output_path, "height_m=%.4f" % height)
