"""Compare a model with the v3 turnaround (HANDOFF step 3.5: proportions and outlines with calibrated cameras).

It exists so each export is scored against the drawings in the same frame the reference check uses. Each view is
rendered in the A-pose at the drawing's measured body yaw (v3/refs/consistency.md), then drawing and render are
normalised alike (skull top to soles = 1000 rows, legs centred; v3/check_references.py). Per view it reports the
silhouette IoU for the whole figure, the head (rows 0-200) and the legs (rows 560 and below; the outfit above them
is unfinished until step 4), and the skirt hem, stocking top and ankle rows of both. Writes OUT/turnaround.png
(drawing | model | overlay per view: green drawing only, magenta model only, white both) and OUT/turnaround.json.
Run: python3 v3/tools/turnaround_check.py MODEL.blend OUT_DIR
"""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import check_references as references  # noqa: E402  (shares the drawing measurements)

BLENDER = "/Applications/Blender.app/Contents/MacOS/Blender"
# measured body yaw per view (check_references.py, round 3); the camera uses these, not the labels
VIEW_YAWS = {"front": -1.0, "q45": -44.1, "side": -89.2, "bq135": -126.7, "back": -178.5}
HEAD_ROWS, LEG_ROW = 200, 560


def render_view(model, folder, view, yaw):
    """Render the model's silhouette and an EEVEE colour image for one view; return their paths."""
    paths = {}
    for kind, flags in (("mask", ["--silhouette"]), ("colour", ["--eevee"])):
        path = os.path.join(folder, f"model_{view}_{kind}.png")
        command = [BLENDER, "-b", model, "-P", os.path.join(HERE, "render.py"), "--", path, "front",
                   "--pose=apose", f"--yaw={yaw}", *flags]
        result = subprocess.run(command, capture_output=True, text=True)
        if "RENDERED" not in result.stdout:
            raise RuntimeError(f"render failed: {view} {kind}\n{result.stdout[-2000:]}")
        paths[kind] = path
    return paths


def model_rows(colour, mask):
    """Skirt hem, stocking top and ankle rows of a normalised model render: the skin band between the skirt and
    the stockings in a window around the legs' centre, and the narrowest leg row near the feet."""
    centre = round(references.leg_centre(mask))
    window = slice(max(centre - 70, 0), centre + 70)
    bright = (colour.max(axis=2) > 170) & mask
    fraction = bright[:, window].sum(axis=1) / np.maximum(mask[:, window].sum(axis=1), 1)
    band = [row for row in range(380, 700) if fraction[row] > 0.5]
    rows = {"skirt hem": None, "stocking top": None}
    if band:
        run = max(np.split(np.array(band), np.nonzero(np.diff(band) > 2)[0] + 1), key=len)
        rows = {"skirt hem": float(run[0]), "stocking top": float(run[-1])}
    width = np.convolve(mask.sum(axis=1).astype(float), np.ones(9) / 9, mode="same")
    rows["ankle"] = float(min(range(860, 970), key=lambda row: width[row]))
    return rows


def centred(mask_or_image, centre, width):
    """Paste an image onto a canvas of the given width with its legs' centre in the middle."""
    shape = (references.HEIGHT + 1, width) + mask_or_image.shape[2:]
    canvas = np.zeros(shape, mask_or_image.dtype)
    offset = width // 2 - round(centre)
    source = mask_or_image[:references.HEIGHT + 1]
    left, right = max(offset, 0), min(offset + source.shape[1], width)
    canvas[:source.shape[0], left:right] = source[:, left - offset:right - offset]
    return canvas


def iou(first, second, rows):
    """Intersection over union of two masks over a row slice."""
    return float((first[rows] & second[rows]).sum() / max((first[rows] | second[rows]).sum(), 1))


