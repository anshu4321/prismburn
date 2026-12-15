"""Numerical synthetic camera fixture, no hardware or source photos required."""

import sys
from pathlib import Path
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from holodisx.encoder import REFERENCE, geometry_for, geometry


def camera(size=3200):
    model = geometry.Spiral(geometry_for(REFERENCE))
    actual = geometry.Spiral(
        geometry_for(dict(REFERENCE, innerRadiusMm=23.98704, outerRadiusMm=57.98796))
    )
    output = np.zeros((size, size), dtype=np.uint8)
    mm = (np.arange(size) + 0.5 - size / 2) * 128 / size
    for first in range(0, size, 100):
        y = mm[first : first + 100, None]
        r = np.hypot(y, mm)
        theta = np.arctan2(y, mm) / (2 * np.pi)
        x = actual.x_of_radius(r)
        angle = actual.turns_of_x(x) - model.turns_of_x(x)
        pattern = np.where((theta - 0.11 - angle) % 1 < 0.5, 190.0, 36.0)
        for f in (0.1, 0.3, 0.5, 0.7, 0.9):
            pattern[np.abs((r - 24) / 34 - f) < 0.002] = 100
        pattern = np.where((r >= 24) & (r < 58), pattern, 84.0)
        pattern = np.where((r < 7.5) | (r > 60), 10.0, pattern)
        output[first : first + 100] = pattern.astype("uint8")
    return output


if __name__ == "__main__":
    Image.fromarray(camera()).save(sys.argv[1])
