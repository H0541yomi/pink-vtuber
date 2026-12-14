"""Check VRoid hair strands against how real hair hangs, so every hair round is judged on physics before the image
verifiers see it. The rules, their sources and how the limits were set are in v3/review/hair_flow.md; each check
names its rule (R1-R6). R1-R3 and R6 are hard physics (what holds the hair, the outline that follows, gravity,
what holds it below the head); R4-R5
(smooth bends, strands flowing together) only warn, because hair14, which the owner approved, has a few of those.

It reads the strand centre lines (control points) from a .vroid, so it runs right after v3/tools/hair_strands.py,
before the VRoid round trip, and the head surface from v3/tools/collision_surface.py --head.

Run:
    python3 v3/tools/hair_flow.py HAIR.vroid [--head=v3/work/head_surface.npz]
        [--garments=v3/work/s4_garments3_collision.npz] [--plot=OUT.png] [--layers=OUT.png]
Prints one line per check (PASS, FAIL or WARN, the worst value against its limit, the strands at fault) and exits 1
if R1, R2, R3 or R6 fails. --plot draws the strands from the front and from the side (face to the left), faulty points
red. --layers draws the strands as depth-sorted ribbons from behind and from the side (which covers which).
"""
import sys
import zipfile
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hair_strands as strands_tool  # noqa: E402

BENDING_LENGTH = 0.05  # metres over which gravity bends a single hair (Goldstein, Warren & Ball 2012: about 5 cm)
SHORT_RAPUNZEL = 4.0  # strands shorter than this many bending lengths (fringe, ahoge, clip ends) are stiff enough to
# keep their own shape, so R1 and R3 skip them
LAYER_MAX = 0.025  # R1: metres a long strand's centre line may sit outside where the head holds it or hangs it
SUPPORT_BINS = 72  # R1: compass sectors (5 degrees) of the hanging envelope around the head's vertical axis
SUPPORT_STEP = 0.005  # R1: metres between the envelope's height rows
OVERHANG_TOLERANCE = 0.005  # R2: metres the outline below the departure height may come in from the widest above it
NECK_DROP = 0.10  # R2: metres below the departure height over which the outline is checked (the neck, where
# nothing but the hair's own fall sets the outline; lower down the shoulders push it out anyway)
RISE_MAX = 0.01  # R3: metres a long strand may climb past its root zone (a wave may wiggle, the strand may not rise)
CLIP_RADIUS = 0.03  # metres around hair_strands.CLIP_POINT that count as the clip: the clamp is a new root (R3)
# and the gathered bundle may stand out there (R1)
BEND_RADIUS_MIN = 0.02  # R4: metres; tighter bends in a long strand's free part read as kinks and twist VRoid's ribbon
TIP_FREE = 2 * BENDING_LENGTH  # R4, R5: metres at a strand's end that carry no weight below them, so the tip may
# curl tighter and turn its own way
NEIGHBOUR_REACH = 0.03  # R5: metres (sideways and front-back) within which points of other strands count as neighbours
NEIGHBOUR_ANGLE_MAX = 40.0  # R5: degrees a long strand's direction may differ from its neighbours' mean direction
SPLIT_BOTTOM = 1.30  # R5: world z below which it looks (higher up, at the shoulders, hair splits to the front and
# the back, so neighbours may go different ways)
RESTING_MAX = 0.035  # R6: metres a long strand below the head may lie outside the hanging envelope of the head, the
# clip and the garments (hair_strands.SETTLE_LAYER, 2 cm drape clearance + 1 cm of hair on hair, plus 5 mm)
WARN_ONLY = ("R4", "R5")  # rules that list strands to look at instead of failing the hair
PLOT_SCALE = 800  # pixels per metre in the --plot image
LAYER_SCALE = 1600  # pixels per metre in the --layers image
RIBBON_WIDTH = 0.012  # metres a strand is drawn wide in --layers (about a VRoid hair ribbon)
SPHERE = np.array([[np.cos(ring) * np.cos(angle), np.cos(ring) * np.sin(angle), np.sin(ring)]
                   for ring in np.linspace(-0.5 * np.pi, 0.5 * np.pi, 13) for angle in np.linspace(0, 2 * np.pi, 24,
                                                                                                   endpoint=False)])


