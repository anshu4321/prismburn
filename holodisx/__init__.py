"""PrismBurn · local single-layer BD-R diffraction studio."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "vendor" / "rayink"
RUNS = ROOT / "runs"
KOI = ROOT / "web" / "after-the-rain.png"
TWIN_SIGNALS = ROOT / "docs" / "daft-punk.png"
sys.path.insert(0, str(VENDOR))
