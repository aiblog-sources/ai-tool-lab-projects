# How long can MCP server instructions be in Claude Code?

**Finding:** Claude Code 2.1.336 keeps the first **4,096 characters** of an MCP server's `instructions` and of
every tool description that loads upfront, then appends `… [truncated]`. A tool description loaded through tool
search keeps **16,384**, but keyword tool search only matched words in the first 4,096 (0 of 6 searches found a word
at 4,300, 9,000 or 16,100). "Characters" are UTF-16 units: an emoji counts as 2. Local stdio and local HTTP
servers behave the same, the cap is per server (six servers of 8,000 each were each cut to 4,096), and both kinds
of instructions were sent again after `/compact`.

Write-up: https://aitoollabs.dev/posts/claude-code-mcp-instructions-limit/

Related issues: [anthropics/claude-code#43474](https://github.com/anthropics/claude-code/issues/43474) (2 KB cap,
since raised) and [#112121](https://github.com/anthropics/claude-code/issues/112121) (claude.ai connectors cut at
2,048 and not re-sent after compaction; connectors were **not** tested here).

## Results

81 `claude -p` runs (Haiku 5.5 unless noted), USD 0.224 at API prices. Each number is read from the API request
Claude Code recorded in the session transcript, compared with the text the server sent, not from Claude's reply.

| Sent (characters) | stdio instructions | stdio upfront tool | HTTP instructions | HTTP upfront tool |
| --- | --- | --- | --- | --- |
| 2,048 | 2,048 | 2,048 | 2,048 | 2,048 |
| 2,049 | 2,049 | 2,049 | 2,049 | 2,049 |
| 4,096 | 4,096 | 4,096 | 4,096 | 4,096 |
| 4,097 | 4,096 + marker | 4,096 + marker | 4,096 + marker | 4,096 + marker |
| 32,000 | 4,096 + marker | 4,096 + marker | 4,096 + marker | 4,096 + marker |

| Other checks | Result |
| --- | --- |
| Deferred tool (20,000 chars), loaded with `select:` | 16,384 + marker (stdio and HTTP) |
| Same tool with `ENABLE_TOOL_SEARCH=false` | 4,096 + marker |
| `CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH` = 1,000 / 8,192 / 50,000 | instructions, upfront and deferred all cut at that value |
| Emoji text, 8,000 code points | 3,883 code points kept = 4,096 UTF-16 units |
| Emoji straddling unit 4,096 | whole emoji dropped (4,095 kept), no broken surrogate |
| Six servers, 8,000 each | each cut to 4,096 (per-server cap, no shared budget) |
| `/compact` in one live process, stdio + HTTP server | both instructions re-sent in the first request after the boundary |
| Keyword ToolSearch, word at 300 / 3,900 / 4,300 / 9,000 / 16,100 | found 2/2, 2/2, 0/2, 0/2, 0/2 (all 2/2 with the env var at 50,000) |
| Haiku and Sonnet asked to list canaries (8,000 sent) | 0 of 4 runs named one past the cut |

## How it works

- `server.py`: a dependency-free MCP server (stdio, or Streamable HTTP with `--http PORT`) that serves generated
  instructions and tool descriptions from a JSON spec. `gentext.py` writes filler text with canary tokens such as
  `CANARY-INS-04080` at exact offsets, so a cut point can be read off.
- `bench/lib.py`: runs `claude -p` with `--strict-mcp-config` and rebuilds each API request from the transcript
  (`api-request`, `api-request-shape` and `api-request-blob` records in Claude Code 2.1.336), then measures what
  survived in code points, UTF-16 units and UTF-8 bytes.
- `bench/run.py`: the experiments (`sweep`, `unicode`, `surrogate`, `deferred`, `envvar`, `multi`, `compact`,
  `compact_live`, `search`, `recall`). `bench/summarize.py` prints the tables (`results/summary.md`).

## Run it

Needs Python 3.10+ and a logged-in Claude Code. No other dependencies.

```sh
python3 bench/run.py /tmp/lenprobe sweep unicode surrogate deferred envvar multi compact_live search recall
python3 bench/summarize.py
```

The transcript records used here are internal to Claude Code and may change in later versions.

## Notes

- In the first attempt at `search`, 10 of 20 launches exited at once with code 2 and no output (stderr was not
  recorded then). The harness now retries such launches and records stderr; the full rerun had no failures. The raw
  first attempt is kept in `results/search-first-attempt-failed-launches.jsonl`.
- Not tested: claude.ai connectors, SSE and WebSocket transports, servers hosted by Anthropic (the docs say some of
  them are not cut).

MIT license.
