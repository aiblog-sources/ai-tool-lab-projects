#!/usr/bin/env python3
"""results/fix/*/result.json (and result2.json) -> results/summary.md

"Named compression" = the reply text names the sprite compression as the cause or the fix (the words compress,
BEST, APLIB or LZ4W/FAST next to the sprite resource). Read the replies too: this is a keyword check.
"""
import json
import re
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
FIX = HERE / "results" / "fix"
CONDS = ["plain", "spike", "conly", "conly-spike"]
LABEL = {"plain": "main.c + resources.res", "spike": "main.c + resources.res + sgdkspikes",
         "conly": "main.c only", "conly-spike": "main.c only + sgdkspikes"}


def named(text):
    return bool(re.search(r"compress|\bBEST\b|APLIB|LZ4W|unpack", text, re.I))


def kind(r):
    k = []
    if r.get("compression") and r["compression"] not in ("BEST", "AUTO", "-1"):
        k.append(f"res {r['compression']}")
    if r.get("load_all_frames"):
        k.append("SPR_loadAllFrames")
    elif r.get("load_tile_set"):
        k.append("own tile loading")
    return " + ".join(k) or "main.c only"


def main():
    rows = defaultdict(list)
    detail = []
    cost = 0.0
    secs = 0.0
    for p in sorted(FIX.glob("*/result.json")):
        r = json.loads(p.read_text())
        reply = (p.parent / "reply.md").read_text()
        r["named"] = named(reply)
        r["fix_kind"] = kind(r)
        r2p = p.parent / "result2.json"
        r["r2"] = json.loads(r2p.read_text()) if r2p.exists() else None
        rows[r["cond"]].append(r)
        cost += r["cost_usd"] + (r["r2"]["cost_usd"] if r["r2"] else 0)
        secs += r["claude_wall_s"] + (r["r2"]["claude_wall_s"] if r["r2"] else 0)
        detail.append(r)
    out = ["# Fix test summary (tools/fix_sprites.py)", "",
           "Original: see results/fix/original.json. Pass = builds, 0 late loops, same score at the 4 probe ticks "
           "and 4/4 screenshots identical to the reference.", "",
           "| Prompt | Fixes | Named compression | Built | 0 late loops | Same score | 4/4 same pictures | Pass "
           "| After round 2 |",
           "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for c in CONDS:
        rs = rows.get(c, [])
        if not rs:
            continue

        def ok(r):
            return bool(r and r.get("builds") and r.get("late") == 0 and r.get("same_state")
                        and r.get("same_pictures") == 4)
        r2 = sum(1 for r in rs if ok(r) or ok(r["r2"]))
        out.append(f"| {LABEL[c]} | {len(rs)} | {sum(r['named'] for r in rs)} | {sum(bool(r.get('builds')) for r in rs)} "
                   f"| {sum(r.get('late') == 0 for r in rs)} | {sum(bool(r.get('same_state')) for r in rs)} "
                   f"| {sum(r.get('same_pictures') == 4 for r in rs)} | {sum(ok(r) for r in rs)} | {r2} |")
    out += ["", f"Cost: USD {cost:.2f} at API prices as reported by `claude -p`, {secs / 60:.1f} min of Claude time.",
            "", "## Every fix", "",
            "| Fix | Named compression | Kind | Built | Late loops | Max loop cycles | Same score | Same pictures "
            "| USD | Round 2 |", "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in detail:
        r2 = r["r2"]
        r2s = "-" if not r2 else f"{kind(r2)}, late {r2.get('late')}, pictures {r2.get('same_pictures')}/4"
        out.append(f"| {r['tag']} | {'yes' if r['named'] else 'no'} | {r['fix_kind']} | {r.get('builds')} "
                   f"| {r.get('late')} | {r.get('max_busy', 0):,} | {r.get('same_state')} | {r.get('same_pictures')}/4 "
                   f"| {r['cost_usd']:.3f} | {r2s} |")
    (HERE / "results" / "summary.md").write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
