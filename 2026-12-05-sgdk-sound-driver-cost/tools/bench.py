#!/usr/bin/env python3
"""Builds every roms/<name>/ project with the SGDK image, runs it in mdspikes-wav (Genesis Plus GX) and writes
results/bench.json.

Per condition, over the frames after warm-up (first WARM game loops) and leaving out the frame after each
64-frame statistics call:
  - spin: spin-loop iterations per frame (mean, min, max). One iteration is 44 68000 cycles
    (addq.l 8 + movea.l abs.l 20 + cmpa.l 6 + bne taken 10, checked in the disassembly).
  - lost: cycles per frame the game no longer has, (spin_none - spin) * 44, and that as % of an NTSC frame.
  - fns: 68000 cycles per frame by function from --fncsv (the driver's interrupt work, bus requests, DMA),
    only functions that are not the spin loop itself (main).
  - stats: the driver's own numbers read by the ROM (XGM2 Z80 load %, DMA wait, PCM rate, missed frames).
  - audio: RMS level of the run's audio per second (from --wav), to check that music and samples really play.

usage: bench.py [--only a,b] [--no-build] [--frames 1500] [--lib stock|rebuilt|nohalt]
"""
import argparse
import csv
import json
import math
import os
import statistics
import struct
import subprocess
import sys
import wave
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE / "tools"))
import gen_roms  # noqa: E402

IMG = "ghcr.io/stephane-d/sgdk:latest"
WORK = Path(os.environ.get("WORK", Path.home() / ".cache" / "mdprof"))
UID = f"{os.getuid()}:{os.getgid()}"
RAM = ["tick", "spin_hi", "spin_lo", "st_load", "st_dmawait", "st_rate", "st_missed", "st_playing", "st_elapsed"]
CYC_PER_SPIN = 44
NTSC_FRAME = 128005          # 68000 cycles per NTSC frame as Genesis Plus GX counts them (frame_cycles column)
WARM = 120


def build(proj, lib):
    """lib: stock = the image's own libmd.a; rebuilt / nohalt = sgdk/<lib> from tools/build_sgdk.sh"""
    mount = [] if lib == "stock" else ["-v", f"{HERE / 'sgdk' / lib}:/sgdk"]
    if (proj / "out").exists():
        subprocess.run(["rm", "-rf", str(proj / "out")], check=True)
    p = subprocess.run(["docker", "run", "--rm", "--network", "none", "--user", UID, *mount, "-v", f"{proj}:/src", IMG],
                       capture_output=True, text=True, timeout=600)
    if not (proj / "out" / "rom.bin").exists():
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
        if n in s:
            extra += ["--ram", f"0x{s[n]:x}:{n}"]
    args = ["docker", "run", "--rm", "--network", "none", "--user", UID, "-v", f"{WORK}:/w", "-v", f"{proj}:/p",
            "-w", "/w", "gcc:14", "./mdspikes-wav", "gpgx/genesis_plus_gx_libretro.so", "/p/out/rom.bin",
            "/p/out/symbol.txt", str(frames), "--from", "0", "--csv", "/p/out/frames.csv", "--fncsv",
            "/p/out/fn.csv", "--json", "/p/out/prof.json", "--wav", "/p/out/run.wav",
            "--shot", f"{frames - 1}:/p/out/last.ppm", *extra]
    p = subprocess.run(args, capture_output=True, text=True, timeout=900)
    if p.returncode:
        sys.exit("mdspikes-wav failed:\n" + p.stdout + p.stderr)
    with open(proj / "out" / "frames.csv") as f:
        rows = [{k: int(float(v)) for k, v in r.items()} for r in csv.DictReader(f)]
    return rows


def audio_rms(path):
    """RMS (of full scale) per second of the run's audio, both channels mixed"""
    with wave.open(str(path)) as w:
        rate = w.getframerate()
        raw = w.readframes(w.getnframes())
    vals = struct.unpack(f"<{len(raw) // 2}h", raw)
    out = []
    step = rate * 2
    for i in range(0, len(vals) - step + 1, step):
        chunk = vals[i:i + step]
        out.append(round(math.sqrt(sum(v * v for v in chunk) / len(chunk)) / 32768, 4))
    return rate, out


def analyse(proj, rows):
    seen = {}
    for r in rows:
        t = r["tick"]
        if t and t not in seen:
            seen[t] = r
    spins, stats = [], []
    good_frames = set()
    for t, r in sorted(seen.items()):
        if t <= WARM or (t - 1) % 64 == 0:
            continue
        spins.append((r["spin_hi"] << 16) | r["spin_lo"])
        good_frames.add(r["frame"])
    for t, r in sorted(seen.items()):
        if t > WARM and t % 64 == 1:  # stats written at tick % 64 == 0, visible from the next sample on
            stats.append({k: r.get(k, 0) for k in RAM[3:]})
    fn = defaultdict(int)
    with open(proj / "out" / "fn.csv") as f:
        for line in f:
            p = line.strip().split(",")
            if len(p) == 3 and p[0].isdigit() and int(p[0]) in good_frames and not p[1].startswith("main"):
                fn[p[1]] += int(p[2])
    n = len(good_frames)
    fns = {k: round(v / n) for k, v in sorted(fn.items(), key=lambda x: -x[1]) if v / n >= 5}
    rate, rms = audio_rms(proj / "out" / "run.wav")
    return dict(frames=len(spins), spin_mean=round(statistics.mean(spins), 1), spin_min=min(spins),
                spin_max=max(spins), fns=fns, stats=stats, audio_rate=rate, audio_rms=rms,
                frame_cycles=round(statistics.mean(r["frame_cycles"] for r in rows if r["frame"] in good_frames)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--no-build", action="store_true")
    ap.add_argument("--frames", type=int, default=1500)
    ap.add_argument("--lib", default="stock", choices=["stock", "rebuilt", "nohalt"])
    a = ap.parse_args()
    names = a.only.split(",") if a.only else list(gen_roms.CONDITIONS)
    out = HERE / "results" / ("bench.json" if a.lib == "stock" else f"bench_{a.lib}.json")
    results = json.loads(out.read_text()) if out.exists() and a.only else {}
    for name in names:
        proj = HERE / "roms" / name
        if not a.no_build:
            build(proj, a.lib)
        rows = run(proj, a.frames)
        r = analyse(proj, rows)
        r["condition"] = dict(zip(("driver", "music", "pcm", "dma_bytes", "force_delay"), gen_roms.CONDITIONS[name]))
        results[name] = r
        top = ", ".join(f"{k} {v}" for k, v in list(r["fns"].items())[:4])
        print(f"{name}: spin {r['spin_mean']} ({r['spin_min']}-{r['spin_max']}), {r['frames']} frames, "
              f"audio rms {statistics.mean(r['audio_rms'][2:]) if len(r['audio_rms']) > 2 else 0:.4f}, "
              f"stats {r['stats'][-1] if r['stats'] else '-'}; fns {top}", flush=True)
    base = results.get("none", {}).get("spin_mean")
    if base:
        for r in results.values():
            lost = (base - r["spin_mean"]) * CYC_PER_SPIN
            r["lost_cycles"] = round(lost)
            r["lost_pct_frame"] = round(100 * lost / NTSC_FRAME, 2)
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
