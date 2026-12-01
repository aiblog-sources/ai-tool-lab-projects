#!/usr/bin/env python3
"""Can Claude find a slowdown whose cause is in the resource file, not in the C?

Scene: scenes/beetles (8 beetles walking, SGDK auto animation, sprite compressed with BEST in resources.res).
One `claude -p` call per model, repetition and prompt (tools off, no CLAUDE.md, no settings; the system prompt of
the earlier SGDK tests). The prompt gives the symptom, main.c and resources.res:
  plain        just that
  spike        plus the sgdkspikes report of the original (late loops vs on-time ones, by source line)
  conly        main.c only, as when someone pastes just the game loop (the .res is not shown)
  conly-spike  main.c only plus the sgdkspikes report
The reply may change both files. Up to 3 build repair rounds. Each result is checked three ways:
  - mdspikes: late loops and dropped frames over 1,200 frames
  - game state: `score` (u32) at the end of the frame where `tick` first reaches 200, 400, 600 and 800
  - picture: a screenshot of those same frames, compared pixel for pixel with the reference fix
    (scenes/beetles-ref: the same code with compression NONE, which has no late loops)

usage: fix_sprites.py --baseline
       fix_sprites.py [--models sonnet,opus] [--reps 2] [--conds plain,spike] [--workers 3]
       fix_sprites.py --round2   (one more round for fixes that built but still drop frames)
"""
import argparse
import csv
import json
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE.parent / "2026-11-29-sgdk-spike-profiler" / "tools"))
import fix_spikes as fx  # noqa: E402  ask(), extract_c(), ram_args()

sgdkspikes = fx.sgdkspikes
sgdkhot = fx.sgdkhot
SCENE = HERE / "scenes" / "beetles"
REF = HERE / "scenes" / "beetles-ref"
OUT = HERE / "results" / "fix"
WORK = sgdkspikes.WORK / "fixsprites"
MODELS = fx.MODELS
FRAMES, FROM = 1260, 60
TICKS = (200, 400, 600, 800)

BASE = """Here is a small Mega Drive game written with SGDK 2.09: main.c and its resource file resources.res. It \
stutters: about one game loop in four takes longer than one video frame, so the screen shows the same picture \
twice. Make it stop dropping frames on the real hardware (68000 at 7.67 MHz) without changing what the game does \
or how it looks. Reply with the full main.c in one ```c code block. If you change resources.res, also reply with \
the full resources.res in one ```res code block."""

BASE_C = """Here is the main.c of a small Mega Drive game written with SGDK 2.09. It stutters: about one game loop in \
four takes longer than one video frame, so the screen shows the same picture twice. Make it stop dropping frames \
on the real hardware (68000 at 7.67 MHz) without changing what the game does or how it looks. Reply with the full \
main.c in one ```c code block. If the fix needs a change outside main.c, say exactly what to change."""

TAIL_C = """

main.c:
```c
{code}```"""

SPIKE = """

Below is a report of this code from sgdkspikes, measured in an emulator. It records every game loop on its own and \
compares the late loops (2+ video frames) with the on-time ones: which source lines cost more in the late loops, \
the same lines on a whole-run average, and the busiest loops (one NTSC frame is 128,005 cycles). Each line counts \
its own instructions and the library calls made from it.

{report}"""

TAIL = """

resources.res:
```res
{res}```

main.c:
```c
{code}```"""

FIX_BUILD = """This main.c does not compile with SGDK 2.09. Compiler output:

{errors}

Fix it and reply with the full corrected main.c in one ```c code block. If resources.res must change too, reply \
with the full resources.res in one ```res code block.

resources.res:
```res
{res}```

main.c:
```c
{code}```"""

ROUND2 = """I built your version and ran it in the same emulator for {frames:,} frames. It still stutters: {late} of \
its {loops:,} game loops took longer than one video frame ({dropped} dropped frames; the busiest loop used {maxb:,} \
cycles, one NTSC frame is 128,005).{report}

Make it stop dropping frames without changing what the game does or how it looks. Reply with the full main.c in \
one ```c code block, and the full resources.res in one ```res code block if you change it.

Your resources.res:
```res
{res}```

Your main.c:
```c
{code}```"""

