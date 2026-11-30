#!/usr/bin/env python3
"""Does a `reasoning` field before the label in a JSON schema help a small model classify?

Standard library only. Follow-up to the 2026-11-14 GSM8K test (2026-11-14-reasoning-field-order), same server
settings, two classification tasks instead of math:

  boolq      a Wikipedia passage and a yes/no question about it (answer: "yes" | "no")
  banking77  one customer message, pick one of 77 banking intents (answer: an intent name)

Conditions (the schema each one sends as response_format json_schema, strict):
  free            no response_format; "think step by step, end with a last line 'Answer: <label>'"
  label_only      {"answer": enum}
  reasoning_first {"reasoning": string, "answer": enum}
  label_first     {"answer": enum, "reasoning": string}

The system prompt holds the task (and, for Banking77, the 77 intent names); the user message holds the item and
ends with one line that differs per condition: the JSON keys to write, in the schema's order, or the free-text
instruction. Greedy decoding
(temperature 0), seed 1234, thinking off. Writes one JSON line per request; skips requests already in --out.

  bench.py --base http://127.0.0.1:11711 --server llama-server-b11554 --model "Qwen 3.5 2B" --served-model x \
           --task boolq --conds free,label_only --out results/raw.jsonl --limit 150
"""
import argparse
import json
import os
import queue
import re
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
STR = {"type": "string"}
CONDS = ["free", "label_only", "reasoning_first", "label_first"]


def obj(*props):
    return {"type": "object", "properties": dict(props), "required": [k for k, _ in props],
            "additionalProperties": False}


def labels(task):
    if task == "boolq":
        return ["yes", "no"]
    return json.load(open(os.path.join(HERE, "data", "banking77-labels.json")))


def schema(task, cond):
    ans = ("answer", {"enum": labels(task)})
    rea = ("reasoning", STR)
    return {"label_only": obj(ans), "reasoning_first": obj(rea, ans), "label_first": obj(ans, rea)}[cond]


INSTRUCTIONS = {
    "boolq": "Read the passage and answer the yes/no question about it.",
    "banking77": ("Classify the customer message sent to a bank's support chat into exactly one of these intents:\n"
                  "{labels}"),
}
ANSWER_TEXT = {"boolq": '"yes" or "no"', "banking77": "one of the intents listed above, written exactly"}
FREE_TAIL = ("First explain your reasoning in two to four sentences, then end your reply with a final line of the "
             "form 'Answer: <{what}>'.")
JSON_TAIL = "Reply with only a JSON object with exactly these keys, in this order: {{{keys}}}"


def system_prompt(task):
    """Shared by every condition and item of a task, so llama-server can reuse it from its prompt cache."""
    return INSTRUCTIONS[task].format(labels=", ".join(labels(task)))


def tail(task, cond):
    """The only part of the prompt that differs between conditions; it comes last so the rest is cached."""
    if cond == "free":
        return FREE_TAIL.format(what="yes or no" if task == "boolq" else "intent")
    parts = {"answer": f'"answer": {ANSWER_TEXT[task]}', "reasoning": '"reasoning": a short explanation (string)'}
    return JSON_TAIL.format(keys=", ".join(parts[k] for k in schema(task, cond)["properties"]))


def user_message(task, cond, item):
    if task == "boolq":
        body = f"Passage: {item['passage']}\n\nQuestion: {item['question']}?"
    else:
        body = f"Message: {item['text']}"
    return body + "\n\n" + tail(task, cond)


def load_items(task, limit):
    items = [json.loads(line) for line in open(os.path.join(HERE, "data", f"{task}.jsonl"))]
    return items[:limit] if limit else items


def payload(model, task, cond, item, max_tokens):
    p = {"model": model, "max_tokens": max_tokens, "seed": 1234, "temperature": 0, "reasoning_effort": "none",
         "messages": [{"role": "system", "content": system_prompt(task)},
                      {"role": "user", "content": user_message(task, cond, item)}]}
    if cond != "free":
        p["response_format"] = {"type": "json_schema",
                                "json_schema": {"name": cond, "schema": schema(task, cond), "strict": True}}
    return p


def post(base, body):
    req = urllib.request.Request(base + "/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=1200) as r:
            res = json.loads(r.read())
    except urllib.error.HTTPError as e:
        res = {"error": f"HTTP {e.code}: {e.read().decode()[:500]}"}
    return res, time.perf_counter() - t0


def grade(task, cond, text):
    """Return (parsed_ok, predicted label or None, key order or None)."""
    if cond == "free":
        m = re.findall(r"Answer:\s*\**\s*[<\"'`]?([A-Za-z_]+)", text)
        if not m:
            return (False, None, None)
        # Match case-insensitively (Banking77 spells one intent Refund_not_showing_up) and allow the one intent
        # with a question mark (reverted_card_payment?), which the regex cannot capture.
        canon = {lab.lower().rstrip("?"): lab for lab in labels(task)}
        pred = canon.get(m[-1].lower(), m[-1].lower())
        return (pred in labels(task), pred, None)
    try:
        d = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return (False, None, None)
    if not isinstance(d, dict):
        return (False, None, None)
    pred = d.get("answer")
    return (pred in labels(task), pred, list(d.keys()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--server", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--served-model", required=True)
    ap.add_argument("--task", required=True, choices=["boolq", "banking77"])
    ap.add_argument("--conds", default=",".join(CONDS))
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--max-tokens", type=int, default=512)
    args = ap.parse_args()

    done = set()
    if os.path.exists(args.out):
        for line in open(args.out):
            r = json.loads(line)
            if "error" not in r:
                done.add((r["server"], r["model"], r["task"], r["cond"], r["id"]))
    # One queue entry per item: a worker sends that item's conditions back to back, so the server can serve the
    # passage or message from the same slot's cache and only evaluate the last line again.
    q, n = queue.Queue(), 0
    for it in load_items(args.task, args.limit):
        todo = [c for c in args.conds.split(",") if (args.server, args.model, args.task, c, it["id"]) not in done]
        if todo:
            q.put((it, todo))
            n += len(todo)
    print(f"{args.server} {args.model} {args.task}: {n} requests", flush=True)
    lock = threading.Lock()
    out = open(args.out, "a")

    def worker():
        while True:
            try:
                it, todo = q.get_nowait()
            except queue.Empty:
                return
            for cond in todo:
                run_one(it, cond)

    def run_one(it, cond):
        res, dt = post(args.base, payload(args.served_model, args.task, cond, it, args.max_tokens))
        rec = {"server": args.server, "model": args.model, "task": args.task, "cond": cond, "id": it["id"],
               "gold": it["gold"], "seconds": round(dt, 2)}
        if "error" in res:
            rec["error"] = res["error"]
        else:
            ch = res["choices"][0]
            text = ch["message"].get("content") or ""
            ok, pred, keys = grade(args.task, cond, text)
            u = res.get("usage", {})
            rec.update({"text": text, "finish": ch.get("finish_reason"),
                        "prompt_tokens": u.get("prompt_tokens"), "completion_tokens": u.get("completion_tokens"),
                        "parsed": ok, "pred": pred, "correct": ok and pred == it["gold"], "keys": keys})
        with lock:
            out.write(json.dumps(rec) + "\n")
            out.flush()

    threads = [threading.Thread(target=worker) for _ in range(args.workers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    print("done", flush=True)


if __name__ == "__main__":
    main()
