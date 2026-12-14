"""Stage 4, skirt: the plain black A-line mini skirt of O3, which VRoid Studio has no preset for.

The skirt is one closed, thick-walled quad tube of 40 columns (column 0 = centre back, 20 = centre front): the outer
shell from the hem to the waistband seam, a 1.2 mm step up to the slightly proud waistband, a flat 3 mm top edge, the
waistband's inner facing, a grey lining hanging inside the shell, and a rounded hem turned up inside. Shaping uses a
few smooth profiles, never per-vertex edits:
  - the waistband-seam ring is the body's cross-section (convex hull, mirrored) plus a clearance;
  - the hem ring is a designed rounded rectangle (measured from the turnaround), widened wherever the skirt must hang
    over a wider part above it (belly, hips, seat), so the skirt never turns inward below its widest point;
  - the rows between are relaxed column by column (straight A-line columns) while every vertex and face centre is
    held a clearance outside the body, and pulled inside the puffer where it covers the skirt.
The two front panel seams, the centre-back seam and two back panel seams are mesh columns placed at the drawn x
positions (seams, topstitching, front kick pleats and twill are painted into a detail texture). Weights come from
the body, smoothed, then the leg share is redistributed: it grows from the hips toward the hem and is split between
the legs by a smooth left-right blend, so the hem moves as one loose shell and never splits around each leg.
Materials are MToon with the palette's skirt colours (the lining uses the skirt highlight as its base).

Run (build, checks, save; with --review also the review renders, the turnaround check and the sheets):
  blender -b --python-exit-code 1 -P v3/tools/stage4_skirt.py -- IN.blend OUT.blend [--review=DIR] [--leg-share=V]
Run (review renders only, on a built file):
  blender -b OUT.blend --python-exit-code 1 -P v3/tools/stage4_skirt.py -- --render=DIR
Run (review sheets; plain python3 with OpenCV, after the renders and v3/tools/turnaround_check.py OUT DIR/turnaround):
  python3 v3/tools/stage4_skirt.py --sheets=DIR
"""
import json
import math
import os
import random
import subprocess
import sys

sys.dont_write_bytecode = True  # imported helpers must not leave __pycache__ folders in the project
TOOLS = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(TOOLS))
sys.path.insert(0, TOOLS)
import stage4_upper as upper  # noqa: E402  (shared garment helpers, read-only reuse)

BLENDER = "/Applications/Blender.app/Contents/MacOS/Blender"
DEFAULT_REVIEW = os.path.join(PROJECT, "v3", "review", "s4_skirt")
POSES = ["rest", "apose", "idle", "forward", "sit"]

# All lengths in metres, world space, rest pose (T-pose, character faces -Y, her left is +X).
# Heights come from the normalised turnaround (skull top to soles = 1000 rows; on this model row r is at
# z = 1.6078 - 0.0016066 * r): waistband top row 349 (front), waistband seam row 364 (front), hem rows 488 front,
# 491 q45, 494 side, 490 bq135, 489 back. The front view draws the hem lower at the centre than at the sides.
SKIRT = {
    "name": "Skirt",
    "half_columns": 20, "back_seam_column": 3, "front_seam_column": 17, "skirt_rows": 8,
    "axis_y": -0.02,  # the vertical axis the rings are measured around (inside the waist and the hips)
    "band_top": 1.047, "band_seam": 1.023, "hem_centre": 0.820, "hem_side": 0.825,
    # panel seams: x at the waistband seam and at the hem (front view: +-29 and +-46 rows from the centre)
    "front_seam_x": (0.047, 0.074), "back_seam_x": (0.058, 0.078),
    # hem ring: rounded rectangle around (0, 0); drawn half-width 0.155-0.160, front -0.105, back +0.118..0.128.
    # The model's belly reaches y -0.104, so the front hangs from it; 0.124 gives the front a slight A-line lean.
    "hem_target": {"half_width": 0.160, "front": 0.124, "back": 0.125, "exponent": 2.4},
    "clearance": [(0.80, 0.014), (0.86, 0.013), (0.92, 0.011), (0.98, 0.009), (1.023, 0.0075), (1.05, 0.0065)],
    "band_proud": 0.0012, "minimum_clearance": 0.0045, "puffer_margin": 0.003,
    "lining_offset": 0.003, "lining_gap": 0.0035, "roll": 0.0015, "hem_turn": 0.018,
    "lining_heights": (0.995, 0.95, 0.895),
    "relax_iterations": 80, "ring_share": 0.08,
    # leg share of the weights: 0 above leg_blend_top, leg_share_hem at the hem; split left/right over +-side_width.
    # Measured (body-skirt pairs): 0.3 stride 44 / knee-up 86 / sit 196; 0.45 0/86/224; 0.6 0/100/216; 0.75 0/111/322
    "leg_share_hem": 0.5, "leg_blend_top": 0.95, "leg_side_width": 0.10,
}
LAYOUT = {"skirt": (0.0, 0.0, 1.0, 0.55), "band": (0.0, 0.56, 1.0, 0.80), "lining": (0.0, 0.81, 1.0, 0.90),
          "hem": (0.0, 0.91, 1.0, 1.0)}

