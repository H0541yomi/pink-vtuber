"""Step 5.2 expressions: the 52 ARKit perfect-sync shapes, the v1 extras (Blush, Pout, Smug, Panic, Fangs) and the
manga marks of refs/final/E2_expressions.png (>< eyes, tears, sweat drop, cat mouth, wavy mouth) on the VRoid face,
registered as VRM 1.0 custom expressions next to VRoid's presets.

Run: Blender -b IN.blend --python-exit-code 1 -P v3/tools/stage5_expressions.py -- OUT.blend

Ported from v1 (parts/face.py add_blush / add_marks, parts/rig.py add_arkit_shapes / configure_expressions); v1's face
was VRoid's too, so the same Fcl_* keys and mouth atlas apply. The changes: VRoid's material names (matched by their
short name, "N00_000_00_" and " (Instance)" removed), regions placed from this face's irises and mouth, the sweat drop
placed from the mouth depth, materials copied from the face skin, and only VRM 1.0 data (VRM 0.x is Step 6).

0. Blink: VRoid's blink keys bring the upper lid all the way down to the lower one; meet_in_middle raises the closed
   line so the lower lid rises 40 % of the eye height and the upper lid travels 60 %, as on tracked VTuber faces.
1. Blush: the cheek skin under each eye, copied as an overlay with a stronger pink and four hatch strokes, hidden
   1.2 mm under the skin in every shape key and lifted 1.2 mm above it by the "Blush" key.
2. Marks: geometry hidden shrunk inside the head until its Mark_* key moves it into place, each on the head bone.
3. ARKit: each of the 52 keys is VRoid keys (split left and right where ARKit has sides) plus small procedural moves
   for what VRoid lacks (iris look, jaw and lip shifts, cheek puff, tongue out).
4. Expressions: every ARKit key and every extra as a custom expression; marks and the blush are binary (a half-size
   mark floats; the blush overlay crosses the skin at half weight).
"""
import os
import sys

import bmesh
import bpy
import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.interpolate import poly_3d_calc

TEXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "work", "textures")
BLUSH_COLOR = (0.95, 0.42, 0.52)  # sRGB of the "Blush" layer, with hatch strokes
BLUSH_HIDDEN = -0.0012  # m; the overlay sits this far under the skin in every key except "Blush"
BLUSH_SHOWN = 0.0012  # m; and this far above the skin in the "Blush" key
MARK_COLORS = {  # sRGB swatches of the manga-mark texture
    "ink": (0.12, 0.06, 0.09), "mouth": (0.50, 0.22, 0.26), "tear": (0.64, 0.86, 0.98),
    "tear_edge": (0.36, 0.64, 0.84), "shine": (1.00, 1.00, 1.00),
}
MARK_HIDE_DEPTH = 0.012  # m; a hidden mark shrinks to 2 % this far behind its spot, inside the head

