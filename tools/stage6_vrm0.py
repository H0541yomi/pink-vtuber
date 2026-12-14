"""Stage 6 (VRM 0.x data): fill the VRM 0.x side of the avatar from its finished VRM 1.0 side, so the 0.x export
(VSeeFace and older apps) has the same expressions, hair and skirt physics, look-at and metadata; also set the final
metadata for both specs.

Run: Blender -b IN.blend --python-exit-code 1 -P v3/tools/stage6_vrm0.py -- OUT.blend

VRM 0.x differs from 1.0 in three ways that matter here:
- A spring chain has one stiffness, gravity, drag and hit radius, and every bone below its root swings. Our 1.0 chains
  hold their scalp part stiff and let the rest hang, so in 0.x the chain starts at its first hanging bone (the scalp
  part stays fixed to the head) and takes the median settings of the hanging part.
- A collider group belongs to one bone, so each 1.0 group becomes one 0.x group per bone it uses, in the same order
  (hair is checked against hands first and the face last, as in 1.0).
- Expressions are "blend shape clips": the 1.0 presets map to 0.x presets, Surprised and every custom expression
  (the extras and the 52 ARKit shapes for perfect sync) become clips with the same name.
"""
import statistics
import sys
import uuid
import bpy
from mathutils import Matrix

TITLE = "Pink Claw-Clip Girl"
VERSION = "3.0"
CREDITS = "Made with VRoid Studio (pixiv Inc.) and Blender."
PRESETS = {  # VRM 1.0 preset -> VRM 0.x preset and clip name
    "neutral": ("neutral", "Neutral"), "aa": ("a", "A"), "ih": ("i", "I"), "ou": ("u", "U"), "ee": ("e", "E"),
    "oh": ("o", "O"), "blink": ("blink", "Blink"), "blink_left": ("blink_l", "Blink_L"),
    "blink_right": ("blink_r", "Blink_R"), "happy": ("joy", "Joy"), "angry": ("angry", "Angry"),
    "sad": ("sorrow", "Sorrow"), "relaxed": ("fun", "Fun"), "look_up": ("lookup", "LookUp"),
    "look_down": ("lookdown", "LookDown"), "look_left": ("lookleft", "LookLeft"),
    "look_right": ("lookright", "LookRight"), "surprised": ("unknown", "Surprised"),  # 0.x has no surprised preset
}
HELD_SHARE = 0.6  # a leading joint at least this much stiffer than the first hanging one is scalp-held hair


def configure_meta(rig):
    """Name, author and free-for-everyone terms (CC0) in both specs."""
    vrm1_meta = rig.data.vrm_addon_extension.vrm1.meta
    vrm1_meta.vrm_name = TITLE
    vrm1_meta.version = VERSION
    vrm1_meta.authors.clear()
    vrm1_meta.authors.add().value = "Owner"
    vrm1_meta.copyright_information = CREDITS
    vrm1_meta.avatar_permission = "everyone"
    vrm1_meta.commercial_usage = "corporation"
    vrm1_meta.credit_notation = "unnecessary"
    vrm1_meta.allow_redistribution = True
    vrm1_meta.modification = "allowModificationRedistribution"
    vrm1_meta.allow_excessively_violent_usage = False
    vrm1_meta.allow_excessively_sexual_usage = False
    vrm1_meta.allow_political_or_religious_usage = False
    vrm1_meta.allow_antisocial_or_hate_usage = False
    vrm0_meta = rig.data.vrm_addon_extension.vrm0.meta
    vrm0_meta.title = TITLE
    vrm0_meta.version = VERSION
    vrm0_meta.author = "Owner"
    vrm0_meta.reference = CREDITS
    vrm0_meta.allowed_user_name = "Everyone"
    vrm0_meta.violent_ussage_name = "Disallow"
    vrm0_meta.sexual_ussage_name = "Disallow"
    vrm0_meta.commercial_ussage_name = "Allow"
    vrm0_meta.license_name = "CC0"


def copy_binds(source, target):
    """Copy one 1.0 expression's shape-key binds and binary flag onto a 0.x clip."""
    target.is_binary = source.is_binary
    for bind in source.morph_target_binds:
        copy = target.binds.add()
        copy.mesh.mesh_object_name = bind.node.mesh_object_name
        copy.index = bind.index
        copy.weight = bind.weight


def configure_clips(rig):
    """Every 1.0 expression as a 0.x clip: presets mapped by PRESETS, custom ones as 'unknown' clips of the same
    name. Returns the clip count."""
    expressions = rig.data.vrm_addon_extension.vrm1.expressions
    master = rig.data.vrm_addon_extension.vrm0.blend_shape_master
    master.blend_shape_groups.clear()
    for vrm1_name, (preset, clip_name) in PRESETS.items():
        group = master.blend_shape_groups.add()
        group.name, group.preset_name = clip_name, preset
        copy_binds(getattr(expressions.preset, vrm1_name), group)
    for expression in expressions.custom:
        group = master.blend_shape_groups.add()
        group.name, group.preset_name = expression.custom_name, "unknown"
        copy_binds(expression, group)
    return len(master.blend_shape_groups)


