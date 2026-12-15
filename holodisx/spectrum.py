"""Build a per-angle RGB transfer table for the live LED view."""

import numpy as np
from . import ROOT
from .encoder import K, art, save
from rayink import optics, preview
from rayink.ref.bdconst import CHANNEL_BIT_NM, WOBBLE_CBS


def make_table():
    # Model each encoded track colour as a finite 4-block grating. Integrate
    # the response across visible wavelengths under the same 6500 K source
    # as the proof. The dark pattern also becomes visible at large angles.
    pal = art.patterns_for(K)
    phase = dict(block_jitter=1.0, block_group=4)
    cal = preview.fast_calibrate_palette(pal, K, CHANNEL_BIT_NM, phase=phase)
    mixer = art.mixer_from_calibration(cal)
    frac = mixer.fractions(np.eye(3))[:, :3]
    freq = np.linspace(0.02, 0.45, 2048)
    periods = np.array([p["period_cb"] for p in pal])
    lines = np.sinc((freq[None, :] - 1 / periods[:, None]) * WOBBLE_CBS * 4) ** 2
    lines *= (2 * (0.594 * art.DESIGNED_FRACTION) ** 2) / lines.sum(axis=1, keepdims=True)
    display = np.linalg.inv(mixer.A).T @ optics.M_XYZ2RGB.T / mixer.scale
    mats = []
    for k in np.linspace(0, 0.9, 451):
        wavelengths = k * CHANNEL_BIT_NM / freq
        vis = (wavelengths >= 380) & (wavelengths <= 780)
        xyz = np.array([optics.pattern_xyz(freq[vis], line[vis], k, CHANNEL_BIT_NM) for line in lines])
        haze = mixer.dark * min(1.0, (k / K) ** 2)
        base = xyz[3] + haze
        rgb = frac @ (xyz[:3] - xyz[3])
        mats.append(np.vstack((rgb, base)) @ display)
    return np.asarray(mats)


if __name__ == "__main__":
    save(ROOT / "docs/spectrum.json", make_table().round(6).reshape(-1).tolist())
