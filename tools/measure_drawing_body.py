"""Measure body widths and heights on a front body drawing, so the model's proportions can be compared to the drawing
instead of to estimated numbers (HANDOFF section 5, "measure the drawings before setting any rule").

Every value is a fraction of the chin-to-sole length, because hair hides the skull top in the drawings. The chin row
is found by eye and passed in. Widths are front silhouette widths: the torso run through the body's centre line, and
one leg's run for the leg widths; the landmark definitions are shared with the model (body_landmarks.py). Run: python3 v3/tools/measure_drawing_body.py DRAWING.png CHIN_ROW [OUT.json]
"""
import json
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_references import leg_centre, silhouette  # noqa: E402
from body_landmarks import landmarks  # noqa: E402


def run_through(row_mask, column):
    """(start, end) of the run of figure pixels in a mask row that contains column, or None."""
    if not row_mask[column]:
        return None
    start = column
    while start > 0 and row_mask[start - 1]:
        start -= 1
    end = column
    while end < len(row_mask) - 1 and row_mask[end + 1]:
        end += 1
    return start, end


def measure(mask, chin_row):
    """Return the landmark heights and widths of a front figure mask as fractions of its chin-to-sole length."""
    soles = int(np.nonzero(mask.any(axis=1))[0].max())
    length = soles - chin_row
    centre = int(round(leg_centre(mask)))

    def row_of(fraction):
        """Image row at a height fraction (0 = soles, 1 = chin)."""
        return int(round(soles - fraction * length))

    def torso_width(fraction):
        """Width of the run through the centre line, as a fraction of the chin-to-sole length."""
        run = run_through(mask[row_of(fraction)], centre)
        return (run[1] - run[0] + 1) / length if run else 0.0

    def leg_width(fraction):
        """Width of the leg left of the centre line, as a fraction of the chin-to-sole length."""
        row = mask[row_of(fraction)]
        columns = np.nonzero(row[:centre])[0]
        if not len(columns):
            return 0.0
        run = run_through(row, int(columns.max()))
        return (run[1] - run[0] + 1) / length

    crotch_row = min(row for row in range(chin_row + length // 3, soles) if not mask[row, centre])
    result = landmarks(torso_width, leg_width, (soles - crotch_row) / length)
    result["chin to sole (px)"] = length
    return result


def main():
    """Measure one drawing and print (and optionally save) the result."""
    image = cv2.imread(sys.argv[1])
    mask, _ = silhouette(image)
    result = measure(mask, int(sys.argv[2]))
    print(json.dumps(result, indent=1))
    if len(sys.argv) > 3:
        with open(sys.argv[3], "w") as handle:
            json.dump(result, handle, indent=1)


if __name__ == "__main__":
    main()
