"""List and edit VRoid hair-editor strands in a .vroid project without the GUI (fringe length, stray strands).

Each brush hair strand in v1model/data.bin is a message with a UUID (field 1), control points (repeated field 4)
and a label (field 7, "...BrushHairStrandIndexed:N"). A control point holds {1: position, 2: unit normal,
3: surface (u, v)}; each vector is a message of fixed32 floats. Positions are metres in a head frame (x left,
y up, z forward, origin near the crown). Matching the control points of pink_face9 to its exported hair mesh
gives world (Blender) = (-x, -z, y) + HEAD_ORIGIN, with a 5.6 mm median fit. Edits change only those floats, so
every message keeps its length and the app reads the file like its own save.

Run:
    python3 v3/tools/hair_strands.py IN.vroid --list
    python3 v3/tools/hair_strands.py IN.vroid OUT.vroid tip:UUID=PD lift:UUID=PD tuck:UUID extend:UUID=M sweep:UUID[=Z[:up]] hang:UUID[=X] [...]
tip: shorten the strand so its last control point sits PD pupil distances below the pupil line (negative =
above). lift: shorten so the tip rises by PD. tuck: pull the strand's sides in to just inside the outline of the
other strands between the brow and the chin. extend: lengthen the strand so its tip drops M metres: a wavy piece
is inserted at 70% of its length and the original tip (with its curl) moves to the new end; the strand's mesh
division count grows with its length so the waves stay smooth. Extending adds control points, so those strand
messages change length (VRoid accepts it; see v3/review/log.md). sweep[=Z]: make the strand part of the half-up:
below world height Z (default SWEEP_RELEASE) it turns back around the hair to CLIP_POINT (corner rounded), then
it hangs from the clip to its old tip height (with :up its end flips up out of the clip and arcs over instead). UUID may be a unique prefix.
hang:UUID[=X]: below the chin the strand falls straight down (|x| at most X metres), for front locks.
under:UUID lays a back strand under the half-up (pressed to UNDER_RADIUS above the clip, on the scalp with --settle),
so it shows only below it.
push:UUID=M moves the strand M metres forward below its root (fringe standing off the forehead).
--clump=N gathers the long strands (not hung ones) into N locks, before --puff and --collide.
--from=SOURCE.vroid takes every strand's geometry from SOURCE (same strands, for example the project before
earlier strand edits) and writes it, edited, into IN's other data. --puff=S moves the outer hair up to S metres
sideways between the crown and the ears (PUFF_BAND), after the edits and before the drape.
--settle=HEAD.npz (v3/tools/collision_surface.py --head) after the drape pulls long hair below the head in to at most
SETTLE_LAYER outside what holds it up (head, clip, garments), so the back hair does not flare out in a cone; then
the settled long hair waves in and out by DEPTH_WAVE as one curtain (wave_in_depth).
--collide=SURFACE.npz (from v3/tools/collision_surface.py) then drapes every strand that reaches below COLLIDE_TOP
over that surface: its lower part gets control points at most COLLIDE_STEP apart, and each is pushed out along the
local surface normal until it is COLLIDE_CLEARANCE outside. After extending, regenerate the hair bones in VRoid
(Edit Hair Bounce > Auto-generate Bone Group), or the new length has no bones.
"""
import struct
import sys
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import vroid_parameters as vroid  # noqa: E402

HEAD_ORIGIN = np.array([-0.0001, 0.0306, 1.6192])  # head frame origin in Blender world (pink_face9 fit)
PUPIL_DISTANCE = 0.0761  # metres between the iris centres (pink_face9)
PUPIL_HEIGHT = 1.4545 - HEAD_ORIGIN[2]  # pupil line in the head frame's y
TUCK_BAND = (-0.5, 1.5)  # tuck only between these heights, in pupil distances below the pupil line
TUCK_MARGIN = 0.08  # how far inside the other strands' outline a tucked strand ends up, in pupil distances
# Strands 83-94 (Side hair group) are stored in another frame: world = SIDE_ROTATION @ to_world(stored) + SIDE_ORIGIN,
# the head axes pitched 20 degrees (fit of all 12 guides to their ribbons in pink_hair43's exported mesh, 4 mm median).
# all_strands hands them out in the head frame and apply stores them back. hair12-43 assumed the head axes (a
# translation fit to pink_hair12, 7 mm, where they were short): long side strands landed up to 4 cm off, so the hung
# front locks floated in front of the chest and the back side strands were swept along tilted paths.
_SIDE_FIT = np.array([[0.9999, 0.0106, 0.0010], [-0.0102, 0.9393, 0.3428], [0.0027, -0.3428, 0.9394]])
SIDE_ROTATION = np.linalg.svd(_SIDE_FIT)[0] @ np.linalg.svd(_SIDE_FIT)[2]  # the fit, made exactly orthonormal
SIDE_ORIGIN = np.array([0.0013, 0.2605, 1.7226])
BODY_AXIS = np.array([0.0, 0.02])  # world (x, y) of the torso's vertical axis; extended strands fan out from it
EXTEND_CUT = 0.7  # fraction of a strand's length where the extension is inserted
EXTEND_STEP = 0.02  # metres of drop between inserted control points: 7 per wave, so the waves stay round (hair30 used
# 0.025 with 10 cm waves: 4 per wave read as zig-zag corners)
EXTEND_TURN = 0.05  # metres of drop over which the inserted piece turns from the strand's direction to downward
EXTEND_SPREAD = 0.06  # metres the inserted piece moves outward in all, so the hair fans out below the shoulders
EXTEND_SPREAD_DROP = 0.08  # metres of drop over which most of that outward movement happens (then it hangs)
WAVE_AMPLITUDE = 0.012  # metres, sideways (across the fan direction). hair26/27 used 0.025 (the drawings' 0.3-0.5 pupil
# distances) and it read as crumpled; the owner preferred hair14's gentle 0.012 (2026-12-10)
WAVE_DEPTH = 0.0  # metres, in and out from the body, a quarter wave behind, while extending. hair26/27 used 0.012:
# flat ribbons twisted and showed their edges; the settle would flatten it anyway (see DEPTH_WAVE)
WAVE_LENGTH = 0.14  # metres of drop per wave (hair30: 0.10)
WAVE_GROW = 0.25  # metres of drop over which the waves grow from nothing to full, so locks start straight below the
# shoulders and wave toward the tips
SPREAD_WEIGHTS = np.array([1.0, 0.3])  # fan out mostly sideways (world x), little backward (world y)
COLLIDE_TOP = 1.45  # world z; control points above it (face, fringe, crown) are never moved
COLLIDE_CLEARANCE = 0.02  # metres between a draped strand's centre line and the surface
COLLIDE_STEP = 0.025  # longest control segment below COLLIDE_TOP, so segments cannot cut through a bulge
COLLIDE_REACH = 0.12  # a point further than this from every surface sample is left alone
ROUND_PASSES = 6  # outward-only smoothing after a drape: hair bends over a bulge in an arc (hair46's thicker hood roll
# left 4 mm-radius corners where the strands met its top)
HANG_KEEP = 0.93  # share of a push carried to the next point down (2.5 cm), so hair falls off a bulge, not under it
SWEEP_RELEASE = 1.52  # default world z where a swept strand leaves its own path for the clip (ear tops: 1.48)
CLIP_POINT = np.array([0.0, 0.138, 1.50])  # world point on the back of the hair where the half-up gathers (the
# drawings put the clip 0.5-0.75 pupil distances above the eyes)
CLIP_HALF_WIDTH = 0.012  # metres from the centre where each side's swept strands enter the clip (on average)
CLIP_ENTRY_JITTER = 0.005  # metres each strand's entry moves sideways from that, so a side is a bundle, not a point
CLIP_ENTRY_RISE = (-0.02, 0.015)  # metres above CLIP_POINT where strands released at GATHER_HEIGHTS enter: higher
GATHER_HEIGHTS = (1.47, 1.60)  # release heights (world z) enter higher up the clip (the clip spans z 1.46-1.53), so
# a gathered side fans into the clip without crossing (hair33: every strand of a side entered one point, a thin rope;
# hair40 squeezed it to 2.4 cm with a 1.4 cm bulge: the clip only rose 4 mm further off the hair, blind review)
BUNDLE_DEPTH = 0.010  # metres the gathered strands stand out beside the clip. The same hair that covered a
# wide strip of scalp squeezes into the clip's width, so its layer must thicken there (cross-section conserved;
# hair42's 0.006 with SWEEP_SAG 0.004 read as a smooth dome the clip rests on, blind review preferred 0.010)
BUNDLE_REACH = (0.015, 0.03, 0.10)  # metres of arc before the clip: the bulge grows over the last 1.5 cm (the clip
# presses it flat), is full to 3 cm and gone by 10 cm
GATHER_FLOOR = 1.01  # hair-ellipsoid radius a swept arc never goes inside, so it lies on top of the strands laid under
UNDER_RADIUS = 0.985  # hair-ellipsoid radius under: strands are pressed to on the back of the head (head: up to 0.969)
UNDER_CLEARANCE = 0.004  # metres outside the head surface an under: strand stops: hair lies on the scalp, never in it
# (hair34-35 pressed to 0.97 sank into the skull in places and the dark scalp showed through as stripes)
UNDER_BAND = (1.42, 1.46)  # world z: under: strands are pressed fully above the 2nd height, free below the 1st
HAIR_CENTRE = np.array([0.0, 0.02, 1.50])  # ellipsoid fitted to the outer hair surface of pink_hair14 (sides, back,
HAIR_AXES = np.array([0.10, 0.12, 0.13])  # fringe and top within 5 mm); swept strands wrap around it
SWEEP_LIFT = 0.05  # how far a swept arc bulges out of that ellipsoid midway, in ellipsoid radii (about 5 mm), so it
# lies just on the strands still hanging at the side. Pulled to the clip, a strand is under tension and lies flat
# (v3/review/hair_flow.md R1); hair26-32 used 0.15 (1.5 cm) and, with --puff, stood 4-5 cm off the temples
SWEEP_SAG = 0.012  # metres a swept arc droops midway, so the gathered band has a scalloped lower edge (hair42 tried
# 0.004, taut; with it the band read as a smooth dome instead of hair pulled into the clip, blind review)
SWEEP_STEP = 0.025  # metres between control points along the swept part
SWEEP_ROUND = 0.06  # metres of the strand before the turn that may move when the turn is rounded
SWEEP_ROUND_PASSES = 8  # smoothing passes over the turn (about 5 cm of rounding)
TAIL_BACK = 0.03  # metres a tail moves backward in its first 10 cm below the clip, to lie on the back hair
TAIL_SPREAD = 0.07  # metres a tail fans out toward its own side (hair34: 0.05 for 14 tails; with 28 the gathered
# ends spread more, as a ponytail's swelling pressure widens it below the clamp)
SETTLE_TOP = 1.47  # world z of the head's widest point: below it long hair hangs from whatever holds it up
SETTLE_LAYER = 0.03  # metres a strand's centre line may lie outside the hanging envelope of the head, clip and
# garments below SETTLE_TOP: COLLIDE_CLEARANCE plus 1 cm of hair lying on hair. hair14-35 flared 10-13 cm behind her
# back (a cone of hair that nothing holds up; v3/review/hair_flow.md R6)
SETTLE_CLIP_RADIUS = 0.01  # metres around CLIP_POINT that hold hair up for the settle (where the strands enter;
# hair_flow's 3 cm clip region is the bundle that may stand out above it, not a support below it)
SETTLE_BLEND = 0.05  # metres below SETTLE_TOP over which the settle grows to full
SETTLE_ROUNDS = 6  # settle passes; each pulls in what is still outside, smoothed (the smoothing lowers the peaks)
DEPTH_WAVE = 0.008  # metres the settled hair waves in and out from the body (wave_in_depth), so its back edge is not
# a straight slab in profile (hair36, both reviewers); 0.008 over WAVE_LENGTH tilts a ribbon at most 20 degrees
# (hair26/27's 0.012 over 10 cm, 37 degrees, showed ribbon edges)
DEPTH_WAVE_START = 0.10  # metres below SETTLE_TOP where the depth waves (and the thinner layer under them) begin:
# over the neck and shoulders tension holds the hair flat (hair37/39 thinned the layer there and pinched the outline)
DEPTH_PHASE_WIDTH = 0.5  # metres across the body per half wave of the depth waves' phase: the whole curtain waves in
# and out nearly together (hair38 used WAVE_PHASE_WIDTH and a per-strand jitter: neighbours crossed, the middle of
# the back read as crumpled, and the outermost strands of every phase still made a straight edge in profile)
SETTLE_SMOOTHING = 4  # [1/4, 1/2, 1/4] passes over the pull per round: about 5 cm at 2.5 cm points (hair15-35's
# shoulders: an unsmoothed pull bent the side hair at 1.2 cm radius where the shoulder starts holding it)
TAIL_REST = 0.006  # metres a gathered tail's centre line lies behind the back-most hair under it
TAIL_REST_DROP = 0.04  # metres below the clip over which a tail settles onto that hair (hair34's tails hung at one
# depth from the clip and stood 1-3 cm off the back hair: a curtain behind her)
TAIL_SPREAD_DROP = 0.15  # metres of drop over which most of that fanning happens
SPRAY_LENGTH = 0.11  # metres of a flipped-up end: from the clip it rises about one bending length (5 cm of strand,
# 3 cm up), then gravity arcs it over and down, fanning to its side (hair26-32 rose all 11 cm: a spike, R3)
CLUMP_TOP = 1.35  # world z where long strands start gathering into locks
CLUMP_FULL = 1.15  # world z from which the gathering pull is full
CLUMP_PULL = 0.5  # share of the way each strand moves toward its lock's centre line (1 = all on one line)
LONG_TIP = 1.30  # world z: strands ending below it count as long hair (--clump, wave_in_depth)
PUSH_EASE = 0.07  # metres below a pushed strand's root over which the push grows to full (the fringe flares at
# eyebrow height, not at the crown)
WAVE_PHASE_WIDTH = 0.15  # metres of sideways tip offset per half wave of phase: neighbours wave nearly in step,
# so the curtain stays closed; a +-0.3 rad per-strand jitter keeps it from looking combed
HANG_TOP = 1.38  # world z (the chin) below which a hung front lock falls straight down
FRONT_RADIUS = 0.012  # metres (x and z) around a hung lock's point within which drape_front looks for the garment front
FRONT_CLEARANCE = 0.016  # metres between a hung lock's guide line and the garment front. VRoid builds a hung lock's
# mesh up to 17 mm behind its guide (the strand's curved cross-section), so at 0.006 (hair43-44) the back of each lock's
# lower 6 cm sank up to 12 mm into the cardigan and the locks looked cut off at the bust; at 0.016 the back rests on it.
# (hair29 used 0.02 and a 1.5 cm window: ~5 cm off the hood-to-bust slope; hair30-42 0.015 with sideways ribbons and
# the Side hair frame bug, which was the real cause of the "floating wires".)
HANG_BLEND = 0.05  # metres of drop over which it eases from its own path into the straight fall
PUFF_BAND = (1.42, 1.49, 1.55, 1.61)  # world z: the puff grows from 0 at the 4th height to full at the 3rd, stays
# full down to the 2nd and is gone at the 1st (crown to ear: the drawings are 0.3-0.5 pupil distances wider there)
PUFF_REACH = (0.05, 0.10)  # |x| where the puff starts and where it is full, so outer layers move more than inner


