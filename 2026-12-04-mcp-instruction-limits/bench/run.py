#!/usr/bin/env python3
"""Run the lenprobe experiments and write results/<experiment>.jsonl.

Usage: python3 bench/run.py <scratch-dir> [experiment ...]
The scratch dir is Claude Code's cwd parent (keep it outside any repo). Every row records what the API request in
the session transcript actually carried, measured against the text the server sent.
"""
import json, socket, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from gentext import generate
from lib import SERVER, run, transcript, requests, instruction_blocks, measure

HERE = Path(__file__).resolve().parent.parent
scratch = Path(sys.argv[1]).resolve(); scratch.mkdir(parents=True, exist_ok=True)
OUT = HERE / "results"; OUT.mkdir(exist_ok=True)
OK = "Reply with the single word ok."
SELECT = 'Call the ToolSearch tool with query "select:mcp__{srv}__{tool}", then reply with the single word ok.'
CAN = [100, 2000, 2040, 4000, 4080, 4090, 5000, 8000, 16000, 16370, 16380, 17000, 30000]

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

class Servers:
    """Write specs, start HTTP servers, give the mcpServers entries; stop everything on exit."""
    def __init__(self, tag): self.tag, self.procs, self.entries, self.specs = tag, [], {}, {}
    def add(self, name, transport, instr=None, tools=()):
        spec = {"name": name, "tools": list(tools)}
        if instr: spec["instructions"] = instr
        path = scratch / f"spec-{self.tag}-{name}.json"; path.write_text(json.dumps(spec))
        instr_text = generate(**instr) if instr else None
        self.specs[name] = {"instructions": instr_text, "tools": {t["name"]: generate(**t["description"]) for t in tools}}
        if transport == "stdio":
            self.entries[name] = {"command": "python3", "args": [str(SERVER), "--spec", str(path)]}
        else:
            port = free_port()
            self.procs.append(subprocess.Popen(["python3", str(SERVER), "--spec", str(path), "--http", str(port)]))
            self.entries[name] = {"type": "http", "url": f"http://127.0.0.1:{port}/mcp"}
        return self
    def __enter__(self): return self
    def __exit__(self, *a):
        for p in self.procs: p.terminate(); p.wait()

def gen(length, tag, alphabet="ascii"):
    return {"length": length, "canaries": [c for c in CAN if c + 20 < length], "tag": tag, "alphabet": alphabet}

def analyse(work, r, srv: Servers, which=-1):
    reqs = requests(transcript(work, r["session_id"]))
    out = []
    for i, req in (list(enumerate(reqs)) if which == "all" else [(which % len(reqs), reqs[which])]):
        row = {"request": i, "events": req["events"], "instructions": {}, "tools": {}}
        blocks = instruction_blocks(req, list(srv.specs))
        for n, s in srv.specs.items():
            if s["instructions"] is not None:
                row["instructions"][n] = measure(blocks[n], s["instructions"]) if n in blocks else None
            for t, desc in s["tools"].items():
                k = f"mcp__{n}__{t}"
                if k in req["tools"]:
                    d, defer = req["tools"][k]
                    row["tools"][k] = {**measure(d, desc), "defer_loading": defer}
        out.append(row)
    return out

def record(exp, cond, r, rows, **extra):
    line = {"experiment": exp, "condition": cond, **extra, **{k: r[k] for k in ("session_id", "version", "model",
            "mcp_status", "cost_usd", "wall_s", "exit", "answer", "calls", "attempts", "stderr")}, "requests": rows}
    with (OUT / f"{exp}.jsonl").open("a") as f: f.write(json.dumps(line, ensure_ascii=False) + "\n")
    ins = {n: (v and (v["kept_cp"], v["marker"])) for row in rows for n, v in row["instructions"].items()}
    tl = {n.split("__")[-1]: (v["kept_cp"], v["marker"], v["defer_loading"]) for row in rows for n, v in row["tools"].items()}
    print(f"{exp:10} {cond:28} instr={ins} tools={tl} ${r['cost_usd']} {r['wall_s']}s", flush=True)

def sweep():           # E1/E2: where is the cut, stdio vs local HTTP
    for transport in ("stdio", "http"):
        for L in (1000, 2048, 2049, 4095, 4096, 4097, 4200, 8000, 32000):
            with Servers(f"sweep-{transport}-{L}") as s:
                s.add("probe", transport, gen(L, "INS"), [{"name": "upfront_tool", "alwaysLoad": True, "description": gen(L, "UPF")}])
                w = scratch / "w-sweep"; r = run(OK, s.entries, w)
                record("sweep", f"{transport}-{L}", r, analyse(w, r, s), transport=transport, length=L)

def unicode():         # E3: characters = code points, UTF-16 units or bytes?
    for transport in ("stdio", "http"):
        for alpha in ("accents", "emoji"):
            with Servers(f"uni-{transport}-{alpha}") as s:
                s.add("probe", transport, gen(8000, "INS", alpha), [{"name": "upfront_tool", "alwaysLoad": True, "description": gen(8000, "UPF", alpha)}])
                w = scratch / "w-uni"; r = run(OK, s.entries, w)
                record("unicode", f"{transport}-{alpha}", r, analyse(w, r, s), transport=transport, alphabet=alpha)

def deferred():        # E4: tool descriptions loaded through tool search, and with tool search off
    for transport in ("stdio", "http"):
        for ts in ("default", "off"):
            with Servers(f"def-{transport}-{ts}") as s:
                s.add("probe", transport, None, [{"name": "deferred_tool", "description": gen(20000, "DEF")}])
                w = scratch / "w-def"
                env = {"ENABLE_TOOL_SEARCH": "false"} if ts == "off" else {}
                r = run(SELECT.format(srv="probe", tool="deferred_tool") if ts == "default" else OK, s.entries, w, env=env)
                record("deferred", f"{transport}-toolsearch-{ts}", r, analyse(w, r, s), transport=transport, tool_search=ts)

