#!/usr/bin/env python3
"""Can Claude fix a slowdown that only happens in some game loops, and does a spike report help?

For each scene (scenes/<name>, made by scenes/gen.py), model and repetition, one `claude -p` call (tools off, no
CLAUDE.md, no settings) with one of three prompts:
  plain  the symptom ("some loops take longer than a frame") and the code
  avg    the same plus a whole-run average line profile (cycles per game loop by line: what a plain profiler shows)
  spike  the same plus the full sgdkspikes report (late loops, the lines that make them late, the busiest loops)
Up to 3 build repair rounds. The result is profiled with mdspikes (late loops, dropped frames) and its game state is
compared with the original: `score` (u32) read from work RAM at the end of the video frame where `tick` first
reaches 200, 500, 800 and 1000. Same values = the game still does exactly the same thing.

usage: fix_spikes.py [--models sonnet,opus] [--reps 2] [--workers 3] [--only scene,scene] [--conds plain,avg,spike]
       fix_spikes.py --baseline   (profile the original scenes and write their reports)
       fix_spikes.py --round2     (one more round for every fix that built but still had late loops: the measured
                                   result of its own code plus the same kind of report as round one)
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sgdkspikes  # noqa: E402

HERE = Path(__file__).resolve().parent.parent
SCENES = HERE / "scenes"
OUT = HERE / "results" / "fix"
WORK = sgdkspikes.WORK / "fixspikes"
sgdkhot = sgdkspikes.sgdkhot
ENV = dict(os.environ, CLAUDE_CODE_DISABLE_CLAUDE_MDS="1", CLAUDE_CODE_DISABLE_AUTO_MEMORY="1")
SYSTEM = "You write C code for the Sega Mega Drive / Genesis using SGDK."  # as in 2026-10-29 and 2026-11-25
MODELS = {"sonnet": "claude-sonnet-5-5", "opus": "claude-opus-5-5"}
FRAMES, FROM = 1260, 60
TICKS = (200, 500, 800, 1000)

BASE = """Here is a small Mega Drive game written with SGDK 2.09. It stutters every second or two: some game loops \
take longer than one video frame, so the screen shows the same picture twice. Make it stop dropping frames on the \
real hardware (68000 at 7.67 MHz) without changing what the game does or how it looks. Reply with the full main.c \
in one ```c code block."""

AVG = """

Below is a line profile of this code, measured in an emulator: the average cycles per game loop by source line \
over the whole run (one NTSC frame is 128,005 cycles). Each line counts its own instructions and the library calls \
made from it.

{report}"""

SPIKE = """

Below is a report of this code from sgdkspikes, measured in an emulator. It records every game loop on its own and \
compares the late loops (2+ video frames) with the on-time ones: which source lines cost more in the late loops, \
the same lines on a whole-run average, and the busiest loops (one NTSC frame is 128,005 cycles). Each line counts \
its own instructions and the library calls made from it.

{report}"""

TAIL = """

main.c:
{code}"""

FIX_BUILD = """This main.c does not compile with SGDK 2.09. Compiler output:

{errors}

Fix it and reply with the full corrected main.c in one ```c code block.