def vector_of(fields):
    """Float components {field: value} of a vector message (a zero component is stored by leaving it out)."""
    return {field: struct.unpack("<f", value)[0] for field, wire, value in fields if wire == 5}


def strand_label(fields):
    """The strand label if a parsed message is a brush hair strand, else None."""
    for field, wire, value in fields:
        if field == 7 and wire == 2 and b"BrushHairStrandIndexed" in value:
            return value.decode("utf-8", "replace")
    return None


def read_strand(fields):
    """Positions, normals and surface coordinates of a strand message as float arrays."""
    positions, normals, surfaces = [], [], []
    for field, wire, value in fields:
        if field != 4:
            continue
        parts = {part_field: vector_of(vroid.parse(part_value)) for part_field, _, part_value in vroid.parse(value)}
        positions.append([parts[1].get(axis, 0.0) for axis in (1, 2, 3)])
        normals.append([parts[2].get(axis, 0.0) for axis in (1, 2, 3)])
        surfaces.append([parts[3].get(axis, 0.0) for axis in (1, 2)])
    return np.array(positions), np.array(normals), np.array(surfaces)


def write_vector(value, components):
    """Re-encode a vector message with new float components; fields absent before (zero) stay absent if still
    zero, so the message length only changes when a zero becomes non-zero."""
    fields = vroid.parse(value)
    present = {field for field, _, _ in fields}
    out = []
    for axis, component in enumerate(components, start=1):
        if axis in present or abs(component) > 1e-9:  # frame conversions leave ~1e-17 where VRoid stored 0
            out.append((axis, 5, struct.pack("<f", component)))
    return vroid.serialize(out)


def write_strand(fields, positions, normals, surfaces, divisions=None):
    """Return the strand's fields with new control points; when there are more points than before, each extra
    point is encoded like the last saved one. divisions, if given, replaces the mesh division count (field 3 >
    3 > 7)."""
    templates = [value for field, _, value in fields if field == 4]
    points = []
    for point in range(len(positions)):
        parts = []
        for part_field, part_wire, part_value in vroid.parse(templates[min(point, len(templates) - 1)]):
            new_value = {1: positions, 2: normals, 3: surfaces}[part_field][point]
            parts.append((part_field, part_wire, write_vector(part_value, new_value)))
        points.append((4, 2, vroid.serialize(parts)))
    out = []
    for field, wire, value in fields:
        if field == 4:
            if points:  # the saved points are contiguous: emit the new list in their place
                out.extend(points)
                points = []
            continue
        if field == 3 and divisions is not None:
            value = set_divisions(value, divisions)
        out.append((field, wire, value))
    return out


def divisions_of(fields):
    """Mesh division count of a strand (field 3 > 3 > 7), or None."""
    for field, _, value in fields:
        if field == 3:
            for sub_field, _, sub_value in vroid.parse(value):
                if sub_field == 3:
                    for inner_field, _, inner_value in vroid.parse(sub_value):
                        if inner_field == 7:
                            return vroid.parse(inner_value)[0][2]
    return None


def set_divisions(parameters, divisions):
    """Strand parameter message (field 3) with a new mesh division count."""
    out = []
    for sub_field, sub_wire, sub_value in vroid.parse(parameters):
        if sub_field == 3:
            inner = [(field, wire, vroid.serialize([(1, 0, divisions)]) if field == 7 else value)
                     for field, wire, value in vroid.parse(sub_value)]
            sub_value = vroid.serialize(inner)
        out.append((sub_field, sub_wire, sub_value))
    return vroid.serialize(out)


def is_side(positions):
    """Whether stored points are in the Side hair frame: those strands start far from the head origin."""
    return np.linalg.norm(positions[0]) > 0.1


def side_to_head(positions, normals):
    """A Side hair strand's stored points and normals, in the head frame."""
    world = to_world(positions) @ SIDE_ROTATION.T + SIDE_ORIGIN
    return from_world(world - HEAD_ORIGIN), from_world(to_world(normals) @ SIDE_ROTATION.T)


def head_to_side(positions, normals):
    """Inverse of side_to_head: head-frame points and normals as a Side hair strand stores them."""
    world = to_world(positions) + HEAD_ORIGIN
    return from_world((world - SIDE_ORIGIN) @ SIDE_ROTATION), from_world(to_world(normals) @ SIDE_ROTATION)


def all_strands(data):
    """Every strand as (uuid, label, positions, normals, surfaces), in file order, all in the head frame."""
    found = []

    def callback(fields, field_number):
        """Collect strand messages."""
        label = strand_label(fields)
        if label:
            uuid = fields[0][2].decode("ascii", "replace")
            positions, normals, surfaces = read_strand(fields)
            if is_side(positions):
                positions, normals = side_to_head(positions, normals)
            found.append((uuid, label, positions, normals, surfaces))
        return None

    vroid.visit(data, callback)
    return found


