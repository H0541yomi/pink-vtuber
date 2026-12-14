"""Stage 4, finishing: the Blender-only pieces that VRoid Studio cannot make, added to an assembled model.

Adds, every time from the meshes of the input (the hair is re-exported from VRoid often, so nothing is placed from
fixed coordinates):
  - ClawClip: a straight cream claw clip on the back of the head (two jaws, five teeth each), 100 % head bone;
  - Choker: a thin black band around the neck at the drawings' height, neck and head weights;
  - the camisole's scooped neckline filled up to a straight top at the drawings' row (Body texture);
  - the thigh-high top edge raised to the drawings' row by repainting the Body texture (texels found by their
    surface position) and the stockings recoloured to the palette;
  - the lower legs reshaped to the drawings' calf and ankle widths (LEG_PROFILE);
  - the loafers made taller (SHOE_STRETCH);
  - the ears moved down to the reference sheets' ear rows (shape keys moved by the same offsets);
  - palette base and designed shade colours on every MToon material, the inner mouth recoloured, and the hair
    outline widened and coloured like the drawings' line art.
Placement: the clip sits on an "outer height field" of the hair, read with ray casts along the clip
frame's outward normal, so no piece can reach below the outermost hair surface.

Run (build, checks, review renders, turnaround_check before and after, sheets):
  blender -b --python-exit-code 1 -P v3/tools/stage4_finish.py -- IN.blend OUT.blend [--review=DIR]
      [--ear-drop=D]  (force the ear drop in D, eye line to chin; default: measured against the reference sheets)
      [--skip-turnaround]  (leave out the two turnaround_check runs)
      [--top=Z]  (use this skull-top height instead of measuring it: a reduced-hair export facets the crown ~3 mm
                  lower, which would move every row-placed piece; pass the full-resolution build's frame)
Sheets only (plain python3 with OpenCV, on an existing review folder):
  python3 v3/tools/stage4_finish.py --sheets=DIR
"""
import json
import math
import os
import random
import subprocess
import sys

sys.dont_write_bytecode = True  # imported helpers must not leave __pycache__ folders in the project
PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOLS = os.path.join(PROJECT, "v3", "tools")
DEFAULT_REVIEW = os.path.join(PROJECT, "v3", "review", "s4_finish")
SCRATCH = "/tmp/s4f"
with open(os.path.join(PROJECT, "v3", "refs", "palette.json")) as palette_file:
    PALETTE = json.load(palette_file)

# Drawing rows, as fractions of the skull-top-to-soles height (v3/refs/consistency.md, check_references.py)
CLIP_ROW = 0.074  # claw clip centre: back 0.073, bq135 0.072, side 0.067, q45 0.066; +0.003 so the taller clip grows
# downward (on the PD-scaled head sheets the 0.071 clip sat 0.16 PD above the drawn one)
CLIP_SIZE = (0.043, 0.064)  # width and height in metres (back sheet: drawn clip 0.50 x 0.76 PD, 0.054 m read 0.64 PD)
CLIP_TEETH = 5  # teeth per jaw (drawn: five thick rounded teeth)
CHOKER_ROW = 0.167  # median of front 0.161, q45 0.167, side 0.178 (the model neck base is ~2 cm higher than
# drawn, so the cardigan neckline pushes the band up to ~0.160, keeping the drawn skin gap above the collar)
CHOKER_HEIGHT = 0.012  # band height in metres (drawn band 0.12-0.17 PD; 8 mm read thin)
CAMISOLE_ROW = 0.216  # camisole top at the centre line (front turnaround; VRoid's tank top scoops to 0.231)
CAMISOLE_SIDE_ROW = 0.207  # its top where it meets the cardigan V edge: a shallow scoop
CAMISOLE_SCOOP_HALF_WIDTH = 0.045  # m out from the centre line where the scoop reaches CAMISOLE_SIDE_ROW
CAMISOLE_HALF_WIDTH = 0.085  # m; only texels this close to the centre line are filled (the straps start ~0.07 out)
STOCKING_ROW = 0.544  # stocking top, median of the five views (543-551)
STOCKING_MARK = "stage4_finish_stockings_recoloured"  # custom property on the Body texture
SHOE_STRETCH = 1.2  # loafer heights above the floor scale by this: the VRoid loafer is a flat wedge, its collar
# ~2 % of the height and its toe box lower than drawn (front collar 95.5 % vs 93 %); 1.35 overshot the heel counter
# Lower-leg reshape: (row, width factor, depth factor), widths about each leg's own centre line. Factors are the
# drawing/model leg width ratios measured on the front and side turnaround masks (2026-12-11, s4_finish26): the drawn
# calf peaks higher and fuller, the shin tapers to a much slimmer ankle; 1.0 above the stocking band and in the shoe
LEG_PROFILE = [(0.56, 1.0, 1.0), (0.60, 0.95, 0.92), (0.62, 0.92, 0.90), (0.64, 0.96, 0.92), (0.66, 1.0, 0.95),
               (0.68, 1.05, 1.0), (0.70, 1.10, 1.05), (0.72, 1.10, 1.05), (0.74, 1.07, 1.0), (0.76, 1.0, 0.94),
               (0.78, 0.96, 0.89), (0.80, 0.90, 0.86), (0.82, 0.88, 0.83), (0.84, 0.86, 0.83), (0.86, 0.85, 0.83),
               (0.88, 0.87, 0.84), (0.90, 0.93, 0.89), (0.92, 1.0, 1.0)]
PROFILE_DEPTH = 0.04  # m below the painted edge sampled for the stocking's band-and-body colour profile
# Reference sheets whose ear rows set the ear target (v3/refs/face/grid_landmarks.json)
EAR_SHEETS = (("H1", "front"), ("H1", "q45"), ("H1", "side"), ("bald_front", "front"), ("bald_q45", "q45"),
              ("bald_side", "side"))
EAR_DROP_LIMIT = 0.20  # D; the measured drop is clamped to 0..this
EAR_SEAT_FALLOFF = 0.006  # m; ear vertices this far outside the head move rigidly, nearer ones keep their seat
EAR_TOP_HOLD = 0.6  # the ear top moves 40 % of the ear drop (its tip stays under the hair), the lobe all of it
EAR_OFFSET_SMOOTHING = 4  # passes of averaging the ear offsets over its edges (removes single-vertex outliers)
VIEWS = [("T1_front", "front", -1.0), ("T2_three-quarter", "three-quarter", -44.1), ("T3_side", "side", -89.2),
         ("T4_back-three-quarter", "back three-quarter", -126.7), ("T5_back", "back", -178.5)]
PIECES = ("ClawClip", "Choker")  # hair34: no HairTwist, the gathered strands enter the clip
TARGETS = ("Hair", "Body", "Face", "Puffer", "Cardigan")

# Material -> palette entry and colour mode:
#   fit       the texture's dominant colour (or white without a texture) is mapped onto the palette base, by the base
#             factor when that only darkens, otherwise baked into the texture; shade = palette shade over it
#   keep      an approved painted decal (step 3): base factor stays 1, shade = the palette's shade/base ratio
#   highlight eye sparkle: unshaded by design (shade = the palette highlight over the texture white)
#   mouth     shade from the inner-mouth palette; the inner-mouth texels are recoloured separately
#   detail    a greyscale detail map (white = the plain face, e.g. the buttons' dark rim and holes) kept as painted;
#             base and shade factors = the palette base and shade (fit would take the rim as the dominant colour and
#             scale it to the base, which erases the rim)
#   skip      left as it is and reported (the owner is changing it in VRoid)
MATERIALS = [("Body_00_SKIN", "skin", "fit"), ("Face_00_SKIN", "skin", "fit"), ("HairBack", "hair", "fit"),
             ("_HAIR_0", "hair", "fit"), ("FaceMouth", "inner mouth", "mouth"), ("EyeIris", "iris", "keep"),
             ("EyeHighlight", "eye white", "highlight"), ("EyeWhite", "eye white", "keep"),
             ("FaceBrow", "eyebrow", "fit"), ("FaceEyelash", "eyelash", "fit"), ("FaceEyeline", "eyelash", "keep"),
             ("Bottoms", "skirt", "skip"), ("Shoes", "loafers", "fit"), ("Cardigan_Knit", "cardigan", "fit"),
             ("Cardigan_Buttons", "cardigan buttons", "detail"), ("Puffer_Shell", "puffer", "fit"),
             ("Puffer_Lining", "puffer lining", "fit"), ("Puffer_Zipper", "zipper", "fit"),
             ("Puffer_Teeth", "zipper", "detail"), ("Puffer_Snaps", "zipper", "detail"),
             ("ClawClip", "claw clip", "fit"), ("Choker", "choker", "fit"), ("Skirt_Shell", "skirt", "fit"),
             ("Skirt_Lining", "skirt lining", "fit")]  # skirt lining: not drawn; the skirt highlight grey
HAIR_OUTLINE_WIDTH = 0.0012  # metres; about 2 px at the review scale, like the drawings' hair lines (VRoid: 0.0005)
MATCH_TOLERANCE = 6  # 0-255; a dominant colour this close to the palette counts as already on palette
OUTPUT_GROUP = "VRM Add-on MToon 1.0 Output Revision 1"

try:
    import bpy
    import bmesh
    import numpy
    from mathutils import Matrix, Vector, kdtree
    from mathutils.bvhtree import BVHTree
    IN_BLENDER = True
except ImportError:
    IN_BLENDER = False


def colour(name, tone="base"):
    """Palette colour as an sRGB 0-1 tuple (tone: base, shade or highlight)."""
    entry = PALETTE[name]
    values = entry[tone] if isinstance(entry, dict) else entry
    return tuple(channel / 255.0 for channel in values)


def to_linear(values):
    """sRGB 0-1 values (scalar or array) to linear light."""
    import numpy as numeric
    values = numeric.clip(numeric.asarray(values, dtype=float), 0.0, 1.0)
    return numeric.where(values <= 0.04045, values / 12.92, ((values + 0.055) / 1.055) ** 2.4)


def to_srgb(values):
    """Linear light values (scalar or array) to sRGB 0-1."""
    import numpy as numeric
    values = numeric.clip(numeric.asarray(values, dtype=float), 0.0, 1.0)
    return numeric.where(values <= 0.0031308, values * 12.92, 1.055 * values ** (1 / 2.4) - 0.055)


def json_value(value):
    """JSON fallback for numpy scalars and arrays in the report."""
    if hasattr(value, "tolist"):
        return value.tolist()
    raise TypeError(f"not serialisable: {type(value)}")


def smoothstep(low, high, value):
    """Hermite step from 0 at low to 1 at high, clamped."""
    fraction = min(max((value - low) / (high - low), 0.0), 1.0)
    return fraction * fraction * (3.0 - 2.0 * fraction)


