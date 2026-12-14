"""Eye and brow decal textures for the VRoid model (HANDOFF step 3, "Eyes"), in VRoid's own texture layouts, with the
rendered detail of the approved head drawing (refs/final/H1_head.png).

- The upper lash is built along the upper edge of the model's own eye opening (uv_world.py "EyeHole") with H1's
  thickness profile: thick over the outer half, tapering at the inner corner, a long thin wing, two flicks and a brown
  line down the outer corner. Dark brown-grey with darker edges, as H1 draws it.
- The lower lid is one thin tapered pink-brown stroke along the bottom of the opening, fading out before the inner
  corner. (The sheet's lower lash, an arc with downward ticks, hung below the model's opening and read as eye bags.)
- The eye white is off-white with H1's mauve-grey shadow under the upper lid and a faint pink at the corners.
- Iris and highlights are drawn procedurally in units of the iris ellipse (measured on the face sheet): H1's colour
  profile (grey-teal top fading to light aqua, a soft glow at the bottom, a faint ring, a narrow pupil, a thin rim)
  and H1's highlights (a large shine on the nose side, a faint circle on the outer side, a dot above the pupil, a
  dash at the lower outer edge), mirrored between the eyes.
- The brow is the eye parts sheet shape (v3/refs/face/eye_parts.png) fitted onto the face sheet's brow; the crease
  follows the face sheet's crease.
- Every texel is painted by looking up the front-view face position its surface point has (uv_world.py), so no
  drawing pixels are copied; the drawings give positions, proportions and colours.

Run: python3 v3/tools/eye_textures.py UV_WORLD.json OUT_FOLDER
Writes OUT_FOLDER/{iris,highlight,eyewhite,eyeline,brow}.png and OUT_FOLDER/fit_check.png (shapes on the face sheet).
"""
import json
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from face_landmarks import drawing_landmarks  # noqa: E402

FOLDER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FACE_SHEET = os.path.join(FOLDER, "refs", "face", "face_front.png")
PARTS_SHEET = os.path.join(FOLDER, "refs", "face", "eye_parts.png")
PALETTE = json.load(open(os.path.join(FOLDER, "refs", "palette.json")))
SIZES = {"EyeIris": (1024, 512), "EyeHighlight": (1024, 512), "EyeWhite": (1024, 512), "FaceBrow": (1024, 256),
         "FaceEyeline": (1024, 256)}
# Box (x0, y0, x1, y1) of the brow on the eye parts sheet, drawn for the image-right eye.
PART_BOXES = {"brow": (980, 650, 1500, 790)}
# Colours below were sampled on H1's front head. Iris coordinates: u across, v down, in units of the iris half width
# and half height. Iris colour from top to bottom (v, RGB):
IRIS_PROFILE = ([-1.0, -0.6, -0.2, -0.05, 0.1, 0.45, 1.0],
                [(92, 112, 120), (116, 139, 147), (136, 159, 164), (150, 180, 181), (166, 202, 200), (180, 212, 210),
                 (184, 215, 212)])
IRIS_SIDE_DARKEN = 0.12  # H1's iris is about 12 % darker at its sides than in the middle
IRIS_GLOW = ((0.0, 0.6, 0.5, 0.36), (206, 227, 224))  # soft light patch at the bottom: centre u, v, half sizes
IRIS_RING = (0.64, (198, 224, 222))  # faint light ring around the pupil, lower half only: radius, colour
IRIS_RIM = (58, 72, 78)
PUPIL = ((0.0, -0.03, 0.12, 0.27), (104, 129, 132), (78, 98, 102))  # centre u, v, half sizes; fill; outline
# Highlights: centre u, v (u toward the nose), half sizes in iris half widths, angle in degrees, opacity.
HIGHLIGHTS = [(0.50, -0.45, 0.21, 0.15, -25, 1.0),   # large shine on the nose side
              (-0.55, -0.50, 0.21, 0.21, 0, 0.40),   # faint circle on the outer side
              (-0.08, -0.40, 0.055, 0.055, 0, 0.9),  # dot above the pupil
              (-0.80, 0.42, 0.10, 0.045, -60, 0.9)]  # dash at the lower outer edge
