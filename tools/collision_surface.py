"""Export the outer surfaces hair must stay outside (body, cardigan, puffer) as oriented points for
hair_strands.py --collide, so lengthened VRoid strands can be draped over garments built in Blender.

Points are face centres and vertices of the rest-pose meshes in world space, each with its face's (or vertex's)
outward normal; faces whose material name contains "Lining" are skipped (the inside of the puffer), and the Body
only counts below BODY_TOP so the neck, ears and head never push the fringe. Run:
    Blender -b MODEL.blend -P v3/tools/collision_surface.py -- OUT.npz [OBJECT ...]
OBJECT defaults to Body Cardigan Puffer (any that exist). With --head it writes the other part instead: the head
(Body and Face above HEAD_BOTTOM, with VRoid's scalp piece) that v3/tools/hair_flow.py measures hair against.
"""
import sys

import bpy
import numpy as np

BODY_TOP = 1.40  # metres; body surface above this (neck, head) is left out
HEAD_BOTTOM = 1.35  # metres; with --head, only surface above this counts (the chin is at about 1.38)


def surface_points(obj, depsgraph, head=False):
    """Points and outward normals of one evaluated mesh, lining faces left out; the Body is cut at BODY_TOP (with
    head, Body and Face keep only what is above HEAD_BOTTOM)."""
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    matrix = evaluated.matrix_world
    rotation = matrix.to_3x3().inverted().transposed()
    lining = {index for index, slot in enumerate(obj.material_slots) if slot.material and "Lining" in slot.material.name}
    points, normals, used = [], [], set()
    for polygon in mesh.polygons:
        if polygon.material_index in lining:
            continue
        points.append(matrix @ polygon.center)
        normals.append((rotation @ polygon.normal).normalized())
        used.update(polygon.vertices)
    for index in used:
        vertex = mesh.vertices[index]
        points.append(matrix @ vertex.co)
        normals.append((rotation @ vertex.normal).normalized())
    evaluated.to_mesh_clear()
    points, normals = np.array(points), np.array(normals)
    if head:
        keep = points[:, 2] > HEAD_BOTTOM
        points, normals = points[keep], normals[keep]
    elif obj.name == "Body":
        keep = points[:, 2] < BODY_TOP
        points, normals = points[keep], normals[keep]
    return points, normals


def main():
    """Write the npz of every requested object that exists."""
    arguments = sys.argv[sys.argv.index("--") + 1:]
    head = "--head" in arguments
    arguments = [argument for argument in arguments if argument != "--head"]
    target, names = arguments[0], arguments[1:] or (["Body", "Face"] if head else ["Body", "Cardigan", "Puffer"])
    depsgraph = bpy.context.evaluated_depsgraph_get()
    all_points, all_normals = [], []
    for name in names:
        obj = bpy.data.objects.get(name)
        if obj is None:
            continue
        points, normals = surface_points(obj, depsgraph, head)
        all_points.append(points)
        all_normals.append(normals)
        print(f"SURFACE {name}: {len(points)} points")
    np.savez(target, points=np.concatenate(all_points), normals=np.concatenate(all_normals))
    print(f"WROTE {target}")


main()
