#!/usr/bin/env python3
"""Builds and runs every bench/<condition>/ ROM in mdspikes and writes results/bench.json and results/bench.md.

Per condition and phase (N sprites active), over the game loops of the phase (the first SKIP loops of a phase are
skipped: they include SPR_addSprite and the first tile uploads):
  - update: cycles charged to the `SPR_update();` line (the call and everything it calls)
  - setters: cycles charged to the SPR_setPosition / SPR_setDepth lines (the per-sprite calls in the game loop)
  - loop: busy 68000 cycles of the whole game loop (game code + SGDK + the VBlank handler)
  - late: loops that took 2+ video frames
Cycles come from Genesis Plus GX (68000 cycles as the core counts them; one NTSC frame is 128,005).

usage: bench.py [--only a,b] [--no-build] [--frames 1500]
"""
import argparse
import json
import statistics
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE.parent / "2026-11-29-sgdk-spike-profiler" / "tools"))
import sgdkspikes  # noqa: E402
import gen_bench  # noqa: E402

sgdkhot = sgdkspikes.sgdkhot
FRAME = sgdkhot.FRAME
SKIP = 10
RAM = ["tick", "phase", "active", "numsprite", "vdpused", "failed"]
LINES = {"update": "SPR_update();", "setpos": "SPR_setPosition(spr[i]", "setdepth": "SPR_setDepth(spr[i]",
         "manual": "const bool on ="}
IMG = "ghcr.io/stephane-d/sgdk:latest"


def build(proj, lib):
    """lib: stock = the image's own libmd.a; rebuilt / fixed = sgdk/<lib> from tools/build_sgdk.sh"""
    mount = [] if lib == "stock" else ["-v", f"{HERE / 'sgdk' / lib}:/sgdk"]
    if (proj / "out").exists():
        subprocess.run(["rm", "-rf", str(proj / "out")], check=True)
    p = subprocess.run(["docker", "run", "--rm", "--network", "none", "--user", sgdkspikes.UID, "-e", "EXTRA_FLAGS=-g",
                        *mount, "-v", f"{proj}:/src", IMG], capture_output=True, text=True, timeout=600)
    if not (proj / "out" / "rom.out").exists():
        sys.exit("build failed:\n" + (p.stdout + p.stderr)[-3000:])


def syms(proj, names):
    out = {}
    for line in (proj / "out" / "symbol.txt").read_text().splitlines():
        p = line.split()
        if len(p) >= 3 and p[2] in names:
            out[p[2]] = int(p[0], 16) & 0xFFFF
    return out


def run(proj, frames):
    s = syms(proj, RAM)
    extra = []
    for n in RAM:
        extra += ["--ram", f"0x{s[n]:x}:{n}"]
    args = ["docker", "run", "--rm", "--network", "none", "--user", sgdkspikes.UID, "-v", f"{sgdkspikes.WORK}:/w",
            "-v", f"{proj}:/p", "-w", "/w", "gcc:14", "./mdspikes", "gpgx/genesis_plus_gx_libretro.so",
            "/p/out/rom.bin", "/p/out/symbol.txt", str(frames), "--from", "0", "--lines", "/p/out/lines.csv",
            "--loops", "/p/out/loops.csv", "--json", "/p/out/prof.json", "--csv", "/p/out/frames.csv", *extra]
    p = subprocess.run(args, capture_output=True, text=True, timeout=900)
    if p.returncode:
        sys.exit("mdspikes failed:\n" + p.stdout + p.stderr)
    import csv
    with open(proj / "out" / "frames.csv") as f:
        rows = [{k: int(float(v)) for k, v in r.items()} for r in csv.DictReader(f)]
    return rows, sgdkspikes.read_loops(proj / "out" / "loops.csv")


def line_numbers(proj):
    src = (proj / "src" / "main.c").read_text().splitlines()
    out = {}
    for key, text in LINES.items():
        for i, l in enumerate(src, 1):
            if text in l:
                out[i] = key
    return out