def main():
    """Render every view, score it against its drawing and write the sheet and the JSON report."""
    model, folder = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    os.makedirs(folder, exist_ok=True)
    with ThreadPoolExecutor(max_workers=5) as pool:
        renders = dict(zip(VIEW_YAWS, pool.map(lambda item: render_view(model, folder, *item), VIEW_YAWS.items())))
    report, panels, width = {}, [], 700
    for view in VIEW_YAWS:
        drawing = cv2.imread(os.path.join(references.TURNAROUND, f"flat_{view}.png"))
        drawing_mask, backdrop = references.silhouette(drawing)
        top, bottom = references.normaliser(drawing_mask)
        drawing_mask = references.normalise(drawing_mask.astype(np.uint8), top, bottom, cv2.INTER_NEAREST) > 0
        drawing = references.normalise(drawing, top, bottom, cv2.INTER_AREA)
        drawing_rows = references.leg_rows(drawing_mask, references.colour_masks(drawing, drawing_mask, backdrop))
        render_mask = cv2.imread(renders[view]["mask"], cv2.IMREAD_UNCHANGED)[:, :, 3] > 127
        colour = cv2.imread(renders[view]["colour"])
        top, bottom = references.normaliser(render_mask)
        render_mask = references.normalise(render_mask.astype(np.uint8), top, bottom, cv2.INTER_NEAREST) > 0
        colour = references.normalise(colour, top, bottom, cv2.INTER_AREA)
        rows = model_rows(colour, render_mask)
        drawing_centre, model_centre = references.leg_centre(drawing_mask), references.leg_centre(render_mask)
        drawing_canvas = centred(drawing_mask, drawing_centre, width)
        model_canvas = centred(render_mask, model_centre, width)
        scores = {"all": iou(drawing_canvas, model_canvas, slice(None)),
                  "head": iou(drawing_canvas, model_canvas, slice(0, HEAD_ROWS)),
                  "legs": iou(drawing_canvas, model_canvas, slice(LEG_ROW, None))}
        heights = {name: {"drawing": drawing_rows.get(name), "model": rows.get(name)}
                   for name in ("skirt hem", "stocking top", "ankle")}
        report[view] = {"yaw": VIEW_YAWS[view], "iou": scores, "rows (of 1000, skull top to soles)": heights}
        overlay = np.zeros((references.HEIGHT + 1, width, 3), np.uint8)
        overlay[drawing_canvas & ~model_canvas] = (0, 200, 0)
        overlay[model_canvas & ~drawing_canvas] = (200, 0, 200)
        overlay[drawing_canvas & model_canvas] = (235, 235, 235)
        for name, row in rows.items():
            if row is not None:
                cv2.line(overlay, (0, int(row)), (40, int(row)), (200, 0, 200), 2)
        for name, row in drawing_rows.items():
            if row is not None and name in heights:
                cv2.line(overlay, (width - 40, int(row)), (width, int(row)), (0, 200, 0), 2)
        panel = np.hstack([centred(drawing, drawing_centre, width), centred(colour, model_centre, width), overlay])
        cv2.putText(panel, f"{view}  IoU all {scores['all']:.3f} head {scores['head']:.3f} legs {scores['legs']:.3f}",
                    (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 255), 2)
        panels.append(panel)
        print(f"TURNAROUND {view:6s} iou all {scores['all']:.3f} head {scores['head']:.3f} legs {scores['legs']:.3f} "
              + " ".join(f"{name} {value['drawing']}/{value['model']}" for name, value in heights.items()))
    sheet = np.vstack(panels)
    sheet = cv2.resize(sheet, (sheet.shape[1] // 2, sheet.shape[0] // 2), interpolation=cv2.INTER_AREA)
    cv2.imwrite(os.path.join(folder, "turnaround.png"), sheet)
    with open(os.path.join(folder, "turnaround.json"), "w") as handle:
        json.dump(report, handle, indent=1)
    print("TURNAROUND sheet", os.path.join(folder, "turnaround.png"))


if __name__ == "__main__":
    main()
