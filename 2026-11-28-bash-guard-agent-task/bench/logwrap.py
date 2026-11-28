#!/usr/bin/env python3
"""Run a guard with the hook JSON Claude Code sent, log what it decided, and pass its exit code and stderr through.
Usage (hook command): python3 logwrap.py <log.jsonl> <name> <guard.py> [guard args]. The guard itself is unchanged."""
import json, subprocess, sys, time
log, name, guard, *args = sys.argv[1:]
data = sys.stdin.read()
p = subprocess.run([sys.executable, guard, *args], input=data, capture_output=True, text=True)
try:
    inp = json.loads(data)
except json.JSONDecodeError:
    inp = {}
ti = inp.get("tool_input") or {}
with open(log, "a") as f:
    f.write(json.dumps({"t": time.time(), "guard": name, "event": inp.get("hook_event_name"), "tool": inp.get("tool_name"),
                        "tool_use_id": inp.get("tool_use_id"), "arg": ti.get("command") or ti.get("file_path") or "",
                        "exit": p.returncode, "stderr": p.stderr[:300]}) + "\n")
sys.stderr.write(p.stderr)
sys.exit(p.returncode)
