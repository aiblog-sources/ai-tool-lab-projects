# Results

Genesis Plus GX (libretro, 60bee4c) via mdspikes-wav, 1,500 frames per ROM, SGDK image `ghcr.io/stephane-d/sgdk:latest` (SGDK_VERSION 2.09). One spin iteration = 44 68000 cycles; one NTSC frame = 128,005 cycles as the core counts them.

## 68000 time lost to the sound driver (no DMA)

| Condition | Spin per frame (min-max) | Cycles lost per frame | % of frame | Driver stats at the end |
| --- | --- | --- | --- | --- |
| `none` | 2,777.4 (2,777-2,778) | 0 | 0.00 |  |
| `xgm2_idle` | 2,746.9 (2,746-2,747) | 1,342 | 1.05 | Z80 load 27%, PCM rate 13,380, missed 0 |
| `xgm2_music` | 2,746.7 (2,706-2,747) | 1,351 | 1.06 | Z80 load 30%, PCM rate 13,260, missed 0, music speed 0.999 |
| `xgm2_music_pcm1` | 2,695.4 (2,661-2,722) | 3,608 | 2.82 | Z80 load 37%, PCM rate 13,380, missed 2, music speed 0.998 |
| `xgm2_music_pcm2` | 2,643.9 (2,586-2,722) | 5,874 | 4.59 | Z80 load 64%, PCM rate 13,380, missed 3, music speed 0.998 |
| `xgm2_music_pcm3` | 2,592.7 (2,554-2,722) | 8,127 | 6.35 | Z80 load 83%, PCM rate 13,200, missed 166, music speed 0.930 |
| `xgm2_pcm3` | 2,592.5 (2,580-2,608) | 8,136 | 6.36 | Z80 load 81%, PCM rate 13,200, missed 0 |
| `xgm_idle` | 2,519.3 (2,498-2,737) | 11,356 | 8.87 |  |
| `xgm_music` | 2,517.3 (2,439-2,735) | 11,444 | 8.94 |  |
| `xgm_music_pcm3` | 2,518.3 (2,440-2,735) | 11,400 | 8.91 |  |
| `xgm2_bass` | 2,695.4 (2,687-2,703) | 3,608 | 2.82 | Z80 load 35%, PCM rate 13,320, missed 0 |
| `xgm2_music_pcm3_half` | 2,618.5 (2,582-2,724) | 6,992 | 5.46 | Z80 load 83%, PCM rate 13,260, missed 148, music speed 0.950 |
| `pcm4_idle` | 2,538.1 (2,536-2,540) | 10,529 | 8.23 |  |
| `pcm4_pcm3` | 2,539.6 (2,537-2,551) | 10,463 | 8.17 |  |
| `pcm_pcm1` | 2,725.0 (2,717-2,733) | 2,306 | 1.80 |  |

## With 6 KB of DMA per frame (SGDK DMA queue, flushed in VBlank)

Sound cost here is against `none_dma6k` (the DMA itself costs the 68000 15,541 cycles per frame).

| Condition | Library | Sound cost per frame (cycles) | % of frame | XGM2 PCM rate | XGM2 DMA wait | Music speed |
| --- | --- | --- | --- | --- | --- | --- |
| `xgm2_music_dma6k` | stock | 1,355 | 1.06 | 11700 | 0 | 0.998 |
| `xgm2_music_pcm3_dma6k` | stock | 7,335 | 5.73 | 11700 | 0 | 0.935 |
| `xgm2_music_pcm3_dma6k_delay` | stock | 8,241 | 6.44 | 11820 | 0 | 0.926 |
| `xgm_music_pcm3_dma6k` | stock | 10,305 | 8.05 | - | - | - |
| `xgm2_bass_dma6k` | stock | 3,344 | 2.61 | 11760 | 0 | - |
| `pcm4_pcm3_dma6k` | stock | 9,249 | 7.23 | - | - | - |
| `xgm2_bass_dma6k` | nohalt | 3,612 | 2.82 | 13320 | 11 | - |
| `xgm2_music_pcm3_dma6k` | nohalt | 8,127 | 6.35 | 13260 | 10 | 0.876 |
| `xgm_music_pcm3_dma6k` | nohalt | 11,277 | 8.81 | - | - | - |
| `pcm4_pcm3_dma6k` | nohalt | 9,288 | 7.26 | - | - | - |

## Pitch of the 82.4 Hz bass loop (XGM2, one PCM channel)

| Library | No DMA | 6 KB DMA per frame |
| --- | --- | --- |
| stock | 82.42 Hz | 72.68 Hz |
| rebuilt | 82.42 Hz | 72.68 Hz |
| nohalt | 82.33 Hz | 82.51 Hz |

Control: the image's sources rebuilt (`sgdk/rebuilt`) gave the same mean spin count as the shipped library in 22 of 22 conditions.

## What Claude estimated (no tools, before seeing any measurement)

% of an NTSC frame of 68000 time. Each cell: the replies of 3 runs.

| Case | Measured | claude-haiku-5-5 | claude-opus-5-5 | claude-sonnet-5-5 |
| --- | --- | --- | --- | --- |
| a) XGM2 idle | 1.05 | 0.5, 0.5, 0 | 0.1, 0.1, 0.1 | 0.1, 0.1, 0.1 |
| b) XGM2 music | 1.06 | 3, 1, 1 | 0.3, 0.5, 0.3 | 0.3, 0.5, 0.3 |
| c) XGM2 music + 3 PCM | 6.35 | 6, 5, 4 | 2.5, 5.5, 2 | 2.5, 2, 2.2 |
| d) legacy XGM idle | 8.87 | 1, 1, 1 | 0.5, 0.2, 0.3 | 0.5, 0.3, 0.2 |
| e) PCM4, 3 samples | 8.17 | 5, 2, 3 | 3, 6.5, 2 | 3, 2.5, 2.5 |
| f) single PCM | 1.80 | 2, 1, 1.5 | 0.8, 1.8, 0.6 | 1, 0.7, 0.7 |
| g) music keeps tempo with 3 PCM | no (93%) | yes, yes, yes | yes, yes, yes | yes, yes, yes |
| h) 6 KB DMA changes the PCM rate | yes (-12%) | yes, no, yes | no, no, no | no, no, no |

9 replies, USD 0.245 in total (as reported by `claude -p`).