# ARKit name -> [(VRoid key, weight, side)]; side None both, "L" her left (+X), "R" her right, or a region name.
ARKIT_FROM_KEYS = {
    "eyeBlinkLeft": [("Fcl_EYE_Close_L", 1.0, None)], "eyeBlinkRight": [("Fcl_EYE_Close_R", 1.0, None)],
    "eyeSquintLeft": [("Fcl_EYE_Joy_L", 0.35, None)], "eyeSquintRight": [("Fcl_EYE_Joy_R", 0.35, None)],
    "eyeWideLeft": [("Fcl_EYE_Surprised", 1.0, "L")], "eyeWideRight": [("Fcl_EYE_Surprised", 1.0, "R")],
    "browDownLeft": [("Fcl_BRW_Angry", 1.0, "L")], "browDownRight": [("Fcl_BRW_Angry", 1.0, "R")],
    "browInnerUp": [("Fcl_BRW_Sorrow", 1.0, None)],
    "browOuterUpLeft": [("Fcl_BRW_Surprised", 1.0, "L")], "browOuterUpRight": [("Fcl_BRW_Surprised", 1.0, "R")],
    "jawOpen": [("Fcl_MTH_A", 1.0, None)],
    "mouthClose": [("Fcl_MTH_A", -1.0, "mouth")],  # undo the lip part of jawOpen only: lips meet, jaw stays down
    "mouthFunnel": [("Fcl_MTH_O", 0.8, None)], "mouthPucker": [("Fcl_MTH_U", 1.0, None)],
    "mouthSmileLeft": [("Fcl_MTH_Fun", 1.0, "L")], "mouthSmileRight": [("Fcl_MTH_Fun", 1.0, "R")],
    "mouthDimpleLeft": [("Fcl_MTH_Fun", 0.25, "L")], "mouthDimpleRight": [("Fcl_MTH_Fun", 0.25, "R")],
    "mouthStretchLeft": [("Fcl_MTH_I", 0.6, "L")], "mouthStretchRight": [("Fcl_MTH_I", 0.6, "R")],
    "mouthPressLeft": [("Fcl_MTH_Small", 0.3, "L")], "mouthPressRight": [("Fcl_MTH_Small", 0.3, "R")],
    "mouthLowerDownLeft": [("Fcl_MTH_E", 0.5, "L")], "mouthLowerDownRight": [("Fcl_MTH_E", 0.5, "R")],
    "tongueOut": [("Fcl_MTH_A", 0.45, None)],
}
# ARKit name -> procedural move (region, displacement in m [x, y, z]), or a list of them.
ARKIT_PROCEDURAL = {
    "eyeLookUpLeft": ("iris_L", (0, 0, 0.0035)), "eyeLookUpRight": ("iris_R", (0, 0, 0.0035)),
    "eyeLookDownLeft": ("iris_L", (0, 0, -0.0040)), "eyeLookDownRight": ("iris_R", (0, 0, -0.0040)),
    "eyeLookInLeft": ("iris_L", (-0.0045, 0, 0)), "eyeLookInRight": ("iris_R", (0.0045, 0, 0)),
    "eyeLookOutLeft": ("iris_L", (0.0050, 0, 0)), "eyeLookOutRight": ("iris_R", (-0.0050, 0, 0)),
    "jawForward": ("jaw", (0, -0.0025, 0)),
    "jawLeft": ("jaw", (0.0035, 0, 0)), "jawRight": ("jaw", (-0.0035, 0, 0)),
    "jawOpen": ("jaw_open", (0, 0.0020, -0.0060)),
    "mouthClose": ("mouth_close_jaw", (0, -0.0020, 0.0060)),
    "mouthFrownLeft": ("mouth_corner_L", (0, 0, -0.0030)),  # VRoid's sorrow mouth opens the lips; a frown does not
    "mouthFrownRight": ("mouth_corner_R", (0, 0, -0.0030)),
    # the mouth slides a quarter of its width, the far corner follows 3 mm closer and the near corner rises (VTuber
    # side-mouths measured 18-30 % of the mouth width, the near corner up 12 %; at 4 mm it barely read)
    "mouthLeft": [("mouth", (0.0060, 0, 0)), ("mouth_corner_R", (0.0030, 0, 0)), ("mouth_corner_L", (0, 0, 0.0025))],
    "mouthRight": [("mouth", (-0.0060, 0, 0)), ("mouth_corner_L", (-0.0030, 0, 0)), ("mouth_corner_R", (0, 0, 0.0025))],
    "mouthRollLower": ("lower_lip", (0, 0.0030, 0.0003)),
    "mouthRollUpper": ("upper_lip", (0, 0.0030, -0.0003)),
    "mouthShrugLower": ("lower_lip", (0, -0.0006, 0.0030)),
    "mouthShrugUpper": ("upper_lip_center", (0, -0.0004, 0.0025)),
    "mouthUpperUpLeft": ("upper_lip_L", (0, -0.0004, 0.0035)),
    "mouthUpperUpRight": ("upper_lip_R", (0, -0.0004, 0.0035)),
    "cheekPuff": ("cheeks", (0.0050, -0.0030, 0)),
    "cheekSquintLeft": ("cheek_raise_L", (0, -0.0006, 0.0025)),
    "cheekSquintRight": ("cheek_raise_R", (0, -0.0006, 0.0025)),
    "noseSneerLeft": ("nose_L", (0, 0, 0.0015)), "noseSneerRight": ("nose_R", (0, 0, 0.0015)),
    "tongueOut": ("tongue", (0, -0.0150, -0.0045)),
}
ARKIT_NAMES = sorted(set(ARKIT_FROM_KEYS) | set(ARKIT_PROCEDURAL))
EXTRA_EXPRESSIONS = {  # custom expressions beyond the presets and ARKit: shape key -> weight
    "Pout": {"Fcl_MTH_U": 0.7, "Fcl_BRW_Angry": 0.35, "Fcl_EYE_Angry": 0.3, "cheekPuff": 1.0},
    "Smug": {"Mark_MouthCat": 1.0, "Fcl_EYE_Close": 0.4, "Fcl_EYE_Fun": 0.3, "Fcl_BRW_Fun": 0.5},  # half-lidded
    "Panic": {"Fcl_EYE_Surprised": 1.0, "Fcl_BRW_Sorrow": 1.0, "Fcl_MTH_Small": 0.6, "Fcl_EYE_Spread": 0.5},
    "Fangs": {"Fcl_HA_Fung1": 1.0, "Fcl_MTH_Fun": 0.5, "Fcl_MTH_A": 0.3},  # open a little or the fangs stay hidden
    "Blush": {"Blush": 1.0},
    "EyesX": {"Fcl_EYE_Close": 1.0, "Mark_EyeX": 1.0},
    "Tears": {"Mark_Tears": 1.0},
    "Sweat": {"Mark_Sweat": 1.0},
    "CatMouth": {"Mark_MouthCat": 1.0},
    "WavyMouth": {"Mark_MouthWavy": 1.0},
    "Flustered": {"Fcl_EYE_Close": 1.0, "Mark_EyeX": 1.0, "Mark_MouthWavy": 1.0, "Blush": 1.0, "Fcl_BRW_Sorrow": 0.5},
    "Crying": {"Fcl_EYE_Sorrow": 0.7, "Fcl_BRW_Sorrow": 1.0, "Mark_Tears": 1.0, "Mark_MouthWavy": 1.0, "Blush": 1.0},
    "Embarrassed": {"Blush": 1.0, "Mark_Sweat": 1.0, "Fcl_BRW_Sorrow": 0.8, "Fcl_EYE_Surprised": 0.3,
                    "Fcl_MTH_Small": 0.5},
}
BLINK_MEET = 0.4  # VRoid's closed lids meet on the lower lid; ours meet this share of the eye height above it (the
# upper lid travels 60 %, the lower lid rises 40 %: measured on VTuber blinks, see v3/RETROSPECTIVE.md)
BLINK_BROW = 0.12  # and the brow on that side dips this share of the eye height with it (drawn blinks pull the brows
# down about a quarter of the eye height; less here, where the bangs cover most of the brow)
BLINK_KEYS = ("Fcl_EYE_Close", "Fcl_EYE_Close_L", "Fcl_EYE_Close_R")
NEW_KEYS = ["Blush", "Mark_EyeX", "Mark_Tears", "Mark_Sweat", "Mark_MouthCat", "Mark_MouthWavy"] + ARKIT_NAMES


def short_name(material):
    """A VRoid material's name without its "N00_000_00_" prefix and " (Instance)" suffix (EyeIris_00_EYE ...)."""
    return material.name.replace("N00_000_00_", "").replace(" (Instance)", "")


def smoothstep(edge0, edge1, values):
    """Hermite 0 to 1 ramp between two edges (either order), elementwise."""
    ramp = numpy.clip((values - edge0) / (edge1 - edge0), 0.0, 1.0)
    return ramp * ramp * (3.0 - 2.0 * ramp)


def vertex_materials(mesh):
    """Short material name per vertex (face materials never share vertices on this mesh)."""
    names = [short_name(material) for material in mesh.materials]
    result = [""] * len(mesh.vertices)
    for polygon in mesh.polygons:
        for vertex in polygon.vertices:
            result[vertex] = names[polygon.material_index]
    return numpy.array(result)


def vertex_uvs(mesh):
    """One UV per vertex (the last loop's; fine for picking UV islands)."""
    uvs = numpy.empty(len(mesh.loops) * 2)
    mesh.uv_layers.active.data.foreach_get("uv", uvs)
    loop_vertices = numpy.empty(len(mesh.loops), dtype=numpy.int64)
    mesh.loops.foreach_get("vertex_index", loop_vertices)
    result = numpy.zeros((len(mesh.vertices), 2))
    result[loop_vertices] = uvs.reshape(-1, 2)
    return result


