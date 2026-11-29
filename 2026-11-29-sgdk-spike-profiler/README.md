# sgdkspikes: which line makes an SGDK game stutter now and then

**Finding:** a whole-run profile hides the line behind an occasional dropped frame. sgdkspikes records every game
loop on its own and ranks lines by how much more they cost in the late loops than in the on-time ones. On a test ROM
with known counts it names the spike line (0% of on-time loops, 100% of late ones) that an average profile ranks
4th. In six stuttering scenes, Claude (Sonnet 5.5 and Opus 5.5, 90 one-shot fixes) named the cause in 90 of 90
replies whatever the prompt. The fix removed every late loop in 24 of 30 tries with the spike report, 21 of 30 with
an average line profile and 20 of 30 with no profile. One more round with the measured result of its own fix got
every prompt to 28 to 30 of 30.

Write-up: https://aitoollabs.dev/posts/sgdk-lag-spikes-profiler/

| Prompt (round 1, one shot) | Fixes | Named the cause | 0 late loops | Late loops left | Same game state | After round 2 |
| --- | --- | --- | --- | --- | --- | --- |
| Symptom only | 30 | 30 | 20 | 185 | 30 | 30 / 30 |
| + average line profile | 30 | 30 | 21 | 177 | 30 | 29 / 30 |
| + sgdkspikes report | 30 | 30 | 24 | 112 | 30 | 28 / 30 |

All numbers come from the Genesis Plus GX emulator (libretro core, commit 60bee4c, built with `HOOK_CPU=1`). Nothing
was checked on a real Mega Drive.

## What it does

- `profiler/mdspikes.c` is mdlines (from the [2026-11-25 project](../2026-11-25-sgdk-line-profiler/)) with one new
  option, `--loops FILE`. The shadow call stack is the same: every busy cycle goes either to the game instruction
  that ran it or to the game instruction that called the SGDK or libgcc code. Instead of one total per run, it writes
  one record per game loop: when the loop started, how many video frames passed before the next one started
  (1 = on time), its busy cycles, and its cycles per call site.
- **What is a game loop?** A wait for VBlank (entering `VDP_waitVBlank`) arms the next loop start. The loop starts when
  the wait ends. If the VBlank interrupt ends it, the loop starts at the interrupt, and the handler's cost belongs
  to the new loop. Otherwise it starts when the CPU goes back to game code. Other interrupts taken while waiting
  (HBlank) do not split a loop. This rule matters: SGDK's wait often runs its own `RTS` just before the interrupt is
  taken. My first version split loops on every interrupt that came in during the wait and counted 1,487 loops in
  1,200 frames. The second ignored those interrupts, so a loop started only when the next one did, and it merged up
  to 8 loops into one. See "Is it right?".
- `--vram N:file` writes the 64 KB of video memory at the end of frame N, so two builds can be compared by what they
  drew rather than by a screenshot. In these scenes tiles are written while the frame is displayed, so screenshots
  depend on timing.
- `tools/sgdkspikes.py PROJECT` builds the project with SGDK's Docker image and `EXTRA_FLAGS=-g`, runs mdspikes,
  maps call sites to C lines with `m68k-elf-addr2line -i` (the sgdkhot code), and prints:

```text
== Game loops (sgdkspikes: mdspikes, one record per game loop) ==
1,163 loops; 36 late (took 2+ video frames), 36 dropped frames
busy cycles per loop: median 56,672 (44% of a frame), p90 120,616, p99 183,849, max 183,850 (144%); budget 128,005

== Lines that make loops late: mean cycles in the 36 late loops minus the 1127 on-time ones ==
    extra  in spikes  elsewhere  ran in spikes / elsewhere  line
  116,135    116,135          0    100% /   0%        src/main.c:35  acc += num[i & 7] / den[(i + 5) & 7];   /* LINE_SPIKE */
    7,128     14,256      7,128    100% / 100%        src/main.c:18  vacc += num[i & 7] / den[(i + 1) & 7];   /* LINE_VDIV */
    3,478      3,478          0    100% /   0%        src/main.c:34  for (i = 0; i < 150; i++)

== Same lines on a whole-run average (what a plain profile ranks first) ==
 1.   44,282 /loop  src/main.c:29  acc += num[i & 7] / den[i & 7];      /* LINE_STEADY */
 2.    7,733 /loop  src/main.c:32  acc += num[i & 7] / den[(i + 3) & 7];   /* LINE_MID */
 3.    7,349 /loop  src/main.c:18  vacc += num[i & 7] / den[(i + 1) & 7];   /* LINE_VDIV */
 4.    3,595 /loop  src/main.c:35  acc += num[i & 7] / den[(i + 5) & 7];   /* LINE_SPIKE */
...
== Busiest loops ==
loop 53 (frame 79): 183,850 busy cycles (144% of a frame), 2 frame(s)
     116,136  src/main.c:35  acc += num[i & 7] / den[(i + 5) & 7];   /* LINE_SPIKE */, mostly __divsi3 x150
```

If no loop is late, the "spike" set is the busiest 5% of loops, and the report says so.

## Is it right? (`results/validate.txt`)

`validate/src/main.c` does, per game loop: 60 `s32` divisions on one line, 80 more on another every 8th loop (still
fits), 150 more on a third every 32nd loop (does not fit), and 10 in the VBlank callback. Expected: about 1 loop in
32 late by one frame, the spike line in every late loop and no other, and the every-8th line never in a late loop.
Measured over 1,200 frames: 1,163 loops, 36 late, all exactly 2 frames, 36 dropped frames (mdprof's per-frame count
agrees). The spike line ran in 100% of the late loops and 0% of the on-time ones. Every on-time loop carries exactly
one VBlank callback (7,128 cycles) and the 60 steady divisions, and every late loop carries two callbacks. On the
average view the spike line ranks 4th, behind the every-8th line that never makes a loop late.

