#!/usr/bin/env python3
"""sgdkspikes: which lines of an SGDK game make the late game loops late (slowdown spikes, not averages).

1. builds the project with the SGDK Docker image and EXTRA_FLAGS=-g (as sgdkhot does; the ROM is byte-identical)
2. runs it headless in mdspikes (Genesis Plus GX + the mdlines shadow call stack, charged per game loop)
3. maps every call site to a C line of the game (addr2line -i, same rules as sgdkhot)
4. splits the loops into on-time (next loop started one frame later) and late (two or more frames: the screen
   showed the same picture twice), and ranks lines by how much more they cost in the late loops

When no loop is late, the "spike" set is the busiest 5% of loops instead (how close the worst loops come to the
budget, and what is in them), and the report says so.

usage: sgdkspikes.py PROJECT [--frames 1260] [--from 60] [--input F-T:BTN ...] [--no-build] [--json out.json]
                             [--top 8]
Needs Docker, the SGDK image and mdspikes (profiler/build.sh).
"""
import argparse
import json
import os
import statistics
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE.parent / "2026-11-25-sgdk-line-profiler" / "tools"))
import sgdkhot  # noqa: E402  build(), addr2line()

WORK = sgdkhot.WORK
UID = sgdkhot.UID
FRAME = sgdkhot.FRAME
NOLINE = ("[no game line]", 0)


def profile(proj, frames, start, inputs):
    args = ["docker", "run", "--rm", "--network", "none", "--user", UID, "-v", f"{WORK}:/w", "-v", f"{proj}:/p",
            "-w", "/w", "gcc:14", "./mdspikes", "gpgx/genesis_plus_gx_libretro.so", "/p/out/rom.bin",
            "/p/out/symbol.txt", str(frames), "--from", str(start), "--lines", "/p/out/lines.csv",
            "--loops", "/p/out/loops.csv", "--json", "/p/out/prof.json", "--csv", "/p/out/frames.csv"]
    for i in inputs:
        args += ["--input", i]
    p = subprocess.run(args, capture_output=True, text=True, timeout=900)
    if p.returncode:
        sys.exit("mdspikes failed:\n" + p.stdout + p.stderr)
    return p.stdout


def read_loops(path):
    loops = []
    with open(path) as f:
        for row in f:
            r = row.rstrip("\n").split(",")
            if r[0] == "L":
                loops.append(dict(id=int(r[1]), start=int(r[2]), frames=int(r[3]), busy=int(r[4]), sites=[]))
            elif r[0] == "S":
                loops[-1]["sites"].append((int(r[2], 16), r[3], int(r[4]), int(r[5])))
    return loops


def analyse(proj, loops, spike_share=0.05):
    sites = {s[0] for lp in loops for s in lp["sites"] if s[0]}
    loc = sgdkhot.addr2line(proj, sites)
    # per loop: line -> cycles, and line -> {callee: [cycles, calls]}
    for lp in loops:
        lines = defaultdict(int)
        calls = defaultdict(lambda: defaultdict(lambda: [0, 0]))
        for site, callee, cyc, n in lp["sites"]:
            where = loc.get(site) if site else None
            key = (where[1], where[2]) if where else NOLINE
            lines[key] += cyc
            c = calls[key][callee or "(own code)"]
            c[0] += cyc
            c[1] += n
        lp["lines"] = dict(lines)
        lp["calls"] = {k: dict(v) for k, v in calls.items()}
        del lp["sites"]
    late = [lp for lp in loops if lp["frames"] >= 2]
    ontime = [lp for lp in loops if lp["frames"] == 1]
    mode = "late"
    spikes = late
    rest = ontime
    if not late:
        mode = "busiest"
        k = max(1, round(spike_share * len(loops)))
        order = sorted(loops, key=lambda lp: -lp["busy"])
        spikes, rest = order[:k], order[k:]
    all_lines = {k for lp in loops for k in lp["lines"]}

    def mean(ls, key):
        return sum(lp["lines"].get(key, 0) for lp in ls) / len(ls) if ls else 0.0

    def share(ls, key):
        return sum(1 for lp in ls if lp["lines"].get(key, 0) > 0) / len(ls) if ls else 0.0

    rows = []
    for key in all_lines:
        rows.append(dict(file=key[0], line=key[1], mean_all=mean(loops, key), mean_spike=mean(spikes, key),
                         mean_rest=mean(rest, key), runs_spike=share(spikes, key), runs_rest=share(rest, key)))
    for r in rows:
        r["extra"] = r["mean_spike"] - r["mean_rest"]
    busy = sorted(lp["busy"] for lp in loops)

    def pct(p):
        return busy[min(len(busy) - 1, int(p / 100 * len(busy)))] if busy else 0

    return dict(loops=len(loops), late=len(late), dropped=sum(lp["frames"] - 1 for lp in loops), mode=mode,
                spike_n=len(spikes), rest_n=len(rest),
                busy=dict(p50=pct(50), p90=pct(90), p99=pct(99), max=busy[-1] if busy else 0,
                          mean=statistics.mean(busy) if busy else 0),
                by_extra=sorted(rows, key=lambda r: -r["extra"]), by_mean=sorted(rows, key=lambda r: -r["mean_all"]),
                worst=sorted(loops, key=lambda lp: -lp["busy"])[:5])


