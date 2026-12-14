"""Preview new face textures on an imported VRoid export before they go into VRoid Studio: swap the base colour image
of the Face materials whose names contain each word, and save a copy of the scene.

Run: Blender -b MODEL.blend --python-exit-code 1 -P v3/tools/apply_textures.py -- OUT.blend WORD=PNG ...
(WORD is a material name part such as EyeIris, EyeHighlight, FaceEyeline, FaceBrow.)
"""
import os
import sys

import bpy


def base_colour_image(material):
    """The image of the VRM MToon base colour texture of a material, or None."""
    texture = material.vrm_addon_extension.mtoon1.pbr_metallic_roughness.base_color_texture
    return texture.index.source


def main():
    """Swap the images and save the copy."""
    arguments = sys.argv[sys.argv.index("--") + 1:]
    out_path, pairs = arguments[0], [argument.split("=", 1) for argument in arguments[1:]]
    face = bpy.data.objects["Face"]
    for word, png in pairs:
        materials = [material for material in face.data.materials if material and word in material.name]
        if not materials:
            raise SystemExit(f"no Face material contains {word}")
        image = bpy.data.images.load(os.path.abspath(png))
        image.pack()
        for material in materials:
            texture = material.vrm_addon_extension.mtoon1.pbr_metallic_roughness.base_color_texture
            texture.index.source = image
            print("TEXTURE", material.name, "<-", png)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(out_path))


main()