Speed: 831 to 849 frames per second with `--loops` against 816 to 881 for mdlines (3 runs each, 2-core laptop, load
average about 1.9), so about 14x real time. A whole run with the build takes about 5 seconds.

## The 40 games Claude wrote (`results/corpus-summary.md`)

The first versions of the 40 small games from the [2026-10-29 lint test](../2026-10-29-sgdk-perf-lint/), with the
same pad script: 3 had late loops (16 dropped frames in total). In `platformer-opus-5-5-r1` the level drawn with
`VDP_setTileMapXY` tile by tile, at start and restart, took 469,750 cycles (4 frames). In both
`particles-sonnet-5-5` runs, a 48-particle burst on the A button went 1% and 11% over the budget (`random() %`
and fix16 multiplies). Across the 40, the busiest loop was a median 2.73x the median loop. The line that leads the
spike view was the line that leads the average view in 1 of 40.

## Can Claude fix it? (`results/summary.md`, `results/fix/`)

Six scenes (`scenes/gen.py`). The same small "game" (40 objects moving, bouncing and scoring against a player,
about 58% of a frame per loop) plus one periodic job per scene: a sprintf status panel (`panel`), a wave aimed at
the player with an integer square root and two divisions per object (`wave`), a bubble sort by y (`sort`), a
border redraw with 1,080 `VDP_setTileMapXY` calls (`redraw`), a BFS path over the 40x28 grid (`path`), a bitwise
CRC over 512 bytes (`save`). The job is the known cause (`scenes/truth.json`). Nothing in the code marks it.

`tools/fix_spikes.py`: `claude -p` (Claude Code 2.1.332, tools off, no CLAUDE.md, no settings, the system prompt of
the earlier SGDK tests), Sonnet 5.5 x3 and Opus 5.5 x2 per scene and prompt, up to 3 build repair rounds. Prompt:
the symptom ("some game loops take longer than one video frame"), "without changing what the game does or how it
looks", and the code. `avg` adds the average line profile of the original. `spike` adds the full sgdkspikes report.
Each fix is then run in mdspikes, and it is checked two ways. First, `score` (u32) read from work RAM at ticks 200,
500, 800 and 1000. Second, all of VRAM at the end of those frames (`tools/shot_check.py`). Round 2
(`--round2`) gives every fix that built but still had late loops its own measured result: the late-loop count only,
the average profile of its code, or the sgdkspikes report of its code.

| Scene | Late loops before | Symptom only | + average profile | + sgdkspikes |
| --- | --- | --- | --- | --- |
| panel | 19 | 0/5 | 0/5 | 0/5 |
| path | 24 | 5/5 | 5/5 | 5/5 |
| redraw | 9 | 2/5 | 5/5 | 5/5 |
| save | 12 | 5/5 | 5/5 | 4/5 |
| sort | 38 | 3/5 | 1/5 | 5/5 |
| wave | 13 | 5/5 | 5/5 | 5/5 |

- All 115 builds (90 + 25) kept the same game state. In round 1, 88 of 90 left VRAM identical to the original (all
  75 outside `panel`). The other 2 differ only in the tile priority bit (below).
- `panel`: in round 1 none of the 15 spread the work over frames. All of them only made the formatting faster, and
  the busiest loop stayed at 108% to 137% of a frame. In round 2, 12 of 15 got to 0 late loops. 3 snapshotted the
  values and drew one row per frame after the panel tick. 1 (`panel-plain-sonnet-r2`) predicted the objects'
  positions and formatted the rows ahead of time. 8 kept the redraw on one tick with direct VDP writes, lookup
  tables or `divu.w`. 9 of the round-2 fixes drop the tile priority bit
  that SGDK's `VDP_drawText` sets, while saying the attributes are the same. It looks the same in this scene, but it
  is a change. In 3, the values are snapshotted on the same tick and drawn one row per frame. VRAM then differs only
  where the objects crossing the panel blank the cells they leave, which happens at different times.
- Close calls: the `sort` fixes that passed ended at 96% to 99% of a frame, and the ones that failed at 104% to 121%.
  All 15 replies switched to an insertion sort.
- Cost: round 1 USD 6.47 (52.9 min of Claude time), round 2 USD 2.99 (24.3 min), at API prices as reported by
  `claude -p`. Four early round-1 runs (USD 0.26) were made with the profiler's first loop rule and thrown away.

## Run it

Needs Docker, the SGDK image (`ghcr.io/stephane-d/sgdk:latest`, SGDK 2.09 here), the Genesis Plus GX core built by
[`../2026-10-28-sgdk-frame-profiler/profiler/build.sh`](../2026-10-28-sgdk-frame-profiler/) in `~/.cache/mdprof`,
and the 2026-11-25 folder next to this one (sgdkspikes imports its `sgdkhot.py`).

```sh
profiler/build.sh                          # builds ~/.cache/mdprof/mdspikes
tools/sgdkspikes.py validate               # the validation ROM
tools/sgdkspikes.py path/to/your/sgdk/project --frames 1260 --from 60 --input 100-400:R
python3 scenes/gen.py                      # the six scenes
tools/fix_spikes.py --baseline             # profile them
tools/fix_spikes.py --models sonnet,opus --reps 2
tools/fix_spikes.py --round2
tools/shot_check.py && tools/summary.py
```

MIT license. Genesis Plus GX and SGDK have their own licenses. The 40 games are the 2026-10-29 test's, written by
Claude.