def to_pupil_units(position, origin=HEAD_ORIGIN):
    """Front-view (x, y) of a strand point in pupil distances: x to the viewer's right, y down from the pupil line.
    origin is the world origin of the frame the point is stored in (see frame_origin)."""
    position = position + from_world((origin - HEAD_ORIGIN)[None])[0]
    return -position[0] / PUPIL_DISTANCE, -(position[1] - PUPIL_HEIGHT) / PUPIL_DISTANCE


def resample(positions, normals, surfaces, keep):
    """Cut a strand to the fraction keep of its length and spread its points evenly over what is left, in the same
    arc-length proportions, interpolating normals and surface coordinates (u wraps at 1)."""
    lengths = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(positions, axis=0), axis=1))])
    targets = lengths * keep
    unwrapped = surfaces.copy()
    unwrapped[:, 0] = np.unwrap(surfaces[:, 0] * 2 * np.pi) / (2 * np.pi)

    def at(values):
        """Interpolate each column of values at the target lengths."""
        return np.stack([np.interp(targets, lengths, column) for column in values.T], axis=1)

    new_normals = at(normals)
    new_normals /= np.linalg.norm(new_normals, axis=1, keepdims=True)
    new_surfaces = at(unwrapped)
    new_surfaces[:, 0] %= 1.0
    return at(positions), new_normals, new_surfaces


def shorten_to(positions, normals, surfaces, tip_height):
    """Shorten a strand so its tip ends at tip_height (head-frame y), found by bisection on the kept length."""
    low, high = 0.3, 1.0
    for _ in range(40):
        middle = (low + high) / 2
        if resample(positions, normals, surfaces, middle)[0][-1, 1] < tip_height:
            high = middle
        else:
            low = middle
    return resample(positions, normals, surfaces, (low + high) / 2)


def frame_origin(positions):
    """World position of the frame a strand is stored in: Side hair strands start far from the head origin."""
    return SIDE_ORIGIN if np.linalg.norm(positions[0]) > 0.1 else HEAD_ORIGIN


def to_world(vectors):
    """Head-frame axes (x left, y up, z forward) to Blender world axes (x, y back, z up), without the origin."""
    return np.stack([-vectors[:, 0], -vectors[:, 2], vectors[:, 1]], axis=1)


def from_world(vectors):
    """Inverse of to_world."""
    return np.stack([-vectors[:, 0], vectors[:, 2], -vectors[:, 1]], axis=1)


def extend(positions, normals, surfaces, drop, phase):
    """Lengthen a strand so its tip drops by drop metres. A piece is inserted at the control point nearest
    EXTEND_CUT of the length: it leaves in the strand's own direction, turns downward over EXTEND_TURN, moves out
    from the body axis by EXTEND_SPREAD and waves sideways (starting at phase, radians). Points after the cut keep their shape and
    move down with the end of the piece. Normals of inserted points copy the cut point; v of the surface coordinate
    keeps growing at the strand's own rate per metre, u stays. Returns the new arrays."""
    lengths = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(positions, axis=0), axis=1))])
    cut = int(np.clip(np.argmin(np.abs(lengths - EXTEND_CUT * lengths[-1])), 1, len(positions) - 2))
    world = to_world(positions)
    direction = world[cut] - world[cut - 1]
    rate = direction[:2] / max(-direction[2], 1e-6)  # sideways metres per metre of drop, at most 1 (45 degrees)
    rate /= max(1.0, np.linalg.norm(rate))
    outward = world[cut, :2] - (BODY_AXIS - frame_origin(positions)[:2])
    outward /= np.linalg.norm(outward)
    across = np.array([-outward[1], outward[0]])
    radial = outward.copy()
    outward = outward * SPREAD_WEIGHTS
    count = max(1, int(np.ceil(drop / EXTEND_STEP)))
    falls = drop * np.arange(1, count + 1) / count
    turn = 1 - np.exp(-falls / EXTEND_TURN)
    grow = turn * np.minimum(1.0, falls / WAVE_GROW)
    wave = WAVE_AMPLITUDE * grow * (np.sin(2 * np.pi * falls / WAVE_LENGTH + phase) - np.sin(phase))
    depth = WAVE_DEPTH * grow * (np.cos(2 * np.pi * falls / WAVE_LENGTH + phase) - np.cos(phase))
    spread = EXTEND_SPREAD * (1 - np.exp(-falls / EXTEND_SPREAD_DROP))
    sideways = (rate[None] * EXTEND_TURN * turn[:, None] + outward[None] * spread[:, None]
                + across[None] * wave[:, None] + radial[None] * depth[:, None])
    inserted = world[cut] + np.concatenate([sideways, -falls[:, None]], axis=1)
    shift = inserted[-1] - world[cut]
    new_world = np.concatenate([world[:cut + 1], inserted[:-1], world[cut:] + shift])
    new_normals = np.concatenate([normals[:cut + 1], np.repeat(normals[cut:cut + 1], count - 1, axis=0),
                                  normals[cut:]])
    unwrapped = surfaces.copy()
    unwrapped[:, 0] = np.unwrap(surfaces[:, 0] * 2 * np.pi) / (2 * np.pi)
    v_rate = (unwrapped[-1, 1] - unwrapped[0, 1]) / lengths[-1]
    added = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(inserted, axis=0), axis=1))])
    added += np.linalg.norm(inserted[0] - world[cut])
    inserted_surfaces = np.stack([np.full(count - 1, unwrapped[cut, 0]), unwrapped[cut, 1] + v_rate * added[:-1]], 1)
    tail = unwrapped[cut:] + [0.0, v_rate * added[-1]]
    new_surfaces = np.concatenate([unwrapped[:cut + 1], inserted_surfaces, tail])
    new_surfaces[:, 0] %= 1.0
    return from_world(new_world), new_normals, new_surfaces


def sweep(positions, normals, surfaces, phase, release_height=SWEEP_RELEASE, spray=False):
    """Make a strand part of the half-up: keep its own path down to release_height (world z), then wrap it back
    around the hair ellipsoid to the clip (entering on its own side, bulging SWEEP_LIFT out and drooping SWEEP_SAG
    midway), round that corner over SWEEP_ROUND (a sharp turn twists VRoid's hair ribbon), and hang it from the clip
    to its old tip height, fanning toward its side and waving (from phase, radians). With spray the end flips up out
    of the clip and arcs over instead (SPRAY_LENGTH), like the loose ends above a claw clip. Normals face out of the ellipsoid (backward on the
    tail); u turns to the back of the head (0.5) and v keeps growing at the strand's own rate. Returns the new arrays."""
    origin = frame_origin(positions)
    world = to_world(positions) + origin
    release = int(np.argmax(world[:, 2] <= release_height))
    if release == 0:
        raise SystemExit("sweep: the strand must start above the release height and end below it")
    weight = (world[release - 1, 2] - release_height) / (world[release - 1, 2] - world[release, 2])
    start = world[release - 1] + weight * (world[release] - world[release - 1])
    side = np.sign(start[0]) or 1.0
    clip = clip_entry(release_height, side, phase)
    start_unit, clip_unit = (start - HAIR_CENTRE) / HAIR_AXES, (clip - HAIR_CENTRE) / HAIR_AXES
    start_direction = start_unit / np.linalg.norm(start_unit)
    clip_direction = clip_unit / np.linalg.norm(clip_unit)
    angle = np.arccos(np.clip(start_direction @ clip_direction, -1.0, 1.0))
    steps = np.linspace(0.0, 1.0, 50)[1:]
    directions = (np.sin((1 - steps) * angle)[:, None] * start_direction
                  + np.sin(steps * angle)[:, None] * clip_direction) / np.sin(angle)
    radii = ((1 - steps) * np.linalg.norm(start_unit) + steps * np.linalg.norm(clip_unit)
             + SWEEP_LIFT * np.sin(np.pi * steps))
    radii = np.maximum(radii, radii + smoothstep(steps / 0.2) * (GATHER_FLOOR - radii))  # out to the floor early on
    radii[-1] = np.linalg.norm(clip_unit)  # the clip holds the strand where it enters
    # the bundle beside the clip bulges as one mass: every gathered strand lifts alike, so neighbours stay side by side
    # (hair35 lifted them by layer and the scalp showed between the lifted and the unlifted)
    metres = np.linalg.norm(HAIR_AXES * directions, axis=1)  # metres per unit of ellipsoid radius, per direction
    before_clip = (1 - steps) * angle * metres.mean()  # rough arc length still to go
    reach_flat, reach_full, reach_gone = BUNDLE_REACH
    bulge = BUNDLE_DEPTH * smoothstep(before_clip / reach_flat) * (
        1 - smoothstep((before_clip - reach_full) / (reach_gone - reach_full)))
    radii += bulge / metres
    arc = HAIR_CENTRE + HAIR_AXES * directions * radii[:, None] - [0.0, 0.0, 1.0] * (SWEEP_SAG * np.sin(np.pi * steps))[:, None]
    rough = np.concatenate([world[:release], [start], arc])
    rough_lengths = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(rough, axis=0), axis=1))])
    shares = np.linspace(0.0, rough_lengths[-1], max(4, int(np.ceil(rough_lengths[-1] / SWEEP_STEP))) + 1)
    swept = np.stack([np.interp(shares, rough_lengths, column) for column in rough.T], axis=1)
    corner = rough_lengths[release]
    loose = np.nonzero((shares > corner - SWEEP_ROUND) & (shares < rough_lengths[-1] - 1e-9))[0]
    surface_radii = np.linalg.norm((swept - HAIR_CENTRE) / HAIR_AXES, axis=1)
    for _ in range(SWEEP_ROUND_PASSES):
        smoothed = swept.copy()
        smoothed[loose] = 0.25 * swept[loose - 1] + 0.5 * swept[loose] + 0.25 * swept[loose + 1]
        swept = smoothed
    units = (swept - HAIR_CENTRE) / HAIR_AXES
    units *= (np.maximum(surface_radii, np.linalg.norm(units, axis=1)) / np.linalg.norm(units, axis=1))[:, None]
    swept = HAIR_CENTRE + HAIR_AXES * units
    swept_normals = (swept - HAIR_CENTRE) / HAIR_AXES ** 2
    swept_normals /= np.linalg.norm(swept_normals, axis=1, keepdims=True)
    if spray:
        tail_count = 6
        along_spray = np.arange(1, tail_count + 1) / tail_count
        outward = 0.35 + 0.2 * np.sin(phase)  # neighbouring ends fan out by different amounts
        tail = clip + SPRAY_LENGTH * np.stack([side * (outward * along_spray + 0.15 * along_spray ** 2),
                                               0.3 * along_spray - 0.45 * along_spray ** 2,
                                               1.2 * along_spray - 1.35 * along_spray ** 2], axis=1)
        tail_normal = np.array([side * 0.5, 1.0, 0.3]) / np.linalg.norm([0.5, 1.0, 0.3])
    else:
        drop = clip[2] - world[-1, 2]
        tail_count = max(0, int(np.ceil(drop / EXTEND_STEP)))
        falls = drop * np.arange(1, tail_count + 1) / max(tail_count, 1)
        wave = WAVE_AMPLITUDE * (1 - np.exp(-falls / EXTEND_TURN)) * np.minimum(1.0, falls / WAVE_GROW) * (np.sin(2 * np.pi * falls / WAVE_LENGTH + phase)
                                                                      - np.sin(phase))
        depth = WAVE_DEPTH * (1 - np.exp(-falls / EXTEND_TURN)) * (np.cos(2 * np.pi * falls / WAVE_LENGTH + phase)
                                                                   - np.cos(phase))
        fan = side * TAIL_SPREAD * np.cos(phase)  # tails fan both ways, so no gap opens down the middle
        tail = clip + np.stack([fan * (1 - np.exp(-falls / TAIL_SPREAD_DROP)) + wave,
                                TAIL_BACK * (1 - np.exp(-falls / 0.05)) + depth, -falls], axis=1)
        tail_normal = np.array([side * 0.3, 1.0, 0.0]) / np.hypot(0.3, 1.0)
    new_world = np.concatenate([swept, tail])
    new_normals = np.concatenate([swept_normals, np.tile(tail_normal, (tail_count, 1))])
    unwrapped = surfaces.copy()
    unwrapped[:, 0] = np.unwrap(surfaces[:, 0] * 2 * np.pi) / (2 * np.pi)
    lengths = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(world, axis=0), axis=1))])
    v_rate = (unwrapped[-1, 1] - unwrapped[0, 1]) / lengths[-1]
    own_u = np.interp(np.minimum(shares, lengths[release - 1] + weight * (lengths[release] - lengths[release - 1])),
                      lengths, unwrapped[:, 0])
    back_u = 0.5 + np.round(own_u[-1] - 0.5)
    turned = np.clip((shares - corner) / (rough_lengths[-1] - corner), 0.0, 1.0)
    u = np.concatenate([own_u + (back_u - own_u) * turned, np.full(tail_count, back_u)])
    new_lengths = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(new_world, axis=0), axis=1))])
    new_surfaces = np.stack([u % 1.0, unwrapped[0, 1] + v_rate * new_lengths], axis=1)
    return from_world(new_world - origin), from_world(new_normals), new_surfaces

