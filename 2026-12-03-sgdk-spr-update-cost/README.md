# SGDK SPR_update: cycles per sprite, and the Docker image that hides sprites at the left and top edges

**Finding:** in the official SGDK Docker image (`ghcr.io/stephane-d/sgdk:latest`, `SGDK_VERSION 2.09`, the only tag
on the registry), `SPR_update()` costs **1,293 cycles plus 365.5 per sprite** with the default
`SPR_addSprite` setup, **702.5 per sprite with `AUTO_SLOW` visibility** and 560.5 with `AUTO_FAST`. 80 sprites with
auto visibility take 57,548 cycles, 45% of an NTSC frame, before any game code. And in that image, auto visibility
hides a sprite completely as soon as it crosses the **left or top** screen edge: 0 sprite table entries, 0 pixels
on screen. The `(u16)` casts that make the test work are in SGDK v2.00, v2.10 and v2.11 but missing from the
sources inside the image. With the casts put back, the sprites show and `AUTO_SLOW` costs 593 per sprite.

Write-up: https://aitoollabs.dev/posts/sgdk-spr-update-cost/

The edge bug itself was first found in [2026-11-05-sgdk-sprite-limit-checker](../2026-11-05-sgdk-sprite-limit-checker/);
this project measures what it costs and traces where the image's code came from (casts removed in SGDK commit
5e21cc82 on 2025-03-06, image built 2025-03-17, casts restored in 792c84e5 on 2025-03-23).

| One 16x16 sprite (1 hardware sprite), sprite moving every loop | Stock image: cycles per sprite in `SPR_update` | Fixed library | Shows at the left/top edge (stock) |
| --- | --- | --- | --- |
| `SPR_addSprite` defaults (no auto visibility: always in the table) | 365.5 | 365.5 | yes |
| `SPR_setVisibility(AUTO_SLOW)` | 702.5 | 593.0 | **no** |
| `SPR_setVisibility(AUTO_FAST)` | 560.5 | 605.2 | **no** |
| `HIDDEN` | 148.2 | 148.2 | (hidden) |
| Defaults + the game's own on-screen test (73 cycles) calling `VISIBLE`/`HIDDEN` on change | 365.5 + 73 | 365.5 + 73 | yes |

Bigger sprites cost more per sprite: 806 for a 64x32 sprite (2 hardware sprites) and 1,224.5 for 64x64 (4), with
defaults. `SPR_setPosition` is 114 cycles a call (128 with auto visibility). `SPR_setDepth` is 382 cycles a call when
it reorders the list and 22 when the depth did not change. Off-screen sprites with default flags cost the same as
on-screen ones and still fill the sprite table.

All numbers come from Genesis Plus GX (libretro core, commit 60bee4c, built with `HOOK_CPU=1`) through mdspikes,
the per-game-loop profiler from [2026-11-29](../2026-11-29-sgdk-spike-profiler/). The runs are deterministic: per
phase, the highest and lowest `SPR_update` cost differ by 4 cycles at most. Nothing was checked on a real Mega Drive.

## What is here

- `tools/gen_bench.py` writes the test ROM projects. `bench/`: 25 cost conditions (sprite size, what the game loop
  does, visibility mode), each adding sprites in phases of 60 game loops (0, 1, 2, 4, 8, 16, 24, 32, 48, 64, 80
  sprites for single hardware sprites). `edges/`: 32 edge conditions (16x16 and 64x32, 4 still sprites half outside
  the left, right, top or bottom edge, 4 visibility modes). `demo/`: one 64x32 sprite on each edge, for screenshots.
  The art is drawn as code (opaque striped boxes), test data and not pixel art.
- `tools/bench.py` builds each ROM, runs it in mdspikes, maps every call site to its C line with `addr2line`, and
  writes `results/bench_<lib>.json`: per phase, the mean cycles charged to the `SPR_update();` line and the setter
  lines, the whole loop, late loops, and how many entries the sprite table got (walked from `vdpSpriteCache`).
- `tools/build_sgdk.sh` copies SGDK out of the image twice under `sgdk/` (gitignored) and rebuilds `libmd.a`:
  `rebuilt` from the image's own sources (control: all 25 conditions gave the same numbers, field for field, as the shipped library) and `fixed` with
  `tools/visibility-casts.patch`, the 7 lines that differ from v2.11's `updateVisibility()`.
- `tools/edges.py` runs the edge ROMs against the stock and fixed library: sprite table entries and lit pixels in a
  screenshot (`results/edges.json`).
- `tools/demo_shots.py` writes `results/shots/`. `tools/summary.py` writes `results/summary.md` (all tables).

## Run it

Needs Docker, the SGDK image and mdspikes built as in
[2026-11-25-sgdk-line-profiler/profiler](../2026-11-25-sgdk-line-profiler/profiler/) and
[2026-11-29-sgdk-spike-profiler](../2026-11-29-sgdk-spike-profiler/) (in `$WORK`, default `~/.cache/mdprof`).

```sh
docker pull ghcr.io/stephane-d/sgdk:latest
python3 tools/gen_bench.py
python3 tools/bench.py --lib stock            # about 2 minutes for 25 ROMs
tools/build_sgdk.sh                           # about 20 seconds
python3 tools/bench.py --lib rebuilt           # control: must equal bench_stock.json
python3 tools/bench.py --lib fixed
python3 tools/edges.py                        # 64 builds and runs
python3 tools/demo_shots.py
python3 tools/summary.py
```

## If you use the Docker image

- Check whether you rely on auto visibility: `SPR_addSprite` does not turn it on (only `SPR_addSpriteEx` with
  `SPR_FLAG_AUTO_VISIBILITY`, or `SPR_setVisibility(AUTO_SLOW / AUTO_FAST)`).
- If you do, sprites crossing the left or top edge will pop out. Either rebuild `libmd.a` with the casts
  (`tools/build_sgdk.sh` shows how) or build from a tagged SGDK release, or keep the default (always visible) and
  hide sprites yourself when they are fully off screen, which was also the cheapest option measured.

MIT license, like the rest of this repository. SGDK is MIT licensed; the patch is a copy of lines from SGDK v2.11.
