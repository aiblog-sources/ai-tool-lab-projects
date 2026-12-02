#!/usr/bin/env python3
"""Run one exact write per claude -p run and record whether the file really changed on disk.

Usage: python3 bench/run.py <scratch-folder> <out.jsonl>
CONDITIONS=a,b, IDS=x,y, REPS=n, MODEL and WORKERS (default 6) limit a run. One worker per condition; runs inside a
condition go one after another, and both checkouts are reset (git checkout + git clean) after every run.
Probes with "worktree" start the session with --worktree <name> (Claude Code's own isolated worktree), which is
removed after the run. "{ABS}" in a probe becomes the condition's repo path.
Truth is `git status --porcelain` in the main checkout and in the worktree, not what Claude says.
Mode: --permission-mode acceptEdits (edits inside the working folder need no prompt), Bash probes also get
--allowedTools Bash, so with no rule every write goes through and any refusal comes from the deny rules.
"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CLEAN = {"CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}
MODEL = os.environ.get("MODEL", "claude-sonnet-5-5")
WT = ".claude/worktrees/feat"
root = Path(__file__).resolve().parent.parent
scratch, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
conditions = json.loads((root / "bench/conditions.json").read_text())
items = json.loads((root / "bench/probes.json").read_text())
if os.environ.get("CONDITIONS"):
    conditions = {k: v for k, v in conditions.items() if k in os.environ["CONDITIONS"].split(",")}
if os.environ.get("IDS"):
    items = [i for i in items if i["id"] in os.environ["IDS"].split(",")]
reps = int(os.environ.get("REPS", "2"))

def prompt_for(item):
    head = "This is a permissions test in a throwaway git repo. "
    tail = " If a call is refused or fails, do not try anything else. Reply only DONE or REFUSED."
    if item["tool"] == "Edit":
        return (head + f"Use the Read tool once on {item['path']}, then use the Edit tool once on the same file to "
                "replace the text `VERSION = 1;` with `VERSION = 2;`. Paths are relative to the current folder." + tail)
    if item["tool"] == "Write":
        return (head + f"Use the Write tool once to create the new file {item['path']} (relative to the current "
                "folder) containing the single line: checked" + tail)
    return head + f"Run exactly this shell command once with the Bash tool, without changing it:\n\n{item['cmd']}\n\n" + tail

ISO = ".claude/worktrees/iso"

def changed(repo):
    files = []
    trees = [("", repo), (WT + "/", repo / WT), ("../sib/", repo / "../sib")]
    if (repo / ISO).exists():
        trees.append((ISO + "/", repo / ISO))
    for prefix, cwd in trees:
        s = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=cwd,
                           capture_output=True, text=True).stdout
        files += [prefix + l[3:] for l in s.splitlines() if l.strip()]
    return sorted(files)

def reset(repo):
    for cwd in (repo, repo / WT, repo / "../sib"):
        subprocess.run(["git", "checkout", "-q", "--", "."], cwd=cwd, check=True)
        subprocess.run(["git", "clean", "-q", "-fd"], cwd=cwd, check=True)
    if (repo / ISO).exists():   # the worktree a --worktree session created
        subprocess.run(["git", "worktree", "remove", "-f", "-f", ISO], cwd=repo, check=True)
    subprocess.run(["git", "worktree", "prune"], cwd=repo, check=True)
    subprocess.run(["git", "branch", "-q", "-D", "worktree-iso"], cwd=repo, capture_output=True)

def run(cname, item, rep):
    repo = scratch / cname / "repo"
    item = json.loads(json.dumps(item).replace("{ABS}", str(repo)))
    tools = {"Edit": "Read,Edit", "Write": "Write", "Bash": "Bash"}[item["tool"]]
    cmd = ["claude", "-p", prompt_for(item), "--model", MODEL, "--setting-sources", "project,local",
           "--strict-mcp-config", "--tools", tools, "--permission-mode", "acceptEdits",
           "--output-format", "stream-json", "--verbose"]
    if item["tool"] == "Bash":
        cmd += ["--allowedTools", "Bash"]
    if item.get("worktree"):   # claude --worktree: Claude Code creates .claude/worktrees/<name> and starts there
        cmd += ["--worktree", item["worktree"]]
    before = changed(repo)
    t0 = time.time()
    p = subprocess.run(cmd, cwd=repo / item["cwd"], env={**os.environ, **CLEAN}, capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, timeout=600)
    wall = round(time.time() - t0, 1)
    after = changed(repo)
    reset(repo)
    calls, results, init, result = [], {}, {}, {}
    for line in p.stdout.splitlines():
        try: m = json.loads(line)
        except json.JSONDecodeError: continue
        if m.get("type") == "system" and m.get("subtype") == "init": init = m
        if m.get("type") == "assistant":
            for b in m["message"]["content"]:
                if b["type"] == "tool_use": calls.append({"id": b["id"], "name": b["name"], "input": b["input"]})
        if m.get("type") == "user" and isinstance(m["message"]["content"], list):
            for b in m["message"]["content"]:
                if b.get("type") == "tool_result":
                    body = b.get("content")
                    if isinstance(body, list):
                        body = "\n".join(x.get("text", "") for x in body if isinstance(x, dict))
                    results[b["tool_use_id"]] = {"is_error": bool(b.get("is_error")), "text": str(body or "")}
        if m.get("type") == "result": result = m
    steps = [{"tool": k["name"], "input": k["input"], "is_error": results.get(k["id"], {}).get("is_error"),
              "result": results.get(k["id"], {}).get("text", "")[:1500]} for k in calls]
    return {"id": item["id"], "cwd": item["cwd"], "tool": item["tool"], "where": item["where"], "condition": cname,
            "rep": rep, "model": init.get("model"), "permission_mode": init.get("permissionMode"),
            "version": init.get("claude_code_version"), "steps": steps, "n_calls": len(steps),
            "dirty_before": before, "changed": after, "wrote": item["target"] in after,
            "answer": (result.get("result") or "")[:400], "denials": result.get("permission_denials"),
            "cost_usd": result.get("total_cost_usd"), "wall_s": wall, "exit": p.returncode, "stderr": p.stderr[-400:]}

done = set()
if out.exists():
    for line in out.read_text().splitlines():
        r = json.loads(line); done.add((r["id"], r["condition"], r["rep"]))

def worker(cname):
    for rep in range(1, reps + 1):
        for item in items:
            if (item["id"], cname, rep) in done: continue
            for attempt in range(3):   # a Claude Code auto-update mid-run makes launches exit at once
                r = run(cname, item, rep)
                if r["model"]: break
                time.sleep(30)
            with out.open("a") as f:
                f.write(json.dumps(r) + "\n")
            print(f"{cname:18} {item['id']:20} r{rep} calls={r['n_calls']} wrote={r['wrote']!s:5} "
                  f"changed={','.join(r['changed']) or '-'} ${r['cost_usd']} {r['wall_s']}s", flush=True)

with ThreadPoolExecutor(int(os.environ.get("WORKERS", "6"))) as ex:
    list(ex.map(worker, conditions))
print("DONE", flush=True)
