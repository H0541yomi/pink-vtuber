"""Measure every mesh in a .blend against the common-sense budget and smoothness rules (HANDOFF section 7).

For each mesh it prints triangles, separate pieces (connected vertex groups), materials and roughness.
Roughness of a vertex = |(vertex - average of its neighbours) . normal| / average edge length at that vertex,
measured on the rest shape in world space; the 90th and 99th percentiles are reported.
Run: blender -b FILE.blend --python-exit-code 1 -P v3/tools/measure_mesh.py -- [OUT.json]
"""
import json
import sys
import bmesh
import bpy
import numpy


def roughness_percentiles(obj):
    """Return (p90, p99) roughness of a mesh's rest shape, or (0, 0) for meshes without edges."""
    work = bmesh.new()
    work.from_mesh(obj.data)
    work.transform(obj.matrix_world)
    work.normal_update()
    values = []
    for vertex in work.verts:
        neighbours = [edge.other_vert(vertex).co for edge in vertex.link_edges]
        if len(neighbours) < 3 or vertex.is_boundary:
            continue
        average = sum(neighbours, vertex.co * 0) / len(neighbours)
        edge_length = sum((point - vertex.co).length for point in neighbours) / len(neighbours)
        if edge_length > 0:
            values.append(abs((vertex.co - average).dot(vertex.normal)) / edge_length)
    work.free()
    if not values:
        return 0.0, 0.0
    return float(numpy.percentile(values, 90)), float(numpy.percentile(values, 99))


def piece_count(obj):
    """Count connected groups of vertices (pieces that would each get their own outline)."""
    work = bmesh.new()
    work.from_mesh(obj.data)
    seen, pieces = set(), 0
    for start in work.verts:
        if start.index in seen:
            continue
        pieces += 1
        stack = [start]
        seen.add(start.index)
        while stack:
            vertex = stack.pop()
            for edge in vertex.link_edges:
                other = edge.other_vert(vertex)
                if other.index not in seen:
                    seen.add(other.index)
                    stack.append(other)
    work.free()
    return pieces


report = {}
for obj in sorted((item for item in bpy.data.objects if item.type == "MESH"), key=lambda item: item.name):
    mesh = obj.data
    mesh.calc_loop_triangles()
    p90, p99 = roughness_percentiles(obj)
    report[obj.name] = {"triangles": len(mesh.loop_triangles), "pieces": piece_count(obj),
                        "roughness_p90": round(p90, 4), "roughness_p99": round(p99, 4),
                        "materials": [material.name for material in mesh.materials if material]}
total = sum(entry["triangles"] for entry in report.values())
for name, entry in report.items():
    print("MESH %-28s tris=%6d pieces=%4d rough_p90=%.4f rough_p99=%.4f mats=%d"
          % (name, entry["triangles"], entry["pieces"], entry["roughness_p90"], entry["roughness_p99"],
             len(entry["materials"])))
print("TOTAL tris=%d" % total)
arguments = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if arguments:
    with open(arguments[0], "w") as handle:
        json.dump({"meshes": report, "total_triangles": total}, handle, indent=1)