def load_strands(path):
    """Every strand of a .vroid as {uuid: world points (n, 3)}, in Blender world axes (x left of the character is
    +x, y back, z up)."""
    with zipfile.ZipFile(path) as reader:
        data = reader.read(strands_tool.vroid.DATA_ENTRY)
    return {uuid: strands_tool.to_world(positions) + strands_tool.frame_origin(positions)
            for uuid, _, positions, _, _ in strands_tool.all_strands(data)}


def nearest_surface(points, surface_points, surface_normals):
    """Signed distance of each point outside a surface given as oriented points: (point - nearest) . its normal."""
    distances = np.empty(len(points))
    squared = (surface_points ** 2).sum(axis=1)
    for start in range(0, len(points), 256):
        chunk = points[start:start + 256]
        nearest = ((chunk ** 2).sum(axis=1)[:, None] - 2 * chunk @ surface_points.T + squared[None]).argmin(axis=1)
        distances[start:start + 256] = np.einsum("ij,ij->i", chunk - surface_points[nearest], surface_normals[nearest])
    return distances


def arc_lengths(world):
    """Cumulative length along a strand's control points, starting at 0."""
    return np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(world, axis=0), axis=1))])


def clip_index(world):
    """Index of the strand point that enters the clip (the clamp), or None if the strand never reaches it."""
    near = np.nonzero(np.linalg.norm(world - strands_tool.CLIP_POINT, axis=1) < CLIP_RADIUS)[0]
    return int(near[-1]) if len(near) else None


def head_outline(head_points, height, band=0.005):
    """Half-width (largest |x|) of the head at a world height, or nan where the head has no surface."""
    level = head_points[np.abs(head_points[:, 2] - height) < band]
    return np.abs(level[:, 0]).max() if len(level) else np.nan


def hanging_envelope(supports, departure, bottom=None):
    """R1's and R6's hanging envelope: hair that leaves a support falls straight down, so at each height and compass
    sector around the head's vertical axis the furthest a hanging strand can be is the furthest any support reaches at
    that sector at or above that height. Rows run down to bottom (default NECK_DROP below departure). Returns a
    function giving each world point's distance outside it (inf above the supports, below bottom or in an empty
    sector, where only the distance to the surface counts); the function's axis attribute is the head's axis."""
    axis = supports[supports[:, 2] > departure][:, :2].mean(axis=0)
    top = supports[:, 2].max()
    rows = int((top - (departure - NECK_DROP if bottom is None else bottom)) / SUPPORT_STEP) + 1

    def polar(points):
        """Sector, distance from the axis and height row of each point."""
        offsets = points[:, :2] - axis
        sectors = np.floor((np.arctan2(offsets[:, 1], offsets[:, 0]) + np.pi) / (2 * np.pi) * SUPPORT_BINS)
        return sectors.astype(int) % SUPPORT_BINS, np.hypot(*offsets.T), ((top - points[:, 2]) / SUPPORT_STEP).astype(int)

    reach = np.full((rows, SUPPORT_BINS), -np.inf)
    sectors, radii, row_numbers = polar(supports)
    inside = (row_numbers >= 0) & (row_numbers < rows)
    np.maximum.at(reach, (row_numbers[inside], sectors[inside]), radii[inside])
    reach = np.maximum(reach, np.maximum(np.roll(reach, 1, axis=1), np.roll(reach, -1, axis=1)))
    reach = np.maximum.accumulate(reach, axis=0)

    def outside(points):
        """Distance of each point outside the envelope."""
        sectors, radii, row_numbers = polar(points)
        distances = np.full(len(points), np.inf)
        inside = (row_numbers >= 0) & (row_numbers < rows)
        distances[inside] = radii[inside] - reach[row_numbers[inside], sectors[inside]]
        return distances

    outside.axis = axis
    return outside


