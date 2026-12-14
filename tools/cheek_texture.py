"""Cheek and nose detail layer for the VRoid face (the rendered detail of refs/final/H1_head.png): thin diagonal
blush hatching and a small white sparkle on each cheek, a white highlight on the nose tip and a soft one under the
lower lip. It finds the blush, nose and mouth on the face skin texture the model already has, and paints a
transparent layer in the same UV layout, for import into VRoid's Cheeks texture editor.

Run: python3 v3/tools/cheek_texture.py FACE_SKIN.png OUT.png [CHECK.png]
FACE_SKIN.png is the face's base colour texture saved from an exported model; CHECK.png shows the layer over it.
"""
import sys

import cv2
import numpy as np

# Measured on H1's front head, in units of the blush radius r (the blush's half width).
HATCH = {"count": 6, "angle": 55, "length": 0.62, "spacing": 0.22, "width": 2.2, "lift": 0.12,
         "colour": (226, 140, 158), "alpha": 0.5}  # "/" strokes across the upper middle of the blush
SPARKLE = {"offset": (0.55, -0.45), "radius": 0.06, "alpha": 0.9}  # outward and up from the blush centre
NOSE_HIGHLIGHT = {"above": 9, "radius": 5, "alpha": 0.8}  # pixels above the nose tick
LIP_HIGHLIGHT = {"below": 16, "radius": 4, "alpha": 0.55}  # pixels below the mouth line


