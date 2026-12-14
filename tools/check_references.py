"""Reference consistency check for the v3 flat-colour turnaround (HANDOFF step 2.2).

It exists so the reference views are checked by numbers before anyone models from them: a view fails when
its body or head is drawn at the wrong angle, when its landmark heights disagree with the other views, when its
colours leave the palette, or when a design element is missing. Results go to v3/refs/consistency.md, with
overlay images in v3/refs/consistency/.

Method:
- Silhouettes are cut from the flat backdrop and normalised: rows from the skull top (the first row wider
  than 6% of the figure, which skips ahoge curls) to the soles map to a fixed height, so views drawn at
  slightly different sizes compare directly.
- Body yaw: the drawing's silhouette below the neck is compared with silhouettes of a proxy model (v2,
  A-pose) rendered every 5 degrees (v3/refs/proxy/sil_<yaw>.png, from v3/tools/render.py --yaw); the best IoU
  wins, refined with a parabola through its neighbours.
- Head yaw: from the irises. The front view gives the half eye spacing a, the side view the eye's distance f in
  front of the neck axis (the choker's centre). In a turned view the two eye offsets from the neck axis are
  x = +-a*cos(yaw) + f*sin(yaw), so yaw = atan2(sum / 2f, difference / 2a). Behind 110 degrees no eye can be
  seen, so a visible iris in the back three-quarter view is itself a failure.
- Heights (fractions of the skull-to-sole height): eyes, choker, jacket hem, skirt hem, stocking top and ankle,
  each compared with the median of the views that show it. Every view also gets a landmark image
  (consistency/<view>_landmarks.png) so the measurements can be checked by eye.
Yaw convention as v2/calib.py: 0 = camera in front, -90 = camera on her left.
Run: python3 v3/check_references.py [--candidates=DIR]
"""
import math
import os
import sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TURNAROUND = os.path.join(HERE, "refs", "turnaround")
PROXY = os.path.join(HERE, "refs", "proxy")
OUTPUT = os.path.join(HERE, "refs", "consistency")
REPORT = os.path.join(HERE, "refs", "consistency.md")
VIEWS = {"front": 0.0, "q45": -45.0, "side": -90.0, "bq135": -135.0, "back": 180.0}
# --candidates=DIR: images with the same file name in DIR replace the current ones (to score regenerated views
# before they replace anything); the report then goes to consistency_candidates.md
CANDIDATES = next((argument.split("=", 1)[1] for argument in sys.argv[1:] if argument.startswith("--candidates=")), None)
if CANDIDATES:
    REPORT = os.path.join(HERE, "refs", "consistency_candidates.md")
    OUTPUT = os.path.join(HERE, "refs", "consistency_candidates")


def source(folder, name):
    """Path of a reference image: the candidate folder's copy when it has one, else the folder's own."""
    if CANDIDATES and os.path.exists(os.path.join(CANDIDATES, name)):
        return os.path.join(CANDIDATES, name)
    return os.path.join(folder, name)
HEIGHT = 1000  # normalised skull-to-sole height in pixels
YAW_TOLERANCE = 5.0
HEIGHT_TOLERANCE = 0.02
NECK_ROW = 0.17  # rows below this fraction count for the body-yaw silhouette