def fmt(n):
    return f"{n:,.0f}"


def report(a, proj, top):
    src = {}

    def code(f, l):
        if f.startswith("src/") and f not in src:
            p = proj / f
            src[f] = p.read_text(errors="replace").splitlines() if p.exists() else []
        t = src.get(f, [])
        return t[l - 1].strip()[:58] if 0 < l <= len(t) else ""

    out = []
    w = out.append
    b = a["busy"]
    w("== Game loops (sgdkspikes: mdspikes, one record per game loop) ==")
    w(f"{a['loops']:,} loops; {a['late']:,} late (took 2+ video frames), {a['dropped']:,} dropped frames")
    w(f"busy cycles per loop: median {fmt(b['p50'])} ({100 * b['p50'] / FRAME:.0f}% of a frame), p90 {fmt(b['p90'])}, "
      f"p99 {fmt(b['p99'])}, max {fmt(b['max'])} ({100 * b['max'] / FRAME:.0f}%); budget {FRAME:,}")
    w("")
    if a["mode"] == "late":
        w(f"== Lines that make loops late: mean cycles in the {a['spike_n']} late loops minus the {a['rest_n']} on-time ones ==")
    else:
        w(f"== No late loops. Lines that make the busiest {a['spike_n']} loops ({a['spike_n'] * 100 // max(1, a['loops'])}%) "
          f"busy: mean there minus the other {a['rest_n']} ==")
    w(f"{'extra':>9} {'in spikes':>10} {'elsewhere':>10}  ran in spikes / elsewhere  line")
    for r in a["by_extra"][:top]:
        if r["extra"] < 64:
            break
        w(f"{fmt(r['extra']):>9} {fmt(r['mean_spike']):>10} {fmt(r['mean_rest']):>10}  "
          f"{100 * r['runs_spike']:5.0f}% / {100 * r['runs_rest']:3.0f}%        {r['file']}:{r['line']}  "
          f"{code(r['file'], r['line'])}")
    w("")
    w("== Same lines on a whole-run average (what a plain profile ranks first) ==")
    for i, r in enumerate(a["by_mean"][:top]):
        w(f"{i + 1:>2}. {fmt(r['mean_all']):>8} /loop  {r['file']}:{r['line']}  {code(r['file'], r['line'])}")
    w("")
    w("== Busiest loops ==")
    for lp in a["worst"]:
        w(f"loop {lp['id']} (frame {lp['start']}): {fmt(lp['busy'])} busy cycles "
          f"({100 * lp['busy'] / FRAME:.0f}% of a frame), {lp['frames']} frame(s)")
        for key, cyc in sorted(lp["lines"].items(), key=lambda kv: -kv[1])[:4]:
            name, (cc, calls) = max(lp["calls"][key].items(), key=lambda kv: kv[1][0])
            extra = f", mostly {name} x{calls}" if name != "(own code)" and calls else ""
            w(f"    {fmt(cyc):>8}  {key[0]}:{key[1]}  {code(*key)}{extra}")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--frames", type=int, default=1260)
    ap.add_argument("--from", dest="start", type=int, default=60)
    ap.add_argument("--input", action="append", default=[])
    ap.add_argument("--no-build", action="store_true")
    ap.add_argument("--json")
    ap.add_argument("--top", type=int, default=8)
    a = ap.parse_args()
    proj = Path(a.project).resolve()
    if not a.no_build:
        sgdkhot.build(proj)
    prof = profile(proj, a.frames, a.start, a.input)
    res = analyse(proj, read_loops(proj / "out" / "loops.csv"))
    print(report(res, proj, a.top))
    if a.json:
        res["mdspikes"] = json.loads((proj / "out" / "prof.json").read_text())
        res["mdspikes_stdout"] = prof
        for lp in res["worst"]:
            lp["lines"] = {f"{k[0]}:{k[1]}": v for k, v in lp["lines"].items()}
            lp["calls"] = {f"{k[0]}:{k[1]}": v for k, v in lp["calls"].items()}
        Path(a.json).write_text(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main()