if upper.IN_BLENDER:
    import bpy
    import numpy
    from mathutils import Vector, kdtree

    # ------------------------------------------------------------------------------------------------------------
    # Cross-sections and ray distances (2D, numpy)
    # ------------------------------------------------------------------------------------------------------------

    def convex_hull(points):
        """Convex hull of 2D points, counter-clockwise (Andrew's monotone chain)."""
        ordered = sorted(set(map(tuple, numpy.round(points, 6))))

        def cross(origin, first, second):
            """z of (first - origin) x (second - origin)."""
            return (first[0] - origin[0]) * (second[1] - origin[1]) - (first[1] - origin[1]) * (second[0] - origin[0])

        lower, upper_chain = [], []
        for point in ordered:
            while len(lower) >= 2 and cross(lower[-2], lower[-1], point) <= 0:
                lower.pop()
            lower.append(point)
        for point in reversed(ordered):
            while len(upper_chain) >= 2 and cross(upper_chain[-2], upper_chain[-1], point) <= 0:
                upper_chain.pop()
            upper_chain.append(point)
        return numpy.array(lower[:-1] + upper_chain[:-1])

    def section_hull(triangles, height):
        """Convex hull (x, y) of the body's cross-section at one height, united with its mirror image so the skirt
        is symmetric; the hull bridges the gap between the legs, as a skirt does."""
        pieces = []
        for first, second in ((0, 1), (1, 2), (2, 0)):
            start, end = triangles[:, first], triangles[:, second]
            below, above = start[:, 2] - height, end[:, 2] - height
            crossing = below * above < 0
            fraction = below[crossing] / (below[crossing] - above[crossing])
            pieces.append(start[crossing, :2] + (end[crossing, :2] - start[crossing, :2]) * fraction[:, None])
        points = numpy.concatenate(pieces)
        points = points[numpy.abs(points[:, 0]) < 0.3]
        return convex_hull(numpy.concatenate([points, points * numpy.array([-1.0, 1.0])]))

    def ray_distance(polygon, origin, direction):
        """Distance from origin along a 2D direction to the far crossing of a closed polygon (the boundary of a
        convex polygon that contains the origin); 0 if the ray misses."""
        edges = numpy.roll(polygon, -1, axis=0) - polygon
        offset = polygon - origin
        denominator = direction[0] * edges[:, 1] - direction[1] * edges[:, 0]
        safe = numpy.where(numpy.abs(denominator) < 1e-12, 1e-12, denominator)
        along = (offset[:, 0] * edges[:, 1] - offset[:, 1] * edges[:, 0]) / safe
        share = (offset[:, 0] * direction[1] - offset[:, 1] * direction[0]) / safe
        valid = (numpy.abs(denominator) >= 1e-12) & (share >= 0.0) & (share <= 1.0) & (along > 0.0)
        return float(along[valid].max()) if valid.any() else 0.0

    def clearance_at(height):
        """Designed outer-shell clearance from the body at a height."""
        return upper.interpolate_profile(SKIRT["clearance"], height)

    def hem_height(x, y):
        """Hem height of a point on the hem ring: lower at the centre front and back, higher at the sides (the
        front view's curved hem)."""
        angle = math.atan2(y - SKIRT["axis_y"], x)
        weight = math.sin(angle) ** 2
        return SKIRT["hem_side"] + weight * (SKIRT["hem_centre"] - SKIRT["hem_side"])

    def seam_x(pair, height):
        """x of a panel seam at a height, linear between its waistband-seam and hem values."""
        fraction = (SKIRT["band_seam"] - height) / (SKIRT["band_seam"] - SKIRT["hem_centre"])
        return pair[0] + (pair[1] - pair[0]) * min(max(fraction, 0.0), 1.0)

    # ------------------------------------------------------------------------------------------------------------
    # Rings: dense polar profiles, then 40 columns anchored on the seams
    # ------------------------------------------------------------------------------------------------------------

    def dense_angles(count=720):
        """Ray angles from the centre back clockwise seen from above (+y, +x, -y, -x), radians from +x."""
        return [math.radians(90.0 - 360.0 * index / count) for index in range(count)]

    def design_rings(triangles, angles):
        """Radii per dense angle for the outer rings: hem (row 0) to waistband seam (row skirt_rows), then the
        band bottom and the band top. Returns (radii[ring][angle], height of each ring at each angle)."""
        rows = SKIRT["skirt_rows"]
        levels = numpy.arange(0.795, 1.0651, 0.005)
        origin = numpy.array([0.0, SKIRT["axis_y"]])
        hulls = [section_hull(triangles, float(level)) for level in levels]
        directions = [numpy.array([math.cos(angle), math.sin(angle)]) for angle in angles]
        body = numpy.array([[ray_distance(hull, origin, direction) for direction in directions] for hull in hulls])
        target = SKIRT["hem_target"]
        target_ring = numpy.array([upper.superellipse(math.radians(degrees / 4.0), target["half_width"],
                                                      target["front"], target["back"], target["exponent"])
                                   for degrees in range(1440)])
        radii = [[0.0] * len(angles) for _ in range(rows + 3)]
        heights = [[0.0] * len(angles) for _ in range(rows + 3)]
        for column, (angle, direction) in enumerate(zip(angles, directions)):
            hem = hem_height(math.cos(angle), SKIRT["axis_y"] + math.sin(angle))
            ring_heights = [hem + (SKIRT["band_seam"] - hem) * row / rows for row in range(rows + 1)]
            required = [float(numpy.interp(height, levels, body[:, column])) + clearance_at(height)
                        for height in ring_heights]
            hem_radius = max(ray_distance(target_ring, origin, direction), max(required))
            seam_radius = required[-1]
            for row, height in enumerate(ring_heights):
                fraction = row / float(rows)
                radii[row][column] = max(hem_radius + (seam_radius - hem_radius) * fraction, required[row])
                heights[row][column] = height
            band_top = float(numpy.interp(SKIRT["band_top"], levels, body[:, column])) + clearance_at(SKIRT["band_top"])
            radii[rows + 1][column] = seam_radius + SKIRT["band_proud"]
            heights[rows + 1][column] = SKIRT["band_seam"] + 0.0005
            radii[rows + 2][column] = band_top + SKIRT["band_proud"]
            heights[rows + 2][column] = SKIRT["band_top"]
        return radii, heights

    def resample_ring(radii, angles, seam_height):
        """40 ring points (x, y) from a dense polar ring: the half from the centre back to the centre front is cut
        at the back and front panel seams (their x at seam_height) and each part is spaced evenly by arc length;
        the other half is its mirror image."""
        half = SKIRT["half_columns"]
        count = len(angles)
        points = numpy.array([(radius * math.cos(angle), SKIRT["axis_y"] + radius * math.sin(angle))
                              for radius, angle in zip(radii[:count // 2 + 1], angles[:count // 2 + 1])])
        points[0, 0] = points[-1, 0] = 0.0
        lengths = numpy.concatenate([[0.0], numpy.cumsum(numpy.linalg.norm(numpy.diff(points, axis=0), axis=1))])

        def crossing(x, from_back):
            """Arc length where the half ring first reaches x, searched from the back or from the front end."""
            order = range(len(points) - 1) if from_back else range(len(points) - 2, -1, -1)
            for index in order:
                first, second = points[index, 0], points[index + 1, 0]
                if (first - x) * (second - x) <= 0 and first != second:
                    fraction = (x - first) / (second - first)
                    return lengths[index] + fraction * (lengths[index + 1] - lengths[index])
            raise RuntimeError(f"seam x {x:.3f} is outside the ring")

        back = crossing(seam_x(SKIRT["back_seam_x"], seam_height), True)
        front = crossing(seam_x(SKIRT["front_seam_x"], seam_height), False)
        back_column, front_column = SKIRT["back_seam_column"], SKIRT["front_seam_column"]
        targets = []
        for column in range(half + 1):
            if column <= back_column:
                targets.append(back * column / back_column)
            elif column <= front_column:
                targets.append(back + (front - back) * (column - back_column) / (front_column - back_column))
            else:
                targets.append(front + (lengths[-1] - front) * (column - front_column) / (half - front_column))
        half_ring = numpy.stack([numpy.interp(targets, lengths, points[:, 0]),
                                 numpy.interp(targets, lengths, points[:, 1])], axis=1)
        half_ring[0, 0] = half_ring[-1, 0] = 0.0
        mirrored = half_ring[1:-1][::-1] * numpy.array([-1.0, 1.0])
        return numpy.concatenate([half_ring, mirrored])

    # ------------------------------------------------------------------------------------------------------------
    # Shell construction and fitting
    # ------------------------------------------------------------------------------------------------------------

    def column_normals(points):
        """Outward unit normals of a (rows, columns, 3) grid of ring points, from central differences (one-sided at
        the first and last row), oriented away from the vertical axis."""
        around = numpy.roll(points, -1, axis=1) - numpy.roll(points, 1, axis=1)
        up = numpy.zeros_like(points)
        up[1:-1] = points[2:] - points[:-2]
        up[0], up[-1] = points[1] - points[0], points[-1] - points[-2]
        normals = numpy.cross(around, up)
        normals /= numpy.linalg.norm(normals, axis=2, keepdims=True)
        radial = points.copy()
        radial[..., 1] -= SKIRT["axis_y"]
        radial[..., 2] = 0.0
        if (normals * radial).sum() < 0:
            normals = -normals
        return normals

    def column_point(points, normals, column, height):
        """Point and normal on one outer column at a height (linear between the rows that bracket it)."""
        heights = points[:, column, 2]
        row = int(numpy.clip(numpy.searchsorted(heights, height) - 1, 0, len(heights) - 2))
        fraction = (height - heights[row]) / max(heights[row + 1] - heights[row], 1e-9)
        point = points[row, column] + (points[row + 1, column] - points[row, column]) * fraction
        normal = normals[row, column] + (normals[row + 1, column] - normals[row, column]) * fraction
        return point, normal / numpy.linalg.norm(normal)

    def inset(points, normals, column, height, depth):
        """Point `depth` inside the outer shell, behind one outer column at a height."""
        point, normal = column_point(points, normals, column, height)
        return point - normal * depth

    def relax(garment, grid, surface, iterations):
        """Straighten the outer shell's columns between the fixed hem and waistband-seam rings (a little ring
        smoothing too), moving vertices only sideways, while push_out holds every vertex and face centre its
        clearance outside the body and the halves stay mirror images."""
        positions = numpy.array([tuple(point) for point in garment.points])
        index_grid = numpy.array(grid)
        interior = index_grid[1:-1].ravel().tolist()
        faces = [garment.faces[index] for index in range(garment.outer_faces)]
        seam_columns = sorted({0, SKIRT["back_seam_column"], SKIRT["front_seam_column"], SKIRT["half_columns"]}
                              | {2 * SKIRT["half_columns"] - column for column in (SKIRT["back_seam_column"],
                                                                                   SKIRT["front_seam_column"])})
        partner = numpy.array(garment.partner, dtype=numpy.int64)
        paired = partner >= 0
        flip = numpy.array([-1.0, 1.0, 1.0])
        share = SKIRT["ring_share"]
        for iteration in range(iterations):
            current = positions[index_grid]
            vertical = 0.5 * (current[:-2] + current[2:])
            around = 0.5 * (numpy.roll(current, 1, axis=1) + numpy.roll(current, -1, axis=1))[1:-1]
            delta = ((1.0 - share) * vertical + share * around - current[1:-1]) * 0.5
            delta[..., 2] = 0.0
            delta[:, seam_columns, 0] = 0.0
            positions[index_grid[1:-1]] += delta
            upper.push_out(garment, positions, surface, interior)
            if iteration % 4 == 3 or iteration == iterations - 1:
                upper.push_out_faces(garment, positions, surface, faces)
                upper.push_out(garment, positions, surface, interior)
            positions[paired] = 0.5 * (positions[paired] + positions[partner[paired]] * flip)
        garment.points = [Vector(point) for point in positions]

    def keep_inside(garment, indices, puffer_tree, body_surface):
        """Pull outer vertices toward the vertical axis until they are puffer_margin inside the innermost puffer
        surface on their ray from the axis (the open front has no puffer), but never closer to the body than the
        minimum clearance. Returns the number moved and the conflicts (vertices that cannot satisfy both)."""
        moved, conflicts = 0, []
        for index in indices:
            point = garment.points[index]
            origin = Vector((0.0, SKIRT["axis_y"], point.z))
            offset = point - origin
            radius = offset.length
            direction = offset / radius
            location, _, _, _ = puffer_tree.ray_cast(origin, direction, 0.5)
            if location is None:
                continue
            limit = (location - origin).length - SKIRT["puffer_margin"]
            if radius <= limit:
                continue
            candidate = origin + direction * limit
            distance = body_surface.signed_distance(candidate)[0]
            if distance < SKIRT["minimum_clearance"]:
                conflicts.append((garment.part[index], round(point.z, 3), round(distance * 1000.0, 1)))
                candidate = origin + direction * (limit + SKIRT["minimum_clearance"] - distance)
            garment.points[index] = candidate
            moved += 1
        return moved, conflicts

    def build_skirt(body_surface, triangles, puffer_tree):
        """Build the whole skirt as a GarmentMesh: outer shell rings, relaxed and kept inside the puffer, then the
        waistband step, top edge, inner facing, lining and hem turn-up rows, and the quads of the closed tube.
        Returns (garment, lookups)."""
        rows, half = SKIRT["skirt_rows"], SKIRT["half_columns"]
        columns = 2 * half
        angles = dense_angles()
        radii, heights = design_rings(triangles, angles)
        garment = upper.GarmentMesh(SKIRT["name"], LAYOUT)
        grid = []
        seam_columns = {0, half, SKIRT["back_seam_column"], SKIRT["front_seam_column"],
                        columns - SKIRT["back_seam_column"], columns - SKIRT["front_seam_column"]}
        for ring in range(rows + 3):
            seam_height = min(float(numpy.mean(heights[ring])), SKIRT["band_seam"])
            ring_points = resample_ring(radii[ring], angles, seam_height)
            row = []
            for column, (x, y) in enumerate(ring_points):
                if ring <= rows:
                    hem = hem_height(x, y)
                    height = hem + (SKIRT["band_seam"] - hem) * ring / rows
                else:
                    height = heights[ring][0]
                if ring in (0, rows) or ring > rows:
                    lock = upper.LOCK_FIXED
                else:
                    lock = upper.LOCK_XZ if column in seam_columns else upper.LOCK_Z
                part = "skirt" if ring <= rows else "band"
                row.append(garment.add_point((x, y, height), lock, clearance_at(height), part))
            grid.append(row)
        outer_rows = grid[:rows + 1]
        for ring in range(rows):  # outer faces first: the relaxation and the face push-out use them
            for column in range(columns):
                following = (column + 1) % columns
                garment.add_face([outer_rows[ring][column], outer_rows[ring][following],
                                  outer_rows[ring + 1][following], outer_rows[ring + 1][column]], 0, "skirt",
                                 [(column / columns, ring / rows), ((column + 1) / columns, ring / rows),
                                  ((column + 1) / columns, (ring + 1) / rows), (column / columns, (ring + 1) / rows)])
        garment.outer_faces = len(garment.faces)
        upper.remember_partners(garment)
        relax(garment, outer_rows, body_surface, SKIRT["relax_iterations"])
        shell_indices = [index for row in grid for index in row]
        moved, conflicts = keep_inside(garment, shell_indices, puffer_tree, body_surface)
        # the relaxed rows get a last push-out; the hem, seam and band rings keep their designed radii (pushing them
        # along the sloped lumbar surface would tip the seam ring past the waistband)
        relaxed = [index for row in grid[1:rows] for index in row]
        positions = numpy.array([tuple(point) for point in garment.points])
        for index in relaxed:
            garment.lock[index] = upper.LOCK_FREE
        upper.push_out(garment, positions, body_surface, relaxed)
        garment.points = [Vector(point) for point in positions]
        upper.symmetrize(garment, shell_indices)
        # inner rows from the outer columns: flat top edge, inner facing, lining, hem turn-up
        outer = numpy.array([[tuple(garment.points[index]) for index in row] for row in grid[:rows + 1]])
        normals = column_normals(outer)
        band = numpy.array([[tuple(garment.points[index]) for index in row] for row in grid[rows + 1:]])
        band_normals = column_normals(numpy.concatenate([outer[-2:], band]))[2:]
        up = numpy.array([0.0, 0.0, 1.0])
        offset, roll = SKIRT["lining_offset"], SKIRT["roll"]
        inner_rows = {"facing_top": band[1] - band_normals[1] * offset,
                      "facing_bottom": outer[-1] - up * 0.002 - normals[-1] * offset}
        lining_names = [f"lining_{number}" for number in range(len(SKIRT["lining_heights"]))]
        for name, height in zip(lining_names, SKIRT["lining_heights"]):
            inner_rows[name] = numpy.array([inset(outer, normals, column, height, SKIRT["lining_gap"])
                                            for column in range(columns)])
        inner_rows["lining_bottom"] = numpy.array([inset(outer, normals, column, outer[0, column, 2]
                                                         + SKIRT["hem_turn"], offset) for column in range(columns)])
        inner_rows["hem_lip"] = outer[0] - up * roll - normals[0] * roll
        order = ["facing_top", "facing_bottom"] + lining_names + ["lining_bottom", "hem_lip"]
        for name in order:
            part = "band" if name.startswith("facing") else "hem" if name == "hem_lip" else "lining"
            grid.append([garment.add_point(tuple(point), upper.LOCK_FREE, 0.003, part) for point in inner_rows[name]])
        # faces of the closed tube after the outer shell, ring to next ring: (island, v range, material)
        loop = list(range(rows, len(grid))) + [0]
        lining_steps = len(lining_names) + 1
        islands = ([("band", 0.0, 0.04, 0), ("band", 0.04, 0.60, 0), ("band", 0.60, 0.70, 0), ("band", 0.70, 1.0, 0)]
                   + [("lining", step / lining_steps, (step + 1) / lining_steps, 1) for step in range(lining_steps)]
                   + [("hem", 0.0, 0.80, 0), ("hem", 0.80, 1.0, 0)])
        assert len(islands) == len(loop) - 1
        for (first, second), (island, v_first, v_second, material) in zip(zip(loop, loop[1:]), islands):
            for column in range(columns):
                following = (column + 1) % columns
                garment.add_face([grid[first][column], grid[first][following], grid[second][following],
                                  grid[second][column]], material, island,
                                 [(column / columns, v_first), ((column + 1) / columns, v_first),
                                  ((column + 1) / columns, v_second), (column / columns, v_second)])
        if outward(garment) < 0:
            garment.faces = [tuple(reversed(face)) for face in garment.faces]
            garment.face_uvs = [list(reversed(uvs)) for uvs in garment.face_uvs]
        upper.remember_partners(garment)
        inner_faces = [face for face in garment.faces[garment.outer_faces + 3 * columns:]]
        settle_inside(garment, [index for row in grid[rows + 3:] for index in row], inner_faces, body_surface)
        return garment, {"grid": grid, "rows": rows, "columns": columns, "conflicts": conflicts,
                         "pulled_inside_puffer": moved, "fitted": [point.copy() for point in garment.points]}

    def outward(garment):
        """Sum over the outer shell faces of (winding normal . direction away from the axis): positive when the
        faces are wound outward."""
        total = 0.0
        for face in garment.faces[:garment.outer_faces]:
            corners = [garment.points[index] for index in face]
            center = sum(corners, Vector()) / len(corners)
            normal = (corners[1] - corners[0]).cross(corners[-1] - corners[0])
            total += normal.dot(Vector((center.x, center.y - SKIRT["axis_y"], 0.0)))
        return total

    def settle_inside(garment, indices, faces, body_surface):
        """Hold the inner rows (facing, lining, hem turn-up) and their face centres at least 3 mm (face centres 2 mm)
        outside the body, then make them mirror images again."""
        positions = numpy.array([tuple(point) for point in garment.points])
        for _ in range(3):
            upper.push_out(garment, positions, body_surface, indices)
            upper.push_out_faces(garment, positions, body_surface, faces)
        upper.push_out(garment, positions, body_surface, indices)
        garment.points = [Vector(point) for point in positions]
        upper.symmetrize(garment, indices)

    def mark_sharp_rings(obj, lookups):
        """Mark the edges around the waistband step (seam ring and band bottom) and the flat top edge (band top and
        facing top) as sharp, so the narrow step and top faces do not tilt the smooth normals of the skirt and band
        upward (that showed as a hard shade wedge under the waistband)."""
        grid, rows = lookups["grid"], lookups["rows"]
        rings = [set(grid[row]) for row in (rows, rows + 1, rows + 2, rows + 3)]
        for edge in obj.data.edges:
            first, second = edge.vertices
            if any(first in ring and second in ring for ring in rings):
                edge.use_edge_sharp = True

    # ------------------------------------------------------------------------------------------------------------
    # Weights
    # ------------------------------------------------------------------------------------------------------------

    def skirt_body_weights(body, rig):
        """Per body vertex, the deform weights by bone name, with the lower legs and feet folded onto their upper
        leg (the skirt only needs the thigh) and the head onto the neck."""
        bones = {bone.name for bone in rig.data.bones if bone.use_deform}
        remap = {}
        for group in body.vertex_groups:
            name = group.name
            if name not in bones or name.startswith(("J_Sec_", "J_Adj_")) or name == "Root":
                continue
            for side in ("L", "R"):
                if name.startswith(f"J_Bip_{side}_") and any(part in name for part in ("LowerLeg", "Foot", "ToeBase")):
                    name = f"J_Bip_{side}_UpperLeg"
            if name == "J_Bip_C_Head":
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

    def smoothstep(value):
        """Smooth 0-1 ramp of a value clamped to 0-1."""
        value = min(max(value, 0.0), 1.0)
        return value * value * (3.0 - 2.0 * value)

    def blend_legs(point, weights, leg_share_hem):
        """Replace a vertex's leg weights by the designed leg share for its height, split between the legs by a
        smooth blend across x (half and half at the centre), and scale the other bones to the rest."""
        top, hem = SKIRT["leg_blend_top"], SKIRT["hem_centre"]
        legs = leg_share_hem * smoothstep((top - point.z) / (top - hem))
        left = smoothstep((point.x + SKIRT["leg_side_width"]) / (2.0 * SKIRT["leg_side_width"]))
        others = {name: weight for name, weight in weights.items() if "UpperLeg" not in name}
        total = sum(others.values())
        if total <= 1e-6:
            others, total = {"J_Bip_C_Hips": 1.0}, 1.0
        result = {name: weight * (1.0 - legs) / total for name, weight in others.items()}
        result["J_Bip_L_UpperLeg"] = legs * left
        result["J_Bip_R_UpperLeg"] = legs * (1.0 - left)
        kept = dict(sorted(((name, weight) for name, weight in result.items() if weight > 0.005),
                           key=lambda item: -item[1])[:4])
        scale = sum(kept.values())
        return {name: weight / scale for name, weight in kept.items()}

    def mirror_name(name):
        """The bone name of the other side (J_Bip_L_* <-> J_Bip_R_*)."""
        if "_L_" in name:
            return name.replace("_L_", "_R_")
        if "_R_" in name:
            return name.replace("_R_", "_L_")
        return name

    def skirt_weights(garment, lookups, body_surface, weights_by_vertex, rig_points, leg_share_hem):
        """Weights for every skirt vertex: the outer shell and waistband take smoothed body weights (stage4_upper's
        transfer) with the designed leg blend, made mirror-symmetric; the inner rows copy the outer column's
        weights at their height, so the layers move together."""
        grid, rows, columns = lookups["grid"], lookups["rows"], lookups["columns"]
        outer_indices = [index for row in grid[:rows + 3] for index in row]
        neighbours = upper.neighbour_lookup(garment)
        transferred = upper.transfer_weights(garment, outer_indices, body_surface, weights_by_vertex, rig_points,
                                             neighbours, 12)
        blended = {index: blend_legs(garment.points[index], transferred[index], leg_share_hem)
                   for index in outer_indices}
        symmetric = {}
        for index, weights in blended.items():
            partner = garment.partner[index]
            if partner < 0 or partner not in blended:
                symmetric[index] = weights
                continue
            names = set(weights) | {mirror_name(name) for name in blended[partner]}
            mirrored = {mirror_name(name): weight for name, weight in blended[partner].items()}
            symmetric[index] = {name: 0.5 * (weights.get(name, 0.0) + mirrored.get(name, 0.0)) for name in names}
        outer_heights = numpy.array([[garment.points[index].z for index in row] for row in grid[:rows + 1]])

        def outer_weights_at(column, height):
            """Weights of the outer column interpolated at a height (the band rows above the seam use the band)."""
            if height >= SKIRT["band_seam"]:
                band_rows = grid[rows + 1:rows + 3]
                fraction = min(max((height - SKIRT["band_seam"]) / (SKIRT["band_top"] - SKIRT["band_seam"]), 0.0), 1.0)
                first, second = symmetric[band_rows[0][column]], symmetric[band_rows[1][column]]
            else:
                heights = outer_heights[:, column]
                row = int(numpy.clip(numpy.searchsorted(heights, height) - 1, 0, rows - 1))
                fraction = min(max((height - heights[row]) / max(heights[row + 1] - heights[row], 1e-9), 0.0), 1.0)
                first, second = symmetric[grid[row][column]], symmetric[grid[row + 1][column]]
            names = set(first) | set(second)
            return {name: first.get(name, 0.0) * (1.0 - fraction) + second.get(name, 0.0) * fraction for name in names}

        final = dict(symmetric)
        for row in grid[rows + 3:]:
            for column, index in enumerate(row):
                final[index] = outer_weights_at(column, garment.points[index].z)
        for index, weights in final.items():
            total = sum(weights.values()) or 1.0
            final[index] = {name: weight / total for name, weight in weights.items() if weight > 1e-4}
        return final

    # ------------------------------------------------------------------------------------------------------------
    # Texture and materials
    # ------------------------------------------------------------------------------------------------------------

    def stitches(across, positions, along, period, width, depth=0.12):
        """Dashed topstitch lines: dark dashes of the given period along `along`, at positions across."""
        value = numpy.ones_like(across)
        dashes = numpy.mod(along / period, 1.0) < 0.62
        for position in positions:
            value = numpy.where((numpy.abs(across - position) < width) & dashes, numpy.minimum(value, 1.0 - depth),
                                value)
        return value

    def segment_distance(u, v, start, end):
        """Distance in texture units from each texel to a 2D segment."""
        direction = numpy.array(end) - numpy.array(start)
        fraction = numpy.clip(((u - start[0]) * direction[0] + (v - start[1]) * direction[1])
                              / float(direction.dot(direction)), 0.0, 1.0)
        return numpy.hypot(u - (start[0] + fraction * direction[0]), v - (start[1] + fraction * direction[1]))

    def skirt_texture():
        """Detail map for the shell: fine twill, a slight darkening toward the hem, the panel and centre-back seams
        with topstitching, a stitched hem, a kick pleat at the foot of each front seam, the waistband's crease,
        centre-back seam and edge stitching, and the stitched hem turn-up."""
        columns = 2 * SKIRT["half_columns"]
        back, front = SKIRT["back_seam_column"], SKIRT["front_seam_column"]
        seams = [0.0, back / columns, front / columns, (columns - front) / columns, (columns - back) / columns, 1.0]

        def painter(u, v):
            """Detail value per texel."""
            result = numpy.ones_like(u)
            local_u, local_v, inside = upper.island_coordinates(LAYOUT, "skirt", u, v)
            twill = 1.0 - 0.04 * (0.5 + 0.5 * numpy.cos(2 * math.pi * (225 * local_u + 50 * local_v))) ** 2
            skirt = twill * (0.94 + 0.06 * numpy.clip(local_v * 1.5, 0.0, 1.0))
            skirt = numpy.minimum(skirt, upper.line(local_u, seams, 0.0016, 0.50, 0.006, 0.10))
            # topstitching on the side-panel side of each panel seam
            stitch_lines = [seams[1] + 0.0045, seams[2] - 0.0045, seams[3] + 0.0045, seams[4] - 0.0045]
            skirt = numpy.minimum(skirt, stitches(local_u, stitch_lines, local_v, 0.02, 0.0009))
            skirt = numpy.minimum(skirt, stitches(local_v, [0.06], local_u, 0.0044, 0.004))
            for seam, toward_centre in ((seams[2], 1.0), (seams[3], -1.0)):  # kick pleats at the front seams
                kick = seam + toward_centre * 0.006
                foot = (numpy.abs(local_u - kick) < 0.0014) & (local_v < 0.12)
                diagonal = segment_distance(local_u, local_v, (seam, 0.155), (kick, 0.12)) < 0.0016
                between = ((local_u - seam) * toward_centre > 0) & ((local_u - kick) * toward_centre < 0) \
                    & (local_v < 0.12)
                skirt = numpy.where(foot | diagonal, numpy.minimum(skirt, 0.55), skirt)
                skirt = numpy.where(between, skirt * 0.86, skirt)
            result = numpy.where(inside, skirt, result)
            local_u, local_v, inside = upper.island_coordinates(LAYOUT, "band", u, v)
            band = 1.0 - 0.04 * (0.5 + 0.5 * numpy.cos(2 * math.pi * (225 * local_u + 12 * local_v))) ** 2
            band = numpy.where(local_v < 0.04, 0.55, band)
            band = numpy.minimum(band, upper.line(local_u, [0.0, 1.0], 0.0016, 0.5, 0.005, 0.10))
            band = numpy.minimum(band, stitches(local_v, [0.09, 0.55], local_u, 0.0044, 0.008))
            band = numpy.where((local_v > 0.60) & (local_v < 0.70), band * 0.96, band)
            band = numpy.where(local_v >= 0.70, numpy.minimum(band, stitches(local_v, [0.94], local_u, 0.0044, 0.01)),
                               band)
            result = numpy.where(inside, band, result)
            local_u, local_v, inside = upper.island_coordinates(LAYOUT, "hem", u, v)
            result = numpy.where(inside, stitches(local_v, [0.45], local_u, 0.0044, 0.03), result)
            return result

        return upper.paint_image("Skirt_Detail", 1024, painter)

    def skirt_materials(image):
        """MToon materials: the shell (palette skirt base and shade, detail texture) and the grey lining (palette
        skirt highlight as base, skirt base as shade)."""
        shell = upper.make_material("Skirt_Shell", "skirt", image, toony=0.9, double_sided=True)
        lining = upper.make_material("Skirt_Lining", "skirt", None, toony=0.85, outline=0.0, double_sided=True)
        sys.path.insert(0, os.path.join(PROJECT, "parts"))
        import materials  # parts/materials.py: shared MToon helper (read-only reuse)
        extension = lining.vrm_addon_extension.mtoon1
        extension.pbr_metallic_roughness.base_color_factor = materials.linear(upper.colour("skirt", "highlight"))
        extension.extensions.vrmc_materials_mtoon.shade_color_factor = materials.linear(upper.colour("skirt"))[:3]
        return [shell, lining]

    # ------------------------------------------------------------------------------------------------------------
    # Poses (the same test poses as v3/tools/render.py) and checks
    # ------------------------------------------------------------------------------------------------------------

    def apply_pose(rig, name):
        """Put the armature in one of v3/tools/render.py's test poses (same bone directions), from the rest pose."""
        upper.rest_pose(rig)
        if name == "rest":
            return
        arms = {"apose": ((0.71, 0, -0.71), None), "idle": ((0.25, 0.03, -1), (0.1, -0.3, -1)),
                "forward": ((0.1, -1, -0.05), None), "sit": ((0.25, 0.03, -1), (0.1, -0.3, -1))}[name]
        for side, sign in (("L", 1.0), ("R", -1.0)):
            upper_arm, lower_arm = arms
            upper.aim(rig, f"J_Bip_{side}_UpperArm", (sign * upper_arm[0], upper_arm[1], upper_arm[2]))
            if lower_arm is not None:
                upper.aim(rig, f"J_Bip_{side}_LowerArm", (sign * lower_arm[0], lower_arm[1], lower_arm[2]))
        if name == "sit":
            for side in ("L", "R"):
                upper.aim(rig, f"J_Bip_{side}_UpperLeg", (0, -1, -0.05))
                upper.aim(rig, f"J_Bip_{side}_LowerLeg", (0, 0.05, -1))

    def skirt_place(garment, face_index):
        """Where a skirt face is, for the reports: its part and the rest-pose height of its centre in cm, rounded
        to 2 cm, plus front/back/side (for example 'skirt@84 front')."""
        face = garment.faces[face_index]
        parts = [garment.part[index] for index in face]
        center = sum((garment.points[index] for index in face), Vector()) / len(face)
        angle = math.degrees(math.atan2(center.y - SKIRT["axis_y"], center.x))
        where = "back" if 45 < angle < 135 else "front" if -135 < angle < -45 else "side"
        return f"{max(set(parts), key=parts.count)}@{int(round(center.z * 50.0)) * 2} {where}"

    def intersections(rig, objects, skirt, garment, poses):
        """Per pose: intersecting polygon pairs (BVH overlap, as stage4_upper.py counts them) and the number of
        distinct skirt faces involved, between the skirt and the body, cardigan and puffer, plus skirt vertices
        inside the body, and the places with most pairs."""
        report = {}
        others = {name: bpy.data.objects[name] for name in ("Body", "Cardigan", "Puffer")}
        upper.outline_modifiers(objects, False)
        for pose in poses:
            apply_pose(rig, pose)
            skirt_surface = upper.object_surface([skirt], evaluated=True)
            entry = {}
            for name, obj in others.items():
                surface = upper.object_surface([obj], evaluated=True)
                count, pairs = upper.overlap_count(surface, skirt_surface)
                entry["body-skirt" if name == "Body" else f"{name.lower()}-skirt"] = {
                    "pairs": count, "skirt faces": len({pair[1] for pair in pairs}),
                    "where": upper.places(pairs, None, lambda index: skirt_place(garment, index))}
                if name == "Body":
                    inside = sum(1 for point in skirt_surface.points
                                 if (surface.signed_distance(point, 0.05) or (1.0,))[0] < 0.0)
                    entry["skirt vertices inside body"] = inside
            report[pose] = entry
        upper.rest_pose(rig)
        upper.outline_modifiers(objects, True)
        return report

    def run_checks(rig, skirt, garment, lookups, body_surface, puffer_tree):
        """Budget, symmetry, smoothness, rest clearances (body, puffer, layers) and the pose intersections."""
        skirt.data.calc_loop_triangles()
        rows, grid = lookups["rows"], lookups["grid"]
        outer_faces = [garment.faces[index] for index in range(garment.outer_faces)]
        report = {"triangles": len(skirt.data.loop_triangles)}
        tree = kdtree.KDTree(len(garment.points))
        for index, point in enumerate(garment.points):
            tree.insert(point, index)
        tree.balance()
        gaps = [tree.find(Vector((-point.x, point.y, point.z)))[2] for point in garment.points]
        report["symmetry_mm"] = round(max(gaps) * 1000.0, 3)
        report["smoothness_outer_p90_p99"] = upper.roughness(garment.points, outer_faces)
        report["smoothness_object_p90_p99"] = upper.roughness(garment.points, garment.faces)
        clearances = {}
        for part in ("skirt", "band", "lining", "hem"):
            values = [body_surface.signed_distance(point, 0.2)[0] for point, point_part in
                      zip(garment.points, garment.part) if point_part == part]
            clearances[part] = round(min(values) * 1000.0, 2)
        report["rest_body_clearance_min_mm"] = clearances
        puffer_gaps = []
        for row in grid[:rows + 3]:
            for index in row:
                point = garment.points[index]
                origin = Vector((0.0, SKIRT["axis_y"], point.z))
                offset = point - origin
                location, _, _, _ = puffer_tree.ray_cast(origin, offset.normalized(), 0.5)
                if location is not None:
                    puffer_gaps.append(((location - origin).length - offset.length) * 1000.0)
        report["rest_gap_to_puffer_min_mm"] = round(min(puffer_gaps), 2) if puffer_gaps else None
        report["puffer_conflicts"] = lookups["conflicts"][:10]
        report["vertices_pulled_inside_puffer"] = lookups["pulled_inside_puffer"]
        inner = upper.Surface(garment.points, [face for face in garment.faces[garment.outer_faces:]])
        outer = upper.Surface(garment.points, outer_faces)
        self_pairs = [pair for pair in outer.tree.overlap(inner.tree)
                      if not set(outer.polygons[pair[0]]) & set(inner.polygons[pair[1]])]
        report["rest_shell_vs_inner_layers_pairs"] = len(self_pairs)
        heights = [garment.points[index].z for index in grid[0]]
        report["design_heights_m"] = {"band top": SKIRT["band_top"], "band seam": SKIRT["band_seam"],
                                      "hem min": round(min(heights), 4), "hem max": round(max(heights), 4)}
        objects = [obj for obj in bpy.data.objects if obj.type == "MESH"]
        report["intersections"] = intersections(rig, objects, skirt, garment, POSES)
        return report

    # ------------------------------------------------------------------------------------------------------------
    # Build entry point
    # ------------------------------------------------------------------------------------------------------------

    def build(input_path, output_path, review_folder, leg_share_hem):
        """Open the base, build the skirt on its body and armature, run the checks, save, write checks.json."""
        bpy.ops.wm.open_mainfile(filepath=input_path)
        rig = bpy.data.objects["Armature"]
        body = bpy.data.objects["Body"]
        if SKIRT["name"] in bpy.data.objects:
            bpy.data.objects.remove(bpy.data.objects[SKIRT["name"]])
        upper.rest_pose(rig)
        meshes = [obj for obj in bpy.data.objects if obj.type == "MESH"]
        upper.outline_modifiers(meshes, False)
        body_surface = upper.object_surface([body], evaluated=True)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        evaluated = body.evaluated_get(depsgraph).to_mesh()
        evaluated.calc_loop_triangles()
        vertices = numpy.array([tuple(body.matrix_world @ vertex.co) for vertex in evaluated.vertices])
        triangles = vertices[numpy.array([tuple(triangle.vertices) for triangle in evaluated.loop_triangles])]
        body.evaluated_get(depsgraph).to_mesh_clear()
        puffer_tree = upper.object_surface([bpy.data.objects["Puffer"]], evaluated=True).tree
        upper.outline_modifiers(meshes, True)
        garment, lookups = build_skirt(body_surface, triangles, puffer_tree)
        print("STAGE4 skirt built", len(garment.points), "vertices", len(garment.faces), "faces")
        skirt = upper.create_object(garment, skirt_materials(skirt_texture()), rig)
        mark_sharp_rings(skirt, lookups)
        weights = skirt_weights(garment, lookups, body_surface, skirt_body_weights(body, rig),
                                upper.rig_points_of(rig), leg_share_hem)
        upper.assign_weights(skirt, weights)
        bpy.ops.vrm.refresh_mtoon1_outline(create_modifier=True)
        report = run_checks(rig, skirt, garment, lookups, body_surface, puffer_tree)
        report["leg_share_hem"] = leg_share_hem
        report["bones"] = sorted(group.name for group in skirt.vertex_groups)
        report["materials"] = [{"name": material.name,
                                "base": [round(channel, 4) for channel in
                                         material.vrm_addon_extension.mtoon1.pbr_metallic_roughness.base_color_factor],
                                "shade": [round(channel, 4) for channel in material.vrm_addon_extension.mtoon1
                                          .extensions.vrmc_materials_mtoon.shade_color_factor]}
                               for material in skirt.data.materials]
        print("STAGE4 SKIRT REPORT", json.dumps(report, indent=1))
        os.makedirs(review_folder, exist_ok=True)
        with open(os.path.join(review_folder, "checks.json"), "w") as handle:
            json.dump(report, handle, indent=1)
        bpy.ops.wm.save_as_mainfile(filepath=output_path, compress=True)
        print("STAGE4 saved", output_path)

    # ------------------------------------------------------------------------------------------------------------
    # Review renders
    # ------------------------------------------------------------------------------------------------------------

    def render_review(folder):
        """Render the review images: the skirt alone from O3's views plus from below and above (lining, facing),
        the skirt on the model with the puffer hidden, seeded random close-ups, and the test poses."""
        raw = os.path.join(folder, "raw")
        os.makedirs(raw, exist_ok=True)
        scene = bpy.context.scene
        upper.setup_render(scene)
        rig = bpy.data.objects["Armature"]
        skirt = bpy.data.objects[SKIRT["name"]]
        meshes = [obj for obj in scene.objects if obj.type == "MESH" and not obj.hide_render]
        upper.rest_pose(rig)
        center = Vector((0.0, -0.005, 0.935))
        for obj in meshes:
            obj.hide_render = obj is not skirt
        views = {"front": upper.view_direction(0.0), "back": upper.view_direction(180.0),
                 "side": upper.view_direction(-90.0), "three": upper.view_direction(-45.0),
                 "below": Vector((0.25, -0.55, -1.0)), "above": Vector((0.2, 0.6, 1.0))}
        for name, direction in views.items():
            upper.shoot(scene, os.path.join(raw, f"alone_{name}.png"), center, direction, 0.42, (900, 900))
        for obj in meshes:
            obj.hide_render = obj.name in ("Puffer", "Hair")
        apply_pose(rig, "apose")
        for name, yaw in (("front", -1.0), ("three", -44.1), ("side", -89.2), ("back", -178.5)):
            upper.shoot(scene, os.path.join(raw, f"worn_{name}.png"), Vector((0.0, 0.0, 0.95)),
                        upper.view_direction(yaw), 0.62, (900, 900))
        generator = random.Random(7)
        targets = [("waistband centre back", Vector((0.0, 0.05, 1.035))),
                   ("left front kick pleat", Vector((0.074, -0.13, 0.84))),
                   ("hem, right side", Vector((-0.16, 0.0, 0.83))),
                   ("waistband front", Vector((0.0, -0.115, 1.035))), ("hem from below", Vector((0.06, -0.08, 0.83))),
                   ("back panel seams", Vector((0.0, 0.11, 0.9)))]
        for number, (label, target) in enumerate(targets, start=1):
            yaw = generator.uniform(-180.0, 180.0)
            pitch = generator.uniform(-35.0, 35.0)
            direction = upper.view_direction(yaw)
            direction = (direction * math.cos(math.radians(pitch)) + Vector((0, 0, math.sin(math.radians(pitch))))
                         ).normalized()
            upper.shoot(scene, os.path.join(raw, f"close_{number}.png"), target, direction, 0.2, (800, 800))
            with open(os.path.join(raw, f"close_{number}.txt"), "w") as handle:
                handle.write(f"{label}: yaw {yaw:.0f}, pitch {pitch:.0f}")
        for obj in meshes:
            obj.hide_render = obj.name == "Hair"
        for pose in POSES[1:]:
            apply_pose(rig, pose)
            for label, direction in (("front", upper.view_direction(-20.0)), ("side", upper.view_direction(-80.0)),
                                     ("back", upper.view_direction(160.0))):
                upper.shoot(scene, os.path.join(raw, f"pose_{pose}_{label}.png"), Vector((0.0, -0.05, 0.92)),
                            direction, 0.75, (800, 800))
        upper.rest_pose(rig)
        for obj in meshes:
            obj.hide_render = False
        print("STAGE4 skirt renders in", raw)

    def blender_main():
        """Parse the arguments after `--` and run the build (and the review) or only the review renders."""
        arguments = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
        options = dict(argument[2:].split("=", 1) for argument in arguments if argument.startswith("--")
                       and "=" in argument)
        positional = [argument for argument in arguments if not argument.startswith("--")]
        if "render" in options:
            render_review(os.path.abspath(options["render"]))
            return
        if len(positional) != 2:
            raise SystemExit("usage: blender -b -P stage4_skirt.py -- IN.blend OUT.blend [--review=DIR]")
        output_path = os.path.abspath(positional[1])
        review = os.path.abspath(options.get("review", DEFAULT_REVIEW))
        build(os.path.abspath(positional[0]), output_path, review,
              float(options.get("leg-share", SKIRT["leg_share_hem"])))
        if "review" in options:
            environment = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
            script = os.path.abspath(__file__)
            for command in ([BLENDER, "-b", output_path, "--python-exit-code", "1", "-P", script, "--",
                             f"--render={review}"],
                            ["python3", os.path.join(TOOLS, "turnaround_check.py"), output_path,
                             os.path.join(review, "turnaround")],
                            ["python3", script, f"--sheets={review}"]):
                result = subprocess.run(command, capture_output=True, text=True, env=environment)
                print(result.stdout[-1500:])
                if result.returncode != 0:
                    raise RuntimeError(f"review step failed: {command[:4]}\n{result.stderr[-3000:]}")


# ----------------------------------------------------------------------------------------------------------------
# Review sheets (plain python3: OpenCV)
# ----------------------------------------------------------------------------------------------------------------

def measured_rows(image, mask, dark_limit=110):
    """Waistband top and seam rows of a normalised view, measured in a window of up to 50 columns centred on the
    skirt seen between the jacket fronts (the longest run of dark columns at rows 415-425 near the legs' centre):
    the first row below row 300 where the window is mostly dark, and the darkest line 8-25 rows below it (the
    drawn seam line or the model's crease). None when the puffer hides the skirt top."""
    import numpy as np
    import check_references as references
    centre = round(references.leg_centre(mask))
    dark_pixels = image.max(axis=2) < dark_limit
    columns = [column for column in range(centre - 120, centre + 120) if dark_pixels[415:426, column].all()]
    if not columns:
        return None, None
    run = max(np.split(np.array(columns), np.nonzero(np.diff(columns) > 1)[0] + 1), key=len)
    middle, half = int(run.mean()), min(25, (len(run) - 8) // 2)
    if half < 8:
        return None, None
    window = image[:, middle - half:middle + half].astype(float)
    dark = (window.max(axis=2) < dark_limit).mean(axis=1)
    candidates = [row for row in range(300, 520) if dark[row] > 0.5]
    if not candidates or candidates[0] > 420:
        return None, None
    top = candidates[0]
    brightness = window.mean(axis=(1, 2))
    seam = top + 8 + int(np.argmin(brightness[top + 8:top + 26]))
    return top, seam


def sheets(folder):
    """Compose the review sheets: the skirt alone against O3, the skirt region of every turnaround view (drawing |
    model, with the drawn and measured waistband and hem rows), close-ups, and the test poses with their
    intersection counts. Writes rows.json with the per-view rows."""
    import cv2
    import numpy as np
    sys.path.insert(0, os.path.join(PROJECT, "v3"))
    import check_references as references
    raw = os.path.join(folder, "raw")
    with open(os.path.join(folder, "checks.json")) as handle:
        report = json.load(handle)
    with open(os.path.join(folder, "turnaround", "turnaround.json")) as handle:
        turnaround = json.load(handle)

    def on_backdrop(image, value=(236, 233, 238)):
        """Composite an RGBA render over a pale backdrop."""
        alpha = image[:, :, 3:4].astype(float) / 255.0
        return (image[:, :, :3] * alpha + np.array(value, float) * (1 - alpha)).astype(np.uint8)

    def label(image, text, scale=0.8):
        """Write a caption on an image (top left)."""
        cv2.putText(image, text, (12, 32), cv2.FONT_HERSHEY_SIMPLEX, scale, (255, 255, 255), 5)
        cv2.putText(image, text, (12, 32), cv2.FONT_HERSHEY_SIMPLEX, scale, (30, 30, 160), 2)
        return image

    def fit_width(image, width):
        """Resize to a width, keeping the aspect ratio."""
        return cv2.resize(image, (width, round(image.shape[0] * width / image.shape[1])), interpolation=cv2.INTER_AREA)

    def raw_image(name):
        """A raw render composited on the backdrop."""
        return on_backdrop(cv2.imread(os.path.join(raw, name), cv2.IMREAD_UNCHANGED))

    # 1. skirt alone vs O3
    drawing = cv2.imread(os.path.join(PROJECT, "refs", "final", "O3_skirt.png"))
    o3_views = fit_width(drawing[40:440], 2400)
    alone = np.hstack([fit_width(label(raw_image(f"alone_{name}.png"), name), 600)
                       for name in ("front", "back", "side", "three")])
    inside = np.hstack([fit_width(label(raw_image(f"alone_{name}.png"), f"from {name} (lining, facing)"), 600)
                        for name in ("below", "above")])
    o3_details = fit_width(drawing[480:960, 640:], 1200)
    bottom = np.hstack([inside, fit_width(o3_details, 1200)[:600]])
    cv2.imwrite(os.path.join(folder, "skirt_vs_O3.png"),
                np.vstack([label(o3_views, "O3 drawing"), alone, bottom]))
    worn = np.hstack([fit_width(label(raw_image(f"worn_{name}.png"), f"worn, puffer hidden: {name}"), 600)
                      for name in ("front", "three", "side", "back")])
    cv2.imwrite(os.path.join(folder, "worn.png"), worn)

    # 2. turnaround skirt region with rows
    rows_report, panels = {}, []
    width = 420
    for view in turnaround:
        drawing = cv2.imread(os.path.join(references.TURNAROUND, f"flat_{view}.png"))
        drawing_mask, _ = references.silhouette(drawing)
        top, bottom_row = references.normaliser(drawing_mask)
        drawing_mask = references.normalise(drawing_mask.astype(np.uint8), top, bottom_row, cv2.INTER_NEAREST) > 0
        drawing = references.normalise(drawing, top, bottom_row, cv2.INTER_AREA)
        render_mask = cv2.imread(os.path.join(folder, "turnaround", f"model_{view}_mask.png"),
                                 cv2.IMREAD_UNCHANGED)[:, :, 3] > 127
        colour = cv2.imread(os.path.join(folder, "turnaround", f"model_{view}_colour.png"))
        top, bottom_row = references.normaliser(render_mask)
        render_mask = references.normalise(render_mask.astype(np.uint8), top, bottom_row, cv2.INTER_NEAREST) > 0
        colour = references.normalise(colour, top, bottom_row, cv2.INTER_AREA)
        drawn_top = drawn_seam = model_top = model_seam = None
        if view in ("front", "q45"):  # elsewhere the puffer hides the waistband in the drawings
            drawn_top, drawn_seam = measured_rows(drawing, drawing_mask)
            model_top, model_seam = measured_rows(colour, render_mask)
        hem = turnaround[view]["rows (of 1000, skull top to soles)"]["skirt hem"]
        rows_report[view] = {"waistband top": {"drawing": drawn_top, "model": model_top},
                             "waistband seam": {"drawing": drawn_seam, "model": model_seam},
                             "hem": hem, "iou": turnaround[view]["iou"]}
        crops = []
        for image, mask, values, tint in ((drawing, drawing_mask, (drawn_top, drawn_seam, hem["drawing"]), (0, 160, 0)),
                                          (colour, render_mask, (model_top, model_seam, hem["model"]), (200, 0, 200))):
            centre = round(references.leg_centre(mask))
            crop = np.full((260, width, 3), 236, np.uint8)
            source = image[300:560, max(centre - width // 2, 0):centre + width // 2]
            crop[:source.shape[0], :source.shape[1]] = source
            for value in values:
                if value is not None:
                    cv2.line(crop, (0, int(value) - 300), (60, int(value) - 300), tint, 2)
                    cv2.line(crop, (width - 60, int(value) - 300), (width, int(value) - 300), tint, 2)
            crops.append(cv2.resize(crop, (width * 2, 520), interpolation=cv2.INTER_CUBIC))
        caption = (f"{view}: top {drawn_top}/{model_top}  seam {drawn_seam}/{model_seam}  hem "
                   f"{hem['drawing']}/{hem['model']} (drawing/model)")
        panels.append(label(np.hstack(crops), caption, 0.75))
    cv2.imwrite(os.path.join(folder, "turnaround_skirt.png"), np.vstack(panels))
    with open(os.path.join(folder, "rows.json"), "w") as handle:
        json.dump(rows_report, handle, indent=1)

    # 3. close-ups
    tiles, number = [], 1
    while os.path.exists(os.path.join(raw, f"close_{number}.png")):
        with open(os.path.join(raw, f"close_{number}.txt")) as handle:
            caption = handle.read().strip()
        tiles.append(fit_width(label(raw_image(f"close_{number}.png"), caption, 0.7), 600))
        number += 1
    cv2.imwrite(os.path.join(folder, "closeups.png"),
                np.vstack([np.hstack(tiles[index:index + 3]) for index in range(0, len(tiles), 3)]))

    # 4. poses with counts
    pose_rows = []
    for pose in POSES[1:]:
        counts = report["intersections"][pose]
        caption = (f"{pose}: body-skirt {counts['body-skirt']['pairs']} pairs ({counts['body-skirt']['skirt faces']} "
                   f"faces), cardigan {counts['cardigan-skirt']['pairs']}, puffer {counts['puffer-skirt']['pairs']}")
        row = np.hstack([fit_width(raw_image(f"pose_{pose}_{side}.png"), 520) for side in ("front", "side", "back")])
        pose_rows.append(label(row, caption, 0.75))
    cv2.imwrite(os.path.join(folder, "poses.png"), np.vstack(pose_rows))
    print("SHEETS written to", folder)
    print("ROWS", json.dumps(rows_report))


if __name__ == "__main__":
    if upper.IN_BLENDER:
        blender_main()
    else:
        option = next((argument for argument in sys.argv[1:] if argument.startswith("--sheets=")), None)
        if option is None:
            raise SystemExit("usage: python3 stage4_skirt.py --sheets=DIR")
        sys.path.insert(0, os.path.join(PROJECT, "v3"))
        sheets(os.path.abspath(option.split("=", 1)[1]))
