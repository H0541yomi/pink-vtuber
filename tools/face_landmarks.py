"""Find face landmarks on the front face drawing and compare them with the model's (HANDOFF section 7, face metrics).

Positions are normalised the same way on both sides: y = 0 at the top of the head (hair, pulled back flat), y = 1 at
the chin; x = 0 on the face midline, + toward her left (image right), both in head heights. The model side comes from
v3/tools/face_landmarks_model.py (Blender). Feature ink in the drawing is found by colour: dark strokes (eye lines,
brows, nose, outline) have green below 130 on the light skin (green 231); the aqua iris uses the checker's rule.
Run: python3 v3/tools/face_landmarks.py DRAWING.png OUT.json [--model=MODEL.json [--model-out=REFINED.json]
     --head-mm=MM] [--picture=PNG]
"""
import json
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from check_references import silhouette  # noqa: E402


def eye_extent(ink, iris_x, iris_y, head, outward):
    """Outer end, inner end, top and bottom (x, y) of one eye's ink: the small ink components centred in the eye
    box; top and bottom are taken in the iris column. The top is the first ink run there at least 0.8 % of the head
    thick (the lash line), so a thin eyelid crease above it is skipped. The face outline next to wide-set eyes is one
    long component and is left out. outward is +1 toward image right."""
    count, labels, stats, centroids = cv2.connectedComponentsWithStats(ink.astype(np.uint8), 8)
    eye_labels = [label for label in range(1, count)
                  if abs(centroids[label][0] - iris_x) < 0.16 * head
                  and iris_y - 0.08 * head < centroids[label][1] < iris_y + 0.06 * head
                  and stats[label, cv2.CC_STAT_HEIGHT] < 0.22 * head and stats[label, cv2.CC_STAT_AREA] > 30]
    rows, columns = np.nonzero(np.isin(labels, eye_labels))
    outer = columns.max() if outward > 0 else columns.min()
    inner = columns.min() if outward > 0 else columns.max()
    column_rows = np.unique(rows[np.abs(columns - iris_x) <= 3])
    runs = np.split(column_rows, np.nonzero(np.diff(column_rows) > 1)[0] + 1)
    lash_top = next(run[0] for run in runs if len(run) >= 0.008 * head)
    return ((outer, rows[columns == outer].mean()), (inner, rows[columns == inner].mean()),
            (iris_x, lash_top), (iris_x, column_rows.max()))


def lower_lid(rgb, iris_x, iris_y, head):
    """Bottom (x, y) of one eye: the last row below the iris, in the iris column, that is not skin coloured. Works for
    a dark drawn lash line and for VRoid's light brown lower eyeline, which is too light to count as ink."""
    column = int(round(iris_x))
    strip = np.median(rgb[:, column - 2:column + 3], axis=1)
    skin = strip[int(iris_y + 0.15 * head)]
    bottom, skin_run = int(iris_y), 0
    for row in range(int(iris_y), int(iris_y + 0.15 * head)):
        if np.abs(strip[row] - skin).sum() > 30:
            bottom, skin_run = row, 0
        else:
            skin_run += 1
            if skin_run >= 0.01 * head:
                break
    return iris_x, bottom


def brow_position(mask, iris_x, iris_y, eye_top, head):
    """Centre (x, y) of one brow: the strongest mask component in a box above the eye that stops short of the eyelid
    crease (so neither the lash line nor the crease pulls the brow down). Components score by area, discounted by
    their distance from where a brow sits, so hair reaching into the box corner is not taken."""
    top, left = int(iris_y - 0.30 * head), int(iris_x - 0.15 * head)
    box = mask[top:int(eye_top - 0.035 * head), left:int(iris_x + 0.15 * head)].astype(np.uint8)
    count, labels, stats, centroids = cv2.connectedComponentsWithStats(box, 8)
    expected = np.array([iris_x - left, iris_y - 0.18 * head - top])
    best = max(range(1, count), key=lambda label: stats[label, cv2.CC_STAT_AREA]
               / (1 + np.linalg.norm(centroids[label] - expected) / (0.05 * head)) ** 2)
    rows, columns = np.nonzero(labels == best)
    return columns.mean() + left, rows.mean() + top


def eye_white_extent(rgb, iris_x, iris_y, head, outward):
    """Outer and inner ends (x, y) of one eye's visible white (the two biggest near-white, unsaturated patches in the
    eye box): the eye opening without the drawn lash flick. outward is +1 toward image right."""
    top, left = int(iris_y - 0.08 * head), int(iris_x - 0.16 * head)
    box = rgb[top:int(iris_y + 0.06 * head), left:int(iris_x + 0.16 * head)]
    white = ((box.min(axis=2) > 215) & (box.max(axis=2) - box.min(axis=2) < 12)).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(white, 8)
    # The two biggest white patches are the whites either side of the iris; highlights and the light specks
    # between lash strokes are smaller.
    keep = sorted(range(1, count), key=lambda label: -stats[label, cv2.CC_STAT_AREA])[:2]
    rows, columns = np.nonzero(np.isin(labels, keep))
    rows, columns = rows + top, columns + left
    outer = columns.max() if outward > 0 else columns.min()
    inner = columns.min() if outward > 0 else columns.max()
    return (outer, rows[columns == outer].mean()), (inner, rows[columns == inner].mean())