def key_coordinates(key_block):
    """Shape-key positions as an (N, 3) array."""
    values = numpy.empty(len(key_block.data) * 3)
    key_block.data.foreach_get("co", values)
    return values.reshape(-1, 3)


def state_world(face, key_names):
    """World positions of the face with the named shape keys at full weight on top of the basis."""
    keys = face.data.shape_keys.key_blocks
    basis = key_coordinates(keys[0])
    world = basis.copy()
    for name in key_names:
        world += key_coordinates(keys[name]) - basis
    return world + numpy.array(face.matrix_world.translation)


def mesh_islands(mesh, vertex_mask):
    """Connected components (arrays of vertex indices) among the masked vertices."""
    edges = numpy.empty(len(mesh.edges) * 2, dtype=numpy.int64)
    mesh.edges.foreach_get("vertices", edges)
    label = {int(vertex): int(vertex) for vertex in numpy.nonzero(vertex_mask)[0]}

    def find(vertex):
        """Union-find root of a vertex."""
        while label[vertex] != vertex:
            label[vertex] = label[label[vertex]]
            vertex = label[vertex]
        return vertex

    for first, second in edges.reshape(-1, 2):
        if first in label and second in label:
            label[find(int(first))] = find(int(second))
    islands = {}
    for vertex in label:
        islands.setdefault(find(vertex), []).append(vertex)
    return [numpy.array(island) for island in islands.values()]


def upper_lash_lines(mesh, world, materials):
    """Vertex indices of each eye's upper lash line ((her left, her right)): the lower of the eyeline islands on that
    side (the crease stroke sits above)."""
    lines = []
    for sign in (1.0, -1.0):
        islands = [island for island in mesh_islands(mesh, numpy.char.startswith(materials, "FaceEyeline"))
                   if world[island[0], 0] * sign > 0]
        lines.append(min(islands, key=lambda island: world[island, 2].mean()))
    return lines


def eye_centres(world, materials):
    """(x, z) of each iris centre, (her left, her right)."""
    iris = numpy.char.startswith(materials, "EyeIris")
    return [tuple(world[iris & (world[:, 0] * sign > 0)][:, [0, 2]].mean(axis=0)) for sign in (1.0, -1.0)]


def polygon_tree(mesh, world, prefixes):
    """BVH of the polygons whose short material name starts with one of prefixes, posed at world; with them."""
    slots = {index for index, material in enumerate(mesh.materials) if short_name(material).startswith(prefixes)}
    polygons = [polygon for polygon in mesh.polygons if polygon.material_index in slots]
    tree = BVHTree.FromPolygons([Vector(point) for point in world], [tuple(polygon.vertices) for polygon in polygons])
    return tree, polygons


def front_hit(tree, x, z):
    """y of the first surface a ray from the front (-y) meets at (x, z); None if it misses or only finds a surface
    facing away (the inside of the head, through a gap such as the closed-lid seam)."""
    location, normal, _, _ = tree.ray_cast(Vector((x, -0.5, z)), Vector((0.0, 1.0, 0.0)))
    return None if location is None or normal.y > 0.2 else location.y


def drape(points, trees, lift, surface=None):
    """Lay 2D (x, z) points on the first tree with a surface under them (or on the patch surface where that is in
    front), lifted (m) toward the camera."""
    placed = []
    for x, z in points:
        y = next((hit for hit in (front_hit(tree, x, z) for tree in trees) if hit is not None), -0.08)
        if surface is not None:
            y = min(y, surface(x, z))
        placed.append((x, y - lift, z))
    return placed


def rounded_grid(centre, radii, columns, rows):
    """Grid points {(column, row): (x, z)} filling a rounded rectangle in the face's x-z plane."""
    grid = {}
    for column in range(columns + 1):
        for row in range(rows + 1):
            across, up = 2.0 * column / columns - 1.0, 2.0 * row / rows - 1.0
            if across ** 4 + up ** 4 <= 1.0:
                grid[column, row] = (centre[0] + across * radii[0], centre[1] + up * radii[1])
    return grid


def skin_patch(mesh, world, grid2d, cover, uv_shift=0.0, lift=0.0003, uv_point=None):
    """A skin-textured grid that hides a feature (the closed lash line, the mouth line) under a mark: the grid points
    dropped onto the cover materials from the front (gaps filled from their neighbours) and fitted with a smooth
    depth surface just in front of all of them, so its normals face the camera like the skin around it, with the
    skin's texture coordinates from uv_shift (m) above each point (or all from the skin point uv_point). Returns world
    positions, quads, UVs and the patch depth as a function of (x, z), for draping marks on top of it."""
    cover_tree, _ = polygon_tree(mesh, world, cover)
    skin_tree, skin_polygons = polygon_tree(mesh, world, ("Face_00_SKIN",))
    uv_data = mesh.uv_layers.active.data
    grid = {cell: [x, front_hit(cover_tree, x, z), z] for cell, (x, z) in grid2d.items()}
    for _ in range(40):
        for (column, row), point in grid.items():
            if point[1] is None:
                around = [grid[cell][1] for cell in ((column - 1, row), (column + 1, row), (column, row - 1),
                                                     (column, row + 1)) if cell in grid and grid[cell][1] is not None]
                point[1] = sum(around) / len(around) if around else None
    samples = numpy.array([point for point in grid.values() if point[1] is not None])
    terms = numpy.stack([numpy.ones(len(samples)), samples[:, 0], samples[:, 2], samples[:, 0] ** 2], axis=1)
    coefficients = numpy.linalg.lstsq(terms, samples[:, 1], rcond=None)[0]
    ahead = max(0.0, float((terms @ coefficients - samples[:, 1]).max()))

    def depth(x, z):
        """Patch depth (world y) at (x, z), extended smoothly beyond its edges."""
        return float(numpy.dot([1.0, x, z, x * x], coefficients)) - ahead - lift

    cells = list(grid)
    index_of = {cell: index for index, cell in enumerate(cells)}
    positions, uvs = [], []
    for cell in cells:
        x, _, z = grid[cell]
        y = depth(x, z)
        positions.append((x, y, z))
        sample_x, sample_z = uv_point if uv_point is not None else (x, z + uv_shift)
        sample_y = front_hit(skin_tree, sample_x, sample_z)
        location, _, polygon_index, _ = skin_tree.find_nearest(Vector((sample_x, y if sample_y is None else sample_y,
                                                                         sample_z)))
        polygon = skin_polygons[polygon_index]
        weights = poly_3d_calc([Vector(world[vertex]) for vertex in polygon.vertices], location)
        uvs.append(tuple(sum((uv_data[loop].uv * weight for loop, weight in zip(polygon.loop_indices, weights)),
                             Vector((0.0, 0.0)))))
    quads = [(index_of[column, row], index_of[column + 1, row], index_of[column + 1, row + 1], index_of[column, row + 1])
             for column, row in cells
             if all(cell in index_of for cell in ((column + 1, row), (column + 1, row + 1), (column, row + 1)))]
    return positions, quads, uvs, depth


