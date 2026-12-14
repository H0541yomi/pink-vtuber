"""Turn a VRM file into a .blend, so the benchmark models and VRoid exports go through the same render tools.

Run: blender -b --python-exit-code 1 -P v3/tools/import_vrm.py -- INPUT.vrm OUTPUT.blend
"""
import sys
import bpy

arguments = sys.argv[sys.argv.index("--") + 1:]
input_path, output_path = arguments[0], arguments[1]
for obj in list(bpy.data.objects):  # empty the startup scene (factory settings would unload the VRM add-on)
    bpy.data.objects.remove(obj)
bpy.ops.import_scene.vrm(filepath=input_path)
bpy.ops.wm.save_as_mainfile(filepath=output_path)
print("IMPORTED", input_path, "->", output_path)
