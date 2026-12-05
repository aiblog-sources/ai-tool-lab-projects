# How much 68000 time SGDK's sound drivers take (XGM2, XGM, PCM4, PCM), and what DMA does to XGM2 samples

**Finding:** on Genesis Plus GX, SGDK's **XGM2** driver costs the 68000 **1.05% of a frame** when loaded (music or
not) and about **1.8% more per PCM channel** that plays: **6.35%** (8,127 cycles) with music and 3 PCM channels.
The legacy **XGM** driver costs **8.87% while playing nothing**, and the 4-channel **PCM4** driver 8.23% idle. Almost
all of it is wait states: the 68000 stalls each time the Z80 reads a sample byte from the cartridge (about 10.3
cycles a read in this emulator). With music and 3 PCM channels XGM2 also falls behind: its own counter says the
music played at **93% speed**. And with **6 KB of DMA per frame**, SGDK's default `HALT_Z80_ON_DMA 1` stops the Z80
during each DMA, so XGM2 samples play **12% slow**: an 82.42 Hz bass loop came out at **72.68 Hz**. Rebuilding
`libmd.a` with `HALT_Z80_ON_DMA 0` brought it back to 82.51 Hz.

Write-up: https://aitoollabs.dev/posts/sgdk-sound-driver-cpu-cost/

| Sound setup (no DMA) | 68000 cycles lost per frame | % of an NTSC frame |
| --- | --- | --- |
| No sound driver (`none`, the baseline) | 0 | 0 |
| XGM2 loaded, nothing playing | 1,342 | 1.05 |
| XGM2, FM + PSG music | 1,351 | 1.06 |
| XGM2, music + 1 PCM channel | 3,608 | 2.82 |
| XGM2, music + 2 PCM channels | 5,874 | 4.59 |
| XGM2, music + 3 PCM channels | 8,127 | 6.35 |
| XGM2, music + 3 PCM channels at half rate | 6,992 | 5.46 |
| Legacy XGM loaded, nothing playing | 11,356 | 8.87 |
| Legacy XGM, music + 3 PCM channels | 11,400 | 8.91 |
| PCM4 loaded, nothing playing | 10,529 | 8.23 |
| PCM4, 3 samples | 10,463 | 8.17 |
| Single-channel PCM, one 13.4 kHz sample | 2,306 | 1.80 |

Before any measurement, Claude (Haiku, Sonnet and Opus 5.5, 3 runs each, no tools) put idle legacy XGM at 0.2 to 1%
in all 9 replies, said the music keeps its tempo with 3 PCM channels in 9 of 9, and said 6 KB of DMA does not change
the XGM2 PCM rate in 7 of 9. Full tables: [results/summary.md](results/summary.md).

Everything is measured in one emulator. **Nothing was checked on a real Mega Drive.** The wait-state cost depends on
how Genesis Plus GX models a Z80 access to the 68000 bus (`z80_request_68k_bus_access()` in `core/memz80.c` adds
10 or 11 68000 cycles per access; its comment says the value is adjusted for a test ROM and "still slightly too
high").

## How it measures

Every test ROM runs the same game loop: right after each VBlank interrupt it calls
`SYS_doVBlankProcessEx(IMMEDIATELY)`, optionally queues 6 KB of DMA, then spins `while (vtimer == t) n++;` until
the next interrupt. One spin iteration is 44 68000 cycles (checked in the disassembly), so `n` is the time the game
would have had left that frame. The sound driver's cost is the drop in `n` against the ROM with no driver. That
catches everything the 68000 loses: interrupt work, Z80 bus requests, and the wait states while the Z80 reads ROM.
The runs are deterministic (the same mean, to the tenth, on every rerun).

The ROM also reads the driver's own statistics every 64 frames (XGM2: Z80 load, PCM rate, DMA wait, missed frames,
elapsed music frames), and the frontend records the run's audio, so the RMS level per second shows that the music
and the samples really play, and `tools/pitch.py` measures the bass loop's pitch.

## What is here

