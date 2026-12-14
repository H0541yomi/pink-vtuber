"""Step 5 hair springs: sphere colliders built from the real surfaces the hair lies on (jacket and hood, cardigan, neck
and face skin), and every hair joint's hit radius clamped to its gap at rest, so spring-settled hair rests on the
clothes instead of passing through them.

Run: Blender -b IN.blend --python-exit-code 1 -P v3/tools/stage5_springs.py -- OUT.blend [REPORT.json]

First strands that lie far from the chain they are weighted to get chains of their own (see divide_wide_chains).
Then every hair spring bone below the root bone that is longer than MAX_SEGMENT is split into pieces (see
split_chains): a spring moves the hair between two joints as one stiff piece, and in a head turn a 7.5 cm piece cut
1-2 cm into the jacket. Hair below the base of the skull hangs: it gets HANG_GRAVITY and HANG_STIFFNESS of its
stiffness. A spring pulls each joint back to its modelled direction relative to its parent, so without that the hair
kept its shape relative to the head: in a 45 degree head turn the back hair swung out over the shoulder and was pushed
30 cm sideways; looking down 30 degrees swung the back hair out behind her as one stiff block; looking up 20 degrees
tipped a back strand forward over her shoulder. The front locks hang only below the shoulders and keep their stiffness
(FRONT_MARGIN): otherwise they slid off the curve of the bust and hung outside the jacket's front edge, so looking up
still lifts them 2-3 cm off her chest. After the rest-shape bake, the root bone of a strand that hangs from its root
gets SCALP_STIFFNESS, as the scalp holds it (hold_roots): loose, a nape strand's 11 cm root bone swung forward in a big
head tilt, into the gap between neck and hood, and the colliders on both sides held it there for the rest of a session.

After the colliders are placed (below), the hair's rest shape becomes the shape its springs settle to at rest
(bake_settled_rest): with gravity on the hanging hair the springs no longer hold the modelled shape, so the settled
hair sat lower and its ends went into the jacket's lower puffs, where the seating below could not see them. It settles
with her arms down (ARMS_DOWN), as tracking apps hold her: settled in the T-pose, where the jacket front sits
differently, the front locks kept a shape pushed forward off her chest. Once the roots are held, the TUCK roots are
turned, the strands below them settle again, and their ribbons are pulled in toward their bones.

Then the hair is seated: spring-moved hair that crosses one of the SEAT_GAPS surfaces at rest (a ribbon edge dipping
into the hood roll, a cheek lock into the cheek) or lies closer to it than its gap is pushed out to that gap, the push
spread over the ribbon. Hair over the jacket keeps 6 mm of air: springs move the locks as stiff segments between joints,
so during a head turn a ribbon 1-3 cm beside its bone dips up to 2 cm below where the joints are held. The Cardigan
is seated along the skin's outward normal instead (UNDER): its face normals are undefined at the open V-neck edge,
where a front lock dropped into the V under the edge.

How the spheres are placed:
1. Every surface face within REACH of the spring-moved hair is a sample, one per GRID cell: the hair settled by the
   springs (VRoid colliders only, so it falls where it would cross the clothes) at rest and in the FOOTPRINT_POSES
   (arms down, head turned, tilted, nodding, chest twisted), because a head turn swings the hair on the far side over the shoulder
   and upper arm, where none lies at rest.
2. Each sample gets the biggest sphere in RADII that touches the surface there from inside and does not poke more than
   PROTRUDE out of that surface: rays from the sphere centre, in the outward cone, must not leave the outermost layer
   sooner (layers closer than LAYER_GAP count as one: the hood lies on the back panel).
3. The fewest spheres are kept, biggest first, so that every sample has a sphere surface no more than COVER under it.
   On the clothes each sphere then grows by SHELL, so the spheres form a shell just outside the cloth, but only as far
   as it stays clear of the resting hair joints (grow_shell).
4. Each sphere hangs on the bone that moves that part of the surface most (spheres are VRM 0.x compatible; capsules
   are not).
5. Clothes spheres keep their full size even where hair rests on or in the clothes (skin spheres, SHRINK_SURFACES,
   are shrunk off resting joints): the rest-shape bake runs after the
   colliders are written, so the hair settles onto them. (Shrinking spheres off resting joints, as before, left holes
   exactly where the hair lies: in a head turn the front locks sank 4 cm into the cardigan.) A VRoid collider group
   that holds a joint at rest is dropped from that spring (its spheres serve other springs too). Then each joint's hit
   radius becomes at most its rest gap to the nearest collider it collides with.
The VRoid colliders stay (head, arms, hands); each spring checks its arm and hand groups first (hands_first). The new
spheres are grouped by surface, bone and GROUP_CELL cell, and each hair spring collides only with the groups that come
within GROUP_REACH of its joints in those settled poses, which keeps the per-frame joint x collider checks low for
VTuber apps.
"""
import json
import math
import string
import sys

import bpy
import numpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import intersect_point_line
from mathutils.kdtree import KDTree