def add_sphere(rig, group, bone_name, world_position, radius):
    """One 0.x sphere collider: an empty parented to the bone (bone-parent space starts at the bone's tail)."""
    collider = group.colliders.add()
    empty = bpy.data.objects.new(f"{bone_name}_collider0_{len(group.colliders)}", None)
    bpy.context.scene.collection.objects.link(empty)
    empty.empty_display_type = "SPHERE"
    empty.empty_display_size = radius
    empty.parent, empty.parent_type, empty.parent_bone = rig, "BONE", bone_name
    bone = rig.pose.bones[bone_name]
    tail = rig.matrix_world @ bone.matrix @ Matrix.Translation((0, bone.length, 0))
    empty.matrix_parent_inverse = Matrix.Identity(4)
    empty.location = tail.inverted() @ world_position
    collider.bpy_object = empty


def configure_colliders(rig):
    """Each 1.0 collider group as 0.x groups, one per bone it uses, in order. Returns {1.0 group uuid: [0.x group
    uuids]}."""
    spring_bone = rig.data.vrm_addon_extension.spring_bone1
    secondary = rig.data.vrm_addon_extension.vrm0.secondary_animation
    secondary.collider_groups.clear()
    colliders = {collider.uuid: collider for collider in spring_bone.colliders}
    mapping = {}
    for vrm1_group in spring_bone.collider_groups:
        per_bone = {}
        for reference in vrm1_group.colliders:
            collider = colliders[reference.collider_uuid]
            bone_name = collider.node.bone_name
            if bone_name not in per_bone:
                group = secondary.collider_groups.add()
                group.node.bone_name = bone_name
                group.uuid = uuid.uuid4().hex
                per_bone[bone_name] = group
            add_sphere(rig, per_bone[bone_name], bone_name, collider.bpy_object.matrix_world.translation.copy(),
                       collider.shape.sphere.radius)
        mapping[vrm1_group.uuid] = [group.uuid for group in per_bone.values()]
    return mapping


def hanging_start(joints):
    """Index of the first joint that swings: after any leading scalp-held joints (much stiffer than the joint after
    them). 0 when the whole chain is evenly stiff (bangs, front locks, skirt)."""
    first = joints[0].stiffness
    return next((index for index, joint in enumerate(joints[:-1]) if joint.stiffness < HELD_SHARE * first), 0)


def configure_springs(rig, collider_mapping):
    """Each 1.0 spring as one 0.x bone group rooted at its first swinging bone, with the median settings of the
    swinging part (the last joint is the chain's tip and carries no settings of its own). Returns the group count."""
    spring_bone = rig.data.vrm_addon_extension.spring_bone1
    secondary = rig.data.vrm_addon_extension.vrm0.secondary_animation
    secondary.bone_groups.clear()
    for spring in spring_bone.springs:
        joints = list(spring.joints)
        swinging = joints[hanging_start(joints):]
        settings = swinging[:-1] or swinging
        group = secondary.bone_groups.add()
        group.comment = f"{spring.vrm_name} {joints[0].node.bone_name}"
        group.stiffiness = statistics.median(joint.stiffness for joint in settings)  # (sic) the add-on's name
        group.gravity_power = statistics.median(joint.gravity_power for joint in settings)
        group.gravity_dir = settings[0].gravity_dir
        group.drag_force = statistics.median(joint.drag_force for joint in settings)
        group.hit_radius = statistics.median(joint.hit_radius for joint in swinging)
        group.center.bone_name = spring.center.bone_name
        group.bones.add().bone_name = swinging[0].node.bone_name
        for reference in spring.collider_groups:
            for group_uuid in collider_mapping.get(reference.collider_group_uuid, []):
                group.collider_groups.add().collider_group_uuid = group_uuid
    return len(secondary.bone_groups)


def configure_look_at(rig):
    """0.x bone look-at with the same eye travel as 1.0, from the same point between the eyes."""
    vrm1_look_at = rig.data.vrm_addon_extension.vrm1.look_at
    first_person = rig.data.vrm_addon_extension.vrm0.first_person
    first_person.first_person_bone.bone_name = "J_Bip_C_Head"
    offset = vrm1_look_at.offset_from_head_bone
    first_person.first_person_bone_offset = (offset[0], -offset[1], offset[2])  # the add-on swaps y and z on export
    first_person.look_at_type_name = "Bone"
    for name in ("horizontal_inner", "horizontal_outer", "vertical_down", "vertical_up"):
        source = getattr(vrm1_look_at, f"range_map_{name}")
        curve = getattr(first_person, f"look_at_{name}")
        curve.curve = (0, 0, 0, 1, 1, 1, 1, 0)
        curve.x_range = source.input_max_value
        curve.y_range = source.output_scale


def main():
    """Fill the 0.x data and the metadata, report the counts, save to the path after '--'."""
    output = sys.argv[sys.argv.index("--") + 1]
    rig = bpy.data.objects["Armature"]
    configure_meta(rig)
    clips = configure_clips(rig)
    mapping = configure_colliders(rig)
    groups = configure_springs(rig, mapping)
    configure_look_at(rig)
    secondary = rig.data.vrm_addon_extension.vrm0.secondary_animation
    print(f"VRM0 clips {clips} bone groups {groups} collider groups {len(secondary.collider_groups)} "
          f"colliders {sum(len(group.colliders) for group in secondary.collider_groups)}")
    bpy.ops.wm.save_as_mainfile(filepath=output)


main()
