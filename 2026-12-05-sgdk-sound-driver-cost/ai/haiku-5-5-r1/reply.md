These are estimates from how the drivers work, not measurements. Measure with a VDP raster or line-counter test before relying on them.

- **Where the 68000 loses time:** Most sound work runs on the Z80, which is paced by YM2612 timers. The 68000 pays only for bus-request/acknowledge handshakes, Z80 RAM/register access, and per-frame driver calls. When the Z80 reads PCM or music data from cartridge ROM through its bank window, it takes the 68000 bus, so the 68000 stalls. That bus-stealing dominates the PCM cases.
- **a) XGM2 loaded, idle:** Almost nothing per frame. ~0.5%.
- **b) XGM2 FM+PSG:** Music command streaming from ROM causes small bus stalls. ~3%.
- **c) XGM2 + 3 PCM channels:** About 40 KB/s of sample reads from ROM, each stalling the 68000. ~6%.
- **d) Legacy XGM idle:** Similar to (a), with a small per-frame cost. ~1%.
- **e) PCM4, 3 samples:** Continuous ROM reads with bus arbitration on each. ~5%.
- **f) Single-channel PCM, one 13.4 kHz sample:** ~2%.
- **g) Tempo in (c):** Yes. XGM2 tempo is driven by the Z80 timer, not by how fast the 68000 runs, so tempo holds as long as the Z80 is not starved.
- **h) 6 KB VRAM DMA per frame:** The VDP DMA holds the bus, so the Z80 cannot read ROM during it. XGM2 PCM playback is timed by the Z80 and can slip when reads are delayed, so the rate changes. Rough estimate: about 2% (low confidence in the exact figure).

```json
{"a": 0.5, "b": 3.0, "c": 6.0, "d": 1.0, "e": 5.0, "f": 2.0, "g": "yes", "h_changes": "yes", "h_pct": 2.0}
```