def check(strands, head, garments=None):
    """Run R1-R6 on {uuid: world points} (R6 only with garments, world points of the garment surfaces); returns
    [(rule, passed, summary, {uuid: faulty point indices})]."""
    head_points, head_normals = head["points"], head["normals"]
    heights = np.round(np.arange(head_points[:, 2].max(), head_points[:, 2].min(), -0.01), 3)
    widths = np.array([head_outline(head_points, height) for height in heights])
    departure = heights[np.nanargmax(widths)]  # the head's widest point: below it hair leaves the head and falls
    lengths = {uuid: arc_lengths(world) for uuid, world in strands.items()}
    long_strands = {uuid for uuid in strands if lengths[uuid][-1] >= SHORT_RAPUNZEL * BENDING_LENGTH}
    clamps = {uuid: clip_index(world) for uuid, world in strands.items()}
    results = []

    # R1 held or hanging: above the departure height a long strand lies on the head (or on the clip) inside a thin
    # layer, or hangs straight down from where it left it; anything further out has nothing holding it there
    supports = np.concatenate([head_points, strands_tool.CLIP_POINT + CLIP_RADIUS * SPHERE])
    support_normals = np.concatenate([head_normals, SPHERE])
    envelope = hanging_envelope(supports, departure)
    faults, worst = {}, (0.0, None)
    for uuid in long_strands:
        world = strands[uuid]
        on_head = (world[:, 2] > departure) & (lengths[uuid] > BENDING_LENGTH)  # the root zone keeps its growth direction
        if clamps[uuid] is not None:
            on_head &= np.linalg.norm(world - strands_tool.CLIP_POINT, axis=1) > CLIP_RADIUS
            beyond = np.arange(len(world)) > clamps[uuid]  # past the clamp the strand starts again, so a short end
            if lengths[uuid][-1] - lengths[uuid][clamps[uuid]] < SHORT_RAPUNZEL * BENDING_LENGTH:  # is stiff
                on_head &= ~beyond
        if not on_head.any():
            continue
        excess = np.full(len(world), -np.inf)
        excess[on_head] = np.minimum(nearest_surface(world[on_head], supports, support_normals),
                                     envelope(world[on_head]))
        if excess.max() > worst[0]:
            worst = (excess.max(), uuid)
        bad = np.nonzero(excess > LAYER_MAX)[0]
        if len(bad):
            faults[uuid] = bad
    results.append(("R1 held or hanging", not faults, f"worst {worst[0] * 100:.1f} cm out ({(worst[1] or '-')[:8]}), "
                    f"limit {LAYER_MAX * 100:.1f} cm", faults))

    # R2 outline: below the head's widest point the front outline never comes back in from the widest above it
    # (hair falls from its outermost point; a bulge that pinches back in is a mushroom, not hanging hair)
    every_point = np.concatenate(list(strands.values()))
    owners = np.concatenate([[uuid] * len(world) for uuid, world in strands.items()])
    indices = np.concatenate([np.arange(len(world)) for world in strands.values()])
    faults, widest_above, overhang, thickest = {}, 0.0, 0.0, 0.0
    for height, head_width in zip(heights, widths):
        if height < departure - NECK_DROP:
            break
        level = np.nonzero(np.abs(every_point[:, 2] - height) < 0.01)[0]
        if not len(level):
            continue
        outermost = level[np.abs(every_point[level, 0]).argmax()]
        width = abs(every_point[outermost, 0])
        if height >= departure:
            widest_above = max(widest_above, width)
            thickest = max(thickest, width - head_width if not np.isnan(head_width) else 0.0)
        elif widest_above - width > OVERHANG_TOLERANCE:
            overhang = max(overhang, widest_above - width)
            faults.setdefault(owners[outermost], []).append(indices[outermost])
    results.append(("R2 front outline", not faults, f"comes back in by {overhang * 100:.1f} cm below z {departure:.2f} "
                    f"(limit {OVERHANG_TOLERANCE * 100:.1f}); widest {thickest * 100:.1f} cm outside the head above "
                    f"it", faults))

    # R3 gravity: past its root zone (or the clip, a new root) a long strand never climbs
    faults, worst = {}, (0.0, None)
    for uuid in long_strands:
        world, along = strands[uuid], lengths[uuid]
        start = 0 if clamps[uuid] is None else clamps[uuid]
        free = np.nonzero(along - along[start] > BENDING_LENGTH)[0]
        free = free[free > start]
        if len(free) < 2:
            continue
        lowest_so_far = np.minimum.accumulate(world[free, 2])
        rise = world[free, 2] - lowest_so_far
        if rise.max() > worst[0]:
            worst = (rise.max(), uuid)
        bad = free[rise > RISE_MAX]
        if len(bad):
            faults[uuid] = bad
    results.append(("R3 gravity", not faults, f"worst climb {worst[0] * 100:.1f} cm ({(worst[1] or '-')[:8]}), "
                    f"limit {RISE_MAX * 100:.1f} cm", faults))

    # R4 smooth bends: no kinks in a long strand's free part (tip curl allowed)
    faults, worst = {}, (np.inf, None)
    for uuid in long_strands:
        world, along = strands[uuid], lengths[uuid]
        segments = np.diff(world, axis=0)
        segment_lengths = np.linalg.norm(segments, axis=1)
        keep = segment_lengths > 1e-6
        if keep.sum() < 3:
            continue
        units = segments / np.maximum(segment_lengths, 1e-9)[:, None]
        cosines = np.clip(np.einsum("ij,ij->i", units[:-1], units[1:]), -1.0, 1.0)
        radii = 0.5 * (segment_lengths[:-1] + segment_lengths[1:]) / np.maximum(np.arccos(cosines), 1e-9)
        points = np.arange(1, len(world) - 1)
        checked = (world[points, 2] < departure) & (along[points] < along[-1] - TIP_FREE)
        if clamps[uuid] is not None:
            checked &= np.abs(points - clamps[uuid]) > 1
        if not checked.any():
            continue
        tightest = radii[checked].min()
        if tightest < worst[0]:
            worst = (tightest, uuid)
        bad = points[checked & (radii < BEND_RADIUS_MIN)]
        if len(bad):
            faults[uuid] = bad
    results.append(("R4 smooth bends", not faults, f"tightest bend radius {worst[0] * 100:.1f} cm "
                    f"({(worst[1] or '-')[:8]}), limit {BEND_RADIUS_MIN * 100:.1f} cm", faults))

    # R5 flow together: below the shoulders a long strand runs the way its neighbours run (no flyaways, no loops)
    tangents = {uuid: np.gradient(world, axis=0) for uuid, world in strands.items()}
    for uuid in tangents:
        tangents[uuid] /= np.maximum(np.linalg.norm(tangents[uuid], axis=1, keepdims=True), 1e-9)
    free_owners = [uuid for uuid in long_strands]
    free_points = np.concatenate([strands[uuid] for uuid in free_owners])
    free_tangents = np.concatenate([tangents[uuid] for uuid in free_owners])
    free_labels = np.concatenate([[uuid] * len(strands[uuid]) for uuid in free_owners])
    faults, worst = {}, (0.0, None)
    for uuid in free_owners:
        world = strands[uuid]
        along = lengths[uuid]
        for index in np.nonzero((world[:, 2] < SPLIT_BOTTOM) & (along < along[-1] - TIP_FREE))[0]:
            near = ((np.abs(free_points[:, 2] - world[index, 2]) < 0.015)
                    & (np.hypot(*(free_points[:, :2] - world[index, :2]).T) < NEIGHBOUR_REACH)
                    & (free_labels != uuid))
            if near.sum() < 2:
                continue
            mean = free_tangents[near].sum(axis=0)
            angle = np.degrees(np.arccos(np.clip(tangents[uuid][index] @ mean / np.linalg.norm(mean), -1.0, 1.0)))
            if angle > worst[0]:
                worst = (angle, uuid)
            if angle > NEIGHBOUR_ANGLE_MAX:
                faults.setdefault(uuid, []).append(index)
    results.append(("R5 flow together", not faults, f"worst {worst[0]:.0f} degrees off the neighbours "
                    f"({(worst[1] or '-')[:8]}), limit {NEIGHBOUR_ANGLE_MAX:.0f}", faults))
    # R6 rests below the head: below the head's widest point long hair hangs from what holds it up (head, clip,
    # shoulders, back), so it lies at most a few layers outside them; a cone of hair flaring off the back floats
    if garments is not None:
        supports = np.concatenate([head_points, strands_tool.CLIP_POINT + strands_tool.SETTLE_CLIP_RADIUS * SPHERE,
                                   garments])
        lowest = min(world[:, 2].min() for world in strands.values())
        envelope = hanging_envelope(supports, departure, bottom=lowest - 0.01)
        faults, worst = {}, (0.0, None)
        for uuid in long_strands:
            world = strands[uuid]
            low = np.nonzero(world[:, 2] < departure)[0]
            if not len(low):
                continue
            excess = envelope(world[low])
            excess[~np.isfinite(excess)] = 0.0
            if excess.max() > worst[0]:
                worst = (excess.max(), uuid)
            if (excess > RESTING_MAX).any():
                faults[uuid] = low[excess > RESTING_MAX]
        results.append(("R6 rests below the head", not faults, f"worst {worst[0] * 100:.1f} cm outside its supports "
                        f"({(worst[1] or '-')[:8]}), limit {RESTING_MAX * 100:.1f} cm", faults))
    return results, departure