def clip_entry(release_height, side, phase):
    """Where a swept strand enters the clip, so a gathered side is a fanned bundle instead of one point: strands
    released higher enter higher (GATHER_HEIGHTS to CLIP_ENTRY_RISE), on their own side, jittered by phase."""
    rank = np.clip((release_height - GATHER_HEIGHTS[0]) / (GATHER_HEIGHTS[1] - GATHER_HEIGHTS[0]), 0.0, 1.0)
    rise = CLIP_ENTRY_RISE[0] + rank * (CLIP_ENTRY_RISE[1] - CLIP_ENTRY_RISE[0])
    return CLIP_POINT + [side * (CLIP_HALF_WIDTH + CLIP_ENTRY_JITTER * np.sin(phase)), 0.0, rise]


def smoothstep(values):
    """Smooth 0-to-1 ramp of values already scaled to [0, 1] (clipped outside)."""
    values = np.clip(values, 0.0, 1.0)
    return values * values * (3 - 2 * values)


def under(positions, head=None):
    """Lay a hanging back strand under the half-up: on the back of the head, from the crown down to UNDER_BAND, its
    points come in to UNDER_RADIUS of the hair ellipsoid (never out), so the gathered strands (GATHER_FLOOR) lie on
    top of it and it shows only below the clip, like hair from under the part. With head (points, normals of the head
    surface) a point stops UNDER_CLEARANCE outside the scalp (or where it was, if it was closer). Returns new
    positions."""
    origin = frame_origin(positions)
    world = to_world(positions) + origin
    units = (world - HAIR_CENTRE) / HAIR_AXES
    radius = np.linalg.norm(units, axis=1)
    weight = (smoothstep((world[:, 2] - UNDER_BAND[0]) / (UNDER_BAND[1] - UNDER_BAND[0]))
              * smoothstep((world[:, 1] - HAIR_CENTRE[1]) / 0.03))  # back half of the head only
    scale = 1 + weight * (np.minimum(radius, UNDER_RADIUS) / radius - 1)
    pressed = HAIR_CENTRE + HAIR_AXES * units * scale[:, None]
    if head is not None:
        import hair_flow  # here, not at the top: hair_flow imports this module
        was = hair_flow.nearest_surface(world, *head)
        now = hair_flow.nearest_surface(pressed, *head)
        floor = np.minimum(was, UNDER_CLEARANCE)
        sunk = now < floor - 1e-6
        share = np.where(sunk, (was - floor) / np.maximum(was - now, 1e-9), 1.0)  # how far along the press to stop
        pressed = world + share[:, None] * (pressed - world)
    return from_world(pressed - origin)


def hang(positions, phase, limit=None):
    """Make a front lock fall straight down onto the chest instead of fanning out: below HANG_TOP each point's world x
    eases over HANG_BLEND to the strand's own x at HANG_TOP, with |x| held to at most limit, plus a small sideways
    wave (from phase, radians). Depth (y) may not come further forward than at HANG_TOP, so a tip curl cannot stand
    off the chest; the drape (--collide) then lays the lock on the jacket. Returns new positions."""
    origin = frame_origin(positions)
    world = to_world(positions) + origin
    below = np.nonzero(world[:, 2] <= HANG_TOP)[0]
    if len(below) == 0 or below[0] == 0:
        return positions
    first = below[0]
    weight = (world[first - 1, 2] - HANG_TOP) / (world[first - 1, 2] - world[first, 2])
    anchor = world[first - 1, 0] + weight * (world[first, 0] - world[first - 1, 0])
    depth = world[first - 1, 1] + weight * (world[first, 1] - world[first - 1, 1])  # forward is -y
    if limit is not None:
        anchor = np.sign(anchor) * min(abs(anchor), limit)
    falls = HANG_TOP - world[first:, 2]
    blend = smoothstep(falls / HANG_BLEND)
    wave = 0.5 * WAVE_AMPLITUDE * (np.sin(2 * np.pi * falls / WAVE_LENGTH + phase) - np.sin(phase))
    world[first:, 0] = (1 - blend) * world[first:, 0] + blend * (anchor + wave)
    world[first:, 1] = (1 - blend) * world[first:, 1] + blend * np.maximum(world[first:, 1], depth)
    return from_world(world - origin)


def puff(positions, amount):
    """Give the hair volume between the crown and the ears: move points sideways (world x, away from the centre
    line) by amount metres, scaled by the PUFF_BAND height profile and by how far out the point already is
    (PUFF_REACH). Returns new positions."""
    origin = frame_origin(positions)
    world = to_world(positions) + origin
    low, full_low, full_high, high = PUFF_BAND
    height = world[:, 2]
    profile = np.where(height > full_high, smoothstep((high - height) / (high - full_high)),
                       smoothstep((height - low) / (full_low - low)))
    reach = smoothstep((np.abs(world[:, 0]) - PUFF_REACH[0]) / (PUFF_REACH[1] - PUFF_REACH[0]))
    world[:, 0] += np.sign(world[:, 0]) * amount * profile * reach
    return from_world(world - origin)


def push(positions, amount):
    """Stand a fringe strand off the forehead: move every point forward (world -y) by amount metres, growing from 0
    at the root to full PUSH_EASE lower. Forward only, so side strands do not swing over the eyes in profile.
    Returns new positions."""
    origin = frame_origin(positions)
    world = to_world(positions) + origin
    world[:, 1] -= amount * smoothstep((world[0, 2] - world[:, 2]) / PUSH_EASE)
    return from_world(world - origin)



def clump(strand_positions, count):
    """Gather long strands into count locks, so the long hair reads as separate wavy locks instead of one sheet:
    strands are grouped by tip angle (equal numbers per lock) and below CLUMP_TOP each point moves CLUMP_PULL of the
    way toward its lock's mean path at the same height. strand_positions is {uuid: positions}; returns the same."""
    worlds = {uuid: to_world(positions) + frame_origin(positions) for uuid, positions in strand_positions.items()}
    order = sorted(worlds, key=lambda uuid: np.degrees(np.arctan2(worlds[uuid][-1, 0] - BODY_AXIS[0],
                                                                   worlds[uuid][-1, 1] - BODY_AXIS[1])))
    heights = np.linspace(min(world[:, 2].min() for world in worlds.values()), CLUMP_TOP, 80)
    result = {}
    for group in np.array_split(np.array(order), count):
        paths = []
        for uuid in group:
            rising = worlds[uuid][::-1]
            rising_z = np.maximum.accumulate(rising[:, 2])  # interpolation needs heights that only grow
            paths.append(np.stack([np.interp(heights, rising_z, rising[:, axis]) for axis in (0, 1)], axis=1))
        centre = np.mean(paths, axis=0)
        for uuid in group:
            world = worlds[uuid].copy()
            pull = CLUMP_PULL * smoothstep((CLUMP_TOP - world[:, 2]) / (CLUMP_TOP - CLUMP_FULL))
            target = np.stack([np.interp(world[:, 2], heights, centre[:, axis]) for axis in (0, 1)], axis=1)
            world[:, :2] += pull[:, None] * (target - world[:, :2])
            result[uuid] = from_world(world - frame_origin(strand_positions[uuid]))
    return result