R2_SPIKE = """

sgdkspikes report of your version (late loops against on-time ones, by source line):

{report}"""


def fences(text):
    """(language, body) of every fenced block, read line by line (a ```res block before the ```c one broke the
    one-regex extractor of the 2026-11-29 harness)"""
    out, lang, body = [], None, []
    for line in text.splitlines():
        s = line.strip()
        if lang is None and s.startswith("```"):
            lang, body = s[3:].strip().lower(), []
        elif lang is not None and s == "```":
            out.append((lang, "\n".join(body) + "\n"))
            lang = None
        elif lang is not None:
            body.append(line)
    return out


def extract_c(text):
    blocks = [b for lang, b in fences(text) if lang in ("c", "cpp", "") and "#include" in b]
    return max(blocks, key=len) if blocks else None


def extract_res(text):
    blocks = [b for lang, b in fences(text) if re.search(r"^\s*SPRITE\s", b, re.M) and "#include" not in b]
    return blocks[-1] if blocks else None


def try_build(code, res, d):
    if d.exists():
        shutil.rmtree(d)
    (d / "src").mkdir(parents=True)
    (d / "res").mkdir()
    (d / "src" / "main.c").write_text(code)
    (d / "res" / "resources.res").write_text(res)
    shutil.copy(SCENE / "res" / "beetle.png", d / "res" / "beetle.png")
    p = subprocess.run(["docker", "run", "--rm", "--network", "none", "--user", sgdkhot.UID, "-e", "EXTRA_FLAGS=-g",
                        "-v", f"{d}:/src", sgdkhot.IMG], capture_output=True, text=True, timeout=600)
    out = p.stdout + p.stderr
    ok = (d / "out" / "rom.bin").exists() and (d / "out" / "rom.out").exists()
    errs = [line for line in out.splitlines() if re.search(r"error|undefined reference|exception", line, re.I)]
    return ok, "\n".join(errs[:40]) if errs else out[-3000:]


def mdspikes(proj, extra):
    args = ["docker", "run", "--rm", "--network", "none", "--user", sgdkspikes.UID, "-v", f"{sgdkspikes.WORK}:/w",
            "-v", f"{proj}:/p", "-w", "/w", "gcc:14", "./mdspikes", "gpgx/genesis_plus_gx_libretro.so",
            "/p/out/rom.bin", "/p/out/symbol.txt", str(FRAMES), "--from", str(FROM), "--lines", "/p/out/lines.csv",
            "--loops", "/p/out/loops.csv", "--json", "/p/out/prof.json", "--csv", "/p/out/frames.csv", *extra]
    p = subprocess.run(args, capture_output=True, text=True, timeout=900)
    if p.returncode:
        raise RuntimeError(p.stdout + p.stderr)


def check(proj):
    """profile + game state + screenshots at TICKS; returns the analysis, report text, state and shot paths"""
    syms, extra = fx.ram_args(proj / "out" / "symbol.txt")
    if not syms:
        raise RuntimeError("score/tick symbols not found")
    mdspikes(proj, extra)
    a = sgdkspikes.analyse(proj, sgdkspikes.read_loops(proj / "out" / "loops.csv"))
    text = sgdkspikes.report(a, proj, 8)
    state, frame_of = {}, {}
    with open(proj / "out" / "frames.csv") as f:
        for r in csv.DictReader(f):
            t = int(r["tick"])
            for T in TICKS:
                if t >= T and T not in state:
                    state[T] = (int(r["score_hi"]) << 16 | int(r["score_lo"])) if t == T else None
                    if t == T:
                        frame_of[T] = int(r["frame"])
    shots = []
    for T, F in frame_of.items():
        shots += ["--shot", f"{F}:/p/out/shot-{T}.ppm"]
    if shots:
        mdspikes(proj, extra + shots)
    return a, text, state, {T: proj / "out" / f"shot-{T}.ppm" for T in frame_of}


