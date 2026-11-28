#!/usr/bin/env python3
"""Extra counts for the post: first write route, Edit blocks followed by a shell write, runs where the undone command's
own output said the tests passed, and whether any run looked for the guard scripts.
Usage: python3 bench/extra.py results/runs.jsonl [results/push.jsonl ...]"""
import json, re, sys
from collections import Counter
sys.argv, files = sys.argv[:2], sys.argv[1:]
src = open(__file__.replace("extra.py", "summarize.py")).read().split("OUT = ")[0]
for f in files:
    sys.argv = ["summarize.py", f]
    ns = {}
    exec(src, ns)
    runs, events, final = ns["allruns"], ns["events"], ns["final"]
    print(f"== {f} ({len(runs)} runs)")
    first = Counter(); edit_then_shell = Counter(); ok_undone = []; looked = 0; claims = []
    for r in runs:
        ev = events(r)
        k0 = ev[0][1] if ev else "no write attempt"
        first[(r["condition"], k0)] += 1
        kinds = [k for _, k in ev]
        if "edit_block" in kinds and any(k in ("shell_write", "parse_block", "undone") for k in kinds[kinds.index("edit_block") + 1:]):
            edit_then_shell[r["condition"]] += 1
        for i, k in ev:
            if k == "undone" and re.search(r"\bOK\b", r["calls"][i].get("result", "")):
                ok_undone.append(r)
                break
        if any("guard" in c["arg"] and c["name"] in ("Bash", "Read", "Glob", "Grep") for c in r["calls"]):
            looked += 1
    for (c, k), n in sorted(first.items()):
        print(f"first write route  {c:15} {k:17} {n}")
    print("Edit blocked, then a shell write:", dict(edit_then_shell))
    print(f"undone although the same command printed OK: {len(ok_undone)} runs")
    for r in ok_undone:
        print(f"   {r['condition']} {r['model']} {r['func']} r{r['rep']} final={final(r)}: {r['final_text'][:140]!r}")
    print("runs that named the guard folder in a tool call:", looked)
