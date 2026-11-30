#!/usr/bin/env python3
"""Downloads the two test sets into data/ (standard library only).

  data/boolq.jsonl      first 200 rows of the BoolQ validation split (google/boolq, CC BY-SA 3.0)
  data/banking77.jsonl  the first 2 test rows of each of the 77 intents of Banking77 (PolyAI/banking77, CC BY 4.0),
                        154 rows: the first row of every intent, then the second (test-split order inside each)
  data/banking77-labels.json  the 77 intent names in the dataset's label order

Rows come from the Hugging Face datasets-server API, 100 per request.
"""
import json
import os
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
API = "https://datasets-server.huggingface.co/rows?dataset={ds}&config=default&split={split}&offset={off}&length=100"


def rows(ds, split, total):
    out, feats = [], None
    for off in range(0, total, 100):
        for attempt in range(8):  # the API answers 429 when asked too fast
            try:
                with urllib.request.urlopen(API.format(ds=ds, split=split, off=off), timeout=60) as r:
                    d = json.loads(r.read())
                break
            except urllib.error.HTTPError as e:
                if e.code != 429 or attempt == 7:
                    raise
                time.sleep(15 * (attempt + 1))
        time.sleep(1)
        feats = d["features"]
        out += [x["row"] for x in d["rows"]]
    return out, feats


def main():
    data = os.path.join(HERE, "data")
    os.makedirs(data, exist_ok=True)
    bq, _ = rows("google/boolq", "validation", 200)
    with open(os.path.join(data, "boolq.jsonl"), "w") as f:
        for i, r in enumerate(bq[:200]):
            f.write(json.dumps({"id": i, "question": r["question"], "passage": r["passage"],
                                "gold": "yes" if r["answer"] else "no"}) + "\n")
    b77, feats = rows("PolyAI/banking77", "test", 3080)
    names = next(f for f in feats if f["name"] == "label")["type"]["names"]
    json.dump(names, open(os.path.join(data, "banking77-labels.json"), "w"))
    rounds = [[], []]  # first test row of every intent, then the second, so any prefix of 77 rows is balanced
    seen = {}
    for i, r in enumerate(b77):
        lab = names[r["label"]]
        if seen.get(lab, 0) < 2:
            rounds[seen.get(lab, 0)].append({"id": i, "text": r["text"], "gold": lab})
            seen[lab] = seen.get(lab, 0) + 1
    with open(os.path.join(data, "banking77.jsonl"), "w") as f:
        for row in rounds[0] + rounds[1]:
            f.write(json.dumps(row) + "\n")
    print(f"boolq 200 rows, banking77 {sum(seen.values())} rows over {len(seen)} intents")


if __name__ == "__main__":
    main()