def plot(strands, head, results, path):
    """Draw the strands from the front (left) and from the side with the face to the left (right), faulty points red,
    the head grey."""
    def to_pixel(points, axis):
        """World points to image pixels for one view: axis 0 = front (x across), 1 = side (y across)."""
        across = points[:, 0] if axis == 0 else points[:, 1]  # her left (+x) on the viewer's right, back to the right
        return np.stack([(across + 0.3) * PLOT_SCALE + axis * 0.6 * PLOT_SCALE,
                         (1.70 - points[:, 2]) * PLOT_SCALE], axis=1).astype(np.int32)

    image = np.full((int(0.95 * PLOT_SCALE), int(1.2 * PLOT_SCALE), 3), 255, np.uint8)
    for axis in (0, 1):
        for pixel in to_pixel(head["points"], axis):
            cv2.circle(image, tuple(int(value) for value in pixel), 1, (215, 215, 215), -1)
        for world in strands.values():
            cv2.polylines(image, [to_pixel(world, axis)], False, (150, 120, 200), 1, cv2.LINE_AA)
        for rule, passed, _, faults in results:
            for uuid, faulty in faults.items():
                for pixel in to_pixel(strands[uuid][np.asarray(faulty, int)], axis):
                    cv2.circle(image, tuple(int(value) for value in pixel), 3, (0, 0, 230), -1)
    for row, (rule, passed, summary, _) in enumerate(results):
        cv2.putText(image, f"{rule}: {verdict(rule, passed)}", (10, 20 + 18 * row), cv2.FONT_HERSHEY_SIMPLEX,
                    0.5, (0, 140, 0) if passed else (0, 0, 200), 1, cv2.LINE_AA)
    cv2.imwrite(str(path), image)