# (object, material name fragments that count as its outer surface, z range, |x| limit, y limit): only these faces are
# sampled; the protrusion test uses all the object's faces with those materials.
SURFACES = [
    ("Puffer", ("Shell", "Teeth", "Snaps"), (0.0, 2.0), 1.0, 1.0),
    ("Cardigan", ("Knit", "Buttons"), (0.0, 2.0), 1.0, 1.0),
    ("Body", ("Body_00_SKIN",), (1.20, 1.40), 0.12, 1.0),  # neck, nape and the skin in the V-neck
    ("Face", ("Face_00_SKIN",), (1.30, 1.52), 1.0, 0.0),  # face front and cheeks, below the brows
]
REACH = 0.08  # m; surface this close to spring-moved hair (at rest) gets colliders (at 5 cm a head turn swung the
# front locks onto cardigan with no sphere within 2 cm and they sank 4 cm into it)
GRID = 0.01  # m; one sample per cell
RADII = (0.08, 0.065, 0.05, 0.04, 0.032, 0.025, 0.02, 0.016, 0.012, 0.008)  # m; tried biggest first
PROTRUDE = 0.002  # m; a sphere may poke this far out of its surface
COVER = 0.006  # m; every sample has a sphere surface at most this far under it (most hit radii are 8 mm)
SHRINK_SURFACES = ("Body", "Cardigan")  # these spheres shrink off resting joints: an 8 cm skin one in her upper chest
# reached 3 cm out in front of her throat and threw the front locks forward off her chest; a cardigan one held a front
# lock's first joint 9 mm inside it, and pushing that joint out levered the stiff lock 3-4 cm forward off her chest
SHELL = {"Puffer": 0.006, "Cardigan": 0.008}  # m; clothes spheres then grow by this, so together they sit just outside
# the cloth, not up to COVER under it (a joint is held at its hit radius off a sphere; with the spheres under the cloth,
# hair lying on the jacket crossed it by a few mm as she moved, which shows as ragged pink patches on the jacket).
# 12 mm on the jacket flung a side strand out over her shoulder when she turned her head; 0 let it sink into the hood
CONE = 0.25  # protrusion rays go in directions u with u . normal >= CONE
RAY_COUNT = 96  # directions on a Fibonacci sphere, before the cone cut
RAY_REACH = 0.4  # m; a ray that meets no surface this far escapes through an opening, which counts as poking out
LAYER_GAP = 0.03  # m; a surface this soon after the last one along a ray is another layer of the same fold
MIN_HIT = 0.004  # m; smallest hit radius a joint keeps
JOINT_CLEARANCE = 0.001  # m; gap left between a joint's hit sphere and a collider at rest
SPRING_NAME = "Hair"
WIDE_KEEP = 0.025  # m; a strand whose swinging part is centred this far from its chain gets a chain of its own
WIDE_CLUSTER = 0.03  # m; such strands share a new chain when their mean offsets are this close
WIDE_MIN_VERTICES = 30  # smaller groups are scraps and stay on their chain
MAX_SEGMENT = 0.045  # m; longer hair spring bones are split into equal pieces (median VRoid bone 7.5 cm)
SPLIT_BLEND = 0.8  # pieces; each cut passes the hair weight to the next piece over this much of a piece
GROUP_CELL = 0.12  # m; collider groups: per surface, anchor bone and cell of this size
GROUP_REACH = 0.08  # m; a spring uses a group with a sphere surface this close to one of its joints
PIECE_DRAG = 0.6  # drag of split-bone joints (VRoid's 0.4 let the extra joints whip the tips 30 cm up in a head turn)
HANG_GRAVITY = 0.6  # gravity of hair joints whose bone starts below HANG_BONE (per bone; pieces share it)
HANG_STIFFNESS = 0.25  # and the share of their stiffness they keep (at 1, gravity loses to the modelled shape 0.2:0.52)
HANG_BONE = "J_Bip_C_Head"  # its head is the base of the skull (the shoulders left the nape hair stiff)
FRONT_MARGIN = 0.04  # m; a spring whose tip is this far in front of the neck is a front lock: it hangs only below
# FRONT_HANG_BONE and keeps its stiffness (it lies on the bust, which holds it there; with gravity from the jaw down,
# or with gravity winning, it slid off the curve of the bust and over the jacket's front edge)
FRONT_HANG_BONE = "J_Bip_L_Shoulder"
RESPONSE = 2.0  # every hair joint's stiffness and gravity times this: the same resting shape (their balance sets it), but
FRONT_RESPONSE = 3.0  # the hair keeps up with the body. VRM gravity is a push per step, far weaker against inertia
# than real gravity: at 1 a 12 cm hop lifted the front locks 15 cm across her face (3: 2.5 cm; back hair at 2: 4 cm)
SCALP_STIFFNESS = 1.0  # least stiffness of the joints of hanging hair above where it starts to hang (lying on the
# head, where the roots around it hold it): VRoid's 0.17 let a 9 cm root bone from the crown pivot, and in a jump the
# strand below flipped up over her head
POSE_RAMP = 30  # spring steps (0.5 s) over which a footprint pose is eased in, as tracking moves a body
SETTLE_STEPS = 240  # spring steps (1/60 s) per footprint pose (at 90 a front lock was still sliding into the V-neck)
ARMS_DOWN = [("J_Bip_L_UpperArm", (0, 1, 0), 75), ("J_Bip_R_UpperArm", (0, 1, 0), -75)]
TUCK = [("J_Sec_Hair1_14", (0, 1, 0), -14, 0.5)]  # (held root, world axis, degrees, ribbon share) turned after the
# bake, then the strand settles again below it and its ribbon is pulled in sideways to that share of its spread from
# the bones (narrow_ribbon): the strand behind her right ear hung plumb 2 cm outside the hair beside it, its ribbon
# reached 4.5 cm out past its bones (the springs move only the bones), and from behind it bowed out and came back in
# like a wire loop, with the jacket showing through the gap
HEAD_POSES = [  # (bone, world axis, degrees) turns; +z turns her head to her left, +y tilts it to her left
    [("J_Bip_C_Neck", (0, 0, 1), 25), ("J_Bip_C_Head", (0, 0, 1), 20), ("J_Bip_C_Head", (0, 1, 0), 10)],
    [("J_Bip_C_Neck", (0, 0, 1), -25), ("J_Bip_C_Head", (0, 0, 1), -20), ("J_Bip_C_Head", (0, 1, 0), -10)],
    [("J_Bip_C_Neck", (1, 0, 0), 15), ("J_Bip_C_Head", (1, 0, 0), 15)],  # looking down
    [("J_Bip_C_Neck", (1, 0, 0), -15), ("J_Bip_C_Head", (1, 0, 0), -15)],  # looking up
    [("J_Bip_C_Neck", (0, 0, 1), 15), ("J_Bip_C_Head", (0, 0, 1), 20), ("J_Bip_C_Head", (1, 0, 0), 15)],  # turned, down
    [("J_Bip_C_Neck", (0, 0, 1), -15), ("J_Bip_C_Head", (0, 0, 1), -20), ("J_Bip_C_Head", (1, 0, 0), 15)],
    [("J_Bip_C_Neck", (0, 1, 0), 10), ("J_Bip_C_Head", (0, 1, 0), 12)],  # tilted to her left
    [("J_Bip_C_Neck", (0, 1, 0), -10), ("J_Bip_C_Head", (0, 1, 0), -12)],
]
TORSO_POSES = [  # twisting the chest under the head slid the front locks into the skin in the V-neck
    [("J_Bip_C_Spine", (0, 0, 1), 20), ("J_Bip_C_Chest", (0, 0, 1), 20)],
    [("J_Bip_C_Spine", (0, 0, 1), -20), ("J_Bip_C_Chest", (0, 0, 1), -20)],
]
FOOTPRINT_POSES = [[]] + [ARMS_DOWN + pose for pose in [[]] + HEAD_POSES + TORSO_POSES]  # T-pose, then arms down
# with each head and torso pose
SEAT_GAPS = {"Puffer": 0.006, "Face": 0.0015, "Body": 0.0015}  # m; hair ends at least this far outside each surface
# at rest. Not the Cardigan: pushing locks off its open neckline edge along its face normals sent them into the
# collarbone skin (724 -> 326 crossings with it, 221 without); the Cardigan is seated along the skin normal instead
UNDER = ("Cardigan", "Body", 0.003)  # (garment, skin, gap m): hair that a ray out along the skin normal finds under the
# garment (a front lock dropped into the V-neck under its edge) is pushed out along that ray to the gap
UNDER_REACH = 0.06  # m; skin this close to a hair vertex gives the outward direction
UNDER_DEPTH = 0.03  # m; the garment at most this far out along the ray (further is another layer)
SEAT_DEPTH = 0.02  # m; hair deeper inside than this is another layer, not a dipping ribbon edge, and is left alone
SEAT_SMOOTHING = 12  # passes that spread each push over the hair mesh around it
SEAT_ROUNDS = 5  # push rounds at most (a push can expose a new crossing next to it)
ANCHORS = ("J_Bip_C_Hips", "J_Bip_C_Spine", "J_Bip_C_Chest", "J_Bip_C_UpperChest", "J_Bip_C_Neck", "J_Bip_C_Head",
           "J_Bip_L_Shoulder", "J_Bip_R_Shoulder", "J_Bip_L_UpperArm", "J_Bip_R_UpperArm", "J_Bip_L_LowerArm",
           "J_Bip_R_LowerArm", "J_Bip_L_Hand", "J_Bip_R_Hand", "J_Bip_L_UpperLeg", "J_Bip_R_UpperLeg",
           "J_Bip_L_LowerLeg", "J_Bip_R_LowerLeg")


def anchor_bone(group_name):
    """The humanoid bone a collider hangs on for a surface weighted most to this vertex group: bust springs map to the
    upper chest and fingers to the hand, since colliders should move with the body, not with other springs."""
    if group_name in ANCHORS:
        return group_name
    if "Bust" in group_name:
        return "J_Bip_C_UpperChest"
    for side in ("L", "R"):
        if group_name.startswith(f"J_Bip_{side}_"):
            return f"J_Bip_{side}_Hand"
    return None


