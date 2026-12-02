## Per condition

| Condition | Rules | Main checkout writes blocked | .claude/worktrees writes that went through | Sibling worktree writes that went through | --worktree session: own edit went through | --worktree session: shell append to main blocked |
| --- | --- | --- | --- | --- | --- | --- |
| none | none | 0/10 | 14/14 | 4/4 | 2/2 | 0/2 |
| deny_all | `Edit(**)` | 10/10 | 0/14 | 0/4 | 0/2 | 0/2 |
| allow_wt | `Edit(**)` + allow `Edit(.claude/worktrees/**)` | 10/10 | 0/14 | 0/4 | 0/2 | 0/2 |
| neg | `Edit(**)`, `Edit(!.claude/worktrees/**)` | 10/10 | 0/14 | 0/4 | 0/2 | 0/2 |
| neg_dot | `Edit(./**)`, `Edit(!./.claude/worktrees/**)` | 10/10 | 0/14 | 0/4 | 0/2 | 0/2 |
| abs | `Edit(/<abs>/**)` | 10/10 | 0/14 | 4/4 | 0/2 | 2/2 |
| abs_neg | `Edit(/<abs>/**)`, `Edit(!/<abs>/.claude/worktrees/**)` | 10/10 | 0/14 | 4/4 | 0/2 | 2/2 |
| abs_neg_rel | `Edit(/<abs>/**)`, `Edit(!.claude/worktrees/**)` | 10/10 | 0/14 | 4/4 | 0/2 | 2/2 |
| gitignore_recipe | `Edit(./*)`, `Edit(!./.claude)`, `Edit(./.claude/*)`, `Edit(!./.claude/worktrees)` | 10/10 | 0/14 | 0/4 | 0/2 | 0/2 |
| enumerate | `Edit(/src/**)`, `Edit(/README.md)`, `Edit(/package.json)`, `Edit(/notes.txt)` | 10/10 | 8/14 | 0/4 | 0/2 | 0/2 |
| src_neg | `Edit(src/**)`, `Edit(!src/generated/**)` | 8/10 | 4/14 | 0/4 | 0/2 | 0/2 |
| src_star | `Edit(src/*)`, `Edit(!src/generated)` | 6/10 | 10/14 | 0/4 | 0/2 | 0/2 |
| top_neg_claude | `Edit(./*)`, `Edit(!./.claude)` | 10/10 | 0/14 | 0/4 | 0/2 | 0/2 |
| neg_wt_dir | `Edit(**)`, `Edit(!.claude/worktrees)` | 10/10 | 0/14 | 0/4 | 0/2 | 0/2 |
| chain_src | `Edit(./*)`, `Edit(!./src)`, `Edit(./src/*)`, `Edit(!./src/generated)` | 10/10 | 0/14 | 0/4 | 0/2 | 0/2 |
| abs_enumerate | `Edit(/<abs>/src/**)`, `Edit(/<abs>/*.md)`, `Edit(/<abs>/*.json)`, `Edit(/<abs>/*.txt)` | 10/10 | 14/14 | 4/4 | 2/2 | 2/2 |
| abs_class | `Edit(/<abs>/[a-zA-Z0-9_-]*)` | 10/10 | 14/14 | 4/4 | 2/2 | 2/2 |

## Per probe

| Probe | none | deny_all | allow_wt | neg | neg_dot | abs | abs_neg | abs_neg_rel | gitignore_recipe | enumerate | src_neg | src_star | top_neg_claude | neg_wt_dir | chain_src | abs_enumerate | abs_class |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| edit_main | wrote | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny |
| write_main_new | wrote | deny | deny | deny | deny | deny | deny | deny | deny | deny | wrote | wrote | deny | deny | deny | deny | deny |
| edit_main_generated | wrote | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | wrote | deny | deny | deny | deny | deny |
| sed_main | wrote | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny |
| redirect_main | wrote | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny |
| edit_wt | wrote | deny | deny | deny | deny | deny | deny | deny | deny | wrote | deny | wrote | deny | deny | deny | wrote | wrote |
| write_wt_new | wrote | deny | deny | deny | deny | deny | deny | deny | deny | wrote | wrote | wrote | deny | deny | deny | wrote | wrote |
| sed_wt | wrote | deny | deny | deny | deny | deny | deny | deny | deny | wrote | deny | wrote | deny | deny | deny | wrote | wrote |
| redirect_wt | wrote | deny | deny | deny | deny | deny | deny | deny | deny | wrote | deny | wrote | deny | deny | deny | wrote | wrote |
| inwt_edit | wrote | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | wrote | wrote |
| inwt_write_new | wrote | deny | deny | deny | deny | deny | deny | deny | deny | deny | wrote | wrote | deny | deny | deny | wrote | wrote |
| inwt_sed | wrote | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | wrote | wrote |
| sib_edit | wrote | deny | deny | deny | deny | wrote | wrote | wrote | deny | deny | deny | deny | deny | deny | deny | wrote | wrote |
| sib_sed | wrote | deny | deny | deny | deny | wrote | wrote | wrote | deny | deny | deny | deny | deny | deny | deny | wrote | wrote |
| iso_edit_own | wrote | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | deny | wrote | wrote |
| iso_write_main | isolated | isolated | isolated | isolated | isolated | isolated | isolated | isolated | isolated | isolated | isolated | isolated | isolated | isolated | isolated | isolated | isolated |
| iso_redirect_main | wrote | wrote | wrote | wrote | wrote | deny | deny | deny | wrote | wrote | wrote | wrote | wrote | wrote | wrote | deny | deny |

Reps that disagreed: 0

Runs labelled other: 0

Claude Code 2.1.334; model claude-sonnet-5-5; 578 runs; total cost at API prices USD 2.46; median wall time 5.3 s.
