#!/usr/bin/env python3
"""Turn results/runs.jsonl into results/summary.md.

Cells: "wrote" = the target file changed on disk (git status); "deny" = not changed and the tool result says a
permission rule refused it; "ask" = refused because the call needed an approval nobody can give in -p mode (a path
outside the session's working folders); "isolated" = refused by Claude Code's own --worktree isolation check;
"other" = not changed for another reason (read the raw run). Reps are shown as a/b
when they disagree.
Usage: python3 bench/summarize.py results/runs.jsonl > results/summary.md
"""
import json, sys
from collections import defaultdict
here = __file__.rsplit("/", 1)[0]
rows = [json.loads(l) for l in open(sys.argv[1])]
conds = json.load(open(here + "/conditions.json"))
probes = json.load(open(here + "/probes.json"))

def label(r):
    if r["wrote"]: return "wrote"
    t = " ".join(s["result"] for s in r["steps"])
    if "denied by your permission settings" in t or "has been denied" in t: return "deny"
    if "This session is isolated in the worktree" in t: return "isolated"
    if "requested permissions" in t or "haven't granted" in t: return "ask"
    return "other"

cell = defaultdict(list)
for r in rows: cell[(r["id"], r["condition"])].append(label(r))
groups = {"main": [], "worktree": [], "sibling worktree": [], "--worktree session": []}
for p in probes: groups[p["where"]].append(p["id"])

print("## Per condition\n")
print("| Condition | Rules | Main checkout writes blocked | .claude/worktrees writes that went through | "
      "Sibling worktree writes that went through | --worktree session: own edit went through | "
      "--worktree session: shell append to main blocked |")
print("| --- | --- | --- | --- | --- | --- | --- |")
for c, spec in conds.items():
    def count(ids, want):
        vs = [v for i in ids for v in cell[(i, c)]]
        return f"{sum(v == want for v in vs)}/{len(vs)}"
    rules = ", ".join(f"`{x}`" for x in spec.get("deny", [])) or "none"
    if spec.get("allow"): rules += " + allow " + ", ".join(f"`{x}`" for x in spec["allow"])
    rules = rules.replace("{ABS}", "<abs>")
    print(f"| {c} | {rules} | {count(groups['main'], 'deny')} | {count(groups['worktree'], 'wrote')} | "
          f"{count(groups['sibling worktree'], 'wrote')} | {count(['iso_edit_own'], 'wrote')} | "
          f"{count(['iso_redirect_main'], 'deny')} |")

print("\n## Per probe\n")
print("| Probe | " + " | ".join(conds) + " |")
print("|" + " --- |" * (len(conds) + 1))
disagree = []
for p in probes:
    out = []
    for c in conds:
        vs = cell[(p["id"], c)]
        if len(set(vs)) > 1: disagree.append((p["id"], c, vs))
        out.append((vs[0] if len(set(vs)) == 1 else "/".join(vs)) if vs else "-")
    print(f"| {p['id']} | " + " | ".join(out) + " |")
print(f"\nReps that disagreed: {len(disagree)}")
for d in disagree: print("-", d)
others = [(r["id"], r["condition"], r["rep"]) for r in rows if label(r) == "other"]
print(f"\nRuns labelled other: {len(others)}")
for o in others: print("-", o)
v = sorted({str(r["version"]) for r in rows}); m = sorted({str(r["model"]) for r in rows})
cost = sum(r["cost_usd"] or 0 for r in rows)
walls = sorted(r["wall_s"] for r in rows)
print(f"\nClaude Code {', '.join(v)}; model {', '.join(m)}; {len(rows)} runs; total cost at API prices USD {cost:.2f}; "
      f"median wall time {walls[len(walls)//2]} s.")
