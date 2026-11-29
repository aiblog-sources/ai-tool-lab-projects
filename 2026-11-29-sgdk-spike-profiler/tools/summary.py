#!/usr/bin/env python3
"""Tables for results/fix: per prompt and model, and per scene. Writes results/summary.md."""
import json
import re
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
FIX = HERE / "results" / "fix"


TRUTH = json.loads((HERE / "scenes" / "truth.json").read_text())


def prose(md):
    return re.sub(r"```.*?```", "", md, flags=re.S)


def load():
    rows = []
    for f in sorted(FIX.glob("*/*/result.json")):
        r = json.loads(f.read_text())
        d = f.parent
        r["named"] = TRUTH[r["scene"]]["function"] in prose((d / "reply.md").read_text())
        sh = d / "shots.json"
        r["identical"] = json.loads(sh.read_text())["identical"] if sh.exists() else None
        r["vram_kind"] = json.loads(sh.read_text()).get("vram_kind") if sh.exists() else None
        r2 = d / "result2.json"
        if r2.exists():
            x = json.loads(r2.read_text())
            sh2 = d / "shots2.json"
            x["identical"] = json.loads(sh2.read_text())["identical"] if sh2.exists() else None
            x["vram_kind"] = json.loads(sh2.read_text()).get("vram_kind") if sh2.exists() else None
            r["r2"] = x
        rows.append(r)
    return rows


def final(r):
    """late loops after the last round that ran (round 2 only for fixes still late after round 1)"""
    if "r2" in r and r["r2"].get("builds") and "late" in r["r2"]:
        return r["r2"]["late"]
    return r.get("late")


def main():
    rows = load()
    base = {d.name: json.loads((d / "baseline.json").read_text()) for d in FIX.iterdir() if (d / "baseline.json").exists()}
    out = []
    w = out.append
    r2 = [r["r2"] for r in rows if "r2" in r]
    w(f"round 1: {len(rows)} runs, USD {sum(r['cost_usd'] for r in rows):.2f}, Claude wall time "
      f"{sum(r['claude_wall_s'] for r in rows) / 60:.1f} min; round 2: {len(r2)} runs, USD "
      f"{sum(r['cost_usd'] for r in r2):.2f}, {sum(r['claude_wall_s'] for r in r2) / 60:.1f} min")
    w("")
    w("Baseline (original scenes): " + ", ".join(f"{k} {v['late']} late / {v['dropped']} dropped"
                                                 for k, v in sorted(base.items())))
    w("")
    w("| prompt | model | runs | builds | named the cause | 0 late loops | late loops left (sum) | same game state | same VRAM | 0 late after round 2 | cost USD (both rounds) |")
    w("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    g = defaultdict(list)
    for r in rows:
        g[(r["cond"], r["model"])].append(r)
    for cond in ("plain", "avg", "spike"):
        for model in ("claude-sonnet-5-5", "claude-opus-5-5"):
            rs = g.get((cond, model), [])
            if not rs:
                continue
            built = [r for r in rs if r.get("builds") and "late" in r]
            cost = sum(r["cost_usd"] + r.get("r2", {}).get("cost_usd", 0) for r in rs)
            w(f"| {cond} | {model.replace('claude-', '')} | {len(rs)} | {len(built)} | {sum(r['named'] for r in rs)} | "
              f"{sum(r['late'] == 0 for r in built)} | {sum(r['late'] for r in built)} | "
              f"{sum(bool(r.get('same_state')) for r in built)} | {sum(bool(r.get('identical')) for r in built)} | "
              f"{sum(final(r) == 0 for r in built)} | {cost:.2f} |")
    w("")
    w("Round 2 (fixes that built but still had late loops after round 1; their own measured result as feedback):")
    w("")
    w("| prompt | model | runs | builds | 0 late loops | same game state | VRAM same / priority bit only / other |")
    w("| --- | --- | --- | --- | --- | --- | --- |")
    for cond in ("plain", "avg", "spike"):
        for model in ("claude-sonnet-5-5", "claude-opus-5-5"):
            xs = [r["r2"] for r in g.get((cond, model), []) if "r2" in r]
            if not xs:
                continue
            ok = [x for x in xs if x.get("builds") and "late" in x]
            k = [x.get("vram_kind") for x in ok]
            w(f"| {cond} | {model.replace('claude-', '')} | {len(xs)} | {len(ok)} | {sum(x['late'] == 0 for x in ok)} | "
              f"{sum(bool(x.get('same_state')) for x in ok)} | {k.count('same')} / {k.count('priority bit only')} / "
              f"{k.count('other')} |")
    w("")
    w("Per scene: runs with 0 late loops / runs that built (both models)")
    w("")
    w("| scene | baseline late | plain | avg | spike |")
    w("| --- | --- | --- | --- | --- |")
    for scene in sorted(base):
        cells = []
        for cond in ("plain", "avg", "spike"):
            rs = [r for r in rows if r["scene"] == scene and r["cond"] == cond and r.get("builds") and "late" in r]
            cells.append(f"{sum(r['late'] == 0 for r in rs)}/{len(rs)}")
        w(f"| {scene} | {base[scene]['late']} | " + " | ".join(cells) + " |")
    w("")
    w("All runs:")
    w("")
    w("| run | builds | named | late | dropped | max loop | median loop | same state | VRAM | round 2 late | r2 max loop | r2 same state | r2 VRAM | USD |")
    w("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for r in rows:
        x = r.get("r2", {})
        w(f"| {r['tag']} | {r.get('builds')} | {r['named']} | {r.get('late', '')} | "
          f"{r.get('dropped', '')} | {r.get('max_busy', '')} | {r.get('median_busy', '')} | {r.get('same_state')} | "
          f"{r.get('vram_kind')} | {x.get('late', '')} | {x.get('max_busy', '')} | {x.get('same_state', '')} | "
          f"{x.get('vram_kind', '')} | {r['cost_usd'] + x.get('cost_usd', 0):.4f} |")
    (HERE / "results" / "summary.md").write_text("\n".join(out) + "\n")
    print("\n".join(out[:30]))


if __name__ == "__main__":
    main()
