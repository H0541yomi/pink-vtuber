"""Stage 5 (export): write the rigged avatar as VRM 1.0 and VRM 0.x, then re-import each file into an empty scene
and check what survived (humanoid, expressions, springs, textures).

Run: blender -b -P v3/tools/export.py         -> v3/out/<name>.vrm (1.0) and v3/out/<name>_vrm0.vrm (0.x, VSeeFace)
     [-- --source=IN.blend --output=OUT.vrm --thumbnail=PORTRAIT.png]
     Also writes OUT.blend with packed textures and OUT_vrm0.vrm.
"""
import importlib
import os
import sys
import bpy

PROJECT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..") + "/"  # v3/
SOURCE = PROJECT + "work/s5_expr4.blend"
OUTPUTS = {"1.0": PROJECT + "out/pink_vtuber.vrm", "0.0": PROJECT + "out/pink_vtuber_vrm0.vrm"}
THUMBNAIL = PROJECT + "out/renders/thumbnail.png"  # square face portrait made by the final renders (Step 6)
REQUIRED_BONES = ("hips", "spine", "chest", "neck", "head", "leftUpperArm", "leftLowerArm", "leftHand",
                  "rightUpperArm", "rightLowerArm", "rightHand", "leftUpperLeg", "leftLowerLeg", "leftFoot",
                  "rightUpperLeg", "rightLowerLeg", "rightFoot", "leftEye", "rightEye")


def patch_gltf_settings():
    """Blender 5.3's glTF exporter reads 'gltf_add_compressed_images', which the VRM add-on does not set, and its
    gather_material returns three values instead of two; adapt both so material export works."""
    support = importlib.import_module("bl_ext.blender_org.vrm.external.io_scene_gltf2_support")
    original = support.create_export_settings

    def create_export_settings():
        """Original settings plus the keys newer glTF exporters expect."""
        settings = original()
        settings.setdefault("gltf_add_compressed_images", False)
        return settings

    original_gather = support.gather_gltf2_io_material

    def gather_gltf2_io_material(material, export_settings):
        """Keep the glTF material from Blender 5.3's (temporary material, glTF material, info) result."""
        from io_scene_gltf2.blender.exp.material.materials import gather_material
        result = gather_material(material, export_settings)
        return result[1] if len(result) == 3 else result[0]

    for module in list(sys.modules.values()):
        if getattr(module, "create_export_settings", None) is original:
            module.create_export_settings = create_export_settings
        for attribute, value in (list(vars(module).items()) if hasattr(module, "__dict__") else []):
            if value is original_gather:
                setattr(module, attribute, gather_gltf2_io_material)


def reimport_report(path, spec):
    """Load the exported file into an empty scene and print what came back; returns a list of problems."""
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.import_scene.vrm(filepath=path)
    rig = next(obj for obj in bpy.data.objects if obj.type == "ARMATURE")
    meshes = [obj for obj in bpy.data.objects if obj.type == "MESH"]
    extension = rig.data.vrm_addon_extension
    problems = []
    if spec == "1.0":
        human_bones = extension.vrm1.humanoid.human_bones
        mapped = {name for name in dir(human_bones) if not name.startswith("_")
                  and getattr(getattr(human_bones, name), "node", None) and getattr(human_bones, name).node.bone_name}
        required = {"".join("_" + character.lower() if character.isupper() else character for character in name) for name in REQUIRED_BONES}
        missing = sorted(required - mapped)
        presets = extension.vrm1.expressions.preset
        empty = [name for name in ("aa", "ih", "ou", "ee", "oh", "blink", "happy") if not getattr(presets, name).morph_target_binds]
        springs = len(extension.spring_bone1.springs)
        colliders = len(extension.spring_bone1.colliders)
        custom = len(extension.vrm1.expressions.custom)
        print(f"REIMPORT 1.0 meshes {[(mesh.name, len(mesh.data.vertices)) for mesh in meshes]} springs {springs} colliders {colliders} custom expressions {custom}")
    else:
        vrm0 = extension.vrm0
        mapped = {bone.bone for bone in vrm0.humanoid.human_bones if bone.node.bone_name}
        missing = [name for name in REQUIRED_BONES if name not in mapped]
        groups = {group.preset_name: len(group.binds) for group in vrm0.blend_shape_master.blend_shape_groups}
        empty = [preset for preset in ("a", "i", "u", "e", "o", "blink", "joy") if not groups.get(preset)]
        springs = len(vrm0.secondary_animation.bone_groups)
        print(f"REIMPORT 0.x meshes {[(mesh.name, len(mesh.data.vertices)) for mesh in meshes]} spring groups {springs} "
              f"collider groups {len(vrm0.secondary_animation.collider_groups)} clips {len(vrm0.blend_shape_master.blend_shape_groups)}")
    if missing:
        problems.append(f"missing bones {missing}")
    if empty:
        problems.append(f"empty expressions {empty}")
    if not springs:
        problems.append("no springs")
    not_toon = sorted({slot.material.name for mesh in meshes for slot in mesh.material_slots if slot.material
                       and not slot.material.vrm_addon_extension.mtoon1.enabled})
    if not_toon:  # e.g. parts appended with renamed MToon node groups export as plain PBR
        problems.append(f"materials not MToon {not_toon}")
    untextured = sorted({slot.material.name for mesh in meshes for slot in mesh.material_slots if slot.material
                         and not any(node.type == "TEX_IMAGE" and node.image for node in slot.material.node_tree.nodes)})
    print(f"REIMPORT {spec} materials without textures (flat colour, fine if intended): {untextured}")
    return problems


