"""Stage 4, upper garments: the cream button cardigan and the open white hooded puffer that VRoid Studio lacks.

Each garment is one continuous quad shell. A structured grid (a torso tube, two sleeves joined to it at the armholes,
and for the puffer a stand collar that runs into the lowered hood) is relaxed with smoothing while every vertex is held
a set clearance outside the body (the puffer also outside the cardigan). Shaping uses a few smooth profiles per garment
(clearance per row and per sleeve ring, puff bands, front-edge lines), never per-vertex edits. Trims (neck band,
placket, buttons, zip tapes, snaps, pocket welts) are separate pieces seated 1 mm above the shell; they take the
shell's weights, the shells take smoothed weights from the body. Materials are MToon with palette colours.

Run (build, checks, save):
  blender -b --python-exit-code 1 -P v3/tools/stage4_upper.py -- IN.blend OUT.blend [--review=DIR]
Run (review renders, on the built file):
  blender -b OUT.blend --python-exit-code 1 -P v3/tools/stage4_upper.py -- --render=DIR
Run (review sheets; plain python3 with OpenCV):
  python3 v3/tools/stage4_upper.py --sheets=DIR
"""
import json
import math
import os
import random
import sys

sys.dont_write_bytecode = True  # imported helpers must not leave __pycache__ folders in the project
PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_REVIEW = os.path.join(PROJECT, "v3", "review", "s4_upper")
with open(os.path.join(PROJECT, "v3", "refs", "palette.json")) as palette_file:
    PALETTE = json.load(palette_file)

# measured body yaw per drawing (v3/refs/consistency.md); the review cameras use these, not the labels
VIEWS = [("T1_front", "front", -1.0), ("T2_three-quarter", "three-quarter", -44.1), ("T3_side", "side", -89.2),
         ("T4_back-three-quarter", "back three-quarter", -126.7), ("T5_back", "back", -178.5)]
POSES = ["rest", "apose", "arms_down_60", "arms_forward", "elbows_bent_90", "spine_forward_20"]

try:
    import bpy
    import bmesh
    import numpy
    from mathutils import Matrix, Vector, interpolate, kdtree
    from mathutils.bvhtree import BVHTree
    IN_BLENDER = True
except ImportError:
    IN_BLENDER = False


# ----------------------------------------------------------------------------------------------------------------
# Garment specifications (all numbers in metres, world space, rest pose: T-pose, character faces -Y, her left is +X)
# ----------------------------------------------------------------------------------------------------------------

CARDIGAN = {
    "name": "Cardigan",
    "columns": 40, "first_angle": -90.0, "closed_front": True,
    # rows 0..hole_top: hem band (0-1), V point (4), armpit (5), shoulder line (9). The hem is at T1's 33.9 % of the
    # figure height (1.1 % of camisole shows above the skirt)
    "row_heights": [1.065, 1.089, 1.125, 1.160, 1.195, 1.222, 1.250, 1.280, 1.308, 1.336],
    "open_row": 4, "armpit_row": 5, "hole_top_row": 9, "yoke_rows": 3,
    "hole_center": 10, "hole_half_columns": 4,
    "row_clearance": [0.0055, 0.0055] + [0.006] * 8, "yoke_clearance": 0.006, "neck_clearance": 0.006,
    "neck_height_front": 1.338, "neck_height_back": 1.350,
    # V neck: edge half-width by height from the front turnaround (point at 23.3 % of the figure height, 3.2 % of it
    # either side at 20 %, 4.0 % at 18 %: the V runs nearly straight up to the shoulders). Renders 0.4 % higher and
    # 0.2 % narrower than these numbers (placket and neck band), so they are offset by that; the top stays inside
    # the neck-row columns (wider there folds the mesh)
    "v_neck": {"bottom": 1.2253, "top": 1.342, "top_columns": 7,
               "edge": [(1.2253, 0.0), (1.2606, 0.037), (1.2847, 0.054), (1.3168, 0.064), (1.342, 0.067)]},
    "sleeve_x": [0.150, 0.185, 0.225, 0.265, 0.305, 0.345, 0.385, 0.425, 0.468, 0.487, 0.506],
    "sleeve_clearance": [0.007, 0.007, 0.007, 0.007, 0.0068, 0.0066, 0.0064, 0.0062, 0.006, 0.0055, 0.0055],
    "halve_after_ring": 2, "iterations": 220,
    # five buttons evenly spaced from just below the V point to just above the hem, seated on top of the placket
    "buttons": {"count": 5, "top_gap": 0.010, "bottom_gap": 0.010, "radius": 0.0100, "lift": 0.0026,
                "height": 0.0046, "sides": 12},
    "placket": {"width": 0.026, "crown": 0.0022},
}

PUFFER = {
    "name": "Puffer",
    "columns": 40, "first_angle": -60.0, "closed_front": False,
    "row_heights": [0.885, 0.915, 0.950, 0.975, 1.000, 1.026, 1.051, 1.077, 1.102, 1.128, 1.153, 1.179, 1.204,
                    1.230, 1.268, 1.307, 1.345],
    "armpit_row": 13, "hole_top_row": 16, "yoke_rows": 3,
    "hole_center": 8, "hole_half_columns": 4,
    "row_clearance": [0.027, 0.029, 0.034, 0.030, 0.027, 0.025, 0.024, 0.023, 0.022, 0.022, 0.022, 0.022, 0.022,
                      0.022, 0.022, 0.022, 0.022],
    "yoke_clearance": 0.020, "neck_clearance": 0.020,
    "neck_height_front": 1.336, "neck_height_back": 1.344,
    # front edges (open jacket): x of the edge at a few heights. T1 measures a ~0.13 m gap at the chest (~0.2 m at the
    # hem), but there the padded edge sat under the front locks (|x| 4-8 cm) and pushed them off the chest, so the
    # edges hang open ~0.18 m from the chest up (owner: "reshape the jacket to make space for the hair", 2026-12-10)
    "front_edge": [(0.885, 0.100), (1.000, 0.090), (1.200, 0.090), (1.270, 0.094), (1.335, 0.100)],
    "sleeve_x": [0.180, 0.204, 0.228, 0.252, 0.276, 0.300, 0.324, 0.348, 0.372, 0.396, 0.420, 0.444, 0.468,
                 0.4915, 0.515],
    "sleeve_clearance": [0.022, 0.024, 0.025, 0.025, 0.026, 0.027, 0.027, 0.027, 0.026, 0.025, 0.024, 0.022, 0.020,
                         0.011, 0.011],
    "iterations": 260, "ring_weight": 0.15,
    # quilting: phase of each torso row and sleeve ring inside its puff band (0 = seam); None = no puff
    # T1/T3 seams at 24.6, 30 and 36.5 % of the figure height (rows 12, 9, 5) and a tall bottom puff over the hem
    # band (row 1): 4-row puffs below, 3 at the top. Round 7's even 3-row puffs added a seam at 39 % that cut the
    # drawn bottom puff in two; round 6 had these rows but faint seams and shallower puffs read as a flat panel
    "row_phase": [None, 0, 1 / 4, 2 / 4, 3 / 4, 0, 1 / 4, 2 / 4, 3 / 4, 0, 1 / 3, 2 / 3, 0, None],
    "ring_phase": [0, 1 / 3, 2 / 3, 0, 1 / 3, 2 / 3, 0, 1 / 3, 2 / 3, 0, 1 / 3, 2 / 3, 0, None, None],
    "torso_puff": 0.012, "sleeve_puff": 0.010, "yoke_puff": 0.006,
    # stand collar: low (T1: top at ~17 % of the figure height) and leaning open, more at the front than at the back
    "collar_rows": 3, "collar_height_back": 0.015, "collar_height_front": 0.016,
    "collar_lean_back": 30.0, "collar_lean_front": 50.0,
    # lowered hood (T1-T5): sewn in behind the collar, a thick rolled rim framing the neck and lying over the
    # shoulders (T1: 16.5-24 % of the figure height, out to +-11 %), the padded hood bag over the upper back down to
    # ~27 %. Profiles over the column's share of the way from the centre back (0) to a front end (1); distances are
    # arc lengths down the jacket from the neckline, thicknesses are along the jacket normal
    "hood": {
        "end_column": 1, "end_round": 0.10, "seam": 0.003, "lining": 0.005, "tuck": 0.006,
        "lining_rows": 2, "bag_rows": 5, "rim_width": 0.046,
        # the rolled rim's cross-section: a smooth bell sampled at these fractions of its half-width (round 5's
        # half-circle over 4 rows rose from the lining like a wall and read as a boxy hump with square corners)
        "rim_fractions": (-0.67, -0.33, 0.0, 0.33, 0.67, 1.0),
        "rim_distance": [(0.0, 0.030), (0.35, 0.040), (0.5, 0.048), (0.65, 0.056), (0.8, 0.072), (0.9, 0.105),
                         (1.0, 0.145)],
        # an even, soft roll: round 6's 3.4 cm over the shoulders stood up as pointed lumps that poked through the
        # hair, and round 5's 3.6 cm at the centre back opened holes in it; the bell profile keeps it reading
        "rim_height": [(0.0, 0.024), (0.45, 0.025), (0.7, 0.024), (0.9, 0.022), (1.0, 0.020)],
        "bag_length": [(0.0, 0.125), (0.25, 0.115), (0.42, 0.075), (0.55, 0.020), (1.0, 0.015)],
        "bag_thickness": [(0.0, 0.030), (0.30, 0.026), (0.50, 0.010), (1.0, 0.008)],
    },
}

FOLD_PUFFER_EDGE = {"lip_out": 0.004, "lip_in": 0.007, "depth": 0.014, "width": 0.030}
FOLD_PUFFER_CUFF = {"lip_out": 0.003, "lip_in": 0.003, "depth": 0.005, "width": 0.018}
FOLD_CARDIGAN = {"lip_out": 0.0015, "lip_in": 0.0015, "depth": 0.0025, "width": 0.012}

# "disc" spans the whole square: only discs (buttons, snaps) use it, and their materials carry their own image or none
PUFFER_LAYOUT = {"torso": (0.0, 0.0, 1.0, 0.45), "sleeve_L": (0.0, 0.45, 0.5, 0.80),
                 "sleeve_R": (0.5, 0.45, 1.0, 0.80), "collar": (0.0, 0.80, 1.0, 0.88),
                 "hood": (0.0, 0.88, 1.0, 0.97), "plain": (0.0, 0.975, 0.5, 1.0), "welt": (0.5, 0.975, 1.0, 1.0),
                 "disc": (0.0, 0.0, 1.0, 1.0)}
ZIP_TOOTH_PERIOD = 0.004  # m along the zip per tooth (the teeth strip's texture repeats once per tooth)
CARDIGAN_LAYOUT = {"torso": (0.0, 0.0, 1.0, 0.50), "sleeve_L": (0.0, 0.50, 0.5, 0.88),
                   "sleeve_R": (0.5, 0.50, 1.0, 0.88), "band": (0.0, 0.88, 1.0, 0.98),
                   "plain": (0.0, 0.985, 1.0, 1.0), "disc": (0.0, 0.0, 1.0, 1.0)}
NECKLINE_SLOPE = 0.12  # metres per radian: the steepest change of neckline radius around the neck (see place_neckline)

LOCK_FREE, LOCK_Z, LOCK_X, LOCK_XZ, LOCK_FIXED = 0, 1, 2, 3, 4


def colour(name, tone="base"):
    """Palette colour as an sRGB 0-1 tuple (tone: base, shade or highlight)."""
    entry = PALETTE[name]
    values = entry[tone] if isinstance(entry, dict) else entry
    return tuple(channel / 255.0 for channel in values)


def interpolate_profile(points, value):
    """Piecewise-linear lookup in a sorted list of (key, result) pairs, clamped at both ends."""
    if value <= points[0][0]:
        return points[0][1]
    for (first_key, first_result), (second_key, second_result) in zip(points, points[1:]):
        if value <= second_key:
            fraction = (value - first_key) / (second_key - first_key)
            return first_result + fraction * (second_result - first_result)
    return points[-1][1]