def mouth_line(rgb, row_low, row_high, midline, head):
    """Rows and columns of the reddish mouth line between two rows, within 0.12 head heights of the midline."""
    low, high = int(row_low), int(row_high)
    left = int(midline - 0.12 * head)
    region = rgb[low:high, left:int(midline + 0.12 * head)]
    found = ((region[:, :, 1] < 215) & (region[:, :, 0] - region[:, :, 1] > 30)).astype(np.uint8)
    count, labels, stats, centroids = cv2.connectedComponentsWithStats(found, 8)
    # The line is the biggest reddish patch plus pieces level with it (a faint middle can split a smile in two);
    # jaw and neck shading lower down are left out.
    biggest = max(range(1, count), key=lambda label: stats[label, cv2.CC_STAT_AREA])
    keep = [label for label in range(1, count)
            if abs(centroids[label][1] - centroids[biggest][1]) < 0.03 * head and stats[label, cv2.CC_STAT_AREA] > 3]
    rows, columns = np.nonzero(np.isin(labels, keep))
    return rows + low, columns + left


def drawing_landmarks(image):
    """Measure the front face drawing; return (landmarks, raw pixel positions for the picture)."""
    mask, _ = silhouette(image)
    rgb = image[:, :, ::-1].astype(int)
    red, green, blue = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    ink = green < 130
    iris = (green - red > 20) & (blue - red > 20)
    top = int(np.nonzero(mask.any(axis=1))[0].min())
    count, labels, stats, centroids = cv2.connectedComponentsWithStats(iris.astype(np.uint8), 8)
    biggest = sorted(range(1, count), key=lambda label: -stats[label, cv2.CC_STAT_AREA])[:2]
    irises = sorted((tuple(centroids[label]) for label in biggest), key=lambda point: point[0])
    midline = (irises[0][0] + irises[1][0]) / 2
    eye_row = (irises[0][1] + irises[1][1]) / 2
    rough_head = 1.5 * (eye_row - top)  # eyes sit about two thirds down; refined once the chin is known

    def ink_rows_columns(row_low, row_high, column_low, column_high):
        """Rows and columns of ink pixels inside a box (clipped to the image)."""
        box = ink[max(0, int(row_low)):int(row_high), max(0, int(column_low)):int(column_high)]
        rows, columns = np.nonzero(box)
        return rows + max(0, int(row_low)), columns + max(0, int(column_low))

    # The chin is the first outline ink on the midline well below the eyes (the reddish mouth line is skipped).
    centre = int(round(midline))
    chin = next(row for row in range(int(eye_row + 0.25 * rough_head), image.shape[0])
                if green[row, centre - 2:centre + 3].min() < 130
                and not (red[row, centre] - green[row, centre] > 60 and green[row, centre] > 100))
    head = chin - top
    nose_rows, nose_columns = ink_rows_columns(eye_row + 0.04 * head, chin - 0.2 * head,
                                               midline - 0.03 * head, midline + 0.03 * head)
    mouth_rows, mouth_columns = mouth_line(rgb, nose_rows.max() + 0.03 * head, chin - 0.03 * head, midline, head)
    sides = {}
    for name, (iris_x, iris_y) in zip(("right", "left"), irises):  # image left = her right
        outward = -1 if name == "right" else 1
        outer, inner, eye_top, _ = eye_extent(ink, iris_x, iris_y, head, outward)
        eye_bottom = lower_lid(rgb, iris_x, iris_y, head)
        white_outer, white_inner = eye_white_extent(rgb, iris_x, iris_y, head, outward)
        sides[name] = {"iris": (iris_x, iris_y), "outer": outer, "inner": inner, "eye top": eye_top,
                       "eye bottom": eye_bottom, "white outer": white_outer, "white inner": white_inner,
                       "brow": brow_position(ink, iris_x, iris_y, eye_top[1], head)}

    skip = int((mouth_columns.max() - mouth_columns.min()) / 2) + 6  # start outside the mouth line

    def face_width(fraction):
        """Distance between the outline crossings left and right of the midline at a height fraction."""
        row = int(round(top + fraction * head))
        left = next(column for column in range(centre + skip, image.shape[1]) if green[row, column] < 130)
        right = next(column for column in range(centre - skip, -1, -1) if green[row, column] < 130)
        return left - right

    def point(x, y):
        """Normalise a pixel position."""
        return [round((x - midline) / head, 4), round((y - top) / head, 4)]

    landmarks = {"chin": point(midline, chin), "nose": point(nose_columns.mean(), nose_rows.mean()),
                 "mouth": point(mouth_columns.mean(), mouth_rows.mean()),
                 "mouth width": round((mouth_columns.max() - mouth_columns.min()) / head, 4)}
    for name, side in sides.items():
        for part, (x, y) in side.items():
            landmarks[f"{part} {name}"] = point(x, y)
    landmarks["face width"] = {f"{fraction:.2f}": round(face_width(fraction) / head, 4)
                               for fraction in (0.80, 0.85, 0.90, 0.95)}
    pixels = {"top": top, "chin": chin, "midline": midline, "head": head}
    return landmarks, pixels