- `tools/gen_assets.py` writes `assets/`: an original 17-second FM + PSG loop as a VGM file (written note by note
  from code; test data, not a composition) and three 2-second 8-bit PCM loops (drums, an 82.4 Hz square bass, a
  noise "engine"). Nothing comes from an existing game or recording.
- `tools/gen_roms.py` writes `roms/<condition>/`: 22 SGDK projects (driver, music, PCM channels, DMA, half rate,
  `Z80_setForceDelayDMA`).
- `profiler/`: `mdspikes-wav.c` is the mdspikes frontend from
  [2026-11-29-sgdk-spike-profiler](../2026-11-29-sgdk-spike-profiler/) plus `--wav FILE` (the run's audio as a WAV)
  and room for 16 `--ram` words (`wav.diff` shows the change). `build.sh` builds it against the Genesis Plus GX core
  from [2026-10-28-sgdk-frame-profiler](../2026-10-28-sgdk-frame-profiler/).
- `tools/bench.py` builds each ROM, runs it for 1,500 frames and writes `results/bench*.json`.
- `tools/build_sgdk.sh` copies SGDK out of the image twice under `sgdk/` (gitignored) and rebuilds `libmd.a`:
  `rebuilt` (control: same numbers as the shipped library in 22 of 22 conditions) and `nohalt`
  (`HALT_Z80_ON_DMA 0` in `inc/config.h`).
- `tools/pitch.py` measures the bass loop's fundamental (FFT) in the recorded audio.
- `tools/ask_ai.py` asks Claude the same questions before it sees any number (`ai/*/reply.md`).
- `tools/summary.py` writes `results/summary.md`.

## Run it

Needs Docker, the SGDK image and the Genesis Plus GX core built as in
[2026-10-28-sgdk-frame-profiler/profiler](../2026-10-28-sgdk-frame-profiler/profiler/) (in `$WORK`, default
`~/.cache/mdprof`), Python 3 with numpy for `pitch.py`, and Claude Code for `ask_ai.py`.

```sh
docker pull ghcr.io/stephane-d/sgdk:latest
profiler/build.sh
python3 tools/gen_assets.py
python3 tools/gen_roms.py
python3 tools/bench.py && python3 tools/pitch.py --lib stock          # about 1.5 minutes for 22 ROMs
tools/build_sgdk.sh                                                   # about 20 seconds
python3 tools/bench.py --lib rebuilt && python3 tools/pitch.py --lib rebuilt
python3 tools/bench.py --lib nohalt --only none,none_dma6k,xgm2_bass,xgm2_bass_dma6k,xgm2_music_pcm3,xgm2_music_pcm3_dma6k,xgm_music_pcm3,xgm_music_pcm3_dma6k,pcm4_pcm3,pcm4_pcm3_dma6k
python3 tools/pitch.py --lib nohalt
python3 tools/ask_ai.py                                               # 9 claude -p calls, about USD 0.25
python3 tools/summary.py
```

`roms/*/out/` holds only the last build, so run `pitch.py` right after the `bench.py` with the same library.

## What to do with it

- Prefer XGM2 to the legacy XGM driver if the 68000 is your bottleneck: 1.05% against 8.87%, and XGM's cost does
  not go down when nothing plays (its Z80 keeps reading the cartridge). The same holds for PCM4 (8.23% idle).
- Budget about 2,260 68000 cycles per frame for each XGM2 PCM channel while it plays (1.8% of a frame). Half-rate
  samples saved only 1,135 cycles for 3 channels here.
- If you DMA a lot every frame with XGM2 samples playing, listen for flat samples. `HALT_Z80_ON_DMA 0` fixed the
  pitch here, but SGDK's `config.h` warns that some Mega Drive models can corrupt data if the Z80 touches the bus
  exactly when a DMA starts, and with music + 3 PCM + DMA the music fell further behind (87.6% speed instead of
  93.5%). Test on hardware before you ship either way.

MIT license, like the rest of this repository. SGDK is MIT licensed; Genesis Plus GX has its own non-commercial
license (see its repository), and nothing from it is redistributed here.
