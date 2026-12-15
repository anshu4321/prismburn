"""Loopback-only studio. There is intentionally no HTTP recording endpoint."""

import argparse
import base64
import io
import fcntl
import json
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
from PIL import Image
from . import ROOT, RUNS, KOI, TWIN_SIGNALS
from .calibrate import fit, ROWS, COLS
from .encoder import (
    SECTORS,
    REFERENCE,
    STRIP,
    BANDS,
    PITCH,
    save,
    load,
    geometry_for,
    profile_values,
    art,
)
from .record import VALID_ID, folder_for, checked_manifest, show_probe

LOCK = threading.Lock()
TASK = None
PROOF_LOCK = threading.Lock()
PROBE_LOCK = threading.Lock()
WEB = ROOT / "web"
PROFILE = RUNS / "profile.json"
FILES = {
    "": WEB / "index.html",
    "app.js": WEB / "app.js",
    "scan.js": WEB / "scan.js",
    "studio.css": WEB / "studio.css",
    "mark.svg": ROOT / "docs" / "mark.svg",
    "koi.png": KOI,
    "daft-punk.png": TWIN_SIGNALS,
    "optics.js": ROOT / "docs" / "optics.js",
    "studies.js": WEB / "studies.js",
    "spectrum.json": ROOT / "docs" / "spectrum.json",
    "guide": ROOT / "README.md",
}
REPORTS = {
    "disc.img.preview.png",
    "disc.img.target.png",
    "disc.img.verify.json",
    "manifest.json",
    "process.log",
}
MAX_INPUT = 32 * 1024 * 1024


def probe(_data):
    with PROBE_LOCK:
        return show_probe()


def application_busy():
    if TASK and TASK[1].poll() is None:
        return True
    with (RUNS / ".encoding").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return False
        except BlockingIOError:
            return True


def normalize_profile(p):
    a, b, sectors, c = profile_values(p)
    return dict(innerRadiusMm=a, outerRadiusMm=b, totalSectors=sectors, **dict(zip(PITCH, c)))


def latest_profile():
    return load(PROFILE) if PROFILE.is_file() else None


def recording_status(folder, manifest):
    """Show the latest matching receipt without treating a write as a readback."""
    receipts = list(folder.glob("burn-*.json")) + list(folder.glob("readback-*.json"))
    for path in sorted(receipts, key=lambda p: p.stem.split("-", 1)[1], reverse=True):
        try:
            receipt = load(path)
        except (OSError, ValueError):
            continue
        if not isinstance(receipt, dict) or receipt.get("sectors") != manifest["sectors"]:
            continue
        if path.name.startswith("readback-"):
            if receipt.get("verified") and receipt.get("sha256") == manifest["sha256"]:
                return "Simulated", True
        elif (receipt.get("finalized") and receipt.get("readback") == "skipped"
              and receipt.get("imageSha256") == manifest["sha256"]):
            return "Finalized · No readback", False
    return "Simulated", False


def summary(folder):
    req = load(folder / "request.json")
    obj = dict(
        id=folder.name,
        name=req["name"],
        kind=req["kind"],
        state="Incomplete",
        profile=req.get("profile"),
        progress=0,
        bytes=0,
    )
    if (folder / "manifest.json").is_file():
        try:
            m = checked_manifest(folder)
            state, readback = recording_status(folder, m)
            obj.update(
                state=state,
                progress=100,
                bytes=m["bytes"],
                hash=m["sha256"],
                samples=m["variantSamples"],
                clusters=m["simulatedClusters"],
                readback=readback,
            )
        except (ValueError, OSError, KeyError):
            obj.update(state="Check failed")
        return obj
    if (folder / "process.log").exists():
        with (folder / "process.log").open("rb") as f:
            f.seek(max(0, os.fstat(f.fileno()).st_size - 8192))
            s = f.read().decode(errors="replace")
        matches = re.findall(r"(verified )?(\d+)/(\d+) clusters", s)
        if matches:
            verify, n, total = matches[-1]
            obj.update(
                state="Verifying" if verify else "Encoding",
                progress=round(min(99, 100 * int(n) / int(total)), 1),
            )
        if "Hashing image" in s:
            obj["state"] = "Hashing"
        if "Traceback" in s or "Error:" in s or "panicked" in s:
            obj.update(state="Failed", error=s.strip().splitlines()[-1][:300])
    if TASK and TASK[0] == folder.name:
        if TASK[1].poll() not in (None, 0):
            obj["state"] = "Failed"
        elif obj["state"] == "Incomplete":
            obj["state"] = "Preparing"
    if (folder / "managed").exists() and obj["state"] != "Failed" and not application_busy():
        obj.update(state="Interrupted", error="No encoder is running. Build a new image.")
    return obj