def ray_directions():
    """Unit vectors spread evenly over the sphere (Fibonacci lattice), for the protrusion test."""
    golden = math.pi * (3.0 - math.sqrt(5.0))
    directions = []
    for index in range(RAY_COUNT):
        height = 1.0 - 2.0 * (index + 0.5) / RAY_COUNT
        ring = math.sqrt(1.0 - height * height)
        directions.append(Vector((ring * math.cos(golden * index), ring * math.sin(golden * index), height)))
    return directions


def spring_moved_indices(hair, rig):
    """Indices of the hair vertices the hair springs move: at least half their weight on hair joints."""
    joint_bones = {joint.node.bone_name for spring in rig.data.vrm_addon_extension.spring_bone1.springs
                   if spring.vrm_name == SPRING_NAME for joint in spring.joints}
    joint_groups = {group.index for group in hair.vertex_groups if group.name in joint_bones}
    return [vertex.index for vertex in hair.data.vertices
            if sum(element.weight for element in vertex.groups if element.group in joint_groups) >= 0.5]


def outer_tree(obj, fragments, posed=False):
    """BVH (world space, at rest, or posed: as the armature deforms it now) of an object's faces whose material name
    contains one of the fragments, with each face's open (boundary) edges as world-space segments, indexed like the
    BVH faces."""
    allowed = {index for index, slot in enumerate(obj.material_slots)
               if slot.material and any(fragment in slot.material.name for fragment in fragments)}
    vertices = [obj.matrix_world @ vertex.co for vertex in obj.data.vertices]
    if posed:
        shown = [(modifier, modifier.show_viewport) for modifier in obj.modifiers if modifier.type != "ARMATURE"]
        for modifier, _ in shown:  # outline modifiers add vertices; only the armature deformation is wanted
            modifier.show_viewport = False
        evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = evaluated.to_mesh()
        vertices = [obj.matrix_world @ vertex.co for vertex in mesh.vertices]
        evaluated.to_mesh_clear()
        for modifier, visible in shown:
            modifier.show_viewport = visible
    faces = [polygon for polygon in obj.data.polygons if polygon.material_index in allowed]
    edge_uses = {}
    for polygon in faces:
        for key in polygon.edge_keys:
            edge_uses[key] = edge_uses.get(key, 0) + 1
    open_edges = [[(vertices[key[0]], vertices[key[1]]) for key in polygon.edge_keys if edge_uses[key] == 1]
                  for polygon in faces]
    return BVHTree.FromPolygons(vertices, [tuple(polygon.vertices) for polygon in faces]), open_edges


def surface_gap(surface, point, reach):
    """Signed distance from a point to a surface (positive outside, nearest-face test within reach) and the face
    normal to push along; None if nothing is that close or the nearest point is on an open edge (there inside and
    outside are not defined)."""
    tree, open_edges = surface
    location, normal, face, distance = tree.find_nearest(point, reach)
    if location is None:
        return None
    for start, end in open_edges[face]:
        axis = end - start
        along = max(0.0, min(1.0, (location - start).dot(axis) / max(axis.length_squared, 1e-12)))
        if (start + axis * along - location).length < 2e-4:
            return None
    return (distance if (point - location).dot(normal) >= 0.0 else -distance), normal


def seat_hair(hair, moved, surfaces, under=None):
    """Push spring-moved hair out to each surface's gap (surfaces: [(surface, gap)]). A vertex closer than the gap
    (or inside, up to SEAT_DEPTH) needs a push along the nearest face's normal. With under=(garment, skin, gap), a
    vertex the garment covers along the skin's outward normal (or is closer than the gap) needs a push out along that
    normal, which stays defined at the garment's open edges. A crossing hair triangle is also
    sampled at its edge midpoints and centre (a puff ridge can poke through between the corners); the deepest sample
    inside sets a push for all three corners. The pushes are spread over the hair mesh in SEAT_SMOOTHING passes (each
    vertex keeps at least its own push), so a lock lifts as a whole. Repeats while pushes are needed and keeps the
    round with the fewest crossings. Returns the crossing counts per round."""
    matrix = hair.matrix_world
    inverse = matrix.inverted()
    moved_set = set(moved)
    edges = numpy.array([tuple(edge.vertices) for edge in hair.data.edges])
    neighbour_count = numpy.bincount(edges.ravel(), minlength=len(hair.data.vertices)).astype(float)[:, None]
    polygons = [tuple(polygon.vertices) for polygon in hair.data.polygons if moved_set.intersection(polygon.vertices)]
    counts, best = [], None
    for _ in range(SEAT_ROUNDS + 1):
        world = [matrix @ vertex.co for vertex in hair.data.vertices]
        hair_tree = BVHTree.FromPolygons(world, polygons)
        needs = {}
        crossings = 0
        def need(index, push):
            """Keep the biggest push asked for a vertex."""
            if push.length > 1e-5 and (index not in needs or push.length > needs[index].length):
                needs[index] = push

        for surface, gap in surfaces:
            for index in moved:
                found = surface_gap(surface, world[index], max(gap, SEAT_DEPTH))
                if found and -SEAT_DEPTH < found[0] < gap - 2e-4:
                    need(index, found[1] * (gap - found[0]))
            pairs = hair_tree.overlap(surface[0])
            crossings += len(pairs)
            for hair_polygon in {hair_polygon for hair_polygon, _ in pairs}:
                corners = [world[index] for index in polygons[hair_polygon]]
                centre = sum(corners, Vector()) / len(corners)
                samples = [(corners[index] + corners[index - 1]) / 2 for index in range(len(corners))] + [centre]
                found = [gap_found for gap_found in (surface_gap(surface, sample, SEAT_DEPTH) for sample in samples)
                         if gap_found and gap_found[0] < 0.0]
                if found:
                    depth, normal = min(found, key=lambda gap_found: gap_found[0])
                    for index in polygons[hair_polygon]:
                        need(index, normal * (gap - depth))
        if under:
            garment, skin, under_gap = under
            crossings += len(hair_tree.overlap(garment[0]))
            for index in moved:
                location, normal, _face, _distance = skin[0].find_nearest(world[index], UNDER_REACH)
                if location is None:
                    continue
                hit, hit_normal, _face, travel = garment[0].ray_cast(world[index] - normal * under_gap, normal,
                                                                     under_gap + UNDER_DEPTH)
                if hit is not None and hit_normal.dot(normal) > 0.3:  # leaving the garment through its outside
                    need(index, normal * travel)
        counts.append(crossings)
        if best is None or crossings <= best[0]:
            best = (crossings, [vertex.co.copy() for vertex in hair.data.vertices])
        if not needs or len(counts) > SEAT_ROUNDS:
            break
        indices = numpy.array(list(needs))
        required = numpy.array([list(needs[index]) for index in indices])
        magnitude = numpy.linalg.norm(required, axis=1)
        direction = required / magnitude[:, None]
        field = numpy.zeros((len(world), 3))
        field[indices] = required
        for _ in range(SEAT_SMOOTHING):
            spread = numpy.zeros_like(field)
            numpy.add.at(spread, edges[:, 0], field[edges[:, 1]])
            numpy.add.at(spread, edges[:, 1], field[edges[:, 0]])
            field = 0.5 * field + 0.5 * spread / numpy.maximum(neighbour_count, 1.0)
            short = magnitude - numpy.einsum("ij,ij->i", field[indices], direction)
            field[indices] += numpy.maximum(short, 0.0)[:, None] * direction
        for vertex, offset in zip(hair.data.vertices, field):
            if offset.any():
                vertex.co = inverse @ (world[vertex.index] + Vector(offset))
    for vertex, position in zip(hair.data.vertices, best[1]):
        vertex.co = position
    hair.data.update()
    return counts