def ribbon(points, widths):
    """A quad strip along a 2D (x, z) polyline with per-point widths: outline points and quads."""
    points = numpy.asarray(points, dtype=float)
    tangents = numpy.gradient(points, axis=0)
    tangents /= numpy.linalg.norm(tangents, axis=1)[:, None]
    normals = numpy.stack([-tangents[:, 1], tangents[:, 0]], axis=1) * (numpy.asarray(widths)[:, None] / 2)
    count = len(points)
    outline = numpy.concatenate([points + normals, points - normals])
    quads = [(index, count + index, count + index + 1, index + 1) for index in range(count - 1)]
    return outline, quads


def drop_outline(centre, width, height, count=28):
    """Teardrop outline in the x-z plane, point up."""
    angles = numpy.linspace(0.0, 2.0 * numpy.pi, count, endpoint=False)
    across = numpy.sin(angles) * numpy.sin(angles / 2)
    return numpy.stack([centre[0] + across / numpy.abs(across).max() * width / 2,
                        centre[1] + numpy.cos(angles) * height / 2], axis=1)


def ellipse_outline(centre, radius_x, radius_z, count=16):
    """Ellipse outline in the x-z plane."""
    angles = numpy.linspace(0.0, 2.0 * numpy.pi, count, endpoint=False)
    return numpy.stack([centre[0] + radius_x * numpy.cos(angles), centre[1] + radius_z * numpy.sin(angles)], axis=1)


def packed_image(name, pixels):
    """A new image from float RGBA pixels (rows bottom first), saved to v3/work/textures/NAME.png and packed."""
    os.makedirs(TEXTURES, exist_ok=True)
    height, width = pixels.shape[:2]
    image = bpy.data.images.new(name, width, height, alpha=True)
    image.pixels.foreach_set(pixels.astype(numpy.float32).ravel())
    image.filepath_raw = os.path.join(TEXTURES, name + ".png")
    image.file_format = "PNG"
    image.save()
    image.pack()
    return image


def face_material(face, name, image=None, shade=None, blend=False):
    """A copy of the face skin's MToon material for overlays: no outline, optionally its own texture (used as lit
    and shade texture), shade colour and alpha blending. Appended to the face; returns its slot index."""
    skin = next(material for material in face.data.materials if short_name(material).startswith("Face_00_SKIN"))
    material = skin.copy()
    material.name = name
    mtoon = material.vrm_addon_extension.mtoon1
    toon = mtoon.extensions.vrmc_materials_mtoon
    toon.outline_width_mode = "none"
    if image is not None:
        mtoon.pbr_metallic_roughness.base_color_texture.index.source = image
        toon.shade_multiply_texture.index.source = image
    if shade is not None:
        toon.shade_color_factor = shade
    if blend:
        mtoon.alpha_mode = "BLEND"
    face.data.materials.append(material)
    return len(face.data.materials) - 1


def facing_camera(points3d, polygons):
    """The polygons, each wound so its normal points toward the camera (-y)."""
    points3d = numpy.asarray(points3d)
    facing = []
    for polygon in polygons:
        corners = points3d[list(polygon)]
        normal_y = sum((corners[index - 1][2] * corners[index][0] - corners[index - 1][0] * corners[index][2])
                       for index in range(len(corners)))  # Newell normal, y component
        facing.append(tuple(polygon) if normal_y < 0 else tuple(reversed(polygon)))
    return facing


def flat_piece(points3d, polygons, uv, slot):
    """One mark piece in add_mark_key's format, every vertex on a single swatch, polygons turned toward the camera."""
    return numpy.asarray(points3d), facing_camera(points3d, polygons), [uv] * len(points3d), slot


def add_mark_key(face, key_name, pieces, hidden_point=None):
    """Add mark geometry and a shape key that shows it. pieces are (world positions, polygons, per-vertex UVs,
    material slot). In the basis and every other key the mark sits shrunk to 2 % at hidden_point (default: just
    behind its centre, inside the head), so it is invisible until key_name lifts it into place."""
    mesh = face.data
    offset = numpy.array(face.matrix_world.translation)
    face.shape_key_add(name=key_name, from_mix=False)
    work = bmesh.new()
    work.from_mesh(mesh)
    layers = list(work.verts.layers.shape.values())
    key_layer = work.verts.layers.shape[key_name]
    deform = work.verts.layers.deform.verify()
    uv_layer = work.loops.layers.uv.active
    head_group = face.vertex_groups["J_Bip_C_Head"].index
    centre = numpy.concatenate([numpy.asarray(positions) for positions, _, _, _ in pieces]).mean(axis=0)
    hidden = centre + numpy.array([0.0, MARK_HIDE_DEPTH, 0.0]) if hidden_point is None else numpy.asarray(hidden_point)
    for positions, polygons, uvs, slot in pieces:
        created = []
        for point in numpy.asarray(positions):
            hidden_local = Vector(hidden + 0.02 * (point - centre) - offset)
            vertex = work.verts.new(hidden_local)
            for layer in layers:
                vertex[layer] = hidden_local
            vertex[key_layer] = Vector(point - offset)
            vertex[deform][head_group] = 1.0
            created.append(vertex)
        for polygon in polygons:
            element = work.faces.new([created[index] for index in polygon])
            element.material_index = slot
            element.smooth = True
            for loop, index in zip(element.loops, polygon):
                loop[uv_layer].uv = uvs[index]
    work.to_mesh(mesh)
    work.free()
    print("EXPR mark", key_name, sum(len(positions) for positions, _, _, _ in pieces), "vertices")