def prepare(rig):
    """Every expression off (glTF stores the current shape-key values as the model's defaults) and the face portrait
    as the avatar's picture in VRM apps, for both specs (skipped until the portrait exists)."""
    for obj in bpy.data.objects:
        if obj.type == "MESH" and obj.data.shape_keys:
            for key_block in obj.data.shape_keys.key_blocks:
                key_block.value = 0.0
    if os.path.exists(THUMBNAIL):
        image = bpy.data.images.load(THUMBNAIL, check_existing=True)
        image.pack()
        rig.data.vrm_addon_extension.vrm1.meta.thumbnail_image = image
        rig.data.vrm_addon_extension.vrm0.meta.texture = image


def main():
    """Export both specs, re-import each, print PASS/FAIL (paths overridable with --source= / --output= / --thumbnail=)."""
    global SOURCE, OUTPUTS, THUMBNAIL
    arguments = dict(argument[2:].split("=", 1) for argument in sys.argv[sys.argv.index("--") + 1:]
                     if argument.startswith("--") and "=" in argument) if "--" in sys.argv else {}
    SOURCE = os.path.abspath(arguments.get("source", SOURCE))
    THUMBNAIL = os.path.abspath(arguments.get("thumbnail", THUMBNAIL))
    if "output" in arguments:
        output = os.path.abspath(arguments["output"])
        OUTPUTS = {"1.0": output, "0.0": output.removesuffix(".vrm") + "_vrm0.vrm"}
    for path in OUTPUTS.values():
        os.makedirs(os.path.dirname(path), exist_ok=True)
    patch_gltf_settings()
    problems = {}
    for spec, path in OUTPUTS.items():
        bpy.ops.wm.open_mainfile(filepath=SOURCE)
        rig = bpy.data.objects["Armature"]
        rig.data.vrm_addon_extension.spec_version = spec
        prepare(rig)
        if spec == "1.0":
            blend_path = OUTPUTS["1.0"].removesuffix(".vrm") + ".blend"
            bpy.ops.file.pack_all()
            bpy.ops.wm.save_as_mainfile(filepath=blend_path)
            print("SOURCE", blend_path)
        bpy.ops.object.select_all(action="DESELECT")
        result = bpy.ops.export_scene.vrm(filepath=path)
        print("EXPORT", spec, result, path, os.path.getsize(path) if os.path.exists(path) else "missing")
        problems[spec] = reimport_report(path, spec)
    for spec, found in problems.items():
        print("CHECK", spec, "PASS" if not found else "FAIL " + "; ".join(found))
    if any(problems.values()):
        raise RuntimeError("Export round-trip validation failed; see CHECK messages above")


main()