def analyse(proj, rows, loops, phases):
    lines = line_numbers(proj)
    sites = {s[0] for lp in loops for s in lp["sites"] if s[0]}
    loc = sgdkhot.addr2line(proj, sites)
    by_frame = {r["frame"]: r for r in rows}
    g = defaultdict(lambda: defaultdict(list))
    meta = {}
    for lp in loops:
        r = by_frame.get(lp["start"])
        if not r or r["tick"] == 0:
            continue
        t = r["tick"]
        ph = (t - 1) // gen_bench.PHASE_LEN
        if ph >= len(phases) or (t - 1) % gen_bench.PHASE_LEN < SKIP:
            continue
        acc = defaultdict(int)
        for site, callee, cyc, n in lp["sites"]:
            where = loc.get(site) if site else None
            if where and where[1] == "src/main.c" and where[2] in lines:
                acc[lines[where[2]]] += cyc
        d = g[ph]
        d["update"].append(acc["update"])
        d["setpos"].append(acc["setpos"])
        d["setdepth"].append(acc["setdepth"])
        d["manual"].append(acc["manual"])
        d["loop"].append(lp["busy"])
        d["late"].append(1 if lp["frames"] >= 2 else 0)
        meta[ph] = dict(active=r["active"], failed=r["failed"], vdpused=r["vdpused"], numsprite=r["numsprite"] - 65536
                        if r["numsprite"] > 32767 else r["numsprite"])
    res = {}
    for ph, d in sorted(g.items()):
        n = phases[ph]
        res[str(n)] = dict(
            loops=len(d["loop"]), active=meta[ph]["active"], vdp_sprites=meta[ph]["vdpused"],
            numsprite=meta[ph]["numsprite"], failed=meta[ph]["failed"],
            update_mean=round(statistics.mean(d["update"])), update_min=min(d["update"]),
            update_max=max(d["update"]),
            setpos_mean=round(statistics.mean(d["setpos"])), setdepth_mean=round(statistics.mean(d["setdepth"])),
            manual_mean=round(statistics.mean(d["manual"])),
            loop_mean=round(statistics.mean(d["loop"])), loop_max=max(d["loop"]), late=sum(d["late"]))
    return res


def fit(points):
    """least squares a + b*n over (n, cycles) points with n > 0"""
    pts = [(n, c) for n, c in points if n > 0]
    mx = statistics.mean(n for n, _ in pts)
    my = statistics.mean(c for _, c in pts)
    b = sum((n - mx) * (c - my) for n, c in pts) / sum((n - mx) ** 2 for n, _ in pts)
    return my - b * mx, b


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--no-build", action="store_true")
    ap.add_argument("--frames", type=int, default=1500)
    ap.add_argument("--lib", default="stock", choices=["stock", "rebuilt", "fixed"])
    a = ap.parse_args()
    names = a.only.split(",") if a.only else list(gen_bench.CONDITIONS)
    out = HERE / "results" / f"bench_{a.lib}.json"
    results = json.loads(out.read_text()) if out.exists() and a.only else {}
    for name in names:
        w, h, mode, vis, phases = gen_bench.CONDITIONS[name]
        proj = HERE / "bench" / name
        if not a.no_build:
            build(proj, a.lib)
        rows, loops = run(proj, a.frames)
        r = analyse(proj, rows, loops, phases)
        ia, ib = fit([(int(k), v["update_mean"]) for k, v in r.items()])
        results[name] = dict(w=w, h=h, mode=mode, vis=vis, phases=r, fit_update=dict(base=round(ia), per_sprite=round(ib, 1)))
        last = r[str(phases[-1])]
        print(f"{name}: update {r['0']['update_mean']} at 0, {last['update_mean']} at {phases[-1]} "
              f"(fit {ia:.0f} + {ib:.1f}/sprite), setpos {last['setpos_mean']}, setdepth {last['setdepth_mean']}, manual {last['manual_mean']}, "
              f"loop {last['loop_mean']}, late {last['late']}, vdp {last['vdp_sprites']}, "
              f"numSprite {last['numsprite']}, failed {last['failed']}", flush=True)
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
