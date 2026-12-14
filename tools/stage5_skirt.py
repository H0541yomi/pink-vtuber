"""Step 5 skirt springs: spring chains around the skirt and sphere colliders on the hips and thighs, so the skirt drapes
over the thighs when she sits or lifts a knee instead of standing stiff around her hips.

Run: Blender -b IN.blend --python-exit-code 1 -P v3/tools/stage5_skirt.py -- OUT.blend [REPORT.json]

Before this the skirt was skinned to the hips, spine and thighs only: sitting turned the thighs out from under it and
left the hem as a ring under the seat.

1. CHAINS spring chains hang on the skirt's outer shell from their root height (see root_height: the widest part of the
   hips at the back and sides, the thigh crease at the front; above it the skirt lies on the body) to the hem, BONES bones each, evenly around the hips from the centre front, parented to the
   hips. A short end bone below the hem carries the last tail joint.
2. Every skirt vertex below the root height at its angle hands its weight from the body bones to the two nearest chains (by angle around
   the hips) over RAMP, and along a chain from bone to bone over BONE_BLEND of a bone. Where the skirt hangs within
   2 cm of the thigh (HUG_ANGLES round the side of each thigh, below the hip joint) the thigh takes over part of the
   chains' share (see thigh_hug): that cloth moves with the thigh. On springs alone the side chains slid down off the
   round thigh when she sat, and the thigh came out between them and the front chains lying on her lap.
3. The chains settle (the VRM add-on's simulation, via stage5_springs.settle) in the FOOTPRINT_POSES before the skirt
   has colliders, so the skirt falls where it would cross the legs. Body skin within REACH of it gets spheres with
   stage5_springs' placement (biggest sphere that fits under the skin there, fewest spheres covering every sample),
   each hung on the bone that moves that skin most (thighs, hips).
4. A bridge of spheres fills the groove between the thighs: at each BRIDGE_ALONG point of a thigh's axis, a sphere as
   deep as the thigh's front there (so its top meets the thigh tops when she sits), moved sideways onto the midline,
   hung on that thigh. Real cloth spans both thighs because
   it is held sideways; a spring chain is not, and without the bridge the front chains, lifted by the thighs as she
   sat down, slid off the inner side of the round thigh tops into the groove and on into the other thigh. Standing,
   the bridge sits between the legs, well behind the skirt.
5. Spheres that would hold a joint at rest shrink; each joint's hit radius is clamped to its rest gap. Every skirt
   chain uses every skirt collider group (about 2,300 checks per frame): picking groups by where the chains fell
   without colliders left out the far bridge spheres the front chains rest on once they collide. Every chain also
   uses VRoid's hand and forearm collider groups (ARM_GROUPS): without them a hand resting on or swinging into the
   skirt pushed through it.
"""
import json
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

sys.dont_write_bytecode = True  # imported helpers must not leave __pycache__ folders in the project
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stage5_springs as springs  # noqa: E402  (shared collider placement and settle helpers)

