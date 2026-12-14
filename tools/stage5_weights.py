"""Step 5 garment weights: skinning fixes found while testing poses, applied to the finished Step 4 model.

Run: Blender -b IN.blend --python-exit-code 1 -P v3/tools/stage5_weights.py -- OUT.blend

1. The puffer follows the chest, not the neck. Step 4 gave its collar and hood weights from the body along the line
   toward the spine, which near the collar is the neck, so a 45 degree head turn twisted the jacket down to chest height
   and dragged the hood through the hair. The puffer stands 3 cm off the neck, so its neck weight moves to the upper
   chest. The cardigan keeps its neck weights: it sits 5 mm off the skin, which would poke through a collar that stays.
"""
import sys

import bpy

MOVES = [("Puffer", "J_Bip_C_Neck", "J_Bip_C_UpperChest")]  # (mesh, bone whose weight moves, bone that takes it)


def move_weight(obj, source, target):
    """Move every vertex's weight in the source bone's group onto the target bone's group (sums stay the same).
    Returns how many vertices changed."""
    source_group = obj.vertex_groups.get(source)
    if source_group is None:
        return 0
    target_group = obj.vertex_groups.get(target) or obj.vertex_groups.new(name=target)
    moved = 0
    for vertex in obj.data.vertices:
        weight = next((element.weight for element in vertex.groups if element.group == source_group.index), 0.0)
        if weight <= 0.0:
            continue
        current = next((element.weight for element in vertex.groups if element.group == target_group.index), 0.0)
        target_group.add([vertex.index], current + weight, "REPLACE")
        source_group.remove([vertex.index])
        moved += 1
    return moved


def main():
    """Apply the weight moves and save."""
    output = sys.argv[sys.argv.index("--") + 1]
    for mesh, source, target in MOVES:
        print("WEIGHTS", mesh, source, "->", target, move_weight(bpy.data.objects[mesh], source, target), "vertices")
    bpy.ops.wm.save_as_mainfile(filepath=output)


main()
