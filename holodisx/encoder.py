"""Create optical jobs in self-contained folders. Never talks to an optical device."""

import hashlib
import json
import os
import shutil
from pathlib import Path

import numpy as np
from PIL import Image
from . import RUNS, KOI
from rayink import art, geometry, runner
from rayink.__main__ import main as rayink

MEDIA = geometry.MEDIA["bd-r"]
CLUSTERS = MEDIA["clusters"]
SECTORS = CLUSTERS * 32
FIRST_PSN = MEDIA["lba0_psn"]
STRIP = 28.8
BANDS = ["#ff0000", "#00ff00", "#0000ff", "#000000", "#00ffff", "#ff00ff", "#ffff00", "#ffffff"]
K = 0.60
# The calibration reference is an explicit inner/outer pair, NOT RayInk's nominal pitch.
REFERENCE = dict(innerRadiusMm=24.0, outerRadiusMm=58.0, totalSectors=SECTORS)
PITCH = ("pitchLinear", "pitchQuadratic", "pitchCubic")


def save(path, obj):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def load(path):
    return json.loads(Path(path).read_text())


def profile_values(p):
    if not isinstance(p, dict) or p.get("totalSectors") != SECTORS:
        raise ValueError(f"Expected a 25 GB BD-R with {SECTORS:,} sectors.")
    a, b = float(p["innerRadiusMm"]), float(p["outerRadiusMm"])
    coefs = [float(p.get(key, 0)) for key in PITCH]
    if not (23 <= a <= 25 and 57 <= b <= 59 and all(abs(v) <= 0.01 for v in coefs)):
        raise ValueError("Profile radii or pitch terms are outside the supported range.")
    return a, b, SECTORS, coefs


def geometry_for(p):
    return geometry.from_inner_outer(*profile_values(p))