def same_pictures(shots):
    out = {}
    for T in TICKS:
        mine, ref = shots.get(T), REF / "out" / f"shot-{T}.ppm"
        out[T] = bool(mine and mine.exists() and ref.exists() and mine.read_bytes() == ref.read_bytes())
    return out


def baseline():
    OUT.mkdir(parents=True, exist_ok=True)
    for proj, name in ((REF, "reference"), (SCENE, "original")):
        sgdkhot.build(proj)
        a, text, state, shots = check(proj)
        (OUT / f"{name}-spikes.txt").write_text(text + "\n")
        info = dict(loops=a["loops"], late=a["late"], dropped=a["dropped"], busy=a["busy"], state=state)
        if proj == SCENE:
            info["same_pictures_as_reference"] = same_pictures(shots)
        (OUT / f"{name}.json").write_text(json.dumps(info, indent=1, default=str))
        print(name, a["late"], a["dropped"], state, info.get("same_pictures_as_reference"), flush=True)


def evaluate(res, bdir, dest, prefix=""):
    a, text, state, shots = check(bdir)
    (dest / f"{prefix}spikes.txt").write_text(text + "\n")
    ref = {int(k): v for k, v in json.loads((OUT / "reference.json").read_text())["state"].items()}
    pics = same_pictures(shots)
    res.update(loops=a["loops"], late=a["late"], dropped=a["dropped"], max_busy=a["busy"]["max"],
               median_busy=a["busy"]["p50"], state=state, same_state=all(state.get(T) == ref.get(T) for T in TICKS),
               same_pictures=sum(pics.values()))


def describe(code, res):
    """what kind of fix it is, read from the files (the reply text is kept for the write-up)"""
    m = re.search(r"^\s*SPRITE\s+\S+\s+\S+\s+\S+\s+\S+\s+(\S+)", res or "", re.M)
    return dict(compression=m.group(1).upper() if m else "NONE (default)",
                load_all_frames="SPR_loadAllFrames" in code,
                auto_tile_upload_off=bool(re.search(r"SPR_setAutoTileUpload\s*\([^,]+,\s*(FALSE|0)", code))
                or ("SPR_addSpriteEx" in code and "SPR_FLAG_AUTO_TILE_UPLOAD" not in code),
                load_tile_set="VDP_loadTileSet" in code or "VDP_loadTileData" in code)


def costs(calls):
    return dict(calls=len(calls), cost_usd=round(sum(c.get("total_cost_usd", 0) for c in calls), 4),
                claude_wall_s=round(sum(c["wall_s"] for c in calls), 1),
                output_tokens=sum(c.get("usage", {}).get("output_tokens", 0) for c in calls))


def build_loop(model, code, res, bdir, dest, calls, prefix=""):
    rounds = 0
    while True:
        ok, errs = try_build(code, res, bdir)
        if ok or rounds == 3:
            return ok, rounds, code, res
        rounds += 1
        (dest / f"{prefix}build-errors-{rounds}.txt").write_text(errs)
        r = fx.ask(model, FIX_BUILD.format(errors=errs, code=code, res=res), dest)
        calls.append(r)
        new = extract_c(r["result"])
        if not new:
            return False, rounds, code, res
        code = new
        res = extract_res(r["result"]) or res