def settle(worlds, skipped, head_points, garment_points, layer=SETTLE_LAYER):
    """Let long hair below the head rest where gravity puts it: below SETTLE_TOP every point of a strand (except
    skipped ones) further than layer outside the hanging envelope of the head, the clip and the garments
    (v3/tools/hair_flow.py hanging_envelope: hair hangs straight down from the furthest support above it) moves in
    toward the head's axis to that layer (less DEPTH_WAVE where wave_in_depth adds waves), keeping its compass
    direction. worlds is {uuid: world points}; returns
    {uuid: new world points} for the strands that moved."""
    import hair_flow  # here, not at the top: hair_flow imports this module
    supports = np.concatenate([head_points, CLIP_POINT + SETTLE_CLIP_RADIUS * hair_flow.SPHERE, garment_points])
    lowest = min(world[:, 2].min() for world in worlds.values())
    envelope = hair_flow.hanging_envelope(supports, SETTLE_TOP, bottom=lowest - 0.01)
    result = {}
    for uuid, world in worlds.items():
        low = world[:, 2] < SETTLE_TOP
        if uuid in skipped or not low.any():
            continue
        moved = world.copy()
        for _ in range(SETTLE_ROUNDS):  # each round pulls in what is still out, smoothed along the strand
            excess = np.zeros(len(moved))
            excess[low] = envelope(moved[low])
            # where wave_in_depth will add its waves, the layer is DEPTH_WAVE thinner, so the crests end at layer
            layer_here = layer - DEPTH_WAVE * smoothstep((SETTLE_TOP - DEPTH_WAVE_START - moved[:, 2]) / WAVE_GROW)
            excess = np.where(np.isfinite(excess), np.maximum(excess - layer_here, 0.0), 0.0)
            excess *= smoothstep((SETTLE_TOP - moved[:, 2]) / SETTLE_BLEND)
            if excess.max() < 0.001:
                break
            for _ in range(SETTLE_SMOOTHING):  # spread the pull over about a bending length: hair bends, never kinks
                excess[1:-1] = 0.25 * excess[:-2] + 0.5 * excess[1:-1] + 0.25 * excess[2:]
            radial = moved[:, :2] - envelope.axis
            radial /= np.maximum(np.linalg.norm(radial, axis=1, keepdims=True), 1e-9)
            moved[:, :2] -= radial * excess[:, None]
        if not np.allclose(moved, world):
            result[uuid] = moved
    return result


def wave_in_depth(worlds, skipped):
    """Give settled long hair the in-and-out half of its waves: below SETTLE_TOP - DEPTH_WAVE_START every point of a strand that ends
    below LONG_TIP (except skipped ones; shorter side locks lie on the cheek, where out is forward) moves out from the body axis by DEPTH_WAVE * cos(2 pi drop / WAVE_LENGTH + phase), growing in over
    WAVE_GROW of drop, with a phase that changes only slowly across the body (DEPTH_PHASE_WIDTH), so the hair waves
    as one curtain, strands do not cross, and the outline undulates. Returns {uuid: new world points}."""
    result = {}
    for uuid, world in worlds.items():
        if uuid in skipped or world[-1, 2] >= LONG_TIP:
            continue
        drop = np.maximum(SETTLE_TOP - DEPTH_WAVE_START - world[:, 2], 0.0)
        phase = np.pi * world[-1, 0] / DEPTH_PHASE_WIDTH
        offset = DEPTH_WAVE * smoothstep(drop / WAVE_GROW) * np.cos(2 * np.pi * drop / WAVE_LENGTH + phase)
        radial = world[:, :2] - BODY_AXIS
        radial /= np.maximum(np.linalg.norm(radial, axis=1, keepdims=True), 1e-9)
        moved = world.copy()
        moved[:, :2] += radial * offset[:, None]
        result[uuid] = moved
    return result


def rest_tails(worlds, tails):
    """Lay the gathered tails on the hair hanging under them, as the ends of a half-up lie on the lower hair: past
    the clip each tail point's depth (world y) eases over TAIL_REST_DROP to TAIL_REST behind the back-most point of
    the other back strands near it (2 cm across, 2 cm up or down); where none is near it keeps its depth. worlds is
    {uuid: world points}, tails a set of uuids; returns {uuid: new world points} for the tails."""
    others = np.concatenate([world[world[:, 1] > 0.03] for uuid, world in worlds.items() if uuid not in tails])
    result = {}
    for uuid in tails:
        world = worlds[uuid].copy()
        entry = int(np.argmin(np.linalg.norm(world - CLIP_POINT, axis=1)))
        shift = np.zeros(len(world))
        for index in range(entry + 1, len(world)):
            near = others[(np.abs(others[:, 0] - world[index, 0]) < 0.02) & (np.abs(others[:, 2] - world[index, 2]) < 0.02)]
            if len(near):
                settle = smoothstep((world[entry, 2] - world[index, 2]) / TAIL_REST_DROP)
                shift[index] = settle * (near[:, 1].max() + TAIL_REST - world[index, 1])
        for _ in range(3):  # neighbours' back-most points jump; the tail may not
            shift[entry + 2:-1] = 0.25 * shift[entry + 1:-2] + 0.5 * shift[entry + 2:-1] + 0.25 * shift[entry + 3:]
        world[:, 1] += shift
        result[uuid] = world
    return result


def load_surface(path):
    """Collision samples (points, normals) in world space, keeping only those that neither face the torso axis
    sideways nor face down, so fold-backs, linings, the inside of the hood and hem undersides never push hair in."""
    data = np.load(path)
    points, normals = data["points"], data["normals"]
    radial = points[:, :2] - BODY_AXIS
    radial /= np.linalg.norm(radial, axis=1, keepdims=True) + 1e-9
    keep = ((normals[:, :2] * radial).sum(axis=1) >= -0.2) & (normals[:, 2] >= -0.3)
    return points[keep], normals[keep]


def densify(positions, normals, surfaces, low_mask):
    """Split every segment that touches a low point (low_mask) and is longer than COLLIDE_STEP into equal parts,
    interpolating normals and surface coordinates (u unwrapped)."""
    unwrapped = surfaces.copy()
    unwrapped[:, 0] = np.unwrap(surfaces[:, 0] * 2 * np.pi) / (2 * np.pi)
    new_positions, new_normals, new_surfaces = [positions[0]], [normals[0]], [unwrapped[0]]
    for index in range(1, len(positions)):
        length = np.linalg.norm(positions[index] - positions[index - 1])
        parts = int(np.ceil(length / COLLIDE_STEP)) if (low_mask[index] or low_mask[index - 1]) else 1
        for part in range(1, parts + 1):
            weight = part / parts
            new_positions.append(positions[index - 1] * (1 - weight) + positions[index] * weight)
            new_surfaces.append(unwrapped[index - 1] * (1 - weight) + unwrapped[index] * weight)
            normal = normals[index - 1] * (1 - weight) + normals[index] * weight
            if np.linalg.norm(normal) < 1e-3:  # opposite normals (a curl): take the nearer end's
                normal = normals[index - 1] if weight < 0.5 else normals[index]
            length = np.linalg.norm(normal)
            new_normals.append(normal / length if length > 1e-6 else normal)  # a stored zero normal stays zero
    new_surfaces = np.array(new_surfaces)
    new_surfaces[:, 0] %= 1.0
    return np.array(new_positions), np.array(new_normals), new_surfaces


def push_out(world, surface, passes=3):
    """Move world points below COLLIDE_TOP out to COLLIDE_CLEARANCE above the surface: the local plane is the
    inverse-distance mean of the 6 nearest samples. Returns the moved points."""
    points, normals = surface
    moved = world.copy()
    for _ in range(passes):
        for index in np.nonzero(moved[:, 2] < COLLIDE_TOP)[0]:
            distances = np.linalg.norm(points - moved[index], axis=1)
            near = np.argpartition(distances, 6)[:6]  # ponytail: brute force, a few thousand points is fine
            if distances[near].min() > COLLIDE_REACH:
                continue
            weights = 1 / (distances[near] + 1e-4)
            normal = (normals[near] * weights[:, None]).sum(axis=0)
            normal /= np.linalg.norm(normal)
            centre = (points[near] * weights[:, None]).sum(axis=0) / weights.sum()
            depth = COLLIDE_CLEARANCE - (moved[index] - centre) @ normal
            if depth > 0:
                moved[index] += depth * normal
    return moved


def drape(positions, normals, surfaces, surface):
    """Densify a strand's lower part and push it outside the surface. The sideways part of each push is carried
    down the strand (HANG_KEEP per point) so hair hangs off a bulge such as the hood instead of tucking under it,
    the pushes are smoothed along the strand, and a last push restores the clearance. Returns the new arrays."""
    origin = frame_origin(positions)
    low = (to_world(positions) + origin)[:, 2] < COLLIDE_TOP
    positions, normals, surfaces = densify(positions, normals, surfaces, low)
    world = to_world(positions) + origin
    low = world[:, 2] < COLLIDE_TOP
    shift = push_out(world, surface) - world
    for index in range(1, len(shift)):  # root to tip
        carried = shift[index - 1] * [HANG_KEEP, HANG_KEEP, 0.0]
        if low[index] and np.linalg.norm(carried) > np.linalg.norm(shift[index]):
            shift[index] = carried
    for _ in range(3):
        smoothed = shift.copy()
        smoothed[1:-1] = 0.25 * shift[:-2] + 0.5 * shift[1:-1] + 0.25 * shift[2:]
        smoothed[-1] = 0.5 * shift[-2] + 0.5 * shift[-1]
        shift = np.where(low[:, None], smoothed, 0.0)
    world = round_bends(push_out(world + shift, surface, passes=2), low)
    return from_world(world - origin), normals, surfaces


def round_bends(world, low, passes=ROUND_PASSES):
    """Open the corners a push leaves where a strand meets a bulge (the hood roll) into arcs: each pass moves every
    low point to the midpoint of its neighbours when that lies further from the body axis, so nothing ever moves
    toward the body and no point can sink back into what it was pushed out of. Returns the new points."""
    world = world.copy()
    for _ in range(passes):
        middle = 0.5 * (world[:-2] + world[2:])
        further = (np.linalg.norm(middle[:, :2] - BODY_AXIS, axis=1)
                   > np.linalg.norm(world[1:-1, :2] - BODY_AXIS, axis=1))
        take = np.nonzero(further & low[1:-1])[0] + 1
        world[take] = middle[take - 1]
    return world


