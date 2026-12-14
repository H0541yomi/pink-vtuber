"""Grid-overlay comparison of the model head with the reference drawings, plus a silhouette width table.

Needs the renders and landmarks from tools/face_grid_render.py. Each sheet is reference | model | 50% blend, all three
scaled so the eye-line-to-chin-tip distance D is the same (300 px), with the eye line on one row and the chin tip (the
midline for front and back) on one column. The grid has a line every 0.1 D in both directions from that row and column.
Orange lines are the reference landmarks, blue ticks the model's. Reference landmarks are hand-picked in
v3/refs/face/grid_landmarks.json, except the skull top (top of the outline) and the eye line (teal iris pixels), which are
measured; check images show them. widths.json holds silhouette widths every 0.1 D and the forehead numbers.
Run: python3 v3/tools/face_grid.py [WORK_DIR] [OUT_DIR]   (defaults: v3/review/face_grid/work, v3/review/face_grid)
"""
import json
import math
import sys
from pathlib import Path

import numpy
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
PANEL_WIDTH, PANEL_HEIGHT, DISTANCE, EYE_ROW = 1000, 1000, 300, 560
YAW = {"front": 0, "q45": 45, "side": 90, "back": 180}
SHEETS = [("H1", "front"), ("H1", "q45"), ("H1", "side"), ("H1", "back"),
          ("bald_front", "front"), ("bald_q45", "q45"), ("bald_side", "side")]
REFERENCE_COLOUR, MODEL_COLOUR = (255, 120, 0), (0, 90, 255)
FONT = ImageFont.load_default(size=18)


def silhouette(pixels, columns):
    """Boolean mask of the head: pixels far from the border colour, limited to the given column range.

    The drawings' dark outline is the extreme pixel of every row, so no hole filling is needed."""
    border = numpy.concatenate([pixels[:5].reshape(-1, 3), pixels[:, :5].reshape(-1, 3), pixels[:, -5:].reshape(-1, 3)])
    background = numpy.median(border, axis=0)
    mask = numpy.abs(pixels.astype(int) - background).max(axis=2) > 40
    mask[:, :columns[0]] = False
    mask[:, columns[1]:] = False
    return mask, tuple(int(value) for value in background)


def load_reference(source, angle, landmarks_file, check_notes):
    """Reference drawing as a comparison source: image, mask, landmark rows, anchor column and eye-to-chin distance."""
    entry = landmarks_file[source]
    columns = entry.get("columns", {}).get(angle, [0, 10 ** 6])
    image = Image.open(ROOT / entry["file"]).convert("RGB")
    pixels = numpy.asarray(image)
    mask, background = silhouette(pixels, columns)
    pixels = pixels.copy()  # blank the neighbouring heads so only this one appears on the sheet
    pixels[:, :columns[0]] = pixels[:, columns[1]:] = background
    image = Image.fromarray(pixels)
    top = int(numpy.flatnonzero(mask.any(axis=1))[0])
    marks = dict(entry[angle])
    if angle == "back":  # no face from behind: take eye line and chin from the front head, shifted to the same skull top
        front = load_reference(source, "front", landmarks_file, check_notes)
        shift = top - front["landmarks"]["skull top"]
        marks["eye line"], marks["chin tip"] = front["landmarks"]["eye line"] + shift, [marks["midline x"], front["landmarks"]["chin tip"] + shift]
    else:
        red, green, blue = (pixels[..., channel].astype(int) for channel in range(3))
        teal = (green > red + 20) & (blue > red + 20)
        teal[:, :columns[0]] = teal[:, columns[1]:] = False
        band = slice(int(marks["eye line"] - 60), int(marks["eye line"] + 60))
        measured = numpy.flatnonzero(teal[band].any(axis=1)).mean() + band.start if teal[band].any() else marks["eye line"]
        check_notes.append(f"{source} {angle}: eye line hand {marks['eye line']} measured {measured:.1f}")
        marks["eye line"] = float(measured)
    anchor_x, chin_y = marks.pop("chin tip")
    marks["chin tip"], marks["skull top"] = chin_y, top
    marks.pop("midline x", None), marks.pop("inferred_from", None)
    return {"image": image, "mask": mask, "landmarks": marks, "anchor_x": anchor_x, "background": background,
            "eye_y": marks["eye line"], "distance": chin_y - marks["eye line"], "tick_x": {}}