def digest(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def check_report(job, generated, report, size):
    n = job["clusters"]
    if (
        not 0 < n <= CLUSTERS
        or job["first_cluster"] != 0
        or job["lba0_psn"] != FIRST_PSN
        or size != n * 65536
        or generated["clusters"] != n
        or report["clusters"] != n
    ):
        raise ValueError("Unexpected image size or sector layout")
    if report["chain_breaks"] or generated["bridge_failures"] or generated["tail_mismatch"]:
        raise ValueError("The simulated channel lost alignment")
    if report["variant_clusters"] < 1 or len(report["variant_diff_bits"]) != 16:
        raise ValueError("Missing drive variant simulation")
    if max(report["variant_diff_bits"]) != 0:
        raise ValueError("Different drive models produced different channel bits")
    if not any(p["frames"] for p in report["patterns"]):
        raise ValueError("Empty simulation")


def test_map(geo, kind):
    lo = geo["r0_mm"]
    if kind == "rings":
        # Eight equal radial bands independent of absolute angular registration.
        colors = np.array([list(bytes.fromhex(c[1:])) for c in BANDS]) / 255.0
        return np.repeat(np.repeat(colors[:, None, :], 24, axis=0), 128, axis=1), STRIP
    hi = art.radius_of_cluster(geo, CLUSTERS)
    # A single white-on-dark half-disc. The clockwise dark-to-white boundary
    # traces the residual twist continuously. Five small radial witness marks.
    r, t = art.polar_grid(1360, 720, lo, hi)
    v = np.where(t < 0.5, 1.0, 0.0)
    for f in (0.1, 0.3, 0.5, 0.7, 0.9):
        v[np.abs((r - lo) / (hi - lo) - f) < 0.002] = 0.53
    return np.repeat(v[..., None], 3, axis=2), hi


def generate_chart(kind, geo, threads):
    target, hi = test_map(geo, kind)
    n = art.clusters_for_radius(geo, hi) if kind == "rings" else CLUSTERS
    pal = art.patterns_for(K)
    lock = art.fast_lock()
    light = "planck:6500"
    phase = dict(zone_um=50.0, mode="free", block_jitter=1.0, block_group=4, block_phi_bins=8)
    strategy = dict(criterion="end", placeholder=0, tie=0)
    cal = art.calibrate_palette(
        pal, K, lock=lock, phase=phase, strategy=strategy, workdir=str(RUNS / ".palette")
    )
    mixer = art.mixer_from_calibration(cal, light)
    job = art.make_job(
        "disc.img",
        target,
        mixer,
        pal,
        geo,
        geo["r0_mm"],
        hi,
        n,
        FIRST_PSN,
        stripe_tracks=0,
        lock=lock,
        strategy=strategy,
        phase=phase,
        color_blocks=4,
        dither_cells=8192,
        threads=threads,
        batch_clusters=1024,
        finish_mode="parallel",
    )
    save("disc.img.meta.json", dict(K=K, light=light, calibration=cal, cell_um=25))
    np.save("disc.img.target.npy", target.astype(np.float32))
    print(f"Encoding {n:,} clusters starting at LBA 0")
    save("disc.img.gen.json", runner.generate(job))


def generate(folder):
    """Worker process entry point. Relative paths in every RayInk job let the folder move."""
    os.chdir(folder)
    if Path("disc.img").exists() or Path("manifest.json").exists():
        raise ValueError("Choose a new run folder. Existing images are never overwritten.")
    req = load("request.json")
    kind = req["kind"]
    profile = req.get("profile") or REFERENCE
    geo = geometry_for(profile)
    need = (art.clusters_for_radius(geo, STRIP) if kind == "rings" else CLUSTERS) * 65536
    if shutil.disk_usage(".").free < need + 2_000_000_000:
        raise ValueError("Free at least %.1f GB before encoding" % (need / 1e9 + 2))
    threads = min(12, max(1, (os.cpu_count() or 4) - 2))
    print("Preparing diffraction palette")
    if kind in ("rings", "calibration"):
        generate_chart(kind, geo, threads)
    elif kind == "art":
        if not req.get("profile") or profile_values(profile) == profile_values(REFERENCE):
            raise ValueError("Load a measured spiral profile before encoding artwork.")
        a, b, sectors, coefs = profile_values(profile)
        src = Path("source.png") if Path("source.png").exists() else KOI
        with Image.open(src) as im:
            if im.format != "PNG" or max(im.size) > 4096 or min(im.size) < 32:
                raise ValueError("Use a 32–4096 pixel PNG.")
            im.verify()
        scale = float(req.get("scale", 1))
        rotate = float(req.get("rotate", 0))
        if not (0.5 <= scale <= 1.5 and -180 <= rotate <= 180):
            raise ValueError("Invalid layout")
        rayink(
            [
                "generate",
                "--media",
                "bd-r",
                "--fast",
                "--threads",
                str(threads),
                "--color-blocks",
                "4",
                "--image",
                str(src),
                "--cell-um",
                "0" if req.get("nativeResolution") is True else "50",
                "--out",
                "disc.img",
                "--clusters",
                str(CLUSTERS),
                "--inner-outer",
                ",".join(map(str, (a, b, sectors, *coefs))),
                "--fit-radius",
                str(b * scale),
                "--rotate",
                str(-rotate / 360),
                "--workdir",
                str(RUNS / ".palette"),
            ]
        )
    else:
        raise ValueError("Unknown image type")
    print("Simulating the encoded sectors")
    rayink(
        [
            "verify",
            "--job",
            "disc.img.job.json",
            "--variants-every",
            "64",
            "--size",
            "1200",
            "--cell-um",
            "50" if kind == "rings" else "100",
        ]
    )
    job, gen, report = [load("disc.img." + name + ".json") for name in ("job", "gen", "verify")]
    size = Path("disc.img").stat().st_size
    check_report(job, gen, report, size)
    if size != need:
        raise ValueError("Job extent mismatch")
    print("Hashing image")
    save(
        "manifest.json",
        dict(
            version=1,
            request=req,
            bytes=size,
            sectors=size // 2048,
            firstPSN=FIRST_PSN,
            startLBA=0,
            sha256=digest("disc.img"),
            simulatedClusters=report["clusters"],
            variantSamples=report["variant_clusters"],
            chainBreaks=report["chain_breaks"],
            maxVariantDifferences=max(report["variant_diff_bits"]),
        ),
    )
    print("Simulation passed. No media was written.")


if __name__ == "__main__":
    import sys

    generate(Path(sys.argv[1]).resolve())