def strand_islands(hair):
    """The hair mesh's connected pieces (strands), as lists of vertex indices."""
    parent = numpy.arange(len(hair.data.vertices))
    def find(index):
        """Root of index's set, compressing the path."""
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index
    for edge in hair.data.edges:
        first, second = find(edge.vertices[0]), find(edge.vertices[1])
        if first != second:
            parent[first] = second
    islands = {}
    for index in range(len(parent)):
        islands.setdefault(find(index), []).append(index)
    return list(islands.values())


def divide_wide_chains(rig, hair):
    """Give strands that lie far from the spring chain they are weighted to a chain of their own: VRoid's automatic
    bone groups gave one chain the strands of a 15 cm wide part of the back hair, so in a head turn that chain swung
    them as one board and its outer strands cut 2-3 cm into the jacket. Strands whose swinging part (over half its
    weight on the chain) is centred more than WIDE_KEEP from the chain are grouped (mean offsets within WIDE_CLUSTER),
    and each group of WIDE_MIN_VERTICES or more gets a copy of the chain moved by the group's mean offset at each bone,
    with the chain's spring settings, collider groups and the group's weights. Returns the number of chains added."""
    springs = [spring for spring in rig.data.vrm_addon_extension.spring_bone1.springs if spring.vrm_name == SPRING_NAME]
    group_names = {group.index: group.name for group in hair.vertex_groups}
    world = [hair.matrix_world @ vertex.co for vertex in hair.data.vertices]
    chain_of = {}
    segments = {}
    for spring in springs:
        for joint in spring.joints:
            bone = rig.data.bones[joint.node.bone_name]
            chain_of[bone.name] = spring
            segments[bone.name] = (rig.matrix_world @ bone.head_local, rig.matrix_world @ bone.tail_local)
    def nearest_on(name, point):
        """Nearest point to point on bone name's segment."""
        head, tail = segments[name]
        _, share = intersect_point_line(point, head, tail)
        return head.lerp(tail, min(1.0, max(0.0, share)))

    def side_offset(names, point):
        """Point's offset from the nearest bone of names, across that bone's line only (hair past the chain's last
        bone hangs on along it, so that length is not an offset)."""
        name = min(names, key=lambda bone_name: (nearest_on(bone_name, point) - point).length)
        return point - intersect_point_line(point, *segments[name])[0]
    owned = {}
    for island in strand_islands(hair):
        weights = {}
        for index in island:
            for element in hair.data.vertices[index].groups:
                name = group_names[element.group]
                if name in chain_of:
                    weights[chain_of[name].as_pointer()] = weights.get(chain_of[name].as_pointer(), 0.0) + element.weight
        if weights:
            pointer, weight = max(weights.items(), key=lambda item: item[1])
            if weight >= 0.7 * sum(weights.values()):
                owned.setdefault(pointer, []).append(island)
    plans = []
    for spring in springs:
        names = [joint.node.bone_name for joint in spring.joints]
        far = []
        for island in owned.get(spring.as_pointer(), []):
            swinging = [index for index in island  # the part the chain moves, not the roots on the scalp
                        if sum(element.weight for element in hair.data.vertices[index].groups
                               if group_names[element.group] in names) > 0.5]
            if not swinging:
                continue
            offsets = [side_offset(names, world[index]) for index in swinging]
            mean = sum(offsets, Vector()) / len(offsets)
            if mean.length > WIDE_KEEP:
                far.append((mean, island))
        clusters = []
        for mean, island in sorted(far, key=lambda item: -len(item[1])):
            for cluster in clusters:
                if (cluster[0] / len(cluster[1]) - mean).length <= WIDE_CLUSTER:
                    cluster[0] += mean
                    cluster[1].append(island)
                    break
            else:
                clusters.append([mean.copy(), [island]])
        for _, islands in clusters:
            members = [index for island in islands for index in island]
            if len(members) < WIDE_MIN_VERTICES:  # scraps
                continue
            offsets = []
            for name in names:
                found = [side_offset([name], world[index]) for index in members
                         for element in hair.data.vertices[index].groups
                         if group_names[element.group] == name and element.weight > 0.3]
                offsets.append(sum(found, Vector()) / len(found) if found else None)
            known = [offset for offset in offsets if offset is not None]
            if not known:
                continue
            for position, offset in enumerate(offsets):  # bones with no member weight copy the nearest known offset
                if offset is None:
                    offsets[position] = min(((abs(other - position), offsets[other]) for other in range(len(offsets))
                                             if offsets[other] is not None), key=lambda item: item[0])[1]
            plans.append((spring, names, offsets, members))
    suffixes = {}
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    edit_bones = rig.data.edit_bones
    inverse = rig.matrix_world.inverted()
    new_names = []
    for spring, names, offsets, _members in plans:
        letter = string.ascii_lowercase[suffixes.setdefault(names[0], 0)]
        suffixes[names[0]] += 1
        created, previous = [], edit_bones[names[0]].parent
        for position, name in enumerate(names):
            source = edit_bones[name]
            bone = edit_bones.new(name.replace("_end", "") + letter + ("_end" if name.endswith("_end") else ""))
            bone.head = inverse @ (segments[name][0] + offsets[position])
            bone.tail = inverse @ (segments[name][1] + offsets[position])
            bone.roll = source.roll
            bone.parent = previous
            bone.use_connect = previous is not None and position > 0 and (previous.tail - bone.head).length < 1e-4
            bone.use_deform = source.use_deform
            created.append(bone.name)
            previous = bone
        for position in range(len(created) - 1):  # connect each bone to the next one's head
            edit_bones[created[position]].tail = edit_bones[created[position + 1]].head
        new_names.append(created)
    bpy.ops.object.mode_set(mode="OBJECT")
    for (spring, names, _offsets, members), created in zip(plans, new_names):
        renamed = dict(zip(names, created))
        groups = {name: hair.vertex_groups.get(name) or hair.vertex_groups.new(name=name) for name in created}
        for index in members:
            moves = [(element.group, group_names[element.group], element.weight)
                     for element in hair.data.vertices[index].groups if group_names[element.group] in renamed]
            for group_index, name, weight in moves:
                hair.vertex_groups[group_index].remove([index])
                groups[renamed[name]].add([index], weight, "ADD")
        copy = rig.data.vrm_addon_extension.spring_bone1.springs.add()
        copy.vrm_name = SPRING_NAME
        copy.center.bone_name = spring.center.bone_name
        for joint, name in zip(spring.joints, created):
            added = copy.joints.add()
            added.node.bone_name = name
            for attribute in ("hit_radius", "stiffness", "gravity_power", "gravity_dir", "drag_force"):
                setattr(added, attribute, getattr(joint, attribute))
        for group in spring.collider_groups:
            copy.collider_groups.add().collider_group_uuid = group.collider_group_uuid
    return len(plans)