def status():
    jobs = []
    for f in sorted(RUNS.iterdir(), reverse=True):
        if VALID_ID.fullmatch(f.name) and not f.is_symlink() and (f / "request.json").is_file():
            jobs.append(summary(f))
    return dict(
        jobs=jobs,
        active=application_busy(),
        profile=latest_profile(),
        free=shutil.disk_usage(RUNS).free,
        bands=BANDS,
        sectors=SECTORS,
        ringBytes=art.clusters_for_radius(geometry_for(REFERENCE), STRIP) * 65536,
    )


def design(data):
    scale, rotate = float(data["scale"]), float(data["rotate"])
    if not (0.5 <= scale <= 1.5 and -180 <= rotate <= 180):
        raise ValueError("Invalid scale or rotation")
    name = "".join(c for c in data["name"] if c.isprintable()).strip()[:60] or "Untitled"
    raw = None
    if data.get("source"):
        raw = base64.b64decode(data["source"], validate=True)
        with Image.open(io.BytesIO(raw)) as im:
            if im.format != "PNG" or max(im.size) > 4096 or min(im.size) < 32:
                raise ValueError("Use a PNG between 32 and 4096 pixels per side.")
            im.verify()
    elif data.get("sample") == "twin-signals":
        raw = TWIN_SIGNALS.read_bytes()
    return dict(kind="art", scale=scale, rotate=rotate, name=name), raw


def launch(data):
    global TASK
    RUNS.mkdir(exist_ok=True)
    with LOCK, (RUNS / ".encoding").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Another window is already preparing an image")
        if TASK and TASK[1].poll() is None:
            raise ValueError("An image is already being prepared")
        kind = data["kind"]
        settings = latest_profile()
        raw = None
        if kind == "rings":
            req = dict(kind=kind, name="First light")
        elif kind == "calibration":
            req = dict(kind=kind, name="Spiral reference")
            if settings:
                req.update(profile=settings["profile"])
        elif kind == "art":
            if not settings or settings.get("stage") != "measured":
                raise ValueError("Measure or import a spiral profile before encoding artwork.")
            req, raw = design(data)
            req.update(profile=settings["profile"])
        else:
            raise ValueError("Unknown job")
        folder = folder_for(
            datetime.now().strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(2) + "-" + kind
        )
        folder.mkdir()
        if raw is not None:
            (folder / "source.png").write_bytes(raw)
        (folder / "managed").touch()
        save(folder / "request.json", req)
        with (folder / "process.log").open("wb") as stream:
            proc = subprocess.Popen(
                [
                    "/usr/bin/caffeinate",
                    "-im",
                    sys.executable,
                    "-u",
                    "-m",
                    "holodisx.encoder",
                    str(folder),
                ],
                stdout=stream,
                stderr=subprocess.STDOUT,
                cwd=ROOT,
                start_new_session=True,
                pass_fds=(lock.fileno(),),
            )
        TASK = (folder.name, proc)
        return dict(id=folder.name)


