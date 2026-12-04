#!/usr/bin/env python3
"""Print the tables in the post from results/*.jsonl."""
import json
from pathlib import Path

R = Path(__file__).resolve().parent.parent / "results"
load = lambda n: [json.loads(l) for l in (R / f"{n}.jsonl").read_text().splitlines()]
cell = lambda v: "missing" if v is None else f"{v['kept_cp']:,}{' + marker' if v['marker'] else ''}"

print("## Sweep: kept characters (code points) of instructions / upfront tool description")
print("| sent | stdio instr | stdio tool | http instr | http tool |\n|---|---|---|---|---|")
rows = {}
for r in load("sweep"):
    q = r["requests"][-1]
    rows.setdefault(r["length"], {})[r["transport"]] = (q["instructions"]["probe"], q["tools"].get("mcp__probe__upfront_tool"))
for L, t in sorted(rows.items()):
    print(f"| {L:,} | {cell(t['stdio'][0])} | {cell(t['stdio'][1])} | {cell(t['http'][0])} | {cell(t['http'][1])} |")

print("\n## Unicode (8,000 code points sent)")
print("| condition | kept code points | kept UTF-16 units | kept UTF-8 bytes | clean prefix |\n|---|---|---|---|---|")
for r in load("unicode"):
    v = r["requests"][-1]["instructions"]["probe"]
    print(f"| {r['condition']} | {v['kept_cp']:,} | {v['kept_utf16']:,} | {v['kept_bytes']:,} | {v['prefix_ok']} |")

print("\n## Deferred tool (20,000 characters)")
for r in load("deferred"):
    t = r["requests"][-1]["tools"].get("mcp__probe__deferred_tool")
    print(f"| {r['condition']} | {cell(t)} | defer_loading={t and t['defer_loading']} |")

print("\n## CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH (60,000 sent)")
for r in load("envvar"):
    q = r["requests"][-1]
    print(f"| {r['value']:,} | {cell(q['instructions']['probe'])} | {cell(q['tools'].get('mcp__probe__upfront_tool'))} | {cell(q['tools'].get('mcp__probe__deferred_tool'))} |")

print("\n## Six servers")
for r in load("multi"):
    q = r["requests"][-1]
    print(f"| {r['condition']} | {[cell(v) for v in q['instructions'].values()]} |")

print("\n## Compaction")
for r in load("compact"):
    for q in r["requests"]:
        print(f"| {r['condition']} | request {q['request']} | {q['events']} | { {k: cell(v) for k, v in q['instructions'].items()} } |")

print("\n## Keyword tool search (word in a 20,000-character deferred description)")
hits = {}
for r in load("search"):
    k = (r["env"], r["offset"], r["word"])
    hits.setdefault(k, []).append("mcp__probe__ledger_tool" in r["returned"] and r["queries"] == [r["word"]])
for (env, off, w), h in sorted(hits.items()):
    print(f"| {env} | {w} at {off:,} | {sum(h)}/{len(h)} |")
failed = [json.loads(l) for l in (R / "search-first-attempt-failed-launches.jsonl").read_text().splitlines()]
print(f"(first attempt: {sum(1 for r in failed if r['exit'])} of {len(failed)} launches exited with code 2 and no output; rerun in full)")

print("\n## Recall (8,000 sent, cut at 4,096)")
for r in load("recall"):
    print(f"| {r['condition']} | {len(r['said'])} tokens | {[t for _, t in r['said']]} |")

tot = n = 0
for f in R.glob("*.jsonl"):
    for l in f.read_text().splitlines():
        r = json.loads(l); tot += r.get("cost_usd") or 0; n += 1
print(f"\nruns recorded: {n}, total cost at API prices: USD {tot:.3f}")