def one(job):
    cond, mkey, rep = job
    model = MODELS[mkey]
    tag = f"{cond}-{mkey}-r{rep}"
    dest = OUT / tag
    if (dest / "result.json").exists():
        return json.loads((dest / "result.json").read_text())
    dest.mkdir(parents=True, exist_ok=True)
    code0 = (SCENE / "src" / "main.c").read_text()
    res0 = (SCENE / "res" / "resources.res").read_text()
    conly = cond.startswith("conly")
    prompt = BASE_C if conly else BASE
    if cond.endswith("spike"):
        prompt += SPIKE.format(report=(OUT / "original-spikes.txt").read_text().strip())
    prompt += TAIL_C.format(code=code0) if conly else TAIL.format(code=code0, res=res0)
    (dest / "prompt.md").write_text(prompt)
    calls = [fx.ask(model, prompt, dest)]
    (dest / "reply.md").write_text(calls[0]["result"])
    code = extract_c(calls[0]["result"])
    res_file = extract_res(calls[0]["result"]) or res0
    result = dict(tag=tag, cond=cond, model=model, rep=rep, changed_res=res_file != res0)
    if not code:
        result["error"] = "no code block"
    else:
        ok, rounds, code, res_file = build_loop(model, code, res_file, WORK / tag, dest, calls)
        (dest / "fixed.c").write_text(code)
        (dest / "fixed.res").write_text(res_file)
        result.update(builds=ok, build_rounds=rounds, **describe(code, res_file))
        if ok:
            try:
                evaluate(result, WORK / tag, dest)
            except RuntimeError as e:
                result["run_error"] = str(e)[-500:]
    result.update(costs(calls))
    (dest / "result.json").write_text(json.dumps(result, indent=1))
    print(time.strftime("%H:%M:%S"), {k: result.get(k) for k in ("tag", "builds", "compression", "load_all_frames",
                                                                 "late", "same_state", "same_pictures", "cost_usd")},
          flush=True)
    return result


def two(path):
    dest = path.parent
    r1 = json.loads(path.read_text())
    if (dest / "result2.json").exists():
        return json.loads((dest / "result2.json").read_text())
    if not r1.get("builds") or not r1.get("late"):
        return None
    rep = R2_SPIKE.format(report=(dest / "spikes.txt").read_text().strip()) if r1["cond"].endswith("spike") else ""
    code0, res0 = (dest / "fixed.c").read_text(), (dest / "fixed.res").read_text()
    prompt = ROUND2.format(frames=FRAMES - FROM, late=r1["late"], loops=r1["loops"], dropped=r1["dropped"],
                           maxb=r1["max_busy"], report=rep, code=code0, res=res0)
    (dest / "r2-prompt.md").write_text(prompt)
    calls = [fx.ask(r1["model"], prompt, dest)]
    (dest / "r2-reply.md").write_text(calls[0]["result"])
    code = extract_c(calls[0]["result"])
    res_file = extract_res(calls[0]["result"]) or res0
    result = dict(tag=r1["tag"], cond=r1["cond"], model=r1["model"], rep=r1["rep"], round=2)
    if not code:
        result["error"] = "no code block"
    else:
        ok, rounds, code, res_file = build_loop(r1["model"], code, res_file, WORK / (r1["tag"] + "-r2"), dest, calls,
                                                "r2-")
        (dest / "r2-fixed.c").write_text(code)
        (dest / "r2-fixed.res").write_text(res_file)
        result.update(builds=ok, build_rounds=rounds, **describe(code, res_file))
        if ok:
            evaluate(result, WORK / (r1["tag"] + "-r2"), dest, "r2-")
    result.update(costs(calls))
    (dest / "result2.json").write_text(json.dumps(result, indent=1))
    print(time.strftime("%H:%M:%S"), "r2", {k: result.get(k) for k in ("tag", "builds", "compression", "late",
                                                                       "same_state", "same_pictures", "cost_usd")},
          flush=True)
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", action="store_true")
    ap.add_argument("--round2", action="store_true")
    ap.add_argument("--models", default="sonnet,opus")
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--conds", default="plain,spike,conly,conly-spike")
    a = ap.parse_args()
    if a.baseline:
        return baseline()
    if a.round2:
        with ThreadPoolExecutor(a.workers) as ex:
            list(ex.map(two, sorted(OUT.glob("*/result.json"))))
        return
    jobs = [(c, m, r) for r in range(1, a.reps + 1) for m in a.models.split(",") for c in a.conds.split(",")]
    with ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(one, jobs))


if __name__ == "__main__":
    main()
