"""Entry conditions use only the 21 completed closes available at the decision."""

from itertools import pairwise
from math import isfinite


def condition(closes):
    """Classify the signed 20-bar efficiency ratio. Missing inputs stay unclassified."""
    if len(closes) < 21:
        return "Unknown"
    values = closes[-21:]
    if not all(isfinite(v) and v > 0 for v in values):
        return "Unknown"
    distance = sum(abs(a - b) for a, b in pairwise(values))
    ratio = (values[-1] - values[0]) / distance if distance else 0
    if ratio >= 0.30:
        return "Rising"
    if ratio <= -0.30:
        return "Falling"
    return "Range"
