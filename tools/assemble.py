"""Put the Blender-built garments onto a fresh VRoid import, so each new VRoid export (hair, face) can be checked
and finished with the current outfit without rebuilding the garments.

Appends the named objects from GARMENTS.blend into MODEL.blend, parents them to MODEL's armature and points their
Armature modifiers at it (the VRoid body bones keep their names between exports). Run:
    Blender -b --python-exit-code 1 -P v3/tools/assemble.py -- MODEL.blend GARMENTS.blend OUT.blend [OBJECT ...]
OBJECT defaults to Cardigan Puffer.
"""
import sys

import bpy


def main():
    """Append, re-rig and save."""
    arguments = sys.argv[sys.argv.index("--") + 1:]
    model, garments, target = arguments[:3]
    names = arguments[3:] or ["Cardigan", "Puffer"]
    bpy.ops.wm.open_mainfile(filepath=model)
    armature = next(obj for obj in bpy.data.objects if obj.type == "ARMATURE")
    with bpy.data.libraries.load(garments, link=False) as (source, loaded):
        missing = [name for name in names if name not in source.objects]
        if missing:
            raise SystemExit(f"not in {garments}: {missing}")
        loaded.objects = names
    for obj in loaded.objects:
        bpy.context.scene.collection.objects.link(obj)
        world = obj.matrix_world.copy()
        obj.parent = armature
        obj.matrix_world = world
        for modifier in obj.modifiers:
            if modifier.type == "ARMATURE":
                modifier.object = armature
        bones = {bone.name for bone in armature.data.bones}
        unknown = [group.name for group in obj.vertex_groups if group.name not in bones]
        if unknown:
            raise SystemExit(f"{obj.name}: vertex groups without bones: {unknown[:5]}")
        print(f"ASSEMBLED {obj.name}")
    scene_objects = set(bpy.context.scene.objects)
    for stray in [obj for obj in bpy.data.objects if obj not in scene_objects and "." in obj.name]:
        original = bpy.data.objects.get(stray.name.rsplit(".", 1)[0])
        if original in scene_objects:  # a copy dragged in by the garments' data links: point users at the real one
            stray.user_remap(original)
            bpy.data.objects.remove(stray)
            print(f"REMAPPED a copy of {original.name}")
    bpy.ops.wm.save_as_mainfile(filepath=target)
    print(f"WROTE {target}")


main()
