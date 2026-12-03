#!/usr/bin/env python3
"""Edge runs: which visibility modes show a sprite that is half outside the screen, per side, per SGDK library.

For every edges/<condition>/ ROM (4 still sprites, each half outside one edge; see gen_bench.py) and library
(stock = the image's libmd.a, fixed = sgdk/fixed from tools/build_sgdk.sh): build, run 200 frames in mdspikes,
read how many entries SPR_update put in the sprite table (vdpused) and count the lit pixels of a screenshot at
frame 150. A fully shown set of half-visible sprites lights 4 * (w * h / 2) pixels (the art has no transparent or
black pixels; the backdrop is black).

usage: edges.py [--libs stock,fixed]
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench  # noqa: E402
import gen_bench  # noqa: E402


def run(proj):
    s = bench.syms(proj, ["vdpused", "tick"])
    args = ["docker", "run", "--rm", "--network", "none", "--user", bench.sgdkspikes.UID, "-v",
            f"{bench.sgdkspikes.WORK}:/w", "-v", f"{proj}:/p", "-w", "/w", "gcc:14", "./mdspikes",
            "gpgx/genesis_plus_gx_libretro.so", "/p/out/rom.bin", "/p/out/symbol.txt", "200", "--csv",
            "/p/out/frames.csv", "--shot", "150:/p/out/shot.ppm", "--ram", f"0x{s['vdpused']:x}:vdpused"]
    p = subprocess.run(args, capture_output=True, text=True, timeout=600)
    if p.returncode:
        sys.exit(p.stdout + p.stderr)
    last = (proj / "out" / "frames.csv").read_text().splitlines()[150].split(",")
    img = Image.open(proj / "out" / "shot.ppm").convert("RGB")
    lit = sum(1 for px in img.getdata() if px != (0, 0, 0))
    return int(last[-1]), lit


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--libs", default="stock,fixed")
    a = ap.parse_args()
    out = {}
    for lib in a.libs.split(","):
        for name, (w, h, side, vis, _) in gen_bench.EDGES.items():
            proj = HERE / "edges" / name
            bench.build(proj, lib)
            vdp, lit = run(proj)
            full = 4 * w * h // 2
            out[f"{lib}/{name}"] = dict(lib=lib, w=w, h=h, side=side, vis=vis, sat_entries=vdp, lit=lit, full=full)
            print(f"{lib:6} {name:24} sat {vdp:2}  lit {lit:5} of {full}", flush=True)
    (HERE / "results" / "edges.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