SPRING_NAME = "Skirt"
CHAINS = 12  # around the hips, chain 0 at the centre front, chains 1 and CHAINS-1 down the thighs (see chain_angles)
BONES = 2  # per chain, root to hem
ROOT_BACK = 0.95  # m; at the back and sides the skirt lies on the hips above this and hangs free below
ROOT_FRONT = 0.99  # m; at the front the chains start higher: sitting lifts the thigh tops to about 0.97 at the
# crease, and chains rooted at 0.95 started inside the thighs and escaped inward, between the legs
RAMP = 0.04  # m below the root height over which the body bones hand the skirt to the chains
BONE_BLEND = 0.4  # of a bone; each bone hands the skirt to the next over this much
END_LENGTH = 0.02  # m; the end bone below the hem
STIFFNESS = 0.3  # at 1.0 the pull back to hanging straight slid the chains off the thigh tops when she sat; at 0.1
# a fast hip twist (25 degrees each way at 1 Hz) swung the hem 9 cm behind the hips, at 0.3 it is 8 cm and still in 0.5 s
DRAG = 0.6
GRAVITY = 0.15
HUG_ANGLES = (40, 60, 100, 115)  # degrees from the centre front: the thigh's share rises from 0 to 1, holds, falls to 0
HUG_DEPTH = 0.04  # m below the hip joint over which the thigh's share grows (above it the thigh would swing the cloth back)
HIT_RADIUS = 0.02  # m before clamping to the rest gap
REACH = 0.05  # m; body skin this close to the settled skirt gets colliders
BRIDGE_ALONG = (0.12, 0.22, 0.32, 0.42, 0.52)  # fractions of the upper leg from the hip joint
ARM_GROUPS = ("J_Bip_L_Hand", "J_Bip_R_Hand", "J_Bip_L_LowerArm", "J_Bip_R_LowerArm")  # VRoid's own arm colliders
SURFACE = ("Body", ("Body_00_SKIN",), (0.40, 1.05), 1.0, 1.0)  # (object, materials, z range, |x| limit, y limit)
FOOTPRINT_POSES = [  # (bone, world axis, degrees) turns as in stage5_springs; -x swings a thigh forward
    [],
    [("J_Bip_L_UpperLeg", (1, 0, 0), -90), ("J_Bip_R_UpperLeg", (1, 0, 0), -90),
     ("J_Bip_L_LowerLeg", (1, 0, 0), 90), ("J_Bip_R_LowerLeg", (1, 0, 0), 90)],  # sitting
    [("J_Bip_L_UpperLeg", (1, 0, 0), -35), ("J_Bip_R_UpperLeg", (1, 0, 0), 20)],  # stride, left foot forward
    [("J_Bip_R_UpperLeg", (1, 0, 0), -35), ("J_Bip_L_UpperLeg", (1, 0, 0), 20)],  # stride, right foot forward
    [("J_Bip_L_UpperLeg", (1, 0, 0), -100), ("J_Bip_L_LowerLeg", (1, 0, 0), 100)],  # high knee, left
    [("J_Bip_R_UpperLeg", (1, 0, 0), -100), ("J_Bip_R_LowerLeg", (1, 0, 0), 100)],  # high knee, right
]


def root_height(angle):
    """Height where the chains start at this angle around the hips: ROOT_FRONT at the centre front, easing to ROOT_BACK
    at the sides and staying there round the back."""
    return ROOT_BACK + (ROOT_FRONT - ROOT_BACK) * max(0.0, math.cos(angle))


def angle_around(point, centre):
    """Angle of a point around the vertical hip axis: 0 at the centre front (-Y), growing toward her left (+X)."""
    return math.atan2(point.x - centre.x, -(point.y - centre.y)) % (2 * math.pi)


def chain_angles(rig, centre, front_depth):
    """Angle of each chain around the hips: chain 0 at the centre front, chain 1 and the last chain straight down the
    front of each thigh (where the thigh top lifts the skirt when she sits), the rest evenly round the sides and back.
    Evenly spaced chains straddled the thighs: sitting pushed the chain on each side of a thigh away from it, and the
    thigh came up through the skirt between them."""
    thigh = rig.matrix_world @ rig.data.bones["J_Bip_L_UpperLeg"].head_local
    over_thigh = math.atan2(abs(thigh.x - centre.x), front_depth)
    rest = [over_thigh + (2 * math.pi - 2 * over_thigh) * step / (CHAINS - 2) for step in range(CHAINS - 2)]
    return [0.0] + rest + [2 * math.pi - over_thigh]