def blush_centres(skin):
    """Centre and radius (pixels) of the blush on each side of the face, where the green channel dips most below the
    surrounding skin (the blush is pink: lower green at almost the same red)."""
    green = cv2.GaussianBlur(skin[..., 1].astype(np.float32), (0, 0), 12)
    height, width = green.shape
    band = slice(int(0.5 * height), int(0.8 * height))
    background = np.median(green[band, int(0.3 * width):int(0.7 * width)])
    centres = []
    for low, high in ((int(0.15 * width), width // 2 - 20), (width // 2 + 20, int(0.85 * width))):
        region = green[band, low:high]
        row, column = np.unravel_index(np.argmin(region), region.shape)
        depth = background - region[row, column]
        covered = (background - region) > 0.5 * depth  # the blush's half-depth footprint
        columns = np.nonzero(covered[row])[0]
        centres.append((low + column, band.start + row, 0.5 * (columns.max() - columns.min() + 1)))
    return centres


def feature_rows(skin, centre_x, top, bottom):
    """Rows of the nose tick and the mouth line on the face's midline: the two darkest short runs between top and
    bottom."""
    column = skin[top:bottom, centre_x - 1:centre_x + 2].astype(np.float32).mean(axis=(1, 2))
    darkness = np.median(column) - column
    rows = np.nonzero(darkness > max(6.0, 0.12 * darkness.max()))[0]  # the nose tick is much fainter than the mouth
    groups = np.split(rows, np.nonzero(np.diff(rows) > 4)[0] + 1)
    centres = sorted(top + int(group.mean()) for group in groups if len(group))
    return centres[0], centres[-1]


def paint(canvas, mask_function):
    """Add a soft shape to an RGBA float canvas: mask_function draws coverage on a blank 8-bit mask (at 4x) and
    returns (colour, alpha); the shape is composited over what is already there."""
    scale = 4
    mask = np.zeros((canvas.shape[0] * scale, canvas.shape[1] * scale), np.uint8)
    colour, alpha = mask_function(mask, scale)
    coverage = cv2.resize(mask, (canvas.shape[1], canvas.shape[0]), interpolation=cv2.INTER_AREA) / 255.0 * alpha
    old_alpha = canvas[..., 3:4]
    new_alpha = coverage[..., None] + old_alpha * (1 - coverage[..., None])
    canvas[..., :3] = (np.array(colour) * coverage[..., None] + canvas[..., :3] * old_alpha * (1 - coverage[..., None])) \
        / np.maximum(new_alpha, 1e-6)
    canvas[..., 3:4] = new_alpha


def main():
    """Find the features, paint the layer and write it (and the check picture)."""
    skin = cv2.imread(sys.argv[1])[:, :, ::-1]
    height, width = skin.shape[:2]
    canvas = np.zeros((height, width, 4), np.float32)
    blushes = blush_centres(skin)
    for index, (centre_x, centre_y, radius) in enumerate(blushes):
        outward = -1 if index == 0 else 1
        angle = np.radians(HATCH["angle"])
        along = np.array([np.cos(angle), -np.sin(angle)])  # "/" in image coordinates (y down)
        sideways = np.array([1.0, 0.0])  # H1 sets the strokes side by side in a row
        middle = np.array([centre_x, centre_y - HATCH["lift"] * radius])
        for stroke in range(HATCH["count"]):
            offset = (stroke - (HATCH["count"] - 1) / 2) * HATCH["spacing"] * radius
            length = HATCH["length"] * radius * (1 - 0.25 * abs(stroke - (HATCH["count"] - 1) / 2) / HATCH["count"])
            start, end = middle + sideways * offset - along * length / 2, middle + sideways * offset + along * length / 2

            def stroke_mask(mask, scale, start=start, end=end):
                """A thin line tapered at both ends, drawn as a row of shrinking circles."""
                for t in np.linspace(0, 1, 60):
                    point = (start + (end - start) * t) * scale
                    radius_here = 0.5 * HATCH["width"] * scale * np.sin(np.pi * t) ** 0.6
                    cv2.circle(mask, tuple(int(round(value)) for value in point), max(1, int(round(radius_here))),
                               255, -1, lineType=cv2.LINE_AA)
                return HATCH["colour"], HATCH["alpha"]
            paint(canvas, stroke_mask)
        sparkle_centre = (centre_x + outward * SPARKLE["offset"][0] * radius, centre_y + SPARKLE["offset"][1] * radius)

        def sparkle_mask(mask, scale, sparkle_centre=sparkle_centre, radius=radius):
            """A small white dot."""
            cv2.circle(mask, tuple(int(round(value * scale)) for value in sparkle_centre),
                       int(round(SPARKLE["radius"] * radius * scale)), 255, -1, lineType=cv2.LINE_AA)
            return (255, 255, 255), SPARKLE["alpha"]
        paint(canvas, sparkle_mask)
    midline = width // 2
    nose_row, mouth_row = feature_rows(skin, midline, int(max(b[1] for b in blushes)), int(0.85 * height))
    for row, size, alpha in ((nose_row - NOSE_HIGHLIGHT["above"], NOSE_HIGHLIGHT["radius"], NOSE_HIGHLIGHT["alpha"]),
                             (mouth_row + LIP_HIGHLIGHT["below"], LIP_HIGHLIGHT["radius"], LIP_HIGHLIGHT["alpha"])):
        def dot_mask(mask, scale, row=row, size=size, alpha=alpha):
            """A soft white dot on the midline."""
            cv2.circle(mask, (midline * scale, row * scale), size * scale, 255, -1, lineType=cv2.LINE_AA)
            mask[:] = cv2.GaussianBlur(mask, (0, 0), size * scale * 0.4)
            return (255, 255, 255), alpha
        paint(canvas, dot_mask)
    layer = np.zeros((height, width, 4), np.uint8)
    layer[..., :3] = np.clip(canvas[..., :3], 0, 255)
    layer[..., 3] = np.clip(canvas[..., 3] * 255, 0, 255)
    cv2.imwrite(sys.argv[2], cv2.cvtColor(layer, cv2.COLOR_RGBA2BGRA))
    print("CHEEKS blush", [tuple(int(value) for value in blush) for blush in blushes], "nose row", nose_row,
          "mouth row", mouth_row)
    if len(sys.argv) > 3:
        alpha = canvas[..., 3:4]
        check = skin * (1 - alpha) + canvas[..., :3] * alpha
        cv2.imwrite(sys.argv[3], cv2.cvtColor(check.astype(np.uint8), cv2.COLOR_RGB2BGR))


main()
