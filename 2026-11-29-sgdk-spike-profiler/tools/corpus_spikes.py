#!/usr/bin/env python3
"""sgdkspikes on the 40 Claude-written games of the 2026-10-29 test (their first version, v0), with the same pad
script and frame count. Writes results/corpus/<program>.json and .txt, then a summary table.

usage: corpus_spikes.py [--workers 2]
"""
import argparse
import json
import shutil
import statistics as st
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sgdkspikes  # noqa: E402

HERE = Path(__file__).resolve().parent.parent
OLD = HERE.parent / "2026-10-29-sgdk-perf-lint" / "ai-test"
OUT = HERE / "results" / "corpus"
INPUTS = ["70-74:S", "100-400:R", "400-700:L", "700-800:U", "800-900:D", "120-124:A", "200-204:A",
          "260-300:A", "500-504:A", "600-640:A", "900-1000:B", "1000-1004:C", "1050-1150:A", "1100-1250:R",
          "300-304:S"]  # the 2026-10-29 pad script
FRAMES, FROM = 1260, 60


def one(tag):
    dest = OUT / f"{tag}.json"
    if dest.exists():
        return json.loads(dest.read_text())
    src = OLD / tag / "v0.c"
    if not src.exists() or not json.loads((OLD / tag / "result.json").read_text()).get("v0", {}).get("builds"):
        return None
    work = sgdkspikes.WORK / "spikes" / tag
    if work.exists():
        shutil.rmtree(work)
    (work / "src").mkdir(parents=True)
    shutil.copy(src, work / "src" / "main.c")
    sgdkspikes.sgdkhot.build(work)
    sgdkspikes.profile(work, FRAMES, FROM, INPUTS)
    a = sgdkspikes.analyse(work, sgdkspikes.read_loops(work / "out" / "loops.csv"))
    text = sgdkspikes.report(a, work, 8)
    (OUT / f"{tag}.txt").write_text(text + "\n")
    top_avg = next((f"{r['file']}:{r['line']}" for r in a["by_mean"] if r["file"].startswith("src/")), None)
    top_spk = next((f"{r['file']}:{r['line']}" for r in a["by_extra"] if r["file"].startswith("src/")), None)
    b = a["busy"]
    res = dict(tag=tag, loops=a["loops"], late=a["late"], dropped=a["dropped"], mode=a["mode"],
               median=b["p50"], p99=b["p99"], max=b["max"], max_over_median=round(b["max"] / b["p50"], 2),
               top_avg=top_avg, top_spike=top_spk,
               top_spike_extra=round(next((r["extra"] for r in a["by_extra"] if r["file"].startswith("src/")), 0)))
    dest.write_text(json.dumps(res, indent=1))
    print(tag, res, flush=True)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    tags = sorted(p.name for p in OLD.iterdir() if (p / "result.json").exists())
    with ThreadPoolExecutor(a.workers) as ex:
        res = [r for r in ex.map(one, tags) if r]
    late = [r for r in res if r["late"]]
    same = sum(r["top_avg"] == r["top_spike"] for r in res)
    lines = [f"programs {len(res)}; with late loops {len(late)}; dropped frames total {sum(r['dropped'] for r in res)}",
             f"max loop / median loop: median {st.median(r['max_over_median'] for r in res):.2f}, "
             f"max {max(r['max_over_median'] for r in res):.2f}",
             f"busiest loop over 50% of a frame: {sum(r['max'] > 64002 for r in res)}; over 100%: "
             f"{sum(r['max'] > 128005 for r in res)}",
             f"top spike line = top average line: {same} of {len(res)}", "",
             "| program | loops | late | dropped | median | max | max/median | top avg line | top spike line |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in res:
        lines.append(f"| {r['tag']} | {r['loops']} | {r['late']} | {r['dropped']} | {r['median']:,} | {r['max']:,} | "
                     f"{r['max_over_median']} | {r['top_avg']} | {r['top_spike']} |")
    (HERE / "results" / "corpus-summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines[:5]))


if __name__ == "__main__":
    main()