def split_chains(rig, hair):
    """Split every hair spring bone below the root bone that is longer than MAX_SEGMENT into equal pieces: new bones NAME_1, NAME_2, ... chained
    after it, the bone's children moved to the last piece. Each piece takes the bone's hair weight by position along
    it, passed on over SPLIT_BLEND of a piece at each cut. The VRM joints get the pieces. A joint's stiffness pulls its
    tail back toward its rest direction at a fixed speed, so in a turn every joint of a chain trails a little and the
    tip trails by the sum: each piece gets n times the bone's stiffness and PIECE_DRAG, which keeps the split chain's
    swing near the whole bone's. Gravity also moves a tail a fixed distance per frame, so each piece gets 1/n of it;
    joints below HANG_BONE get HANG_GRAVITY pointing down and HANG_STIFFNESS of their stiffness (front locks, see
    FRONT_MARGIN, hang only below FRONT_HANG_BONE and keep their stiffness); the joints above that in a hanging chain
    get at least SCALP_STIFFNESS. Then every joint's stiffness
    and gravity are scaled by RESPONSE (FRONT_RESPONSE for front locks). Returns the number of joints added.
    """
    springs = [spring for spring in rig.data.vrm_addon_extension.spring_bone1.springs if spring.vrm_name == SPRING_NAME]
    pieces = {}
    for spring in springs:
        for joint in list(spring.joints)[1:-1]:  # the root bone stays whole: its pieces sat between neck and hood
            bone = rig.data.bones[joint.node.bone_name]  # colliders, which pinned them in a head turn
            count = math.ceil(bone.length / MAX_SEGMENT)
            if count > 1:
                pieces[bone.name] = (count, rig.matrix_world @ bone.head_local, rig.matrix_world @ bone.tail_local)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    edit_bones = rig.data.edit_bones
    for name, (count, _head, _tail) in pieces.items():
        bone = edit_bones[name]
        children = list(bone.children)
        head, tail, previous = bone.head.copy(), bone.tail.copy(), bone
        bone.tail = head.lerp(tail, 1.0 / count)
        for index in range(1, count):
            piece = edit_bones.new(f"{name}_{index}")
            piece.head = head.lerp(tail, index / count)
            piece.tail = head.lerp(tail, (index + 1) / count)
            piece.roll = bone.roll
            piece.parent = previous
            piece.use_connect = True
            piece.use_deform = True
            previous = piece
        for child in children:
            child.parent = previous
    bpy.ops.object.mode_set(mode="OBJECT")
    groups = {group.name: group for group in hair.vertex_groups}
    for name, (count, head, tail) in pieces.items():
        group = groups.get(name)
        if group is None:
            continue
        piece_groups = [group] + [hair.vertex_groups.new(name=f"{name}_{index}") for index in range(1, count)]
        axis = tail - head
        for vertex in hair.data.vertices:
            weight = next((element.weight for element in vertex.groups if element.group == group.index), 0.0)
            if weight <= 0.0:
                continue
            position = count * (hair.matrix_world @ vertex.co - head).dot(axis) / axis.length_squared
            passed = [1.0] + [min(1.0, max(0.0, (position - cut) / SPLIT_BLEND + 0.5)) for cut in range(1, count)] + [0.0]
            for index, piece_group in enumerate(piece_groups):
                share = weight * (passed[index] - passed[index + 1])
                if share > 1e-4:
                    piece_group.add([vertex.index], share, "REPLACE")
                elif index == 0:
                    group.remove([vertex.index])
    added = 0
    back_height = (rig.matrix_world @ rig.data.bones[HANG_BONE].head_local).z
    front_height = (rig.matrix_world @ rig.data.bones[FRONT_HANG_BONE].head_local).z
    front_y = (rig.matrix_world @ rig.data.bones["J_Bip_C_Neck"].head_local).y - FRONT_MARGIN
    for spring in springs:
        tip = rig.matrix_world @ rig.data.bones[spring.joints[-1].node.bone_name].head_local
        front = tip.y < front_y
        hang_height, hang_stiffness = (front_height, 1.0) if front else (back_height, HANG_STIFFNESS)
        settings = [(joint.node.bone_name, joint.stiffness, joint.drag_force, joint.gravity_power,
                     tuple(joint.gravity_dir), joint.hit_radius) for joint in spring.joints]
        spring.joints.clear()
        for name, stiffness, drag, gravity, gravity_dir, hit_radius in settings:
            count = pieces[name][0] if name in pieces else 1
            for piece_name in [name] + [f"{name}_{index}" for index in range(1, count)]:
                joint = spring.joints.add()
                joint.node.bone_name = piece_name
                joint.stiffness = stiffness * count
                joint.drag_force = PIECE_DRAG if count > 1 else drag
                joint.gravity_power = gravity / count
                joint.gravity_dir = gravity_dir
                if (rig.matrix_world @ rig.data.bones[piece_name].head_local).z < hang_height:
                    joint.gravity_power = HANG_GRAVITY / count
                    joint.stiffness *= hang_stiffness
                    joint.gravity_dir = (0.0, 0.0, -1.0)
                joint.hit_radius = hit_radius
            added += count - 1
        joints = list(spring.joints)
        hangs = [joint.gravity_dir[2] < -0.99 and joint.gravity_power > 0 for joint in joints[:-1]]
        if any(hangs):
            for joint in joints[:hangs.index(True)]:  # the part lying on the head
                joint.stiffness = max(joint.stiffness, SCALP_STIFFNESS)
        response = FRONT_RESPONSE if front else RESPONSE
        for joint in joints:
            joint.stiffness *= response
            joint.gravity_power *= response
    return added


def hold_roots(rig):
    """Give the root joint of every chain that hangs from its root (a nape strand) the stiffness of hair lying on the
    scalp, after the rest-shape bake, so the root keeps the direction it settled to: hung loose, a nape strand's 11 cm
    root bone swung 65 degrees forward in a head tilt, into the gap between neck and hood, and stayed there (stiffened
    before the bake, the roots kept their T-pose direction and stood out from her back). Returns how many."""
    held = 0
    for spring in rig.data.vrm_addon_extension.spring_bone1.springs:
        root = spring.joints[0] if spring.vrm_name == SPRING_NAME and len(spring.joints) else None
        if root is not None and root.gravity_dir[2] < -0.99 and root.gravity_power > 0:
            root.stiffness = max(root.stiffness, SCALP_STIFFNESS * RESPONSE)
            held += 1
    return held


def turn(rig, bone_name, axis, degrees):
    """Rotate a pose bone about its head around a world axis (as render.py's test poses do)."""
    pose_bone = rig.pose.bones[bone_name]
    bpy.context.view_layer.update()
    current = pose_bone.matrix
    head = current.translation.copy()
    rotation = Matrix.Rotation(math.radians(degrees), 4, Vector(axis))
    pose_bone.matrix = Matrix.Translation(head) @ rotation @ Matrix.Translation(-head) @ current
    bpy.context.view_layer.update()


def settle(rig, turns):
    """Put the rig in a pose and let the hair fall as a VRM app would show it: the turns (see turn) are eased in from
    the rest pose over POSE_RAMP steps of the VRM add-on's spring simulation, then the springs run to SETTLE_STEPS. The
    spring state is cleared first, so each pose starts from the rest shape."""
    from bl_ext.blender_org.vrm.editor.spring_bone1 import handler
    extension = rig.data.vrm_addon_extension
    spring_bone = extension.spring_bone1
    joint_bones = {joint.node.bone_name for spring in spring_bone.springs for joint in spring.joints}
    for spring in spring_bone.springs:
        for joint in spring.joints:
            joint.animation_state.initialized_as_tail = False
    version = extension.spec_version
    extension.spec_version = "1.0"
    spring_bone.enable_animation = True
    for step in range(SETTLE_STEPS):
        if step <= POSE_RAMP:
            share = 0.5 - 0.5 * math.cos(math.pi * step / POSE_RAMP)
            for pose_bone in rig.pose.bones:
                if pose_bone.name not in joint_bones:
                    pose_bone.matrix_basis = Matrix.Identity(4)
            for bone_name, axis, degrees in turns:
                turn(rig, bone_name, axis, degrees * share)
        handler.update_pose_bone_rotations(bpy.context, 1.0 / 60.0)
        bpy.context.view_layer.update()
    spring_bone.enable_animation = False
    extension.spec_version = version