def fold_into_head(face, key_name, vertex_mask, world):
    """Hide the masked vertices in key_name: each side's vertices shrink to a point 20 mm behind their centre, inside
    the head, so a closed eye shows only skin under the mark (no lash line, no cover patch to match)."""
    key_block = face.data.shape_keys.key_blocks[key_name]
    offset = numpy.array(face.matrix_world.translation)
    positions = key_coordinates(key_block)
    for side in (world[:, 0] > 0, world[:, 0] <= 0):
        chosen = numpy.nonzero(vertex_mask & side)[0]  # the key also has the newer mark vertices after these
        positions[chosen] = world[chosen].mean(axis=0) + numpy.array([0.0, 0.020, 0.0]) - offset
    key_block.data.foreach_set("co", positions.ravel())


def meet_in_middle(face):
    """Make VRoid's blink keys close the eyes the way drawn and tracked VTuber eyes do, with the lids meeting part way
    up the eye instead of the upper lid travelling all the way to the lower one. Per eye and per column of the upper
    lash band, the eye height H is how far the band's lower edge travels in Fcl_EYE_Close; every closed-state vertex
    of that eye (not the iris or highlight, which stay behind the lids) moves up BLINK_MEET * H times a weight that is
    1 at the closed line and fades out over half an eye height down the cheek and 0.8 of one up toward the brow. The
    brow on that side moves down BLINK_BROW of the eye height, so a blink or wink pulls it along."""
    mesh = face.data
    keys = mesh.shape_keys.key_blocks
    materials = vertex_materials(mesh)
    open_world = state_world(face, [])
    closed_world = state_world(face, ["Fcl_EYE_Close"])
    lash = numpy.char.startswith(materials, "FaceEyelash")
    brow = numpy.char.startswith(materials, "FaceBrow")
    movable = ~(numpy.char.startswith(materials, "EyeIris") | numpy.char.startswith(materials, "EyeHighlight"))
    lift = {}
    for sign, (centre_x, _centre_z) in zip((1.0, -1.0), eye_centres(open_world, materials)):
        band = numpy.nonzero(lash & (open_world[:, 0] * sign > 0))[0]
        edges = numpy.linspace(open_world[band, 0].min(), open_world[band, 0].max(), 13)
        columns, heights, lines = [], [], []
        for low, high in zip(edges[:-1], edges[1:]):
            inside = band[(open_world[band, 0] >= low) & (open_world[band, 0] <= high)]
            if len(inside):
                columns.append((low + high) / 2)
                lines.append(closed_world[inside, 2].min())
                heights.append(max(0.0, open_world[inside, 2].min() - lines[-1]))
        order = numpy.argsort(columns)
        columns, heights, lines = (numpy.array(values)[order] for values in (columns, heights, lines))
        pad = 0.004
        x = closed_world[:, 0]
        height = numpy.interp(x, numpy.concatenate([[columns[0] - pad], columns, [columns[-1] + pad]]),
                              numpy.concatenate([[0.0], heights, [0.0]]), left=0.0, right=0.0)
        line = numpy.interp(x, columns, lines)
        middle = heights.max()
        above = closed_world[:, 2] - line
        weight = numpy.where(above < 0, smoothstep(-0.5 * middle, 0.0, above),
                             1.0 - smoothstep(0.0, 0.8 * middle, above))
        lift[sign] = numpy.where(movable & (x * sign > 0), BLINK_MEET * height * weight, 0.0)
        lift[sign] = numpy.where(brow & (open_world[:, 0] * sign > 0), -BLINK_BROW * middle, lift[sign])
    basis = key_coordinates(keys[0])
    for name in BLINK_KEYS:
        coordinates = key_coordinates(keys[name])
        travel = numpy.linalg.norm(coordinates - basis, axis=1)
        for sign, values in lift.items():
            if travel[open_world[:, 0] * sign > 0].max() > 0.5 * travel.max():  # this key closes that eye
                # (VRoid's one-eye keys also move the other eye's lashes 5-8 mm; a closing eye moves 38 mm)
                coordinates[:, 2] += values
        keys[name].data.foreach_set("co", coordinates.ravel())
    return {sign: round(float(values.max()), 4) for sign, values in lift.items()}


def add_blush(face):
    """Copy the cheek skin under each eye as an overlay with a strong pink blush and four hatch strokes (texture in
    the face's UV space), hidden under the skin in every shape key and lifted above it by a new "Blush" key."""
    mesh = face.data
    offset = Vector(face.matrix_world.translation)
    world = state_world(face, [])
    materials = vertex_materials(mesh)
    eyes = eye_centres(world, materials)
    skin_slot = next(index for index, material in enumerate(mesh.materials)
                     if short_name(material).startswith("Face_00_SKIN"))
    cheeks = [(x + numpy.sign(x) * 0.004, z - 0.026) for x, z in eyes]  # under the outer half of each eye
    uv_layer = mesh.uv_layers.active.data
    centres = []
    for cheek_x, cheek_z in cheeks:
        best, best_distance = None, 1e9
        for polygon in mesh.polygons:
            if polygon.material_index != skin_slot:
                continue
            for loop_index in polygon.loop_indices:
                point = world[mesh.loops[loop_index].vertex_index]
                distance = numpy.hypot(point[0] - cheek_x, point[2] - cheek_z) + (0.0 if point[1] < -0.04 else 1.0)
                if distance < best_distance:
                    best, best_distance = uv_layer[loop_index].uv[:], distance
        centres.append(best)
    size = 1024
    rows, columns = numpy.mgrid[0:size, 0:size]
    alpha = numpy.zeros((size, size))
    strokes = numpy.zeros((size, size))
    for u, v in centres:
        du, dv = (columns - u * size) / (0.060 * size), (rows - v * size) / (0.036 * size)
        alpha = numpy.maximum(alpha, numpy.exp(-(du ** 2 + dv ** 2) * 1.4) * 0.80)
        for stroke in (-1.5, -0.5, 0.5, 1.5):
            along = du * 0.45 + dv * 0.89
            across = du * 0.89 - dv * 0.45 - stroke * 0.30
            strokes = numpy.maximum(strokes, numpy.exp(-(across / 0.05) ** 2)
                                    * (1 - smoothstep(0.30, 0.45, numpy.abs(along))))
    pixels = numpy.zeros((size, size, 4))
    pixels[..., :3] = numpy.array(BLUSH_COLOR) ** 2.2 * (1 - 0.25 * strokes[..., None])  # stored linear
    pixels[..., 3] = numpy.maximum(alpha, strokes * 0.9)
    blush_slot = face_material(face, "Face_Blush", image=packed_image("face_blush_overlay", pixels),
                               shade=(1.0, 1.0, 1.0), blend=True)

    def in_cheek(point):
        """Inside either cheek ellipse on the front of the face (local coordinates)."""
        position = point + offset
        return position.y < -0.03 and any(((position.x - cheek_x) / 0.034) ** 2 + ((position.z - cheek_z) / 0.017) ** 2
                                           < 1 for cheek_x, cheek_z in cheeks)

    work = bmesh.new()
    work.from_mesh(mesh)
    first_new = len(work.verts)
    layers = list(work.verts.layers.shape.values())
    cheek_faces = [element for element in work.faces
                   if element.material_index == skin_slot and all(in_cheek(vertex.co) for vertex in element.verts)]
    created = bmesh.ops.duplicate(work, geom=cheek_faces)["geom"]
    for element in created:
        if isinstance(element, bmesh.types.BMFace):
            element.material_index = blush_slot
    work.normal_update()
    for vertex in [element for element in created if isinstance(element, bmesh.types.BMVert)]:
        vertex.co += vertex.normal * BLUSH_HIDDEN
        for layer in layers:
            vertex[layer] = vertex[layer] + vertex.normal * BLUSH_HIDDEN
    work.to_mesh(mesh)
    work.free()
    key_block = face.shape_key_add(name="Blush", from_mix=False)
    for vertex in range(first_new, len(mesh.vertices)):
        key_block.data[vertex].co = mesh.vertices[vertex].co + mesh.vertices[vertex].normal * (BLUSH_SHOWN - BLUSH_HIDDEN)
    print("EXPR blush overlay faces", len(cheek_faces), "uv centres", [tuple(round(value, 3) for value in centre)
                                                                      for centre in centres])


