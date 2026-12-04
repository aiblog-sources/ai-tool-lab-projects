"""Run `claude -p` against lenprobe servers and read back, from the session transcript, what each API request
carried: every MCP server's instructions block and every MCP tool description.

Claude Code 2.1.336 writes `api-request`, `api-request-shape` and `api-request-blob` records into the session
transcript (~/.claude/projects/<cwd>/<session>.jsonl). A request's messages are its base request's messages
cut to `keep`, plus the blobs in `tail`; its system prompt and tools are in the shape with the same hash.
"""
import json, os, re, subprocess, time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
SERVER = HERE / "server.py"
CLEAN = {"CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}
MARK = "… [truncated]"
CANARY = re.compile(r"CANARY-[A-Z0-9]+-\d{5}")

def server_entry(name, spec_path, transport, port=None):
    if transport == "stdio":
        return {"command": "python3", "args": [str(SERVER), "--spec", str(spec_path)]}
    return {"type": "http", "url": f"http://127.0.0.1:{port}/mcp"}

def run(prompt, servers, work, model="haiku", env=None, resume=None, extra=()):
    for attempt in range(4):   # launches sometimes exit at once with code 2 and no output; retry
        r = run_once(prompt, servers, work, model, env, resume, extra)
        if r["session_id"] and r["exit"] == 0: return {**r, "attempts": attempt + 1}
        time.sleep(20)
    return {**r, "attempts": attempt + 1}

def run_once(prompt, servers, work, model="haiku", env=None, resume=None, extra=()):
    """servers: {name: entry}. prompt may be a list: then all turns go to ONE process as stream-json input
    (so a /compact in the middle happens inside a live session). Returns the parsed stream-json result."""
    work = Path(work); work.mkdir(parents=True, exist_ok=True)
    cfg = work.parent / f"mcp-{work.name}.json"
    cfg.write_text(json.dumps({"mcpServers": servers}))
    turns = prompt if isinstance(prompt, list) else None
    cmd = ["claude", "-p", *([] if turns else [prompt]), "--model", model, "--mcp-config", str(cfg), "--strict-mcp-config",
           "--setting-sources", "project", "--output-format", "stream-json", "--verbose", *extra]
    if resume: cmd += ["--resume", resume]
    if turns: cmd += ["--input-format", "stream-json"]
    t0 = time.time()
    p = subprocess.run(cmd, cwd=work, env={**os.environ, **CLEAN, **(env or {})}, capture_output=True, text=True,
                       timeout=600,
                       **({"input": "".join(json.dumps({"type": "user", "message": {"role": "user", "content": t}}) + "\n"
                                            for t in turns)} if turns else {"stdin": subprocess.DEVNULL}))
    res, calls, init = {}, [], {}
    for line in p.stdout.splitlines():
        try: m = json.loads(line)
        except json.JSONDecodeError: continue
        if m.get("type") == "system" and m.get("subtype") == "init": init = m
        if m.get("type") == "assistant":
            calls += [{"name": b["name"], "input": b["input"]} for b in m["message"]["content"] if b["type"] == "tool_use"]
        if m.get("type") == "user" and isinstance(m["message"].get("content"), list):
            for b in m["message"]["content"]:
                if b.get("type") == "tool_result":
                    c = b.get("content")
                    calls.append({"result": [x.get("tool_name") for x in c if isinstance(x, dict) and x.get("type") == "tool_reference"]
                                  if isinstance(c, list) else str(c)[:200]})
        if m.get("type") == "result":
            res = {**m, "total_cost_usd": (res.get("total_cost_usd") or 0) + (m.get("total_cost_usd") or 0),
                   "result": (res.get("result", "") + " | " if res else "") + (m.get("result") or "")}
    return {"session_id": res.get("session_id") or init.get("session_id"), "answer": res.get("result", ""),
            "cost_usd": res.get("total_cost_usd"), "wall_s": round(time.time() - t0, 2), "calls": calls,
            "mcp_status": {s["name"]: s.get("status") for s in init.get("mcp_servers", [])},
            "version": init.get("claude_code_version"), "model": init.get("model"), "exit": p.returncode,
            "stderr": p.stderr[-400:]}

def transcript(work, session_id):
    d = Path.home() / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(Path(work).resolve()))
    return d / f"{session_id}.jsonl"

def texts(o):
    if isinstance(o, str): yield o
    elif isinstance(o, dict):
        for v in o.values(): yield from texts(v)
    elif isinstance(o, list):
        for v in o: yield from texts(v)

def requests(path):
    """Yield one dict per API request: {id, ts, system_and_messages: [str], tools: {name: (desc, defer)}, events}."""
    blobs, shapes, reqs, msgs_of, events = {}, {}, [], {}, []
    for line in open(path):
        m = json.loads(line)
        t = m.get("type")
        if t == "api-request-blob": blobs[m["hash"]] = m["message"]
        elif t == "api-request-shape": shapes[m["shapeHash"]] = m["shape"]
        elif t == "api-request":
            base = msgs_of.get(m.get("base"), [])
            msgs = base[: m.get("keep", 0)] + [blobs.get(h, {"role": "assistant", "content": "(assistant turn, not stored as a blob)"}) for h in m.get("tail", [])]
            msgs_of[m["id"]] = msgs
            sh = shapes[m["shapeHash"]]
            tools = {x["name"]: (x.get("description", ""), bool(x.get("defer_loading")))
                     for x in sh.get("tools", []) if x.get("name", "").startswith("mcp__")}
            reqs.append({"id": m["id"], "ts": m["timestamp"], "events": list(events),
                         "texts": list(texts(sh.get("system"))) + list(texts(msgs)), "tools": tools})
            events.clear()
        elif t == "system" and m.get("subtype") == "compact_boundary": events.append("compact_boundary")
        elif t == "attachment" and (m.get("attachment") or {}).get("type") == "mcp_instructions_delta":
            a = m["attachment"]; events.append(f"mcp_instructions_delta+{a.get('addedNames')}-{a.get('removedNames')}")
    return reqs

def instruction_blocks(req, names):
    """Server name -> instructions body as sent (lenprobe bodies are one line, so the body ends at a newline)."""
    out = {}
    for s in req["texts"]:
        for n in names:
            for mm in re.finditer(rf"(?:^|\n)## {re.escape(n)}\n([^\n]*)", s):
                out.setdefault(n, mm.group(1))
    return out

def measure(sent, original):
    """How much of `original` survived in `sent`: kept prefix length in code points, UTF-16 units and UTF-8 bytes."""
    marked = sent.endswith(MARK)
    body = sent[: -len(MARK)] if marked else sent
    if not original.startswith(body):
        # the cut may split a surrogate pair or a byte sequence: find the longest common prefix
        k = 0
        while k < min(len(body), len(original)) and body[k] == original[k]: k += 1
        prefix_ok = False
    else:
        k, prefix_ok = len(body), True
    kept = original[:k]
    return {"sent_len": len(sent), "kept_cp": k, "kept_utf16": len(kept.encode("utf-16-le")) // 2,
            "kept_bytes": len(kept.encode()), "orig_cp": len(original), "orig_utf16": len(original.encode("utf-16-le")) // 2,
            "marker": marked, "prefix_ok": prefix_ok, "body_tail": body[-12:],
            "canaries": CANARY.findall(sent)}
