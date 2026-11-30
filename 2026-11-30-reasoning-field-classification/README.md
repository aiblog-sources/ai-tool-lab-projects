# Reasoning before the label in a JSON schema: does it help small models classify?

**Finding:** no. On two classification tasks, a `reasoning` field before the label did not beat a schema with the label
alone, for either Qwen 3.5 0.8B or 2B. Over all four model and task pairs, reasoning-first was right where label-only
was wrong 39 times, and the other way round 44 times (sign test p = 0.66), while each request took 3 to 3.7 times as
long. On math the same change was worth 20 of 50 problems against 0 ([2026-11-14 test](../2026-11-14-reasoning-field-order/)).

Write-up: https://aitoollabs.dev/posts/json-schema-reasoning-field-classification/

Hardware: a 2-core, 4-thread laptop CPU (15 W part), 19 GB RAM, no GPU used. Run on 2026-11-30 with upstream
llama.cpp b11554 (`llama-server`, the same build as the 2026-11-14 math test), two parallel slots, 2 threads, 6 GB
memory cap, 8,192 context. Other programs used 19% to 20% of total CPU when each stage started (`results/server.tsv`).

## Results

Greedy, one run per item. `label_only`, `reasoning_first` and `label_first` send a strict `json_schema`
`response_format` whose `answer` is an enum of the valid labels; `free` asks for two to four sentences of reasoning
and a last line `Answer: <label>`, with no grammar.

**BoolQ** (yes/no question about a Wikipedia passage), first 120 validation items for the 0.8B, first 60 for the 2B:

| Model | `free` | `label_only` | `reasoning_first` | `label_first` | Always "yes" |
| --- | --- | --- | --- | --- | --- |
| Qwen 3.5 0.8B (of 120) | 92 | 95 | 91 | 99 | 82 |
| Qwen 3.5 2B (of 60) | 46 | 48 | 47 | 47 | 45 |

**Banking77** (one customer message, pick one of 77 intents), the first test message of each intent for the 2B (77),
and the first two for the 0.8B (154):

| Model | `free` | `label_only` | `reasoning_first` | `label_first` |
| --- | --- | --- | --- | --- |
| Qwen 3.5 0.8B (of 154) | 46 (26 not a real intent) | 54 | 51 | 49 |
| Qwen 3.5 2B (of 77) | 34 (5 not a real intent) | 37 | 40 | 34 |

No difference between conditions in either table is significant (paired exact sign tests, smallest p = 0.15 for
`reasoning_first` vs `label_first` on BoolQ 0.8B). Mean seconds per request, `label_only` against `reasoning_first`:
4.3 vs 12.7 (BoolQ 0.8B), 9.3 vs 33.7 (BoolQ 2B), 2.4 vs 9.0 (Banking77 0.8B), 4.6 vs 16.8 (Banking77 2B).

Other things in [`results/summary.md`](results/summary.md):

- `label_first` and `label_only` both write the label before anything else, so they differ only in one prompt line.
  They still picked a different label for 6 of 120 BoolQ items and 36 of 154 Banking77 messages on the 0.8B (1 of 60
  and 6 of 77 on the 2B). That is the noise floor of this setup, and it is as large as any gap between conditions.
- BoolQ's first items are mostly "yes", and both models answer "yes" more often than the data does, so neither is far
  above the always-"yes" baseline (0.8B: 95 against 82; 2B: 48 against 45).
- Without the enum grammar, the 0.8B named an intent that does not exist in 26 of 154 free-text replies
  (`currency_support`, `virtual_card`, `transfer`...).
- In 23 of 154 0.8B `reasoning_first` replies, the reasoning named a different intent than the one it then chose.

Every reply: `results/raw.jsonl` (1,644 requests).

**Grading fix after the run:** Banking77 spells one intent `Refund_not_showing_up`. The first version of the
free-text grader lowercased predictions, so it counted 3 free-text replies as invalid or wrong (2 of them right).
`summarize.py` grades every reply again from its text with the fixed `bench.py` `grade()`; the stored `correct` field
in `raw.jsonl` is the original one.

## What it does

`bench.py` sends each item to an OpenAI-compatible `/v1/chat/completions` endpoint under four conditions (temperature 0,
seed 1234, thinking off with `reasoning_effort: none` and `--reasoning off`, at most 512 output tokens):

| Condition | `response_format` schema properties, in declared order |
| --- | --- |
| `free` | none; "explain your reasoning in two to four sentences, then a final line `Answer: <label>`" |
| `label_only` | `answer` (enum) |
| `reasoning_first` | `reasoning` (string), `answer` (enum) |
| `label_first` | `answer` (enum), `reasoning` (string) |

The system prompt holds the task (for Banking77, the list of 77 intent names). The user message holds the item and
ends with one line that differs per condition. That layout keeps everything before the last line identical across
conditions, so llama-server reuses it from the slot's prompt cache: each worker sends one item's four conditions back
to back. In two short smoke tests on the 0.8B, Banking77 went from about 11.5 to 3.8 seconds per request with this layout
(the free-text instruction also changed between them, so take it as rough).

`summarize.py` writes the tables, paired sign tests, how often `label_first` and `label_only` agree, and (Banking77)
how often the reasoning names an intent other than the chosen one.

## How to run it

Needs Python 3 (standard library only), a llama.cpp build with `llama-server` under `vendor/llama.cpp/build/bin/`,
and the two GGUF files from `models.tsv` (bartowski's Q4_K_M) under `models/`.

```bash
python3 fetch_data.py                                   # data/boolq.jsonl, data/banking77.jsonl, labels
ONLY="Qwen 3.5 0.8B" BOOLQ=120 B77=154 ./run.sh         # about 77 minutes here
ONLY="Qwen 3.5 2B" BOOLQ=60 B77=77 ./run.sh             # about 80 minutes here
python3 summarize.py                                    # results/summary.md
```

`run.sh` is resumable: requests already in `results/raw.jsonl` are skipped. The 2B BoolQ stage here was stopped
after 207 of 240 requests (a session time limit) and resumed, so its line in `results/server.tsv` (7.1 minutes)
only covers the last part.

## Data and licenses

- [BoolQ](https://huggingface.co/datasets/google/boolq) (Clark et al., 2019), CC BY-SA 3.0.
- [Banking77](https://huggingface.co/datasets/PolyAI/banking77) (Casanueva et al., 2020), CC BY 4.0.

The datasets are not in this repo; `fetch_data.py` downloads them. Model replies in `results/raw.jsonl` sometimes
quote BoolQ passages (Wikipedia text, CC BY-SA). Code: MIT.
