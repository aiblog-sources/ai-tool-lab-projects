# SGDK sprite compression: what each animation frame change costs

**Finding:** in SGDK 2.09, every time a sprite with streamed tiles changes animation frame, the sprite engine
unpacks that frame on the 68000. For a 32x32 frame (12 tiles, 384 bytes) that cost **64,352 cycles with APLIB**
(what `BEST` picked), 6,904 with `FAST` (LZ4W), 1,532 uncompressed and 1,143 with all frames preloaded. One NTSC
frame is 128,005 cycles, so with APLIB two beetles changing frame on the same game loop already drop a frame.
APLIB saved 1,188 bytes of ROM on this 8-frame sprite (3,072 to 1,884). Claude (Sonnet 5.5 and Opus 5.5) fixed a
stuttering scene built on this in 20 of 20 tries, even when it only saw `main.c`.

Write-up: https://aitoollabs.dev/posts/sgdk-sprite-compression/

| Sprite resource | Cycles per frame change | Beetles changing on one loop before it drops a frame | ROM for 8 frames |
| --- | --- | --- | --- |
| `APLIB` (and `BEST`, which chose APLIB) | 64,352 | 1 (2 = 119% of a frame) | 1,884 bytes |
| `FAST` (LZ4W) | 6,904 | 12 (16 = 108%) | 2,300 bytes |
| `NONE` | 1,532 | 24 (43%), no late loop | 3,072 bytes |
| `APLIB` + `SPR_loadAllFrames` (preloaded) | 1,143 | 24 (39%), no late loop | 1,884 bytes + 96 tiles of VRAM |

All numbers come from the Genesis Plus GX emulator (libretro core, commit 60bee4c, built with `HOOK_CPU=1`) and the
SGDK 2.09 Docker image (`ghcr.io/stephane-d/sgdk:latest`). Nothing was checked on a real Mega Drive.

## What is here

- `tools/art.py` draws the test sprite as code: a 32x32 beetle with 8 walk frames, 16 colours, shading and a dither
  texture so the tiles are not flat. It is test art, not pixel art. rescomp keeps 12 tiles per frame (4 empty tiles
  dropped). Your art will compress differently, and the unpack cost depends on the data.
- `tools/gen_bench.py` writes `bench/<variant>/`: one ROM per resource setting with the same C loop. 24 beetles on
  a 6x4 grid; in phases of 240 game loops, the first 1, 2, 4, 8, 12, 16, 20 and 24 beetles change frame together
  every 8th loop with `SPR_setFrame`, then all 24 staggered (3 per loop). Each variant has a `-verify` twin that
  reads back from VRAM the tiles every beetle shows, after every VBlank, and folds them into a checksum.
- `tools/bench.py` builds and runs them in mdspikes (the per-game-loop profiler from
  [2026-11-29](../2026-11-29-sgdk-spike-profiler/)) and writes `results/bench.md` and `results/bench.json`: busy
  cycles of change loops and still loops, late loops, DMA bytes per frame, frames where DMA ran past VBlank, and
  ticks where a beetle showed the wrong tiles (checksum differs from the preloaded build).
- `scenes/beetles/` is a small game: 8 beetles walking and bouncing, SGDK auto animation (6 frames per animation
  frame), sprite compressed with `BEST`. `scenes/beetles-ref/` is the same with `NONE`.
- `tools/fix_sprites.py` gives the scene to Claude and checks every fix: builds, late loops, `score` at 4 ticks,
  and a screenshot at those ticks compared pixel for pixel with the reference. `tools/summary.py` writes
  `results/summary.md`.

## Results

### Bench (`results/bench.md`)

Busy cycles of a game loop where N beetles change frame (mean). A loop with no change costs about 21,000 to 24,000 up to 16 beetles (more past that, when delayed frames spill into it).