def drape_front(positions, normals, surfaces, surface):
    """Lay a hung front lock on the front of the garments the way gravity would: below COLLIDE_TOP each point moves
    only forward, to FRONT_CLEARANCE in front of the front-most surface sample within FRONT_RADIUS (in x and z),
    and never moves back further down, so the lock falls straight off the hood and bust instead of tucking under
    them or being shoved sideways or up. Below HANG_TOP its ribbon turns over HANG_BLEND to face forward, so it lies
    flat on the garment front (hair39's kept the cheek's sideways normal, and in profile the ribbon's width stood
    1-3 cm off the chest). Returns the new arrays."""
    origin = frame_origin(positions)
    low = (to_world(positions) + origin)[:, 2] < COLLIDE_TOP
    positions, normals, surfaces = densify(positions, normals, surfaces, low)
    world = to_world(positions) + origin
    low = np.nonzero(world[:, 2] < COLLIDE_TOP)[0]
    points = surface[0]
    front = world[:, 1].copy()
    for index in low:
        near = points[np.hypot(*(points[:, [0, 2]] - world[index, [0, 2]]).T) < FRONT_RADIUS]
        if len(near):
            front[index] = min(front[index], near[:, 1].min() - FRONT_CLEARANCE)
    depth = np.minimum.accumulate(front[low])
    for _ in range(3):  # round each step forward from above (only forward, so nothing goes back inside)
        depth[1:-1] = np.minimum(depth[1:-1], 0.25 * depth[:-2] + 0.5 * depth[1:-1] + 0.25 * depth[2:])
    world[low, 1] = depth
    turn = smoothstep((HANG_TOP - world[:, 2]) / HANG_BLEND)[:, None]
    facing = (1 - turn) * to_world(normals) + turn * np.array([0.0, -1.0, 0.0])
    tangent = np.gradient(world, axis=0)
    tangent /= np.maximum(np.linalg.norm(tangent, axis=1, keepdims=True), 1e-9)
    facing -= turn * (facing * tangent).sum(axis=1, keepdims=True) * tangent  # across the lock, as on a slope
    lengths = np.linalg.norm(facing, axis=1, keepdims=True)
    normals = from_world(np.where(lengths > 1e-6, facing / np.maximum(lengths, 1e-6), facing))
    return from_world(world - origin), normals, surfaces


def outline(strands, excluded):
    """Outermost |x| of the other strands at each height (head-frame y), sampled every 2 mm. Strands rooted away
    from the crown use another frame and are skipped."""
    heights = np.arange(-0.6, 0.1, 0.002)
    widest = np.zeros_like(heights)
    for uuid, _, positions, _, _ in strands:
        if uuid in excluded or np.linalg.norm(positions[0]) > 0.1:
            continue
        dense = np.concatenate([np.linspace(positions[i], positions[i + 1], 20) for i in range(len(positions) - 1)])
        for index, height in enumerate(heights):
            near = dense[np.abs(dense[:, 1] - height) < 0.002]
            if len(near):
                widest[index] = max(widest[index], np.abs(near[:, 0]).max())
    return heights, widest


def tuck(positions, heights, widest):
    """Pull control points inside the band toward the outline, scaling x only."""
    new = positions.copy()
    for index, (x, y, _) in enumerate(positions):
        below = -(y - PUPIL_HEIGHT) / PUPIL_DISTANCE
        if not TUCK_BAND[0] <= below <= TUCK_BAND[1]:
            continue
        limit = np.interp(y, heights, widest) - TUCK_MARGIN * PUPIL_DISTANCE
        if abs(x) > limit:
            new[index, 0] = np.sign(x) * limit
    return new


def find(strands, prefix):
    """The single strand whose UUID starts with prefix."""
    matches = [strand for strand in strands if strand[0].startswith(prefix)]
    if len(matches) != 1:
        raise SystemExit(f"UUID prefix {prefix!r} matches {len(matches)} strands")
    return matches[0]


def apply(data, edits):
    """Rewrite data.bin with the edits {uuid: (positions, normals, surfaces[, divisions])}; returns new bytes."""
    seen = set()

    def callback(fields, field_number):
        """Replace edited strands."""
        if strand_label(fields):
            uuid = fields[0][2].decode("ascii", "replace")
            if uuid in edits:
                seen.add(uuid)
                positions, normals, *rest = edits[uuid]
                if is_side(read_strand(fields)[0]):
                    positions, normals = head_to_side(positions, normals)
                return write_strand(fields, positions, normals, *rest)
        return None

    new_data, _ = vroid.visit(data, callback)
    assert seen == set(edits), set(edits) - seen
    return new_data