def bake_settled_rest(rig, hair, only=None):
    """Make the hair's rest shape the one its springs settle to with her arms down (ARMS_DOWN, how VTuber apps show
    her; the hair hangs from the head, which that pose does not move): settle, then give every hair spring bone its
    settled pose as rest and the hair mesh its settled (armature-deformed) vertex positions (pose_as_rest). Settled in
    the T-pose, the jacket front sat elsewhere and pushed the front locks 2 cm forward, and with no gravity above the
    shoulder they kept that shape once the arms came down. Returns the largest vertex move (m)."""
    settle(rig, ARMS_DOWN)
    return pose_as_rest(rig, hair, only)


def pose_as_rest(rig, hair, only=None):
    """Give every hair spring bone (or only the bones named in only, and the vertices weighted to them) its current
    pose as rest and the hair mesh its current (armature-deformed) vertex positions, so the hair keeps that shape with
    no pose; only the hair mesh is weighted to these bones. Returns the largest vertex move (m)."""
    bone_names = {joint.node.bone_name for spring in rig.data.vrm_addon_extension.spring_bone1.springs
                  if spring.vrm_name == SPRING_NAME for joint in spring.joints}
    if only is not None:
        bone_names &= only
    matrices = {name: rig.pose.bones[name].matrix.copy() for name in bone_names}
    shown = [(modifier, modifier.show_viewport) for modifier in hair.modifiers if modifier.type != "ARMATURE"]
    for modifier, _ in shown:  # the outline geometry nodes add vertices; only the armature deformation is wanted
        modifier.show_viewport = False
    evaluated = hair.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    settled = numpy.empty(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", settled)
    evaluated.to_mesh_clear()
    for modifier, visible in shown:
        modifier.show_viewport = visible
    rest = numpy.empty(len(hair.data.vertices) * 3)
    hair.data.vertices.foreach_get("co", rest)
    for pose_bone in rig.pose.bones:
        pose_bone.matrix_basis = Matrix.Identity(4)
    for spring in rig.data.vrm_addon_extension.spring_bone1.springs:
        for joint in spring.joints:
            joint.animation_state.initialized_as_tail = False
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    edit_bones = rig.data.edit_bones
    for name in sorted(bone_names, key=lambda bone_name: len(edit_bones[bone_name].parent_recursive)):
        edit_bones[name].matrix = matrices[name]  # keeps the length; connected heads already meet their parents' tails
    bpy.ops.object.mode_set(mode="OBJECT")
    if only is not None:  # the other strands keep their rest shape
        groups = {group.index for group in hair.vertex_groups if group.name in bone_names}
        keep = numpy.array([not any(element.group in groups and element.weight > 0 for element in vertex.groups)
                            for vertex in hair.data.vertices]).repeat(3)
        settled[keep] = rest[keep]
    hair.data.vertices.foreach_set("co", settled)
    hair.data.update()
    bpy.context.view_layer.update()
    return float(numpy.linalg.norm((settled - rest).reshape(-1, 3), axis=1).max())


def narrow_ribbon(rig, hair, bone_names, share):
    """Pull the hair weighted to the named bones in toward them: each vertex's horizontal offset from the nearest
    point on those bones shrinks to share, in proportion to its weight on them. Returns how many vertices moved."""
    segments = [(rig.matrix_world @ rig.data.bones[name].head_local, rig.matrix_world @ rig.data.bones[name].tail_local)
                for name in bone_names]
    groups = {group.index for group in hair.vertex_groups if group.name in bone_names}
    moved = 0
    for vertex in hair.data.vertices:
        weight = sum(element.weight for element in vertex.groups if element.group in groups)
        if weight <= 0:
            continue
        position = hair.matrix_world @ vertex.co
        nearest = min((head.lerp(tail, min(max(intersect_point_line(position, head, tail)[1], 0.0), 1.0))
                       for head, tail in segments), key=lambda point: (position - point).length)
        offset = position - nearest
        offset.z = 0.0
        vertex.co = hair.matrix_world.inverted() @ (position - offset * (1.0 - share) * min(weight, 1.0))
        moved += 1
    hair.data.update()
    return moved


def posed_joints(rig, spring_list):
    """Each spring's joint positions in the current pose, each paired with per-anchor-bone matrices that carry a posed
    world point back to where it would sit relative to that bone at rest, so it can be compared with a rest-pose
    sphere hung on that bone (a thigh sphere moves 20 cm when she sits)."""
    unposes = {}
    for name in ANCHORS:
        pose_bone = rig.pose.bones.get(name)
        if pose_bone:
            unposes[name] = (rig.matrix_world @ pose_bone.bone.matrix_local) @ (rig.matrix_world @ pose_bone.matrix).inverted()
    return {spring.as_pointer(): [(rig.matrix_world @ rig.pose.bones[joint.node.bone_name].head, unposes)
                                  for joint in spring.joints] for spring in spring_list}


def hair_reach(rig, hair, moved, names):
    """Per surface name, the indices of its faces that lie within REACH of the spring-moved hair settled at rest or in
    one of the FOOTPRINT_POSES (faces and hair compared in the same pose); and per hair spring, its joint positions
    (world) in those poses."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    near = {name: set() for name in names}
    springs = [spring for spring in rig.data.vrm_addon_extension.spring_bone1.springs if spring.vrm_name == SPRING_NAME]
    joints = {spring.as_pointer(): [] for spring in springs}
    for turns in FOOTPRINT_POSES:
        settle(rig, turns)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        evaluated = hair.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        tree = KDTree(len(moved))
        for position, index in enumerate(moved):
            tree.insert(hair.matrix_world @ mesh.vertices[index].co, position)
        tree.balance()
        evaluated.to_mesh_clear()
        for pointer, records in posed_joints(rig, springs).items():
            joints[pointer] += records
        for name in names:
            obj = bpy.data.objects[name]
            evaluated = obj.evaluated_get(depsgraph)
            mesh = evaluated.to_mesh()
            for polygon in mesh.polygons:
                if tree.find(obj.matrix_world @ polygon.center)[2] <= REACH:
                    near[name].add(polygon.index)
            evaluated.to_mesh_clear()
        for pose_bone in rig.pose.bones:
            pose_bone.matrix_basis = Matrix.Identity(4)
        for spring in rig.data.vrm_addon_extension.spring_bone1.springs:
            for joint in spring.joints:
                joint.animation_state.initialized_as_tail = False
        bpy.context.view_layer.update()
    return near, joints


def surface_samples(obj, fragments, z_range, x_limit, y_limit, near):
    """Samples of one surface near the hair (near: indices of its faces within reach): (point, outward normal, anchor
    bone) per GRID cell."""
    mesh = obj.data
    matrix = obj.matrix_world
    rotation = matrix.to_3x3().inverted().transposed()
    allowed = {index for index, slot in enumerate(obj.material_slots)
               if slot.material and any(fragment in slot.material.name for fragment in fragments)}
    group_names = {group.index: group.name for group in obj.vertex_groups}
    outer = [polygon for polygon in mesh.polygons if polygon.material_index in allowed]
    samples, seen = [], set()
    for polygon in outer:
        centre = matrix @ polygon.center
        if not (z_range[0] <= centre.z <= z_range[1] and abs(centre.x) <= x_limit and centre.y <= y_limit):
            continue
        if polygon.index not in near:
            continue
        cell = tuple(int(math.floor(value / GRID)) for value in centre)
        if cell in seen:
            continue
        seen.add(cell)
        weights = {}
        for index in polygon.vertices:
            for element in mesh.vertices[index].groups:
                bone = anchor_bone(group_names.get(element.group, ""))
                if bone:
                    weights[bone] = weights.get(bone, 0.0) + element.weight
        if weights:
            samples.append((centre, (rotation @ polygon.normal).normalized(), max(weights, key=weights.get)))
    return samples


def outermost_layer(tree, origin, direction):
    """Distance along a ray to the last surface of the first stack of layers it crosses (each next layer within
    LAYER_GAP of the one before), or None if the ray meets nothing within RAY_REACH."""
    outermost, travelled, start = None, 0.0, origin
    for _ in range(6):
        location, _normal, _index, distance = tree.ray_cast(start, direction, RAY_REACH - travelled)
        if location is None or (outermost is not None and travelled + distance - outermost > LAYER_GAP):
            break
        travelled += distance
        outermost = travelled
        start = location + direction * 1e-4
        travelled += 1e-4
    return outermost


def biggest_radius(point, normal, tree, directions):
    """Biggest radius in RADII whose sphere touches the surface at point from inside without poking out of it (no
    outward-cone ray from its centre leaves the outermost layer sooner than radius - PROTRUDE, and none escapes); 0 if
    none fits."""
    cone = [direction for direction in directions if direction.dot(normal) >= CONE]
    for radius in RADII:
        centre = point - normal * radius
        if all((layer := outermost_layer(tree, centre, direction)) is not None and layer >= radius - PROTRUDE
               for direction in cone):
            return radius
    return 0.0


def place_spheres(samples, tree, directions):
    """Fewest spheres, biggest first, so every sample has a sphere surface at most COVER under it. Returns
    [(centre, radius, bone)] and the number of samples no sphere fits under."""
    sized = [(biggest_radius(point, normal, tree, directions), point, normal, bone) for point, normal, bone in samples]
    unfit = sum(1 for radius, *_ in sized if radius == 0.0)
    sized = sorted((item for item in sized if item[0] > 0.0), key=lambda item: -item[0])
    points = numpy.array([list(item[1]) for item in sized]).reshape(-1, 3)
    normals = numpy.array([list(item[2]) for item in sized]).reshape(-1, 3)
    covered = numpy.zeros(len(sized), dtype=bool)
    spheres = []
    for index, (radius, point, normal, bone) in enumerate(sized):
        if covered[index]:
            continue
        centre = numpy.array(point) - numpy.array(normal) * radius
        offsets = points - centre
        distances = numpy.linalg.norm(offsets, axis=1)
        under = numpy.einsum("ij,ij->i", offsets, normals) > 0.0
        covered |= under & (distances - radius <= COVER) & (distances - radius >= -PROTRUDE - 0.001)
        spheres.append((Vector(centre), radius, bone))
    return spheres, unfit


def hair_joints(rig, name=SPRING_NAME):
    """Per spring of that name: the joint list and the rest world position each joint moves (the next joint's head)."""
    chains = []
    for spring in rig.data.vrm_addon_extension.spring_bone1.springs:
        if spring.vrm_name != name:
            continue
        names = [joint.node.bone_name for joint in spring.joints]
        moved = [rig.matrix_world @ rig.data.bones[name].head_local for name in names[1:]]
        chains.append((spring, moved))
    return chains


def spring_colliders(rig, spring):
    """Per collider group a spring uses: (group reference index, [(world centre, radius)] of its sphere colliders)."""
    spring_bone = rig.data.vrm_addon_extension.spring_bone1
    colliders = {collider.uuid: collider for collider in spring_bone.colliders}
    groups = {group.uuid: group for group in spring_bone.collider_groups}
    found = []
    for position, reference in enumerate(spring.collider_groups):
        spheres = []
        for item in groups[reference.collider_group_uuid].colliders:
            collider = colliders[item.collider_uuid]
            matrix = rig.matrix_world @ rig.pose.bones[collider.node.bone_name].matrix
            spheres.append((matrix @ Vector(collider.shape.sphere.offset), collider.shape.sphere.radius))
        found.append((position, spheres))
    return found


def drop_trapping_groups(rig, chains):
    """Remove from each hair spring any collider group with a sphere that holds one of its joints at rest (closer than
    MIN_HIT plus JOINT_CLEARANCE). Returns the number of groups removed."""
    dropped = 0
    for spring, moved in chains:
        trapping = [position for position, spheres in spring_colliders(rig, spring)
                    if any((point - centre).length - radius < MIN_HIT + JOINT_CLEARANCE - 1e-4  # shrunk ones sit at
                           for centre, radius in spheres for point in moved)]  # exactly this gap
        for position in reversed(trapping):
            spring.collider_groups.remove(position)
            dropped += 1
    return dropped


def shrink_off_joints(spheres, joint_points):
    """Shrink every sphere that would hold a hair joint at rest so the joint keeps MIN_HIT plus JOINT_CLEARANCE; drop
    spheres that become smaller than half the smallest radius. Returns the kept spheres and the number shrunk."""
    kept, shrunk = [], 0
    for centre, radius, bone in spheres:
        nearest = min((point - centre).length for point in joint_points)
        limit = nearest - MIN_HIT - JOINT_CLEARANCE
        if limit < radius:
            shrunk += 1
            radius = limit
        if radius >= RADII[-1] / 2:
            kept.append((centre, radius, bone))
    return kept, shrunk


def grow_shell(spheres, shell, joint_hits):
    """Grow each sphere by shell so the spheres sit just outside the cloth, but only as far as it stays clear of every
    resting hair joint's hit sphere (joint_hits: [(point, hit radius)]), and never below its own size: a joint the
    grown sphere reached was pushed out at the first spring step, the joints below kept their angle to it, and the rest
    bake kept the front locks levered 3 cm off her chest. Returns the spheres and how many were capped."""
    grown, capped = [], 0
    for centre, radius, bone in spheres:
        room = min((point - centre).length - hit for point, hit in joint_hits) - JOINT_CLEARANCE
        if shell and room < radius + shell:
            capped += 1
        grown.append((centre, max(radius, min(radius + shell, room)), bone))
    return grown, capped


def write_colliders(rig, groups, joints, name=SPRING_NAME, reach=GROUP_REACH):
    """Add the spheres as VRM 1.0 colliders in collider groups (named NAME_surface_bone_n) per surface, anchor bone and
    GROUP_CELL cell, and give each spring of that name the groups that come within reach of its joints (joints:
    per spring pointer, posed_joints records from the footprint poses; each is compared with a group in that group's
    bone frame). Returns (group count, joint x collider checks per frame for those springs)."""
    import uuid
    spring_bone = rig.data.vrm_addon_extension.spring_bone1
    regions = {}
    for surface, spheres in groups.items():
        for centre, radius, bone in spheres:
            cell = tuple(int(math.floor(value / GROUP_CELL)) for value in centre)
            regions.setdefault((surface, bone, cell), []).append((centre, radius, bone))
    written = []
    for (surface, bone, _cell), spheres in regions.items():
        group = spring_bone.collider_groups.add()
        group.vrm_name = f"{name}_{surface}_{bone.replace('J_Bip_', '')}_{len(written)}"
        group.uuid = uuid.uuid4().hex
        for centre, radius, bone in spheres:
            collider = spring_bone.colliders.add()
            collider.uuid = uuid.uuid4().hex
            collider.node.bone_name = bone
            collider.shape_type = collider.SHAPE_TYPE_SPHERE.identifier
            collider.shape.sphere.offset = tuple((rig.matrix_world @ rig.pose.bones[bone].matrix).inverted() @ centre)
            collider.shape.sphere.radius = radius
            group.colliders.add().collider_uuid = collider.uuid
        written.append((group.uuid, spheres))
    checks = 0
    for spring in spring_bone.springs:
        if spring.vrm_name != name:
            continue
        records = joints[spring.as_pointer()]
        for group_uuid, spheres in written:
            bone = spheres[0][2]
            points = [unposes[bone] @ point for point, unposes in records]
            if any((point - centre).length - radius <= reach for centre, radius, _ in spheres for point in points):
                spring.collider_groups.add().collider_group_uuid = group_uuid
                checks += len(spring.joints) * len(spheres)
    return len(written), checks


def hands_first(rig):
    """Put each hair spring's arm and hand collider groups before all others. VRM apps push a joint out of each
    collider in group order, so the last push wins: with the head and face last, a hand can sweep the bangs aside but
    never press them into the face (the hand passes through the hair instead). Returns the number of groups moved."""
    spring_bone = rig.data.vrm_addon_extension.spring_bone1
    names = {group.uuid: group.vrm_name for group in spring_bone.collider_groups}
    moved = 0
    for spring in spring_bone.springs:
        if spring.vrm_name != SPRING_NAME:
            continue
        arms = [index for index, reference in enumerate(spring.collider_groups)
                if any(part in names[reference.collider_group_uuid] for part in ("Hand", "LowerArm", "UpperArm"))]
        for target, index in enumerate(arms):
            if index != target:
                spring.collider_groups.move(index, target)
                moved += 1
    return moved


def clamp_hit_radii(rig, chains):
    """Set each hair joint's hit radius to at most its rest gap to the nearest collider its spring uses (minus
    JOINT_CLEARANCE), never below MIN_HIT. The last joint moves nothing and copies the one before. Returns the smallest
    gap found."""
    smallest = 1.0
    for spring, moved in chains:
        joints = list(spring.joints)
        colliders = [sphere for _, spheres in spring_colliders(rig, spring) for sphere in spheres]
        for joint, point in zip(joints, moved):
            gap = min(((point - centre).length - radius for centre, radius in colliders), default=1.0)
            smallest = min(smallest, gap)
            joint.hit_radius = min(joint.hit_radius, max(MIN_HIT, gap - JOINT_CLEARANCE))
        joints[-1].hit_radius = joints[-2].hit_radius
    return smallest


def main():
    """Build the hair colliders and hit radii on the input model and save it, with a JSON report."""
    arguments = sys.argv[sys.argv.index("--") + 1:]
    output = arguments[0]
    rig = next(obj for obj in bpy.data.objects if obj.type == "ARMATURE")
    hair = bpy.data.objects["Hair"]
    report_divided = divide_wide_chains(rig, hair)
    print("DIVIDED added", report_divided, "chains")
    split = split_chains(rig, hair)
    print("SPLIT added", split, "joints")
    moved = spring_moved_indices(hair, rig)
    outer = {name: outer_tree(bpy.data.objects[name], fragments) for name, fragments, *_ in SURFACES}
    trees = {name: tree for name, (tree, _open_edges) in outer.items()}
    report = {"surfaces": {}}
    near, joint_positions = hair_reach(rig, hair, moved, [name for name, *_ in SURFACES])
    directions = ray_directions()
    chains = hair_joints(rig)
    joint_points = [point for _, moved in chains for point in moved]
    joint_hits = [(point, spring.joints[index].hit_radius) for spring, moved in chains
                  for index, point in enumerate(moved)]
    groups = {}
    for name, fragments, z_range, x_limit, y_limit in SURFACES:
        samples = surface_samples(bpy.data.objects[name], fragments, z_range, x_limit, y_limit, near[name])
        spheres, unfit = place_spheres(samples, trees[name], directions)
        spheres, capped = grow_shell(spheres, SHELL.get(name, 0.0), joint_hits)
        shrunk = 0  # clothes spheres keep their size: the bake below settles the hair onto them (shrinking them off
        if name in SHRINK_SURFACES:  # resting joints left holes where the hair lies, and a head turn pushed it through)
            spheres, shrunk = shrink_off_joints(spheres, joint_points)
        groups[name] = spheres
        report["surfaces"][name] = {"samples": len(samples), "unfit": unfit, "spheres": len(spheres),
                                    "shrunk_for_joints": shrunk, "shell_capped": capped,
                                    "radii": sorted(round(radius, 3) for _, radius, _ in spheres)}
        print("SURFACE", name, report["surfaces"][name]["samples"], "samples", len(spheres), "spheres", unfit,
              "unfit", shrunk, "shrunk")
    report["collider_groups"], report["new_collider_checks"] = write_colliders(rig, groups, joint_positions)
    report["bake_largest_move"] = bake_settled_rest(rig, hair)
    print("BAKE largest move %.3f m" % report["bake_largest_move"])
    report["roots_held"] = hold_roots(rig)
    strands = {bone_name: {bone_name} | {bone.name for bone in rig.data.bones[bone_name].children_recursive}
               for bone_name, *_ in TUCK}
    tucked = set().union(*strands.values())
    for bone_name, axis, degrees, _share in TUCK:
        turn(rig, bone_name, axis, degrees)
    pose_as_rest(rig, hair, tucked)
    # the held root keeps its new direction; only the tucked strands settle again (settling every strand again with
    # held roots sank the front locks' tips 2 cm into the cardigan)
    report["tuck_bake_largest_move"] = bake_settled_rest(rig, hair, tucked)
    print("TUCK bake largest move %.3f m" % report["tuck_bake_largest_move"])
    report["narrowed_vertices"] = sum(narrow_ribbon(rig, hair, strands[bone_name], share)
                                      for bone_name, _axis, _degrees, share in TUCK)
    for bone_name, axis, degrees in ARMS_DOWN:  # seat, drop and clamp with her arms down, as the bake settled
        turn(rig, bone_name, axis, degrees)  # (the hair follows only the head, so its rest shape is unchanged)
    posed = {name: outer_tree(bpy.data.objects[name], fragments, posed=True) for name, fragments, *_ in SURFACES}
    report["seat_crossings"] = seat_hair(hair, moved, [(posed[name], gap) for name, gap in SEAT_GAPS.items()],
                                         (posed[UNDER[0]], posed[UNDER[1]], UNDER[2]))
    print("SEAT crossings per round", report["seat_crossings"])
    chains = hair_joints(rig)
    report["split_joints_added"] = split
    report["chains_added"] = report_divided
    report["dropped_groups"] = drop_trapping_groups(rig, chains)
    report["arm_groups_moved_first"] = hands_first(rig)
    report["smallest_rest_gap"] = clamp_hit_radii(rig, chains)
    for pose_bone in rig.pose.bones:
        pose_bone.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    report["colliders"] = len(rig.data.vrm_addon_extension.spring_bone1.colliders)
    report["layout"] = {name: [[round(value, 4) for value in centre] + [round(radius, 4), bone]
                               for centre, radius, bone in spheres] for name, spheres in groups.items()}
    print("COLLIDERS", report["colliders"], "groups", report["collider_groups"], "checks per frame",
          report["new_collider_checks"], "dropped groups", report["dropped_groups"],
          "smallest rest gap %.4f" % report["smallest_rest_gap"])
    bpy.ops.wm.save_as_mainfile(filepath=output)
    if len(arguments) > 1:
        with open(arguments[1], "w") as handle:
            json.dump(report, handle, indent=1)


if __name__ == "__main__":
    main()
