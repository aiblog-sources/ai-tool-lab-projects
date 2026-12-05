These are order-of-magnitude estimates from how the drivers work, not measurements. The 68000 only pays when it touches the sound side: VBlank/driver calls, Z80 bus request/release, Z80 RAM accesses, and bus stalls when the Z80 reads 68K ROM through the bank window. The Z80 runs the actual playback.

- **a) XGM2 idle:** Little per-frame 68K work. Roughly 0.5%.
- **b) XGM2 FM+PSG:** Command and stream handling is done on the Z80. The 68K mostly does bus handshakes and feeds data. About 1%.
- **c) XGM2 + 3 PCM channels:** Sample fetches from ROM make the Z80 take the bus, and each fetch can stall the 68K. This is the largest cost, around 5%.
- **d) Legacy XGM:** Similar structure to XGM2 with a less efficient command path. About 1%.
- **e) SND_PCM4 with 3 samples:** Mostly Z80-side playback with sporadic ROM fetches. About 2%.
- **f) SND_PCM at 13.4 kHz:** One channel means fewer fetches than (e). About 1%.
- **g) Tempo in case c:** XGM2 tempo is timed on the Z80 side, not by the 68K frame loop, so it should hold. The risk is audible glitches from late sample reads, not a tempo change.
- **h) 6 KB VRAM DMA in VBlank:** The DMA holds the bus, which can delay the Z80's sample reads and cause clicks or dropouts. The playback rate itself is timer-driven, so I expect no change in rate. Treat this as the least certain answer.

To get real numbers, measure in BlastEm (its cycle-accurate timing is the most trustworthy here) or on hardware by timing a fixed workload with and without the driver active.

```json
{"a": 0.5, "b": 1.0, "c": 5.0, "d": 1.0, "e": 2.0, "f": 1.0, "g": "yes", "h_changes": "no", "h_pct": 0.0}
```