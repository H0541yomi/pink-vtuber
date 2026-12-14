"""Side-by-side head sheets (turnaround drawing | model) for independent hair verifiers, scaled and anchored the same
way on both sides so a verifier can compare positions against guide lines instead of judging by eye.

Each image is scaled so its own front-view pupil distance (PD, measured in the normalised turnaround, skull top to
soles = 1000 rows) becomes PD_PIXELS, then anchored: front and q45 on the midpoint of the two irises, side on the visible
iris, back on the head's centre line at the front view's eye height. Vertical guide lines run every 0.25 PD from the
anchor (red = anchor, green = pupils in the front view), horizontal ones every 0.25 PD from the eye line.

With --body the sheets cover the rest of the figure instead: both images scaled to BODY_HEIGHT pixels from skull top
to soles and anchored on the leg centre, one tile for the torso (BODY_REGIONS "upper") and one for the legs ("lower"),
guide lines every 2.5 % of the height labelled in % from the skull top.

Run: python3 v3/tools/hair_sheet.py TURNAROUND_FOLDER OUT_FOLDER [--body]
TURNAROUND_FOLDER is the output of v3/tools/turnaround_check.py (model_VIEW_colour.png and model_VIEW_mask.png).
Writes OUT_FOLDER/hair_VIEW.png (or body_VIEW_upper.png and body_VIEW_lower.png) for front, q45, side and back.
"""
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import check_references as references  # noqa: E402

TILE = 900  # output tile size in pixels
PD_PIXELS = 150  # pupil distance in the output
IRIS_MERGE = 11  # pixels: iris fragments closer than this (in the 1536-row turnaround) are one iris
ANCHORS = {"front": (450, 380), "q45": (450, 380), "side": (330, 380), "back": (450, 380)}  # output pixel of the
# anchor; the side view's sits left of centre so the back of the head and the clip fit
VIEWS = ("front", "q45", "side", "back")
BODY_HEIGHT = 1800  # skull top to soles in the --body output, pixels
BODY_REGIONS = {"upper": 0.10, "lower": 0.50}  # height share shown at each body tile's top edge
BODY_STEP = 0.025  # height share between body guide lines
BACKDROP = (238, 233, 236)  # BGR of the drawings' pale background, behind the model in the body sheets


def irises(image, top, bottom):
    """Centres (x, y) of the teal irises in the head rows of an image, largest first (at most two). A drawn iris breaks
    into fragments around its dark pupil and highlights, so fragments within IRIS_MERGE pixels count as one iris and
    its centre is the mean of all its teal pixels."""
    blue, green, red = [image[..., channel].astype(int) for channel in range(3)]
    teal = (green > red + 25) & (blue > red + 20) & (green > 90)
    head = np.zeros_like(teal)
    head_bottom = int(top + 0.2 * (bottom - top))
    head[top:head_bottom] = teal[top:head_bottom]
    merged = cv2.dilate(head.astype(np.uint8), np.ones((IRIS_MERGE, IRIS_MERGE), np.uint8))
    _, labels = cv2.connectedComponents(merged)
    rows, columns = np.nonzero(head)
    groups = labels[rows, columns]
    found = []
    for label in np.unique(groups):
        inside = groups == label
        if inside.sum() >= 6:
            found.append((inside.sum(), (columns[inside].mean(), rows[inside].mean())))
    return [centre for _, centre in sorted(found, reverse=True)[:2]]


def measure(image, mask):
    """Skull top and sole rows of a full-body image, and its leg centre column, in image pixels."""
    top, bottom = references.normaliser(mask)
    legs = np.nonzero(mask[int(top + 0.6 * (bottom - top)):bottom + 1])[1]  # as references.leg_centre
    return top, bottom, float(legs.mean())


def front_scale(image, mask):
    """Front-view PD and eye height as fractions of the skull-to-sole height."""
    top, bottom, _ = measure(image, mask)
    found = irises(image, top, bottom)
    if len(found) != 2:
        raise SystemExit(f"front view: found {len(found)} irises, need 2")
    (x0, y0), (x1, y1) = found
    height = bottom - top
    return abs(x1 - x0) / height, ((y0 + y1) / 2 - top) / height


def tile(image, mask, view, pd_share, eye_share):
    """Scale and shift one image into a TILE x TILE tile per the anchor rule for its view."""
    top, bottom, centre = measure(image, mask)
    height = bottom - top
    scale = PD_PIXELS / (pd_share * height)
    found = irises(image, top, bottom)
    if view in ("front", "q45"):
        if len(found) != 2:
            raise SystemExit(f"{view}: found {len(found)} irises, need 2")
        anchor = np.mean(found, axis=0)
    elif view == "side":
        if not found:
            raise SystemExit("side: no iris found")
        anchor = np.array(found[0])
    else:
        anchor = np.array([centre, top + eye_share * height])
    target = ANCHORS[view]
    matrix = np.array([[scale, 0, target[0] - scale * anchor[0]], [0, scale, target[1] - scale * anchor[1]]])
    return cv2.warpAffine(image, matrix, (TILE, TILE), flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))