if IN_BLENDER:

    # ------------------------------------------------------------------------------------------------------------
    # Surfaces (copied from stage4_upper.py): world-space BVH trees
    # ------------------------------------------------------------------------------------------------------------

    class Surface:
        """A world-space triangle surface with a BVH tree, for clearances, ray casts and overlap counts."""

        def __init__(self, points, polygons):
            """Build the tree from world-space points and polygons (lists of point indices)."""
            self.points = [Vector(point) for point in points]
            self.polygons = [tuple(polygon) for polygon in polygons]
            self.tree = BVHTree.FromPolygons(self.points, self.polygons)

        def signed_distance(self, point, limit=1.0):
            """Return (signed distance, normal, nearest location); negative behind the nearest polygon."""
            location, normal, index, _ = self.tree.find_nearest(point, limit)
            if location is None:
                return None
            offset = point - location
            sign = -1.0 if offset.dot(normal) < 0.0 else 1.0
            return sign * offset.length, normal, location

    def object_surface(objects, evaluated=False, keep=None):
        """Surface over mesh objects in world space (evaluated = with modifiers, outline modifiers switched off
        first); keep(obj, polygon) can drop polygons."""
        points, polygons = [], []
        depsgraph = bpy.context.evaluated_depsgraph_get() if evaluated else None
        for obj in objects:
            mesh = obj.evaluated_get(depsgraph).to_mesh() if evaluated else obj.data
            offset = len(points)
            matrix = obj.matrix_world
            points.extend(matrix @ vertex.co for vertex in mesh.vertices)
            polygons.extend([offset + index for index in polygon.vertices] for polygon in mesh.polygons
                            if keep is None or keep(obj, polygon))
            if evaluated:
                obj.evaluated_get(depsgraph).to_mesh_clear()
        return Surface(points, polygons)

    def outline_modifiers(objects, enabled):
        """Switch the MToon outline (geometry nodes) modifiers of objects on or off."""
        for obj in objects:
            for modifier in obj.modifiers:
                if modifier.type == "NODES":
                    modifier.show_viewport = enabled
                    modifier.show_render = enabled

    def overlap_count(first, second):
        """Intersecting polygon pairs between two surfaces."""
        return len(first.tree.overlap(second.tree))

    # ------------------------------------------------------------------------------------------------------------
    # Pose helpers (copied from stage4_upper.py)
    # ------------------------------------------------------------------------------------------------------------

    def aim(rig, bone_name, direction):
        """Rotate a pose bone about its head (armature space) so it points along direction."""
        pose_bone = rig.pose.bones[bone_name]
        bpy.context.view_layer.update()
        current = pose_bone.matrix
        head = current.translation.copy()
        axis = (current.to_3x3() @ Vector((0, 1, 0))).normalized()
        rotation = axis.rotation_difference(Vector(direction).normalized()).to_matrix().to_4x4()
        pose_bone.matrix = Matrix.Translation(head) @ rotation @ Matrix.Translation(-head) @ current
        bpy.context.view_layer.update()

    def rest_pose(rig):
        """Clear every pose bone back to the rest pose."""
        for pose_bone in rig.pose.bones:
            pose_bone.matrix_basis = Matrix.Identity(4)
        bpy.context.view_layer.update()

    def apply_apose(rig):
        """Arms 45 degrees down, as in the drawings."""
        rest_pose(rig)
        for side, sign in (("L", 1.0), ("R", -1.0)):
            aim(rig, f"J_Bip_{side}_UpperArm", (sign * 0.71, 0.0, -0.71))

    # ------------------------------------------------------------------------------------------------------------
    # Measurements on the input
    # ------------------------------------------------------------------------------------------------------------

    def world_points(obj):
        """Rest-pose vertex positions of a mesh object in world space, as an (n, 3) array."""
        coordinates = numpy.empty(len(obj.data.vertices) * 3, numpy.float64)
        obj.data.vertices.foreach_get("co", coordinates)
        coordinates = coordinates.reshape(-1, 3)
        matrix = numpy.array(obj.matrix_world)
        return coordinates @ matrix[:3, :3].T + matrix[:3, 3]

    def figure_frame():
        """Skull top and sole heights with the drawings' rule (check_references.normaliser): the skull top is the
        highest 2 mm slice of the front silhouette at least 6 % of the figure height wide, so ahoge curls do not
        count. Returns (top, soles, height)."""
        points = numpy.vstack([world_points(bpy.data.objects[name]) for name in ("Body", "Face", "Hair")
                               if name in bpy.data.objects])
        soles, highest = float(points[:, 2].min()), float(points[:, 2].max())
        for top in numpy.arange(highest, highest - 0.1, -0.002):
            band = points[(points[:, 2] <= top) & (points[:, 2] > top - 0.002)]
            if len(band) and band[:, 0].max() - band[:, 0].min() >= 0.06 * (highest - soles):
                return float(top), soles, float(top) - soles
        raise RuntimeError("no skull top found")

    def face_parts(face):
        """Index sets of the Face mesh: the main skin island, the ear islands (other skin-only islands well off the
        midline), the iris vertices; plus the eye line and chin heights and D (eye line to chin)."""
        mesh = face.data
        skin = {index for index, material in enumerate(mesh.materials) if material and "Face_00_SKIN" in material.name}
        iris = {index for index, material in enumerate(mesh.materials) if material and "EyeIris" in material.name}
        neighbours = [[] for _ in mesh.vertices]
        for edge in mesh.edges:
            first, second = edge.vertices
            neighbours[first].append(second)
            neighbours[second].append(first)
        label = [-1] * len(mesh.vertices)
        islands = []
        for start in range(len(mesh.vertices)):
            if label[start] >= 0:
                continue
            label[start] = len(islands)
            stack, island = [start], []
            while stack:
                vertex = stack.pop()
                island.append(vertex)
                for other in neighbours[vertex]:
                    if label[other] < 0:
                        label[other] = len(islands)
                        stack.append(other)
            islands.append(island)
        skin_vertices = {vertex for polygon in mesh.polygons if polygon.material_index in skin
                         for vertex in polygon.vertices}
        iris_vertices = sorted({vertex for polygon in mesh.polygons if polygon.material_index in iris
                                for vertex in polygon.vertices})
        points = world_points(face)
        main = max(islands, key=len)
        ears = [island for island in islands if island is not main and set(island) <= skin_vertices
                and abs(points[island, 0].mean()) > 0.05]
        eye_heights = points[iris_vertices, 2]
        eye_line = float(eye_heights.min() + eye_heights.max()) / 2.0
        front = points[main]
        chin = float(front[front[:, 1] < front[:, 1].mean()][:, 2].min())
        return {"main": main, "ears": sorted(vertex for island in ears for vertex in island), "ear_islands": len(ears),
                "eye_line": eye_line, "chin": chin, "D": eye_line - chin, "points": points}

    # ------------------------------------------------------------------------------------------------------------
    # Ears
    # ------------------------------------------------------------------------------------------------------------

    def ear_target_drop(parts):
        """How far the ears must move down, in D: the mean of (reference row - model row) over the ear top and
        bottom of every reference sheet in EAR_SHEETS (rows below the eye line in units of D)."""
        with open(os.path.join(PROJECT, "v3", "refs", "face", "grid_landmarks.json")) as handle:
            landmarks = json.load(handle)
        heights = parts["points"][parts["ears"], 2]
        model = {"ear top": (parts["eye_line"] - heights.max()) / parts["D"],
                 "ear bottom": (parts["eye_line"] - heights.min()) / parts["D"]}
        differences, readings = [], {}
        for sheet, view in EAR_SHEETS:
            marks = landmarks[sheet][view]
            distance = marks["chin tip"][1] - marks["eye line"]
            for name in ("ear top", "ear bottom"):
                reference = (marks[name] - marks["eye line"]) / distance
                readings[f"{sheet} {view} {name}"] = round(reference, 3)
                differences.append(reference - model[name])
        return float(numpy.mean(differences)), {name: round(value, 3) for name, value in model.items()}, readings

    def move_ears(face, body, parts, drop):
        """Move the ear islands down by drop metres. Vertices more than EAR_SEAT_FALLOFF outside the head move
        rigidly; nearer ones (the root inside the head) keep their signed distance to the head surface, with a smooth
        falloff between, so the ear stays seated. The seating correction is capped at the drop and the offsets are
        then averaged over the ear's edges a few times (single vertices got outlying corrections where the nearest
        head surface jumps from the face skin to the scalp piece). The top of the ear moves only (1 - EAR_TOP_HOLD) of
        the drop, blending linearly to the full drop at the lobe: the ear has always sat with its top inside the hair,
        and the full drop brought its tip out through a strand's edge as a spike. Every shape key gets the same
        offsets."""
        main = set(parts["main"])
        scalp = {index for index, material in enumerate(body.data.materials) if material and "HairBack" in material.name}

        def on_head(obj, polygon):
            """Keep the face's main skin island and the Body's scalp polygons (the head surface)."""
            return (obj is face and polygon.vertices[0] in main) or (obj is body and polygon.material_index in scalp)

        head = object_surface([face, body], keep=on_head)
        matrix = face.matrix_world
        inverse = matrix.to_3x3().inverted()
        offsets = {}
        ear_heights = [(matrix @ face.data.vertices[index].co).z for index in parts["ears"]]
        lowest, highest = min(ear_heights), max(ear_heights)
        for index in parts["ears"]:
            point = matrix @ face.data.vertices[index].co
            before = head.signed_distance(point, 0.05)
            up = (point.z - lowest) / max(highest - lowest, 1e-6)
            moved = point - Vector((0.0, 0.0, drop * (1.0 - EAR_TOP_HOLD * up)))
            if before is not None:
                after = head.signed_distance(moved, 0.05)
                if after is not None:
                    weight = 1.0 - smoothstep(0.0, EAR_SEAT_FALLOFF, max(before[0], 0.0))
                    correction = after[1] * (before[0] - after[0]) * weight
                    if correction.length > drop:
                        correction = correction * (drop / correction.length)
                    moved = moved + correction
            offsets[index] = moved - point
        neighbours = {index: [] for index in offsets}
        for edge in face.data.edges:
            first, second = edge.vertices
            if first in neighbours and second in neighbours:
                neighbours[first].append(second)
                neighbours[second].append(first)
        for _ in range(EAR_OFFSET_SMOOTHING):
            offsets = {index: (offsets[index] + sum((offsets[other] for other in around), Vector()))
                       / (1 + len(around)) for index, around in neighbours.items()}
        offsets = {index: inverse @ offset for index, offset in offsets.items()}
        for index, offset in offsets.items():
            face.data.vertices[index].co += offset
        if face.data.shape_keys:
            for key in face.data.shape_keys.key_blocks:
                for index, offset in offsets.items():
                    key.data[index].co += offset
        face.data.update()
        return max(offset.length for offset in offsets.values())

    # ------------------------------------------------------------------------------------------------------------
    # Texture helpers
    # ------------------------------------------------------------------------------------------------------------

    def image_array(image):
        """Pixels of an image as an (height, width, 4) float array, bottom row first (Blender order, sRGB values
        for byte images)."""
        width, height = image.size
        pixels = numpy.empty(width * height * 4, numpy.float32)
        image.pixels.foreach_get(pixels)
        return pixels.reshape(height, width, 4)

    def replace_image(image, pixels, stem):
        """Store edited pixels: save them as a PNG in the scratch folder, load that file fresh, pack it and point
        every user of the old image at it (re-packing an edited image keeps the old bytes)."""
        os.makedirs(SCRATCH, exist_ok=True)
        path = os.path.join(SCRATCH, f"{stem}.png")
        work = bpy.data.images.new(f"_work_{stem}", image.size[0], image.size[1], alpha=True)
        work.colorspace_settings.name = image.colorspace_settings.name
        work.pixels.foreach_set(numpy.clip(pixels, 0.0, 1.0).ravel())
        work.filepath_raw = path
        work.file_format = "PNG"
        work.save()
        bpy.data.images.remove(work)
        fresh = bpy.data.images.load(path, check_existing=False)
        fresh.colorspace_settings.name = image.colorspace_settings.name
        fresh.alpha_mode = image.alpha_mode
        fresh.pack()
        name = image.name
        image.user_remap(fresh)
        bpy.data.images.remove(image)
        fresh.name = name
        return fresh

    def triangle_data(obj, material_indices=None):
        """Loop triangles of a mesh as arrays: UVs (n, 3, 2), world positions (n, 3, 3), material index (n,) and
        vertex indices (n, 3), optionally only for some material slots."""
        mesh = obj.data
        mesh.calc_loop_triangles()
        count = len(mesh.loop_triangles)
        loops = numpy.empty(count * 3, numpy.int64)
        vertices = numpy.empty(count * 3, numpy.int64)
        materials = numpy.empty(count, numpy.int64)
        mesh.loop_triangles.foreach_get("loops", loops)
        mesh.loop_triangles.foreach_get("vertices", vertices)
        mesh.loop_triangles.foreach_get("material_index", materials)
        uv_values = numpy.empty(len(mesh.loops) * 2, numpy.float64)
        mesh.uv_layers.active.data.foreach_get("uv", uv_values)
        uvs = uv_values.reshape(-1, 2)[loops].reshape(count, 3, 2)
        positions = world_points(obj)[vertices].reshape(count, 3, 3)
        vertices = vertices.reshape(count, 3)
        if material_indices is not None:
            keep = numpy.isin(materials, list(material_indices))
            return uvs[keep], positions[keep], materials[keep], vertices[keep]
        return uvs, positions, materials, vertices

    def rasterize(uvs, values, width, height):
        """Rasterise UV triangles into a texture grid: (covered mask, values interpolated per texel, triangle id).
        uvs (n, 3, 2) in 0-1, values (n, 3, k); texel centres are tested, the first triangle wins."""
        covered = numpy.zeros((height, width), bool)
        result = numpy.zeros((height, width, values.shape[2]), numpy.float32)
        owner = numpy.full((height, width), -1, numpy.int64)
        corners = uvs * numpy.array([width, height])
        for number, (triangle, value) in enumerate(zip(corners, values)):
            low = numpy.clip(numpy.floor(triangle.min(axis=0)).astype(int), 0, [width - 1, height - 1])
            high = numpy.clip(numpy.ceil(triangle.max(axis=0)).astype(int), 0, [width - 1, height - 1])
            columns = numpy.arange(low[0], high[0] + 1)
            rows = numpy.arange(low[1], high[1] + 1)
            grid_x, grid_y = numpy.meshgrid(columns + 0.5, rows + 0.5)
            (x0, y0), (x1, y1), (x2, y2) = triangle
            area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
            if abs(area) < 1e-12:
                continue
            weight1 = ((grid_x - x0) * (y2 - y0) - (x2 - x0) * (grid_y - y0)) / area
            weight2 = ((x1 - x0) * (grid_y - y0) - (grid_x - x0) * (y1 - y0)) / area
            weight0 = 1.0 - weight1 - weight2
            inside = (weight0 >= -1e-4) & (weight1 >= -1e-4) & (weight2 >= -1e-4)
            texel_rows = (grid_y[inside] - 0.5).astype(int)
            texel_columns = (grid_x[inside] - 0.5).astype(int)
            fresh = ~covered[texel_rows, texel_columns]
            texel_rows, texel_columns = texel_rows[fresh], texel_columns[fresh]
            weights = numpy.stack([weight0[inside][fresh], weight1[inside][fresh], weight2[inside][fresh]], axis=1)
            result[texel_rows, texel_columns] = weights @ value
            covered[texel_rows, texel_columns] = True
            owner[texel_rows, texel_columns] = number
        return covered, result, owner

    def bleed(pixels, changed, covered, steps=4):
        """Copy edited texels a few texels outward into the uncovered gutter, so filtering at UV seams does not pick
        up the old colours. Works in place on pixels (h, w, 4)."""
        changed = changed.copy()
        for _ in range(steps):
            total = numpy.zeros(pixels.shape[:2] + (3,), numpy.float32)
            count = numpy.zeros(pixels.shape[:2], numpy.float32)
            for row_step in (-1, 0, 1):
                for column_step in (-1, 0, 1):
                    if row_step == 0 and column_step == 0:
                        continue
                    neighbour = numpy.roll(changed, (row_step, column_step), (0, 1))
                    total += numpy.roll(pixels[:, :, :3], (row_step, column_step), (0, 1)) * neighbour[:, :, None]
                    count += neighbour
            target = ~covered & ~changed & (count > 0)
            pixels[target, :3] = total[target] / count[target][:, None]
            changed |= target

    def dominant_colour(texels):
        """Most common colour of texels (n, 3+) in sRGB 0-1: the mean of the most populated 8-level bin."""
        bins = numpy.round(texels[:, :3] * 255.0 / 8.0).astype(int)
        keys, inverse, counts = numpy.unique(bins, axis=0, return_inverse=True, return_counts=True)
        best = numpy.argmax(counts)
        return texels[inverse.ravel() == best, :3].mean(axis=0), float(counts[best] / len(texels))

    def region_texels(obj, material_index, image):
        """Texels of image under one material's triangles: nine barycentric samples per triangle (alpha > 0.5)."""
        uvs = triangle_data(obj, [material_index])[0]
        if len(uvs) == 0:
            return numpy.zeros((0, 4), numpy.float32)
        pixels = image_array(image)
        height, width = pixels.shape[:2]
        samples = []
        for first, second in ((0.2, 0.2), (0.6, 0.2), (0.2, 0.6), (0.33, 0.33), (0.1, 0.45), (0.45, 0.1),
                              (0.45, 0.45), (0.7, 0.15), (0.15, 0.7)):
            point = uvs[:, 0] * (1 - first - second) + uvs[:, 1] * first + uvs[:, 2] * second
            columns = numpy.clip((point[:, 0] % 1.0 * width).astype(int), 0, width - 1)
            rows = numpy.clip((point[:, 1] % 1.0 * height).astype(int), 0, height - 1)
            samples.append(pixels[rows, columns])
        samples = numpy.concatenate(samples)
        opaque = samples[samples[:, 3] > 0.5]
        return opaque if len(opaque) else samples

    # ------------------------------------------------------------------------------------------------------------
    # Thigh-high top edge (Body texture)
    # ------------------------------------------------------------------------------------------------------------

    def reshape_legs(body, top, height, report):
        """Give the legs the drawings' calf and ankle: every Body skin vertex between LEG_PROFILE's first and last row
        moves sideways and front-to-back about its leg's centre line at that height (the middle of the leg's extent
        there, smoothed) by the profile's width and depth factors. Shoe vertices stay put."""
        skin = [index for index, material in enumerate(body.data.materials)
                if material and "Body_00_SKIN" in material.name][0]
        mesh = body.data
        local = numpy.array([vertex.co for vertex in mesh.vertices])
        matrix = numpy.array(body.matrix_world)
        world = local @ matrix[:3, :3].T + matrix[:3, 3]
        on_skin = numpy.zeros(len(local), bool)
        on_shoe = numpy.zeros(len(local), bool)
        for polygon in mesh.polygons:
            (on_skin if polygon.material_index == skin else on_shoe)[list(polygon.vertices)] = True
        rows = (top - world[:, 2]) / height
        first, last = LEG_PROFILE[0][0], LEG_PROFILE[-1][0]
        moving = on_skin & ~on_shoe & (rows > first) & (rows < last)
        profile = numpy.array(LEG_PROFILE)
        bins = numpy.linspace(first, last, 41)
        largest = 0.0
        for side in (-1.0, 1.0):
            leg = moving & (numpy.sign(world[:, 0]) == side)
            centres, middles = [], []
            for low, high in zip(bins[:-1], bins[1:]):
                band = world[leg & (rows >= low) & (rows < high)]
                if len(band):  # the leg's rings are sparser than the bins in places
                    centres.append((band[:, :2].min(axis=0) + band[:, :2].max(axis=0)) / 2.0)
                    middles.append((low + high) / 2.0)
            centres = numpy.array(centres)
            for _ in range(3):  # smooth the centre line so bins with few vertices do not kink it
                centres[1:-1] = 0.25 * centres[:-2] + 0.5 * centres[1:-1] + 0.25 * centres[2:]
            leg_rows = rows[leg]
            centre = numpy.stack([numpy.interp(leg_rows, middles, centres[:, axis]) for axis in (0, 1)], axis=1)
            factors = numpy.stack([numpy.interp(leg_rows, profile[:, 0], profile[:, column]) for column in (1, 2)],
                                  axis=1)
            moved = centre + (world[leg, :2] - centre) * factors
            largest = max(largest, float(numpy.abs(moved - world[leg, :2]).max()))
            world[leg, :2] = moved
        local = (world - matrix[:3, 3]) @ numpy.linalg.inv(matrix[:3, :3]).T
        mesh.vertices.foreach_set("co", local.astype(numpy.float32).ravel())
        mesh.update()
        report["legs"] = {"vertices_moved": int(moving.sum()), "max_move_mm": round(largest * 1000.0, 2)}

    def raise_shoes(body, report):
        """Make the loafers as tall as drawn: every Shoes vertex's height above the shoe's lowest point is scaled by
        SHOE_STRETCH, which raises the collar and the toe box and thickens the sole together."""
        shoes = [index for index, material in enumerate(body.data.materials)
                 if material and "Shoes" in material.name][0]
        mesh = body.data
        indices = sorted({index for polygon in mesh.polygons if polygon.material_index == shoes
                          for index in polygon.vertices})
        matrix = body.matrix_world
        inverse = matrix.inverted()
        world = [matrix @ mesh.vertices[index].co for index in indices]
        floor = min(point.z for point in world)
        for index, point in zip(indices, world):
            mesh.vertices[index].co = inverse @ Vector((point.x, point.y, floor + (point.z - floor) * SHOE_STRETCH))
        mesh.update()
        report["shoes"] = {"vertices": len(indices), "top_before": round(max(point.z for point in world), 4),
                           "top_after": round(floor + (max(point.z for point in world) - floor) * SHOE_STRETCH, 4)}

    def straighten_camisole(body, top, height, report):
        """Give the camisole the drawings' shallow scooped top: VRoid's inner top is a deep-scooped tank top painted
        into the Body skin texture, so skin texels on the front of the chest below a parabola (CAMISOLE_ROW at the
        centre, CAMISOLE_SIDE_ROW from CAMISOLE_SCOOP_HALF_WIDTH out) and between the straps are painted the
        camisole's colour, with a 1 mm anti-aliased top edge."""
        skin = [index for index, material in enumerate(body.data.materials)
                if material and "Body_00_SKIN" in material.name][0]
        material = body.data.materials[skin]
        image = material.vrm_addon_extension.mtoon1.pbr_metallic_roughness.base_color_texture.index.source
        pixels = image_array(image).copy()
        texture_height, texture_width = pixels.shape[:2]
        uvs, positions, _, _ = triangle_data(body, [skin])
        covered, texel_positions, _ = rasterize(uvs, positions, texture_width, texture_height)
        lateral, depth, heights = texel_positions[:, :, 0], texel_positions[:, :, 1], texel_positions[:, :, 2]
        white = (pixels[:, :, :3].min(axis=2) > 0.93) & (numpy.ptp(pixels[:, :, :3], axis=2) < 0.03)
        across = numpy.minimum(1.0, (lateral / CAMISOLE_SCOOP_HALF_WIDTH) ** 2)
        target = top - (CAMISOLE_ROW - (CAMISOLE_ROW - CAMISOLE_SIDE_ROW) * across) * height
        chest = covered & (depth < -0.01) & (numpy.abs(lateral) < CAMISOLE_HALF_WIDTH) & (heights > target - 0.06)
        if not (chest & white).any():
            report["camisole"] = "no camisole texels on the chest; texture left unchanged"
            return
        camisole_colour = dominant_colour(pixels[chest & white])[0]
        zone = chest & ~white & (heights < target + 0.0005)
        cover = numpy.clip(0.5 + (target[zone] - heights[zone]) / 0.001, 0.0, 1.0)[:, None]
        pixels[zone, :3] = camisole_colour * cover + pixels[zone, :3] * (1.0 - cover)
        scoop = chest & ~white & (heights < target)
        report["camisole"] = {"centre_top_z": round(top - CAMISOLE_ROW * height, 4), "row": CAMISOLE_ROW,
                              "side_row": CAMISOLE_SIDE_ROW,
                              "scoop_bottom_z": round(float(heights[scoop].min()), 4) if scoop.any() else None,
                              "colour": [round(value * 255) for value in camisole_colour],
                              "texels_changed": int(zone.sum())}
        if zone.any():
            bleed(pixels, zone, covered)
            replace_image(image, pixels, "body_camisole")

    def raise_stockings(body, rig, top, height, report):
        """Raise the painted thigh-high top edge to the drawings' row and recolour the stockings to the palette.
        Texels get world positions from the Body's UV triangles; the edge is where the leg texels turn from dark to
        light going up from the knee. The stocking's colour as a function of depth below that edge (the band, then
        the body) is read from the old texels and redrawn below the new edge height with a 1 mm anti-aliased
        edge, so the band keeps its style; dark leg texels are then scaled onto the palette thigh-high colour."""
        skin = [index for index, material in enumerate(body.data.materials)
                if material and "Body_00_SKIN" in material.name][0]
        material = body.data.materials[skin]
        image = material.vrm_addon_extension.mtoon1.pbr_metallic_roughness.base_color_texture.index.source
        pixels = image_array(image).copy()
        texture_height, texture_width = pixels.shape[:2]
        uvs, positions, _, _ = triangle_data(body, [skin])
        covered, texel_positions, _ = rasterize(uvs, positions, texture_width, texture_height)
        bones = rig.data.bones
        knee = (rig.matrix_world @ bones["J_Bip_L_LowerLeg"].head_local).z
        hip = (rig.matrix_world @ bones["J_Bip_L_UpperLeg"].head_local).z
        heights = texel_positions[:, :, 2]
        lateral = texel_positions[:, :, 0]
        dark = pixels[:, :, :3].max(axis=2) < 0.3
        leg = covered & (heights > knee) & (heights < hip - 0.08) & (numpy.abs(lateral) > 0.01)
        edges = {}
        for side, sign in (("L", 1.0), ("R", -1.0)):
            on_side = leg & (lateral * sign > 0)
            for level in numpy.arange(knee, hip - 0.08, 0.002):
                band = on_side & (heights >= level) & (heights < level + 0.002)
                if band.sum() > 20 and (dark & band).sum() / band.sum() < 0.5:
                    edges[side] = float(level)
                    break
        if not edges:
            report["stocking_edge"] = "no dark-to-light edge found on the thighs; texture left unchanged"
            return
        current = float(numpy.mean(list(edges.values())))
        target = top - STOCKING_ROW * height
        raise_by = target - current
        report["stocking_edge"] = {"current_z": round(current, 4), "per_leg": {side: round(value, 4) for side, value
                                                                                 in edges.items()},
                                   "current_row": round((top - current) / height * 1000.0, 1),
                                   "target_z": round(target, 4), "target_row": STOCKING_ROW * 1000.0,
                                   "raise_m": round(raise_by, 4)}
        original = pixels.copy()
        changed = numpy.zeros(covered.shape, bool)
        if raise_by > 0.002:
            step = 0.0005
            for sign in (1.0, -1.0):
                side = covered & (lateral * sign > 0) & (heights < hip)
                # the stocking's colour by depth below its edge (band, then body), from the dark texels of this leg
                sample = side & dark & (heights < current) & (heights > current - PROFILE_DEPTH)
                depth_bins = ((current - heights[sample]) / step).astype(int)
                colours = original[sample]
                profile = numpy.zeros((int(PROFILE_DEPTH / step) + 1, 4), numpy.float32)
                filled = numpy.zeros(len(profile), bool)
                for number in range(len(profile)):
                    members = colours[depth_bins == number]
                    if len(members):
                        profile[number], filled[number] = numpy.median(members, axis=0), True
                for number in range(len(profile)):  # empty bins take the nearest filled one
                    if not filled[number]:
                        nearest = numpy.nonzero(filled)[0]
                        profile[number] = profile[nearest[numpy.argmin(numpy.abs(nearest - number))]]
                # redraw the zone: depth below the new edge picks the profile colour, 1 mm anti-aliased edge
                zone = side & (heights >= current - PROFILE_DEPTH) & (heights <= target + 0.002)
                depth = target - heights[zone]
                position = numpy.clip(depth / step, 0.0, len(profile) - 1.001)
                lower = position.astype(int)
                fraction = (position - lower)[:, None]
                stocking_colour = profile[lower] * (1.0 - fraction) + profile[lower + 1] * fraction
                cover = numpy.clip(0.5 + depth / 0.001, 0.0, 1.0)[:, None]
                pixels[zone] = stocking_colour * cover + original[zone] * (1.0 - cover)
                changed |= zone
        stocking = covered & (pixels[:, :, :3].max(axis=2) < 0.3) & (heights < top - STOCKING_ROW * height + 0.012)
        recoloured = bool(image.get(STOCKING_MARK))  # scaled once; a second scale would compound
        if stocking.any():
            dominant, share = dominant_colour(pixels[stocking])
            gain = to_linear(colour("thigh-highs")) / numpy.maximum(to_linear(dominant), 1e-4)
            report["stocking_colour"] = {"before": [round(value * 255) for value in dominant], "share": round(share, 2),
                                         "palette": list(PALETTE["thigh-highs"]["base"]),
                                         "already_recoloured": recoloured}
            if not recoloured and \
                    numpy.abs(dominant * 255.0 - numpy.array(PALETTE["thigh-highs"]["base"])).max() > MATCH_TOLERANCE:
                pixels[stocking, :3] = to_srgb(to_linear(pixels[stocking, :3]) * gain)
                changed |= stocking
                recoloured = True
        if changed.any():
            bleed(pixels, changed, covered)
            image = replace_image(image, pixels, "body_stockings")
            image[STOCKING_MARK] = recoloured
        report["stocking_texels_changed"] = int(changed.sum())

    # ------------------------------------------------------------------------------------------------------------
    # Colours
    # ------------------------------------------------------------------------------------------------------------

    def mtoon_parts(material):
        """(mtoon1 extension, MToon toon extension, base texture image or None, shade texture image or None)."""
        extension = material.vrm_addon_extension.mtoon1
        toon = extension.extensions.vrmc_materials_mtoon
        return (extension, toon, extension.pbr_metallic_roughness.base_color_texture.index.source,
                toon.shade_multiply_texture.index.source)

    def repair_node_groups(material):
        """Point '.001' copies of the VRM add-on node groups back at the originals (appended materials otherwise
        silently export as PBR) and switch MToon on."""
        for node in material.node_tree.nodes:
            if node.type == "GROUP" and node.node_tree and node.node_tree.name.startswith("VRM Add-on") \
                    and "." in node.node_tree.name.rsplit(" ", 1)[-1]:
                original = bpy.data.node_groups.get(node.node_tree.name.rsplit(".", 1)[0])
                if original is not None:
                    node.node_tree = original
        material.vrm_addon_extension.mtoon1.enabled = True
        names = {node.node_tree.name for node in material.node_tree.nodes if node.type == "GROUP" and node.node_tree}
        if OUTPUT_GROUP not in names:
            raise RuntimeError(f"material {material.name} has no '{OUTPUT_GROUP}' node group")

    def recolour_inner_mouth(face, report):
        """Recolour only the inner-mouth texels of the FaceMouth texture onto the palette 'inner mouth' colour: the
        texels under the mouth-cavity island (the FaceMouth island with the largest UV area; the others are the
        teeth and the tongue), scaled so their dominant colour becomes the palette base and the gradient stays."""
        index = [slot for slot, material in enumerate(face.data.materials) if material and "FaceMouth" in material.name][0]
        material = face.data.materials[index]
        image = mtoon_parts(material)[2]
        uvs, _, _, vertices = triangle_data(face, [index])
        parent = list(range(len(face.data.vertices)))

        def find(vertex):
            """Union-find root of a vertex (islands of the mouth triangles)."""
            while parent[vertex] != vertex:
                parent[vertex] = parent[parent[vertex]]
                vertex = parent[vertex]
            return vertex

        for first, second, third in vertices:
            for other in (second, third):
                root_first, root_other = find(first), find(other)
                if root_first != root_other:
                    parent[root_other] = root_first
        roots = numpy.array([find(triangle[0]) for triangle in vertices])
        areas = {}
        for root in set(roots.tolist()):
            corners = uvs[roots == root]
            edge_one, edge_two = corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]
            areas[root] = float(numpy.abs(edge_one[:, 0] * edge_two[:, 1] - edge_one[:, 1] * edge_two[:, 0]).sum() / 2)
        cavity = max(areas, key=areas.get)
        pixels = image_array(image).copy()
        height, width = pixels.shape[:2]
        covered_all = rasterize(uvs, numpy.zeros(uvs.shape[:2] + (1,)), width, height)[0]
        inner = rasterize(uvs[roots == cavity], numpy.zeros(((roots == cavity).sum(), 3, 1)), width, height)[0]
        dominant, share = dominant_colour(pixels[inner])
        target = numpy.array(PALETTE["inner mouth"]["base"])
        entry = {"islands": len(areas), "cavity_uv_area": round(areas[cavity], 3), "texels": int(inner.sum()),
                 "before": [round(value * 255) for value in dominant], "share": round(share, 2),
                 "palette": target.tolist()}
        if numpy.abs(dominant * 255.0 - target).max() > MATCH_TOLERANCE:
            gain = to_linear(target / 255.0) / numpy.maximum(to_linear(dominant), 1e-4)
            pixels[inner, :3] = to_srgb(to_linear(pixels[inner, :3]) * gain)
            bleed(pixels, inner, covered_all)
            replace_image(image, pixels, "face_mouth")
            entry["after"] = [round(value * 255) for value in dominant_colour(pixels[inner])[0]]
        for root in sorted(areas, key=areas.get, reverse=True)[1:]:
            others = rasterize(uvs[roots == root], numpy.zeros(((roots == root).sum(), 3, 1)), width, height)[0]
            entry.setdefault("other_islands", []).append(
                {"uv_area": round(areas[root], 3), "dominant": [round(value * 255) for value in
                                                                dominant_colour(pixels[others])[0]]})
        entry["palette_tongue"], entry["palette_teeth"] = PALETTE["tongue"]["base"], PALETTE["teeth"]["base"]
        report["inner_mouth"] = entry

    def assign_colours(report):
        """Give every MToon material of the scene's meshes its palette base colour and a designed shade colour (see
        MATERIALS). Textures used by more than one material are only ever changed through the factors."""
        users = {}
        for obj in bpy.context.scene.objects:
            if obj.type != "MESH":
                continue
            for slot, material in enumerate(obj.data.materials):
                if material is None or material.name.startswith("MToon Outline"):
                    continue
                polygons = sum(1 for polygon in obj.data.polygons if polygon.material_index == slot)
                if material.name not in users or polygons > users[material.name][3]:
                    users[material.name] = (material, obj, slot, polygons)
        image_users = {}
        for material, _, _, _ in users.values():
            image = mtoon_parts(material)[2]
            if image is not None:
                image_users.setdefault(image.name, set()).add(material.name)
        entries = {}
        for name, (material, obj, slot, _) in sorted(users.items()):
            rule = next(((palette, mode) for word, palette, mode in MATERIALS if word in name), None)
            extension, toon, image, shade_image = mtoon_parts(material)
            before = {"base": [round(value, 4) for value in extension.pbr_metallic_roughness.base_color_factor],
                      "shade": [round(value, 4) for value in toon.shade_color_factor], "enabled": extension.enabled}
            entry = {"object": obj.name, "before": before}
            entries[name] = entry
            if rule is None:
                entry["mode"] = "unassigned"
                continue
            palette_name, mode = rule
            entry.update({"palette": palette_name, "mode": mode})
            repair_node_groups(material)
            if mode == "skip":
                continue
            base = numpy.array(colour(palette_name))
            shade = numpy.array(colour(palette_name, "shade"))
            dominant = numpy.ones(3)
            if image is not None:
                dominant, share = dominant_colour(region_texels(obj, slot, image))
                entry["texture"] = {"name": image.name, "dominant": [round(value * 255) for value in dominant],
                                    "share": round(share, 2)}
            base_factor = numpy.ones(3)
            if mode == "fit":
                difference = numpy.abs(dominant - base).max() * 255.0
                gain = to_linear(base) / numpy.maximum(to_linear(dominant), 1e-4)
                if difference <= MATCH_TOLERANCE:
                    entry["result"] = "texture already on palette"
                elif gain.max() <= 1.0 or image is None:
                    base_factor = numpy.minimum(gain, 1.0)
                    entry["result"] = "base factor"
                elif len(image_users.get(image.name, ())) == 1:
                    pixels = image_array(image).copy()
                    linear = to_linear(pixels[:, :, :3])
                    if to_linear(dominant).min() < 0.02:  # near-black texture: lift instead of scaling
                        linear = linear + (to_linear(base) - to_linear(dominant))
                    else:
                        linear = linear * gain
                    pixels[:, :, :3] = to_srgb(linear)
                    image = replace_image(image, pixels, f"palette_{image.name.strip('_')}")
                    extension, toon, image, shade_image = mtoon_parts(material)
                    dominant = dominant_colour(region_texels(obj, slot, image))[0]
                    entry["result"] = "texture scaled onto palette"
                    entry["texture"]["after"] = [round(value * 255) for value in dominant]
                else:
                    base_factor = numpy.minimum(gain, 1.0)
                    entry["result"] = "base factor (shared texture, clamped)"
                lit = to_linear(dominant) * base_factor
                shade_dominant = to_linear(dominant) if shade_image is not None else numpy.ones(3)
                shade_factor = numpy.minimum(to_linear(shade) / numpy.maximum(shade_dominant, 1e-4), 1.0)
                entry["renders_as"] = {"lit": [round(value * 255) for value in to_srgb(lit)],
                                       "shade": [round(value * 255) for value in
                                                 to_srgb(shade_factor * shade_dominant)]}
            elif mode in ("keep", "mouth"):
                shade_factor = numpy.minimum(to_linear(shade) / to_linear(base), 1.0)
            elif mode == "detail":  # greyscale detail map, white = plain face: the factors carry the colour
                base_factor, shade_factor = to_linear(base), to_linear(shade)
                entry["result"] = "detail map under the palette colour"
            else:  # highlight: the sparkle stays at its lit colour in shade
                shade_factor = numpy.minimum(to_linear(colour(palette_name, "highlight")) /
                                             numpy.maximum(to_linear(dominant), 1e-4), 1.0)
            extension.pbr_metallic_roughness.base_color_factor = list(base_factor) + [1.0]
            toon.shade_color_factor = list(shade_factor)
            if "_HAIR_0" in name:  # drawn-style lock lines: every strand ribbon's edge gets a rose line
                toon.outline_width_mode = "worldCoordinates"
                toon.outline_width_factor = HAIR_OUTLINE_WIDTH
                toon.outline_color_factor = list(to_linear(colour("hair outline")))
                toon.outline_lighting_mix_factor = 0.0
                entry["outline"] = {"width": HAIR_OUTLINE_WIDTH, "colour": list(PALETTE["hair outline"])}
            entry["after"] = {"base": [round(float(value), 4) for value in base_factor] + [1.0],
                              "shade": [round(float(value), 4) for value in shade_factor]}
        report["materials"] = entries

    def overlay_findings(report):
        """Report the camisole (VRoid paints it into the Body skin texture, so it shares the skin
        material's shade factor) and the skirt material: their texture colours and lit and shaded colours."""
        body = bpy.data.objects["Body"]
        findings = {}
        for slot, material in enumerate(body.data.materials):
            extension, toon, image, _ = mtoon_parts(material)
            if image is None:
                continue
            texels = region_texels(body, slot, image)
            if "Body_00_SKIN" in material.name:
                white = texels[(texels[:, :3].min(axis=1) > 0.93) & (texels[:, :3].max(axis=1)
                                                                    - texels[:, :3].min(axis=1) < 0.03)]
                if not len(white):
                    continue
                key, texels = "camisole (white texels of the skin texture)", white
            elif "Bottoms" in material.name:
                key = "skirt"
            else:
                continue
            dominant = dominant_colour(texels)[0]
            base = numpy.array(extension.pbr_metallic_roughness.base_color_factor[:3])
            shade = numpy.array(toon.shade_color_factor[:3])
            findings[key] = {"material": material.name, "texture_dominant": [round(value * 255) for value in dominant],
                             "renders_lit": [round(value * 255) for value in to_srgb(to_linear(dominant) * base)],
                             "renders_shade": [round(value * 255) for value in to_srgb(to_linear(dominant) * shade)],
                             "palette": PALETTE["camisole" if key.startswith("camisole") else "skirt"]}
        return findings

    def make_material(name, palette_name, outline=0.0005):
        """Untextured MToon material with the palette's base and shade colours and the palette outline colour
        (parts/materials.py, read-only reuse)."""
        sys.path.insert(0, os.path.join(PROJECT, "parts"))
        import materials
        existing = bpy.data.materials.get(name)
        if existing is not None:
            bpy.data.materials.remove(existing)
        material = materials.mtoon(name, color=colour(palette_name), shade=colour(palette_name, "shade"), toony=0.9,
                                   shift=-0.05, outline=outline, outline_color=colour("outline"))
        material.vrm_addon_extension.mtoon1.extensions.vrmc_materials_mtoon.outline_lighting_mix_factor = 0.0
        repair_node_groups(material)
        return material

    # ------------------------------------------------------------------------------------------------------------
    # Mesh building
    # ------------------------------------------------------------------------------------------------------------

    class MeshPiece:
        """Collects points, faces and per-corner UVs for one new mesh object, built from swept tubes."""

        def __init__(self, name):
            """Start an empty piece."""
            self.name = name
            self.points = []
            self.faces = []
            self.face_uvs = []

        def tube(self, rings, v_range=(0.0, 1.0), cap_start=True, cap_end=True):
            """Add a closed tube through rings (lists of points, same count each): quads between rings, fan caps."""
            sides = len(rings[0])
            first = len(self.points)
            for ring in rings:
                self.points.extend(Vector(point) for point in ring)
            for ring_number in range(len(rings) - 1):
                v_low = v_range[0] + (v_range[1] - v_range[0]) * ring_number / (len(rings) - 1)
                v_high = v_range[0] + (v_range[1] - v_range[0]) * (ring_number + 1) / (len(rings) - 1)
                for side in range(sides):
                    following = (side + 1) % sides
                    self.faces.append([first + ring_number * sides + side, first + ring_number * sides + following,
                                       first + (ring_number + 1) * sides + following,
                                       first + (ring_number + 1) * sides + side])
                    self.face_uvs.append([(side / sides, v_low), ((side + 1) / sides, v_low),
                                          ((side + 1) / sides, v_high), (side / sides, v_high)])
            for ring_number, wanted, v_value in ((0, cap_start, v_range[0]), (len(rings) - 1, cap_end, v_range[1])):
                if not wanted:
                    continue
                centre = sum((Vector(point) for point in rings[ring_number]), Vector()) / sides
                centre_index = len(self.points)
                self.points.append(centre)
                for side in range(sides):
                    following = (side + 1) % sides
                    self.faces.append([first + ring_number * sides + side, first + ring_number * sides + following,
                                       centre_index])
                    self.face_uvs.append([(side / sides, v_value), ((side + 1) / sides, v_value), (0.5, v_value)])

        def triangles(self):
            """Triangle count of the faces collected so far."""
            return sum(len(face) - 2 for face in self.faces)

    def sweep(path, reference, half_widths, half_depths, sides, exponent=2.0):
        """Rings of a swept rounded section along a path: each ring lies across the local tangent, with half-width
        along reference (made perpendicular to the tangent) and half-depth along tangent x reference; exponent 2
        gives an ellipse, larger values a rounded box."""
        rings = []
        for number, point in enumerate(path):
            previous = path[max(number - 1, 0)]
            following = path[min(number + 1, len(path) - 1)]
            tangent = (Vector(following) - Vector(previous)).normalized()
            hint = Vector(reference[number] if isinstance(reference, list) else reference)
            across = (hint - tangent * hint.dot(tangent)).normalized()
            depth_axis = tangent.cross(across).normalized()
            ring = []
            for side in range(sides):
                angle = 2.0 * math.pi * side / sides
                cosine, sine = math.cos(angle), math.sin(angle)
                along = math.copysign(abs(cosine) ** (2.0 / exponent), cosine)
                deep = math.copysign(abs(sine) ** (2.0 / exponent), sine)
                ring.append(Vector(point) + across * along * half_widths[number] + depth_axis * deep *
                            half_depths[number])
            rings.append(ring)
        return rings

    def remove_object(name):
        """Delete an object and its mesh (when nothing else uses the mesh), so rebuilt pieces keep their names."""
        obj = bpy.data.objects.get(name)
        if obj is None:
            return
        data = obj.data
        bpy.data.objects.remove(obj)
        if data is not None and data.users == 0 and isinstance(data, bpy.types.Mesh):
            bpy.data.meshes.remove(data)

    def create_object(piece, material, rig, weights, smooth=True):
        """Turn a piece into a mesh object parented to the armature: UV map 'UVMap', one material, outward normals,
        vertex groups from weights ({bone: weight} for all vertices, or a list of such dicts per vertex) and an
        Armature modifier."""
        remove_object(piece.name)
        mesh = bpy.data.meshes.new(piece.name)
        mesh.from_pydata([tuple(point) for point in piece.points], [], piece.faces)
        uv_layer = mesh.uv_layers.new(name="UVMap")
        for polygon, corners in zip(mesh.polygons, piece.face_uvs):
            for loop_index, corner in zip(polygon.loop_indices, corners):
                uv_layer.data[loop_index].uv = corner
        work = bmesh.new()
        work.from_mesh(mesh)
        bmesh.ops.recalc_face_normals(work, faces=work.faces)
        work.to_mesh(mesh)
        work.free()
        for polygon in mesh.polygons:
            polygon.use_smooth = smooth
        mesh.materials.append(material)
        obj = bpy.data.objects.new(piece.name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        obj.parent = rig
        per_vertex = weights if isinstance(weights, list) else [weights] * len(piece.points)
        for bone_name in sorted({name for entry in per_vertex for name in entry}):
            group = obj.vertex_groups.new(name=bone_name)
            for index, entry in enumerate(per_vertex):
                if entry.get(bone_name, 0.0) > 0.0:
                    group.add([index], entry[bone_name], "REPLACE")
        modifier = obj.modifiers.new("Armature", "ARMATURE")
        modifier.object = rig
        return obj

    # ------------------------------------------------------------------------------------------------------------
    # Clip frame and the outer height field of the hair
    # ------------------------------------------------------------------------------------------------------------

    class Frame:
        """Clip frame on the back of the head: origin on the outer hair surface at the midline, N outward (no
        sideways tilt), U up (straight, no roll), R toward her left (+X); positions as (r, u, n)."""

        def __init__(self, origin, outward):
            """Build the axes from the origin and an outward direction."""
            outward = Vector((0.0, outward.y, outward.z)).normalized()
            self.origin = Vector(origin)
            self.normal = outward
            up = Vector((0.0, 0.0, 1.0))
            self.up = (up - outward * up.dot(outward)).normalized()
            self.right = outward.cross(self.up).normalized()

        def point(self, r, u, n):
            """World point of frame coordinates."""
            return self.origin + self.right * r + self.up * u + self.normal * n

        def coordinates(self, point):
            """Frame coordinates (r, u, n) of a world point."""
            offset = Vector(point) - self.origin
            return offset.dot(self.right), offset.dot(self.up), offset.dot(self.normal)

    def clip_frame(hair, height_z):
        """Find where the clip goes: a grid of rays from behind at the clip height, a plane fitted through their
        first hits on the hair (the outer surface) gives the outward normal, the midline hit the origin."""
        hits = []
        for x in numpy.linspace(-0.025, 0.025, 5):
            for z in numpy.linspace(height_z - 0.025, height_z + 0.025, 5):
                location = hair.tree.ray_cast(Vector((x, 1.0, z)), Vector((0.0, -1.0, 0.0)), 2.0)[0]
                if location is not None:
                    hits.append(tuple(location))
        if len(hits) < 10:
            raise RuntimeError("the back of the hair was not found at the clip height")
        hits = numpy.array(hits)
        centre = hits.mean(axis=0)
        normal = numpy.linalg.svd(hits - centre)[2][2]
        if normal[1] < 0:
            normal = -normal
        origin = hair.tree.ray_cast(Vector((0.0, 1.0, height_z)), Vector((0.0, -1.0, 0.0)), 2.0)[0]
        return Frame(origin, Vector(normal))

    def outer_height(frame, surfaces, r, u, radius=0.0):
        """Highest n of the surfaces under a disc of the frame plane (centre (r, u)): rays along -N from outside,
        first hits only, 13 rays for a disc. None where nothing is hit."""
        offsets = [(0.0, 0.0)]
        if radius > 0:
            for ring, count in ((radius, 8), (radius * 0.5, 4)):
                offsets += [(ring * math.cos(2 * math.pi * k / count), ring * math.sin(2 * math.pi * k / count))
                            for k in range(count)]
        best = None
        for delta_r, delta_u in offsets:
            origin = frame.point(r + delta_r, u + delta_u, 0.3)
            for surface in surfaces:
                location = surface.tree.ray_cast(origin, -frame.normal, 0.6)[0]
                if location is not None:
                    level = frame.coordinates(location)[2]
                    best = level if best is None else max(best, level)
        return best

    def smooth_series(values, passes=2):
        """Smooth a list with a [1/4, 1/2, 1/4] filter (ends kept), several passes."""
        values = list(values)
        for _ in range(passes):
            values = [values[0]] + [0.25 * values[k - 1] + 0.5 * values[k] + 0.25 * values[k + 1]
                                    for k in range(1, len(values) - 1)] + [values[-1]]
        return values

    # ------------------------------------------------------------------------------------------------------------
    # Pieces
    # ------------------------------------------------------------------------------------------------------------

    def build_clip(frame, surfaces, clearance):
        """The claw clip: two jaws (a vertical bar each, a groove between them) with CLIP_TEETH teeth each, curving out
        sideways and down onto the gathered hair. The bars follow one rigid arc, its radius (7-30 cm) and its tilt
        about the clip's sideways axis picked so it hugs the hair under it with clearance (hair39's fixed 7 cm arc
        cleared the hair hanging straight below the clip and stood 15 mm off at its centre, see-through in profile);
        each tooth eases from its bar down to clearance above the surface at its tip. Returns the piece, the lift at
        the centre, the tilt and the radius."""
        piece = MeshPiece("ClawClip")
        half_width, half_height = CLIP_SIZE[0] / 2.0, CLIP_SIZE[1] / 2.0
        bar_width, bar_depth = 0.011, 0.0075
        teeth = numpy.linspace(-half_height + 0.0055, half_height - 0.0055, CLIP_TEETH)
        tooth_height, tooth_depth = 0.0085, 0.0038
        bar_rings = 9
        heights = numpy.linspace(-half_height, half_height, bar_rings)
        floors = []
        for u in heights:
            levels = [outer_height(frame, surfaces, side * (0.001 + bar_width / 2.0), u, bar_width / 2.0)
                      for side in (-1.0, 1.0)]
            levels = [level for level in levels if level is not None]
            floors.append(max(levels) if levels else -1.0)
        floors = numpy.array(floors)
        best = None
        for radius in (0.07, 0.10, 0.14, 0.20, 0.30):
            for tilt in numpy.linspace(-0.3, 0.3, 61):
                shape = tilt * heights - heights * heights / (2.0 * radius)
                lift_here = max(0.0, float(numpy.max(floors + clearance - shape)))
                gap = float(numpy.mean(lift_here + shape - floors))
                if best is None or gap < best[0]:
                    best = (gap, lift_here, tilt, radius)
        _, lift, tilt, radius = best

        def spine(u):
            """Height of the bars' inner face above the frame plane at u."""
            return lift + tilt * u - u * u / (2.0 * radius)
        for side in (-1.0, 1.0):
            centre_r = side * (0.001 + bar_width / 2.0)
            path, widths, depths = [], [], []
            for u in heights:
                end = 1.0 - 0.45 * smoothstep(0.7, 1.0, abs(u) / half_height)
                path.append(frame.point(centre_r, u, spine(u) + bar_depth / 2.0))
                widths.append(bar_width / 2.0 * (0.75 + 0.25 * end))
                depths.append(bar_depth / 2.0 * end)
            piece.tube(sweep(path, frame.right, widths, depths, 8, exponent=3.0))
            for u in teeth:
                start_n = spine(u) + bar_depth * 0.45
                tip_r = side * half_width
                tip_floor = outer_height(frame, surfaces, tip_r, u, tooth_height / 2.0)
                tip_n = (tip_floor if tip_floor is not None else start_n - 0.01) + clearance + tooth_depth / 2.0
                path, widths, depths = [], [], []
                for number in range(5):
                    fraction = number / 4.0
                    r = centre_r + (tip_r - centre_r) * fraction
                    n = start_n + (tip_n - start_n) * smoothstep(0.0, 1.0, fraction)
                    floor = outer_height(frame, surfaces, r, u, tooth_height / 2.0)
                    if floor is not None:
                        n = max(n, floor + clearance + tooth_depth / 2.0)
                    path.append(frame.point(r, u, n))
                    rounding = 1.0 - 0.35 * smoothstep(0.75, 1.0, fraction)
                    widths.append(tooth_height / 2.0 * rounding)
                    depths.append(tooth_depth / 2.0 * (0.8 + 0.2 * rounding))
                piece.tube(sweep(path, frame.up, widths, depths, 6, exponent=3.0))
        return piece, lift, tilt, radius

    def build_choker(body, face, rig, centre_z, clearance, segments=28):
        """The choker: a ring of rectangular section (CHOKER_HEIGHT tall, 2 mm thick) in the plane across the neck bone,
        centred on the bone axis at centre_z. Its inner face is clearance outside the neck at the top, middle and
        bottom of the band (rays from the axis outward), smoothed around the ring but never inside."""
        piece = MeshPiece("Choker")
        bone = rig.data.bones["J_Bip_C_Neck"]
        head, tail = rig.matrix_world @ bone.head_local, rig.matrix_world @ bone.tail_local
        axis = (tail - head).normalized()
        centre = head + axis * ((centre_z - head.z) / axis.z)
        sideways = Vector((1.0, 0.0, 0.0))
        forward = axis.cross(sideways).normalized()  # the second direction across the neck
        neck = object_surface([body, face])
        band_height, thickness, fine = CHOKER_HEIGHT, 0.002, 4
        samples = []
        for sample in range(segments * fine):
            angle = 2.0 * math.pi * sample / (segments * fine)
            direction = sideways * math.cos(angle) + forward * math.sin(angle)
            reach = 0.0
            for along in numpy.linspace(-band_height / 2.0, band_height / 2.0, 5):
                origin = centre + axis * along
                location = neck.tree.ray_cast(origin, direction, 0.12)[0]
                if location is not None:
                    reach = max(reach, (location - origin).length)
            samples.append(reach)
        if min(samples) <= 0.0:
            raise RuntimeError("the neck surface was not found around the choker")
        # each ring vertex takes the widest sample within one segment either side, so chords never cut in
        radii = [max(samples[(segment * fine + offset) % len(samples)] for offset in range(-fine, fine + 1))
                 for segment in range(segments)]
        smoothed = radii
        for _ in range(3):
            smoothed = [0.25 * smoothed[k - 1] + 0.5 * smoothed[k] + 0.25 * smoothed[(k + 1) % segments]
                        for k in range(segments)]
        inner = [max(value, raw) + clearance for value, raw in zip(smoothed, radii)]
        corners = [(0.0, -1.0), (0.0, 1.0), (1.0, 1.0), (1.0, -1.0)]  # (outward fraction, up sign)
        rings = []
        for segment in range(segments + 1):
            angle = 2.0 * math.pi * (segment % segments) / segments
            direction = sideways * math.cos(angle) + forward * math.sin(angle)
            rings.append([centre + direction * (inner[segment % segments] + thickness * out)
                          + axis * (band_height / 2.0 * up) for out, up in corners])
        for segment in range(segments):
            for corner in range(4):
                following = (corner + 1) % 4
                first = len(piece.points)
                piece.points.extend([rings[segment][corner], rings[segment][following],
                                     rings[segment + 1][following], rings[segment + 1][corner]])
                piece.faces.append([first, first + 1, first + 2, first + 3])
                piece.face_uvs.append([(segment / segments, corner / 4), (segment / segments, (corner + 1) / 4),
                                       ((segment + 1) / segments, (corner + 1) / 4),
                                       ((segment + 1) / segments, corner / 4)])
        return piece

    def merge_points(piece, tolerance=1e-7):
        """Weld the duplicate points the choker's per-quad layout creates (keeps UV seams per corner)."""
        lookup, mapping, points = {}, [], []
        for point in piece.points:
            key = tuple(round(value / tolerance) for value in point)
            if key not in lookup:
                lookup[key] = len(points)
                points.append(point)
            mapping.append(lookup[key])
        piece.points = points
        piece.faces = [[mapping[index] for index in face] for face in piece.faces]

    def choker_weights(piece, body):
        """Per-vertex neck/head weights for the choker: the nearest Body vertex's Neck and Head weights,
        renormalised (Neck only where the body has neither)."""
        names = ("J_Bip_C_Neck", "J_Bip_C_Head")
        groups = {group.index: group.name for group in body.vertex_groups if group.name in names}
        points = world_points(body)
        tree = kdtree.KDTree(len(points))
        for index, point in enumerate(points):
            tree.insert(point, index)
        tree.balance()
        weights = []
        for point in piece.points:
            _, index, _ = tree.find(point)
            entry = {groups[element.group]: element.weight for element in body.data.vertices[index].groups
                     if element.group in groups and element.weight > 0.0}
            total = sum(entry.values())
            weights.append({name: value / total for name, value in entry.items()} if total > 0.0
                           else {"J_Bip_C_Neck": 1.0})
        return weights

    # ------------------------------------------------------------------------------------------------------------
    # Checks
    # ------------------------------------------------------------------------------------------------------------

    def triangle_counts():
        """Triangles per visible mesh object and in total."""
        counts = {}
        for obj in bpy.context.scene.objects:
            if obj.type == "MESH" and not obj.name.startswith("_"):
                obj.data.calc_loop_triangles()
                counts[obj.name] = len(obj.data.loop_triangles)
        counts["total"] = sum(counts.values())
        return counts

    def intersections(pieces, targets, extra_pairs=()):
        """Rest-pose intersecting triangle pairs of each new piece with each target object (evaluated meshes,
        outline modifiers off), plus extra (first, second) object-name pairs."""
        objects = [bpy.data.objects[name] for name in list(pieces) + list(targets) if name in bpy.data.objects]
        outline_modifiers(objects, False)
        surfaces = {obj.name: object_surface([obj], evaluated=True) for obj in objects}
        result = {}
        for piece in pieces:
            if piece in surfaces:
                result[piece] = {target: overlap_count(surfaces[piece], surfaces[target]) for target in targets
                                 if target in surfaces}
        for first, second in extra_pairs:
            if first in surfaces and second in surfaces:
                result[f"{first} x {second}"] = overlap_count(surfaces[first], surfaces[second])
        outline_modifiers(objects, True)
        return result

    def ear_intersections(face, parts):
        """Intersecting triangle pairs of the ear islands with the Hair and the Body (rest pose)."""
        ears = set(parts["ears"])

        def on_ear(obj, polygon):
            """Keep the ear islands' polygons."""
            return polygon.vertices[0] in ears

        ear_surface = object_surface([face], keep=on_ear)
        return {name: overlap_count(ear_surface, object_surface([bpy.data.objects[name]])) for name in ("Hair", "Body")}

    def height_field_violations(obj, frame, hair):
        """Vertices of a piece below the hair's outer height field (should be 0: the piece stays outside)."""
        violations = 0
        for vertex in obj.data.vertices:
            r, u, n = frame.coordinates(obj.matrix_world @ vertex.co)
            floor = outer_height(frame, [hair], r, u)
            if floor is not None and n < floor:
                violations += 1
        return violations

    # ------------------------------------------------------------------------------------------------------------
    # Review renders
    # ------------------------------------------------------------------------------------------------------------

    def setup_render(scene):
        """EEVEE with a transparent background and the Standard view transform (palette colours show as is)."""
        scene.render.engine = "BLENDER_EEVEE"
        scene.render.film_transparent = True
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGBA"
        scene.render.resolution_percentage = 100
        scene.view_settings.view_transform = "Standard"
        for obj in scene.objects:
            if obj.type == "LIGHT":
                obj.hide_render = True

    def shoot(scene, path, target, direction, ortho_scale, size, light_offset=(-0.45, 0.0, 0.75)):
        """Render one orthographic shot (stage4_upper.py): camera along direction from target, one sun shining
        along the view from slightly upper left, so MToon shows its lit tone."""
        camera = bpy.data.objects.get("_ReviewCamera")
        if camera is None:
            camera = bpy.data.objects.new("_ReviewCamera", bpy.data.cameras.new("_ReviewCamera"))
            scene.collection.objects.link(camera)
        sun = bpy.data.objects.get("_ReviewSun")
        if sun is None:
            sun = bpy.data.objects.new("_ReviewSun", bpy.data.lights.new("_ReviewSun", "SUN"))
            sun.data.energy = 3.0
            scene.collection.objects.link(sun)
        direction = Vector(direction).normalized()
        camera.data.type = "ORTHO"
        camera.data.ortho_scale = ortho_scale
        camera.data.clip_start, camera.data.clip_end = 0.01, 50.0
        camera.location = Vector(target) + direction * 10.0
        camera.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
        camera_right = (-direction).cross(Vector((0, 0, 1)))
        if camera_right.length < 1e-6:
            camera_right = Vector((1, 0, 0))
        camera_right.normalize()
        light_from = direction + camera_right * light_offset[0] + Vector((0, 0, light_offset[2]))
        sun.rotation_euler = (-light_from.normalized()).to_track_quat("-Z", "Y").to_euler()
        scene.camera = camera
        scene.render.resolution_x, scene.render.resolution_y = size
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)

    def remove_review_rig():
        """Delete the review camera and sun (they must never be saved into the model)."""
        for name in ("_ReviewCamera", "_ReviewSun"):
            obj = bpy.data.objects.get(name)
            if obj is not None:
                data = obj.data
                bpy.data.objects.remove(obj)
                if isinstance(data, bpy.types.Camera):
                    bpy.data.cameras.remove(data)
                else:
                    bpy.data.lights.remove(data)

    def view_direction(yaw, pitch=0.0):
        """Camera direction for a drawing yaw (0 = camera in front, -90 = camera on her left, +X), tilted up by
        pitch degrees."""
        angle = math.radians(-yaw)
        flat = Vector((math.sin(angle), -math.cos(angle), 0.0))
        return (flat * math.cos(math.radians(pitch)) + Vector((0, 0, math.sin(math.radians(pitch))))).normalized()

    def set_shape_key(face, name, value):
        """Set one shape key of the Face (0 when absent)."""
        if face.data.shape_keys and name in face.data.shape_keys.key_blocks:
            face.data.shape_keys.key_blocks[name].value = value

    def render_states(folder, stage, face, mouth_target):
        """Renders taken before and after the changes: the open mouth (Fcl_MTH_A) and the bare head (hair hidden)
        from the side and the front, for the inner-mouth and ear comparisons."""
        scene = bpy.context.scene
        setup_render(scene)
        hair = bpy.data.objects["Hair"]
        set_shape_key(face, "Fcl_MTH_A", 1.0)
        shoot(scene, os.path.join(folder, f"mouth_{stage}.png"), mouth_target, view_direction(-1.0, 8.0), 0.07,
              (700, 700))
        set_shape_key(face, "Fcl_MTH_A", 0.0)
        hair.hide_render = True
        head = Vector((0.0, 0.02, 1.455))
        shoot(scene, os.path.join(folder, f"ears_side_{stage}.png"), head, view_direction(-89.2), 0.26, (800, 800))
        shoot(scene, os.path.join(folder, f"ears_front_{stage}.png"), head, view_direction(-1.0), 0.26, (800, 800))
        hair.hide_render = False
        remove_review_rig()

    def render_review(folder, targets):
        """Turnaround at the drawings' yaws (A-pose) and close-ups of every new or changed part from seeded random
        angles (rest pose)."""
        raw = os.path.join(folder, "raw")
        os.makedirs(raw, exist_ok=True)
        scene = bpy.context.scene
        setup_render(scene)
        rig = bpy.data.objects["Armature"]
        meshes = [obj for obj in scene.objects if obj.type == "MESH" and not obj.hide_render]
        apply_apose(rig)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        corners = [obj.evaluated_get(depsgraph).matrix_world @ Vector(corner) for obj in meshes
                   for corner in obj.evaluated_get(depsgraph).bound_box]
        low = Vector((min(c.x for c in corners), min(c.y for c in corners), min(c.z for c in corners)))
        high = Vector((max(c.x for c in corners), max(c.y for c in corners), max(c.z for c in corners)))
        for file_stem, label, yaw in VIEWS:
            shoot(scene, os.path.join(raw, f"turn_{file_stem}.png"), (low + high) / 2.0, view_direction(yaw),
                  (high.z - low.z) * 1.08, (900, 1400))
            shoot(scene, os.path.join(raw, f"head_{file_stem}.png"), Vector((0.0, 0.02, 1.46)), view_direction(yaw),
                  0.40, (800, 800))
        rest_pose(rig)
        generator = random.Random(7)
        number = 0
        hair = bpy.data.objects["Hair"]
        for label, target, yaw_range, scale, hide_hair in targets:
            for _ in range(3):
                number += 1
                yaw = generator.uniform(*yaw_range)
                pitch = generator.uniform(-15.0, 30.0)
                hair.hide_render = hide_hair
                shoot(scene, os.path.join(raw, f"close_{number:02d}.png"), target, view_direction(yaw, pitch), scale,
                      (700, 700))
                with open(os.path.join(raw, f"close_{number:02d}.txt"), "w") as handle:
                    handle.write(f"{label}: yaw {yaw:.0f}, pitch {pitch:.0f}" + (", hair hidden" if hide_hair else ""))
        hair.hide_render = False
        remove_review_rig()
        print("FINISH renders in", raw)

    # ------------------------------------------------------------------------------------------------------------
    # Build
    # ------------------------------------------------------------------------------------------------------------

    def build(input_path, output_path, folder, options):
        """Open the input, add and change everything, run the checks, save, render the review images and write
        checks.json; then run turnaround_check before and after and compose the sheets."""
        bpy.ops.wm.open_mainfile(filepath=input_path)
        raw = os.path.join(folder, "raw")
        os.makedirs(raw, exist_ok=True)
        rig = bpy.data.objects["Armature"]
        body, face, hair_object = bpy.data.objects["Body"], bpy.data.objects["Face"], bpy.data.objects["Hair"]
        rest_pose(rig)
        report = {"input": input_path, "output": output_path, "triangles_before": triangle_counts()}
        for name in PIECES:  # re-runs on a finished file start from scratch
            remove_object(name)
        top, soles, height = figure_frame()
        if "top" in options:
            report["measured_skull_top_z"] = round(top, 4)
            top = float(options["top"])
            height = top - soles
        report["frame"] = {"skull_top_z": round(top, 4), "soles_z": round(soles, 4), "height": round(height, 4)}

        mouth_index = [slot for slot, material in enumerate(face.data.materials)
                       if material and "FaceMouth" in material.name][0]
        mouth_points = triangle_data(face, [mouth_index])[1].reshape(-1, 3)
        mouth_target = Vector(mouth_points.mean(axis=0)) + Vector((0.0, -0.01, 0.0))
        render_states(raw, "before", face, mouth_target)

        # ears
        parts = face_parts(face)
        measured_drop, model_rows, readings = ear_target_drop(parts)
        drop = float(options["ear-drop"]) if "ear-drop" in options else min(max(measured_drop, 0.0), EAR_DROP_LIMIT)
        ears = {"islands": parts["ear_islands"], "vertices": len(parts["ears"]), "D_m": round(parts["D"], 4),
                "model_rows_before_D": model_rows, "reference_rows_D": readings,
                "measured_drop_D": round(measured_drop, 3), "applied_drop_D": round(drop, 3),
                "intersections_before": ear_intersections(face, parts)}
        if drop * parts["D"] > 0.0005:
            ears["max_vertex_move_mm"] = round(move_ears(face, body, parts, drop * parts["D"]) * 1000.0, 2)
        after = face_parts(face)
        ears["model_rows_after_D"] = ear_target_drop(after)[1]
        ears["intersections_after"] = ear_intersections(face, after)
        report["ears"] = ears

        # textures and colours
        straighten_camisole(body, top, height, report)
        raise_stockings(body, rig, top, height, report)
        reshape_legs(body, top, height, report)
        raise_shoes(body, report)
        recolour_inner_mouth(face, report)
        clip_material = make_material("ClawClip", "claw clip", outline=0.0004)
        choker_material = make_material("Choker", "choker", outline=0.0004)

        # pieces
        hair = object_surface([hair_object])
        frame = clip_frame(hair, top - CLIP_ROW * height)
        report["clip_frame"] = {"origin": [round(value, 4) for value in frame.origin],
                                "normal": [round(value, 3) for value in frame.normal],
                                "row": round((top - frame.origin.z) / height, 4), "target_row": CLIP_ROW}
        head_weight = {"J_Bip_C_Head": 1.0}
        attempts = []
        for attempt in range(8):
            clearance = 0.0015 + 0.001 * attempt
            clip_piece, lift, tilt, radius = build_clip(frame, [hair], clearance)
            clip = create_object(clip_piece, clip_material, rig, head_weight)
            counts = intersections(["ClawClip"], ["Hair"])
            attempts.append({"clearance_mm": round(clearance * 1000, 1), "counts": counts})
            if counts["ClawClip"]["Hair"] == 0:
                break
        report["clip_attempts"] = attempts
        report["clip_lift_mm"] = round(lift * 1000.0, 1)
        report["clip_spine"] = {"tilt": round(tilt, 3), "radius_m": radius}
        report["height_field_violations"] = {"ClawClip": height_field_violations(clip, frame, hair)}
        choker_attempts = []
        target_z = top - CHOKER_ROW * height
        for step in (0, 1, -1, 2, -2, 3, -3, 4, 5, 6, 7, 8, 9, 10, 11):  # up: the cardigan's back neckline
            centre_z = target_z + 0.002 * step
            choker_piece = build_choker(body, face, rig, centre_z, 0.0012)
            merge_points(choker_piece)
            choker = create_object(choker_piece, choker_material, rig, choker_weights(choker_piece, body))
            counts = intersections(["Choker"], TARGETS)["Choker"]
            choker_attempts.append({"centre_z": round(centre_z, 4), "counts": counts})
            if sum(counts.values()) == 0:
                break
        choker_points = [choker.matrix_world @ vertex.co for vertex in choker.data.vertices]
        front_y = min(point.y for point in choker_points)
        front_band = [point for point in choker_points if point.y < front_y + 0.004]
        front_z = sum(point.z for point in front_band) / len(front_band)
        report["choker"] = {"attempts": choker_attempts, "row": round((top - centre_z) / height, 4),
                            "front_row": round((top - front_z) / height, 4),
                            "target_row": CHOKER_ROW,
                            "groups": sorted(group.name for group in choker.vertex_groups)}
        report["overlay_findings_before"] = overlay_findings(report)
        assign_colours(report)
        report["overlay_findings_after"] = overlay_findings(report)
        bpy.ops.vrm.refresh_mtoon1_outline(create_modifier=True)
        for group in list(bpy.data.node_groups):  # outline materials and modifiers still use '.001' copies
            original = bpy.data.node_groups.get(group.name.rsplit(".", 1)[0])
            if group.name.startswith("VRM Add-on") and original is not None and original != group:
                group.user_remap(original)
                bpy.data.node_groups.remove(group)
        report["intersections"] = intersections(PIECES, TARGETS)
        report["triangles_after"] = triangle_counts()
        report["triangles_new"] = {name: report["triangles_after"].get(name) for name in PIECES}
        for key in face.data.shape_keys.key_blocks if face.data.shape_keys else []:
            key.value = 0.0
        bpy.ops.wm.save_as_mainfile(filepath=output_path, compress=True)
        print("FINISH saved", output_path)

        render_states(raw, "after", face, mouth_target)
        thigh = Vector((0.074, -0.06, top - STOCKING_ROW * height))
        ear_points = world_points(face)[after["ears"]]
        left_ear = Vector(ear_points[ear_points[:, 0] > 0].mean(axis=0))
        choker_front = sum((choker.matrix_world @ vertex.co for vertex in choker.data.vertices), Vector()) \
            / len(choker.data.vertices) + Vector((0.0, -0.02, 0.0))
        targets = [("clip", frame.point(0.0, 0.0, 0.01), (110.0, 250.0), 0.13, False),
                   ("clip profile", frame.point(0.0, 0.0, 0.01), (60.0, 110.0), 0.17, False),
                   ("choker", choker_front, (-60.0, 60.0), 0.15, False),
                   ("ears", left_ear, (-130.0, -50.0), 0.12, True),
                   ("thigh band", thigh, (-180.0, 180.0), 0.32, False)]
        render_review(folder, targets)
        with open(os.path.join(folder, "checks.json"), "w") as handle:
            json.dump(report, handle, indent=1, default=json_value)
        print("FINISH REPORT", json.dumps({key: report[key] for key in ("intersections", "triangles_new")},
                                         default=json_value))
        if "skip-turnaround" not in options:
            for stage, model in (("before", input_path), ("after", output_path)):
                run = subprocess.run(["python3", "-B", os.path.join(TOOLS, "turnaround_check.py"), model,
                                      os.path.join(folder, f"turnaround_{stage}")], capture_output=True, text=True)
                print(run.stdout[-1500:], run.stderr[-1500:])
                path = os.path.join(folder, f"turnaround_{stage}", "turnaround.json")
                if os.path.exists(path):
                    with open(path) as handle:
                        report[f"turnaround_{stage}"] = {
                            view: {"iou": values["iou"], "rows": values["rows (of 1000, skull top to soles)"]}
                            for view, values in json.load(handle).items()}
            with open(os.path.join(folder, "checks.json"), "w") as handle:
                json.dump(report, handle, indent=1, default=json_value)
        run = subprocess.run(["python3", "-B", os.path.abspath(__file__), f"--sheets={folder}"], capture_output=True,
                             text=True)
        print(run.stdout[-800:], run.stderr[-1500:])

    def blender_main():
        """Parse the arguments after `--` and run the build."""
        arguments = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
        options = {}
        for argument in arguments:
            if argument.startswith("--"):
                key, _, value = argument[2:].partition("=")
                options[key] = value
        positional = [argument for argument in arguments if not argument.startswith("--")]
        if len(positional) != 2:
            raise SystemExit("usage: blender -b -P stage4_finish.py -- IN.blend OUT.blend [--review=DIR]")
        build(os.path.abspath(positional[0]), os.path.abspath(positional[1]),
              os.path.abspath(options.get("review", DEFAULT_REVIEW)), options)