def add_marks(face):
    """The manga marks as shape keys, each hidden until its key is on: Mark_EyeX (>< squeezed eyes over a skin patch
    on the closed lids: use with Fcl_EYE_Close), Mark_Tears, Mark_Sweat, Mark_MouthCat and Mark_MouthWavy."""
    mesh = face.data
    swatch_pixels = numpy.ones((8, 8 * len(MARK_COLORS), 4))
    swatches = {}
    for index, (name, color) in enumerate(MARK_COLORS.items()):
        swatch_pixels[:, 8 * index:8 * index + 8, :3] = numpy.array(color) ** 2.2  # stored linear
        swatches[name] = ((index + 0.5) / len(MARK_COLORS), 0.5)
    mark_slot = face_material(face, "Face_Marks", image=packed_image("face_marks", swatch_pixels), shade=(1.0, 1.0, 1.0))
    patch_slot = face_material(face, "Face_Patch")
    materials = vertex_materials(mesh)
    basis = state_world(face, [])
    closed = state_world(face, ["Fcl_EYE_Close"])

    pieces = []  # >< : two tapered strokes on each closed lid; the key also folds the lash lines into the head
    closed_trees = [polygon_tree(mesh, closed, ("Face_00_SKIN",))[0]]
    lash_lines = upper_lash_lines(mesh, basis, materials)
    for sign, line in zip((1.0, -1.0), lash_lines):
        low, high = closed[line].min(axis=0), closed[line].max(axis=0)
        centre = ((low[0] + high[0]) / 2, (low[2] + high[2]) / 2)
        apex = (centre[0] - sign * 0.0105, centre[1])
        for end_z in (centre[1] + 0.0095, centre[1] - 0.0095):
            steps = numpy.linspace(0.0, 1.0, 8)[:, None]
            arm = numpy.array(apex) + steps * (numpy.array((centre[0] + sign * 0.0125, end_z)) - numpy.array(apex))
            arm[0] -= (arm[1] - arm[0]) * 0.12  # start just past the apex so the two arms overlap into a point
            outline, strip = ribbon(arm, numpy.linspace(0.0031, 0.0017, len(arm)))
            pieces.append(flat_piece(drape(outline, closed_trees, BLUSH_SHOWN + 0.0004), strip, swatches["ink"], mark_slot))
    add_mark_key(face, "Mark_EyeX", pieces)
    lashes = numpy.char.startswith(materials, "FaceEyeline") | numpy.char.startswith(materials, "FaceEyelash")
    fold_into_head(face, "Mark_EyeX", lashes, basis)

    skin_trees = [polygon_tree(mesh, basis, ("Face_00_SKIN", "EyeWhite", "EyeIris"))[0]]
    pieces = []  # tears: a stream from under the iris that widens down the cheek down the cheek, ending in a drop
    for sign in (1.0, -1.0):
        iris = basis[numpy.char.startswith(materials, "EyeIris") & (basis[:, 0] * sign > 0)]
        top = (iris[:, 0].mean() + sign * 0.0025, iris[:, 2].min() + 0.0008)
        stream = numpy.array([(top[0] + sign * 0.0035 * step ** 1.5, top[1] - 0.017 * step)
                              for step in numpy.linspace(0.0, 1.0, 10)])
        tip = (stream[-1][0], stream[-1][1] - 0.0030)
        # the stream widens into the drop and both edges sit under both fills, so they read as one tear; all above
        # the blush overlay, which would tint them
        for widths, color, lift in ((numpy.linspace(0.0034, 0.0056, 10), "tear_edge", BLUSH_SHOWN + 0.0005),
                                    (numpy.linspace(0.0018, 0.0040, 10), "tear", BLUSH_SHOWN + 0.0007)):
            outline, strip = ribbon(stream, widths)
            pieces.append(flat_piece(drape(outline, skin_trees, lift), strip, swatches[color], mark_slot))
        for outline, color, lift in ((drop_outline(tip, 0.0062, 0.0082), "tear_edge", 0.0006),
                                     (drop_outline((tip[0], tip[1] - 0.0004), 0.0046, 0.0064), "tear", 0.0008),
                                     (ellipse_outline((tip[0] - sign * 0.0008, tip[1] - 0.0011), 0.0007, 0.0011),
                                      "shine", 0.0009)):
            pieces.append(flat_piece(drape(outline, skin_trees, BLUSH_SHOWN + lift), [tuple(range(len(outline)))],
                                     swatches[color], mark_slot))
    add_mark_key(face, "Mark_Tears", pieces)

    mouth = basis[numpy.char.startswith(materials, "FaceMouth")]
    pieces = []  # sweat: one big drop floating in front of her left temple (screen right), facing the camera
    sweat_depth = mouth[:, 1].min() - 0.006
    sweat_centre = (0.071, basis[numpy.char.startswith(materials, "EyeIris"), 2].max() + 0.004)
    for outline, color, depth in ((drop_outline(sweat_centre, 0.0124, 0.0186), "tear_edge", sweat_depth),
                                  (drop_outline((sweat_centre[0], sweat_centre[1] - 0.0008), 0.0094, 0.0152), "tear",
                                   sweat_depth - 0.0002),
                                  (ellipse_outline((sweat_centre[0] - 0.0022, sweat_centre[1] - 0.0028), 0.0014,
                                                   0.0025), "shine", sweat_depth - 0.0004)):
        points3d = [(x, depth, z) for x, z in outline]
        pieces.append(flat_piece(points3d, [tuple(range(len(outline)))], swatches[color], mark_slot))
    add_mark_key(face, "Mark_Sweat", pieces, hidden_point=(0.045, mouth[:, 1].min() + 0.06, sweat_centre[1]))

    lips = mouth[mouth[:, 1] < mouth[:, 1].min() + 0.004]
    mouth_centre = ((lips[:, 0].min() + lips[:, 0].max()) / 2, (lips[:, 2].min() + lips[:, 2].max()) / 2)
    cat = [(mouth_centre[0] + 0.0068 * (2 * step - 1), mouth_centre[1] + 0.0004 - 0.0028 * numpy.abs(
        numpy.sin(2 * numpy.pi * step))) for step in numpy.linspace(0.0, 1.0, 25)]
    cat = ([(mouth_centre[0] - 0.0077, mouth_centre[1] + 0.0010)] + cat
           + [(mouth_centre[0] + 0.0077, mouth_centre[1] + 0.0010)])  # little upturned ends
    wavy = [(mouth_centre[0] + 0.0095 * (2 * step - 1), mouth_centre[1] + 0.0010 * numpy.sin(4 * numpy.pi * step))
            for step in numpy.linspace(0.0, 1.0, 33)]
    for key_name, line in (("Mark_MouthCat", cat), ("Mark_MouthWavy", wavy)):
        positions, quads, uvs, patch_depth = skin_patch(
            mesh, basis, rounded_grid((mouth_centre[0], mouth_centre[1] - 0.0012), (0.0150, 0.0062), 24, 12),
            ("Face_00_SKIN",), lift=0.0006, uv_point=(mouth_centre[0], mouth_centre[1] - 0.007))
        outline, strip = ribbon(line, numpy.full(len(line), 0.0013))
        add_mark_key(face, key_name, [(positions, facing_camera(positions, quads), uvs, patch_slot),
                                      flat_piece(drape(outline, skin_trees, 0.0003, patch_depth), strip,
                                                 swatches["mouth"], mark_slot)])


