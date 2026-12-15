"""Interactive recording is deliberately separate from the local web service."""

import argparse
import fcntl
import hashlib
import os
import re
import sys
from datetime import datetime
from . import RUNS
from .drive import Mac, inspect, record, require_readback, transfer, identity
from .encoder import (
    check_report,
    load,
    save,
    FIRST_PSN,
    SECTORS,
    REFERENCE,
    profile_values,
    geometry_for,
    art,
    STRIP,
)

VALID_ID = re.compile(r"[a-zA-Z0-9_-]{1,70}")


def folder_for(name):
    if not VALID_ID.fullmatch(name) or (RUNS / name).is_symlink():
        raise ValueError("Invalid run name")
    return RUNS / name


def show_probe():
    try:
        with Mac() as dev:
            layout = inspect(dev)
            return dict(ready=True, message=f"{layout.name} · Blank BD-R · {layout.free:,} sectors")
    except (ValueError, OSError) as e:
        return dict(ready=False, message=str(e))


def checked_manifest(folder):
    manifest = load(folder / "manifest.json")
    req = load(folder / "request.json")
    job, gen, report = [load(folder / ("disc.img." + k + ".json")) for k in ("job", "gen", "verify")]
    if (
        manifest["version"] != 1
        or req != manifest["request"]
        or manifest["startLBA"] != 0
        or manifest["firstPSN"] != FIRST_PSN
        or manifest["sectors"] != job["clusters"] * 32
        or manifest["bytes"] != manifest["sectors"] * 2048
        or not re.fullmatch("[a-f0-9]{64}", manifest["sha256"])
    ):
        raise ValueError("Manifest mismatch")
    if req["kind"] == "art":
        if profile_values(req["profile"]) == profile_values(REFERENCE):
            raise ValueError("A calibrated profile is required for artwork")
    if req["kind"] not in ("rings", "calibration", "art"):
        raise ValueError("Unknown job kind")
    geo = geometry_for(req.get("profile") or REFERENCE)
    if job["geometry"] != geo:
        raise ValueError("Recording geometry does not match the saved profile")
    if req["kind"] == "rings" and job["clusters"] != art.clusters_for_radius(geo, STRIP):
        raise ValueError("Incomplete ring test")
    if req["kind"] != "rings" and manifest["sectors"] != SECTORS:
        raise ValueError("Incomplete full disc image")
    img = folder / "disc.img"
    if img.is_symlink() or not img.is_file() or img.stat().st_size != manifest["bytes"]:
        raise ValueError("Disc image missing or incorrect size")
    check_report(job, gen, report, manifest["bytes"])
    return manifest


def progress(action, count, total):
    print(f"\r{action}  {count / total:6.2%}   {count:,} / {total:,} sectors", end="", flush=True)


def ask_readback():
    print("Optional readback compares every written sector with the image after finalization.")
    print("Skipping saves time. Keep the image if you want to verify the disc later.")
    while True:
        answer = input("Read back the disc after writing? [Y/n] ").strip().casefold()
        if answer in ("", "y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Enter y or n, or press Return for yes.")