def self_check():
    """Resampling keeps the root, shortens to the asked height, and keep=1 changes nothing."""
    # round_bends opens an inward corner outward and leaves a straight strand and an outward bulge alone
    corner = np.array([[0.0, 0.10, 1.44], [0.0, 0.07, 1.40], [0.0, 0.12, 1.36], [0.0, 0.12, 1.30]])
    rounded = round_bends(corner, np.ones(4, bool))
    assert rounded[1, 1] > 0.07 and np.allclose(rounded[[0, 3]], corner[[0, 3]])
    straight = np.array([[0.0, 0.10, 1.44], [0.0, 0.10, 1.40], [0.0, 0.10, 1.36]])
    assert np.allclose(round_bends(straight, np.ones(3, bool)), straight)
    bulge = np.array([[0.0, 0.10, 1.44], [0.0, 0.14, 1.40], [0.0, 0.10, 1.36]])
    assert np.allclose(round_bends(bulge, np.ones(3, bool)), bulge)
    # a Side hair strand's stored root (all 12 start there) is at the crown, and the frames convert both ways
    side_root = np.array([[0.002, -0.212, 0.172], [0.03, -0.25, 0.16]])
    head_root = to_world(side_to_head(side_root, side_root)[0]) + HEAD_ORIGIN
    assert abs(head_root[0, 2] - 1.583) < 0.005 and abs(head_root[0, 1] - 0.026) < 0.005
    assert np.allclose(head_to_side(*side_to_head(side_root, side_root)), [side_root, side_root])
    positions = np.array([[0.0, 0.0, 0.0], [0.0, -0.1, 0.0], [0.0, -0.2, 0.0]])
    normals = np.tile([0.0, 0.0, 1.0], (3, 1))
    surfaces = np.array([[0.98, 0.1], [0.99, 0.2], [0.01, 0.3]])
    same = resample(positions, normals, surfaces, 1.0)
    assert np.allclose(same[0], positions) and np.allclose(same[2], surfaces)
    cut = shorten_to(positions, normals, surfaces, -0.15)
    assert np.allclose(cut[0][0], 0) and abs(cut[0][-1, 1] + 0.15) < 1e-6
    assert min(cut[2][-1, 0], 1 - cut[2][-1, 0]) < 1e-6  # u halfway from 0.99 to 1.01 across the wrap = 0
    # extending a hanging strand: root and head kept, tip exactly drop lower, points about EXTEND_STEP apart
    hanging = np.array([[0.0, -0.05 * step, 0.0] for step in range(10)])
    long_positions, long_normals, long_surfaces = extend(hanging, np.tile([0.0, 0.0, 1.0], (10, 1)),
                                                         np.stack([np.zeros(10), np.linspace(0, 0.9, 10)], 1),
                                                         0.3, 1.0)
    assert np.allclose(long_positions[:7], hanging[:7])
    assert abs(long_positions[-1, 1] - (hanging[-1, 1] - 0.3)) < 1e-9
    assert len(long_positions) == 10 + int(np.ceil(0.3 / EXTEND_STEP))  # the cut point appears twice
    assert len(long_normals) == len(long_surfaces) == len(long_positions)
    assert np.all(np.diff(long_surfaces[:, 1]) > 0) and np.all(np.diff(long_positions[:, 1]) < 0)
    # draping over a flat floor facing +x at world x = 0.05: points behind it end up exactly the clearance in front
    floor = np.stack([np.full(400, 0.05), np.linspace(-0.2, 0.2, 400), np.linspace(0.9, 1.4, 400)], axis=1)
    pushed = push_out(np.array([[0.04, 0.0, 1.2], [0.2, 0.0, 1.2], [0.04, 0.0, 1.5]]),
                      (floor, np.tile([1.0, 0.0, 0.0], (400, 1))))
    assert abs(pushed[0, 0] - (0.05 + COLLIDE_CLEARANCE)) < 1e-6  # was inside: moved out
    assert pushed[1, 0] == 0.2 and pushed[2, 0] == 0.04  # already clear / above COLLIDE_TOP: untouched
    # sweeping a strand hanging at her left: root kept, passes through the clip on her side, ends at the old tip height
    side_world = np.array([[0.0, 0.03, 1.62]] + [[0.09, 0.03, 1.60 - 0.05 * step] for step in range(12)])
    side_strand = from_world(side_world - HEAD_ORIGIN)
    swept, swept_normals, swept_surfaces = sweep(side_strand, np.tile([0.0, 0.0, 1.0], (13, 1)),
                                                 np.stack([np.full(13, 0.25), np.linspace(0, 1, 13)], 1), 0.0)
    swept_world = to_world(swept) + HEAD_ORIGIN
    assert np.allclose(swept_world[0], side_world[0]) and abs(swept_world[-1, 2] - side_world[-1, 2]) < 1e-9
    clip = clip_entry(SWEEP_RELEASE, 1.0, 0.0)
    assert np.linalg.norm(swept_world - clip, axis=1).min() < 1e-9
    assert clip_entry(GATHER_HEIGHTS[1], 1.0, 0.0)[2] > clip_entry(GATHER_HEIGHTS[0], 1.0, 0.0)[2]  # higher enters higher
    swept_units = np.linalg.norm((swept_world - HAIR_CENTRE) / HAIR_AXES, axis=1)
    arc_part = (swept_world[:, 1] > 0.07) & (np.linalg.norm(swept_world - clip, axis=1) > 0.02)  # behind its own path
    assert arc_part.sum() > 3 and swept_units[arc_part].min() > GATHER_FLOOR - 0.01  # lies on top of the under layer
    # settling: a strand flaring 15 cm back from a head and a back that both reach 9 cm behind the axis comes in to
    # SETTLE_LAYER outside them; above SETTLE_TOP it is untouched
    ball = np.array([[np.cos(a) * np.cos(b), np.sin(a) * np.cos(b), np.sin(b)] for a in np.linspace(0, 6.28, 72)
                     for b in np.linspace(-1.5, 1.5, 36)])
    head_ball = [0.0, 0.02, 1.52] + 0.09 * ball
    back_wall = np.array([[x, 0.10, z] for x in np.linspace(-0.1, 0.1, 21) for z in np.linspace(0.9, 1.4, 51)])
    flaring = np.array([[0.0, 0.02 + 0.09 * min(1.0, (1.62 - z) / 0.1) + 0.5 * max(0.0, 1.45 - z), z]
                        for z in np.linspace(1.62, 1.15, 48)])
    settled = settle({"flare": flaring}, set(), head_ball, back_wall)["flare"]
    assert np.allclose(settled[flaring[:, 2] >= SETTLE_TOP], flaring[flaring[:, 2] >= SETTLE_TOP])
    held_to = max(0.02 + 0.09, CLIP_POINT[1] + SETTLE_CLIP_RADIUS)  # the back of the head or the clip
    assert held_to + SETTLE_LAYER - DEPTH_WAVE < settled[:, 1].max() < held_to + SETTLE_LAYER + 0.01, settled[:, 1].max()
    assert np.abs(settled[:, 0]).max() < 0.001  # in toward the axis: its compass direction kept
    # depth waves: a strand hanging down the back waves DEPTH_WAVE in and out once WAVE_GROW below the wave start, not
    # above it, and neighbours 1 cm apart wave nearly in step
    straight = np.array([[0.05, 0.14, z] for z in np.linspace(1.60, 0.90, 71)])
    neighbour = straight + [0.01, 0.0, 0.0]
    waved = wave_in_depth({"aaaaaaaa": straight, "aaaaaaab": neighbour}, set())
    lower = straight[:, 2] < SETTLE_TOP - DEPTH_WAVE_START - WAVE_GROW
    radial_out = np.linalg.norm(waved["aaaaaaaa"][:, :2] - BODY_AXIS, axis=1) - np.linalg.norm(straight[:, :2] - BODY_AXIS, axis=1)
    assert np.allclose(radial_out[straight[:, 2] >= SETTLE_TOP - DEPTH_WAVE_START], 0)
    assert radial_out[lower].max() > 0.9 * DEPTH_WAVE
    assert np.abs(radial_out[lower]).max() <= DEPTH_WAVE + 1e-9
    neighbour_out = np.linalg.norm(waved["aaaaaaab"][:, :2] - BODY_AXIS, axis=1) - np.linalg.norm(neighbour[:, :2] - BODY_AXIS, axis=1)
    assert np.abs(neighbour_out - radial_out)[lower].max() < DEPTH_WAVE  # in step, not opposite
    # a tail hanging 3 cm off a back strand comes to TAIL_REST behind it once it is TAIL_REST_DROP below the clip
    hanging_back = np.array([[0.0, 0.14, z] for z in np.linspace(1.50, 1.10, 41)])
    tail = np.array([[0.005, 0.17, z] for z in np.linspace(1.50, 1.10, 21)])
    tail[0] = CLIP_POINT
    rested = rest_tails({"back": hanging_back, "tail": tail}, {"tail"})["tail"]
    rested_below = tail[:, 2] < CLIP_POINT[2] - TAIL_REST_DROP - 0.04  # the smoothing reaches 2 points further
    assert np.allclose(rested[rested_below, 1], 0.14 + TAIL_REST, atol=1e-6) and np.allclose(rested[0], CLIP_POINT)
    # laying a back strand under: pressed in above the band, untouched below it and at the front
    back = np.array([[0.0, 0.0 + 0.135 * min(1.0, (1.62 - z) / 0.1), z] for z in np.linspace(1.62, 1.30, 17)])
    laid = to_world(under(from_world(back - HEAD_ORIGIN))) + HEAD_ORIGIN
    laid_units = np.linalg.norm((laid - HAIR_CENTRE) / HAIR_AXES, axis=1)
    assert laid_units[laid[:, 2] >= UNDER_BAND[1]].max() <= UNDER_RADIUS + 1e-9
    assert np.allclose(laid[back[:, 2] <= UNDER_BAND[0]], back[back[:, 2] <= UNDER_BAND[0]])
    # with a head surface reaching just under the strand, the press stops UNDER_CLEARANCE outside it
    import hair_flow
    skull = ([0.0, 0.02, 1.52] + 0.105 * ball, ball)
    on_scalp = to_world(under(from_world(back - HEAD_ORIGIN), skull)) + HEAD_ORIGIN
    pressed_part = on_scalp[(back[:, 2] >= UNDER_BAND[1]) & (back[:, 2] <= 1.52)]  # where it started outside
    assert hair_flow.nearest_surface(pressed_part, *skull).min() > UNDER_CLEARANCE - 0.001
    assert len(swept_normals) == len(swept_surfaces) == len(swept)
    assert np.allclose(np.linalg.norm(swept_normals, axis=1), 1.0) and np.all(np.diff(swept_surfaces[:, 1]) > 0)
    assert abs(swept_surfaces[-1, 0] - 0.5) < 1e-9
    sprayed = to_world(sweep(side_strand, np.tile([0.0, 0.0, 1.0], (13, 1)),
                             np.stack([np.full(13, 0.25), np.linspace(0, 1, 13)], 1), 0.0, spray=True)[0]) + HEAD_ORIGIN
    assert np.linalg.norm(sprayed - clip, axis=1).min() < 1e-9 and sprayed[-1, 0] > clip[0]
    assert sprayed[:, 2].max() > clip[2] + 0.02 and sprayed[-1, 2] < sprayed[:, 2].max() - 0.03  # rises, then falls
    side_hanging = from_world(np.array([[0.0, -0.09, 1.57 - 0.05 * step] for step in range(8)]) - SIDE_ORIGIN)
    assert np.allclose(frame_origin(side_hanging), SIDE_ORIGIN)
    head_to_frame = HEAD_ORIGIN[2] - SIDE_ORIGIN[2]
    cut_side = shorten_to(side_hanging, np.tile([0.0, 0.0, 1.0], (8, 1)), np.zeros((8, 2)),
                          PUPIL_HEIGHT + head_to_frame - PUPIL_DISTANCE)[0]
    assert abs(to_pupil_units(cut_side[-1], SIDE_ORIGIN)[1] - 1.0) < 1e-6
    assert abs(to_world(cut_side)[-1, 2] + SIDE_ORIGIN[2] - (HEAD_ORIGIN[2] + PUPIL_HEIGHT - PUPIL_DISTANCE)) < 1e-6
    # hanging a lock that fans out: below the chin it falls straight at its chin (x, y), |x| held to the limit
    fanning = np.array([[0.0, -0.03, 1.62]] + [[0.09 + 0.3 * max(0.0, 1.40 - z), -0.09 - 0.2 * max(0.0, 1.30 - z), z]
                                               for z in np.arange(1.55, 1.10, -0.05)])
    hung = to_world(hang(from_world(fanning - HEAD_ORIGIN), 0.0, limit=0.075)) + HEAD_ORIGIN
    assert np.allclose(hung[fanning[:, 2] > HANG_TOP], fanning[fanning[:, 2] > HANG_TOP])
    low_points = hung[fanning[:, 2] < HANG_TOP - HANG_BLEND]
    assert np.all(np.abs(low_points[:, 0] - 0.075) <= 0.5 * WAVE_AMPLITUDE * 2 + 1e-9)
    assert np.allclose(low_points[:, 1], -0.09)  # the tip curl's forward reach is gone
    # puffing: full sideways move for an outer point at ear-top height, none at the crown or on the centre line
    puffed = to_world(puff(from_world(np.array([[0.0, 0.03, 1.60], [0.12, 0.0, 1.52], [0.12, 0.0, 1.62]])
                                      - HEAD_ORIGIN), 0.03)) + HEAD_ORIGIN
    assert np.allclose(puffed[:, 0], [0.0, 0.15, 0.12])
    # pushing a fringe strand: root kept, a point 10 cm lower moves the full amount straight forward
    fringe = np.array([[0.0, -0.045, 1.60], [0.0, -0.08, 1.55], [0.0, -0.09, 1.50]])
    pushed = to_world(push(from_world(fringe - HEAD_ORIGIN), 0.02)) + HEAD_ORIGIN
    assert np.allclose(pushed[0], fringe[0]) and np.allclose(pushed[2], fringe[2] + [0.0, -0.02, 0.0])
    # clumping two parallel strands fully onto one line below CLUMP_FULL, none above CLUMP_TOP
    heights = np.linspace(1.60, 1.0, 13)
    pair = {name: from_world(np.array([[offset, 0.03, z] for z in heights]) - HEAD_ORIGIN)
            for name, offset in (("a", -0.02), ("b", 0.02))}
    clumped = {name: to_world(positions) + HEAD_ORIGIN for name, positions in clump(pair, 1).items()}
    low = heights < CLUMP_FULL
    assert np.allclose(clumped["a"][low, 0], -0.02 * (1 - CLUMP_PULL)) and np.allclose(clumped["a"][:2, 0], -0.02)
    dense = densify(hanging, np.tile([0.0, 0.0, 1.0], (10, 1)), np.zeros((10, 2)), np.ones(10, bool))[0]
    assert np.linalg.norm(np.diff(dense, axis=0), axis=1).max() <= COLLIDE_STEP + 1e-9
    # a lock falling past a forward bulge (front at y -0.10 between z 1.25 and 1.30) moves only forward, to the
    # clearance in front of it, and stays there below instead of tucking back
    bulge = np.array([[x, -0.10 if 1.25 <= z <= 1.30 else 0.02, z]
                      for x in np.linspace(0.02, 0.08, 13) for z in np.linspace(1.10, 1.40, 61)])
    lock = from_world(np.array([[0.05, -0.03, z] for z in np.linspace(1.62, 1.15, 20)]) - HEAD_ORIGIN)
    sideways = from_world(np.tile([1.0, 0.0, 0.0], (20, 1)))
    laid, laid_normals = drape_front(lock, sideways, np.zeros((20, 2)), (bulge, np.zeros_like(bulge)))[:2]
    laid, laid_normals = to_world(laid) + HEAD_ORIGIN, to_world(laid_normals)
    flat = laid[:, 2] < HANG_TOP - HANG_BLEND
    assert np.all(laid_normals[flat, 1] < -0.5)  # flat on the front (tilted up where the lock slopes forward)
    assert np.allclose((laid_normals * np.gradient(laid, axis=0))[flat].sum(axis=1), 0.0, atol=1e-9)
    assert np.allclose(laid_normals[laid[:, 2] >= HANG_TOP], [1.0, 0.0, 0.0])  # the cheek's way above the chin
    assert np.allclose(np.linalg.norm(laid_normals, axis=1), 1.0)
    assert np.allclose(laid[:, 0], 0.05) and np.allclose(laid[laid[:, 2] < 1.27, 1], -0.10 - FRONT_CLEARANCE)
    assert np.allclose(laid[laid[:, 2] >= COLLIDE_TOP, 1], -0.03)  # above the drape: untouched
    assert np.all(np.diff(laid[laid[:, 2] < COLLIDE_TOP, 1]) <= 1e-9)  # never moves back on the way down