def procedural_regions(world, materials, uvs):
    """Soft 0 to 1 weights per vertex for the ARKit regions placed from the mouth and irises (world coordinates)."""
    x, y, z = world[:, 0], world[:, 1], world[:, 2]
    eye_parts = numpy.char.startswith(materials, "EyeIris") | numpy.char.startswith(materials, "EyeHighlight")
    mouth_parts = numpy.char.startswith(materials, "FaceMouth")
    mouth_y, mouth_z = world[mouth_parts, 1].mean(), world[mouth_parts, 2].mean() + 0.0017
    cheek_x = numpy.abs(x[numpy.char.startswith(materials, "EyeIris")]).mean() + 0.0012
    front = smoothstep(mouth_y + 0.039, mouth_y + 0.019, y)
    tongue_islands = mouth_parts & (uvs[:, 0] > 0.55) & (uvs[:, 1] > 0.45)  # tongue: upper right of the mouth atlas
    return {
        "iris_L": (eye_parts & (x > 0)).astype(float), "iris_R": (eye_parts & (x < 0)).astype(float),
        "jaw": smoothstep(mouth_z - 0.003, mouth_z - 0.019, z) * front,
        "mouth": (1 - smoothstep(0.014, 0.030, numpy.hypot(x, z - mouth_z))) * front,
        "cheeks": numpy.exp(-((numpy.abs(x) - cheek_x) ** 2 + (z - mouth_z - 0.005) ** 2) / 0.016 ** 2) * front
        * ~mouth_parts,
        "nose_L": numpy.exp(-((x - 0.007) ** 2 + (z - mouth_z - 0.023) ** 2) / 0.007 ** 2) * front,
        "nose_R": numpy.exp(-((x + 0.007) ** 2 + (z - mouth_z - 0.023) ** 2) / 0.007 ** 2) * front,
        "tongue": tongue_islands.astype(float),
    }


def articulated_face_regions(world, materials, uvs, mouth_open_delta):
    """Lip, jaw and cheek regions: the closed upper and lower lip seams almost coincide, so each lip is told apart by
    its signed vertical motion in Fcl_MTH_A; the jaw by height and depth below the lips; each cheek from its iris."""
    x, y, z = world[:, 0], world[:, 1], world[:, 2]
    skin = numpy.char.startswith(materials, "Face_00_SKIN")
    mouth = numpy.char.startswith(materials, "FaceMouth")
    lining = mouth & (uvs[:, 1] < 0.45)  # lower half of the mouth atlas; teeth and tongue are above
    rim = lining & (y <= numpy.quantile(y[lining], 0.2))
    lip_x, lip_y, lip_z = numpy.median(world[rim], axis=0)
    front = 1.0 - smoothstep(lip_y + 0.004, lip_y + 0.012, y)
    falloff = numpy.exp(-((x - lip_x) / 0.027) ** 4 - ((z - lip_z) / 0.012) ** 2)
    lip = falloff * front * (skin | lining)
    upper = lip * smoothstep(0.0, 0.003, mouth_open_delta[:, 2])
    lower = lip * smoothstep(0.0, -0.003, mouth_open_delta[:, 2])
    left = smoothstep(lip_x - 0.004, lip_x + 0.004, x)
    regions = {
        "upper_lip": upper, "lower_lip": lower,
        "upper_lip_center": upper * (1.0 - smoothstep(0.006, 0.024, numpy.abs(x - lip_x))),
        "upper_lip_L": upper * left, "upper_lip_R": upper * (1.0 - left),
    }
    corner = lip * numpy.exp(-((z - lip_z) / 0.007) ** 2) * (1.0 - smoothstep(0.016, 0.026, numpy.abs(x - lip_x)))
    regions["mouth_corner_L"] = corner * smoothstep(lip_x + 0.003, lip_x + 0.013, x)  # both lips: the mouth stays shut
    regions["mouth_corner_R"] = corner * smoothstep(lip_x - 0.003, lip_x - 0.013, x)
    articulated = smoothstep(0.0002, 0.002, numpy.abs(mouth_open_delta[:, 2]))
    below_lip = 1.0 - smoothstep(lip_z - 0.006, lip_z + 0.002, z)
    lower_half = (1.0 - articulated) * below_lip + articulated * smoothstep(0.0, -0.002, mouth_open_delta[:, 2])
    jaw = lower_half * (1.0 - smoothstep(lip_y + 0.040, lip_y + 0.090, y)) \
        * (1.0 - smoothstep(0.060, 0.090, numpy.abs(x - lip_x))) * (skin | mouth)
    jaw *= 1.0 - smoothstep(lip_z + 0.002, lip_z + 0.014, z)
    close_cuff = ((1.0 - smoothstep(0.008, 0.018, numpy.abs(z - lip_z)))
                  * (1.0 - smoothstep(0.022, 0.040, numpy.abs(x - lip_x))))
    regions["jaw_open"] = jaw
    regions["mouth_close_jaw"] = jaw * close_cuff * front * (skin | lining)
    cheek_surface = skin | (materials == "Face_Blush")
    for side, sign in (("L", 1), ("R", -1)):
        eye_x, eye_y, eye_z = numpy.mean(world[numpy.char.startswith(materials, "EyeIris") & (x * sign > 0)], axis=0)
        cheek = numpy.exp(-((x - eye_x - sign * 0.006) / 0.018) ** 2 - ((z - eye_z + 0.024) / 0.013) ** 2)
        cheek *= 1.0 - smoothstep(eye_y + 0.008, eye_y + 0.025, y)
        regions["cheek_raise_" + side] = cheek * cheek_surface
    return regions


