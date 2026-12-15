import base64
import subprocess
import sys
import numpy as np
import pytest
from holodisx import ROOT, KOI, TWIN_SIGNALS
from holodisx import server, encoder, record
from holodisx.spectrum import make_table


def test_users_can_import_art():
    params = dict(
        name="Fish", scale=1.02, rotate=-90, source=base64.b64encode(KOI.read_bytes()).decode()
    )
    settings, raw = server.design(params)
    assert raw == KOI.read_bytes() and settings["rotate"] == -90
    _, sample = server.design(dict(name="Daft Punk", scale=1, rotate=0, sample="twin-signals"))
    assert sample == TWIN_SIGNALS.read_bytes()
    for bad in [dict(source="bad"), dict(scale=float("nan")), dict(rotate=181)]:
        with pytest.raises((ValueError, OSError)):
            server.design(params | bad)


def test_profiles(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(server, "PROFILE", tmp_path / "profile.json")
    with pytest.raises(ValueError):
        server.launch(dict(kind="art"))
    for bad in [
        encoder.REFERENCE,
        dict(encoder.REFERENCE, totalSectors=1),
        dict(encoder.REFERENCE, innerRadiusMm=1),
        dict(encoder.REFERENCE, pitchLinear=0.8),
    ]:
        with pytest.raises(ValueError):
            server.store_profile(dict(stage="measured", profile=bad))
    p = dict(encoder.REFERENCE, innerRadiusMm=23.984)
    server.store_profile(dict(stage="coarse", profile=p))
    with pytest.raises(ValueError):
        server.launch(dict(kind="art"))
    server.store_profile(dict(stage="measured", profile=p))
    assert server.latest_profile()["profile"]["innerRadiusMm"] == 23.984


def test_optical_table():
    table = make_table()
    assert np.isfinite(table).all()
    assert np.allclose(table[300, :3], np.eye(3), atol=0.005)
    assert np.max(table[0]) == 0
    assert np.allclose(table.flatten(), encoder.load(ROOT / "docs/spectrum.json"), atol=1e-6)


def test_latest_matching_receipt(tmp_path):
    m = dict(sha256="a"*64, sectors=encoder.SECTORS)
    read = dict(**m, verified="2026-12-14T14:00:00Z")
    burn = dict(imageSha256=m["sha256"], sectors=m["sectors"],
                finalized="2026-12-14T14:01:00Z", readback="skipped")
    encoder.save(tmp_path / "readback-20261214-140000.json", read)
    assert server.recording_status(tmp_path, m)[1]
    encoder.save(tmp_path / "burn-20261214-140100.json", burn)
    encoder.save(tmp_path / "readback-20261214-140200.json", dict(read, sha256="b"*64))
    assert server.recording_status(tmp_path, m) == ("Finalized · No readback", False)
    encoder.save(tmp_path / "readback-20261214-140300.json", read)
    assert server.recording_status(tmp_path, m)[1]


def test_art_roundtrip(tmp_path):
    # Only the first 128 clusters of a synthetic calibration. Neither the
    # test profile nor the partial image is ever put in the studio library.
    p = dict(encoder.REFERENCE, innerRadiusMm=23.99, outerRadiusMm=57.995)
    req = dict(name="Test", kind="art", scale=1.026, rotate=17, profile=p)
    encoder.save(tmp_path / "request.json", req)
    script = """from holodisx import encoder
from pathlib import Path
import sys
encoder.CLUSTERS=128
encoder.RUNS=Path(sys.argv[1])
encoder.generate(encoder.RUNS)
"""
    subprocess.run([sys.executable, "-c", script, str(tmp_path)], cwd=ROOT, check=True)
    m = encoder.load(tmp_path / "manifest.json")
    assert m["bytes"] == 128 * 65536
    assert m["chainBreaks"] == m["maxVariantDifferences"] == 0
    assert m["sha256"] == encoder.digest(tmp_path / "disc.img")
    job = encoder.load(tmp_path / "disc.img.job.json")
    assert job["map"]["kind"] == "cartesian" and job["color_blocks"] == 4
    assert job["map"]["rotate_turns"] == pytest.approx(-17 / 360)
    with pytest.raises(ValueError, match="Incomplete"):
        record.checked_manifest(tmp_path)


def test_ring_plan():
    geo = encoder.geometry_for(encoder.REFERENCE)
    target, end = encoder.test_map(geo, "rings")
    assert encoder.art.clusters_for_radius(geo, end) == 34713
    assert np.allclose(target[:, 0], target[:, -1])
    assert len(np.unique(target[:, 0], axis=0)) == 8