def chain_layout(skirt, centre, angles):
    """Per chain, the joint points (world, rest) on the skirt's outer shell from its root height to just above the hem: a ray
    from outside toward the hip axis at the chain's angle meets the shell at each height."""
    shell = {index for index, slot in enumerate(skirt.material_slots) if slot.material and "Shell" in slot.material.name}
    vertices = [skirt.matrix_world @ vertex.co for vertex in skirt.data.vertices]
    faces = [polygon for polygon in skirt.data.polygons if polygon.material_index in shell]
    tree = BVHTree.FromPolygons(vertices, [tuple(polygon.vertices) for polygon in faces])
    shell_points = {index for polygon in faces for index in polygon.vertices}
    layout = []
    for chain, angle in enumerate(angles):
        window = [vertices[index].z for index in shell_points
                  if abs((angle_around(vertices[index], centre) - angle + math.pi) % (2 * math.pi) - math.pi)
                  <= 0.5 * min(abs((angle - other + math.pi) % (2 * math.pi) - math.pi)
                               for other in angles if other != angle)]
        hem = min(window) + 0.004
        direction = Vector((math.sin(angle), -math.cos(angle), 0.0))
        points = []
        for step in range(BONES + 1):
            height = root_height(angle) + (hem - root_height(angle)) * step / BONES
            origin = Vector((centre.x, centre.y, height)) + direction * 0.5
            location = tree.ray_cast(origin, -direction, 0.5)[0]
            points.append(location)
        layout.append(points)
    return layout


def skirt_front(skirt, centre):
    """Y of the skirt's front at the hips' midline (the vertex nearest the midline, frontmost)."""
    vertices = [skirt.matrix_world @ vertex.co for vertex in skirt.data.vertices]
    return min(vertex.y for vertex in vertices if abs(vertex.x - centre.x) < 0.01)


def chain_names(chain):
    """Bone names of one chain, root first, ending with the end bone."""
    return [f"Skirt_{chain:02d}_{bone + 1}" for bone in range(BONES)] + [f"Skirt_{chain:02d}_end"]


def build_chains(rig, layout):
    """Add the chain bones under the hips and one VRM 1.0 spring per chain (joints: the chain's bones and end bone)."""
    to_rig = rig.matrix_world.inverted()
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for chain, points in enumerate(layout):
        parent = rig.data.edit_bones["J_Bip_C_Hips"]
        names = chain_names(chain)
        ends = points + [points[-1] + (points[-1] - points[-2]).normalized() * END_LENGTH]
        for index, name in enumerate(names):
            bone = rig.data.edit_bones.new(name)
            bone.head = to_rig @ ends[index]
            bone.tail = to_rig @ ends[index + 1]
            bone.parent = parent
            bone.use_connect = index > 0
            bone.use_deform = index < BONES
            parent = bone
    bpy.ops.object.mode_set(mode="OBJECT")
    spring_bone = rig.data.vrm_addon_extension.spring_bone1
    for chain in range(len(layout)):
        spring = spring_bone.springs.add()
        spring.vrm_name = SPRING_NAME
        for name in chain_names(chain):
            joint = spring.joints.add()
            joint.node.bone_name = name
            joint.stiffness = STIFFNESS
            joint.drag_force = DRAG
            joint.gravity_power = GRAVITY
            joint.gravity_dir = (0.0, 0.0, -1.0)
            joint.hit_radius = HIT_RADIUS


def thigh_hug(angle, height, joint_height):
    """Share of a skirt vertex that the thigh on its side carries: rising with HUG_ANGLES round the side of the thigh and
    over HUG_DEPTH below the hip joint. Returns (share, thigh bone name)."""
    side = "L" if angle < math.pi else "R"
    degrees = math.degrees(angle if side == "L" else 2 * math.pi - angle)
    start, full, last, end = HUG_ANGLES
    around = min(max((degrees - start) / (full - start), 0.0), 1.0, max((end - degrees) / (end - last), 0.0))
    below = min(max((joint_height - height) / HUG_DEPTH, 0.0), 1.0)
    share = around * below
    return share * share * (3 - 2 * share), f"J_Bip_{side}_UpperLeg"