def perform(action, name, *, skip_readback=None):
    if skip_readback and action != "burn":
        raise ValueError("Only a burn can skip the post-write readback.")
    folder = folder_for(name)
    manifest = checked_manifest(folder)
    sectors = manifest["sectors"]
    print(f"\n{name}  ·  {manifest['request']['kind']}  ·  {sectors * 2048 / 1e9:.3f} GB")
    print("Checking SHA-256 against the simulated image…", flush=True)
    with (folder / "disc.img").open("rb") as fh:
        fcntl.flock(fh, fcntl.LOCK_SH | fcntl.LOCK_NB)
        if (
            os.fstat(fh.fileno()).st_size != manifest["bytes"]
            or hashlib.file_digest(fh, "sha256").hexdigest() != manifest["sha256"]
        ):
            raise ValueError("Checksum failed. Rebuild this image.")
        print(f"Verified {manifest['sha256']}\nLBA 0 · PSN 0x100000 · {sectors:,} sectors")
        if action == "check":
            return
        if action not in ("burn", "readback"):
            raise ValueError("Invalid operation")
        if action == "burn" and not sys.stdin.isatty():
            raise ValueError("Recording needs confirmation in an interactive Terminal.")
        with Mac() as dev:
            if action == "burn":
                layout = inspect(dev)
                drive = layout.name
                if skip_readback is None:
                    skip_readback = not ask_readback()

                def confirm(info, n):
                    print(f"\nWriter   {info.name}\nBlank single-layer BD-R, {info.free:,} sectors")
                    print(
                        "This permanently writes and finalizes ONE disc, including for a partial ring test."
                    )
                    print("The image is artwork-only and will not mount as a filesystem.")
                    if skip_readback:
                        print("No full readback. Keep the Mac on power and this window open through finalization.")
                    else:
                        print("Full readback selected. Keep the Mac on power through verification.")
                    phrase = "BURN " + manifest["sha256"][:6]
                    return (
                        input(f"Type {phrase} to proceed or press Return to cancel\n> ").strip()
                        == phrase
                    )

                if not record(dev, layout, fh, sectors, progress, confirm, readback=not skip_readback):
                    print("Cancelled. No data written.")
                    return
            else:
                drive = identity(dev)
                require_readback(dev, sectors)
                transfer(dev, fh, sectors, False, progress)
        stamp = datetime.now().astimezone()
        if skip_readback:
            # Studio uses readback-*.json as proof of a byte-for-byte comparison.
            save(
                folder / stamp.strftime("burn-%Y%m%d-%H%M%S.json"),
                dict(
                    drive=drive, operation=action, imageSha256=manifest["sha256"],
                    sectors=sectors, finalized=stamp.isoformat(), readback="skipped",
                ),
            )
            print("Finalized without readback. Inspect the data side under a small white LED.")
            print(f"To verify later, run .venv/bin/python -m holodisx.record readback {name}")
            return
        save(
            folder / stamp.strftime("readback-%Y%m%d-%H%M%S.json"),
            dict(
                drive=drive,
                operation=action,
                sha256=manifest["sha256"],
                sectors=sectors,
                verified=stamp.isoformat(),
            ),
        )
        print("\nByte-for-byte readback passed. Inspect the data side under a small white LED.")


def choose():
    choices = []
    print("PrismBurn   /   Simulated images\n")
    if not RUNS.is_dir():
        raise ValueError("Build an image in PrismBurn first.")
    for p in sorted(RUNS.iterdir()):
        if not VALID_ID.fullmatch(p.name) or p.is_symlink() or not (p / "manifest.json").exists():
            continue
        try:
            m = checked_manifest(p)
        except (ValueError, OSError, KeyError):
            continue
        choices.append(p.name)
        name = "".join(c for c in m["request"]["name"] if c.isprintable())
        print(f"  {len(choices)}   {name}   {m['bytes'] / 1e9:.2f} GB   ({p.name})")
    if not choices:
        raise ValueError("No verified images available yet.")
    val = input("\nChoose a number, or press Return to quit  ").strip()
    if not val:
        return None
    if not val.isdigit() or not 1 <= int(val) <= len(choices):
        raise ValueError("Invalid selection")
    return choices[int(val) - 1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["probe", "check", "burn", "readback"])
    ap.add_argument("run", nargs="?")
    options = ap.add_mutually_exclusive_group()
    options.add_argument("--skip-readback", action="store_true", default=None,
                         help="Skip the optional comparison after finalization (burn only)")
    options.add_argument("--readback", dest="skip_readback", action="store_false", default=None,
                         help="Select full comparison without the readback question (burn only)")
    args = ap.parse_args()
    if args.skip_readback is not None and args.action != "burn":
        ap.error("--readback and --skip-readback apply only to burn")
    if args.action == "probe":
        result = show_probe()
        print(result["message"])
        return 0 if result["ready"] else 1
    name = args.run or choose()
    if name:
        perform(args.action, name, skip_readback=args.skip_readback)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, EOFError, KeyboardInterrupt) as e:
        sys.exit(
            f"\nStopped. {e}\nIf writing began, do not try to write this disc again. Use readback for a closed disc."
        )