# ----------------------------------------------------------------------------------------------------------------
# Review sheets (plain python3: OpenCV)
# ----------------------------------------------------------------------------------------------------------------

def sheets(folder):
    """Compose the review sheets from the raw renders: turnaround and head crops against T1-T5 at matched scale
    (skull top to soles, as stage4_upper.py), the close-ups, and the before/after mouth and ear pairs."""
    import cv2
    import numpy as np
    sys.path.insert(0, os.path.join(PROJECT, "v3"))
    import check_references as references  # shared drawing silhouette and normalisation (read-only reuse)
    raw = os.path.join(folder, "raw")
    with open(os.path.join(folder, "checks.json")) as handle:
        report = json.load(handle)

    def on_backdrop(image, value=(236, 233, 238)):
        """Composite an RGBA render over a pale backdrop."""
        alpha = image[:, :, 3:4].astype(float) / 255.0
        return (image[:, :, :3] * alpha + np.array(value, float) * (1 - alpha)).astype(np.uint8)

    def label(image, text, scale=0.9):
        """Write a caption on an image (top left)."""
        cv2.putText(image, text, (12, 34), cv2.FONT_HERSHEY_SIMPLEX, scale, (255, 255, 255), 5)
        cv2.putText(image, text, (12, 34), cv2.FONT_HERSHEY_SIMPLEX, scale, (30, 30, 160), 2)
        return image

    def fit_width(image, width):
        """Resize to a width, keeping the aspect ratio."""
        return cv2.resize(image, (width, round(image.shape[0] * width / image.shape[1])), interpolation=cv2.INTER_AREA)

    def centred(image, mask, width):
        """Paste on a fixed-width canvas with the figure's legs centred."""
        centre = references.leg_centre(mask)
        canvas = np.full((references.HEIGHT + 1, width) + image.shape[2:], 236 if image.ndim == 3 else 0, image.dtype)
        offset = width // 2 - round(centre)
        source = image[:references.HEIGHT + 1]
        left, right = max(offset, 0), min(offset + source.shape[1], width)
        canvas[:source.shape[0], left:right] = source[:, left - offset:right - offset]
        return canvas

    full_panels, head_panels, width = [], [], 620
    for file_stem, label_text, yaw in VIEWS:
        drawing = cv2.imread(os.path.join(PROJECT, "refs", "final", f"{file_stem}.png"))
        drawing_mask, _ = references.silhouette(drawing)
        top, bottom = references.normaliser(drawing_mask)
        drawing_normal = references.normalise(drawing, top, bottom, cv2.INTER_AREA)
        drawing_mask = references.normalise(drawing_mask.astype(np.uint8), top, bottom, cv2.INTER_NEAREST) > 0
        render = cv2.imread(os.path.join(raw, f"turn_{file_stem}.png"), cv2.IMREAD_UNCHANGED)
        render_mask = render[:, :, 3] > 127
        top, bottom = references.normaliser(render_mask)
        render_normal = references.normalise(on_backdrop(render), top, bottom, cv2.INTER_AREA)
        render_mask = references.normalise(render_mask.astype(np.uint8), top, bottom, cv2.INTER_NEAREST) > 0
        drawing_canvas = centred(drawing_normal, drawing_mask, width)
        render_canvas = centred(render_normal, render_mask, width)
        drawing_silhouette = centred(drawing_mask, drawing_mask, width)
        render_silhouette = centred(render_mask, render_mask, width)
        overlay = np.full_like(drawing_canvas, 255)
        overlay[drawing_silhouette & ~render_silhouette] = (0, 190, 0)
        overlay[render_silhouette & ~drawing_silhouette] = (200, 0, 200)
        overlay[drawing_silhouette & render_silhouette] = (215, 215, 215)
        iou = (drawing_silhouette & render_silhouette).sum() / max((drawing_silhouette | render_silhouette).sum(), 1)
        full_panels.append(np.hstack([label(drawing_canvas.copy(), f"{file_stem} drawing"),
                                      label(render_canvas.copy(), "model (A-pose)"),
                                      label(overlay, f"overlay IoU {iou:.2f}")]))
        rows = slice(0, 300)
        columns = slice(width // 2 - 170, width // 2 + 170)
        head_panels.append(np.hstack([label(drawing_canvas[rows, columns].copy(), file_stem, 0.6),
                                      label(render_canvas[rows, columns].copy(), "model", 0.6)]))
    cv2.imwrite(os.path.join(folder, "turnaround_full.png"), np.vstack([fit_width(panel, 1500) for panel in full_panels]))
    blank = np.full_like(head_panels[0], 236)
    head = np.vstack([np.hstack(head_panels[:3]), np.hstack(head_panels[3:] + [blank])])
    cv2.imwrite(os.path.join(folder, "turnaround_heads.png"), fit_width(head, 2400))

    tiles = []
    number = 1
    while os.path.exists(os.path.join(raw, f"close_{number:02d}.png")):
        with open(os.path.join(raw, f"close_{number:02d}.txt")) as handle:
            caption = handle.read().strip()
        tiles.append(label(on_backdrop(cv2.imread(os.path.join(raw, f"close_{number:02d}.png"), cv2.IMREAD_UNCHANGED)),
                           caption, 0.6))
        number += 1
    rows = [np.hstack([fit_width(tile, 500) for tile in tiles[index:index + 3]]) for index in range(0, len(tiles), 3)]
    cv2.imwrite(os.path.join(folder, "closeups.png"), np.vstack(rows))

    pairs = []
    for stem, caption in (("mouth", "open mouth (Fcl_MTH_A)"), ("ears_side", "ears, side, hair hidden"),
                          ("ears_front", "ears, front, hair hidden")):
        images = [label(on_backdrop(cv2.imread(os.path.join(raw, f"{stem}_{stage}.png"), cv2.IMREAD_UNCHANGED)),
                        f"{caption}: {stage}", 0.6) for stage in ("before", "after")]
        pairs.append(np.hstack([fit_width(image, 600) for image in images]))
    cv2.imwrite(os.path.join(folder, "before_after.png"), np.vstack(pairs))
    heads = [label(on_backdrop(cv2.imread(os.path.join(raw, f"head_{stem}.png"), cv2.IMREAD_UNCHANGED)), stem, 0.6)
             for stem, _, _ in VIEWS]
    drawings = []
    for stem, _, _ in VIEWS:
        drawing = cv2.imread(os.path.join(PROJECT, "v3", "refs", "turnaround", "flat_" + {
            "T1_front": "front", "T2_three-quarter": "q45", "T3_side": "side", "T4_back-three-quarter": "bq135",
            "T5_back": "back"}[stem] + ".png"))
        drawings.append(label(cv2.resize(drawing[0:420, 262:762], (500, 420)), "v3 turnaround", 0.6))
    cv2.imwrite(os.path.join(folder, "heads_vs_turnaround.png"),
                np.vstack([np.hstack([fit_width(image, 420) for image in drawings]),
                           np.hstack([fit_width(image, 420) for image in heads])]))
    for stage in ("before", "after"):
        rows = stocking_rows_below_jacket(folder, stage, report, references)
        if rows:
            report[f"stocking_rows_below_jacket_{stage}"] = rows
    with open(os.path.join(folder, "checks.json"), "w") as handle:
        json.dump(report, handle, indent=1)
    print("SHEETS written to", folder, "materials", len(report.get("materials", {})))


def stocking_rows_below_jacket(folder, stage, report, references):
    """Re-measure the model's skirt hem and stocking top rows from turnaround_check's saved renders with its own
    rule (longest bright run in the leg window), but searching only from 30 rows above the drawings' skirt hem: in
    the side-ish views the white puffer hangs over the leg window and turnaround_check reads it as the skin band."""
    import cv2
    import numpy as np
    turnaround = report.get(f"turnaround_{stage}")
    if not turnaround:
        return None
    start = round(min(values["rows"]["skirt hem"]["drawing"] for values in turnaround.values())) - 30
    rows = {}
    for view, values in turnaround.items():
        base = os.path.join(folder, f"turnaround_{stage}", f"model_{view}")
        mask = cv2.imread(base + "_mask.png", cv2.IMREAD_UNCHANGED)[:, :, 3] > 127
        colour = cv2.imread(base + "_colour.png")
        top, bottom = references.normaliser(mask)
        mask = references.normalise(mask.astype(np.uint8), top, bottom, cv2.INTER_NEAREST) > 0
        colour = references.normalise(colour, top, bottom, cv2.INTER_AREA)
        centre = round(references.leg_centre(mask))
        window = slice(max(centre - 70, 0), centre + 70)
        bright = (colour.max(axis=2) > 170) & mask
        fraction = bright[:, window].sum(axis=1) / np.maximum(mask[:, window].sum(axis=1), 1)
        band = [row for row in range(start, 700) if fraction[row] > 0.5]
        if not band:
            continue
        run = max(np.split(np.array(band), np.nonzero(np.diff(band) > 2)[0] + 1), key=len)
        rows[view] = {"skirt hem": {"drawing": values["rows"]["skirt hem"]["drawing"], "model": int(run[0])},
                      "stocking top": {"drawing": values["rows"]["stocking top"]["drawing"], "model": int(run[-1])}}
    return rows


if __name__ == "__main__":
    if IN_BLENDER:
        blender_main()
    else:
        option = next((argument for argument in sys.argv[1:] if argument.startswith("--sheets=")), None)
        if option is None:
            raise SystemExit("usage: python3 stage4_finish.py --sheets=DIR")
        sheets(os.path.abspath(option.split("=", 1)[1]))