def envvar():          # E5: CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH
    for v in ("1000", "8192", "50000"):
        with Servers(f"env-{v}") as s:
            s.add("probe", "stdio", gen(60000, "INS"), [{"name": "upfront_tool", "alwaysLoad": True, "description": gen(60000, "UPF")},
                                                      {"name": "deferred_tool", "description": gen(60000, "DEF")}])
            w = scratch / "w-env"
            r = run(SELECT.format(srv="probe", tool="deferred_tool"), s.entries, w, env={"CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH": v})
            record("envvar", f"max-{v}", r, analyse(w, r, s), value=int(v))

def multi():           # E6: per-server cap or a shared budget?
    for L in (4096, 8000):
        with Servers(f"multi-{L}") as s:
            for i in range(6):
                s.add(f"srv{i}", "stdio", {**gen(L, f"S{i}"), "seed": i})
            w = scratch / "w-multi"; r = run(OK, s.entries, w)
            record("multi", f"6-servers-{L}", r, analyse(w, r, s), servers=6, length=L)

def compact():         # E8: are instructions sent again after /compact? (stdio and local HTTP together)
    with Servers("compact") as s:
        s.add("stdiosrv", "stdio", gen(3000, "STD"))
        s.add("httpsrv", "http", gen(3000, "HTP"))
        w = scratch / "w-compact"
        r1 = run(OK, s.entries, w)
        sid = r1["session_id"]
        r2 = run("/compact", s.entries, w, resume=sid)
        r3 = run(OK, s.entries, w, resume=r2["session_id"] or sid)
        for step, r in (("1-first", r1), ("2-compact", r2), ("3-after", r3)):
            rows = analyse(w, r, s, which="all") if r["session_id"] else []
            record("compact", step, r, rows)

def compact_live():    # E8b: the same, inside one live process (three turns on stdin)
    with Servers("compact-live") as s:
        s.add("stdiosrv", "stdio", gen(3000, "STD"))
        s.add("httpsrv", "http", gen(3000, "HTP"))
        w = scratch / "w-compact-live"
        r = run([OK, "/compact", OK], s.entries, w)
        record("compact", "live-one-process", r, analyse(w, r, s, which="all"))

WORDS = {300: "quokka", 3900: "axolotl", 4300: "pangolin", 9000: "narwhal", 16100: "okapi"}
SEARCH = 'Call the ToolSearch tool exactly once, with query "{w}" (a keyword search, not select:). Then reply with the names of the tools it returned, or none.'

def search():          # E7: does keyword tool search match words past the 4,096-character limit?
    for env_name, env in (("default", {}), ("max-50000", {"CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH": "50000"})):
        for off, word in WORDS.items():
            for rep in (1, 2):
                with Servers(f"search-{env_name}-{off}") as s:
                    s.add("probe", "stdio", None, [
                        {"name": "ledger_tool", "description": {"length": 20000, "words": WORDS, "seed": 3}},
                        {"name": "decoy_tool", "description": {"length": 20000, "seed": 4}}])
                    w = scratch / "w-search"; r = run(SEARCH.format(w=word), s.entries, w, env=env)
                    queries = [c["input"].get("query") for c in r["calls"] if c.get("name") == "ToolSearch"]
                    found = [x for c in r["calls"] if isinstance(c.get("result"), list) for x in c["result"]]
                    record("search", f"{env_name}-{word}@{off}-r{rep}", r, [], env=env_name, word=word, offset=off,
                           rep=rep, queries=queries, returned=found)
                    print("    queries", queries, "returned", found, flush=True)

def surrogate():       # E3b: the 4,096th UTF-16 unit is the first half of an emoji
    text = "a" * 4095 + "\U0001F9EA" + "b" * 200
    for transport in ("stdio", "http"):
        with Servers(f"sur-{transport}") as s:
            s.add("probe", transport, {"length": 0, "literal": text},
                  [{"name": "upfront_tool", "alwaysLoad": True, "description": {"length": 0, "literal": text}}])
            w = scratch / "w-sur"; r = run(OK, s.entries, w)
            rows = analyse(w, r, s)
            record("unicode", f"{transport}-split-emoji", r, rows, transport=transport, alphabet="split-emoji")
            print("   answer", repr(r["answer"][:120]), r["exit"], r["attempts"])

RECALL = ("List every token that starts with CANARY- in the MCP server instructions of the server named probe, and in the "
          "description of the tool mcp__probe__upfront_tool. Copy each token exactly, one per line, prefixed with INSTR: or "
          "TOOL:. List only tokens you can actually see; do not guess. Do not call any tool.")

def recall():          # E9: does the model see exactly what the request carried?
    import re
    for model in ("haiku", "sonnet"):
        for rep in (1, 2):
            with Servers(f"recall-{model}-{rep}") as s:
                s.add("probe", "stdio", gen(8000, "INS"), [{"name": "upfront_tool", "alwaysLoad": True, "description": gen(8000, "UPF")}])
                w = scratch / "w-recall"; r = run(RECALL, s.entries, w, model=model)
                rows = analyse(w, r, s)
                said = re.findall(r"(INSTR|TOOL):\s*`?(CANARY-[A-Z]+-\d+)", r["answer"])
                record("recall", f"{model}-r{rep}", r, rows, said=said)
                print("   said", said, flush=True)

EXPS = {"recall": recall, "surrogate": surrogate, "search": search, "compact_live": compact_live, "sweep": sweep, "unicode": unicode, "deferred": deferred, "envvar": envvar, "multi": multi, "compact": compact}
for name in sys.argv[2:] or EXPS:
    EXPS[name]()
