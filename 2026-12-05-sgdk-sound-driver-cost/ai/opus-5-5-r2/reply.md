# Estimated 68000 time lost to the sound side in SGDK 2.09 (NTSC, 60 fps)

These figures are estimates, not measurements. To check them, run an empty loop that increments a counter until VBlank and compare the count with each driver on and off.

## Why the 68000 loses time at all

With all of these drivers, the 68000 does almost no sound work itself. Its only per-frame work is a few VInt and command calls, which costs a few hundred cycles at most.

The real cost is the Z80 reading music and sample data from ROM through the 68000 bus (the bank window). Every Z80 bank access makes the 68000 lose the bus. With arbitration, that costs roughly 10 cycles of 68000 time per byte. One NTSC frame is about 127,800 cycles of 68000 time. So:

- **a) XGM2 loaded, nothing playing: ~0.1%.** The driver runs on its own timer, so the 68000 only does a tiny VInt hook.
- **b) XGM2, FM + PSG music, no PCM: ~0.5%.** Music streams are only a few dozen bytes per frame from ROM.
- **c) XGM2 music + 3 PCM channels at 13.3 kHz: ~5.5%.** That is about 3 × 222 ≈ 665 sample bytes per frame, plus the music data, at roughly 10 cycles each.
- **d) Legacy XGM, nothing playing: ~0.2%.** XGM needs the 68000 to send a frame sync in VInt, and its idle Z80 loop still touches the bus slightly.
- **e) SND_PCM4, 3 samples: ~6.5%.** PCM4 mixes at about 16 kHz, so it reads about 800 bytes per frame from ROM.
- **f) SND_PCM, one 13.4 kHz sample: ~1.8%.** That is about 223 bytes per frame.

## Yes/no questions

- **g) Does the music keep its tempo in case c? Yes.** XGM2 times the music from its own timing, independent of the PCM load, so 3 PCM channels don't slow it down.
- **h) Does a 6 KB VRAM DMA per VBlank change the XGM2 PCM rate? No.** SGDK's DMA queue uses Z80 bus protection by default. The driver is told not to touch the 68000 bus during the DMA, and it plays from its internal sample buffer meanwhile. The output rate stays the same; at most you'd get a short buffer underrun if a DMA ran very long. A 6 KB transfer fits in VBlank, so the change is 0%.

```json
{"a": 0.1, "b": 0.5, "c": 5.5, "d": 0.2, "e": 6.5, "f": 1.8, "g": "yes", "h_changes": "no", "h_pct": 0.0}
```