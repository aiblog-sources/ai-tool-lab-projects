#!/usr/bin/env python3
"""Asks Claude models the questions this project measures, before showing them any measurement, and saves the
replies under ai/<model>-r<rep>/ (reply.md + answers.json). The question asks for a JSON block at the end so the
answers can be compared with results/bench.json mechanically (tools/summary.py does that).

Runs `claude -p` with no tools, no MCP servers, no settings and no CLAUDE.md, from /tmp.
usage: ask_ai.py [--reps 3] [--models claude-haiku-5-5,claude-sonnet-5-5,claude-opus-5-5]
"""
import argparse
import json
import os
import re
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
ENV = dict(os.environ, CLAUDE_CODE_DISABLE_CLAUDE_MDS="1", CLAUDE_CODE_DISABLE_AUTO_MEMORY="1")
SYSTEM = "You are an experienced Sega Mega Drive / Genesis homebrew developer who knows SGDK well. Answer concisely."
QUESTION = """I'm writing a Mega Drive game in C with SGDK 2.09 (NTSC, 60 fps). My game loop is CPU-bound on the
68000, so I want to know how much 68000 time the sound side takes away from my game code. I mean time lost on
the 68000 itself (interrupt work, bus requests, any wait states), not Z80 time.

Give your best estimate for each case, as a percentage of one NTSC frame of 68000 time:
a) XGM2 driver loaded, nothing playing
b) XGM2 playing FM + PSG music, no PCM
c) XGM2 playing the same music plus 3 PCM channels (13.3 kHz samples, all 3 playing all the time)
d) The legacy XGM driver (XGM_ functions) loaded, nothing playing
e) The 4-channel PCM driver (SND_PCM4_) loaded, playing 3 samples
f) The single-channel PCM driver (SND_PCM_) playing one 13.4 kHz sample

And two yes/no questions:
g) In case c, does the music keep its normal tempo?
h) If I also DMA 6 KB to VRAM every frame (in VBlank, SGDK's DMA queue, default settings), does the XGM2 PCM
   playback rate change? If yes, by how many percent?

Explain briefly, then end your reply with exactly one JSON block like this:
```json
{"a": 0.0, "b": 0.0, "c": 0.0, "d": 0.0, "e": 0.0, "f": 0.0, "g": "yes", "h_changes": "no", "h_pct": 0.0}
```"""
DEFAULT_MODELS = "claude-haiku-5-5,claude-sonnet-5-5,claude-opus-5-5"


def ask(model):
    for attempt in range(4):
        t0 = time.time()
        p = subprocess.run(
            ["claude", "-p", "--model", model, "--system-prompt", SYSTEM, "--tools", "", "--strict-mcp-config",
             "--setting-sources", "", "--output-format", "json"],
            input=QUESTION, capture_output=True, text=True, env=ENV, cwd="/tmp", timeout=900)
        try:
            d = json.loads(p.stdout)
            if model not in d.get("modelUsage", {}) or d.get("is_error"):
                raise ValueError(f"model {list(d.get('modelUsage', {}))} error {d.get('is_error')}")
            d["wall_s"] = round(time.time() - t0, 2)
            return d
        except (ValueError, json.JSONDecodeError) as e:
            print(f"  retry ({e}; exit {p.returncode}; stderr {p.stderr[:200]!r})", flush=True)
            time.sleep(20 * (attempt + 1))
    raise RuntimeError("claude -p failed 4 times")


def parse(text):
    blocks = re.findall(r"```json\s*\n(.*?)```", text, re.S)
    try:
        return json.loads(blocks[-1]) if blocks else None
    except json.JSONDecodeError:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--models", default=DEFAULT_MODELS)
    a = ap.parse_args()
    for model in a.models.split(","):
        for rep in range(1, a.reps + 1):
            d = HERE / "ai" / f"{model.replace('claude-', '')}-r{rep}"
            if (d / "answers.json").exists():
                continue
            d.mkdir(parents=True, exist_ok=True)
            res = ask(model)
            text = res.get("result", "")
            (d / "reply.md").write_text(text)
            ans = parse(text)
            (d / "answers.json").write_text(json.dumps(dict(model=model, rep=rep, answers=ans,
                                                            cost_usd=res.get("total_cost_usd"),
                                                            wall_s=res["wall_s"]), indent=1))
            print(f"{model} r{rep}: {ans} (USD {res.get('total_cost_usd')}, {res['wall_s']} s)", flush=True)


if __name__ == "__main__":
    main()