def load_model(work_directory, angle, variant, background):
    """Model render as a comparison source, composited over the reference's background colour."""
    data = json.loads((work_directory / "model_landmarks.json").read_text())
    pixels = data["views"][str(YAW[angle])]
    render = Image.open(work_directory / f"model_yaw{YAW[angle]:03d}_{variant}.png").convert("RGBA")
    mask = numpy.asarray(render)[..., 3] > 128
    top = int(numpy.flatnonzero(mask.any(axis=1))[0])
    flat = Image.new("RGB", render.size, background)
    flat.paste(render, mask=render.getchannel("A"))
    names = {"brow": "brow", "eye line": "eye line", "nose tip": "nose tip", "mouth": "mouth", "chin tip": "chin tip",
             "ear top": "ear top", "ear bottom": "ear bottom"}
    if variant == "hairline":
        names["hairline"] = "hairline"
    marks = {name: pixels[key][1] for name, key in names.items()}
    marks["skull top"] = top
    anchor = pixels["eye line" if angle == "back" else "chin tip"][0]
    return {"image": flat, "mask": mask, "landmarks": marks, "anchor_x": anchor, "background": background,
            "eye_y": marks["eye line"], "distance": marks["chin tip"] - marks["eye line"],
            "tick_x": {name: pixels[key][0] for name, key in names.items()}}


def measure_widths(reference, model, angle):
    """Silhouette extents every 0.1 D from the skull top to the chin, as percent of D, for both sources.

    Front and back give the full head width; q45 and side give the front edge (toward the nose, left of the chin
    anchor) and the back edge (right of it), each measured from the chin anchor."""
    top_k = min((source["landmarks"]["skull top"] - source["eye_y"]) / source["distance"] for source in (reference, model))
    rows = []
    for step in range(math.ceil(top_k * 10), 11):
        row = {"k": step / 10}
        for label, source in (("reference", reference), ("model", model)):
            y = round(source["eye_y"] + step / 10 * source["distance"])
            xs = numpy.flatnonzero(source["mask"][y])
            if len(xs) == 0:
                row[label] = None
            elif angle in ("front", "back"):
                row[label] = {"width": (xs[-1] - xs[0]) / source["distance"] * 100}
            else:
                row[label] = {"front": (source["anchor_x"] - xs[0]) / source["distance"] * 100,
                              "back": (xs[-1] - source["anchor_x"]) / source["distance"] * 100}
        rows.append(row)
    table = []
    for row in rows:
        if row["reference"] is None or row["model"] is None:
            continue
        entry = {"k": row["k"]}
        for measure in row["reference"]:
            entry[measure] = {"model": round(row["model"][measure], 1), "reference": round(row["reference"][measure], 1),
                              "difference": round(row["model"][measure] - row["reference"][measure], 1)}
        table.append(entry)
    return table


def forehead(source):
    """Brow to hairline and brow to skull top as multiples of D (hairline is None when the source has none)."""
    marks, distance = source["landmarks"], source["distance"]
    return {"brow to hairline": round((marks["brow"] - marks["hairline"]) / distance, 3) if "hairline" in marks else None,
            "brow to skull top": round((marks["brow"] - marks["skull top"]) / distance, 3)}


def draw_grid(canvas, anchor):
    """Thin lines every 0.1 D from the eye row and the anchor column, a stronger line at each whole D, k labels."""
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    step = DISTANCE / 10
    for index in range(-int(EYE_ROW / step) - 1, int((PANEL_HEIGHT - EYE_ROW) / step) + 2):
        y = EYE_ROW + index * step
        draw.line([(0, y), (PANEL_WIDTH, y)], fill=(0, 0, 0, 90 if index % 10 == 0 else 38), width=1)
        if index % 5 == 0:
            draw.text((PANEL_WIDTH - 44, y - 20), f"{index / 10:.1f}", fill=(0, 0, 0, 160), font=FONT)
    for index in range(-int(anchor / step) - 1, int((PANEL_WIDTH - anchor) / step) + 2):
        x = anchor + index * step
        draw.line([(x, 0), (x, PANEL_HEIGHT)], fill=(0, 0, 0, 90 if index % 10 == 0 else 38), width=1)
    return layer


def make_panel(source, anchor):
    """One panel image: the source scaled so D = 300 px, its eye line on the fixed row and its anchor on the fixed column."""
    scale = DISTANCE / source["distance"]
    resized = source["image"].resize((round(source["image"].width * scale), round(source["image"].height * scale)), Image.LANCZOS)
    canvas = Image.new("RGB", (PANEL_WIDTH, PANEL_HEIGHT), source["background"])
    canvas.paste(resized, (round(anchor - source["anchor_x"] * scale), round(EYE_ROW - source["eye_y"] * scale)))
    return canvas


