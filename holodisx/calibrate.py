"""Estimate a BD-R spiral from a photographed PrismBurn half-disc target.

Each radius has one bright half. Its first Fourier harmonic gives a full-turn
orientation, with one nuisance rotation common to the entire photograph.
"""

import numpy as np
from .encoder import REFERENCE, SECTORS, geometry_for, geometry, profile_values

ROWS, COLS = 1536, 360
RADII = np.linspace(24.2, 57.8, ROWS)
ANGLES = np.arange(COLS) * (2 * np.pi / COLS)


def fit(samples, base=REFERENCE):
    data = np.asarray(samples, dtype=float)
    if data.shape != (ROWS, COLS) or not np.isfinite(data).all():
        raise ValueError("Expected a 1536 × 360 polar scan")
    a, b, _, c = profile_values(base)
    ref = geometry.Spiral(geometry_for(base))
    # Reject flat or weak rows, including the narrow mid-grey witness bands.
    harmonic = (data @ np.exp(1j * ANGLES)) / COLS
    amp = np.abs(harmonic)
    valid = amp > max(3.0, np.median(amp) * 0.35)
    idx = np.flatnonzero(valid)
    if len(idx) < ROWS * 0.76 or idx[0] > 60 or idx[-1] < ROWS - 60 or np.max(np.diff(idx)) > 18:
        raise ValueError(
            "Too little boundary contrast. Use even light from all sides, centre the rim and retry."
        )
    radii = RADII[idx]
    phi = np.angle(harmonic[idx]) - np.pi / 2
    # Dark witness bands can hide more than half a turn. Estimate the local
    # slope on both sides of each gap and choose its nearest integer winding.
    delta = np.angle(np.exp(1j * np.diff(phi))) / (2 * np.pi)
    spacing = np.diff(idx)
    for gap in np.flatnonzero(spacing > 1):
        local = slice(max(0, gap - 14), gap + 15)
        slopes = delta[local][spacing[local] == 1]
        if len(slopes) < 3:
            raise ValueError("Too many missing rows to determine winding.")
        delta[gap] += round(np.median(slopes) * spacing[gap] - delta[gap])
    turns = phi[0] / (2 * np.pi) + np.r_[0.0, np.cumsum(delta)]
    if np.max(np.abs(np.diff(turns) / np.diff(idx))) > 0.43:
        raise ValueError("The spiral changes too quickly to trace. Use a sharper, more even photo.")

    # Work in the camera's radial coordinates. Recompute the channel-bit index
    # at every iteration rather than assigning the same physical radius to both spirals.
    def predict(x):
        actual = geometry.Spiral(geometry.from_inner_outer(x[0], x[1], SECTORS, c))
        pos = actual.x_of_radius(radii)
        return actual.turns_of_x(pos) - ref.turns_of_x(pos) + x[2]

    x = np.array([a, b, turns.mean()])
    for _ in range(12):
        estimate = predict(x)
        error = turns - estimate
        jac = np.column_stack(
            [(predict(x + row) - estimate) / 1e-6 for row in np.eye(3)[:2] * 1e-6]
            + [np.ones(len(turns))]
        )
        # Huber downweighting protects against isolated specular highlights.
        w = np.sqrt(
            np.minimum(1.0, max(0.008, 2 * np.median(np.abs(error))) / np.maximum(1e-8, np.abs(error)))
        )
        step = np.linalg.lstsq(jac * w[:, None], error * w, rcond=None)[0]
        x += step
        if abs(x[0] - a) > 0.2 or abs(x[1] - b) > 0.2:
            raise ValueError("Implausible fit. Check that you selected the matching reference disc.")
        if np.max(abs(step)) < 1e-9:
            break
    pred = predict(x)
    residual = (turns - pred) * 360
    rms = float(np.sqrt(np.mean(residual**2)))
    swing = float(np.ptp(turns) * 360)
    if rms > 25 or swing < 1:
        raise ValueError(
            "No reliable spiral fit. Recheck rim alignment, lighting and reference selection."
        )
    result = dict(base, innerRadiusMm=float(x[0]), outerRadiusMm=float(x[1]))
    return dict(
        profile=result,
        rms=rms,
        swing=swing,
        used=len(idx),
        observed=[[int(i), float(v % 1)] for i, v in zip(idx[::3], turns[::3])],
        predicted=[[int(i), float(v % 1)] for i, v in zip(idx[::3], pred[::3])],
    )