def proof(data):
    req, raw = design(data)
    settings = latest_profile()
    a, b, n, poly = profile_values(settings["profile"] if settings else REFERENCE)
    angle = float(data.get("angle", 0))
    if not -180 <= angle <= 180:
        raise ValueError("Invalid angle")
    with PROOF_LOCK, tempfile.TemporaryDirectory(dir=RUNS) as tmp:
        src = KOI
        if raw:
            src = Path(tmp) / "source.png"
            src.write_bytes(raw)
        args = [
            sys.executable,
            "-m",
            "rayink",
            "preview",
            "--media",
            "bd-r",
            "--image",
            str(src),
            "--inner-outer",
            ",".join(map(str, (a, b, n, *poly))),
            "--fit-radius",
            str(b * req["scale"]),
            "--rotate",
            str(-req["rotate"] / 360),
            "--view-deg",
            str(angle),
            "--size",
            "720",
            "--workdir",
            str(RUNS / ".proof-palette"),
            "--color-blocks",
            "4",
            "--out",
            str(Path(tmp) / "sheet.png"),
        ]
        subprocess.run(
            args, check=True, timeout=120, cwd=ROOT / "vendor/rayink", stdout=subprocess.DEVNULL
        )
        return (Path(tmp) / "sheet.png").read_bytes()


def fit_scan(data):
    folder = folder_for(data["run"])
    m = checked_manifest(folder)
    if m["request"]["kind"] != "calibration":
        raise ValueError("Select a spiral reference image")
    polar = np.frombuffer(base64.b64decode(data["samples"], validate=True), dtype=np.uint8)
    if polar.size != ROWS * COLS:
        raise ValueError("Incomplete scan")
    return fit(polar.reshape(ROWS, COLS), m["request"].get("profile") or REFERENCE)


def store_profile(data):
    stage = data["stage"]
    if stage not in ("measured", "coarse"):
        raise ValueError("Invalid calibration stage")
    profile = normalize_profile(data["profile"])
    if profile == normalize_profile(REFERENCE) and stage == "measured":
        raise ValueError("The nominal 24–58 mm values are for calibration only.")
    with LOCK:
        save(PROFILE, dict(stage=stage, profile=profile))
    return dict(saved=True)


class Handler(BaseHTTPRequestHandler):
    def send(self, body, status=200, mime="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; base-uri 'none'; form-action 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def permitted(self, post=False):
        host = f"127.0.0.1:{self.server.server_port}"
        origin = self.headers.get("Origin")
        return self.headers.get("Host") == host and (
            not post
            or (
                (not origin or origin == f"http://{host}")
                and self.headers.get("X-PrismBurn") == "studio"
                and self.headers.get_content_type() == "application/json"
            )
        )

    def do_GET(self):
        if not self.permitted():
            return self.send({}, 403)
        path = urlsplit(self.path).path[1:]
        if path == "api/status":
            return self.send(status())
        f = FILES.get(path)
        parts = path.split("/")
        if (
            len(parts) == 3
            and parts[0] == "report"
            and VALID_ID.fullmatch(parts[1])
            and parts[2] in REPORTS
        ):
            f = folder_for(parts[1]) / parts[2]
        if f and f.is_file() and not f.is_symlink():
            mime = mimetypes.guess_type(str(f))[0] or "text/plain"
            if not mime.startswith("image"):
                mime += "; charset=utf-8"
            return self.send(f.read_bytes(), mime=mime)
        self.send({}, 404)

    def do_POST(self):
        if not self.permitted(True):
            return self.send({}, 403)
        try:
            n = int(self.headers.get("Content-Length", 0))
            if not 0 < n <= MAX_INPUT:
                raise ValueError("Input must be less than 32 MB")
            data = json.loads(self.rfile.read(n))
            if not isinstance(data, dict):
                raise ValueError("Expected JSON object")
            if self.path == "/api/proof":
                return self.send(proof(data), mime="image/png")
            handlers = {
                "/api/encode": launch,
                "/api/fit": fit_scan,
                "/api/profile": store_profile,
                "/api/probe": probe,
            }
            if self.path not in handlers:
                return self.send({}, 404)
            self.send(handlers[self.path](data))
        except (
            ValueError,
            TypeError,
            KeyError,
            OSError,
            OverflowError,
            Image.DecompressionBombError,
        ) as e:
            self.send(dict(error=str(e)), 400)
        except subprocess.SubprocessError:
            self.send(dict(error="Could not render the optical proof. Check the terminal log."), 500)

    def log_message(self, *args):
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=4188)
    ap.add_argument("--open", action="store_true")
    args = ap.parse_args()
    RUNS.mkdir(exist_ok=True)
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(
            f"PrismBurn is running at {url}\nKeep this window open. Press Control-C to stop the studio.",
            flush=True,
        )
        if args.open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