def layers(strands, path):
    """Draw every strand as a ribbon, nearest last, from behind (left) and from her right side (right), so it shows
    which strands cover which before a VRoid round: strands through the clip red, the rest pink, darker further away."""
    views = (("back", lambda points: -points[:, 0], lambda points: points[:, 1], 0.0),
             ("side", lambda points: points[:, 1], lambda points: -points[:, 0], 0.36))
    image = np.full((int(0.75 * LAYER_SCALE), int(0.82 * LAYER_SCALE), 3), 40, np.uint8)
    for name, across, depth, offset in views:
        segments = []
        for world in strands.values():
            gathered = np.linalg.norm(world - strands_tool.CLIP_POINT, axis=1).min() < CLIP_RADIUS
            dense = np.concatenate([np.linspace(world[index], world[index + 1], 4, endpoint=False)
                                    for index in range(len(world) - 1)] + [world[-1:]])
            pixels = np.stack([(across(dense) + 0.18 + offset) * LAYER_SCALE, (1.70 - dense[:, 2]) * LAYER_SCALE], 1)
            distances = depth(dense)
            for index in range(len(dense) - 1):
                segments.append((distances[index], pixels[index], pixels[index + 1], gathered))
        segments.sort(key=lambda segment: segment[0])
        near, far = np.percentile([segment[0] for segment in segments], [99, 5])
        width = int(RIBBON_WIDTH * LAYER_SCALE)
        for distance, start, end, gathered in segments:
            shade = 0.45 + 0.55 * np.clip((distance - far) / (near - far), 0.0, 1.0)
            colour = (np.array([120, 90, 230] if gathered else [180, 160, 240]) * shade).astype(int).tolist()
            start, end = tuple(start.astype(int)), tuple(end.astype(int))
            cv2.line(image, start, end, (60, 40, 90), width + 3, cv2.LINE_AA)
            cv2.line(image, start, end, colour, width, cv2.LINE_AA)
        cv2.putText(image, name, (int(offset * LAYER_SCALE) + 10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    cv2.imwrite(str(path), image)


def verdict(rule, passed):
    """PASS, or FAIL for a hard rule and WARN for one in WARN_ONLY."""
    return "PASS" if passed else "WARN" if rule.split()[0] in WARN_ONLY else "FAIL"


def self_check():
    """R1-R5 on made-up hair: a cap of strands lying on a sphere passes; a puffed copy fails R1 and R2, a strand
    that climbs fails R3, a kinked one R4 and one that juts out sideways R5."""
    angles = np.linspace(0, 2 * np.pi, 400, endpoint=False)
    rings = np.linspace(-0.5 * np.pi, 0.5 * np.pi, 60)
    sphere = np.array([[np.cos(ring) * np.cos(angle), np.cos(ring) * np.sin(angle), np.sin(ring)]
                       for ring in rings for angle in angles])
    centre = np.array([0.0, 0.0, 1.50])
    head = {"points": centre + 0.09 * sphere, "normals": sphere}

    def strand(angle, puff=0.0, climb=False, kink=False, jut=False):
        """A long strand from the crown over the sphere at a compass angle, then straight down from its side."""
        direction = np.array([np.cos(angle), np.sin(angle), 0.0])
        over = [centre + (0.095 + puff * np.sin(t)) * (np.cos(t) * direction + [0, 0, np.sin(t)])
                for t in np.linspace(0.5 * np.pi, 0.0, 9)[1:]]
        down = [centre + 0.095 * direction + [0, 0, -0.02 * step] for step in range(1, 30)]
        world = np.array(over + down)
        if climb:
            world[25:, 2] += 0.05
        if kink:
            world[20, :2] += 0.03 * direction[:2]
        if jut:
            world[30:, :2] += 0.04 * np.arange(1, len(world) - 29)[:, None] * direction[:2]
        return world

    def failed(results):
        """The rules that failed."""
        return {rule.split()[0] for rule, passed, _, _ in results if not passed}

    cap = {f"s{index:02d}": strand(angle) for index, angle in enumerate(np.linspace(0, 2 * np.pi, 24, endpoint=False))}
    assert failed(check(cap, head)[0]) == set(), check(cap, head)[0]
    puffed = {uuid: strand(angle, puff=0.05) for uuid, angle in
              zip(cap, np.linspace(0, 2 * np.pi, 24, endpoint=False))}
    assert {"R1", "R2"} <= failed(check(puffed, head)[0])
    for name, flaw in (("R3", {"climb": True}), ("R4", {"kink": True}), ("R5", {"jut": True})):
        flawed = dict(cap, s00=strand(0.0, **flaw))
        assert name in failed(check(flawed, head)[0]), (name, check(flawed, head)[0])
    no_garments = np.zeros((0, 3))
    assert failed(check(cap, head, no_garments)[0]) == set()  # hanging straight down from the head rests
    flared = dict(cap, s00=strand(0.0, jut=True))  # 4 cm further out per point below the head: floats
    assert "R6" in failed(check(flared, head, no_garments)[0])


def main():
    """Command line: check one .vroid, print the results, optionally plot, exit 1 on any failure."""
    self_check()
    arguments = sys.argv[1:]
    head_path = next((argument.split("=", 1)[1] for argument in arguments if argument.startswith("--head=")),
                     "v3/work/head_surface.npz")
    plot_path = next((argument.split("=", 1)[1] for argument in arguments if argument.startswith("--plot=")), None)
    layers_path = next((argument.split("=", 1)[1] for argument in arguments if argument.startswith("--layers=")), None)
    garments_path = next((argument.split("=", 1)[1] for argument in arguments if argument.startswith("--garments=")),
                         "v3/work/s4_garments3_collision.npz")
    strands, head = load_strands(arguments[0]), np.load(head_path)
    results, departure = check(strands, head, np.load(garments_path)["points"])
    print(f"{arguments[0]}: {len(strands)} strands, head widest at z {departure:.2f}")
    for rule, passed, summary, faults in results:
        print(f"{verdict(rule, passed)} {rule}: {summary}"
              + (f"; strands {' '.join(sorted(uuid[:8] for uuid in faults))}" if faults else ""))
    if plot_path:
        plot(strands, head, results, plot_path)
        print(f"WROTE {plot_path}")
    if layers_path:
        layers(strands, layers_path)
        print(f"WROTE {layers_path}")
    sys.exit(0 if all(verdict(rule, passed) != "FAIL" for rule, passed, _, _ in results) else 1)


if __name__ == "__main__":
    main()