def weight_skirt(skirt, centre, layout, angles, joint_height):
    """Hand every skirt vertex below the root height at its angle from its body bones to the two nearest chains by angle, and along each
    chain from bone to bone by height."""
    groups = {name: skirt.vertex_groups.get(name) or skirt.vertex_groups.new(name=name)
              for name in [name for chain in range(len(layout)) for name in chain_names(chain)[:BONES]]
              + ["J_Bip_L_UpperLeg", "J_Bip_R_UpperLeg"]}
    for vertex in skirt.data.vertices:
        point = skirt.matrix_world @ vertex.co
        top = root_height(angle_around(point, centre))
        if point.z >= top:
            continue
        share = min(1.0, (top - point.z) / RAMP)
        share = share * share * (3 - 2 * share)
        for element in vertex.groups:
            element.weight *= 1 - share
        angle = angle_around(point, centre)
        hug, thigh = thigh_hug(angle, point.z, joint_height)
        if hug > 1e-4:
            groups[thigh].add([vertex.index], share * hug, "ADD")
        share *= 1 - hug
        first = max(chain for chain in range(len(angles)) if angles[chain] <= angle)
        after = angles[first + 1] if first + 1 < len(angles) else 2 * math.pi
        between = (angle - angles[first]) / (after - angles[first])
        for chain, chain_weight in ((first, 1 - between), ((first + 1) % len(layout), between)):
            root, hem = layout[chain][0].z, layout[chain][-1].z
            along = min(1.0, max(0.0, (root - point.z) / (root - hem))) * BONES
            passed = [1.0] + [min(1.0, max(0.0, (along - cut) / BONE_BLEND + 0.5)) for cut in range(1, BONES)] + [0.0]
            for bone in range(BONES):
                weight = share * chain_weight * (passed[bone] - passed[bone + 1])
                if weight > 1e-4:
                    groups[chain_names(chain)[bone]].add([vertex.index], weight, "ADD")


def trim_lining(skirt):
    """Delete the lining faces wholly above ROOT_BACK. The lining there is hidden behind the shell and the body, and its
    rows are twice as far apart as the shell's: where the skirt folds at the chain roots (sitting), a lining row cut
    across the fold and showed through the shell as a jagged grey band."""
    import bmesh
    lining = {index for index, slot in enumerate(skirt.material_slots) if slot.material and "Lining" in slot.material.name}
    mesh = bmesh.new()
    mesh.from_mesh(skirt.data)
    to_world = skirt.matrix_world
    doomed = [face for face in mesh.faces if face.material_index in lining
              and min((to_world @ vertex.co).z for vertex in face.verts) >= ROOT_BACK - 0.005]
    bmesh.ops.delete(mesh, geom=doomed, context="FACES")
    bmesh.ops.delete(mesh, geom=[vertex for vertex in mesh.verts if not vertex.link_faces], context="VERTS")
    mesh.to_mesh(skirt.data)
    mesh.free()


def thigh_bridges(rig, body_tree, centre):
    """The bridge spheres [(centre, radius, bone)]: per thigh and BRIDGE_ALONG point of its axis, a sphere as deep as the
    thigh's front there (skin straight ahead of the axis point, which is the thigh top when she sits) moved sideways
    onto the hips' midline, hung on that thigh. The nearest skin was the inner thigh, 1 to 2 cm shallower, and left a
    groove the front chains slid into."""
    spheres = []
    for side in ("L", "R"):
        bone = rig.data.bones[f"J_Bip_{side}_UpperLeg"]
        head, tail = rig.matrix_world @ bone.head_local, rig.matrix_world @ bone.tail_local
        for fraction in BRIDGE_ALONG:
            axis_point = head.lerp(tail, fraction)
            radius = body_tree.ray_cast(axis_point, Vector((0.0, -1.0, 0.0)), 0.3)[3]
            spheres.append((Vector((centre.x, axis_point.y, axis_point.z)), radius, bone.name))
    return spheres


def skirt_reach(rig, skirt, body):
    """Indices of body faces within REACH of the skirt settled in each FOOTPRINT_POSES pose (faces and skirt compared
    in the same pose), and per skirt spring its posed_joints records from those poses."""
    near = set()
    skirt_springs = [spring for spring in rig.data.vrm_addon_extension.spring_bone1.springs
                     if spring.vrm_name == SPRING_NAME]
    joints = {spring.as_pointer(): [] for spring in skirt_springs}
    for turns in FOOTPRINT_POSES:
        springs.settle(rig, turns)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        evaluated = skirt.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        tree = KDTree(len(mesh.vertices))
        for vertex in mesh.vertices:
            tree.insert(skirt.matrix_world @ vertex.co, vertex.index)
        tree.balance()
        evaluated.to_mesh_clear()
        for pointer, records in springs.posed_joints(rig, skirt_springs).items():
            joints[pointer] += records
        evaluated = body.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        for polygon in mesh.polygons:
            if tree.find(body.matrix_world @ polygon.center)[2] <= REACH:
                near.add(polygon.index)
        evaluated.to_mesh_clear()
        for pose_bone in rig.pose.bones:
            pose_bone.matrix_basis = Matrix.Identity(4)
        for spring in rig.data.vrm_addon_extension.spring_bone1.springs:
            for joint in spring.joints:
                joint.animation_state.initialized_as_tail = False
        bpy.context.view_layer.update()
    return near, joints


