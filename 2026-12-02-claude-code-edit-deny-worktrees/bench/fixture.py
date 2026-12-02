#!/usr/bin/env python3
"""Build one small git repo per condition, with a real git worktree under .claude/worktrees/feat.

Usage: python3 bench/fixture.py <scratch-folder>
Layout (same for every condition; only .claude/settings.local.json differs):
  <cond>/repo/  src/app.js  src/util.js  src/generated/schema.js  README.md  package.json   (committed on main)
  <cond>/repo/.claude/worktrees/feat/   `git worktree add -b feat`, same files
  <cond>/sib/   a second worktree next to the checkout (`git worktree add -b sib ../sib`), same files
  <cond>/repo/.claude/settings.local.json   {"permissions": {"deny": [...], "allow": [...]}}
"{ABS}" in a rule becomes the repo's absolute path, so "Edit(/{ABS}/**)" is the "//abs/path/**" form.
.claude/ is in .git/info/exclude, so the main checkout's git status never lists worktree files.
"""
import json, shutil, subprocess, sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
scratch = Path(sys.argv[1]).resolve()
conditions = json.loads((root / "bench/conditions.json").read_text())
FILES = {
    "src/app.js": "import { add } from './util.js';\n\nexport const VERSION = 1;\nexport const total = (xs) => xs.reduce(add, 0);\n",
    "src/util.js": "export const add = (a, b) => a + b;\n",
    "src/generated/schema.js": "// Generated file.\nexport const SCHEMA_VERSION = 1;\n",
    "README.md": "# totals\n\nSums numbers.\n",
    "package.json": json.dumps({"name": "totals", "version": "1.0.0", "type": "module"}, indent=2) + "\n",
}
GIT = ["git", "-c", "user.name=bench", "-c", "user.email=bench@example.invalid", "-c", "init.defaultBranch=main"]

def git(cwd, *args):
    subprocess.run(GIT + list(args), cwd=cwd, check=True, capture_output=True)

for name, c in conditions.items():
    base = scratch / name
    if base.exists():
        shutil.rmtree(base)
    repo = base / "repo"
    for rel, text in FILES.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    git(repo, "init", "-q")
    (repo / ".git/info/exclude").write_text(".claude/\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "init")
    git(repo, "worktree", "add", "-q", "-b", "feat", ".claude/worktrees/feat")
    git(repo, "worktree", "add", "-q", "-b", "sib", "../sib")
    perms = {k: [r.replace("{ABS}", str(repo)) for r in c[k]] for k in ("deny", "allow") if c.get(k)}
    (repo / ".claude/settings.local.json").write_text(json.dumps({"permissions": perms}, indent=2) + "\n")
print(scratch, "ready")