def decorate(canvas, anchor, reference, model):
    """Draw grid, reference landmark lines and model ticks on a panel (all in panel coordinates)."""
    layer = draw_grid(canvas, anchor)
    draw = ImageDraw.Draw(layer)
    for name, y in reference["landmarks"].items():
        row = EYE_ROW + (y - reference["eye_y"]) * DISTANCE / reference["distance"]
        draw.line([(0, row), (PANEL_WIDTH, row)], fill=REFERENCE_COLOUR + (200,), width=1)
        draw.text((6, row - 20), name, fill=REFERENCE_COLOUR + (255,), font=FONT)
    for name, y in model["landmarks"].items():
        if name not in reference["landmarks"]:
            continue
        row = EYE_ROW + (y - model["eye_y"]) * DISTANCE / model["distance"]
        x = anchor + (model["tick_x"].get(name, model["anchor_x"]) - model["anchor_x"]) * DISTANCE / model["distance"]
        for tick_x in (x, PANEL_WIDTH - 90):
            draw.line([(tick_x - 14, row), (tick_x + 14, row)], fill=MODEL_COLOUR + (255,), width=3)
    return Image.alpha_composite(canvas.convert("RGBA"), layer).convert("RGB")


def make_sheet(name, angle, reference, model, destination):
    """Write one sheet: reference | model | 50% blend, same grid on all three, title and legend on top."""
    anchor = 450 if angle in ("front", "back") else 300
    plain = {}
    for label, source in (("reference", reference), ("model", model)):
        plain[label] = make_panel(source, anchor)
    blend = Image.blend(plain["reference"], plain["model"], 0.5)
    panels = [decorate(image, anchor, reference, model) for image in (plain["reference"], plain["model"], blend)]
    sheet = Image.new("RGB", (PANEL_WIDTH * 3, PANEL_HEIGHT + 80), (255, 255, 255))
    for index, panel in enumerate(panels):
        sheet.paste(panel, (index * PANEL_WIDTH, 80))
    draw = ImageDraw.Draw(sheet)
    draw.text((10, 6), f"{name} {angle}:  reference | model (yaw {YAW[angle]}) | 50% blend", fill=(0, 0, 0), font=FONT)
    draw.text((10, 30), f"Grid: a line every 0.1 D in both directions, D = eye line to chin tip = {DISTANCE} px; rows counted from "
              f"the eye line (0.0) down, columns from the {'midline' if angle in ('front', 'back') else 'chin tip'}.", fill=(0, 0, 0), font=FONT)
    draw.text((10, 54), "Orange lines = reference landmarks (labelled); blue ticks = model landmarks at the same names.",
              fill=(0, 0, 0), font=FONT)
    sheet.save(destination)


def make_check_image(name, source, destination):
    """Reference drawing with its landmark rows drawn on it, for checking the hand-picked and measured values."""
    image = source["image"].copy()
    draw = ImageDraw.Draw(image)
    for label, y in source["landmarks"].items():
        draw.line([(source["anchor_x"] - 60, y), (source["anchor_x"] + 60, y)], fill=REFERENCE_COLOUR, width=1)
        draw.text((source["anchor_x"] + 64, y - 9), label, fill=REFERENCE_COLOUR, font=FONT)
    image.save(destination)


def main():
    """Build every sheet, the check images, the width table (printed and saved) and the forehead summary."""
    work_directory = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "v3/review/face_grid/work"
    out_directory = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "v3/review/face_grid"
    landmarks_file = json.loads((ROOT / "v3/refs/face/grid_landmarks.json").read_text())
    notes, result = [], {"unit": "percent of D (eye line to chin tip); k = rows below the eye line in units of D",
                         "widths": {}, "forehead": {}}
    for source_name, angle in SHEETS:
        sheet_name = f"H1_{angle}" if source_name == "H1" else source_name
        reference = load_reference(source_name, angle, landmarks_file, notes)
        variant = "hairline" if source_name == "H1" else "bald"
        model = load_model(work_directory, angle, variant, reference["background"])
        make_sheet(source_name, angle, reference, model, out_directory / f"{sheet_name}.png")
        make_check_image(source_name, reference, out_directory / f"landmark_check_{sheet_name}.png")
        result["widths"][sheet_name] = measure_widths(reference, model, angle)
        if angle != "back":
            result["forehead"][sheet_name] = {"reference": forehead(reference), "model": forehead(model)}
    for variant in ("hairline", "bald"):  # the model's own forehead per render, from the front view
        model = load_model(work_directory, "front", variant, (255, 255, 255))
        result["forehead"][f"model_{variant}"] = forehead(model)
    (out_directory / "widths.json").write_text(json.dumps(result, indent=1))
    print("\n".join(notes))
    for name, table in result["widths"].items():
        print(f"\n{name}   (percent of D; model / reference / difference)")
        for row in table:
            cells = "   ".join(f"{measure} {values['model']:6.1f} {values['reference']:6.1f} {values['difference']:+6.1f}"
                               for measure, values in row.items() if measure != "k")
            print(f"k={row['k']:+.1f}  {cells}")
    print("\nforehead (multiples of D):", json.dumps(result["forehead"], indent=1))


if __name__ == "__main__":
    main()
