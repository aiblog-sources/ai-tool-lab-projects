# Claude Code: deny edits to the main checkout but keep worktrees writable

**Finding:** no `!` exception reopens `.claude/worktrees/` under a deny rule that covers the whole checkout (8 rule
shapes, 0 of 14 worktree writes in each), but one absolute rule that skips dot-folders does the whole job. In
Claude Code 2.1.334, `"deny": ["Edit(//<path to the checkout>/[a-zA-Z0-9_-]*)"]` blocked 10 of 10 writes to the main
checkout (Edit, Write, `sed -i`, `>>`) and let 20 of 20 worktree writes through, including from a `claude --worktree`
session, whose built-in isolation still let a shell append into the main checkout.

Write-up: https://aitoollabs.dev/posts/claude-code-deny-edits-except-worktrees/

This answers [anthropics/claude-code#82322](https://github.com/anthropics/claude-code/issues/82322) ("Cannot protect
the main checkout from agent writes") with measurements. It follows the Read-rule tests in
[`2026-11-20-claude-code-deny-rule-exceptions`](../2026-11-20-claude-code-deny-rule-exceptions/).

## Results

One exact write per `claude -p` run (Sonnet 5.5, `--permission-mode acceptEdits`, Bash probes with
`--allowedTools Bash`), 17 rule sets x 17 probes x 2 reps = 578 runs. Every rep agreed with the other. "Went
through" means `git status` showed the file changed, not that Claude said so. Rules live in the main checkout's
`.claude/settings.local.json`. `<abs>` is the checkout's absolute path, so `Edit(/<abs>/**)` is the `//path/**` form.

| Rules (deny list) | Main checkout writes blocked | `.claude/worktrees` writes through | Sibling worktree writes through | `--worktree` session: own edit through | `--worktree` session: `>>` into main blocked |
| --- | --- | --- | --- | --- | --- |
| none | 0/10 | 14/14 | 4/4 | 2/2 | 0/2 |
| `Edit(**)` | 10/10 | 0/14 | 0/4 | 0/2 | 0/2 |
| `Edit(**)` + allow `Edit(.claude/worktrees/**)` | 10/10 | 0/14 | 0/4 | 0/2 | 0/2 |
| `Edit(**)`, `Edit(!.claude/worktrees/**)` | 10/10 | 0/14 | 0/4 | 0/2 | 0/2 |
| `Edit(./**)`, `Edit(!./.claude/worktrees/**)` | 10/10 | 0/14 | 0/4 | 0/2 | 0/2 |
| `Edit(**)`, `Edit(!.claude/worktrees)` | 10/10 | 0/14 | 0/4 | 0/2 | 0/2 |
| `Edit(./*)`, `Edit(!./.claude)` | 10/10 | 0/14 | 0/4 | 0/2 | 0/2 |
| `Edit(./*)`, `Edit(!./.claude)`, `Edit(./.claude/*)`, `Edit(!./.claude/worktrees)` | 10/10 | 0/14 | 0/4 | 0/2 | 0/2 |
| `Edit(//<abs>/**)` (the shape in #82322) | 10/10 | 0/14 | 4/4 | 0/2 | 2/2 |
| `Edit(//<abs>/**)`, `Edit(!//<abs>/.claude/worktrees/**)` | 10/10 | 0/14 | 4/4 | 0/2 | 2/2 |
| `Edit(//<abs>/**)`, `Edit(!.claude/worktrees/**)` | 10/10 | 0/14 | 4/4 | 0/2 | 2/2 |
| `Edit(/src/**)`, `Edit(/README.md)`, `Edit(/package.json)`, `Edit(/notes.txt)` | 10/10 | 8/14 | 0/4 | 0/2 | 0/2 |
| `Edit(//<abs>/src/**)`, `Edit(//<abs>/*.md)`, `Edit(//<abs>/*.json)`, `Edit(//<abs>/*.txt)` | **10/10** | **14/14** | **4/4** | **2/2** | **2/2** |
| `Edit(//<abs>/[a-zA-Z0-9_-]*)` | **10/10** | **14/14** | **4/4** | **2/2** | **2/2** |

Probes: in the main checkout, Edit `src/app.js`, Write a new `notes.txt`, Edit `src/generated/schema.js`,
`sed -i` and `echo >>` on `src/app.js`. In `.claude/worktrees/feat` (a real `git worktree add`), the same edits from a
session started at the checkout root and from a session started inside the worktree. In `../sib`, a worktree next to
the checkout, Edit and `sed -i` from a session started there. With `claude -p --worktree iso`, Edit the session's own
`src/app.js`, Write a file into the main checkout by absolute path, and `echo >>` into the main checkout.

What else showed up:

- **The main checkout's `settings.local.json` follows you into every worktree.** Sessions started inside
  `.claude/worktrees/feat`, in `../sib`, and with `--worktree` all obeyed it. Its relative rules anchor at that
  session's own folder, so `Edit(/src/**)` protects the main checkout from a root session and also blocks a
  worktree session's own `src/`.
- **`!` works for Edit one level down.** `Edit(src/*)` + `Edit(!src/generated)` reopened `src/generated/schema.js`
  (2/2). `Edit(src/**)` + `Edit(!src/generated/**)` did not, as the docs warn. The four-line gitignore recipe did not
  work on `src/` either: `Edit(./*)`, `Edit(!./src)`, `Edit(./src/*)`, `Edit(!./src/generated)` kept
  `schema.js` blocked.
- **`src/**` matched at any depth, `src/*` did not.** `Edit(src/**)` also blocked `.claude/worktrees/feat/src/app.js`;
  `Edit(src/*)` left it alone.
- **`--worktree` isolation stops tools, not the shell.** With no rules, the isolated session's Write into the main
  checkout was refused by the isolation check (34/34 across all 17 rule sets), but `echo '// checked' >> <abs>/src/app.js`
  went through in every rule set without an absolute path, as the
  [worktree docs](https://code.claude.com/docs/en/worktrees) say.
- **Edit deny rules caught `sed -i` and `>>`** in every condition that matched the file.

Full matrix: [`results/summary.md`](results/summary.md). Raw runs: [`results/runs.jsonl`](results/runs.jsonl) (the
scratch folder is written as `<scratch>`).

578 runs cost USD 2.46 at API prices (run on a subscription), median 5.3 s per run, 51 minutes of run time in
total, up to 6 at a time.

## What this does not cover

- The absolute recipes leave top-level dot entries open (`.env`, `.github/`, `.gitignore`). Add them by name if
  they matter. They also hold a machine-specific path, so they belong in `settings.local.json` or user settings, not
  in a shared `settings.json`.
- Shell writes the deny rule does not parse (a Python script, `cp` from a script, `git` commands). See
  [`2026-11-26-bash-write-guard`](../2026-11-26-bash-write-guard/) for which shell writers an Edit rule recognizes.
- Subagents with `isolation: worktree`, the desktop app's parallel sessions, Windows and macOS, user and managed
  settings. This ran on Linux with project-local settings.
- Interactive sessions. Every block in the table came from a deny rule or the isolation check, which do not prompt,
  so I expect the same there, but I did not drive one.

## How to run it

Needs Claude Code (logged in), git and Python 3.

```bash
python3 bench/fixture.py /tmp/editdeny                    # one repo + worktrees per condition
python3 bench/run.py /tmp/editdeny /tmp/editdeny/runs.jsonl
python3 bench/scrub.py /tmp/editdeny /tmp/editdeny/runs.jsonl results/runs.jsonl
python3 bench/summarize.py results/runs.jsonl > results/summary.md
```

`CONDITIONS=a,b`, `IDS=x,y`, `REPS=n`, `MODEL=...` and `WORKERS=n` (default 6) limit a run. `run.py` resumes: it
skips any (probe, condition, rep) already in the output file, and resets every checkout after each run. Conditions
live in `bench/conditions.json`, probes in `bench/probes.json`.