def add_arkit_shapes(face):
    """Create the 52 ARKit shape keys on the face from the VRoid keys and the procedural region moves."""
    mesh = face.data
    keys = mesh.shape_keys.key_blocks
    basis = key_coordinates(keys[0])
    world = basis + numpy.array(face.matrix_world.translation)
    materials = vertex_materials(mesh)
    uvs = vertex_uvs(mesh)
    deltas = {"Fcl_MTH_A": key_coordinates(keys["Fcl_MTH_A"]) - basis}
    regions = procedural_regions(world, materials, uvs)
    regions.update(articulated_face_regions(world, materials, uvs, deltas["Fcl_MTH_A"]))
    sides = {None: numpy.ones(len(basis)), "L": smoothstep(-0.004, 0.004, world[:, 0]),
             "R": 1.0 - smoothstep(-0.004, 0.004, world[:, 0]), **regions}
    for name in ARKIT_NAMES:
        shape = basis.copy()
        for source, weight, side in ARKIT_FROM_KEYS.get(name, []):
            if source not in deltas:
                deltas[source] = key_coordinates(keys[source]) - basis
            shape += deltas[source] * weight * sides[side][:, None]
        moves = ARKIT_PROCEDURAL.get(name, [])
        for region, displacement in [moves] if isinstance(moves, tuple) else moves:
            move = numpy.tile(numpy.array(displacement, dtype=float), (len(basis), 1))
            if region == "cheeks":  # puff outward on both sides
                move[:, 0] *= numpy.sign(world[:, 0])
            shape += regions[region][:, None] * move
        face.shape_key_add(name=name, from_mix=False).data.foreach_set("co", shape.ravel())
    print("EXPR ARKit shapes", len(ARKIT_NAMES))


def configure_expressions(rig, face):
    """Register every ARKit key and every extra as a VRM 1.0 custom expression. VRoid's presets keep their keys and
    get v1's override rules: happy shuts the eyes, so it blocks blink; emotions fade lip sync instead of adding to it."""
    expressions = rig.data.vrm_addon_extension.vrm1.expressions
    keys = face.data.shape_keys.key_blocks
    expressions.preset.happy.override_blink = "block"
    for preset_name in ("happy", "angry", "sad", "relaxed", "surprised"):
        getattr(expressions.preset, preset_name).override_mouth = "blend"
    expressions.custom.clear()
    recipes = {**EXTRA_EXPRESSIONS, **{name: {name: 1.0} for name in ARKIT_NAMES}}
    for name, recipe in recipes.items():
        missing = [key for key in recipe if key not in keys]
        assert not missing, f"{name}: no shape keys {missing}"
        expression = expressions.custom.add()
        expression.custom_name = name
        if name in EXTRA_EXPRESSIONS:
            if recipe.get("Fcl_EYE_Close", 0) >= 1 or "Mark_EyeX" in recipe:
                expression.override_blink = expression.override_look_at = "block"  # eyes already shut
            elif "Fcl_EYE_Close" in recipe:
                expression.override_blink = "blend"  # half-closed lids: a blink on top would overshoot
            if any(key.startswith("Mark_Mouth") for key in recipe):
                expression.override_mouth = "block"  # lip sync would open the mouth under the drawn one
            elif any(key.startswith(("Fcl_MTH", "cheekPuff")) for key in recipe):
                expression.override_mouth = "blend"  # lip sync fades while this mouth shape is on
        # binary: a half-size mark floats, and the blush overlay crosses the skin (z-fighting) at half weight
        expression.is_binary = any(key.startswith("Mark_") or key == "Blush" for key in recipe)
        for key_name, weight in recipe.items():
            bind = expression.morph_target_binds.add()
            bind.node.mesh_object_name = face.name
            bind.index = key_name
            bind.weight = weight
    print("EXPR custom expressions", len(expressions.custom))


def main():
    """Add the blush, marks and ARKit keys and the custom expressions to the input model and save it."""
    output = sys.argv[sys.argv.index("--") + 1]
    face = bpy.data.objects["Face"]
    rig = next(obj for obj in bpy.data.objects if obj.type == "ARMATURE")
    assert not any(name in face.data.shape_keys.key_blocks for name in NEW_KEYS), "expressions already added"
    print("BLINK lift per eye (m)", meet_in_middle(face))
    add_blush(face)
    add_marks(face)
    add_arkit_shapes(face)
    for key_block in face.data.shape_keys.key_blocks:
        key_block.value = 0.0
    configure_expressions(rig, face)
    bpy.ops.wm.save_as_mainfile(filepath=output)


if __name__ == "__main__":
    main()
