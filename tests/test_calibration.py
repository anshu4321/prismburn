import numpy as np
import pytest
from holodisx.calibrate import ANGLES, RADII, fit, ROWS, COLS
from holodisx.encoder import REFERENCE, geometry, geometry_for


def scan(p, base=REFERENCE, noise=3.0):
    target = geometry.Spiral(geometry_for(base))
    actual = geometry.Spiral(geometry_for(p))
    x = actual.x_of_radius(RADII)
    twist = actual.turns_of_x(x) - target.turns_of_x(x)
    bright = ((ANGLES[None, :] / (2 * np.pi) - twist[:, None] - 0.23) % 1) < 0.5
    brightness = 28.0 + 124.0 * bright
    for i in range(150, ROWS, 307):
        brightness[i : i + 6] = 100
    return brightness + np.random.default_rng(6).normal(0, noise, brightness.shape)


@pytest.mark.parametrize(
    "a,b", [(23.98704, 57.98796), (23.96249, 57.93219), (23.9882, 58.02323), (24.0000007, 57.9999998)]
)
def test_fit(a, b):
    p = dict(REFERENCE, innerRadiusMm=a, outerRadiusMm=b)
    result = fit(scan(p))
    diff = geometry.twist(geometry_for(p), geometry_for(result["profile"]), RADII)
    assert np.ptp(diff) * 360 < 0.25
    assert result["rms"] < 1


def test_dark_or_corrupt():
    for data in [
        np.ones((ROWS, COLS)),
        np.zeros((2, 3)),
        np.random.default_rng(10).normal(30, 2, (ROWS, COLS)),
    ]:
        with pytest.raises(ValueError):
            fit(data)


def test_camera_sampling_and_fit():
    import base64
    import subprocess
    import shutil
    import json
    from fixture_scan import camera
    from holodisx import ROOT

    if not shutil.which("node"):
        pytest.skip("Node is optional and used to exercise the browser math")
    js = """
    const {refineRim, polarScan}=require('./web/scan.js');
    const photo={width:3200,height:3200};
    const buf=require('node:fs').readFileSync(0);
    const adjusted=refineRim(photo,buf,1606,1597,1505);
    process.stdout.write(JSON.stringify({adjusted,samples:polarScan(photo,buf,adjusted)}));
    """
    raw = np.repeat(camera()[..., None], 4, axis=-1).tobytes()
    result = json.loads(subprocess.check_output(["node", "-e", js], cwd=ROOT, input=raw))
    print("Rim refinement", result["adjusted"])
    pix = np.frombuffer(base64.b64decode(result["samples"]), np.uint8).reshape(ROWS, COLS)
    fit_result = fit(pix)
    print("RMS", fit_result["rms"], fit_result["profile"])
    assert fit_result["rms"] < 2
    p = dict(REFERENCE, innerRadiusMm=23.98704, outerRadiusMm=57.98796)
    diff = geometry.twist(geometry_for(p), geometry_for(fit_result["profile"]), RADII)
    assert np.ptp(diff) * 360 < 1