def silhouette(image):
    """Figure mask of a drawing on a plain backdrop. The backdrop is flood-filled from eight border seeds with a
    floating tolerance of 3 per channel per step, so slow backdrop gradients are followed but the figure's
    outline stops the fill. Components smaller than 2% of the biggest are dropped and enclosed holes filled.
    Returns (mask, median border colour)."""
    pixels = image.astype(np.int32)
    border = np.concatenate([pixels[0], pixels[-1], pixels[:, 0], pixels[:, -1]])
    backdrop = np.median(border, axis=0)
    height, width = image.shape[:2]
    flood = np.zeros((height + 2, width + 2), np.uint8)
    seeds = [(0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1),
             (width // 2, 0), (width // 2, height - 1), (0, height // 2), (width - 1, height // 2)]
    work = image.copy()
    for seed in seeds:
        if flood[seed[1] + 1, seed[0] + 1] == 0:
            cv2.floodFill(work, flood, seed, (0, 0, 0), (3, 3, 3), (3, 3, 3),
                          4 | cv2.FLOODFILL_MASK_ONLY | (255 << 8))
    foreground = (flood[1:-1, 1:-1] == 0).astype(np.uint8)
    foreground = cv2.morphologyEx(foreground, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(foreground, 8)
    areas = stats[1:, cv2.CC_STAT_AREA]
    kept_labels = [index + 1 for index, area in enumerate(areas) if area > 0.02 * areas.max()]
    filled = np.isin(labels, kept_labels).astype(np.uint8) * 255
    holes = np.zeros((height + 2, width + 2), np.uint8)
    cv2.floodFill(filled, holes, (0, 0), 128)
    return filled != 128, backdrop


def normaliser(mask):
    """Return (top row, bottom row) of a figure: the skull top and the soles. The skull top is the first row
    at least 6% of the figure height wide, so ahoge curls (filled into blobs by the hole filling) and loose
    strands above the hair mass do not count."""
    rows = np.nonzero(mask.any(axis=1))[0]
    bottom = rows.max()
    widths = mask.sum(axis=1)
    wide = np.nonzero(widths >= 0.06 * (bottom - rows.min()))[0]
    return int(wide.min()), int(bottom)


def normalise(image, top, bottom, interpolation):
    """Scale an image so rows top..bottom span HEIGHT pixels, and crop it to those rows."""
    factor = HEIGHT / float(bottom - top)
    resized = cv2.resize(image, (round(image.shape[1] * factor), round(image.shape[0] * factor)),
                         interpolation=interpolation)
    start = round(top * factor)
    return resized[start:start + HEIGHT + 1]


def leg_centre(mask):
    """Horizontal centre of the legs (rows 60-100%), a stable column to align silhouettes on."""
    columns = np.nonzero(mask[int(0.6 * HEIGHT):])[1]
    return float(columns.mean())


def aligned_iou(drawing, model, first_row):
    """Best IoU over horizontal shifts of the model mask against the drawing, rows first_row and below,
    after aligning the legs' centres."""
    width = max(drawing.shape[1], model.shape[1]) + 200
    canvas_drawing = np.zeros((HEIGHT + 1, width), bool)
    canvas_model = np.zeros((HEIGHT + 1, width), bool)
    offset_drawing = width // 2 - round(leg_centre(drawing))
    offset_model = width // 2 - round(leg_centre(model))
    canvas_drawing[:drawing.shape[0], offset_drawing:offset_drawing + drawing.shape[1]] = drawing[:HEIGHT + 1]
    canvas_model[:model.shape[0], offset_model:offset_model + model.shape[1]] = model[:HEIGHT + 1]
    best = (-1.0, 0)
    for shift in range(-40, 41, 2):
        moved = np.roll(canvas_model, shift, axis=1)
        iou = (moved[first_row:] & canvas_drawing[first_row:]).sum() / max(
            (moved[first_row:] | canvas_drawing[first_row:]).sum(), 1)
        best = max(best, (float(iou), shift))
    return best


def load_proxies():
    """Normalised proxy silhouettes keyed by yaw in degrees."""
    proxies = {}
    for name in os.listdir(PROXY):
        if name.startswith("sil_") and name.endswith(".png"):
            alpha = cv2.imread(os.path.join(PROXY, name), cv2.IMREAD_UNCHANGED)[..., 3] > 127
            top, bottom = normaliser(alpha)
            proxies[float(name[4:-4])] = normalise(alpha.astype(np.uint8), top, bottom, cv2.INTER_NEAREST) > 0
    return proxies


def wrap(angle):
    """Angle in degrees wrapped to [-180, 180), so differences between yaws compare correctly."""
    return (angle + 180.0) % 360.0 - 180.0


def body_yaw(mask, proxies, label, first_row, search=60.0):
    """(best yaw, IoU, scores) of the drawing's silhouette against the proxy silhouettes within +-search
    degrees of the labelled yaw; the peak is refined with a parabola through its neighbours."""
    scores = {}
    for yaw, model in proxies.items():
        difference = wrap(yaw - label)
        if abs(difference) <= search:
            scores[yaw] = aligned_iou(mask, model, first_row)[0]
    best = max(scores, key=scores.get)
    left, right = scores.get(wrap(best - 5.0)), scores.get(wrap(best + 5.0))
    refined = best
    if left is not None and right is not None:
        curvature = left - 2 * scores[best] + right
        if curvature < 0:
            refined = best + 2.5 * (left - right) / curvature
    return wrap(refined), scores[best], scores


def colour_masks(image, mask, backdrop):
    """Region masks inside the figure from the flat colours: pink hair, skin, dark garments (skirt, stockings,
    loafers, choker), white jacket, aqua iris and the cream claw clip."""
    blue, green, red = (image[..., channel].astype(np.int32) for channel in range(3))
    brightest = np.maximum(np.maximum(red, green), blue)
    darkest = np.minimum(np.minimum(red, green), blue)
    return {
        "hair": mask & (red - green > 50) & (blue > green) & (red > 140),
        "skin": mask & (red > 235) & (red - green >= 12) & (red - green <= 45) & (green > 195) & (blue >= green - 25),
        "dark": mask & (brightest < 110),
        "white": mask & (darkest > 222) & (brightest - darkest < 16) & (red > backdrop[2] + 5),
        "iris": mask & (green - red > 20) & (blue - red > 20),
        # clip cream: red-green 6-20 and green-blue 2-14 (skin has red-green 24-30; the backdrop and the puffer
        # are bluer than green)
        "clip": mask & (red > 230) & (red - green >= 6) & (red - green <= 20) & (green - blue >= 2)
                & (green - blue <= 14),
    }


def components(region, minimum_area):
    """Connected components of a boolean region: list of (area, centroid x, centroid y), largest first."""
    count, _, stats, centroids = cv2.connectedComponentsWithStats(region.astype(np.uint8), 8)
    found = [(int(stats[index, cv2.CC_STAT_AREA]), float(centroids[index][0]), float(centroids[index][1]))
             for index in range(1, count) if stats[index, cv2.CC_STAT_AREA] >= minimum_area]
    return sorted(found, reverse=True)


def eyes(regions):
    """Iris centroids (x, y) in the head region, at most two, sorted left to right in the image."""
    head = regions["iris"].copy()
    head[int(0.2 * HEIGHT):] = False
    found = components(head, 25)[:2]
    return sorted((x, y) for _, x, y in found)


def choker(regions, eye_row):
    """(row, centre column) of the choker: the dark band in the neck region below the eyes, or None."""
    dark = regions["dark"]
    first, last = int(eye_row + 0.03 * HEIGHT), int(eye_row + 0.12 * HEIGHT)
    best = None
    for row in range(first, min(last, dark.shape[0])):
        columns = np.nonzero(dark[row])[0]
        if len(columns) == 0:
            continue
        runs = np.split(columns, np.nonzero(np.diff(columns) > 2)[0] + 1)
        run = max(runs, key=len)
        if len(run) >= 0.02 * HEIGHT and (best is None or len(run) > best[2]):
            best = (row, float(run.mean()), len(run))
    if best is None:
        return None
    rows = [row for row in range(first, min(last, dark.shape[0]))
            if abs(np.nonzero(dark[row])[0].mean() - best[1]) < 0.05 * HEIGHT if dark[row].any()]
    band = [row for row in rows if dark[row, int(best[1]) - 3:int(best[1]) + 4].any()]
    return (float(np.mean(band)) if band else float(best[0])), best[1]


def leg_rows(mask, regions):
    """Hem and leg heights from row profiles: jacket hem (lowest row with 20+ white-jacket pixels above the skirt
    hem), skirt hem and stocking top (the ends of the thigh-skin band, measured in a window around the legs' centre so
    hands and sleeves do not count), and ankle (narrowest leg row between 86% and 97%). Knees are not measured:
    the stockinged legs taper smoothly, so the silhouette has no knee mark."""
    rows = {}
    centre = round(leg_centre(mask))
    half_window = int(0.07 * HEIGHT)
    window = slice(max(centre - half_window, 0), centre + half_window)
    figure = mask[:, window].sum(axis=1).astype(float)
    skin_fraction = regions["skin"][:, window].sum(axis=1) / np.maximum(figure, 1)
    smooth = np.convolve(skin_fraction, np.ones(5) / 5, mode="same")
    band = [row for row in range(int(0.38 * HEIGHT), int(0.70 * HEIGHT)) if smooth[row] > 0.5]
    if band:
        runs = np.split(np.array(band), np.nonzero(np.diff(band) > 2)[0] + 1)
        run = max(runs, key=len)
        rows["skirt hem"], rows["stocking top"] = float(run[0]), float(run[-1])
    else:
        rows["skirt hem"] = rows["stocking top"] = None
    # the jacket hem is the lowest white-jacket row above the skirt hem (thigh highlights below it are white too)
    limit = int(rows["skirt hem"]) - 2 if rows["skirt hem"] is not None else int(0.62 * HEIGHT)
    candidates = np.nonzero(regions["white"].sum(axis=1)[:limit] >= 20)[0]
    rows["jacket hem"] = float(candidates.max()) if len(candidates) else None
    width = mask.sum(axis=1).astype(float)
    smooth_width = np.convolve(width, np.ones(9) / 9, mode="same")
    ankle_range = range(int(0.86 * HEIGHT), int(0.97 * HEIGHT))
    rows["ankle"] = float(min(ankle_range, key=lambda row: smooth_width[row]))
    return rows


def palette_colours(path):
    """Base colours from palette.png, read from its swatch table. Layout measured on the delivered sheet: grid
    lines found in the material-name column (x = 24% of the width), BASE swatches centred at 35% of the width,
    the pink header bar first. Returns RGB tuples, top to bottom."""
    image = cv2.imread(path)
    if image is None:
        return []
    height, width = image.shape[:2]
    column = image[:, int(0.244 * width)].astype(int).sum(axis=1)
    dark_rows = [row for row in range(height) if column[row] < 450]
    if not dark_rows:
        return []
    groups = np.split(np.array(dark_rows), np.nonzero(np.diff(dark_rows) > 1)[0] + 1)
    # the pink header bar reads as one dark group: its bottom edge is the first boundary; the last grid line is
    # the table's bottom border
    lines = [int(groups[0].max())] + [int(group.mean()) for group in groups[1:]]
    colours = []
    for upper, lower in zip(lines[:-1], lines[1:]):
        middle = (upper + lower) // 2
        patch = image[middle - 3:middle + 4, int(0.33 * width):int(0.37 * width)].reshape(-1, 3)
        blue, green, red = np.median(patch, axis=0)
        colours.append((int(red), int(green), int(blue)))
    return colours


def dominant(image, region):
    """Most common colour (RGB, quantised to steps of 8) inside a region, or None for an empty region."""
    pixels = image[region]
    if len(pixels) < 50:
        return None
    quantised = (pixels // 8).astype(np.int32)
    keys = quantised[:, 0] * 1024 + quantised[:, 1] * 32 + quantised[:, 2]
    values, counts = np.unique(keys, return_counts=True)
    key = values[np.argmax(counts)]
    blue, green, red = (key // 1024) * 8 + 4, ((key // 32) % 32) * 8 + 4, (key % 32) * 8 + 4
    return int(red), int(green), int(blue)


def overlay(drawing, model, path):
    """Save the drawing's silhouette (green) over the best proxy silhouette (magenta); white = both."""
    width = max(drawing.shape[1], model.shape[1]) + 200
    picture = np.zeros((HEIGHT + 1, width, 3), np.uint8)
    for mask, colour in ((model, (255, 0, 255)), (drawing, (0, 255, 0))):
        canvas = np.zeros((HEIGHT + 1, width), bool)
        offset = width // 2 - round(leg_centre(mask))
        canvas[:mask.shape[0], offset:offset + mask.shape[1]] = mask[:HEIGHT + 1]
        picture[canvas] = np.maximum(picture[canvas], colour)
    cv2.imwrite(path, picture)


def landmark_picture(image, data, path):
    """Save the normalised drawing with a line and label at every measured height, the iris centroids and
    the neck axis, so a person can check each measurement by eye."""
    picture = image.copy()
    colours = {"eyes": (200, 120, 0), "choker": (0, 0, 0), "jacket hem": (255, 0, 160), "skirt hem": (0, 0, 255),
               "stocking top": (0, 160, 0), "ankle": (0, 140, 255)}
    for landmark, row in data["heights"].items():
        if row is not None:
            cv2.line(picture, (0, int(row)), (picture.shape[1] - 1, int(row)), colours[landmark], 1)
            cv2.putText(picture, landmark, (5, int(row) - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.45, colours[landmark], 1)
    for x, y in data["eyes"]:
        cv2.circle(picture, (int(x), int(y)), 6, (0, 0, 255), 2)
    if data["neck"]:
        cv2.line(picture, (int(data["neck"][1]), 0), (int(data["neck"][1]), int(0.3 * HEIGHT)), (255, 0, 0), 1)
    cv2.imwrite(path, picture)


FACE = os.path.join(HERE, "refs", "face")
FACE_VIEWS = {"face_front": 0.0, "face_q45": -45.0, "face_side": -90.0}


def face_sheet():
    """Checks the face sheet's front, 45-degree and side heads: after scaling each head to the same
    skull-to-choker span, the eye lines must agree; the 45-degree head's yaw comes from its irises (same eye
    geometry as the turnaround); the profile must show one iris. Returns (markdown lines, {view: failures})."""
    measured = {}
    for view in FACE_VIEWS:
        image = cv2.imread(source(FACE, f"{view}.png"))
        mask, backdrop = silhouette(image)
        regions = colour_masks(image, mask, backdrop)
        top = int(np.nonzero(mask.any(axis=1))[0].min())
        found = sorted((x, y) for _, x, y in components(regions["iris"], 60)[:2])
        eye_row = float(np.mean([y for _, y in found])) if found else None
        dark = regions["dark"]
        choker_rows = [row for row in range(int(eye_row or 0) + 50, image.shape[0])
                       if dark[row].sum() > 0.05 * image.shape[1]]
        choker_row = None
        if choker_rows:  # the choker is the longest run of consecutive wide dark rows (stray outline rows are short)
            runs = np.split(np.array(choker_rows), np.nonzero(np.diff(choker_rows) > 1)[0] + 1)
            choker_row = float(max(runs, key=len).mean())
        choker_centre = (float(np.nonzero(dark[int(choker_row)])[0].mean()) if choker_row is not None else None)
        measured[view] = dict(top=top, eyes=found, eye_row=eye_row, choker_row=choker_row,
                              choker_centre=choker_centre)
    front, side, q45 = measured["face_front"], measured["face_side"], measured["face_q45"]
    half_spacing = (front["eyes"][1][0] - front["eyes"][0][0]) / 2.0 if len(front["eyes"]) == 2 else None
    forward = abs(side["eyes"][0][0] - side["choker_centre"]) if side["eyes"] and side["choker_centre"] else None
    head_yaw = None
    if len(q45["eyes"]) == 2 and half_spacing and forward and q45["choker_centre"] is not None:
        total = q45["eyes"][0][0] + q45["eyes"][1][0] - 2.0 * q45["choker_centre"]
        head_yaw = math.degrees(math.atan2(total / (2.0 * forward),
                                           (q45["eyes"][1][0] - q45["eyes"][0][0]) / (2.0 * half_spacing)))
    # proportions, not framing: each head is scaled so its skull-top-to-choker span equals the median span,
    # then its eye row (measured from the skull top) is compared with the other views'
    heights = {view: data["choker_row"] - data["top"] for view, data in measured.items() if data["choker_row"]}
    reference = float(np.median(list(heights.values())))
    for view, data in measured.items():
        factor = reference / heights[view] if view in heights else 1.0
        data["eye_scaled"] = (data["eye_row"] - data["top"]) * factor if data["eye_row"] is not None else None
        data["scale"] = factor
    eye_median = float(np.median([data["eye_scaled"] for data in measured.values() if data["eye_scaled"]]))
    verdicts = {}
    lines = ["", "## Face sheet (`v3/refs/face/`)", "",
             "Each head is scaled so its skull-top-to-choker span equals the median span "
             f"({reference:.0f} px); the eye line is then compared, tolerance 2% of the span ({0.02 * reference:.1f} px).",
             "", "| View | Skull top | Eye row | Choker row | Scale factor | Eye line (scaled) | Yaw | Failures |",
             "|---|---|---|---|---|---|---|---|"]
    for view, data in measured.items():
        failures = []
        tolerance = 0.02 * reference
        if data["eye_scaled"] is None or abs(data["eye_scaled"] - eye_median) > tolerance:
            failures.append(f"eye line {data['eye_scaled']:.0f} px below the skull top vs median {eye_median:.0f}")
        yaw_text = "-"
        if view == "face_q45":
            yaw_text = f"{head_yaw:+.1f}" if head_yaw is not None else "not measured"
            if head_yaw is None or abs(head_yaw - FACE_VIEWS[view]) > YAW_TOLERANCE:
                failures.append(f"yaw {yaw_text} vs label -45")
        if view == "face_side" and len(data["eyes"]) != 1:
            failures.append(f"{len(data['eyes'])} irises visible in profile")
        verdicts[view] = failures
        lines.append(f"| {view} | {data['top']} | {data['eye_row'] if data['eye_row'] is None else round(data['eye_row'])}"
                     f" | {data['choker_row'] if data['choker_row'] is None else round(data['choker_row'])} | "
                     f"{data['scale']:.3f} | {data['eye_scaled'] or 0:.0f} | {yaw_text} | "
                     f"{'; '.join(failures) if failures else 'PASS'} |")
    return lines, verdicts


def main():
    """Measures every view, compares them, and writes consistency.md and the overlays."""
    os.makedirs(OUTPUT, exist_ok=True)
    proxies = load_proxies()
    measured = {}
    for view, label in VIEWS.items():
        image = cv2.imread(source(TURNAROUND, f"flat_{view}.png"))
        mask, backdrop = silhouette(image)
        top, bottom = normaliser(mask)
        mask_n = normalise(mask.astype(np.uint8), top, bottom, cv2.INTER_NEAREST) > 0
        image_n = normalise(image, top, bottom, cv2.INTER_AREA)
        regions = colour_masks(image_n, mask_n, backdrop)
        yaw, iou, scores = body_yaw(mask_n, proxies, label, int(NECK_ROW * HEIGHT))
        best_proxy = proxies[min(proxies, key=lambda key: abs(wrap(key - yaw)))]
        overlay(mask_n, best_proxy, os.path.join(OUTPUT, f"{view}_overlay.png"))
        eye_points = eyes(regions)
        eye_row = float(np.mean([y for _, y in eye_points])) if eye_points else None
        neck = choker(regions, eye_row if eye_row is not None else 0.1 * HEIGHT)
        heights = {"eyes": eye_row, "choker": neck[0] if neck else None}
        heights.update(leg_rows(mask_n, regions))
        head_region = np.zeros_like(mask_n)
        head_region[:int(0.2 * HEIGHT)] = True
        landmark_picture(image_n, dict(heights=heights, eyes=eye_points, neck=neck),
                         os.path.join(OUTPUT, f"{view}_landmarks.png"))
        measured[view] = dict(label=label, yaw=yaw, iou=iou, eyes=eye_points, neck=neck, heights=heights,
                              colours={name: dominant(image_n, regions[name]) for name in ("hair", "skin", "dark", "white")},
                              clip_pixels=int((regions["clip"] & head_region).sum()),
                              scale=(bottom - top), soles=int(bottom), top=int(top))
    # head yaw from the irises (front gives a, side gives f)
    front, side = measured["front"], measured["side"]
    half_spacing = ((front["eyes"][1][0] - front["eyes"][0][0]) / 2.0) if len(front["eyes"]) == 2 else None
    forward = None
    if side["eyes"] and side["neck"]:
        forward = abs(side["eyes"][0][0] - side["neck"][1])
    for view, data in measured.items():
        data["head_yaw"], data["head_note"] = None, ""
        if view == "front" and len(data["eyes"]) == 2 and data["neck"]:
            offset = (data["eyes"][0][0] + data["eyes"][1][0]) / 2.0 - data["neck"][1]
            if forward:
                data["head_yaw"] = math.degrees(math.asin(max(-1.0, min(1.0, offset / forward))))
        elif view == "q45" and len(data["eyes"]) == 2 and data["neck"] and half_spacing and forward:
            total = data["eyes"][0][0] + data["eyes"][1][0] - 2.0 * data["neck"][1]
            difference = data["eyes"][1][0] - data["eyes"][0][0]
            data["head_yaw"] = math.degrees(math.atan2(total / (2.0 * forward), difference / (2.0 * half_spacing)))
        elif view == "side":
            data["head_yaw"] = -90.0 if len(data["eyes"]) == 1 else None
            data["head_note"] = "one iris visible (expected)" if len(data["eyes"]) == 1 else f"{len(data['eyes'])} irises visible"
        elif view in ("bq135", "back"):
            data["head_note"] = ("no iris visible (expected)" if not data["eyes"]
                                 else f"{len(data['eyes'])} iris(es) visible: head turned less than about 110 degrees")
    # compare heights with the median of the views that show each landmark
    landmarks = ["eyes", "choker", "jacket hem", "skirt hem", "stocking top", "ankle"]
    medians = {}
    for landmark in landmarks:
        values = [data["heights"][landmark] for data in measured.values() if data["heights"].get(landmark) is not None]
        medians[landmark] = float(np.median(values)) if values else None
    palette = palette_colours(os.path.join(TURNAROUND, "palette.png"))
    palette_names = ["skin", "hair", "iris", "eye white", "eyelash", "eyebrow", "lips", "inner mouth", "teeth",
                     "tongue", "blush", "puffer jacket", "puffer lining", "zipper", "cardigan", "cardigan buttons",
                     "camisole", "skirt", "thigh-highs", "thigh-high band", "choker", "loafers", "loafer sole",
                     "claw clip"]
    palette_map = dict(zip(palette_names, palette)) if len(palette) == len(palette_names) else {}
    region_palette = {"hair": "hair", "skin": "skin", "dark": "thigh-highs", "white": "puffer jacket"}
    lines = ["# Reference consistency (v3/check_references.py)", "",
             "Views: `v3/refs/turnaround/flat_*.png`. Heights are fractions of the skull-to-sole height. "
             f"Tolerances: yaw {YAW_TOLERANCE:.0f} degrees, heights {HEIGHT_TOLERANCE * 100:.0f}% of the height. "
             "Overlays (drawing green, best proxy magenta): `v3/refs/consistency/`.", "",
             "| View | Label yaw | Body yaw (IoU) | Head yaw | Failures |", "|---|---|---|---|---|"]
    verdicts = {}
    for view, data in measured.items():
        failures = []
        if abs(wrap(data["yaw"] - data["label"])) > YAW_TOLERANCE:
            failures.append(f"body yaw {data['yaw']:+.1f} vs label {data['label']:+.0f}")
        if data["head_yaw"] is not None:
            if abs(wrap(data["head_yaw"] - data["label"])) > YAW_TOLERANCE:
                failures.append(f"head yaw {data['head_yaw']:+.1f} vs label {data['label']:+.0f}")
            if abs(wrap(data["head_yaw"] - data["yaw"])) > YAW_TOLERANCE:
                failures.append(f"head and body differ by {abs(wrap(data['head_yaw'] - data['yaw'])):.1f}")
        if "head turned less" in data["head_note"] or (view == "side" and "irises visible" in data["head_note"]):
            failures.append(data["head_note"])
        for landmark in landmarks:
            value, median = data["heights"].get(landmark), medians[landmark]
            if value is not None and median is not None and abs(value - median) > HEIGHT_TOLERANCE * HEIGHT:
                failures.append(f"{landmark} at {value / HEIGHT:.3f} vs median {median / HEIGHT:.3f}")
        if view in ("front", "q45", "side") and not data["neck"]:
            failures.append("choker not found")
        if view in ("side", "bq135", "back") and data["clip_pixels"] < 100:
            failures.append(f"claw clip not found ({data['clip_pixels']} px)")
        for region, name in region_palette.items():
            if palette_map and data["colours"][region] is not None:
                distance = np.abs(np.array(data["colours"][region]) - np.array(palette_map[name])).mean()
                if distance > 14:
                    failures.append(f"{region} colour {data['colours'][region]} vs palette {name} {palette_map[name]}")
        verdicts[view] = failures
        head = f"{data['head_yaw']:+.1f}" if data["head_yaw"] is not None else data["head_note"]
        lines.append(f"| {view} | {data['label']:+.0f} | {data['yaw']:+.1f} ({data['iou']:.3f}) | {head} | "
                     f"{'; '.join(failures) if failures else 'PASS'} |")
    lines += ["", "## Heights", "", "| Landmark | " + " | ".join(VIEWS) + " | median |",
              "|---|" + "---|" * (len(VIEWS) + 1)]
    for landmark in landmarks:
        cells = [f"{measured[view]['heights'][landmark] / HEIGHT:.3f}" if measured[view]["heights"].get(landmark)
                 is not None else "-" for view in VIEWS]
        median = f"{medians[landmark] / HEIGHT:.3f}" if medians[landmark] is not None else "-"
        lines.append(f"| {landmark} | " + " | ".join(cells) + f" | {median} |")
    lines += ["", "## Colours (most common colour per region, RGB)", "",
              "| Region | " + " | ".join(VIEWS) + " | palette |", "|---|" + "---|" * (len(VIEWS) + 1)]
    for region, name in region_palette.items():
        cells = [str(measured[view]["colours"][region]) for view in VIEWS]
        lines.append(f"| {region} | " + " | ".join(cells) + f" | {palette_map.get(name, '-')} ({name}) |")
    lines += ["", "## Framing", "", "| View | Figure height (px) | Soles row | Top row | Clip pixels |",
              "|---|---|---|---|---|"]
    for view, data in measured.items():
        lines.append(f"| {view} | {data['scale']} | {data['soles']} | {data['top']} | {data['clip_pixels']} |")
    lines += ["", f"Eye geometry: half spacing a = {half_spacing}, forward offset f = {forward} (normalised px).",
              f"Palette swatches read: {len(palette)} (expected {len(palette_names)})."]
    face_lines, face_verdicts = face_sheet()
    lines += face_lines
    verdicts.update(face_verdicts)
    with open(REPORT, "w") as handle:
        handle.write("\n".join(lines) + "\n")
    for view, failures in verdicts.items():
        print(f"{view:6s} {'PASS' if not failures else 'FAIL: ' + '; '.join(failures)}")
    print("REPORT", REPORT)


if __name__ == "__main__":
    main()