def main():
    """Build the skirt chains, weights, colliders and hit radii on the input model and save it, with a JSON report."""
    arguments = sys.argv[sys.argv.index("--") + 1:]
    output = arguments[0]
    rig = next(obj for obj in bpy.data.objects if obj.type == "ARMATURE")
    skirt = bpy.data.objects["Skirt"]
    name, fragments, z_range, x_limit, y_limit = SURFACE
    body = bpy.data.objects[name]
    centre = rig.matrix_world @ rig.data.bones["J_Bip_C_Hips"].head_local
    front_depth = -(skirt_front(skirt, centre) - centre.y)
    angles = chain_angles(rig, centre, front_depth)
    layout = chain_layout(skirt, centre, angles)
    build_chains(rig, layout)
    weight_skirt(skirt, centre, layout, angles, (rig.matrix_world @ rig.data.bones["J_Bip_L_UpperLeg"].head_local).z)
    trim_lining(skirt)
    near, joint_positions = skirt_reach(rig, skirt, body)
    tree, _open_edges = springs.outer_tree(body, fragments)
    samples = springs.surface_samples(body, fragments, z_range, x_limit, y_limit, near)
    spheres, unfit = springs.place_spheres(samples, tree, springs.ray_directions())
    chains = springs.hair_joints(rig, SPRING_NAME)
    joint_points = [point for _, moved in chains for point in moved]
    spheres, shrunk = springs.shrink_off_joints(spheres, joint_points)
    bridges, bridges_shrunk = springs.shrink_off_joints(thigh_bridges(rig, tree, centre), joint_points)
    groups, checks = springs.write_colliders(rig, {name: spheres, "Bridge": bridges}, joint_positions, SPRING_NAME,
                                             reach=math.inf)
    spring_bone = rig.data.vrm_addon_extension.spring_bone1
    arm_groups = [group.uuid for group in spring_bone.collider_groups if group.vrm_name in ARM_GROUPS]
    for spring in spring_bone.springs:
        if spring.vrm_name == SPRING_NAME:
            for group_uuid in arm_groups:
                spring.collider_groups.add().collider_group_uuid = group_uuid
    report = {"chains": len(layout), "samples": len(samples), "spheres": len(spheres), "unfit": unfit,
              "shrunk_for_joints": shrunk, "bridges": len(bridges), "bridges_shrunk": bridges_shrunk,
              "collider_groups": groups, "arm_groups": len(arm_groups), "collider_checks": checks,
              "dropped_groups": springs.drop_trapping_groups(rig, chains),
              "smallest_rest_gap": springs.clamp_hit_radii(rig, chains),
              "layout": [[[round(value, 4) for value in point] for point in points] for points in layout],
              "spheres_layout": [[round(value, 4) for value in centre_point] + [round(radius, 4), bone]
                                 for centre_point, radius, bone in spheres]}
    print("SKIRT chains", len(layout), "samples", len(samples), "spheres", len(spheres), "unfit", unfit, "shrunk",
          shrunk, "bridges", len(bridges), "bridges shrunk", bridges_shrunk, "groups", groups, "checks per frame", checks, "smallest rest gap %.4f" % report["smallest_rest_gap"])
    bpy.ops.wm.save_as_mainfile(filepath=output)
    if len(arguments) > 1:
        with open(arguments[1], "w") as handle:
            json.dump(report, handle, indent=1)


if __name__ == "__main__":
    main()