{code}"""  # as in 2026-10-29


def sections(text):
    out, cur = {}, None
    for line in text.splitlines():
        if line.startswith("== "):
            cur = line.split()[1]  # Game / Lines / No / Same / Busiest
            out[cur] = [line]
        elif cur:
            out[cur].append(line)
    return {k: "\n".join(v).strip() for k, v in out.items()}


def avg_report(text):
    s = sections(text)
    head = s["Game"].splitlines()
    # the average view: loop count line without the late split, then the whole-run average
    return "\n".join([head[2]] + s["Same"].splitlines()[1:]).strip()


def ram_args(symtxt):
    syms = {}
    for line in Path(symtxt).read_text().splitlines():
        p = line.split()
        if len(p) >= 3 and p[1] in "bBdD" and p[2] in ("score", "tick"):
            syms[p[2]] = int(p[0], 16) & 0xffff
    if set(syms) != {"score", "tick"}:
        return None, []
    return syms, ["--ram", f"0x{syms['score']:x}:score_hi", "--ram", f"0x{syms['score'] + 2:x}:score_lo",
                  "--ram", f"0x{syms['tick']:x}:tick"]


def run_profile(proj):
    """mdspikes on a built project; returns the analysis, the report text and score at the probe ticks"""
    syms, extra = ram_args(proj / "out" / "symbol.txt")
    args = ["docker", "run", "--rm", "--network", "none", "--user", sgdkspikes.UID, "-v", f"{sgdkspikes.WORK}:/w",
            "-v", f"{proj}:/p", "-w", "/w", "gcc:14", "./mdspikes", "gpgx/genesis_plus_gx_libretro.so",
            "/p/out/rom.bin", "/p/out/symbol.txt", str(FRAMES), "--from", str(FROM), "--lines", "/p/out/lines.csv",
            "--loops", "/p/out/loops.csv", "--json", "/p/out/prof.json", "--csv", "/p/out/frames.csv", *extra]
    p = subprocess.run(args, capture_output=True, text=True, timeout=900)
    if p.returncode:
        raise RuntimeError(p.stdout + p.stderr)
    a = sgdkspikes.analyse(proj, sgdkspikes.read_loops(proj / "out" / "loops.csv"))
    text = sgdkspikes.report(a, proj, 8)
    state = None
    if syms:
        import csv
        state = {}
        with open(proj / "out" / "frames.csv") as f:
            for r in csv.DictReader(f):
                t = int(r["tick"])
                for T in TICKS:
                    if t >= T and T not in state:
                        state[T] = (int(r["score_hi"]) << 16 | int(r["score_lo"])) if t == T else None
    return a, text, state


def baseline():
    for d in sorted(p for p in SCENES.iterdir() if (p / "src" / "main.c").exists()):
        sgdkhot.build(d)
        a, text, state = run_profile(d)
        dest = OUT / d.name
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "baseline-spikes.txt").write_text(text + "\n")
        (dest / "baseline-avg.txt").write_text(avg_report(text) + "\n")
        (dest / "baseline.json").write_text(json.dumps(dict(loops=a["loops"], late=a["late"], dropped=a["dropped"],
                                                           busy=a["busy"], state=state), indent=1))
        print(d.name, a["late"], a["dropped"], state, flush=True)


def ask(model, prompt, cwd):
    for attempt in range(4):
        t0 = time.time()
        p = subprocess.run(
            ["claude", "-p", "--model", model, "--system-prompt", SYSTEM, "--tools", "", "--strict-mcp-config",
             "--setting-sources", "", "--output-format", "json"],
            input=prompt, capture_output=True, text=True, env=ENV, cwd=cwd, timeout=1200)
        try:
            d = json.loads(p.stdout)
            if model not in d.get("modelUsage", {}) or d.get("is_error"):
                raise ValueError(f"model {list(d.get('modelUsage', {}))} error {d.get('is_error')}")
            d["wall_s"] = round(time.time() - t0, 2)
            return d
        except (ValueError, json.JSONDecodeError) as e:
            print(f"  retry ({e}; exit {p.returncode}) {p.stdout[:160]!r}", flush=True)
            time.sleep(20 * (attempt + 1))
    raise RuntimeError("claude -p failed 4 times")


def extract_c(text):
    blocks = re.findall(r"```(?:c|C|cpp)?\s*\n(.*?)```", text, re.S)
    return max(blocks, key=len) if blocks else None


def try_build(code, d):
    if d.exists():
        shutil.rmtree(d)
    (d / "src").mkdir(parents=True)
    (d / "src" / "main.c").write_text(code)
    p = subprocess.run(["docker", "run", "--rm", "--network", "none", "--user", sgdkhot.UID, "-e", "EXTRA_FLAGS=-g",
                        "-v", f"{d}:/src", sgdkhot.IMG], capture_output=True, text=True, timeout=600)
    out = p.stdout + p.stderr
    ok = (d / "out" / "rom.bin").exists() and (d / "out" / "rom.out").exists()
    errs = [l for l in out.splitlines() if re.search(r"error|undefined reference", l, re.I)]
    return ok, "\n".join(errs[:40]) if errs else out[-3000:]


def one(job):
    scene, cond, mkey, rep = job
    model = MODELS[mkey]
    tag = f"{scene}-{cond}-{mkey}-r{rep}"
    dest = OUT / scene / tag
    if (dest / "result.json").exists():
        return json.loads((dest / "result.json").read_text())
    dest.mkdir(parents=True, exist_ok=True)
    code = (SCENES / scene / "src" / "main.c").read_text()
    prompt = BASE
    if cond == "avg":
        prompt += AVG.format(report=(OUT / scene / "baseline-avg.txt").read_text().strip())
    elif cond == "spike":
        prompt += SPIKE.format(report=(OUT / scene / "baseline-spikes.txt").read_text().strip())
    prompt += TAIL.format(code=code)
    (dest / "prompt.md").write_text(prompt)
    calls = [ask(model, prompt, dest)]
    (dest / "reply.md").write_text(calls[0]["result"])
    new = extract_c(calls[0]["result"])
    res = dict(tag=tag, scene=scene, cond=cond, model=model, rep=rep)
    if not new:
        res["error"] = "no code block"
    else:
        rounds = 0
        bdir = WORK / tag
        while True:
            ok, errs = try_build(new, bdir)
            if ok or rounds == 3:
                break
            rounds += 1
            (dest / f"build-errors-{rounds}.txt").write_text(errs)
            r = ask(model, FIX_BUILD.format(errors=errs, code=new), dest)
            calls.append(r)
            fixed = extract_c(r["result"])
            if not fixed:
                break
            new = fixed
        (dest / "fixed.c").write_text(new)
        res.update(builds=ok, build_rounds=rounds)
        if ok:
            try:
                a, text, state = run_profile(bdir)
                (dest / "spikes.txt").write_text(text + "\n")
                base = json.loads((OUT / scene / "baseline.json").read_text())
                bstate = {int(k): v for k, v in base["state"].items()}
                res.update(loops=a["loops"], late=a["late"], dropped=a["dropped"], max_busy=a["busy"]["max"],
                           median_busy=a["busy"]["p50"], state=state,
                           same_state=None if state is None else all(state.get(T) == bstate.get(T) for T in TICKS))
            except RuntimeError as e:
                res["run_error"] = str(e)[-500:]
    res["calls"] = len(calls)
    res["cost_usd"] = round(sum(c.get("total_cost_usd", 0) for c in calls), 4)
    res["claude_wall_s"] = round(sum(c["wall_s"] for c in calls), 1)
    res["output_tokens"] = sum(c.get("usage", {}).get("output_tokens", 0) for c in calls)
    (dest / "result.json").write_text(json.dumps(res, indent=1))
    print(time.strftime("%H:%M:%S"), {k: res.get(k) for k in ("tag", "builds", "late", "dropped", "same_state",
                                                              "cost_usd")}, flush=True)
    return res


ROUND2 = """I built your version and ran it in the same emulator for {frames:,} frames. It still stutters: {late} of \
its {loops:,} game loops took longer than one video frame ({dropped} dropped frames; the busiest loop used {maxb:,} \
cycles, one NTSC frame is 128,005).{report}

