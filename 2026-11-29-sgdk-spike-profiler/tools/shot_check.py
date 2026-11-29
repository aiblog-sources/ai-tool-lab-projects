#!/usr/bin/env python3
"""Does a fix still draw the same picture? For the original scene and every fix that built, take the video frame at
the end of which `tick` first reached 200, 500, 800 and 1000 (from its frames.csv) and compare what is in video
memory (all 64 KB of VRAM: tiles and tilemaps) at the end of that frame. The ticks sit away from the jobs' own
ticks, so work spread over a few frames has finished by then. The screenshots are compared too, but the scenes
write tiles while the frame is displayed, so a faster loop changes which half of a frame shows the new positions:
a pixel difference there is a hint, the VRAM comparison is the check.

Writes shots.json next to each result (round 1: shots, round 2: shots2) and prints a table.
usage: shot_check.py [--workers 2]
"""
import argparse
import csv
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fix_spikes as fx  # noqa: E402

TICKS = fx.TICKS


def frames_for_ticks(proj):
    out = {}
    with open(proj / "out" / "frames.csv") as f:
        for r in csv.DictReader(f):
            t = int(r["tick"])
            for T in TICKS:
                if t == T and T not in out:
                    out[T] = int(r["frame"])
    return out


def shots(proj, tag):
    fr = frames_for_ticks(proj)
    syms, extra = fx.ram_args(proj / "out" / "symbol.txt")
    args = ["docker", "run", "--rm", "--network", "none", "--user", fx.sgdkspikes.UID, "-v",
            f"{fx.sgdkspikes.WORK}:/w", "-v", f"{proj}:/p", "-w", "/w", "gcc:14", "./mdspikes",
            "gpgx/genesis_plus_gx_libretro.so", "/p/out/rom.bin", "/p/out/symbol.txt", str(fx.FRAMES)]
    for T, f in fr.items():
        args += ["--shot", f"{f}:/p/out/shot-{T}.ppm", "--vram", f"{f}:/p/out/vram-{T}.bin"]
    subprocess.run(args, capture_output=True, text=True, timeout=900, check=True)
    return {T: ((proj / "out" / f"shot-{T}.ppm").read_bytes(), (proj / "out" / f"vram-{T}.bin").read_bytes())
            for T in fr}


def pixels(b):
    # P6\nW H\n255\n then RGB
    parts = b.split(b"\n", 3)
    w, h = map(int, parts[1].split())
    return w, h, parts[3]


def diff(a, b):
    wa, ha, pa = pixels(a)
    wb, hb, pb = pixels(b)
    if (wa, ha) != (wb, hb):
        return 1.0
    n = wa * ha
    return sum(1 for k in range(n) if pa[3 * k:3 * k + 3] != pb[3 * k:3 * k + 3]) / n


BASE = {}


def base_shots(scene):
    if scene not in BASE:
        BASE[scene] = shots(fx.SCENES / scene, scene)
    return BASE[scene]


def one(item):
    path, rnd = item
    r = json.loads(path.read_text())
    key = "shots" if rnd == 1 else "shots2"
    dest = path.parent / f"{key}.json"
    if dest.exists():
        return json.loads(dest.read_text())
    if not r.get("builds") or "late" not in r:
        return None
    proj = fx.WORK / (r["tag"] + ("" if rnd == 1 else "-r2"))
    mine = shots(proj, r["tag"])
    base = base_shots(r["scene"])
    res = dict(tag=r["tag"], round=rnd,
               pixel_diff={T: (round(diff(mine[T][0], base[T][0]), 4) if T in mine and T in base else None)
                           for T in TICKS},
               vram_diff_bytes={T: (sum(a != b for a, b in zip(mine[T][1], base[T][1])) if T in mine and T in base
                                    else None) for T in TICKS})
    res["identical"] = all(v == 0 for v in res["vram_diff_bytes"].values())
    # what kind of difference: only the tile priority bit (bit 15 of a tilemap word) or anything else
    kinds = set()
    for T in TICKS:
        if T in mine and T in base:
            x, y = mine[T][1], base[T][1]
            for o in range(0, len(x), 2):
                d = (x[o] | x[o + 1] << 8) ^ (y[o] | y[o + 1] << 8)
                if d:
                    kinds.add("priority bit" if d == 0x8000 else "other")
    res["vram_kind"] = "same" if not kinds else "priority bit only" if kinds == {"priority bit"} else "other"
    dest.write_text(json.dumps(res, indent=1))
    print(res, flush=True)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    # make sure the baseline frames.csv files carry the tick column
    for scene in json.loads((fx.SCENES / "truth.json").read_text()):
        fx.run_profile(fx.SCENES / scene)
        base_shots(scene)
    items = [(p, 1) for p in sorted(fx.OUT.glob("*/*/result.json"))]
    items += [(p, 2) for p in sorted(fx.OUT.glob("*/*/result2.json"))]
    with ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(one, items))


if __name__ == "__main__":
    main()
