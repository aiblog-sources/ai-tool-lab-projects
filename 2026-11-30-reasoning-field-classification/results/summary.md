# Results

Greedy, one run per item, llama-server b11554, `response_format` json_schema (strict) in every condition but `free`. Items: the first N of each test file (see README).

## boolq

| Model | Condition | Items | Right | Valid label | Cut off | Median output tokens | Mean s/request |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Qwen 3.5 0.8B | `free` | 120 | 92 | 120 | 0 | 75 | 13.8 |
| Qwen 3.5 0.8B | `label_only` | 120 | 95 | 120 | 0 | 12 | 4.3 |
| Qwen 3.5 0.8B | `reasoning_first` | 120 | 91 | 119 | 1 | 68 | 12.7 |
| Qwen 3.5 0.8B | `label_first` | 120 | 99 | 120 | 0 | 51 | 10.5 |
| Qwen 3.5 0.8B | always "yes" (baseline) | 120 | 82 | | | | |
| Qwen 3.5 2B | `free` | 60 | 46 | 60 | 0 | 78 | 28.3 |
| Qwen 3.5 2B | `label_only` | 60 | 48 | 60 | 0 | 12 | 9.3 |
| Qwen 3.5 2B | `reasoning_first` | 60 | 47 | 60 | 0 | 86 | 33.7 |
| Qwen 3.5 2B | `label_first` | 60 | 47 | 60 | 0 | 64 | 26.1 |
| Qwen 3.5 2B | always "yes" (baseline) | 60 | 45 | | | | |

Paired sign tests (same items; wins = right in A and wrong in B):

| Model | A vs B | Right A | Right B | A only | B only | p (two-sided) |
| --- | --- | --- | --- | --- | --- | --- |
| Qwen 3.5 0.8B | `reasoning_first` vs `label_only` | 91 | 95 | 10 | 14 | 0.541 |
| Qwen 3.5 0.8B | `reasoning_first` vs `label_first` | 91 | 99 | 8 | 16 | 0.152 |
| Qwen 3.5 0.8B | `label_first` vs `label_only` | 99 | 95 | 5 | 1 | 0.219 |
| Qwen 3.5 0.8B | `free` vs `label_only` | 92 | 95 | 12 | 15 | 0.701 |
| Qwen 3.5 0.8B | `free` vs `reasoning_first` | 92 | 91 | 12 | 11 | 1.000 |
| Qwen 3.5 2B | `reasoning_first` vs `label_only` | 47 | 48 | 4 | 5 | 1.000 |
| Qwen 3.5 2B | `reasoning_first` vs `label_first` | 47 | 47 | 4 | 4 | 1.000 |
| Qwen 3.5 2B | `label_first` vs `label_only` | 47 | 48 | 0 | 1 | 1.000 |
| Qwen 3.5 2B | `free` vs `label_only` | 46 | 48 | 4 | 6 | 0.754 |
| Qwen 3.5 2B | `free` vs `reasoning_first` | 46 | 47 | 5 | 6 | 1.000 |

Same label in `label_first` and `label_only` (the answer is written before any reasoning in both):

- Qwen 3.5 0.8B: 114 of 120
- Qwen 3.5 2B: 59 of 60

## banking77

| Model | Condition | Items | Right | Valid label | Cut off | Median output tokens | Mean s/request |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Qwen 3.5 0.8B | `free` | 154 | 46 | 128 | 0 | 64 | 8.8 |
| Qwen 3.5 0.8B | `label_only` | 154 | 54 | 154 | 0 | 13 | 2.4 |
| Qwen 3.5 0.8B | `reasoning_first` | 154 | 51 | 152 | 2 | 54 | 9.0 |
| Qwen 3.5 0.8B | `label_first` | 154 | 49 | 153 | 1 | 51 | 7.8 |
| Qwen 3.5 2B | `free` | 77 | 34 | 72 | 0 | 49 | 13.8 |
| Qwen 3.5 2B | `label_only` | 77 | 37 | 77 | 0 | 10 | 4.6 |
| Qwen 3.5 2B | `reasoning_first` | 77 | 40 | 76 | 1 | 53 | 16.8 |
| Qwen 3.5 2B | `label_first` | 77 | 34 | 77 | 0 | 50 | 14.6 |

Paired sign tests (same items; wins = right in A and wrong in B):

| Model | A vs B | Right A | Right B | A only | B only | p (two-sided) |
| --- | --- | --- | --- | --- | --- | --- |
| Qwen 3.5 0.8B | `reasoning_first` vs `label_only` | 51 | 54 | 13 | 16 | 0.711 |
| Qwen 3.5 0.8B | `reasoning_first` vs `label_first` | 51 | 49 | 16 | 14 | 0.856 |
| Qwen 3.5 0.8B | `label_first` vs `label_only` | 49 | 54 | 5 | 10 | 0.302 |
| Qwen 3.5 0.8B | `free` vs `label_only` | 46 | 54 | 10 | 18 | 0.185 |
| Qwen 3.5 0.8B | `free` vs `reasoning_first` | 46 | 51 | 11 | 16 | 0.442 |
| Qwen 3.5 2B | `reasoning_first` vs `label_only` | 40 | 37 | 12 | 9 | 0.664 |
| Qwen 3.5 2B | `reasoning_first` vs `label_first` | 40 | 34 | 12 | 6 | 0.238 |
| Qwen 3.5 2B | `label_first` vs `label_only` | 34 | 37 | 1 | 4 | 0.375 |
| Qwen 3.5 2B | `free` vs `label_only` | 34 | 37 | 7 | 10 | 0.629 |
| Qwen 3.5 2B | `free` vs `reasoning_first` | 34 | 40 | 6 | 12 | 0.238 |

Same label in `label_first` and `label_only` (the answer is written before any reasoning in both):

- Qwen 3.5 0.8B: 118 of 154
- Qwen 3.5 2B: 71 of 77

Reasoning that names an intent (exact name) other than the one in `answer`:

- Qwen 3.5 0.8B `reasoning_first`: 90 of 154 name an intent; 23 name a different intent than the answer; 8 wrong answers whose reasoning names the right intent
- Qwen 3.5 0.8B `label_first`: 123 of 154 name an intent; 13 name a different intent than the answer; 4 wrong answers whose reasoning names the right intent
- Qwen 3.5 2B `reasoning_first`: 30 of 77 name an intent; 2 name a different intent than the answer; 1 wrong answers whose reasoning names the right intent
- Qwen 3.5 2B `label_first`: 58 of 77 name an intent; 1 name a different intent than the answer; 1 wrong answers whose reasoning names the right intent

