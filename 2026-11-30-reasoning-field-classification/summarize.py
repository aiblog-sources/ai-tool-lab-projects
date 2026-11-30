#!/usr/bin/env python3
"""Reads results/raw.jsonl and writes results/summary.md. Standard library only.

Per model, task and condition: right answers, replies with a valid label, replies cut off at the token limit,
median output tokens and mean seconds per request. Then paired exact sign tests between conditions (same items),
how often label_first picked the same label as label_only, and for Banking77 how often the reasoning names an
intent other than the one in "answer".
"""
import json
import math
import os
import re
import statistics
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bench  # noqa: E402

CONDS = ["free", "label_only", "reasoning_first", "label_first"]
PAIRS = [("reasoning_first", "label_only"), ("reasoning_first", "label_first"), ("label_first", "label_only"),
         ("free", "label_only"), ("free", "reasoning_first")]
LABELS = json.load(open(os.path.join(HERE, "data", "banking77-labels.json")))


def sign_test(a, b):
    """Two-sided exact sign test on discordant pairs (a wins, b wins)."""
    n, k = a + b, min(a, b)
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


def reasoning_of(r):
    try:
        d = json.loads(r["text"])
        return d.get("reasoning") if isinstance(d, dict) else None
    except (json.JSONDecodeError, TypeError):
        return None


def intents_named(text):
    return {lab for lab in LABELS if re.search(r"(?<![a-z_])" + re.escape(lab) + r"(?![a-z_])", text.lower())}


def main():
    rows = [json.loads(line) for line in open(os.path.join(HERE, "results", "raw.jsonl"))]
    rows = [r for r in rows if "error" not in r]
    for r in rows:  # grade again from the reply text with bench.py's current grader (see README: grading fix)
        r["parsed"], r["pred"], r["keys"] = bench.grade(r["task"], r["cond"], r["text"])
        r["correct"] = r["parsed"] and r["pred"] == r["gold"]
    by = defaultdict(dict)  # (model, task, cond) -> id -> row
    for r in rows:
        by[(r["model"], r["task"], r["cond"])][r["id"]] = r
    models = sorted({k[0] for k in by}, key=lambda m: float(re.search(r"([\d.]+)B", m).group(1)))
    out = ["# Results", "", "Greedy, one run per item, llama-server b11554, `response_format` json_schema (strict) in "
           "every condition but `free`. Items: the first N of each test file (see README).", ""]
    for task in ["boolq", "banking77"]:
        out += [f"## {task}", "",
                "| Model | Condition | Items | Right | Valid label | Cut off | Median output tokens | Mean s/request |",
                "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        for m in models:
            ids = None
            for c in CONDS:  # compare on the items every condition finished
                s = set(by.get((m, task, c), {}))
                ids = s if ids is None else ids & s
            for c in CONDS:
                rs = [by[(m, task, c)][i] for i in sorted(ids)]
                if not rs:
                    continue
                out.append(f"| {m} | `{c}` | {len(rs)} | {sum(r['correct'] for r in rs)} | "
                           f"{sum(r['parsed'] for r in rs)} | {sum(r['finish'] == 'length' for r in rs)} | "
                           f"{statistics.median(r['completion_tokens'] for r in rs):.0f} | "
                           f"{statistics.mean(r['seconds'] for r in rs):.1f} |")
            if task == "boolq" and ids:
                gold = [by[(m, task, CONDS[0])][i]["gold"] for i in ids]
                out.append(f"| {m} | always \"yes\" (baseline) | {len(ids)} | {gold.count('yes')} | | | | |")
        out += ["", "Paired sign tests (same items; wins = right in A and wrong in B):", "",
                "| Model | A vs B | Right A | Right B | A only | B only | p (two-sided) |", "| --- | --- | --- | --- | --- | --- | --- |"]
        for m in models:
            for a, b in PAIRS:
                ra, rb = by.get((m, task, a), {}), by.get((m, task, b), {})
                ids = sorted(set(ra) & set(rb))
                if not ids:
                    continue
                aw = sum(ra[i]["correct"] and not rb[i]["correct"] for i in ids)
                bw = sum(rb[i]["correct"] and not ra[i]["correct"] for i in ids)
                out.append(f"| {m} | `{a}` vs `{b}` | {sum(ra[i]['correct'] for i in ids)} | "
                           f"{sum(rb[i]['correct'] for i in ids)} | {aw} | {bw} | {sign_test(aw, bw):.3f} |")
        out += ["", "Same label in `label_first` and `label_only` (the answer is written before any reasoning in both):", ""]
        for m in models:
            lf, lo = by.get((m, task, "label_first"), {}), by.get((m, task, "label_only"), {})
            ids = sorted(set(lf) & set(lo))
            if ids:
                same = sum(lf[i]["pred"] == lo[i]["pred"] for i in ids)
                out.append(f"- {m}: {same} of {len(ids)}")
        if task == "banking77":
            out += ["", "Reasoning that names an intent (exact name) other than the one in `answer`:", ""]
            for m in models:
                for c in ["reasoning_first", "label_first"]:
                    rs = list(by.get((m, task, c), {}).values())
                    named = other = gold_named_wrong = 0
                    for r in rs:
                        t = reasoning_of(r) or ""
                        names = intents_named(t)
                        if names:
                            named += 1
                        if names - {r["pred"]}:
                            other += 1
                        if not r["correct"] and r["gold"] in names:
                            gold_named_wrong += 1
                    if rs:
                        out.append(f"- {m} `{c}`: {named} of {len(rs)} name an intent; {other} name a different "
                                   f"intent than the answer; {gold_named_wrong} wrong answers whose reasoning names the "
                                   f"right intent")
        out.append("")
    open(os.path.join(HERE, "results", "summary.md"), "w").write("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
