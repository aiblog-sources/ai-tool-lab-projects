These are estimates from how the drivers work, not measurements. I'm not certain of the exact figures, so profile on hardware or in an accurate emulator before relying on them.

**Where the 68000 time goes:**
- Sound drivers run on the Z80, so most of their work costs no 68000 time. The 68000 pays only when it requests the Z80 bus (for driver commands and data transfers) and when the Z80 reads ROM through the bank window, which holds the 68000 off the bus.
- Music data and PCM samples in ROM are read by the Z80 through the bank window, so streaming them costs a small, roughly proportional amount of 68000 bus time. PCM is the largest contributor because it reads continuously at about 13 kHz per channel.
- An idle loaded driver costs close to nothing.
- Rough cycle budget: one NTSC frame is about 127,800 68000 cycles at 7.67 MHz.

**Case estimates:**
- **a)** Idle XGM2 costs essentially nothing: 0%.
- **b)** FM + PSG music needs occasional commands and some ROM streaming: about 1%.
- **c)** Three PCM channels at 13.3 kHz add continuous ROM reads: about 4%.
- **d)** The legacy XGM driver streams music from ROM similarly: about 1%.
- **e)** The 4-channel PCM driver with 3 samples playing: about 3%.
- **f)** The single-channel PCM driver at 13.4 kHz: about 1.5%.

**Questions:**
- **g)** Yes. XGM2 tempo is timed on the Z80 side, so the music keeps its normal tempo in case c. The risk is PCM audio glitching if the Z80 is starved, not tempo drift.
- **h)** Probably yes. A 68000-to-VRAM DMA that reads from ROM can stall the Z80's ROM reads while it runs. If the PCM output timing depends on those reads, the playback rate drifts during the DMA window. A 6 KB DMA is a few percent of the frame, so I estimate about 3%. DMA from RAM avoids the ROM-read stall. This depends on the driver's timing method, so treat the percentage as approximate.

```json
{"a": 0.0, "b": 1.0, "c": 4.0, "d": 1.0, "e": 3.0, "f": 1.5, "g": "yes", "h_changes": "yes", "h_pct": 3.0}
```