#!/usr/bin/env python3
"""lenprobe: a dependency-free MCP server whose instructions and tool descriptions are long, generated text with
canary words at known character offsets. Speaks stdio (default) or Streamable HTTP (--http PORT, JSON responses only).

Usage: python3 server.py --spec spec.json [--http 8765]
spec.json: {"name": "probe", "instructions": {...gen...}, "tools": [{"name": "t1", "description": {...gen...},
            "alwaysLoad": false}]}
gen: {"length": 6000, "canaries": [2040, 4090, ...], "alphabet": "ascii" | "accents" | "emoji"}
"""
import argparse, json, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, __import__("os").path.dirname(__file__))
from gentext import generate

def build(spec):
    instr = generate(**spec["instructions"]) if spec.get("instructions") else None
    tools = []
    for t in spec.get("tools", []):
        tool = {"name": t["name"], "description": generate(**t["description"]),
                "inputSchema": {"type": "object", "properties": {"q": {"type": "string"}}}}
        if t.get("alwaysLoad"):
            tool["_meta"] = {"anthropic/alwaysLoad": True}
        tools.append(tool)
    return instr, tools

def handle(msg, instr, tools, name):
    if "id" not in msg:                       # notification
        return None
    m, i = msg.get("method"), msg["id"]
    if m == "initialize":
        res = {"protocolVersion": msg["params"].get("protocolVersion", "2025-06-18"),
               "capabilities": {"tools": {}}, "serverInfo": {"name": name, "version": "1.0.0"}}
        if instr is not None:
            res["instructions"] = instr
        return {"jsonrpc": "2.0", "id": i, "result": res}
    if m == "tools/list":
        return {"jsonrpc": "2.0", "id": i, "result": {"tools": tools}}
    if m == "tools/call":
        return {"jsonrpc": "2.0", "id": i, "result": {"content": [{"type": "text", "text": "ok"}]}}
    if m in ("resources/list", "prompts/list"):
        return {"jsonrpc": "2.0", "id": i, "result": {m.split("/")[0]: []}}
    if m == "ping":
        return {"jsonrpc": "2.0", "id": i, "result": {}}
    return {"jsonrpc": "2.0", "id": i, "error": {"code": -32601, "message": f"no method {m}"}}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--http", type=int)
    a = ap.parse_args()
    spec = json.load(open(a.spec))
    instr, tools = build(spec)
    name = spec.get("name", "probe")
    if a.http:
        class H(BaseHTTPRequestHandler):
            def log_message(self, *x): pass
            def do_GET(self):
                self.send_response(405); self.send_header("Allow", "POST"); self.end_headers()
            def do_DELETE(self):
                self.send_response(200); self.end_headers()
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"null")
                msgs = body if isinstance(body, list) else [body]
                out = [r for r in (handle(x, instr, tools, name) for x in msgs) if r is not None]
                if not out:
                    self.send_response(202); self.end_headers(); return
                data = json.dumps(out if isinstance(body, list) else out[0]).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers(); self.wfile.write(data)
        ThreadingHTTPServer(("127.0.0.1", a.http), H).serve_forever()
    else:
        for line in sys.stdin:
            if not line.strip(): continue
            r = handle(json.loads(line), instr, tools, name)
            if r is not None:
                sys.stdout.write(json.dumps(r) + "\n"); sys.stdout.flush()

if __name__ == "__main__":
    main()