EYE_WHITE = (250, 247, 248)
EYE_WHITE_SHADOW = ((0.22, 0.34), (200, 190, 197))  # shadow under the lid: fades out between these opening depths
EYE_WHITE_CORNER = (236, 214, 218)  # faint pink at both corners
LASH_EDGE = (40, 29, 32)  # the lash band is darkest at its edges (H1 lash pixels: 5th percentile)
LASH_FILL = ((62, 44, 47), (88, 63, 66))  # warm brown inside: near the eye, at the band's top (H1 median 81, 58, 60)
LASH_STRAND = (136, 98, 101)  # thin lighter strands along the band, as drawn on H1
# Strands: height in the band (0 at the eye, 1 at the top), first and last t (0 outer corner), strength.
LASH_STRANDS = [(0.38, 0.02, 0.72, 0.8), (0.62, 0.08, 0.60, 0.6), (0.80, 0.18, 0.45, 0.45)]
LASH_STRAND_WIDTH = 0.011  # in eye widths
# Lash thickness above the opening's upper edge, in eye widths, against t (0 outer corner, 1 inner corner).
# The UV frame (an older, wider eye) shrinks these by about a third on the current model, so they are H1 x 1.45.
LASH_PROFILE = ([0.0, 0.05, 0.35, 0.6, 0.78, 0.92, 1.0], [0.20, 0.23, 0.21, 0.15, 0.10, 0.04, 0.015])
LASH_WING = (0.36, 0.045)  # length and tail thickness in eye widths: the band narrows fast into a long thin tail
LASH_FLICKS = [(0.10, 0.16, 35), (0.38, 0.12, 20)]  # position t, length in eye widths, lean outward in degrees
CORNER_LINE = (0.18, 0.06)  # dark line down the outer edge, then along the lower edge: reach and thickness (eye widths)
LOWER_LASH = (160, 105, 110)  # pink-brown lower lid
CREASE_COLOUR = (200, 132, 134)
CREASE_WIDTH = 2.2  # widest point of the eyelid crease stroke, in face sheet pixels
LOWER_LID_WIDTH = 2.4  # widest point of the lower lid stroke, in face sheet pixels
LOWER_LID_ALPHA = 0.85  # the lid line is softer than the lashes on the reference drawings


