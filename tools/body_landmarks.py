"""Shared landmark definitions for comparing a model's body with a front body drawing (B1).

Both sides give width functions of the height fraction f (0 = soles, 1 = chin; hair hides the skull top in
drawings), so the landmarks are found the same way on the drawing's silhouette and the model's mesh.
"""


def landmarks(torso_width, leg_width, crotch, step=0.002):
    """Return {"heights": {name: f}, "widths": {name: width}} for the bust, waist, hip, thigh, knee, calf and ankle.
    torso_width(f) is the front width of the torso, leg_width(f) the width of one leg, crotch the crotch's f."""

    def scan(function, low, high):
        """Sample function at every step between low and high; return [(f, value)]."""
        count = int(round((high - low) / step))
        return [(low + index * step, function(low + index * step)) for index in range(count + 1)]

    def widest(samples):
        """Sample with the largest value."""
        return max(samples, key=lambda sample: sample[1])

    def narrowest(samples):
        """Sample with the smallest value."""
        return min(samples, key=lambda sample: sample[1])

    bust = widest(scan(torso_width, 0.80, 0.875))
    waist = narrowest(scan(torso_width, crotch + 0.08, 0.875))
    hip = widest(scan(torso_width, crotch + 0.004, waist[0]))
    calf = widest(scan(leg_width, 0.10, 0.30))
    knee = narrowest(scan(leg_width, calf[0], 0.45))
    ankle = narrowest(scan(leg_width, 0.03, 0.10))
    thigh = (crotch - 0.03, leg_width(crotch - 0.03))
    named = {"bust": bust, "waist": waist, "hip": hip, "thigh": thigh, "knee": knee, "calf": calf, "ankle": ankle}
    heights = {name: round(sample[0], 4) for name, sample in named.items()}
    heights["crotch"] = round(crotch, 4)
    return {"heights": heights, "widths": {name: round(sample[1], 4) for name, sample in named.items()}}