def refine_model(model):
    """Replace the model's eye corners, brows and mouth (whose meshes are larger than their drawn texture) with the
    same pixel rules used on the drawing, applied to the model's check render (face_landmarks_model.py
    --picture). Positions in the render convert back through the stored camera."""
    camera = model["camera"]
    rgb = cv2.imread(model["picture"])[:, :, ::-1].astype(int)
    scale = 1000 / camera["size"]  # pixels per metre
    head = camera["head"] * scale
    pixels = model["pixels"]

    def point(x, y):
        """Normalise a pixel position of the render."""
        x_metres = (x - 500) / scale
        z_metres = camera["centre_z"] - (y - 500) / scale
        return [round(x_metres / camera["head"], 4), round((camera["top"] - z_metres) / camera["head"], 4)]

    ink = rgb[:, :, 1] < 130
    for name, outward in (("right", -1), ("left", 1)):
        found = eye_extent(ink, *pixels[f"iris {name}"], head, outward)[:3] + (lower_lid(rgb, *pixels[f"iris {name}"], head),)
        found += eye_white_extent(rgb, *pixels[f"iris {name}"], head, outward)
        # The model's brow decal is pink (palette eyebrow colour), lighter than ink.
        pinkish = (rgb[:, :, 0] > 150) & (rgb[:, :, 0] - rgb[:, :, 1] > 40)
        found += (brow_position(ink | pinkish, *pixels[f"iris {name}"], found[2][1], head),)
        for part, position in zip(("outer", "inner", "eye top", "eye bottom", "white outer", "white inner", "brow"),
                                  found):
            model[f"{part} {name}"] = point(*position)
    rows, columns = mouth_line(rgb, pixels["nose"][1] + 0.03 * head, pixels["chin"][1] - 0.03 * head, 500, head)
    model["mouth"] = point(columns.mean(), rows.mean())
    model["mouth width"] = round((columns.max() - columns.min()) / head, 4)
    return model


def picture(image, landmarks, pixels, path):
    """Mark the landmarks on the drawing so the detection can be checked by eye."""
    canvas = image.copy()
    for name, value in landmarks.items():
        if isinstance(value, list) and len(value) == 2:
            x = int(round(pixels["midline"] + value[0] * pixels["head"]))
            y = int(round(pixels["top"] + value[1] * pixels["head"]))
            cv2.circle(canvas, (x, y), 6, (0, 0, 255), 2)
            cv2.putText(canvas, name, (x + 8, y - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 200), 1)
    for fraction, width in landmarks["face width"].items():
        y = int(round(pixels["top"] + float(fraction) * pixels["head"]))
        half = width * pixels["head"] / 2
        cv2.line(canvas, (int(pixels["midline"] - half), y), (int(pixels["midline"] + half), y), (255, 0, 0), 1)
    cv2.imwrite(path, canvas)


def compare(drawing, model, head_mm):
    """Print the model-minus-drawing difference of every landmark, in millimetres of the model's head."""
    for name, value in drawing.items():
        if name not in model:
            continue
        if isinstance(value, dict):
            for key, width in value.items():
                difference = (model[name][key] - width) * head_mm
                print(f"FACE {name} {key:5s} model {model[name][key]:.4f} drawing {width:.4f} diff {difference:+6.1f} mm")
        elif isinstance(value, list):
            dx, dy = ((model[name][axis] - value[axis]) * head_mm for axis in (0, 1))
            print(f"FACE {name:12s} dx {dx:+6.1f} mm  dy {dy:+6.1f} mm (+ = her left / lower)")
        else:
            print(f"FACE {name:12s} model {model[name]:.4f} drawing {value:.4f} diff {(model[name] - value) * head_mm:+6.1f} mm")


def main():
    """Measure a drawing, save JSON, optionally draw the picture and compare with a model's landmarks."""
    image = cv2.imread(sys.argv[1])
    landmarks, pixels = drawing_landmarks(image)
    with open(sys.argv[2], "w") as handle:
        json.dump(landmarks, handle, indent=1)
    options = dict(argument[2:].split("=", 1) for argument in sys.argv[3:] if argument.startswith("--"))
    if "picture" in options:
        picture(image, landmarks, pixels, options["picture"])
    if "model" in options:
        with open(options["model"]) as handle:
            model = refine_model(json.load(handle))
        if "model-out" in options:
            with open(options["model-out"], "w") as handle:
                json.dump(model, handle, indent=1)
        compare(landmarks, model, float(options.get("head-mm", model.get("head mm", 250))))


if __name__ == "__main__":
    main()