def body_tile(image, mask, region):
    """Scale an image to BODY_HEIGHT skull-to-sole pixels and shift it so the leg centre is the tile's middle column
    and the region's top height share is the tile's top row."""
    top, bottom, centre = measure(image, mask)
    scale = BODY_HEIGHT / (bottom - top)
    matrix = np.array([[scale, 0, TILE / 2 - scale * centre],
                       [0, scale, -scale * top - BODY_REGIONS[region] * BODY_HEIGHT]])
    return cv2.warpAffine(image, matrix, (TILE, TILE), flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))


def guides(panel, view, anchor=None, step=PD_PIXELS / 4, label=lambda offset: f"{offset / 4:+.1f}",
           label_start=0.0):
    """Draw guide lines every step pixels from the anchor (red) and label every second one; defaults are the head
    sheets' 0.25 PD grid. Horizontal labels show label_start plus the offset (body sheets: height share)."""
    anchor_x, anchor_y = anchor or ANCHORS[view]
    for offset in range(-int(anchor_x // step), int((TILE - anchor_x) // step) + 1):
        x = round(anchor_x + offset * step)
        colour = (0, 0, 255) if offset == 0 else (0, 170, 0) if view == "front" and abs(offset) == 2 and anchor is None \
            else (255, 160, 0)
        cv2.line(panel, (x, 0), (x, TILE), colour, 1)
        if offset % 2 == 0:
            cv2.putText(panel, label(offset), (x + 2, TILE - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 0, 0), 1)
    for offset in range(-int(anchor_y // step), int((TILE - anchor_y) // step) + 1):
        y = round(anchor_y + offset * step)
        cv2.line(panel, (0, y), (TILE, y), (0, 0, 255) if offset == 0 else (255, 160, 0), 1)
        if offset % 2 == 0:
            text = label(offset) if anchor is None else f"{100 * (label_start + offset * BODY_STEP):.1f}%"
            cv2.putText(panel, text, (2, y - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 0, 0), 1)
    return panel


def main():
    """Build the four sheets."""
    folder, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    sources = {}
    for view in VIEWS:
        drawing = cv2.imread(os.path.join(references.TURNAROUND, f"flat_{view}.png"))
        drawing_mask, _ = references.silhouette(drawing)
        model = cv2.imread(os.path.join(folder, f"model_{view}_colour.png"))
        model_mask = cv2.imread(os.path.join(folder, f"model_{view}_mask.png"), cv2.IMREAD_GRAYSCALE) > 127
        sources[view] = ((drawing, drawing_mask), (model, model_mask))
    if "--body" in sys.argv:
        step = BODY_STEP * BODY_HEIGHT
        for view in VIEWS:
            for region, start in BODY_REGIONS.items():
                panels = []
                for (image, mask), title in zip(sources[view], ("drawing", "model")):
                    if title == "model":  # dark legs vanish on the render's dark background: use the drawings'
                        image = np.where(mask[..., None], image, np.array(BACKDROP, np.uint8))
                    panel = guides(body_tile(image, mask, region), view, (TILE // 2, 0), step,
                                   lambda offset: f"{100 * offset * BODY_STEP:+.1f}%", start)
                    cv2.putText(panel, f"{title} {view} {region}", (8, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                                (0, 0, 0), 1)
                    panels.append(panel)
                path = os.path.join(out, f"body_{view}_{region}.png")
                cv2.imwrite(path, np.hstack([panels[0], np.full((TILE, 6, 3), 0, np.uint8), panels[1]]))
                print("WROTE", path)
        return
    drawing_front, model_front = sources["front"]
    shares = (front_scale(*drawing_front), front_scale(*model_front))
    for view in VIEWS:
        panels = []
        for (image, mask), (pd_share, eye_share), title in zip(sources[view], shares, ("drawing", "model")):
            panel = guides(tile(image, mask, view, pd_share, eye_share), view)
            cv2.putText(panel, f"{title} {view}", (8, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 1)
            panels.append(panel)
        path = os.path.join(out, f"hair_{view}.png")
        cv2.imwrite(path, np.hstack([panels[0], np.full((TILE, 6, 3), 0, np.uint8), panels[1]]))
        print("WROTE", path)


if __name__ == "__main__":
    main()