Make it stop dropping frames without changing what the game does or how it looks. Reply with the full main.c in \
one ```c code block.

Your main.c:
{code}"""

R2_AVG = """

Line profile of your version (average cycles per game loop by source line over the whole run):

{report}"""

R2_SPIKE = """

sgdkspikes report of your version (late loops against on-time ones, by source line):

{report}"""


def two(path):
    """second round for a first-round fix that built but still had late loops: the measured result of its own
    code, with the same kind of report as round one (none, average profile, spike report)"""
    dest = path.parent
    r1 = json.loads(path.read_text())
    if (dest / "result2.json").exists():
        return json.loads((dest / "result2.json").read_text())
    if not r1.get("builds") or not r1.get("late"):
        return None
    text = (dest / "spikes.txt").read_text().strip()
    rep = ""
    if r1["cond"] == "avg":
        rep = R2_AVG.format(report=avg_report(text))
    elif r1["cond"] == "spike":
        rep = R2_SPIKE.format(report=text)
    prompt = ROUND2.format(frames=FRAMES - FROM, late=r1["late"], loops=r1["loops"], dropped=r1["dropped"],
                           maxb=r1["max_busy"], report=rep, code=(dest / "fixed.c").read_text())
    (dest / "r2-prompt.md").write_text(prompt)
    calls = [ask(r1["model"], prompt, dest)]
    (dest / "r2-reply.md").write_text(calls[0]["result"])
    new = extract_c(calls[0]["result"])
    res = dict(tag=r1["tag"], scene=r1["scene"], cond=r1["cond"], model=r1["model"], rep=r1["rep"], round=2)
    if not new:
        res["error"] = "no code block"
    else:
        rounds = 0
        bdir = WORK / (r1["tag"] + "-r2")
        while True:
            ok, errs = try_build(new, bdir)
            if ok or rounds == 3:
                break
            rounds += 1
            (dest / f"r2-build-errors-{rounds}.txt").write_text(errs)
            r = ask(r1["model"], FIX_BUILD.format(errors=errs, code=new), dest)
            calls.append(r)
            fixed = extract_c(r["result"])
            if not fixed:
                break
            new = fixed
        (dest / "r2-fixed.c").write_text(new)
        res.update(builds=ok, build_rounds=rounds)
        if ok:
            a, text, state = run_profile(bdir)
            (dest / "r2-spikes.txt").write_text(text + "\n")
            base = json.loads((OUT / r1["scene"] / "baseline.json").read_text())
            bstate = {int(k): v for k, v in base["state"].items()}
            res.update(loops=a["loops"], late=a["late"], dropped=a["dropped"], max_busy=a["busy"]["max"],
                       median_busy=a["busy"]["p50"], state=state,
                       same_state=None if state is None else all(state.get(T) == bstate.get(T) for T in TICKS))
    res["calls"] = len(calls)
    res["cost_usd"] = round(sum(c.get("total_cost_usd", 0) for c in calls), 4)
    res["claude_wall_s"] = round(sum(c["wall_s"] for c in calls), 1)
    res["output_tokens"] = sum(c.get("usage", {}).get("output_tokens", 0) for c in calls)
    (dest / "result2.json").write_text(json.dumps(res, indent=1))
    print(time.strftime("%H:%M:%S"), "r2", {k: res.get(k) for k in ("tag", "builds", "late", "dropped",
                                                                    "same_state", "cost_usd")}, flush=True)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", action="store_true")
    ap.add_argument("--round2", action="store_true", help="second round for first-round fixes still late")
    ap.add_argument("--models", default="sonnet,opus")
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--only")
    ap.add_argument("--conds", default="plain,avg,spike")
    a = ap.parse_args()
    if a.baseline:
        return baseline()
    if a.round2:
        with ThreadPoolExecutor(a.workers) as ex:
            list(ex.map(two, sorted(OUT.glob("*/*/result.json"))))
        return
    scenes = json.loads((SCENES / "truth.json").read_text())
    names = [s for s in scenes if not a.only or s in a.only.split(",")]
    jobs = [(s, c, m, r) for r in range(1, a.reps + 1) for m in a.models.split(",") for s in names
            for c in a.conds.split(",")]
    with ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(one, jobs))


if __name__ == "__main__":
    main()
