#!/usr/bin/env python3
"""Screenshots for the write-up: demo/demo_<vis> (one 64x32 sprite half outside each screen edge) built against the
stock and the fixed SGDK library, frame 150, saved as results/shots/<vis>-<lib>.png (320x224, no scaling)."""
import subprocess
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench  # noqa: E402

out = HERE / "results" / "shots"
out.mkdir(parents=True, exist_ok=True)
for vis in ("default", "auto"):
    for lib in ("stock", "fixed"):
        proj = HERE / "demo" / f"demo_{vis}"
        bench.build(proj, lib)
        subprocess.run(["docker", "run", "--rm", "--network", "none", "--user", bench.sgdkspikes.UID, "-v",
                        f"{bench.sgdkspikes.WORK}:/w", "-v", f"{proj}:/p", "-w", "/w", "gcc:14", "./mdspikes",
                        "gpgx/genesis_plus_gx_libretro.so", "/p/out/rom.bin", "/p/out/symbol.txt", "200",
                        "--shot", "150:/p/out/shot.ppm"], check=True, capture_output=True)
        Image.open(proj / "out" / "shot.ppm").convert("RGB").save(out / f"{vis}-{lib}.png", optimize=True)
        print(out / f"{vis}-{lib}.png")