def main():
    """Command line: list strands or write an edited copy."""
    self_check()
    arguments = sys.argv[1:]
    with zipfile.ZipFile(arguments[0]) as reader:
        data = reader.read(vroid.DATA_ENTRY)
    vroid.self_check(data)
    strands = all_strands(data)
    divisions = {}
    vroid.visit(data, lambda fields, field_number: divisions.__setitem__(fields[0][2].decode("ascii", "replace"),
                                                                        divisions_of(fields))
                if strand_label(fields) else None)
    if "--list" in arguments:
        for index, (uuid, label, positions, _, _) in enumerate(strands):
            tip_x, tip_y = to_pupil_units(positions[-1], frame_origin(positions))
            print(f"{index:3d} {uuid[:8]} points={len(positions):2d} tip x={tip_x:+.2f} y={tip_y:+.2f} pd "
                  f"forward={positions[:, 2].max():.3f} {label.split(':')[-1][:3]}")
        return
    collide = next((argument.split("=", 1)[1] for argument in arguments if argument.startswith("--collide=")), None)
    puff_amount = float(next((argument.split("=", 1)[1] for argument in arguments if argument.startswith("--puff=")),
                             0.0))
    source = next((argument.split("=", 1)[1] for argument in arguments if argument.startswith("--from=")), None)
    settle_head = next((argument.split("=", 1)[1] for argument in arguments if argument.startswith("--settle=")), None)
    head_surface = (np.load(settle_head)["points"], np.load(settle_head)["normals"]) if settle_head else None
    clump_count = int(next((argument.split("=", 1)[1] for argument in arguments if argument.startswith("--clump=")),
                           0))
    target, edits, tucked, hung, pushed, laid_under, tails = arguments[1], {}, [], {}, {}, set(), set()
    if source:  # take every strand's geometry from another project with the same strands, edits apply on top
        with zipfile.ZipFile(source) as reader:
            source_data = reader.read(vroid.DATA_ENTRY)
        source_strands = {strand[0]: strand for strand in all_strands(source_data)}
        if set(source_strands) != {strand[0] for strand in strands}:
            raise SystemExit("--from: the two projects do not have the same strands")
        vroid.visit(source_data, lambda fields, field_number: divisions.__setitem__(
            fields[0][2].decode("ascii", "replace"), divisions_of(fields)) if strand_label(fields) else None)
        strands = [source_strands[strand[0]] for strand in strands]
        edits = {uuid: (positions, normals, surfaces, divisions[uuid])
                 for uuid, _, positions, normals, surfaces in strands}
    for edit in [argument for argument in arguments[2:] if not argument.startswith("--")]:
        kind, _, rest = edit.partition(":")
        prefix, _, amount = rest.partition("=")
        uuid, _, positions, normals, surfaces = find(strands, prefix)
        if kind == "tip":
            head_to_frame = HEAD_ORIGIN[2] - frame_origin(positions)[2]  # Side strands sit in another frame
            edits[uuid] = shorten_to(positions, normals, surfaces,
                                     PUPIL_HEIGHT + head_to_frame - float(amount) * PUPIL_DISTANCE)
        elif kind == "lift":
            edits[uuid] = shorten_to(positions, normals, surfaces, positions[-1, 1] + float(amount) * PUPIL_DISTANCE)
        elif kind == "tuck":
            tucked.append(uuid)
        elif kind == "hang":
            hung[uuid] = float(amount) if amount else None
        elif kind == "push":
            pushed[uuid] = float(amount)
        elif kind == "under":
            laid_under.add(uuid)
        elif kind in ("extend", "sweep"):
            if kind == "sweep" and not amount.endswith(":up"):
                tails.add(uuid)
            phase = int(uuid[:8], 16) % 628 / 100.0  # a fixed per-strand phase for the sweep's fan and spray
            if kind == "extend":
                tip_x = (to_world(positions[-1:]) + frame_origin(positions))[0, 0]
                phase = np.pi * tip_x / WAVE_PHASE_WIDTH + (int(uuid[:8], 16) % 61 - 30) / 50.0  # +-0.6 rad (was 0.3)
            new = (extend(positions, normals, surfaces, float(amount), phase) if kind == "extend"
                   else sweep(positions, normals, surfaces, phase, float(amount.split(":")[0] or SWEEP_RELEASE),
                              amount.endswith(":up")))
            old_length = np.linalg.norm(np.diff(positions, axis=0), axis=1).sum()
            new_length = np.linalg.norm(np.diff(new[0], axis=0), axis=1).sum()
            edits[uuid] = (*new, round(divisions[uuid] * new_length / old_length))
        else:
            raise SystemExit(f"unknown edit {kind!r}")
    if tucked:
        heights, widest = outline(strands, set(tucked))
        for uuid in tucked:
            _, _, positions, normals, surfaces = find(strands, uuid)
            edits[uuid] = (tuck(positions, heights, widest), normals, surfaces)
    if clump_count:  # long strands (not the hung front locks) gather into locks
        long_strands = {}
        for uuid, _, positions, normals, surfaces in strands:
            current = edits.get(uuid, (positions, normals, surfaces))
            world = to_world(current[0]) + frame_origin(current[0])
            if uuid not in hung and world[-1, 2] < LONG_TIP and world[-1, 2] < world[0, 2] - 0.1:
                long_strands[uuid] = current
        moved_positions = {uuid: current[0] for uuid, current in long_strands.items()}
        moved_positions = clump(moved_positions, clump_count)
        for uuid, positions in moved_positions.items():
            edits[uuid] = (positions, *long_strands[uuid][1:])
        print(f"long strands: {len(long_strands)} gathered into {clump_count} locks")
    for uuid, _, positions, normals, surfaces in strands:
        current = edits.get(uuid, (positions, normals, surfaces))
        moved = puff(current[0], puff_amount) if puff_amount else current[0]
        if uuid in pushed:
            moved = push(moved, pushed[uuid])
        if uuid in hung:
            moved = hang(moved, int(uuid[:8], 16) % 628 / 100.0, hung[uuid])
        if uuid in laid_under:
            moved = under(moved, head_surface)
        if moved is not current[0]:
            edits[uuid] = (moved, *current[1:])
    if collide:
        surface = load_surface(collide)
        for uuid, _, positions, normals, surfaces in strands:
            current = edits.get(uuid, (positions, normals, surfaces))
            if (to_world(current[0]) + frame_origin(current[0]))[:, 2].min() >= COLLIDE_TOP:
                continue
            draped = (drape_front if uuid in hung else drape)(*current[:3], surface)
            edits[uuid] = (*draped, *current[3:])
            print(f"{uuid[:8]} draped: {len(current[0])} -> {len(draped[0])} points")
    def current(uuid):
        """A strand's (positions, normals, surfaces[, divisions]) with the edits so far applied."""
        return edits.get(uuid, tuple(find(strands, uuid)[2:]))

    def current_worlds():
        """Every strand's current world points."""
        return {uuid: to_world(current(uuid)[0]) + frame_origin(current(uuid)[0]) for uuid, *_ in strands}

    def store(worlds):
        """Write new world points of some strands back into the edits."""
        for uuid, world in worlds.items():
            edits[uuid] = (from_world(world - frame_origin(current(uuid)[0])), *current(uuid)[1:])

    if settle_head and collide:  # after the drape: hair below the head hangs from its supports, no further out; the
        # tails go on top of it, so the hair under them keeps TAIL_REST of the layer free
        head_points, garment_points = np.load(settle_head)["points"], np.load(collide)["points"]
        moved = settle(current_worlds(), set(hung) | tails, head_points, garment_points, SETTLE_LAYER - TAIL_REST)
        store(moved)
        print(f"{len(moved)} strands settled onto their supports")
    if tails and collide:  # after the drape, so the tails lie on the hair where it really hangs
        store(rest_tails(current_worlds(), tails))
        if settle_head:
            store(settle(current_worlds(), {uuid for uuid, *_ in strands} - tails, head_points,
                         garment_points))
        print(f"{len(tails)} tails laid on the hair under them")
    if settle_head and collide:
        store(wave_in_depth(current_worlds(), set(hung)))
    for uuid, (positions, *_) in edits.items():
        before = find(strands, uuid)[2]
        if len(positions) != len(before):
            print(f"{uuid[:8]} extended {len(before)} -> {len(positions)} points, tip "
                  f"{(positions[-1, 1] - before[-1, 1]) * 1000:+.0f} mm")
            continue
        origin = frame_origin(before)
        print(f"{uuid[:8]} tip {to_pupil_units(before[-1], origin)[1]:+.2f} -> "
              f"{to_pupil_units(positions[-1], origin)[1]:+.2f} pd, "
              f"max shift {np.abs(positions - before).max() * 1000:.1f} mm")
    if source:  # strands that got no new division count keep the source's, which matches the source geometry
        edits = {uuid: edit if len(edit) == 4 else (*edit, divisions[uuid]) for uuid, edit in edits.items()}
    vroid.rewrite_zip(arguments[0], target, apply(data, edits))
    print(f"WROTE {target}: {len(edits)} strands edited")


if __name__ == "__main__":
    main()