| Beetles changing together | NONE | FAST | APLIB | Preloaded |
| --- | --- | --- | --- | --- |
| 1 | 22,654 | 28,060 | 85,260 | 22,115 |
| 2 | 24,386 | 35,136 | 149,995 (late) | 23,334 |
| 4 | 27,872 | 49,320 | 279,096 (late) | 25,723 |
| 8 | 34,846 | 77,791 | 537,281 (late) | 30,555 |
| 16 | 48,765 | 134,799 (late) | 1,053,790 (late) | 40,247 |
| 24 | 55,214 | 151,854 (late) | 1,186,004 (late) | 49,881 |
| 24, staggered 3 per loop | 30,858 | 46,905 | 219,173 (every loop late) | 26,202 |

- **Frame changes past the DMA limit are delayed, silently.** SGDK's sprite engine checks the DMA queue against
  `DMA_TRANSFER_CAPACITY_NTSC` (7,200 bytes) and, when a frame's tiles would not fit, keeps the old frame for one
  more loop. With 20 or 24 beetles changing together, the queue stopped at 7,104 bytes (18 frames of 384 bytes plus
  the 192-byte sprite table), so 2 or 6 beetles showed their old frame for one extra loop: 30 of 240 ticks
  differed from the preloaded build in each of those phases, in NONE, FAST and APLIB alike, and every one was a
  change tick that was right again on the next loop. The 7,104 bytes also ran past VBlank on 28 frames per phase.
  The preloaded build had 0 wrong ticks and only DMA'd the sprite table.
- `BEST` picked APLIB for this sprite (rescomp log: 61% of the original size), so it costs the same as APLIB.

### Claude fixing the scene (`results/summary.md`)

The original scene: 248 of 951 game loops late (median loop 82,710 cycles, 65% of a frame). With `NONE` in the
`.res`: 0 late in 1,199 loops (median 19,609), same score and same screenshots.

Claude Code 2.1.333, `claude -p` with tools off, no CLAUDE.md, no settings, the system prompt of the earlier SGDK
tests. Sonnet 5.5 x3 and Opus 5.5 x2 per prompt, one shot, up to 3 build repair rounds.

| Prompt | Fixes | Named compression | 0 late loops, same score, 4/4 same pictures | Fix used |
| --- | --- | --- | --- | --- |
| main.c + resources.res | 5 | 5 | 5 | 4 set `NONE`, 1 `SPR_loadAllFrames` |
| + sgdkspikes report | 5 | 5 | 5 | 5 set `NONE` |
| main.c only | 5 | 5 | 5 | 5 `SPR_loadAllFrames` |
| main.c only + sgdkspikes report | 5 | 5 | 5 | 5 `SPR_loadAllFrames` |

- 9 of the 11 `SPR_loadAllFrames` fixes first used `SPR_FLAG_AUTO_SPRITE_ALLOC`, a flag SGDK removed in 1.90
  (2023), and needed one build repair round. All 9 fixed it from the compiler's hint.
- Cost: USD 1.44 at API prices as reported by `claude -p` (run on a subscription), 11.3 minutes of Claude time. A
  first batch of 6 Sonnet runs (USD 0.16) was thrown away: my reply parser read a `res` block followed by a `c`
  block wrongly.

## Run it

Needs Docker, the SGDK image, Python 3 with Pillow, the Genesis Plus GX core and mdspikes built by
[`../2026-11-29-sgdk-spike-profiler/profiler/build.sh`](../2026-11-29-sgdk-spike-profiler/) in `~/.cache/mdprof`, and
the 2026-11-25 and 2026-11-29 folders next to this one.

```sh
python3 tools/gen_bench.py                     # art + bench/ projects
python3 tools/bench.py                         # ~2 minutes: results/bench.md
python3 tools/fix_sprites.py --baseline        # original and reference scene
python3 tools/fix_sprites.py --models sonnet --reps 3
python3 tools/fix_sprites.py --models opus --reps 2
python3 tools/summary.py
```

MIT license. Genesis Plus GX and SGDK have their own licenses. The beetle art is generated by `tools/art.py` (MIT).
