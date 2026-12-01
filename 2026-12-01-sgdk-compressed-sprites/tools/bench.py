#!/usr/bin/env python3
"""Builds and runs the bench/ variants in mdspikes and writes results/bench.md and results/bench.json.

Per variant and phase (N beetles changing frame together every 8th loop, or 24 staggered):
  - cycles of a change loop vs a loop with no change (busy 68000 cycles of the whole game loop, which includes the
    VBlank handler where SGDK flushes the DMA queue: the CPU is stopped while a DMA from ROM/RAM runs)
  - late loops (took 2+ video frames) and dropped frames
  - DMA bytes per VBlank and whether the DMA ran past VBlank into the visible frame (last_dma_line)
  - VERIFY builds: ticks whose VRAM checksum differs from `preload` (the beetle showed the wrong tiles)

usage: bench.py [--frames 9000] [--only none,aplib] [--no-build]
"""
import argparse
import csv
import json
import statistics
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE.parent / "2026-11-29-sgdk-spike-profiler" / "tools"))
import sgdkspikes  # noqa: E402

sgdkhot = sgdkspikes.sgdkhot
VARIANTS = ["none", "fast", "aplib", "best", "preload"]
PHASES = [1, 2, 4, 8, 12, 16, 20, 24, "24s"]
FRAME = sgdkhot.FRAME
LAST = 240 * len(PHASES)  # ticks after this repeat the last phase; not counted


def syms(proj, names):
    out = {}
    for line in (proj / "out" / "symbol.txt").read_text().splitlines():
        p = line.split()
        if len(p) >= 3 and p[2] in names:
            out[p[2]] = int(p[0], 16) & 0xFFFF
    return out


def run(proj, frames, names):
    s = syms(proj, names)
    extra = []
    for n in names:
        extra += ["--ram", f"0x{s[n]:x}:{n}"]
    args = ["docker", "run", "--rm", "--network", "none", "--user", sgdkspikes.UID, "-v", f"{sgdkspikes.WORK}:/w",
            "-v", f"{proj}:/p", "-w", "/w", "gcc:14", "./mdspikes", "gpgx/genesis_plus_gx_libretro.so",
            "/p/out/rom.bin", "/p/out/symbol.txt", str(frames), "--from", "0", "--lines", "/p/out/lines.csv",
            "--loops", "/p/out/loops.csv", "--json", "/p/out/prof.json", "--csv", "/p/out/frames.csv", *extra]
    p = subprocess.run(args, capture_output=True, text=True, timeout=900)
    if p.returncode:
        sys.exit("mdspikes failed:\n" + p.stdout + p.stderr)
    with open(proj / "out" / "frames.csv") as f:
        rows = [{k: int(float(v)) for k, v in r.items()} for r in csv.DictReader(f)]
    return rows, sgdkspikes.read_loops(proj / "out" / "loops.csv")


def analyse(rows, loops):
    by_frame = {r["frame"]: r for r in rows}
    res = {}
    groups = defaultdict(lambda: dict(change=[], still=[], late=0, dropped=0, dma=[], spill=0, frames=0))
    for lp in loops:
        r = by_frame.get(lp["start"])
        if not r or r["tick"] == 0:
            continue
        t = r["tick"]
        if t > LAST:
            continue
        ph = (t - 1) // 240
        if (t - 1) % 240 < 16:   # skip the first two change events of a phase (allocation, warm-up)
            continue
        g = groups[ph]
        (g["change"] if r["changed"] else g["still"]).append(lp["busy"])
        if lp["frames"] >= 2:
            g["late"] += 1
            g["dropped"] += lp["frames"] - 1
    for r in rows:
        t = r["tick"]
        if t == 0 or t > LAST or (t - 1) % 240 < 16:
            continue
        g = groups[(t - 1) // 240]
        g["frames"] += 1
        if r["dma_vblank_bytes"] + r["dma_active_bytes"]:
            g["dma"].append(r["dma_vblank_bytes"] + r["dma_active_bytes"])
        if r["dma_active_bytes"]:
            g["spill"] += 1
    for ph, g in sorted(groups.items()):
        res[str(PHASES[ph])] = dict(
            change_loops=len(g["change"]), still_loops=len(g["still"]),
            change_mean=round(statistics.mean(g["change"])) if g["change"] else 0,
            change_max=max(g["change"]) if g["change"] else 0,
            still_mean=round(statistics.mean(g["still"])) if g["still"] else 0,
            late=g["late"], dropped=g["dropped"], frames=g["frames"],
            dma_max=max(g["dma"]) if g["dma"] else 0, dma_spill_frames=g["spill"])
    return res


def verify_sums(rows):
    out = {}
    for r in rows:
        if r["vtick"]:
            out[r["vtick"]] = r["vsum"]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", type=int, default=9000)
    ap.add_argument("--only")
    ap.add_argument("--no-build", action="store_true")
    a = ap.parse_args()
    names = a.only.split(",") if a.only else VARIANTS
    results = {}
    sums = {}
    for v in names:
        for verify in (False, True):
            proj = HERE / "bench" / (v + ("-verify" if verify else ""))
            if not a.no_build:
                sgdkhot.build(proj)
            if verify:
                rows, _ = run(proj, a.frames, ["tick", "vtick", "vsum"])
                sums[v] = verify_sums(rows)
            else:
                rows, loops = run(proj, a.frames, ["tick", "phase", "changed"])
                results[v] = analyse(rows, loops)
                print(v, json.dumps(results[v]["24"]), flush=True)
    ref = sums.get("preload")
    for v in names:
        if ref is None:
            break
        bad = defaultdict(int)
        seen = defaultdict(int)
        for t, s in sums[v].items():
            if t in ref and 1 < t <= LAST:
                ph = str(PHASES[(t - 1) // 240])
                seen[ph] += 1
                if s != ref[t]:
                    bad[ph] += 1
        for ph in results[v]:
            results[v][ph]["verify_ticks"] = seen.get(ph, 0)
            results[v][ph]["wrong_ticks"] = bad.get(ph, 0)
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    (out / "bench.json").write_text(json.dumps(results, indent=1))
    lines = []
    for v in names:
        lines.append(f"\n### {v}\n")
        lines.append("| Beetles changing | Change loop cycles (mean / max) | % of a frame (max) | Still loop | Late loops "
                     "| Dropped | DMA bytes max | Frames with DMA past VBlank | Wrong pictures (ticks) |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for ph, r in results[v].items():
            lines.append(f"| {ph} | {r['change_mean']:,} / {r['change_max']:,} | {100 * r['change_max'] / FRAME:.0f}% "
                         f"| {r['still_mean']:,} | {r['late']} | {r['dropped']} | {r['dma_max']:,} "
                         f"| {r['dma_spill_frames']} | {r.get('wrong_ticks', '-')} / {r.get('verify_ticks', '-')} |")
    (out / "bench.md").write_text("# Bench results (results/bench.json)\n" + "\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