def smoothstep(edge0, edge1, value):
    """Hermite step from 0 at edge0 to 1 at edge1."""
    t = np.clip((value - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def part_alpha(sheet, name):
    """Soft coverage (0..1) and darkness (0..1, for two-tone parts) of one part on the eye parts sheet, from its colour
    distance to the sheet background."""
    x0, y0, x1, y1 = PART_BOXES[name]
    box = sheet[y0:y1, x0:x1].astype(np.float32)
    background = np.median(np.concatenate([box[:4].reshape(-1, 3), box[-4:].reshape(-1, 3)]), axis=0)
    distance = np.linalg.norm(box - background, axis=2)
    full = np.percentile(distance, 99.5)
    coverage = smoothstep(0.12, 0.45, distance / full)  # solid inside, soft only at the edge
    luma = box.mean(axis=2)
    fill = np.median(luma[coverage > 0.9])
    darkness = np.clip((fill - luma) / 40.0, 0.0, 1.0) * coverage
    return coverage, darkness


def box_guess(source, target):
    """Affine map (source -> target pixels) matching the bounding boxes of the covered pixels (uniform scale)."""
    rows, columns = np.nonzero(source > 0.5)
    target_rows, target_columns = np.nonzero(target > 0.5)
    scale = (target_columns.max() - target_columns.min()) / (columns.max() - columns.min())
    return np.array([[scale, 0, target_columns.mean() - scale * columns.mean()],
                     [0, scale, target_rows.mean() - scale * rows.mean()]], np.float32)


def fit_part(source, target, initial):
    """Affine map (source -> target pixels) laying a part's coverage onto the drawn mark: the part is placed with the
    initial guess, then ECC refines the placement on blurred copies of both."""
    height, width = target.shape
    placed = cv2.warpAffine(source.astype(np.float32), initial, (width, height))
    correction = np.eye(2, 3, dtype=np.float32)
    criteria = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 400, 1e-6)
    # ECC finds the map from template (drawn mark) coordinates to input (placed part) coordinates.
    _, correction = cv2.findTransformECC(cv2.GaussianBlur(target.astype(np.float32), (0, 0), 3),
                                         cv2.GaussianBlur(placed, (0, 0), 3), correction, cv2.MOTION_AFFINE,
                                         criteria, None, 5)
    forward = np.linalg.inv(np.vstack([correction, [0, 0, 1]])) @ np.vstack([initial, [0, 0, 1]])
    return forward[:2].astype(np.float32)


def drawn_marks(image, landmarks, pixels):
    """Per eye on the face sheet: masks of the drawn upper lash, brow and eyelid crease, and the iris ellipse (centre x, centre y, half width, half height in sheet pixels)."""
    rgb = image[:, :, ::-1].astype(int)
    red, green, blue = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    head, top, midline = pixels["head"], pixels["top"], pixels["midline"]
    teal = (green - red > 20) & (blue - red > 20)
    lash = (rgb.max(axis=2) < 110) & (green - red < 12) & (blue - red < 15)
    reddish = (red - green > 40) & (rgb.max(axis=2) < 230)
    pink = (red > 190) & (red - green > 45)
    white = (rgb.min(axis=2) > 215) & (rgb.max(axis=2) - rgb.min(axis=2) < 14)
    marks = {}
    for name, outward in (("right", -1), ("left", 1)):
        iris_x = midline + landmarks[f"iris {name}"][0] * head
        iris_y = top + landmarks[f"iris {name}"][1] * head
        box = np.zeros(teal.shape, bool)
        box[int(iris_y - 0.12 * head):int(iris_y + 0.12 * head), int(iris_x - 0.12 * head):int(iris_x + 0.12 * head)] = True
        count, labels, stats, _ = cv2.connectedComponentsWithStats((teal & box).astype(np.uint8), 8)
        biggest = max(range(1, count), key=lambda label: stats[label, cv2.CC_STAT_AREA])
        filled = np.zeros(teal.shape, np.uint8)
        cv2.drawContours(filled, cv2.findContours((labels == biggest).astype(np.uint8), cv2.RETR_EXTERNAL,
                                                  cv2.CHAIN_APPROX_NONE)[0], -1, 1, -1)
        filled = cv2.morphologyEx(filled, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        points = max(cv2.findContours(filled, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=cv2.contourArea)[:, 0]
        # The lash hides the iris top; fit the ellipse to the boundary below the lash only.
        free = np.array([not lash[max(0, y - 4):y, max(0, x - 1):x + 2].any() for x, y in points])
        (centre_x, centre_y), axes, _ = cv2.fitEllipse(points[free].astype(np.float32))
        half_width, half_height = sorted(axes)[0] / 2, sorted(axes)[1] / 2
        inside = np.zeros(teal.shape, np.uint8)
        cv2.ellipse(inside, ((centre_x, centre_y), (2 * half_width, 2 * half_height), 0), 1, -1)
        iris_ring = cv2.dilate(inside, np.ones((7, 7), np.uint8)) > 0

        outer = midline + landmarks[f"outer {name}"][0] * head
        inner = midline + landmarks[f"inner {name}"][0] * head
        low_x, high_x = sorted((outer, inner))
        eye_top = top + landmarks[f"eye top {name}"][1] * head
        eye_bottom = top + landmarks[f"eye bottom {name}"][1] * head
        eye_box = np.zeros(teal.shape, bool)
        eye_box[int(eye_top - 0.06 * head):int(eye_bottom + 0.03 * head),
                int(low_x - 0.05 * head):int(high_x + 0.03 * head)] = True
        upper = lash & eye_box
        upper[int(centre_y - 0.55 * half_height):] &= ~iris_ring[int(centre_y - 0.55 * half_height):]
        upper[int(centre_y + 0.3 * half_height):] = False
        count, labels, stats, _ = cv2.connectedComponentsWithStats(upper.astype(np.uint8), 8)
        upper = labels == max(range(1, count), key=lambda label: stats[label, cv2.CC_STAT_AREA])

        # The eyelid crease: reddish strokes in a band just above the lash.
        above = cv2.dilate(upper.astype(np.uint8), np.ones((int(0.05 * head), 3), np.uint8), anchor=(1, 0))
        crease = reddish & (above > 0) & ~cv2.dilate(upper.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
        crease &= eye_box

        brow_box = np.zeros(teal.shape, bool)
        brow_box[int(iris_y - 0.30 * head):int(eye_top - 0.035 * head),
                 int(iris_x - 0.17 * head):int(iris_x + 0.17 * head)] = True
        count, labels, stats, centroids = cv2.connectedComponentsWithStats(((pink | reddish) & brow_box).astype(np.uint8), 8)
        brow_x, brow_y = midline + landmarks[f"brow {name}"][0] * head, top + landmarks[f"brow {name}"][1] * head
        nearest = min((label for label in range(1, count) if stats[label, cv2.CC_STAT_AREA] > 50),
                      key=lambda label: np.hypot(centroids[label][0] - brow_x, centroids[label][1] - brow_y))
        marks[name] = {"upper lash": upper.astype(np.float32), "crease": crease.astype(np.float32),
                       "brow": (labels == nearest).astype(np.float32),
                       "iris": (centre_x, centre_y, half_width, half_height), "outward": outward}
    return marks


def fit_parts(image, marks):
    """Fit each eye parts sheet shape onto its drawn mark for both eyes; return {(eye, part): (coverage, darkness,
    affine)} where the affine maps face sheet pixels to part pixels."""
    sheet = cv2.imread(PARTS_SHEET)[:, :, ::-1]
    fits = {}
    for part in PART_BOXES:
        coverage, darkness = part_alpha(sheet, part)
        for eye, mark in marks.items():
            mirror = eye == "right"  # the sheet draws the image-right eye
            source = np.ascontiguousarray(coverage[:, ::-1] if mirror else coverage)
            shade = np.ascontiguousarray(darkness[:, ::-1] if mirror else darkness)
            target = mark[part]
            initial = box_guess(source, target)
            try:
                forward = fit_part(source, target, initial)
            except cv2.error:
                forward = initial
                print(f"WARNING: {eye} {part} kept the bounding box placement (ECC did not converge)")
            fits[(eye, part)] = (source, shade, cv2.invertAffineTransform(forward))
    return fits


def position_map(triangles, width, height):
    """Front-view normalised position (x, y) of the surface point each texel paints, by rasterising the UV triangles;
    NaN where no triangle covers the texel."""
    positions = np.full((height, width, 2), np.nan, np.float32)
    for triangle in triangles:
        corners = np.array([[u * width, (1 - v) * height] for u, v, _, _ in triangle])
        world = np.array([[x, y] for _, _, x, y in triangle])
        low = np.clip(np.floor(corners.min(axis=0)).astype(int) - 1, 0, [width - 1, height - 1])
        high = np.clip(np.ceil(corners.max(axis=0)).astype(int) + 1, 0, [width - 1, height - 1])
        xs, ys = np.meshgrid(np.arange(low[0], high[0] + 1) + 0.5, np.arange(low[1], high[1] + 1) + 0.5)
        a, b, c = corners
        denominator = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(denominator) < 1e-9:
            continue
        first = ((b[1] - c[1]) * (xs - c[0]) + (c[0] - b[0]) * (ys - c[1])) / denominator
        second = ((c[1] - a[1]) * (xs - c[0]) + (a[0] - c[0]) * (ys - c[1])) / denominator
        third = 1 - first - second
        inside = (first >= -0.02) & (second >= -0.02) & (third >= -0.02)  # a little overlap closes seams
        point = first[..., None] * world[0] + second[..., None] * world[1] + third[..., None] * world[2]
        positions[(ys[inside] - 0.5).astype(int), (xs[inside] - 0.5).astype(int)] = point[inside]
    return positions


def sheet_coordinates(positions, pixels):
    """Face sheet pixel coordinates of a position map (normalised front-view positions)."""
    return (pixels["midline"] + positions[..., 0] * pixels["head"],
            pixels["top"] + positions[..., 1] * pixels["head"])


def sample_part(positions, pixels, fits, part, which="coverage"):
    """Sample a fitted part (both eyes) at the texels of a position map: each eye's part covers its own image half."""
    sheet_x, sheet_y = sheet_coordinates(positions, pixels)
    result = np.zeros(positions.shape[:2], np.float32)
    for eye in ("right", "left"):
        source, shade, inverse = fits[(eye, part)]
        image = source if which == "coverage" else shade
        map_x = (inverse[0, 0] * sheet_x + inverse[0, 1] * sheet_y + inverse[0, 2]).astype(np.float32)
        map_y = (inverse[1, 0] * sheet_x + inverse[1, 1] * sheet_y + inverse[1, 2]).astype(np.float32)
        sampled = cv2.remap(image, np.nan_to_num(map_x, nan=-10), np.nan_to_num(map_y, nan=-10), cv2.INTER_LINEAR,
                            borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        half = (positions[..., 0] < 0) if eye == "right" else (positions[..., 0] >= 0)
        result = np.where(half, np.maximum(result, sampled), result)
    return np.nan_to_num(result)


def iris_texel_coordinates(positions, pixels, marks):
    """Per texel, its position in units of the nearer eye's iris ellipse (u across, v down; 9 where uncovered), the
    ellipse's width-to-height ratio, and one texel's width in u units (for antialiasing)."""
    sheet_x, sheet_y = sheet_coordinates(positions, pixels)
    u = np.full(positions.shape[:2], 9.0, np.float32)
    v = np.full(positions.shape[:2], 9.0, np.float32)
    aspect = np.ones(positions.shape[:2], np.float32)
    for eye in ("right", "left"):
        centre_x, centre_y, half_width, half_height = marks[eye]["iris"]
        half = (positions[..., 0] < 0) if eye == "right" else (positions[..., 0] >= 0)
        u = np.where(half, (sheet_x - centre_x) / half_width, u)
        v = np.where(half, (sheet_y - centre_y) / half_height, v)
        aspect = np.where(half, half_width / half_height, aspect)
    steps = np.abs(np.diff(positions[..., 0], axis=1))
    texel = np.nanmedian(steps[steps > 0]) * pixels["head"]  # sheet pixels per texel
    return np.nan_to_num(u, nan=9.0), np.nan_to_num(v, nan=9.0), aspect, texel / marks["right"]["iris"][2]


def mix(base, colour, amount):
    """Blend an RGB image toward a colour (or another image) by a 0..1 amount map."""
    return base + (np.asarray(colour, np.float32) - base) * amount[..., None]


def paint_iris(u, v, edge):
    """Iris colour and alpha from texel ellipse coordinates, after H1: the top-to-bottom colour profile, darker sides,
    a soft glow at the bottom, a faint ring in the lower half, a narrow outlined pupil and a thin dark rim; edge is the
    width of one texel in iris units, for antialiasing."""
    stops, colours = IRIS_PROFILE
    colour = np.stack([np.interp(v, stops, [entry[channel] for entry in colours]) for channel in range(3)], -1)
    colour = colour.astype(np.float32) * (1 - IRIS_SIDE_DARKEN * np.clip(u ** 2, 0, 1))[..., None]
    (glow_u, glow_v, glow_width, glow_height), glow_colour = IRIS_GLOW
    glow_radius = np.sqrt(((u - glow_u) / glow_width) ** 2 + ((v - glow_v) / glow_height) ** 2)
    colour = mix(colour, glow_colour, 0.85 * (1 - smoothstep(0.5, 1.0, glow_radius)))
    radius = np.sqrt(u ** 2 + v ** 2)
    ring_radius, ring_colour = IRIS_RING
    ring = (1 - smoothstep(0.0, 0.035 + edge, np.abs(radius - ring_radius))) * smoothstep(-0.1, 0.2, v)
    colour = mix(colour, ring_colour, 0.35 * ring)
    (pupil_u, pupil_v, pupil_width, pupil_height), pupil_fill, pupil_outline = PUPIL
    pupil_radius = np.sqrt(((u - pupil_u) / pupil_width) ** 2 + ((v - pupil_v) / pupil_height) ** 2)
    softness = 2 * edge / pupil_width
    colour = mix(colour, pupil_outline, 1 - smoothstep(1.0 - softness, 1.0, pupil_radius))
    colour = mix(colour, pupil_fill, 1 - smoothstep(0.72 - softness, 0.72, pupil_radius))
    colour = mix(colour, IRIS_RIM, 0.35 * smoothstep(0.80, 0.94, radius))  # soft darkening into the rim
    colour = mix(colour, IRIS_RIM, smoothstep(0.955 - edge, 0.955 + edge, radius))
    alpha = 1 - smoothstep(1.0 - edge, 1.0 + edge, radius)
    return colour, alpha


def paint_highlights(u, v, aspect, edge, inward):
    """Highlight alpha (white) from texel ellipse coordinates with H1's four highlights; inward is +1 where the nose
    lies toward +u (the image-left eye) and -1 for the other eye, so the layout mirrors between the eyes."""
    alpha = np.zeros(u.shape, np.float32)
    across = u * inward
    for centre_u, centre_v, size_u, size_v, angle, opacity in HIGHLIGHTS:
        # v counts half heights; dividing by the aspect turns it into half widths, the unit of the sizes.
        offset_u, offset_v = across - centre_u, (v - centre_v) / aspect
        turn = np.radians(angle) * inward
        along = offset_u * np.cos(turn) + offset_v * np.sin(turn)
        side = -offset_u * np.sin(turn) + offset_v * np.cos(turn)
        radius = np.sqrt((along / size_u) ** 2 + (side / size_v) ** 2)
        alpha = np.maximum(alpha, opacity * (1 - smoothstep(1.0 - 2 * edge / size_v, 1.0, radius)))
    return alpha


def paint_eye_white(positions, openings, pixels):
    """Eye white colour from a position map: off-white, H1's mauve-grey shadow under the upper lid (by depth inside the
    model's eye opening, 0 at its upper edge and 1 at its lower edge) and a faint pink at both corners."""
    sheet_x, sheet_y = sheet_coordinates(positions, pixels)
    depth = np.full(positions.shape[:2], 9.0, np.float32)
    corner = np.zeros(positions.shape[:2], np.float32)
    for outward, opening in openings.items():
        side = (positions[..., 0] < 0) if outward < 0 else (positions[..., 0] >= 0)
        low, high = sorted((opening["outer"], opening["inner"]))
        clipped = np.clip(np.nan_to_num(sheet_x, nan=low), low, high)
        top = np.interp(clipped, *opening["top"])
        bottom = np.interp(clipped, *opening["bottom"])
        depth = np.where(side, (np.nan_to_num(sheet_y, nan=9e3) - top) / np.maximum(bottom - top, 1.0), depth)
        t = (clipped - opening["outer"]) / (opening["inner"] - opening["outer"])
        corner = np.where(side, np.maximum(1 - smoothstep(0.0, 0.12, t), smoothstep(0.9, 1.0, t)), corner)
    colour = mix(flat(EYE_WHITE, depth.shape), EYE_WHITE_CORNER, 0.35 * corner)
    (fade_start, fade_end), shadow_colour = EYE_WHITE_SHADOW
    return mix(colour, shadow_colour, 1 - smoothstep(fade_start, fade_end, depth))


def rgba(colour, alpha):
    """Pack an RGB float image and an alpha map into an 8-bit RGBA image (NaN-free)."""
    out = np.zeros(alpha.shape + (4,), np.uint8)
    out[..., :3] = np.clip(np.nan_to_num(colour), 0, 255).astype(np.uint8)
    out[..., 3] = np.clip(np.nan_to_num(alpha) * 255, 0, 255).astype(np.uint8)
    return out


def flat(colour, shape):
    """A flat RGB image of one colour."""
    return np.ones(shape + (3,), np.float32) * np.array(colour, np.float32)


def crease_stroke(marks, shape, scale=4):
    """A smooth tapered stroke along a quadratic fitted to each eye's drawn crease, rendered at scale times the face
    sheet resolution (the drawn crease is a broken one-pixel line)."""
    canvas = np.zeros((shape[0] * scale, shape[1] * scale), np.float32)
    for mark in marks.values():
        rows, columns = np.nonzero(mark["crease"] > 0)
        if len(columns) < 10:
            continue
        curve = np.polyfit(columns, rows, 2)
        for x in np.linspace(columns.min(), columns.max(), 400):
            t = (x - columns.min()) / (columns.max() - columns.min())
            radius = 0.5 * CREASE_WIDTH * np.sin(np.pi * t) ** 0.5 * scale
            cv2.circle(canvas, (int(round(x * scale)), int(round(np.polyval(curve, x) * scale))),
                       max(1, int(round(radius))), 1.0, -1, lineType=cv2.LINE_AA)
    return canvas


def largest_loop(segments):
    """The points of the largest chain of segments joined end to end: the eye opening's outline, without the stray
    boundary edges of other skin holes that fall in the same band."""
    groups = {}  # endpoint -> group id; merge groups that share an endpoint
    members = []
    for segment in segments:
        keys = [tuple(np.round(point, 7)) for point in segment]
        found = sorted({groups[key] for key in keys if key in groups})
        target = found[0] if found else len(members)
        if not found:
            members.append([])
        for other in found[1:]:
            members[target].extend(members[other])
            for key in [key for key, group in groups.items() if group == other]:
                groups[key] = target
            members[other] = []
        members[target].append(segment)
        for key in keys:
            groups[key] = target
    return [point for segment in max(members, key=len) for point in segment]


def eye_opening(hole_segments, pixels, outward):
    """One eye opening of the model on the face sheet: its outer and inner corner x, its upper and lower edges as
    (x ascending, y) arrays and all outline points, from the opening's outline (outward -1 = image-left eye, +1 =
    image-right eye)."""
    points = np.array(largest_loop([segment for segment in hole_segments
                                    if np.sign(np.mean([corner[0] for corner in segment])) == outward]))
    sheet_x = pixels["midline"] + points[:, 0] * pixels["head"]
    sheet_y = pixels["top"] + points[:, 1] * pixels["head"]
    outer, inner = (sheet_x.argmin(), sheet_x.argmax()) if outward < 0 else (sheet_x.argmax(), sheet_x.argmin())
    chord = np.interp(sheet_x, sorted([sheet_x[outer], sheet_x[inner]]),
                      [sheet_y[outer], sheet_y[inner]] if sheet_x[outer] < sheet_x[inner] else [sheet_y[inner], sheet_y[outer]])
    edges = {}
    for name, half in (("top", sheet_y <= chord), ("bottom", sheet_y >= chord)):
        order = np.argsort(sheet_x[half])
        edges[name] = (sheet_x[half][order], sheet_y[half][order])
    return {"outer": sheet_x[outer], "inner": sheet_x[inner], "width": abs(sheet_x[outer] - sheet_x[inner]),
            "outline": (sheet_x, sheet_y), **edges}


def lower_lid_stroke(openings, shape, scale=4):
    """A thin stroke just below the bottom edge of each of the model's eye openings, rendered at scale times the face
    sheet resolution: full strength at the outer corner, fading to nothing before the inner corner, tapered at both
    ends, like the soft lower lid of the reference drawings."""
    canvas = np.zeros((shape[0] * scale, shape[1] * scale), np.float32)
    for opening in openings.values():
        bottom_x, bottom_y = opening["bottom"]
        for x in np.linspace(bottom_x.min(), bottom_x.max(), 400):
            t = (x - opening["outer"]) / (opening["inner"] - opening["outer"])  # 0 outer corner, 1 inner corner
            strength = LOWER_LID_ALPHA * (1 - smoothstep(0.35, 0.8, t))
            radius = 0.5 * LOWER_LID_WIDTH * np.sin(np.pi * min(t / 0.8, 1.0)) ** 0.5
            if strength <= 0 or t < 0.06:  # the corner itself maps to a smear of texels; the lash wing covers it
                continue
            y = np.interp(x, bottom_x, bottom_y) + 0.5 * radius  # sit just outside the opening, touching it
            cv2.circle(canvas, (int(round(x * scale)), int(round(y * scale))), max(1, int(round(radius * scale))),
                       float(strength), -1, lineType=cv2.LINE_AA)
    return canvas


def tapered_stroke(canvas, spine, thickness, scale):
    """Fill a stroke along a spine (N x 2 face sheet points) whose thickness (N, in face sheet pixels) varies along it."""
    direction = np.gradient(spine, axis=0)
    normal = np.stack([-direction[:, 1], direction[:, 0]], 1) / (np.linalg.norm(direction, axis=1, keepdims=True) + 1e-9)
    outline = np.vstack([spine + normal * thickness[:, None] / 2, (spine - normal * thickness[:, None] / 2)[::-1]])
    cv2.fillPoly(canvas, [np.round(outline * scale).astype(np.int32)], 255, lineType=cv2.LINE_AA)


def upper_lash(openings, shape, scale=4):
    """The upper lash of both eyes at scale times the face sheet resolution, built on the model's eye openings with
    H1's design: a band above the upper edge (LASH_PROFILE), a long thin wing, two flicks and a line down the outer
    corner. Returns coverage (0..1), an interior map (0 at the band's edges, 1 inside), a height map (0 at the eye,
    1 at the band's top) and a strand map (0..1), which together colour the lash."""
    canvas = np.zeros((shape[0] * scale, shape[1] * scale), np.uint8)
    height = np.zeros(canvas.shape, np.float32)
    strands = np.zeros(canvas.shape, np.float32)
    for outward, opening in openings.items():
        width = opening["width"]
        t = np.linspace(0, 1, 400)
        x = opening["outer"] + t * (opening["inner"] - opening["outer"])
        # The outline is a coarse polyline; smooth it (about 4 % of the eye width) so the band's top edge is a curve.
        edge = cv2.GaussianBlur(np.interp(x, *opening["top"]).reshape(1, -1), (0, 0), sigmaX=16,
                                borderType=cv2.BORDER_REPLICATE).ravel()
        thickness = np.interp(t, *LASH_PROFILE) * width
        band = np.vstack([np.stack([x, edge - thickness], 1), np.stack([x, edge + 0.015 * width], 1)[::-1]])
        cv2.fillPoly(canvas, [np.round(band * scale).astype(np.int32)], 255, lineType=cv2.LINE_AA)
        overlap = np.vstack([np.stack([x, edge], 1), np.stack([x, edge + 0.015 * width], 1)[::-1]])
        cv2.fillPoly(height, [np.round(overlap * scale).astype(np.int32)], 0.01)  # below the edge: the eye end
        levels = 12  # the band in horizontal slices, each painted with its height
        for level in range(levels):
            low, high = level / levels, (level + 1) / levels
            strip = np.vstack([np.stack([x, edge - high * thickness], 1), np.stack([x, edge - low * thickness], 1)[::-1]])
            cv2.fillPoly(height, [np.round(strip * scale).astype(np.int32)], (level + 0.5) / levels)
        for level, first, last, strength in LASH_STRANDS:
            inside = (t >= first) & (t <= last)
            fade = np.sin(np.pi * (t[inside] - first) / (last - first)) ** 0.7
            spine = np.stack([x[inside], edge[inside] - level * thickness[inside]], 1)
            strand = np.zeros(canvas.shape, np.uint8)
            tapered_stroke(strand, spine, LASH_STRAND_WIDTH * width * fade + 0.1, scale)
            strands = np.maximum(strands, strength * strand.astype(np.float32) / 255)
        # The wing starts as thick as the band's outer end and narrows fast into a long thin tail that lifts a little.
        length, tail = LASH_WING
        s = np.linspace(0, 1, 80)
        spine = np.stack([opening["outer"] + outward * s * length * width,
                          edge[0] - thickness[0] * (0.45 + 0.2 * s)], 1)
        tapered_stroke(canvas, spine, 0.9 * thickness[0] * (1 - s) ** 3 + tail * width * (1 - s) + 0.3, scale)
        for position, flick_length, lean in LASH_FLICKS:
            index = int(position * (len(t) - 1))
            base = np.array([x[index], edge[index] - thickness[index] + 0.01 * width])
            heading = np.radians(lean)
            spine = np.stack([base[0] + outward * (np.sin(heading) * s + 0.25 * s ** 2) * flick_length * width,
                              base[1] - np.cos(heading) * s * flick_length * width], 1)
            tapered_stroke(canvas, spine, 0.05 * width * (1 - s) + 0.3, scale)
        # The opening's outer end is a near-vertical edge: cover it from the band down, then follow the lower edge
        # inward. The stroke is centred on the edge, so only its outer half shows (the opening has no lash mesh).
        reach, corner_thickness = CORNER_LINE
        bottom_x, bottom_y = opening["bottom"]
        end = (opening["outline"][0] - opening["outer"]) * outward > -0.06 * width
        side_y = np.sort(opening["outline"][1][end])
        side = np.stack([np.full(len(side_y), opening["outer"]), side_y], 1)
        line_x = opening["outer"] - outward * s * reach * width
        lower = np.stack([line_x, np.interp(line_x, bottom_x, bottom_y)], 1)
        spine = np.vstack([[opening["outer"], edge[0]], side, lower])
        spine = cv2.GaussianBlur(spine.reshape(-1, 1, 2), (0, 0), sigmaX=3, borderType=cv2.BORDER_REPLICATE).reshape(-1, 2)
        fade = np.concatenate([np.ones(len(side) + 1), (1 - s) ** 1.2])
        tapered_stroke(canvas, spine, corner_thickness * width * fade + 0.3, scale)
    height[(height == 0) & (canvas > 0)] = 0.5  # wing, flicks and corner line: a mid tone like the band's outer end
    height = cv2.GaussianBlur(height, (0, 0), sigmaX=2 * scale)
    coverage = canvas.astype(np.float32) / 255
    distance = cv2.distanceTransform((canvas > 127).astype(np.uint8), cv2.DIST_L2, 5) / scale
    return coverage, smoothstep(0.8, 2.6, distance), height, strands


def sample_scaled(positions, pixels, mask, scale):
    """Sample a mask drawn at scale times the face sheet resolution at the texels of a position map."""
    sheet_x, sheet_y = sheet_coordinates(positions, pixels)
    return cv2.remap(mask, np.nan_to_num(sheet_x * scale, nan=-10).astype(np.float32),
                     np.nan_to_num(sheet_y * scale, nan=-10).astype(np.float32), cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_CONSTANT, borderValue=0)


def check_picture(image, fits, marks, lash, lid, path):
    """Draw the shapes over the face sheet: upper lash green, lower lid magenta, brow blue, crease red, iris yellow,
    highlights white."""
    canvas = image.copy()
    canvas[lash[::4, ::4] > 0.5] = (0, 160, 0)
    canvas[lid[::4, ::4] > 0.1] = (200, 0, 200)
    for (eye, part), (source, _, inverse) in fits.items():
        placed = cv2.warpAffine(source, cv2.invertAffineTransform(inverse), (image.shape[1], image.shape[0]))
        canvas[placed > 0.5] = (0.4 * canvas[placed > 0.5] + 0.6 * np.array((255, 80, 0))).astype(np.uint8)
    for mark in marks.values():
        canvas[mark["crease"] > 0] = (0, 0, 255)
        centre_x, centre_y, half_width, half_height = mark["iris"]
        cv2.ellipse(canvas, ((centre_x, centre_y), (2 * half_width, 2 * half_height), 0), (0, 220, 255), 1)
        inward = -mark["outward"]
        for centre_u, centre_v, size_u, size_v, angle, _ in HIGHLIGHTS:
            cv2.ellipse(canvas, ((centre_x + inward * centre_u * half_width, centre_y + centre_v * half_height),
                                 (2 * size_u * half_width, 2 * size_v * half_width), inward * angle), (255, 255, 255), 1)
    cv2.imwrite(path, canvas)


def main():
    """Build the shapes, paint the five textures and write them with the check picture."""
    uv_world_path, out_folder = sys.argv[1:3]
    os.makedirs(out_folder, exist_ok=True)
    image = cv2.imread(FACE_SHEET)
    landmarks, pixels = drawing_landmarks(image)
    marks = drawn_marks(image, landmarks, pixels)
    fits = fit_parts(image, marks)
    triangles = json.load(open(uv_world_path))
    openings = {outward: eye_opening(triangles["EyeHole"], pixels, outward) for outward in (-1, 1)}
    lash, lash_inside, lash_height, lash_strands = upper_lash(openings, image.shape[:2])
    lid = lower_lid_stroke(openings, image.shape[:2])
    check_picture(image, fits, marks, lash, lid, os.path.join(out_folder, "fit_check.png"))
    brow, brow_shade = PALETTE["eyebrow"]["base"], PALETTE["eyebrow"]["shade"]

    def write(name, colour, alpha):
        """Save one RGBA texture into the output folder."""
        cv2.imwrite(os.path.join(out_folder, name), cv2.cvtColor(rgba(colour, alpha), cv2.COLOR_RGBA2BGRA))

    width, height = SIZES["EyeIris"]
    positions = position_map(triangles["EyeIris"], width, height)
    u, v, aspect, edge = iris_texel_coordinates(positions, pixels, marks)
    write("iris.png", *paint_iris(u, v, edge))

    width, height = SIZES["EyeHighlight"]
    positions = position_map(triangles["EyeHighlight"], width, height)
    u, v, aspect, edge = iris_texel_coordinates(positions, pixels, marks)
    inward = np.where(np.nan_to_num(positions[..., 0]) < 0, 1.0, -1.0)
    alpha = paint_highlights(u, v, aspect, edge, inward)
    write("highlight.png", flat((255, 255, 255), alpha.shape), alpha)

    width, height = SIZES["EyeWhite"]
    positions = position_map(triangles["EyeWhite"], width, height)
    write("eyewhite.png", paint_eye_white(positions, openings, pixels), np.ones((height, width), np.float32))

    width, height = SIZES["FaceEyeline"]
    positions = position_map(triangles["FaceEyeline"], width, height)
    upper = sample_scaled(positions, pixels, lash, 4)
    inside = sample_scaled(positions, pixels, lash_inside, 4)
    band_height = sample_scaled(positions, pixels, lash_height, 4)[..., None]
    strand = sample_scaled(positions, pixels, lash_strands, 4) * inside
    lower = sample_scaled(positions, pixels, lid, 4)
    crease = sample_scaled(positions, pixels, crease_stroke(marks, image.shape[:2]), 4)
    total = upper + lower + crease + 1e-6  # colour follows whichever shape dominates the texel
    fill = np.array(LASH_FILL[0], np.float32) * (1 - band_height) + np.array(LASH_FILL[1], np.float32) * band_height
    lash_colour = mix(mix(flat(LASH_EDGE, upper.shape), fill, inside), LASH_STRAND, strand)
    colour = (lash_colour * (upper / total)[..., None]
              + np.array(LOWER_LASH, np.float32) * (lower / total)[..., None]
              + np.array(CREASE_COLOUR, np.float32) * (crease / total)[..., None])
    write("eyeline.png", colour, np.maximum(np.maximum(upper, lower), 0.85 * crease))

    width, height = SIZES["FaceBrow"]
    positions = position_map(triangles["FaceBrow"], width, height)
    coverage = sample_part(positions, pixels, fits, "brow")
    darkness = sample_part(positions, pixels, fits, "brow", which="darkness")[..., None]
    write("brow.png", flat(brow, coverage.shape) * (1 - darkness) + np.array(brow_shade, np.float32) * darkness, coverage)
    print("EYE TEXTURES written to", out_folder)


main()