if IN_BLENDER:

    # ------------------------------------------------------------------------------------------------------------
    # Surfaces: BVH trees in world space for clearance and projection
    # ------------------------------------------------------------------------------------------------------------

    class Surface:
        """A world-space triangle surface with a BVH tree, used to hold garments outside the body and to project
        trims and weights onto it."""

        def __init__(self, points, polygons):
            """Build the tree from world-space points and polygons (lists of point indices)."""
            self.points = [Vector(point) for point in points]
            self.polygons = [tuple(polygon) for polygon in polygons]
            self.tree = BVHTree.FromPolygons(self.points, self.polygons)

        def signed_distance(self, point, limit=1.0):
            """Return (signed distance, push direction, nearest location, polygon index); negative inside."""
            location, normal, index, _ = self.tree.find_nearest(point, limit)
            if location is None:
                return None
            offset = point - location
            if offset.dot(normal) < 0.0:
                return -offset.length, normal, location, index
            direction = offset.normalized() if offset.length > 1e-9 else normal
            return offset.length, direction, location, index

        def nearest(self, point, limit=1.0):
            """Return (location, normal, polygon index) of the nearest surface point."""
            location, normal, index, _ = self.tree.find_nearest(point, limit)
            return location, normal, index

    def object_surface(objects, evaluated=False):
        """Surface over one or more mesh objects in world space (evaluated = with modifiers such as the armature,
        outline modifiers switched off first)."""
        points, polygons = [], []
        depsgraph = bpy.context.evaluated_depsgraph_get() if evaluated else None
        for obj in objects:
            mesh = obj.evaluated_get(depsgraph).to_mesh() if evaluated else obj.data
            offset = len(points)
            matrix = obj.matrix_world
            points.extend(matrix @ vertex.co for vertex in mesh.vertices)
            polygons.extend([offset + index for index in polygon.vertices] for polygon in mesh.polygons)
            if evaluated:
                obj.evaluated_get(depsgraph).to_mesh_clear()
        return Surface(points, polygons)

    def body_section(body_points, height, arm_limit):
        """Half-width, front depth and back depth of the body at one height, from vertices within 8 mm of it and
        nearer the centre than arm_limit (so the arms do not count)."""
        selection = body_points[(numpy.abs(body_points[:, 2] - height) < 0.008)
                                & (numpy.abs(body_points[:, 0]) < arm_limit)]
        if len(selection) == 0:
            return 0.05, 0.05, 0.05
        return (float(numpy.abs(selection[:, 0]).max()), float(-selection[:, 1].min()),
                float(selection[:, 1].max()))

    # ------------------------------------------------------------------------------------------------------------
    # Working mesh
    # ------------------------------------------------------------------------------------------------------------

    class GarmentMesh:
        """Growing vertex and face lists with per-vertex fitting data and per-face material and UVs: the working
        form of one garment before it becomes a Blender object."""

        def __init__(self, name, layout):
            """Start an empty garment with a UV layout (island name -> u0, v0, u1, v1)."""
            self.name = name
            self.layout = layout
            self.points, self.lock, self.clearance, self.part = [], [], [], []
            self.partner = []  # vertex -> mirror vertex (x -> -x), recorded while the geometry is symmetric
            self.targets = {}  # vertex -> locked coordinates (x, z) for LOCK_XZ vertices
            self.faces, self.face_material, self.face_uvs = [], [], []
            self.phase = {}  # vertex -> puff phase
            self.hanging = set()  # torso vertices below the armpit (rows that may hang straight)
            self.pieces = []  # trims: dict(name, vertices, base vertices)

        def add_point(self, point, lock=LOCK_FREE, clearance=0.0, part="torso"):
            """Add one vertex and return its index."""
            self.points.append(Vector(point))
            self.partner.append(-1)
            self.lock.append(lock)
            self.clearance.append(clearance)
            self.part.append(part)
            return len(self.points) - 1

        def add_face(self, vertices, material, island, local_uvs):
            """Add one face with its material slot and corner UVs (local 0-1 coordinates inside an island)."""
            u0, v0, u1, v1 = self.layout[island]
            self.faces.append(tuple(vertices))
            self.face_material.append(material)
            self.face_uvs.append([(u0 + (u1 - u0) * u, v0 + (v1 - v0) * v) for u, v in local_uvs])

        def edges(self, face_limit=None):
            """Unique vertex pairs of the faces (optionally only the first face_limit faces) as a numpy array."""
            pairs = set()
            for face in self.faces[:face_limit]:
                for index in range(len(face)):
                    first, second = face[index], face[(index + 1) % len(face)]
                    pairs.add((min(first, second), max(first, second)))
            return numpy.array(sorted(pairs), dtype=numpy.int64)

        def normals(self, face_limit=None):
            """Area-weighted vertex normals of the current positions (zero for vertices without faces)."""
            result = [Vector((0.0, 0.0, 0.0)) for _ in self.points]
            for face in self.faces[:face_limit]:
                corners = [self.points[index] for index in face]
                normal = Vector((0.0, 0.0, 0.0))
                for index in range(len(corners)):  # Newell's method, area weighted
                    current, following = corners[index], corners[(index + 1) % len(corners)]
                    normal += Vector(((current.y - following.y) * (current.z + following.z),
                                      (current.z - following.z) * (current.x + following.x),
                                      (current.x - following.x) * (current.y + following.y)))
                for index in face:
                    result[index] += normal
            result = [normal.normalized() if normal.length > 1e-12 else normal for normal in result]
            outward = sum(normal.dot(point - Vector((0.0, 0.0, point.z)))
                          for normal, point, part in zip(result, self.points, self.part) if part == "torso")
            return [-normal for normal in result] if outward < 0 else result

    # ------------------------------------------------------------------------------------------------------------
    # Shell construction: torso grid with armholes, sleeves joined to the armhole loops
    # ------------------------------------------------------------------------------------------------------------

    def superellipse(angle, half_width, front, back, exponent=2.5):
        """Point (x, y) on a rounded-rectangle ring with separate front and back depths (angle 0 = +X, 90 = back)."""
        cosine, sine = math.cos(angle), math.sin(angle)
        x = half_width * math.copysign(abs(cosine) ** (2.0 / exponent), cosine)
        depth = back if sine > 0 else front
        return x, depth * math.copysign(abs(sine) ** (2.0 / exponent), sine)

    def build_shell(spec, garment, body_points, rig_points):
        """Create the torso grid and both sleeves of one garment with initial positions, locks and clearances.

        Returns a dict of grid lookups (torso vertex keys, sleeve rings, neck row, front edges) for later steps."""
        columns, heights = spec["columns"], spec["row_heights"]
        armpit, hole_top, yoke = spec["armpit_row"], spec["hole_top_row"], spec["yoke_rows"]
        rows = hole_top + 1 + yoke
        neck_row = rows - 1
        step = (360.0 if spec["closed_front"] else 360.0 - 2 * (spec["first_angle"] + 90.0)) / columns
        angles = [math.radians(spec["first_angle"] + step * column) for column in range(columns + 1)]
        open_row = spec.get("open_row", -1)
        v_neck = spec.get("v_neck")
        holes = []
        for center in (spec["hole_center"], columns - spec["hole_center"]):
            holes.append((center - spec["hole_half_columns"], center + spec["hole_half_columns"]))

        def v_edge(row):
            """V-neck edge (half-width, height) at a row: heights spread evenly from the V point to the neckline."""
            fraction = (row - open_row) / float(neck_row - open_row)
            height = v_neck["bottom"] + fraction * (v_neck["top"] - v_neck["bottom"])
            return interpolate_profile(v_neck["edge"], height), height

        def eaten(row):
            """Columns removed on each side at a row above the V point (0 below it)."""
            if not v_neck or row <= open_row:
                return 0
            fraction = (row - open_row) / float(neck_row - open_row)  # even: at most one more column per row
            return int(round(fraction * v_neck["top_columns"]))

        def exists(row, column):
            """True when the torso grid has a vertex at (row, column)."""
            if spec["closed_front"] and row <= open_row and column == columns:
                return True  # alias of column 0
            if not (eaten(row) <= column <= columns - eaten(row)):
                return False
            for first, last in holes:
                if armpit < row < hole_top and first < column < last:
                    return False
            return True

        def key(row, column):
            """Canonical grid key: the closed front shares column 0 and the last column below the V point."""
            if spec["closed_front"] and row <= open_row and column == columns:
                return (row, 0)
            return (row, column)

        # initial ring shapes from body sections (rows up to the shoulder line), then the yoke rows to the neck
        sections = []
        for row in range(hole_top + 1):
            height = heights[row]
            half_width, front, back = body_section(body_points, min(height, 1.21), 0.2)
            if row >= armpit:  # rows across the armholes: widen toward the shoulder point
                fraction = (row - armpit) / float(max(hole_top - armpit, 1))
                half_width = half_width + fraction * (0.155 - half_width)
            sections.append((height, half_width, front, back))
        neck_half, neck_front, neck_back = 0.050, 0.035, 0.065  # neck base: half-width, front and back depth
        grid = {}
        for row in range(rows):
            for column in range(columns + 1):
                if not exists(row, column) or key(row, column) in grid:
                    continue
                angle = angles[column]
                if row <= hole_top:
                    height, half_width, front, back = sections[row]
                    clearance = spec["row_clearance"][row]
                    margin = 0.012 + clearance
                    x, y = superellipse(angle, half_width + margin, front + margin, back + margin)
                    point = Vector((x, y, height))
                    lock = LOCK_Z if row <= armpit else LOCK_FREE
                else:
                    fraction = (row - hole_top) / float(yoke)
                    height, half_width, front, back = sections[hole_top]
                    clearance = spec["yoke_clearance"] if row < neck_row else spec["neck_clearance"]
                    margin = 0.010 + clearance
                    neck_height = neck_height_at(spec, angle)
                    x, y = superellipse(angle, half_width + (neck_half - half_width) * fraction + margin,
                                        front + (neck_front - front) * fraction + margin,
                                        back + (neck_back - back) * fraction + margin)
                    point = Vector((x, y, height + (neck_height - height) * fraction))
                    lock = LOCK_Z if row == neck_row else LOCK_FREE
                index = garment.add_point(point, lock, clearance, "torso")
                grid[key(row, column)] = index
                if row < armpit:
                    garment.hanging.add(index)
        # V-neck edges (cardigan) and front edges (puffer): x and z follow a design line, y is fitted
        edges = {"left": [], "right": []}
        if v_neck:
            for row in range(open_row, rows):
                x, height = v_edge(row)
                for side, column, sign in (("left", eaten(row), 1.0), ("right", columns - eaten(row), -1.0)):
                    index = grid[key(row, column)]
                    garment.lock[index] = LOCK_XZ
                    garment.targets[index] = (sign * x, height)
                    garment.points[index] = Vector((sign * x, garment.points[index].y, height))
                    if not edges[side] or edges[side][-1] != index:
                        edges[side].append(index)
        if "front_edge" in spec:
            # near the top the edge rises evenly from 3 cm below the front neckline to it (the upper torso rows
            # pass the front neck height, which would leave the edge's last rows in a flat shelf)
            neck_front_height = spec["neck_height_front"]
            turn_row = max(row for row in range(hole_top + 1) if heights[row] <= neck_front_height - 0.03)
            for row in range(rows):
                index_left, index_right = grid[(row, 0)], grid[(row, columns)]
                height = garment.points[index_left].z
                if row > turn_row:
                    fraction = (row - turn_row) / float(neck_row - turn_row)
                    height = heights[turn_row] + fraction * (neck_front_height - heights[turn_row])
                x = interpolate_profile(spec["front_edge"], height)
                for index, sign in ((index_left, 1.0), (index_right, -1.0)):
                    garment.lock[index] = LOCK_XZ
                    garment.targets[index] = (sign * x, height)
                    garment.points[index] = Vector((sign * x, garment.points[index].y, height))
                edges["left"].append(index_left)
                edges["right"].append(index_right)
        if "front_edge" in spec:
            respace_open_rows(garment, grid, key, exists, rows, columns, math.radians(step))
        # torso faces
        torso_faces = 0
        for row in range(rows - 1):
            for column in range(columns):
                if any(armpit <= row < hole_top and first <= column < last for first, last in holes):
                    continue
                corners = [(row, column), (row, column + 1), (row + 1, column + 1), (row + 1, column)]
                present = [corner for corner in corners if exists(*corner)]
                if len(present) < 3:
                    continue
                vertices = [grid[key(*corner)] for corner in present]
                uvs = [(corner[1] / float(columns), corner[0] / float(rows - 1)) for corner in present]
                garment.add_face(vertices, 0, "torso", uvs)
                torso_faces += 1
        # armhole loops and sleeves
        rings = {}
        for side, (first, last) in zip(("L", "R"), holes):
            loop = [grid[key(armpit, column)] for column in range(first, last)]
            loop += [grid[key(row, last)] for row in range(armpit, hole_top)]
            loop += [grid[key(hole_top, column)] for column in range(last, first, -1)]
            loop += [grid[key(row, first)] for row in range(hole_top, armpit, -1)]
            if side == "R":  # mirror order of the left loop so ring vertex k of both sleeves are mirror partners
                left = rings["L"][0]
                lookup = {index: grid_key for grid_key, index in grid.items()}
                loop = [grid[key(lookup[index][0], columns - lookup[index][1])] for index in left]
            rings[side] = build_sleeve(spec, garment, side, loop, rig_points)
        if garment_outward(garment) < 0:  # make the raw winding face away from the body
            garment.faces = [tuple(reversed(face)) for face in garment.faces]
            garment.face_uvs = [list(reversed(uvs)) for uvs in garment.face_uvs]
        neck = [grid[key(neck_row, column)] for column in range(columns + 1)
                if exists(neck_row, column) and (column < columns or not spec["closed_front"] or neck_row > open_row)]
        remember_partners(garment)
        return {"grid": grid, "rows": rows, "neck_row": neck_row, "columns": columns, "rings": rings,
                "edges": edges, "exists": exists, "key": key, "torso_faces": torso_faces, "neck": neck,
                "holes": holes, "angles": angles}

    def respace_open_rows(garment, grid, key, exists, rows, columns, step, axis_y=0.015):
        """Where an open garment's front edge sits behind the natural angle of its neighbouring column, the row's
        quads would fold over; in such rows, re-space the interior columns evenly along the row between the two
        edge vertices, dropping natural points that lie in front of an edge."""

        def around(point):
            """Angle around the neck axis, 0 at the centre back, +pi/2 at the left side (+x)."""
            return math.atan2(point.x, point.y - axis_y)

        for row in range(rows):
            if not all(key(row, column) in grid and exists(row, column) for column in range(columns + 1)):
                continue
            indices = [grid[key(row, column)] for column in range(columns + 1)]
            edge_angle = around(garment.points[indices[0]])
            if around(garment.points[indices[1]]) < edge_angle - 0.5 * step:
                continue  # the neighbour is already behind the edge: nothing folds
            kept = [garment.points[index] for index in indices[1:-1]
                    if abs(around(garment.points[index])) < edge_angle - 0.5 * step]
            path = [garment.points[indices[0]]] + kept + [garment.points[indices[-1]]]
            lengths = [0.0]
            for first_point, second_point in zip(path, path[1:]):
                lengths.append(lengths[-1] + (second_point - first_point).length)
            for position, index in enumerate(indices[1:-1], start=1):
                target = lengths[-1] * position / (len(indices) - 1)
                segment = max(0, min(len(path) - 2, numpy.searchsorted(lengths, target) - 1))
                span = max(lengths[segment + 1] - lengths[segment], 1e-9)
                garment.points[index] = path[segment].lerp(path[segment + 1], (target - lengths[segment]) / span)

    def place_neckline(spec, garment, shell, surface, outer_from=None):
        """Pin the neckline row to a designed curve: at an angle around the neck axis, the outermost surface hit
        (within 12 cm) of horizontal rays at and just below the neckline height, plus the neck clearance, so an
        outer garment also clears the top edge of the layer beneath (the lower rays only count polygons from
        outer_from on: the garment underneath, not the shoulder slope). The row's end vertices (front edges or
        V-neck corners) are pinned where the curve reaches their design x, and the other columns are spread
        evenly in angle between them, so the row cannot fold over at its ends. The radius is then widened to a
        slope-limited envelope, so a low neckline does not jog where the neck meets a flat shoulder."""
        axis_y = 0.015
        neck = shell["neck"]

        def ring_point(angle):
            """Neckline point at an angle (radians from +x toward +y), or None if no surface is hit."""
            height = neck_height_at(spec, angle)
            direction = Vector((math.cos(angle), math.sin(angle), 0.0))
            reach = 0.0
            for drop in ((0.0,) if outer_from is None else (0.0, 0.006, 0.012)):
                origin = Vector((0.0, axis_y, height - drop))
                start = origin
                while True:
                    location, _, polygon, _ = surface.tree.ray_cast(start, direction, 0.12 - (start - origin).length)
                    if location is None:
                        break
                    if drop == 0.0 or polygon >= outer_from:
                        reach = max(reach, (location - origin).length)
                    start = location + direction * 1e-4
            if reach == 0.0:
                return None
            return Vector((0.0, axis_y, height)) + direction * (reach + spec["neck_clearance"])

        first = garment.points[neck[0]]
        start_angle = math.atan2(first.y - axis_y, first.x)
        if garment.lock[neck[0]] == LOCK_XZ:
            # search from the centre front toward the side for the design x; if the curve never gets that wide
            # (a slim neck), the end goes where the curve is widest
            widest = -1.0
            for degrees in range(0, 90):
                point = ring_point(math.radians(degrees - 90.0))
                if point is None:
                    continue
                if point.x >= garment.targets[neck[0]][0]:
                    start_angle = math.radians(degrees - 90.0)
                    break
                if point.x > widest:
                    widest, start_angle = point.x, math.radians(degrees - 90.0)
        end_angle = math.pi - start_angle
        angles = [start_angle + (end_angle - start_angle) * position / (len(neck) - 1) for position in range(len(neck))]
        points = [ring_point(angle) for angle in angles]
        # where the neck meets a flat shoulder the reach jumps between neighbouring angles; widen the ring to an
        # envelope that changes by at most NECKLINE_SLOPE per radian (only ever outward, so clearance is kept)
        radii = [None if point is None else (point - Vector((0.0, axis_y, point.z))).length for point in points]
        for position, point in enumerate(points):
            if point is None:
                continue
            envelope = max(radius - NECKLINE_SLOPE * abs(angles[position] - angles[other])
                           for other, radius in enumerate(radii) if radius is not None)
            direction = Vector((math.cos(angles[position]), math.sin(angles[position]), 0.0))
            points[position] = Vector((0.0, axis_y, point.z)) + direction * envelope
        for index, point in zip(neck, points):
            if point is None:
                continue
            if garment.lock[index] == LOCK_XZ:
                design_x, design_z = garment.targets[index]
                point = Vector((math.copysign(min(abs(design_x), abs(point.x)), design_x), point.y, design_z))
            garment.points[index] = point
            garment.lock[index] = LOCK_FIXED

    def garment_outward(garment):
        """Sum over torso faces of (raw winding normal . direction away from the body's vertical axis): positive
        when the faces are wound outward."""
        total = 0.0
        for face in garment.faces:
            if garment.part[face[0]] != "torso":
                continue
            corners = [garment.points[index] for index in face]
            center = sum(corners, Vector()) / len(corners)
            normal = (corners[1] - corners[0]).cross(corners[-1] - corners[0])
            total += normal.dot(Vector((center.x, center.y, 0.0)))
        return total

    def neck_height_at(spec, angle):
        """Neckline height at an angle around the neck: lower at the front, higher at the back."""
        back_weight = (1.0 + math.sin(angle)) / 2.0
        return spec["neck_height_front"] + back_weight * (spec["neck_height_back"] - spec["neck_height_front"])

    def build_sleeve(spec, garment, side, loop, rig_points):
        """Add one sleeve: rings along the arm starting from the armhole loop (ring 0, shared torso vertices).

        Ring 1 starts with the loop's angular layout and later rings blend to even spacing; an optional halving
        ring reduces the vertex count for sleeves that the puffer hides. Returns the list of rings."""
        sign = 1.0 if side == "L" else -1.0
        shoulder, wrist = rig_points[f"{side}_shoulder"], rig_points[f"{side}_wrist"]
        loop_points = [garment.points[index] for index in loop]
        center_y = sum(point.y for point in loop_points) / len(loop_points)
        center_z = sum(point.z for point in loop_points) / len(loop_points)
        loop_angles = [math.atan2(point.z - center_z, point.y - center_y) for point in loop_points]
        for index in range(1, len(loop_angles)):  # unwrap to a monotonic sequence
            while loop_angles[index] - loop_angles[index - 1] > math.pi:
                loop_angles[index] -= 2 * math.pi
            while loop_angles[index] - loop_angles[index - 1] < -math.pi:
                loop_angles[index] += 2 * math.pi
        direction = 1.0 if loop_angles[-1] > loop_angles[0] else -1.0
        count = len(loop)
        rings = [list(loop)]
        first_face = len(garment.faces)
        halve = spec.get("halve_after_ring")
        part = f"sleeve_{side}"
        for ring_index, position in enumerate(spec["sleeve_x"], start=1):
            ring_count = count // 2 if halve is not None and ring_index > halve else count
            fraction = (abs(position) - abs(shoulder.x)) / (abs(wrist.x) - abs(shoulder.x))
            axis = shoulder.lerp(wrist, min(max(fraction, 0.0), 1.0))
            blend = min(1.0, (ring_index - 1) / 2.0)
            ring_center_y = center_y + (axis.y - center_y) * min(1.0, ring_index / 2.0)
            ring_center_z = center_z + (axis.z - center_z) * min(1.0, ring_index / 2.0)
            clearance = spec["sleeve_clearance"][ring_index - 1]
            radius = 0.032 + clearance + 0.008
            ring = []
            for vertex in range(ring_count):
                source = vertex * (count // ring_count)
                even = loop_angles[0] + direction * 2 * math.pi * source / count
                angle = loop_angles[source] + (even - loop_angles[source]) * blend
                point = Vector((sign * position, ring_center_y + radius * math.cos(angle),
                                ring_center_z + radius * math.sin(angle)))
                lock = LOCK_X if ring_index >= 2 else LOCK_FREE
                ring.append(garment.add_point(point, lock, clearance, part))
            previous = rings[-1]
            total = len(spec["sleeve_x"])
            if len(previous) == len(ring):
                for vertex in range(len(ring)):
                    following = (vertex + 1) % len(ring)
                    garment.add_face([previous[vertex], previous[following], ring[following], ring[vertex]], 0,
                                     part, [(vertex / len(ring), (ring_index - 1) / total),
                                            ((vertex + 1) / len(ring), (ring_index - 1) / total),
                                            ((vertex + 1) / len(ring), ring_index / total),
                                            (vertex / len(ring), ring_index / total)])
            else:  # halving ring: a triangle and a quad per pair of edges
                size = len(ring)
                for vertex in range(size):
                    first, middle, last = previous[2 * vertex], previous[2 * vertex + 1], previous[(2 * vertex + 2)
                                                                                                    % len(previous)]
                    low, high = (ring_index - 1) / total, ring_index / total
                    garment.add_face([first, middle, ring[vertex]], 0, part,
                                     [(vertex / size, low), ((vertex + 0.5) / size, low), (vertex / size, high)])
                    garment.add_face([middle, last, ring[(vertex + 1) % size], ring[vertex]], 0, part,
                                     [((vertex + 0.5) / size, low), ((vertex + 1) / size, low),
                                      ((vertex + 1) / size, high), (vertex / size, high)])
            rings.append(ring)
        orient_like_neighbours(garment, first_face)
        return rings

    def orient_like_neighbours(garment, first_face):
        """Reverse the faces added since first_face if they run the wrong way round relative to the faces before
        them (a shared edge must be traversed in opposite directions), so normals agree across the armhole."""
        earlier = set()
        for face in garment.faces[:first_face]:
            for corner in range(len(face)):
                earlier.add((face[corner], face[(corner + 1) % len(face)]))
        same = opposite = 0
        for face in garment.faces[first_face:]:
            for corner in range(len(face)):
                edge = (face[corner], face[(corner + 1) % len(face)])
                same += edge in earlier
                opposite += (edge[1], edge[0]) in earlier
        if same > opposite:
            for position in range(first_face, len(garment.faces)):
                garment.faces[position] = tuple(reversed(garment.faces[position]))
                garment.face_uvs[position] = list(reversed(garment.face_uvs[position]))

    # ------------------------------------------------------------------------------------------------------------
    # Fitting: smoothing plus push-out to the clearance
    # ------------------------------------------------------------------------------------------------------------

    def push_out(garment, positions, surface, indices):
        """Move each listed vertex that is closer to the surface than its clearance out to that clearance, along
        the directions its lock allows. Returns how many vertices moved."""
        moved = 0
        for index in indices:
            lock = garment.lock[index]
            if lock == LOCK_FIXED:
                continue
            point = Vector(positions[index])
            result = surface.signed_distance(point)
            if result is None:
                continue
            distance, direction, _, _ = result
            need = garment.clearance[index] - distance
            if need <= 0.0:
                continue
            allowed = Vector(direction)
            if lock == LOCK_Z:
                allowed.z = 0.0
            elif lock == LOCK_X:
                allowed.x = 0.0
            elif lock == LOCK_XZ:
                allowed.x = allowed.z = 0.0
            denominator = max(allowed.dot(direction), 0.15)
            positions[index] += numpy.array(allowed * (need / denominator))
            moved += 1
        return moved

    def push_out_faces(garment, positions, surface, faces, share=0.7):
        """Hold face centres outside the surface too: where a face's centre is closer than share x the clearance
        of its corners, move the corners out by the shortfall (coarse faces otherwise dip into curved skin
        between vertices that are themselves clear)."""
        moves = numpy.zeros_like(positions)
        for face in faces:
            center = Vector(positions[list(face)].mean(axis=0))
            result = surface.signed_distance(center)
            if result is None:
                continue
            distance, direction, _, _ = result
            need = share * min(garment.clearance[index] for index in face) - distance
            if need > 0.0:
                for index in face:
                    moves[index] += numpy.array(constrained(direction * (need * 2.0 / len(face)),
                                                            garment.lock[index]))
        positions += moves

    def constrained(move, lock):
        """A move with the components a vertex's lock forbids set to zero."""
        move = Vector(move)
        if lock == LOCK_FIXED:
            return Vector((0.0, 0.0, 0.0))
        if lock in (LOCK_Z, LOCK_XZ):
            move.z = 0.0
        if lock in (LOCK_X, LOCK_XZ):
            move.x = 0.0
        return move

    def fit(garment, surface, iterations, face_limit=None, step=0.5, ring_weight=1.0):
        """Relax the garment's vertices like a membrane (smoothing restricted by each vertex's lock) and hold
        them, and their face centres, outside the surface by their clearance after every smoothing step.

        ring_weight < 1 weakens the pull between neighbours in the same horizontal torso row, so rows do not
        shrink like a balloon and the shell hangs straight between supports (a jacket over the waist)."""
        positions = numpy.array([tuple(point) for point in garment.points])
        edges = garment.edges(face_limit)
        faces = garment.faces[:face_limit]
        locks = numpy.array(garment.lock)
        active = sorted(set(edges.ravel().tolist()))
        row_locked = numpy.zeros(len(positions), bool)
        row_locked[list(garment.hanging)] = True
        same_row = row_locked[edges[:, 0]] & row_locked[edges[:, 1]] & (
            numpy.abs(positions[edges[:, 0], 2] - positions[edges[:, 1], 2]) < 0.001)
        weights = numpy.where(same_row, ring_weight, 1.0)
        counts = numpy.zeros(len(positions))
        numpy.add.at(counts, edges[:, 0], weights)
        numpy.add.at(counts, edges[:, 1], weights)
        counts[counts == 0] = 1
        partner = numpy.array(garment.partner, dtype=numpy.int64)
        paired = partner >= 0
        flip = numpy.array([-1.0, 1.0, 1.0])
        push_out(garment, positions, surface, active)
        for iteration in range(iterations):
            sums = numpy.zeros_like(positions)
            numpy.add.at(sums, edges[:, 0], positions[edges[:, 1]] * weights[:, None])
            numpy.add.at(sums, edges[:, 1], positions[edges[:, 0]] * weights[:, None])
            delta = (sums / counts[:, None] - positions) * step
            delta[locks == LOCK_Z, 2] = 0.0
            delta[locks == LOCK_X, 0] = 0.0
            delta[locks == LOCK_XZ, 0] = 0.0
            delta[locks == LOCK_XZ, 2] = 0.0
            delta[locks == LOCK_FIXED] = 0.0
            positions += delta
            push_out(garment, positions, surface, active)
            if iteration % 4 == 3 or iteration == iterations - 1:
                push_out_faces(garment, positions, surface, faces)
                push_out(garment, positions, surface, active)
            # keep the two halves exact mirror images (the construction is symmetric; the fit must stay so)
            positions[paired] = 0.5 * (positions[paired] + positions[partner[paired]] * flip)
        for index in active:
            garment.points[index] = Vector(positions[index])

    def mirror_partners(positions, tolerance=1e-4):
        """For each vertex, the index of the vertex at its mirrored position (x -> -x), or -1 if none."""
        tree = kdtree.KDTree(len(positions))
        for index, point in enumerate(positions):
            tree.insert(Vector(point), index)
        tree.balance()
        result = numpy.full(len(positions), -1, dtype=numpy.int64)
        for index, point in enumerate(positions):
            _, other, distance = tree.find(Vector((-point[0], point[1], point[2])))
            if other is not None and distance < tolerance:
                result[index] = other
        return result

    def remember_partners(garment):
        """Record each new vertex's mirror partner (x -> -x) while the geometry is still exactly symmetric, so
        later symmetry passes do not depend on vertices staying near their mirrored positions."""
        found = mirror_partners(numpy.array([tuple(point) for point in garment.points]))
        for index, other in enumerate(found):
            if garment.partner[index] < 0 and other >= 0:
                garment.partner[index] = int(other)

    def symmetrize(garment, indices):
        """Make the listed vertices exactly mirror-symmetric about x = 0 by averaging each with its recorded
        mirror partner."""
        updated = {}
        for index in indices:
            partner = garment.partner[index]
            if partner < 0:
                continue
            point = garment.points[index]
            other = garment.points[partner]
            updated[index] = (point + Vector((-other.x, other.y, other.z))) / 2.0
        for index, point in updated.items():
            if abs(point.x) < 1e-5:
                point.x = 0.0
            garment.points[index] = point

    # ------------------------------------------------------------------------------------------------------------
    # Puffer details: quilting, collar, hood
    # ------------------------------------------------------------------------------------------------------------

    def puff_rows(phases, row):
        """Rows spanned by the torso puff that contains a row: the gap between the seams (phase 0) around it."""
        below = max(index for index in range(row + 1) if phases[index] == 0)
        above = [index for index in range(row, len(phases)) if phases[index] == 0]
        return (above[0] if above else len(phases)) - below

    def quilt(spec, garment, shell):
        """Displace the puffer shell outward in horizontal puff bands (torso rows, sleeve rings, a broad yoke
        puff), tapering to flat at the zip edges and the armhole seam. A taller torso puff bulges more (in
        proportion to its rows, against 3), as the same fill would: round 8's tall bottom puff read as a flat slab.
        Records each vertex's band phase."""
        normals = garment.normals(shell["face_count"])
        columns, grid = shell["columns"], shell["grid"]
        offsets = {}
        for (row, column), index in grid.items():
            edge_distance = min(column, columns - column)
            taper = min(1.0, edge_distance / 2.0)
            if row < len(spec["row_phase"]):
                phase = spec["row_phase"][row]
                if phase is None:
                    continue
                amount = spec["torso_puff"] * math.sin(math.pi * phase) * puff_rows(spec["row_phase"], row) / 3.0
                garment.phase[index] = phase
            else:  # yoke: one broad puff from the armpit seam to the neck
                fraction = (row - spec["armpit_row"]) / float(shell["neck_row"] - spec["armpit_row"])
                amount = spec["yoke_puff"] * math.sin(math.pi * fraction)
            if index in shell["hole_vertices"]:
                amount = 0.0
            offsets[index] = amount * taper
        for side in ("L", "R"):
            for ring_index, ring in enumerate(shell["rings"][side][1:], start=1):
                phase = spec["ring_phase"][ring_index - 1]
                for index in ring:
                    if phase is None:
                        continue
                    garment.phase[index] = phase
                    offsets[index] = spec["sleeve_puff"] * math.sin(math.pi * phase)
        for index, amount in offsets.items():
            garment.points[index] = garment.points[index] + normals[index] * amount

    def build_collar(spec, garment, shell):
        """Add the stand collar rows above the puffer's neckline: a low band that leans outward from the neckline,
        more at the front than at the back (an open jacket's collar falls open), with the lean growing toward the top
        edge so it rolls slightly open. Returns the collar rows (row 0 = the neckline)."""
        neck = shell["neck"]
        center = Vector((0.0, 0.015, 0.0))
        rows = [neck]
        count = spec["collar_rows"]
        first_face = len(garment.faces)
        for collar_row in range(1, count + 1):
            row = []
            for column, base_index in enumerate(neck):
                base = garment.points[base_index]
                previous = garment.points[rows[-1][column]]
                outward = Vector((base.x - center.x, base.y - center.y, 0.0)).normalized()
                back_weight = min(max(0.0, (base.y + 0.02) / 0.09), 1.0)
                height = spec["collar_height_front"] + back_weight * (spec["collar_height_back"]
                                                                      - spec["collar_height_front"])
                lean = spec["collar_lean_front"] + back_weight * (spec["collar_lean_back"] - spec["collar_lean_front"])
                lean = math.radians(lean) * (0.5 + (collar_row - 0.5) / count)
                step = (Vector((0.0, 0.0, math.cos(lean))) + outward * math.sin(lean)) * (height / count)
                row.append(garment.add_point(previous + step, LOCK_FIXED, 0.010, "collar"))
            previous = rows[-1]
            for column in range(len(row) - 1):
                garment.add_face([previous[column], previous[column + 1], row[column + 1], row[column]], 0, "collar",
                                 [(column / (len(row) - 1), (collar_row - 1) / count),
                                  ((column + 1) / (len(row) - 1), (collar_row - 1) / count),
                                  ((column + 1) / (len(row) - 1), collar_row / count),
                                  (column / (len(row) - 1), collar_row / count)])
            rows.append(row)
        orient_like_neighbours(garment, first_face)
        remember_partners(garment)
        return rows

    def hood_row_count(hood):
        """Rows across the hood: the seam, the lining rows, four rim rows (the inner start is the last lining row),
        the bag rows and the tuck."""
        return 1 + hood["lining_rows"] + len(hood["rim_fractions"]) + hood["bag_rows"] + 1

    def build_hood(spec, garment, shell, collar_rows):
        """Add the lowered hood, sewn into the neckline seam behind the stand collar and running from one front edge
        round the back of the neck to the other. Across each column it lies on the jacket as a thin lining, rises
        into the thick rolled rim (the hood's face opening, framing the neck and lying over the shoulders) and, at
        the back, falls as the padded hood bag over the upper back to a rounded U before it tucks under; the ends
        round off onto the jacket next to its front edges. Points are offset along the jacket normal over foot
        points marched down the jacket from the neckline, sized by smooth profiles over the column's share of the
        way from the centre back (0) to an end (1). Returns the hood rows (row 0 = the seam)."""
        hood = spec["hood"]
        neck = collar_rows[0]
        first = hood["end_column"]
        last = len(neck) - 1 - first
        middle = 0.5 * (first + last)
        grid, key, exists = shell["grid"], shell["key"], shell["exists"]
        normals = garment.normals()

        def foot_path(column):
            """Jacket vertices straight down one column from the neckline to the hem; a column that meets an armhole
            carries on along the top of the sleeve (the hood rim lies out on the shoulder)."""
            path = [neck[column]]
            for row in range(shell["neck_row"] - 1, -1, -1):
                if key(row, column) not in grid or not exists(row, column):
                    break
                path.append(grid[key(row, column)])
            for rings in shell["rings"].values():
                if path[-1] in rings[0]:
                    position = rings[0].index(path[-1])
                    path += [ring[position] for ring in rings[1:] if len(ring) == len(rings[0])]
            return path

        def along(path, distance):
            """Point and smoothed normal at an arc length along a vertex path (clamped to its end)."""
            for position in range(len(path) - 1):
                start, end = garment.points[path[position]], garment.points[path[position + 1]]
                step = (end - start).length
                if distance <= step or position == len(path) - 2:
                    fraction = min(1.0, distance / step) if step > 1e-9 else 0.0
                    normal = normals[path[position]].lerp(normals[path[position + 1]], fraction)
                    return start.lerp(end, fraction), normal.normalized()
                distance -= step
            return garment.points[path[-1]], normals[path[-1]]

        columns = []
        footprint = []
        for column in range(first, last + 1):
            share = abs(column - middle) / (last - middle)
            rim = interpolate_profile(hood["rim_distance"], share)
            height = interpolate_profile(hood["rim_height"], share)
            bag = interpolate_profile(hood["bag_length"], share)
            bag_thickness = interpolate_profile(hood["bag_thickness"], share)
            lining, width = hood["lining"], hood["rim_width"]
            entries = [(0.0, hood["seam"])]
            for step in range(1, hood["lining_rows"] + 1):
                entries.append(((rim - width / 2.0) * step / hood["lining_rows"], lining))
            for fraction in hood["rim_fractions"]:  # the rolled rim: a smooth bell from the lining to the bag
                base = lining + (bag_thickness - lining) * (fraction + 1.0) / 2.0
                bell = 0.5 * (1.0 + math.cos(math.pi * fraction))
                entries.append((rim + fraction * width / 2.0, base + height * bell))
            outer = rim + width / 2.0
            for step in range(1, hood["bag_rows"] + 1):
                part = step / float(hood["bag_rows"])
                fullness = 0.25 + 0.75 * math.sqrt(max(0.0, 1.0 - part ** 2.5))
                entries.append((outer + bag * part, bag_thickness * fullness))
            entries.append((outer + bag + hood["tuck"], hood["seam"]))
            path = foot_path(column)
            length = sum((garment.points[second] - garment.points[first_index]).length
                         for first_index, second in zip(path, path[1:]))
            scale = min(1.0, (length - 0.002) / entries[-1][0])  # short paths (over the shoulder): squeeze evenly
            round_off = math.sin(0.5 * math.pi * min(1.0, (1.0 - share) / hood["end_round"])) ** 0.5
            points = []
            for distance, thickness in entries:
                foot, normal = along(path, distance * scale)
                thickness = hood["seam"] + (thickness - hood["seam"]) * round_off
                points.append(foot + normal * thickness)
            columns.append(points)
            footprint.append((column, along(path, rim * scale)[0], along(path, (outer + bag) * scale)[0], scale))
        print("STAGE4 hood footprint (column: rim centre, bag end, squeeze)",
              "; ".join(f"{column}: ({rim_point.x:.3f} {rim_point.y:.3f} {rim_point.z:.3f}) "
                        f"({end.x:.3f} {end.y:.3f} {end.z:.3f}) {scale:.2f}"
                        for column, rim_point, end, scale in footprint[:len(footprint) // 2 + 1]))
        count = hood_row_count(hood)
        rows = [[garment.add_point(column_points[row], LOCK_FIXED, 0.004, "hood") for column_points in columns]
                for row in range(count)]
        first_face = len(garment.faces)
        width_count = len(columns)
        for row in range(count - 1):
            for column in range(width_count - 1):
                garment.add_face([rows[row][column], rows[row][column + 1], rows[row + 1][column + 1],
                                  rows[row + 1][column]], 0, "hood",
                                 [(column / (width_count - 1), row / (count - 1)),
                                  ((column + 1) / (width_count - 1), row / (count - 1)),
                                  ((column + 1) / (width_count - 1), (row + 1) / (count - 1)),
                                  (column / (width_count - 1), (row + 1) / (count - 1))])
        orient_like_neighbours(garment, first_face)
        if garment_outward_faces(garment, first_face) < 0:
            for position in range(first_face, len(garment.faces)):
                garment.faces[position] = tuple(reversed(garment.faces[position]))
                garment.face_uvs[position] = list(reversed(garment.face_uvs[position]))
        remember_partners(garment)
        return rows

    def garment_outward_faces(garment, first_face):
        """Sum over the faces from first_face on of (raw winding normal . direction away from the neck axis):
        positive when those faces are wound outward (for pieces that share no edge with the shell)."""
        total = 0.0
        for face in garment.faces[first_face:]:
            corners = [garment.points[index] for index in face]
            center = sum(corners, Vector()) / len(corners)
            normal = (corners[1] - corners[0]).cross(corners[-1] - corners[0])
            total += normal.dot(Vector((center.x, center.y - 0.015, max(center.z - 1.30, 0.0))))
        return total

    # ------------------------------------------------------------------------------------------------------------
    # Thick edges: fold the shell boundary back inward
    # ------------------------------------------------------------------------------------------------------------

    def fold_back(garment, chain, closed, sizes, lip_material, lining_material, interior_of, under=None):
        """Turn a boundary chain of the shell into a thick edge: a rounded lip just past the boundary and a lining
        strip back under the shell. interior_of maps a chain vertex to a neighbouring interior vertex, which sets
        which way is outward along the surface; with an `under` surface the lining is made shallower where the
        layer below is close. Returns the new vertex indices."""
        normals = garment.normals()
        count = len(chain)
        lips, linings = [], []
        for position, index in enumerate(chain):
            base = garment.points[index]
            previous = garment.points[chain[(position - 1) % count] if closed or position > 0 else chain[0]]
            following = garment.points[chain[(position + 1) % count] if closed or position < count - 1
                                       else chain[-1]]
            tangent = (following - previous).normalized()
            normal = normals[index]
            outward = tangent.cross(normal).normalized()
            if outward.dot(base - garment.points[interior_of(index)]) < 0:
                outward = -outward
            depth, width = sizes["depth"], sizes["width"]
            lip = base + outward * sizes["lip_out"] - normal * sizes["lip_in"]
            lining = base - normal * depth - outward * width
            for _ in range(8 if under is not None else 0):  # shallower where the layer below is close
                location, _, _ = under.nearest(lining)
                if (lining - location).length >= 0.004 and (base - under.nearest(base)[0]).length > depth + 0.004:
                    break
                depth, width = depth * 0.75, width * 0.75
                lining = base - normal * depth - outward * width
            lips.append(garment.add_point(lip, LOCK_FIXED, 0.002, "fold"))
            linings.append(garment.add_point(lining, LOCK_FIXED, 0.002, "fold"))
        segments = count if closed else count - 1
        first_face = len(garment.faces)
        for position in range(segments):
            following = (position + 1) % count
            u_first, u_second = position / float(segments), (position + 1) / float(segments)
            garment.add_face([chain[position], chain[following], lips[following], lips[position]], lip_material,
                             "plain", [(u_first, 0.2), (u_second, 0.2), (u_second, 0.5), (u_first, 0.5)])
            garment.add_face([lips[position], lips[following], linings[following], linings[position]],
                             lining_material, "plain", [(u_first, 0.5), (u_second, 0.5), (u_second, 0.8),
                                                         (u_first, 0.8)])
        orient_like_neighbours(garment, first_face)
        return lips + linings

    def settle(garment, indices, surface, clearance=None):
        """Push fixed helper vertices (fold lips and linings) out to their clearance (or the given one) from an
        inner surface."""
        positions = numpy.array([tuple(point) for point in garment.points])
        saved = {index: garment.lock[index] for index in indices}
        for index in indices:
            garment.lock[index] = LOCK_FREE
            if clearance is not None:
                garment.clearance[index] = clearance
        push_out(garment, positions, surface, indices)
        for index in indices:
            garment.points[index] = Vector(positions[index])
            garment.lock[index] = saved[index]

    def inward_direction(garment, neighbours, index, boundary):
        """Unit direction from a boundary vertex into the surface: the mean direction to its neighbours that are
        not on the boundary (deterministic, so mirrored vertices get mirrored directions)."""
        total = Vector((0.0, 0.0, 0.0))
        for other in neighbours[index]:
            if other not in boundary and garment.part[other] == garment.part[index]:
                total += (garment.points[other] - garment.points[index]).normalized()
        return total.normalized() if total.length > 1e-9 else total

    def neighbour_lookup(garment):
        """Map each vertex to the set of vertices it shares an edge with."""
        neighbours = [set() for _ in garment.points]
        for face in garment.faces:
            for corner in range(len(face)):
                first, second = face[corner], face[(corner + 1) % len(face)]
                neighbours[first].add(second)
                neighbours[second].add(first)
        return neighbours

    # ------------------------------------------------------------------------------------------------------------
    # Trims: strips along the shell, discs (buttons, snaps)
    # ------------------------------------------------------------------------------------------------------------

    def shell_surface(garment, face_limit):
        """Surface over the garment's shell faces (the first face_limit faces) at their current positions."""
        return Surface(garment.points, [garment.faces[index] for index in range(face_limit)])

    def seat(surface, point, height):
        """Project a point onto a surface and lift it along the surface normal by height; at creases, keep lifting
        until it is at least that height above every nearby face."""
        location, normal, _ = surface.nearest(point)
        result = location + normal * height
        for _ in range(6 if height > 0.0 else 0):
            distance, direction, nearest_location, _ = surface.signed_distance(result)
            if distance >= height - 1e-5:
                break
            result = nearest_location + direction * height
        return result, normal

    def add_strip(garment, surface, path, width, material, island, name, u_start=0.0, inner_side=None,
                  lift=0.0008, crown=0.0016):
        """Add a band trim along a path on the shell: three vertices across (edge, raised middle, edge), each edge
        seated `lift` above the shell. With inner_side (a list of unit vectors per path point) the strip runs from
        the path toward that side; otherwise it is centred on the path. Returns the new piece record."""
        normals = []
        sections = []
        for position, point in enumerate(path):
            seated, normal = seat(surface, point, 0.0)
            previous = path[max(position - 1, 0)]
            following = path[min(position + 1, len(path) - 1)]
            tangent = (following - previous).normalized()
            side = normal.cross(tangent).normalized()
            if inner_side is not None:
                if side.dot(inner_side[position]) < 0:
                    side = -side
                corners = [seated, seated + side * (width / 2.0), seated + side * width]
            else:
                corners = [seated - side * (width / 2.0), seated, seated + side * (width / 2.0)]
            heights = [lift, crown, lift]
            sections.append([seat(surface, corner, height)[0] for corner, height in zip(corners, heights)])
            normals.append(normal)
        vertices, base = [], []
        first_face = len(garment.faces)
        length = u_start
        indices = []
        for position, section in enumerate(sections):
            row = [garment.add_point(corner, LOCK_FIXED, 0.0, "trim") for corner in section]
            indices.append(row)
            vertices.extend(row)
            base.extend([row[0], row[2]])
        for position in range(len(sections) - 1):
            step = (path[position + 1] - path[position]).length
            for column in range(2):
                garment.add_face([indices[position][column], indices[position][column + 1],
                                  indices[position + 1][column + 1], indices[position + 1][column]], material, island,
                                 [(length, column / 2.0), (length, (column + 1) / 2.0),
                                  (length + step, (column + 1) / 2.0), (length + step, column / 2.0)])
            length += step
        orient_piece(garment, first_face, normals[len(normals) // 2])
        piece = {"name": name, "vertices": vertices, "base": base}
        garment.pieces.append(piece)
        return piece

    def orient_piece(garment, first_face, normal):
        """Reverse a trim's faces (those from first_face on) if they face into the shell instead of away from
        it, so its outline shell sits behind it."""
        total = Vector((0.0, 0.0, 0.0))
        for face in garment.faces[first_face:]:
            corners = [garment.points[index] for index in face]
            total += (corners[1] - corners[0]).cross(corners[-1] - corners[0])
        if total.dot(normal) < 0:
            for position in range(first_face, len(garment.faces)):
                garment.faces[position] = tuple(reversed(garment.faces[position]))
                garment.face_uvs[position] = list(reversed(garment.face_uvs[position]))

    def add_disc(garment, surface, center, radius, height, material, name, sides=8, lift=0.0008):
        """Add a domed disc trim (button or snap) seated on the shell at center: a base ring `lift` above the shell
        (above any strip it sits on), a smaller top ring and a raised middle `height` above the shell. UVs are
        radial in the "disc" island (rim at radius 0.5 around the centre), for a material with its own image.
        Returns the piece record."""
        seated, normal = seat(surface, center, 0.0)
        side = normal.cross(Vector((0, 0, 1)))
        if side.length < 1e-6:
            side = normal.cross(Vector((1, 0, 0)))
        side.normalize()
        up = normal.cross(side).normalized()
        base_ring, top_ring, base_uvs, top_uvs = [], [], [], []
        for vertex in range(sides):
            angle = 2 * math.pi * vertex / sides
            offset = side * math.cos(angle) + up * math.sin(angle)
            base_point, _ = seat(surface, seated + offset * radius, lift)
            base_ring.append(garment.add_point(base_point, LOCK_FIXED, 0.0, "trim"))
            top_ring.append(garment.add_point(seated + offset * radius * 0.78 + normal * (lift + (height - lift) * 0.8),
                                              LOCK_FIXED, 0.0, "trim"))
            base_uvs.append((0.5 + 0.5 * math.cos(angle), 0.5 + 0.5 * math.sin(angle)))
            top_uvs.append((0.5 + 0.39 * math.cos(angle), 0.5 + 0.39 * math.sin(angle)))
        middle = garment.add_point(seated + normal * height, LOCK_FIXED, 0.0, "trim")
        first_face = len(garment.faces)
        for vertex in range(sides):
            following = (vertex + 1) % sides
            garment.add_face([base_ring[vertex], base_ring[following], top_ring[following], top_ring[vertex]],
                             material, "disc", [base_uvs[vertex], base_uvs[following], top_uvs[following],
                                                top_uvs[vertex]])
            garment.add_face([top_ring[vertex], top_ring[following], middle], material, "disc",
                             [top_uvs[vertex], top_uvs[following], (0.5, 0.5)])
        orient_piece(garment, first_face, normal)
        piece = {"name": name, "vertices": base_ring + top_ring + [middle], "base": base_ring}
        garment.pieces.append(piece)
        return piece

    def ray_point(surface, x, height, from_front=True):
        """First hit on a surface of a horizontal ray along +Y (from the front) or -Y (from the back) at (x, z)."""
        origin = Vector((x, -1.0 if from_front else 1.0, height))
        direction = Vector((0.0, 1.0 if from_front else -1.0, 0.0))
        location, _, _, _ = surface.tree.ray_cast(origin, direction, 3.0)
        return location

    # ------------------------------------------------------------------------------------------------------------
    # Textures and materials
    # ------------------------------------------------------------------------------------------------------------

    def paint_image(name, size, painter):
        """Create a packed sRGB image of size x size; painter(u, v) returns a greyscale detail array (1 = plain)."""
        coordinates = (numpy.arange(size) + 0.5) / size
        u, v = numpy.meshgrid(coordinates, coordinates)
        detail = numpy.clip(painter(u, v), 0.0, 1.0)
        pixels = numpy.ones((size, size, 4), numpy.float32)
        pixels[:, :, 0] = pixels[:, :, 1] = pixels[:, :, 2] = detail
        image = bpy.data.images.get(name)
        if image is not None:
            bpy.data.images.remove(image)
        image = bpy.data.images.new(name, size, size, alpha=False)
        image.colorspace_settings.name = "sRGB"
        image.pixels.foreach_set(pixels.ravel())
        image.pack()
        return image

    def island_coordinates(layout, island, u, v):
        """Local coordinates (0-1) of texture coordinates inside an island and a mask of pixels inside it."""
        u0, v0, u1, v1 = layout[island]
        inside = (u >= u0) & (u < u1) & (v >= v0) & (v < v1)
        return (u - u0) / (u1 - u0), (v - v0) / (v1 - v0), inside

    def ribs(coordinate, count, depth, sharpness=4):
        """Soft vertical rib grooves: count grooves across a 0-1 coordinate, each darkening by up to depth."""
        return 1.0 - depth * (0.5 + 0.5 * numpy.cos(2 * math.pi * coordinate * count)) ** sharpness

    def gathered(coordinate, count):
        """Gathered elastic: fine grooves of uneven spacing and depth (two rib sets of unrelated counts); one even
        set of broad stripes read as a barcode, a fine even set as knit rib."""
        return ribs(coordinate, count, 0.06, 3) * ribs(coordinate, count * 0.61, 0.04, 2)

    def line(coordinate, positions, width, depth, soft_width=0.0, soft_depth=0.0):
        """Thin dark lines (and an optional soft shadow around them) at the given 0-1 positions."""
        value = numpy.ones_like(coordinate)
        for position in positions:
            distance = numpy.abs(coordinate - position)
            value = numpy.minimum(value, 1.0 - depth * numpy.clip(1.0 - distance / width, 0.0, 1.0))
            if soft_width > 0:
                value = numpy.minimum(value, 1.0 - soft_depth * numpy.clip(1.0 - distance / soft_width, 0.0, 1.0)
                                      ** 2)
        return value

    def cardigan_texture(shell):
        """Rib-knit detail map for the cardigan: 1 cm ribs on the body (running down to the hem, as drawn) and
        sleeves, finer ribs on the cuffs and the neck band and placket strip."""
        sleeve_rings = len(CARDIGAN["sleeve_x"])

        def painter(u, v):
            """Detail value per texel."""
            result = numpy.ones_like(u)
            local_u, local_v, inside = island_coordinates(CARDIGAN_LAYOUT, "torso", u, v)
            torso = ribs(local_u, 72, 0.07)
            torso = torso * (0.985 + 0.015 * local_v)
            result = numpy.where(inside, torso, result)
            for island in ("sleeve_L", "sleeve_R"):
                local_u, local_v, inside = island_coordinates(CARDIGAN_LAYOUT, island, u, v)
                cuff = local_v > (sleeve_rings - 2) / float(sleeve_rings)
                sleeve = numpy.where(cuff, ribs(local_u, 40, 0.08, 2), ribs(local_u, 22, 0.07))
                result = numpy.where(inside, sleeve, result)
            local_u, local_v, inside = island_coordinates(CARDIGAN_LAYOUT, "band", u, v)
            band_value = ribs(local_u, 200, 0.12, 2) * line(local_v, [0.06, 0.94], 0.05, 0.30)  # stitched edges
            result = numpy.where(inside, band_value, result)
            return result

        return paint_image("Cardigan_Knit_Detail", 1024, painter)

    def button_texture():
        """Detail map for the cardigan buttons (radial disc UVs, rim at radius 0.5): a dark outer ring, like the
        drawn outline of O2's buttons, a slightly shaded face and four thread holes."""

        def painter(u, v):
            """Detail value per texel."""
            radius = numpy.hypot(u - 0.5, v - 0.5)
            result = numpy.where(radius > 0.40, 0.18, 0.93 + 0.07 * numpy.clip((0.40 - radius) / 0.2, 0.0, 1.0))
            result = numpy.where((radius > 0.34) & (radius <= 0.40), 0.80, result)  # the raised rim's inner edge
            for hole_u, hole_v in ((0.40, 0.40), (0.60, 0.40), (0.40, 0.60), (0.60, 0.60)):
                result = numpy.where(numpy.hypot(u - hole_u, v - hole_v) < 0.06, 0.20, result)
            return result

        return paint_image("Cardigan_Button_Detail", 128, painter)

    def zip_teeth_texture():
        """Detail map for one half of the open zip, repeated once per tooth along the strip (u along, v across):
        a light tooth with shaded sides, then a dark gap, like the beaded teeth line of O1 and T1."""

        def painter(u, v):
            """Detail value per texel."""
            along = numpy.abs(u - 0.38) / 0.30  # tooth centre at u 0.38, half-length 0.30 of the period
            across = numpy.abs(v - 0.5) / 0.42
            tooth = (along < 1.0) & (across < 1.0)
            shade = 1.0 - 0.25 * numpy.clip(numpy.maximum(along, across) - 0.6, 0.0, 1.0) / 0.4
            return numpy.where(tooth, shade, 0.38)

        return paint_image("Puffer_Teeth_Detail", 64, painter)

    def snap_texture():
        """Detail map for the jacket snaps (radial disc UVs, rim at radius 0.5): a thin dark outer ring and a shaded
        dome with a small centre ring, like O1's press studs."""

        def painter(u, v):
            """Detail value per texel."""
            radius = numpy.hypot(u - 0.5, v - 0.5)
            result = numpy.where(radius > 0.45, 0.50, 0.92 + 0.08 * numpy.clip((0.45 - radius) / 0.3, 0.0, 1.0))
            return numpy.where((radius > 0.10) & (radius < 0.14), 0.78, result)

        return paint_image("Puffer_Snap_Detail", 128, painter)

    def puffer_texture(shell, spec):
        """Detail map for the puffer: stitched seam lines with a soft shadow at every quilting seam (torso rows,
        sleeve rings), gathered ribbing on the hem band and cuffs, a stitch line beside each zip edge, hood panel
        seams and outlined pocket welts. Lines are dark like the drawings' line art."""
        rows = shell["rows"]
        seam_rows = [row / float(rows - 1) for row, phase in enumerate(spec["row_phase"]) if phase == 0]
        ring_count = len(spec["sleeve_x"])
        seam_rings = [(ring + 1) / float(ring_count) for ring, phase in enumerate(spec["ring_phase"]) if phase == 0]
        columns = shell["columns"]

        def painter(u, v):
            """Detail value per texel."""
            result = numpy.ones_like(u)
            local_u, local_v, inside = island_coordinates(PUFFER_LAYOUT, "torso", u, v)
            torso = line(local_v, seam_rows, 0.003, 0.42, 0.012, 0.05)
            torso = numpy.minimum(torso, line(local_u, [1.6 / columns, 1.0 - 1.6 / columns], 0.0015, 0.30))
            band = local_v < 1.0 / (rows - 1)
            torso = numpy.where(band, torso * gathered(local_u, 70), torso)
            result = numpy.where(inside, torso, result)
            for island in ("sleeve_L", "sleeve_R"):
                local_u, local_v, inside = island_coordinates(PUFFER_LAYOUT, island, u, v)
                sleeve = line(local_v, seam_rings, 0.004, 0.55, 0.018, 0.05)
                cuff = local_v > (ring_count - 2) / float(ring_count)
                sleeve = numpy.where(cuff, gathered(local_u, 26), sleeve)
                result = numpy.where(inside, sleeve, result)
            local_u, local_v, inside = island_coordinates(PUFFER_LAYOUT, "collar", u, v)
            result = numpy.where(inside, line(local_v, [0.82], 0.03, 0.30), result)
            local_u, local_v, inside = island_coordinates(PUFFER_LAYOUT, "hood", u, v)
            # centre panel seams on the hood bag (beyond the rim's outer side) and a soft seam where rim meets bag
            rim_inner = spec["hood"]["lining_rows"] / float(hood_row_count(spec["hood"]) - 1)
            rim_outer = (spec["hood"]["lining_rows"] + len(spec["hood"]["rim_fractions"])) / float(
                hood_row_count(spec["hood"]) - 1)
            hood = numpy.where(local_v > rim_outer, line(local_u, [0.43, 0.57], 0.003, 0.45), 1.0)
            hood = numpy.minimum(hood, line(local_v, [rim_inner, rim_outer], 0.012, 0.45))
            result = numpy.where(inside, hood, result)
            # pocket welts: an outlined flap (island u is metres along the welt, v across it)
            local_u, local_v, inside = island_coordinates(PUFFER_LAYOUT, "welt", u, v)
            length = shell["welt_length"]
            welt = numpy.minimum(line(local_v, [0.12, 0.88], 0.09, 0.30),
                                 line(local_u, [0.005, length - 0.005], 0.004, 0.30))
            result = numpy.where(inside & (local_u <= length), welt, result)
            return result

        return paint_image("Puffer_Detail", 1024, painter)

    def make_material(name, palette_name, image=None, toony=0.9, outline=0.0008, double_sided=False):
        """MToon material with the palette's base and shade colours (as factors, multiplied by an optional detail
        texture) and the palette outline colour. Verifies the MToon output node group name."""
        sys.path.insert(0, os.path.join(PROJECT, "parts"))
        import materials  # parts/materials.py: shared MToon helper (read-only reuse)
        existing = bpy.data.materials.get(name)
        if existing is not None:
            bpy.data.materials.remove(existing)
        material = materials.mtoon(name, color=colour(palette_name), image=image,
                                   shade=colour(palette_name, "shade"), toony=toony, shift=-0.05, outline=outline,
                                   outline_color=colour("outline"), double_sided=double_sided)
        extension = material.vrm_addon_extension.mtoon1
        extension.pbr_metallic_roughness.base_color_factor = materials.linear(colour(palette_name))
        toon = extension.extensions.vrmc_materials_mtoon
        toon.outline_lighting_mix_factor = 0.0
        output_name = "VRM Add-on MToon 1.0 Output Revision 1"
        original = bpy.data.node_groups.get(output_name)
        for node in material.node_tree.nodes:
            if node.type == "GROUP" and node.node_tree and node.node_tree.name.startswith(output_name + "."):
                node.node_tree = original
        names = {node.node_tree.name for node in material.node_tree.nodes if node.type == "GROUP" and node.node_tree}
        if output_name not in names:
            raise RuntimeError(f"material {name} has no '{output_name}' node group")
        return material

    # ------------------------------------------------------------------------------------------------------------
    # Blender objects and weights
    # ------------------------------------------------------------------------------------------------------------

    def create_object(garment, materials_list, rig):
        """Turn a working garment into a mesh object parented to the armature, with UVs, materials and normals
        facing out of the body."""
        mesh = bpy.data.meshes.new(garment.name)
        mesh.from_pydata([tuple(point) for point in garment.points], [], [list(face) for face in garment.faces])
        mesh.update()
        for material in materials_list:
            mesh.materials.append(material)
        mesh.polygons.foreach_set("material_index", garment.face_material)
        uv_layer = mesh.uv_layers.new(name="UVMap")
        for polygon, uvs in zip(mesh.polygons, garment.face_uvs):
            for corner, uv in enumerate(uvs):
                uv_layer.data[polygon.loop_start + corner].uv = uv
        mesh.shade_smooth()
        obj = bpy.data.objects.new(garment.name, mesh)
        rig.users_collection[0].objects.link(obj)
        obj.parent = rig
        obj.matrix_parent_inverse = rig.matrix_world.inverted()
        modifier = obj.modifiers.new("Armature", "ARMATURE")
        modifier.object = rig
        modifier.use_vertex_groups = True
        return obj

    def body_weights(body, rig):
        """Per body vertex, the deform weights by bone name (legs mapped to the hips and the head to the neck,
        because a jacket hangs from the hips and does not turn with the head)."""
        bones = {bone.name for bone in rig.data.bones if bone.use_deform}
        remap = {}
        for group in body.vertex_groups:
            name = group.name
            if name not in bones or name.startswith(("J_Sec_Hair", "J_Adj_")) or name == "Root":
                continue
            if any(part in name for part in ("UpperLeg", "LowerLeg", "Foot", "ToeBase")):
                name = "J_Bip_C_Hips"
            elif name == "J_Bip_C_Head":
                name = "J_Bip_C_Neck"
            remap[group.index] = name
        result = []
        for vertex in body.data.vertices:
            weights = {}
            for element in vertex.groups:
                name = remap.get(element.group)
                if name and element.weight > 0:
                    weights[name] = weights.get(name, 0.0) + element.weight
            result.append(weights)
        return result

    def closest_on_polyline(points, point):
        """Closest point to `point` on a polyline given as a list of Vectors."""
        best, best_distance = points[0], float("inf")
        for first, second in zip(points, points[1:]):
            segment = second - first
            fraction = max(0.0, min(1.0, (point - first).dot(segment) / max(segment.length_squared, 1e-12)))
            candidate = first + segment * fraction
            distance = (candidate - point).length
            if distance < best_distance:
                best, best_distance = candidate, distance
        return best

    def transfer_weights(garment, shell_vertices, body_surface, weights_by_vertex, rig_points, neighbours,
                         iterations=12):
        """Weights for shell vertices from the body: each vertex looks toward its skeleton line (spine for the
        torso, collar and hood; the arm for its sleeve), takes the first body point on that line of sight and
        interpolates that polygon's weights. Then the weights are smoothed over the garment, limited to four
        bones and normalised. Returns {vertex: {bone: weight}}."""
        spine = rig_points["spine"]
        result = {}
        for index in shell_vertices:
            point = garment.points[index]
            part = garment.part[index]
            line_points = rig_points["arm_L"] if part == "sleeve_L" else rig_points["arm_R"] if part == "sleeve_R" \
                else spine
            anchor = closest_on_polyline(line_points, point)
            direction = anchor - point
            location, _, polygon_index, _ = body_surface.tree.ray_cast(point, direction.normalized(), direction.length)
            if location is None:
                location, _, polygon_index = body_surface.nearest(point)
            polygon = body_surface.polygons[polygon_index]
            factors = interpolate.poly_3d_calc([body_surface.points[vertex] for vertex in polygon], location)
            weights = {}
            for vertex, factor in zip(polygon, factors):
                for name, weight in weights_by_vertex[vertex].items():
                    weights[name] = weights.get(name, 0.0) + weight * factor
            result[index] = weights
        names = sorted({name for weights in result.values() for name in weights})
        column = {name: position for position, name in enumerate(names)}
        order = sorted(result)
        row = {index: position for position, index in enumerate(order)}
        matrix = numpy.zeros((len(order), len(names)))
        for index, weights in result.items():
            for name, weight in weights.items():
                matrix[row[index], column[name]] = weight
        pairs = numpy.array([(row[index], row[other]) for index in order for other in neighbours[index]
                             if other in row], dtype=numpy.int64)
        counts = numpy.bincount(pairs[:, 0], minlength=len(order)).astype(float)
        counts[counts == 0] = 1
        for _ in range(iterations):
            sums = numpy.zeros_like(matrix)
            numpy.add.at(sums, pairs[:, 0], matrix[pairs[:, 1]])
            matrix = 0.5 * matrix + 0.5 * sums / counts[:, None]
        final = {}
        for index in order:
            values = matrix[row[index]]
            top = numpy.argsort(values)[::-1][:4]
            kept = {names[position]: float(values[position]) for position in top if values[position] > 0.01}
            total = sum(kept.values()) or 1.0
            final[index] = {name: weight / total for name, weight in kept.items()}
        return final

    def weights_from_shell(garment, vertices, surface_faces, shell_weights, fallback):
        """Weights for trim and fold vertices: interpolated from the shell polygon nearest to each vertex."""
        polygons = [garment.faces[index] for index in surface_faces]
        surface = Surface(garment.points, polygons)
        result = {}
        for index in vertices:
            location, _, polygon_index = surface.nearest(garment.points[index])
            polygon = surface.polygons[polygon_index]
            factors = interpolate.poly_3d_calc([garment.points[vertex] for vertex in polygon], location)
            weights = {}
            for vertex, factor in zip(polygon, factors):
                for name, weight in shell_weights.get(vertex, fallback).items():
                    weights[name] = weights.get(name, 0.0) + weight * factor
            total = sum(weights.values()) or 1.0
            result[index] = {name: weight / total for name, weight in weights.items()}
        return result

    def assign_weights(obj, weights):
        """Write {vertex: {bone: weight}} into the object's vertex groups."""
        for index, entries in weights.items():
            for name, weight in entries.items():
                group = obj.vertex_groups.get(name) or obj.vertex_groups.new(name=name)
                group.add([index], weight, "REPLACE")

    # ------------------------------------------------------------------------------------------------------------
    # Rig helpers and test poses
    # ------------------------------------------------------------------------------------------------------------

    def rig_points_of(rig):
        """Skeleton lines in world space: spine polyline, arm polylines, shoulder and wrist joints."""
        bones = rig.data.bones
        matrix = rig.matrix_world

        def head(name):
            """World-space head of a bone."""
            return matrix @ bones[name].head_local

        def tail(name):
            """World-space tail of a bone."""
            return matrix @ bones[name].tail_local

        points = {"spine": [head("J_Bip_C_Hips"), head("J_Bip_C_Spine"), head("J_Bip_C_Chest"),
                            head("J_Bip_C_UpperChest"), head("J_Bip_C_Neck"), tail("J_Bip_C_Neck")]}
        for side in ("L", "R"):
            points[f"{side}_shoulder"] = head(f"J_Bip_{side}_UpperArm")
            points[f"{side}_wrist"] = head(f"J_Bip_{side}_Hand")
            points[f"arm_{side}"] = [head(f"J_Bip_{side}_Shoulder"), head(f"J_Bip_{side}_UpperArm"),
                                     head(f"J_Bip_{side}_LowerArm"), head(f"J_Bip_{side}_Hand")]
        return points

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

    def turn(rig, bone_name, axis, degrees):
        """Rotate a pose bone about its head around an armature-space axis."""
        pose_bone = rig.pose.bones[bone_name]
        bpy.context.view_layer.update()
        current = pose_bone.matrix
        head = current.translation.copy()
        rotation = Matrix.Rotation(math.radians(degrees), 4, Vector(axis))
        pose_bone.matrix = Matrix.Translation(head) @ rotation @ Matrix.Translation(-head) @ current
        bpy.context.view_layer.update()

    def rest_pose(rig):
        """Clear every pose bone back to the rest pose."""
        for pose_bone in rig.pose.bones:
            pose_bone.matrix_basis = Matrix.Identity(4)
        bpy.context.view_layer.update()

    def apply_pose(rig, name):
        """Put the armature in a named test pose (from the rest pose). apose matches the drawings."""
        rest_pose(rig)
        for side, sign in (("L", 1.0), ("R", -1.0)):
            if name == "apose":
                aim(rig, f"J_Bip_{side}_UpperArm", (sign * 0.71, 0.0, -0.71))
            elif name == "arms_down_60":
                aim(rig, f"J_Bip_{side}_UpperArm", (sign * 0.5, 0.0, -0.866))
            elif name == "arms_forward":
                aim(rig, f"J_Bip_{side}_UpperArm", (sign * 0.2, -1.0, 0.0))
            elif name == "elbows_bent_90":
                aim(rig, f"J_Bip_{side}_UpperArm", (sign * 0.71, 0.0, -0.71))
                aim(rig, f"J_Bip_{side}_LowerArm", (0.0, -1.0, 0.0))
        if name == "spine_forward_20":
            for bone_name, degrees in (("J_Bip_C_Spine", 8.0), ("J_Bip_C_Chest", 6.0), ("J_Bip_C_UpperChest", 6.0)):
                turn(rig, bone_name, (1, 0, 0), degrees)

    def outline_modifiers(objects, enabled):
        """Switch the MToon outline (geometry nodes) modifiers of objects on or off for evaluation."""
        for obj in objects:
            for modifier in obj.modifiers:
                if modifier.type == "NODES":
                    modifier.show_viewport = enabled
                    modifier.show_render = enabled

    def overlap_count(first, second):
        """Intersecting polygon pairs between two surfaces: (count, the pairs as (first index, second index))."""
        pairs = first.tree.overlap(second.tree)
        return len(pairs), pairs

    def face_place(garment, face_index):
        """Where a garment face is, for the reports: its main part and the rest-pose height of its centre in cm,
        rounded to 5 cm (for example 'hood@135')."""
        face = garment.faces[face_index]
        parts = [garment.part[index] for index in face]
        part = max(set(parts), key=parts.count)
        height = sum(garment.points[index].z for index in face) / len(face)
        return f"{part}@{int(round(height * 20.0)) * 5}"

    def places(pairs, *locators):
        """Count intersection pairs per place: each locator maps one side's polygon index to a label (or None to
        ignore that side). Returns the six most frequent places."""
        counts = {}
        for pair in pairs:
            label = " x ".join(locator(index) for locator, index in zip(locators, pair) if locator is not None)
            counts[label] = counts.get(label, 0) + 1
        return dict(sorted(counts.items(), key=lambda item: -item[1])[:6])

    # ------------------------------------------------------------------------------------------------------------
    # Garment assembly
    # ------------------------------------------------------------------------------------------------------------

    def build_cardigan(body_surface, body_points, rig_points):
        """Build the cardigan: fitted shell with a V neck, fold-back hem and cuffs, neck band, placket and five
        buttons. Returns (garment, shell lookups)."""
        spec = CARDIGAN
        garment = GarmentMesh(spec["name"], CARDIGAN_LAYOUT)
        shell = build_shell(spec, garment, body_points, rig_points)
        shell["face_count"] = len(garment.faces)
        place_neckline(spec, garment, shell, body_surface)
        fit(garment, body_surface, spec["iterations"])
        symmetrize(garment, list(range(len(garment.points))))
        positions = numpy.array([tuple(point) for point in garment.points])
        push_out(garment, positions, body_surface, range(len(garment.points)))
        garment.points = [Vector(point) for point in positions]
        shell["before_details"] = [point.copy() for point in garment.points]
        neighbours = neighbour_lookup(garment)
        shell_set = set(range(len(garment.points)))

        def interior(index):
            """A neighbour of a boundary vertex that is not on the boundary."""
            candidates = [other for other in neighbours[index] if other in shell_set and other not in boundary]
            return candidates[0] if candidates else next(iter(neighbours[index]))

        grid, columns = shell["grid"], shell["columns"]
        hem = [grid[(0, column)] for column in range(columns)]
        boundary = set(hem)
        for side in ("L", "R"):
            boundary |= set(shell["rings"][side][-1])
        folds = fold_back(garment, hem, True, FOLD_CARDIGAN, 0, 0, interior)
        for side in ("L", "R"):
            folds += fold_back(garment, shell["rings"][side][-1], True, FOLD_CARDIGAN, 0, 0, interior)
        remember_partners(garment)
        settle(garment, folds, body_surface)
        symmetrize(garment, folds)
        shell["fold_faces_end"] = len(garment.faces)
        surface = shell_surface(garment, shell["face_count"])
        # neck band: left V edge up, back neckline, right V edge down
        chain = list(shell["edges"]["left"])
        top = [index for index in shell["neck"] if index not in chain and index not in shell["edges"]["right"]]
        chain += top + list(reversed(shell["edges"]["right"]))
        chain_set = set(chain)
        boundary = chain_set
        inner = [inward_direction(garment, neighbours, index, boundary) for index in chain]
        add_strip(garment, surface, [garment.points[index] for index in chain], 0.022, 0, "band", "neck band",
                  inner_side=inner)
        # placket and buttons down the centre front, from the V point to the hem; the buttons sit on the placket
        bottom, top_height = CARDIGAN["row_heights"][0], CARDIGAN["v_neck"]["bottom"]
        heights = list(numpy.linspace(bottom + 0.001, top_height - 0.002, 9))
        path = [ray_point(surface, 0.0, height) for height in heights]
        placket, buttons = CARDIGAN["placket"], CARDIGAN["buttons"]
        add_strip(garment, surface, path, placket["width"], 0, "band", "placket", u_start=0.7, crown=placket["crown"])
        button_heights = numpy.linspace(top_height - buttons["top_gap"], bottom + buttons["bottom_gap"],
                                        buttons["count"])
        for number, height in enumerate(button_heights, start=1):
            center = ray_point(surface, 0.0, float(height))
            add_disc(garment, surface, center, buttons["radius"], buttons["height"], 1, f"button {number}",
                     sides=buttons["sides"], lift=buttons["lift"])
        shell["button_heights"] = [round(float(height), 4) for height in button_heights]
        return garment, shell

    def build_puffer(body_surface, inner_surface, body_points, rig_points):
        """Build the puffer: shell fitted outside the body and the cardigan, quilted bands, stand collar, lowered
        hood, thick front edges, hem and cuffs, zip tapes, snaps and pocket welts. Returns (garment, shell)."""
        spec = PUFFER
        garment = GarmentMesh(spec["name"], PUFFER_LAYOUT)
        shell = build_shell(spec, garment, body_points, rig_points)
        shell["face_count"] = len(garment.faces)
        hole_vertices = set()
        for side in ("L", "R"):
            hole_vertices |= set(shell["rings"][side][0])
        shell["hole_vertices"] = hole_vertices
        # fit against the body alone: the puffer's clearances (16-42 mm) exceed the cardigan's offset (6 mm plus
        # 1.6 mm trims), and pushing out from the cardigan's open neckline edge shoves vertices sideways
        place_neckline(spec, garment, shell, inner_surface, outer_from=len(body_surface.polygons))
        fit(garment, body_surface, spec["iterations"], ring_weight=spec["ring_weight"])
        symmetrize(garment, list(range(len(garment.points))))
        shell["before_details"] = [point.copy() for point in garment.points]
        quilt(spec, garment, shell)
        positions = numpy.array([tuple(point) for point in garment.points])
        push_out(garment, positions, body_surface, range(len(garment.points)))
        garment.points = [Vector(point) for point in positions]
        symmetrize(garment, list(range(len(garment.points))))
        collar_rows = build_collar(spec, garment, shell)
        shell["collar_rows"] = collar_rows
        hood_rows = build_hood(spec, garment, shell, collar_rows)
        shell["hood_rows"] = hood_rows
        symmetrize(garment, list(range(len(garment.points))))
        shell["shell_faces"] = len(garment.faces)
        neighbours = neighbour_lookup(garment)
        grid, columns, rows = shell["grid"], shell["columns"], shell["rows"]
        left = [row[0] for row in reversed(collar_rows[1:])] + [grid[(row, 0)] for row in range(rows - 1, -1, -1)]
        hem = [grid[(0, column)] for column in range(1, columns)]
        right = [grid[(row, columns)] for row in range(rows)] + [row[-1] for row in collar_rows[1:]]
        chain = left + hem + right
        boundary = set(chain)
        for side in ("L", "R"):
            boundary |= set(shell["rings"][side][-1])

        def interior(index):
            """A neighbour of a boundary vertex that is not on the boundary."""
            candidates = [other for other in neighbours[index] if other not in boundary]
            return candidates[0] if candidates else next(iter(neighbours[index]))

        folds = fold_back(garment, chain, False, FOLD_PUFFER_EDGE, 0, 1, interior, inner_surface)
        for side in ("L", "R"):
            folds += fold_back(garment, shell["rings"][side][-1], True, FOLD_PUFFER_CUFF, 0, 1, interior,
                               inner_surface)
        remember_partners(garment)
        # settle against the closed body (12 mm floor, above the cardigan's 6 mm + 1.6 mm trims): the cardigan's
        # open neck-band edge would shove fold vertices sideways
        settle(garment, folds, body_surface, 0.012)
        symmetrize(garment, folds)
        shell["fold_faces_end"] = len(garment.faces)
        surface = shell_surface(garment, shell["shell_faces"])
        # zip tapes along both front edges (hem to collar top), on the outer face next to the edge
        for side, edge_chain in (("left", left[::-1]), ("right", right)):
            inner = [inward_direction(garment, neighbours, index, boundary) for index in edge_chain]
            edge_points = [garment.points[index] for index in edge_chain]
            add_strip(garment, surface, edge_points, 0.009, 0, "plain", f"zip tape {side}", inner_side=inner,
                      crown=0.0012)
            teeth = [point + direction * 0.0020 for point, direction in zip(edge_points, inner)]
            first_face = len(garment.faces)
            add_strip(garment, surface, teeth, 0.005, 3, "disc", f"zip teeth {side}", lift=0.0013, crown=0.0018)
            for face in range(first_face, len(garment.faces)):  # one texture repeat per tooth
                garment.face_uvs[face] = [(u / ZIP_TOOTH_PERIOD, v) for u, v in garment.face_uvs[face]]
            if side == "left":  # the slider rests at the hem on her left (T1): an outlined tab wider than the teeth
                start = teeth[0] + (teeth[1] - teeth[0]).normalized() * 0.028
                first_face = len(garment.faces)
                add_strip(garment, surface, [start, start.lerp(teeth[0], 0.45), start.lerp(teeth[0], 0.9)], 0.013,
                          4, "disc", "zip pull", lift=0.0030, crown=0.0022)
                pull_length = 0.9 * (start - teeth[0]).length
                for face in range(first_face, len(garment.faces)):  # the snap image's dark ring outlines the tab
                    garment.face_uvs[face] = [(u / pull_length, v) for u, v in garment.face_uvs[face]]
        # snaps (T1/T2): two on each collar tab (9.3 % out at 20.7 % down, 6.8 % out at 22.4 %), one on the hem
        # band, and on her right (the storm-flap side in T1 and O1) one at the waist 0.9 cm in from the front edge
        figure_top = float(body_points[:, 2].max())  # skull top; the soles are at 0
        snap_radius = 0.0065
        for sign, side in ((1.0, "left"), (-1.0, "right")):
            for number, (out, down) in enumerate(((0.093, 0.207), (0.068, 0.224)), start=1):
                add_disc(garment, surface, ray_point(surface, sign * out * figure_top, figure_top * (1.0 - down)),
                         0.0072, 0.0019, 4, f"tab snap {number} {side}", lift=0.0014)
            edge_column = 0 if sign > 0 else columns
            inward_column = 2 if sign > 0 else columns - 2
            waist_row = min(range(rows), key=lambda row: abs(garment.points[grid[(row, edge_column)]].z - 1.066))
            snaps = [("hem", 0, 0.5, 0.024)] + ([("waist", waist_row, 0.0, 0.009)] if sign < 0 else [])
            for name, row, blend, inset in snaps:
                base = garment.points[grid[(row, edge_column)]]
                inward = (garment.points[grid[(row, inward_column)]] - base).normalized()
                point = base.lerp(garment.points[grid[(row + 1, edge_column)]], blend) + inward * inset
                add_disc(garment, surface, point, snap_radius, 0.0019, 4, f"{name} snap {side}")
            # slanted welt pocket on the front panel (T1: top end toward the centre front)
            top, bottom = Vector((sign * 0.118, 0, 1.081)), Vector((sign * 0.164, 0, 0.984))  # top clear of the waist snap
            path = []
            for fraction in numpy.linspace(0.0, 1.0, 13):  # dense: straight spans sank under the puffs
                guide = top.lerp(bottom, float(fraction))
                path.append(ray_point(surface, guide.x, guide.z))
            add_strip(garment, surface, path, 0.018, 0, "welt", f"pocket welt {side}", crown=0.0028)
            shell["welt_length"] = sum((second - first).length for first, second in zip(path, path[1:]))
        return garment, shell

    def finish_object(garment, shell, materials_list, rig, body_surface, weights_by_vertex, rig_points, smoothing):
        """Create the Blender object for a garment and give it weights: body to shell (smoothing passes: few for a
        close layer that must follow the body, more for a bulky one that should move rigidly), the jacket under it
        to the hood (a layer lying on the jacket must move with it, also where it lies on the sleeve top), shell to
        folds and trims."""
        obj = create_object(garment, materials_list, rig)
        neighbours = neighbour_lookup(garment)
        shell_face_count = shell.get("shell_faces", shell["face_count"])
        hood_vertices = sorted(index for index, part in enumerate(garment.part) if part == "hood")
        shell_vertices = sorted({vertex for face in garment.faces[:shell_face_count] for vertex in face}
                                - set(hood_vertices))
        shell_weights = transfer_weights(garment, shell_vertices, body_surface, weights_by_vertex, rig_points,
                                         neighbours, smoothing)
        fallback = {"J_Bip_C_Chest": 1.0}
        shell_weights.update(weights_from_shell(garment, hood_vertices, range(shell["face_count"]), shell_weights,
                                                fallback))
        others = [index for index in range(len(garment.points)) if index not in shell_weights]
        other_weights = weights_from_shell(garment, others, range(shell_face_count), shell_weights, fallback)
        assign_weights(obj, shell_weights)
        assign_weights(obj, other_weights)
        return obj

    # ------------------------------------------------------------------------------------------------------------
    # Checks
    # ------------------------------------------------------------------------------------------------------------

    def roughness(points, faces):
        """Roughness percentiles (p90, p99) as in v3/tools/measure_mesh.py: |(vertex - neighbour average) . normal|
        / mean edge length, interior vertices with at least three neighbours."""
        work = bmesh.new()
        lookup = [work.verts.new(point) for point in points]
        for face in faces:
            try:
                work.faces.new([lookup[index] for index in face])
            except ValueError:
                pass
        work.normal_update()
        values = []
        for vertex in work.verts:
            neighbours = [edge.other_vert(vertex).co for edge in vertex.link_edges]
            if len(neighbours) < 3 or vertex.is_boundary or not vertex.link_faces:
                continue
            average = sum(neighbours, vertex.co * 0) / len(neighbours)
            edge_length = sum((point - vertex.co).length for point in neighbours) / len(neighbours)
            if edge_length > 0:
                values.append(abs((vertex.co - average).dot(vertex.normal)) / edge_length)
        work.free()
        return (round(float(numpy.percentile(values, 90)), 4), round(float(numpy.percentile(values, 99)), 4)) \
            if values else (0.0, 0.0)

    def run_checks(rig, body, face, garments):
        """Budget, attachment, symmetry, smoothness and intersections (rest pose and four test poses)."""
        report = {"triangles": {}, "attachment_mm": {}, "smoothness": {}, "symmetry_mm": {}, "intersections": {}}
        for name, (obj, garment, shell) in garments.items():
            obj.data.calc_loop_triangles()
            report["triangles"][name] = len(obj.data.loop_triangles)
            shell_faces = shell.get("shell_faces", shell["face_count"])
            surface = Surface(garment.points, [garment.faces[index] for index in range(shell_faces)])
            pieces = {}
            for piece in garment.pieces:
                gaps = [surface.signed_distance(garment.points[index])[0] * 1000.0 for index in piece["base"]]
                tops = [abs(surface.signed_distance(garment.points[index])[0]) * 1000.0 for index in piece["vertices"]]
                pieces[piece["name"]] = {"base_max": round(max(gaps), 2), "base_min": round(min(gaps), 2),
                                         "any_vertex_max": round(max(tops), 2)}
            report["attachment_mm"][name] = pieces
            torso_faces = [garment.faces[index] for index in range(shell["face_count"])]
            report["smoothness"][name] = {
                "shell_fitted_p90_p99": roughness(shell["before_details"], torso_faces),
                "shell_final_p90_p99": roughness(garment.points, [garment.faces[index] for index in range(shell_faces)]),
                "object_p90_p99": roughness(garment.points, garment.faces)}
            tree = kdtree.KDTree(len(garment.points))
            for index, point in enumerate(garment.points):
                tree.insert(point, index)
            tree.balance()
            gaps = [tree.find(Vector((-point.x, point.y, point.z)))[2] for point in garment.points]
            parts = sorted({garment.part[index] for index, gap in enumerate(gaps) if gap > 0.002})
            worst = sorted(range(len(gaps)), key=lambda index: -gaps[index])[:4]
            report["symmetry_mm"][name] = {
                "max": round(max(gaps) * 1000.0, 3), "parts over 2 mm": parts,
                "worst": [f"{garment.part[index]} {tuple(round(value, 3) for value in garment.points[index])} "
                          f"{gaps[index] * 1000.0:.1f}" for index in worst if gaps[index] > 0.002]}
        objects = [body, face] + [entry[0] for entry in garments.values()]
        outline_modifiers(objects, False)
        (cardigan, cardigan_garment, _), (puffer, puffer_garment, _) = garments["Cardigan"], garments["Puffer"]
        for pose in POSES:
            apply_pose(rig, pose)
            body_surface = object_surface([body, face], evaluated=True)
            cardigan_surface = object_surface([cardigan], evaluated=True)
            puffer_surface = object_surface([puffer], evaluated=True)
            body_cardigan, body_cardigan_pairs = overlap_count(body_surface, cardigan_surface)
            cardigan_puffer, cardigan_puffer_pairs = overlap_count(cardigan_surface, puffer_surface)
            body_puffer, body_puffer_pairs = overlap_count(body_surface, puffer_surface)
            on_cardigan = lambda index: face_place(cardigan_garment, index)  # noqa: E731 (short locators)
            on_puffer = lambda index: face_place(puffer_garment, index)  # noqa: E731
            report["intersections"][pose] = {
                "body-cardigan": body_cardigan, "cardigan-puffer": cardigan_puffer, "body-puffer": body_puffer,
                "where": {"body-cardigan": places(body_cardigan_pairs, None, on_cardigan),
                          "cardigan-puffer": places(cardigan_puffer_pairs, on_cardigan, on_puffer),
                          "body-puffer": places(body_puffer_pairs, None, on_puffer)}}
        rest_pose(rig)
        outline_modifiers(objects, True)
        report["triangles"]["total"] = sum(report["triangles"].values())
        return report

    # ------------------------------------------------------------------------------------------------------------
    # Build entry point
    # ------------------------------------------------------------------------------------------------------------

    def build(input_path, output_path, review_folder):
        """Open the base, add both garments, run the checks, save the result and write checks.json."""
        if os.path.abspath(bpy.data.filepath or "") != os.path.abspath(input_path):
            bpy.ops.wm.open_mainfile(filepath=input_path)
        rig = bpy.data.objects["Armature"]
        body, face = bpy.data.objects["Body"], bpy.data.objects["Face"]
        rest_pose(rig)
        for name in ("Cardigan", "Puffer"):
            if name in bpy.data.objects:
                bpy.data.objects.remove(bpy.data.objects[name])
        body_points = numpy.array([tuple(body.matrix_world @ vertex.co) for vertex in body.data.vertices])
        body_surface = object_surface([body])
        rig_points = rig_points_of(rig)
        cardigan, cardigan_shell = build_cardigan(body_surface, body_points, rig_points)
        print("STAGE4 cardigan built", len(cardigan.points), "vertices", len(cardigan.faces), "faces")
        cardigan_faces = [face_vertices for face_vertices in cardigan.faces]
        offset = len(body_surface.points)
        inner_surface = Surface(body_surface.points + cardigan.points,
                                list(body_surface.polygons) + [[offset + index for index in face_vertices]
                                                               for face_vertices in cardigan_faces])
        puffer, puffer_shell = build_puffer(body_surface, inner_surface, body_points, rig_points)
        print("STAGE4 puffer built", len(puffer.points), "vertices", len(puffer.faces), "faces")
        knit = cardigan_texture(cardigan_shell)
        detail = puffer_texture(puffer_shell, PUFFER)
        cardigan_materials = [make_material("Cardigan_Knit", "cardigan", knit, toony=0.9, double_sided=True),
                              make_material("Cardigan_Buttons", "cardigan buttons", button_texture(), toony=0.9,
                                            outline=0.0010)]
        puffer_materials = [make_material("Puffer_Shell", "puffer", detail, toony=0.8, outline=0.0014,
                                          double_sided=True),
                            make_material("Puffer_Lining", "puffer lining", None, toony=0.8, outline=0.0014,
                                          double_sided=True),
                            make_material("Puffer_Zipper", "zipper", None, toony=0.9, outline=0.0005),
                            make_material("Puffer_Teeth", "zipper", zip_teeth_texture(), toony=0.9, outline=0.0),
                            make_material("Puffer_Snaps", "zipper", snap_texture(), toony=0.9, outline=0.0005)]
        weights_by_vertex = body_weights(body, rig)
        cardigan_object = finish_object(cardigan, cardigan_shell, cardigan_materials, rig, body_surface,
                                        weights_by_vertex, rig_points, 3)
        puffer_object = finish_object(puffer, puffer_shell, puffer_materials, rig, body_surface, weights_by_vertex,
                                      rig_points, 12)
        bpy.ops.vrm.refresh_mtoon1_outline(create_modifier=True)
        garments = {"Cardigan": (cardigan_object, cardigan, cardigan_shell),
                    "Puffer": (puffer_object, puffer, puffer_shell)}
        report = run_checks(rig, body, face, garments)
        report["button_heights_m"] = cardigan_shell["button_heights"]
        report["materials"] = {obj.name: [{"name": material.name,
                                           "base": [round(channel, 4) for channel in
                                                    material.vrm_addon_extension.mtoon1.pbr_metallic_roughness
                                                    .base_color_factor],
                                           "shade": [round(channel, 4) for channel in
                                                     material.vrm_addon_extension.mtoon1.extensions
                                                     .vrmc_materials_mtoon.shade_color_factor]}
                                          for material in obj.data.materials]
                               for obj in (cardigan_object, puffer_object)}
        print("STAGE4 REPORT", json.dumps(report, indent=1))
        os.makedirs(review_folder, exist_ok=True)
        with open(os.path.join(review_folder, "checks.json"), "w") as handle:
            json.dump(report, handle, indent=1)
        bpy.ops.wm.save_as_mainfile(filepath=output_path, compress=True)
        print("STAGE4 saved", output_path)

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
        """Render one orthographic shot: camera along direction from target, one sun shining along the view
        (from slightly upper left of the camera), so MToon shows its lit tone."""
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

    def visible_bounds(objects):
        """World-space bounding box (low, high) of the evaluated meshes."""
        depsgraph = bpy.context.evaluated_depsgraph_get()
        corners = []
        for obj in objects:
            evaluated = obj.evaluated_get(depsgraph)
            corners.extend(evaluated.matrix_world @ Vector(corner) for corner in evaluated.bound_box)
        low = Vector((min(c.x for c in corners), min(c.y for c in corners), min(c.z for c in corners)))
        high = Vector((max(c.x for c in corners), max(c.y for c in corners), max(c.z for c in corners)))
        return low, high

    def view_direction(yaw):
        """Camera direction for a drawing yaw (0 = camera in front, -90 = camera on her left, +X)."""
        angle = math.radians(-yaw)
        return Vector((math.sin(angle), -math.cos(angle), 0.0))

    def render_review(folder):
        """Render the review images: turnaround at the drawings' yaws (A-pose, with hair), the cardigan alone,
        close-ups from seeded random angles (hair hidden) and the test poses (hair hidden)."""
        raw = os.path.join(folder, "raw")
        os.makedirs(raw, exist_ok=True)
        scene = bpy.context.scene
        setup_render(scene)
        rig = bpy.data.objects["Armature"]
        hair, puffer, cardigan = bpy.data.objects["Hair"], bpy.data.objects["Puffer"], bpy.data.objects["Cardigan"]
        meshes = [obj for obj in scene.objects if obj.type == "MESH" and not obj.hide_render]
        apply_pose(rig, "apose")
        low, high = visible_bounds(meshes)
        center = (low + high) / 2.0
        height = high.z - low.z
        for file_stem, label, yaw in VIEWS:
            shoot(scene, os.path.join(raw, f"turn_{file_stem}.png"), center, view_direction(yaw), height * 1.08,
                  (900, 1400))
        upper_target = Vector((0.0, 0.0, 1.13))
        for label, yaw in (("front", -1.0), ("three", -44.1), ("side", -89.2), ("back", -178.5)):
            shoot(scene, os.path.join(raw, f"upper_{label}.png"), upper_target, view_direction(yaw), 0.62,
                  (1000, 1000))
        hair.hide_render = True
        puffer.hide_render = True
        for label, yaw in (("front", -1.0), ("three", -44.1), ("side", -89.2), ("back", -178.5)):
            shoot(scene, os.path.join(raw, f"cardigan_{label}.png"), Vector((0.0, 0.0, 1.2)), view_direction(yaw),
                  0.5, (1000, 1000))
        puffer.hide_render = False
        generator = random.Random(4)
        targets = [("collar and hood", Vector((0.0, 0.03, 1.33))), ("left cuff", None), ("buttons", Vector((0, -0.1,
                                                                                                            1.16))),
                   ("pocket", Vector((0.14, -0.1, 1.02))), ("hem", Vector((0.0, 0.0, 0.92))),
                   ("shoulder", Vector((0.17, 0.02, 1.30))), ("back hood", Vector((0.0, 0.12, 1.28))),
                   ("right sleeve", None)]
        apply_pose(rig, "apose")
        hand_left = rig.matrix_world @ rig.pose.bones["J_Bip_L_Hand"].head
        elbow_right = rig.matrix_world @ rig.pose.bones["J_Bip_R_LowerArm"].head
        for number, (label, target) in enumerate(targets, start=1):
            if label == "left cuff":
                target = hand_left
            if label == "right sleeve":
                target = elbow_right
            yaw = generator.uniform(-180.0, 180.0)
            pitch = generator.uniform(-20.0, 35.0)
            direction = view_direction(yaw)
            direction = (direction * math.cos(math.radians(pitch)) + Vector((0, 0, math.sin(math.radians(pitch))))
                         ).normalized()
            shoot(scene, os.path.join(raw, f"close_{number}.png"), target, direction, 0.36, (900, 900))
            with open(os.path.join(raw, f"close_{number}.txt"), "w") as handle:
                handle.write(f"{label}: yaw {yaw:.0f}, pitch {pitch:.0f}")
        for pose in POSES:
            apply_pose(rig, pose)
            low, high = visible_bounds([body for body in meshes if body.name != "Hair"])
            target = Vector((0.0, 0.0, 1.12))
            for label, direction in (("front", view_direction(-20.0)), ("side", view_direction(-80.0))):
                shoot(scene, os.path.join(raw, f"pose_{pose}_{label}.png"), target, direction, 0.95, (800, 900))
        rest_pose(rig)
        hair.hide_render = False
        print("STAGE4 renders in", raw)

    def blender_main():
        """Parse the arguments after `--` and run the build or the review renders."""
        arguments = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
        options = dict(argument[2:].split("=", 1) for argument in arguments if argument.startswith("--")
                       and "=" in argument)
        positional = [argument for argument in arguments if not argument.startswith("--")]
        if "render" in options:
            render_review(os.path.abspath(options["render"]))
            return
        if len(positional) != 2:
            raise SystemExit("usage: blender -b -P stage4_upper.py -- IN.blend OUT.blend [--review=DIR]")
        build(os.path.abspath(positional[0]), os.path.abspath(positional[1]),
              os.path.abspath(options.get("review", DEFAULT_REVIEW)))


# ----------------------------------------------------------------------------------------------------------------
# Review sheets (plain python3: OpenCV)
# ----------------------------------------------------------------------------------------------------------------

def sheets(folder):
    """Compose the review sheets from the raw renders: turnaround against T1-T5 at matched scale (skull top to
    soles), upper-body crops, the cardigan alone next to O2, close-ups and the pose-test sheet with intersection
    counts."""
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

    full_panels, upper_panels = [], []
    width = 620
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

        def centred(image, mask):
            """Paste on a fixed-width canvas with the figure's legs centred."""
            centre = references.leg_centre(mask)
            canvas = np.full((references.HEIGHT + 1, width) + image.shape[2:], 236 if image.ndim == 3 else 0,
                             image.dtype)
            offset = width // 2 - round(centre)
            source = image[:references.HEIGHT + 1]
            left, right = max(offset, 0), min(offset + source.shape[1], width)
            canvas[:source.shape[0], left:right] = source[:, left - offset:right - offset]
            return canvas

        drawing_canvas, render_canvas = centred(drawing_normal, drawing_mask), centred(render_normal, render_mask)
        drawing_silhouette, render_silhouette = centred(drawing_mask, drawing_mask), centred(render_mask, render_mask)
        overlay = np.full_like(drawing_canvas, 255)
        overlay[drawing_silhouette & ~render_silhouette] = (0, 190, 0)
        overlay[render_silhouette & ~drawing_silhouette] = (200, 0, 200)
        overlay[drawing_silhouette & render_silhouette] = (215, 215, 215)
        iou = (drawing_silhouette & render_silhouette).sum() / max((drawing_silhouette | render_silhouette).sum(), 1)
        full_panels.append(np.hstack([label(drawing_canvas.copy(), f"{file_stem} drawing"),
                                      label(render_canvas.copy(), "model (A-pose)"),
                                      label(overlay, f"overlay IoU {iou:.2f}")]))
        rows = slice(110, 520)
        upper_panels.append(np.hstack([label(drawing_canvas[rows].copy(), file_stem, 0.8),
                                       label(render_canvas[rows].copy(), "model", 0.8)]))
    full = np.vstack([fit_width(panel, 1500) for panel in full_panels])
    cv2.imwrite(os.path.join(folder, "turnaround_full.png"), full)
    upper = np.vstack([np.hstack(upper_panels[:3]), np.hstack(upper_panels[3:] + [np.full_like(upper_panels[0], 236)])])
    cv2.imwrite(os.path.join(folder, "turnaround_upper.png"), fit_width(upper, 2400))

    tiles = [label(on_backdrop(cv2.imread(os.path.join(raw, f"upper_{name}.png"), cv2.IMREAD_UNCHANGED)), name)
             for name in ("front", "three", "side", "back")]
    cv2.imwrite(os.path.join(folder, "upper_body.png"), np.hstack([fit_width(tile, 700) for tile in tiles]))

    drawing = cv2.imread(os.path.join(PROJECT, "refs", "final", "O2_cardigan-cami.png"))
    o2 = drawing[:drawing.shape[0] * 2 // 3, :drawing.shape[1] * 2 // 3]
    tiles = [label(on_backdrop(cv2.imread(os.path.join(raw, f"cardigan_{name}.png"), cv2.IMREAD_UNCHANGED)),
                   f"cardigan only, {name}") for name in ("front", "three", "side", "back")]
    row = np.hstack([fit_width(tile, 600) for tile in tiles])
    cv2.imwrite(os.path.join(folder, "cardigan.png"), np.vstack([row, fit_width(label(o2.copy(), "O2 drawing"),
                                                                                 row.shape[1])[:900]]))

    tiles = []
    number = 1
    while os.path.exists(os.path.join(raw, f"close_{number}.png")):
        with open(os.path.join(raw, f"close_{number}.txt")) as handle:
            caption = handle.read().strip()
        tiles.append(label(on_backdrop(cv2.imread(os.path.join(raw, f"close_{number}.png"), cv2.IMREAD_UNCHANGED)),
                           caption, 0.75))
        number += 1
    rows = [np.hstack([fit_width(tile, 600) for tile in tiles[index:index + 4]]) for index in range(0, len(tiles), 4)]
    cv2.imwrite(os.path.join(folder, "closeups.png"), np.vstack(rows))

    rows = []
    for pose in POSES:
        counts = report["intersections"][pose]
        caption = (f"{pose}: body-cardigan {counts['body-cardigan']}, cardigan-puffer {counts['cardigan-puffer']},"
                   f" body-puffer {counts['body-puffer']}")
        tiles = [on_backdrop(cv2.imread(os.path.join(raw, f"pose_{pose}_{side}.png"), cv2.IMREAD_UNCHANGED))
                 for side in ("front", "side")]
        row = np.hstack([fit_width(tile, 560) for tile in tiles])
        rows.append(label(row, caption, 0.7))
    cv2.imwrite(os.path.join(folder, "poses.png"), np.vstack(rows))
    print("SHEETS written to", folder)


if __name__ == "__main__":
    if IN_BLENDER:
        blender_main()
    else:
        option = next((argument for argument in sys.argv[1:] if argument.startswith("--sheets=")), None)
        if option is None:
            raise SystemExit("usage: python3 stage4_upper.py --sheets=DIR")
        sheets(os.path.abspath(option.split("=", 1)[1]))
