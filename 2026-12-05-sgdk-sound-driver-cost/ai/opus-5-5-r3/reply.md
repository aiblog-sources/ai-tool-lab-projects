These are estimates, not measurements. SGDK does not publish per-driver 68000-load figures. I reasoned them from how each driver is built. If you need exact numbers, profile your own loop with a scanline counter or a cycle-counting emulator.

**How the cost arises**

All of SGDK's sound drivers do their mixing and register writes on the Z80. The 68000 pays in two ways:

1. **Small 68000-side work.** This is the VInt and frame-sync code. It takes a Z80 bus request and touches a few bytes of Z80 RAM, costing a few hundred cycles per frame at most.
2. **Bus contention.** The sample data is in ROM. Each time the Z80 reads a byte through the bank window, the 68000 is stalled for about 3–4 of its own cycles while the bus is arbitrated.

So the cost is roughly proportional to how many sample bytes per frame the Z80 pulls from ROM. One NTSC frame is about 128,000 68000 cycles. FM and PSG music data is small, so it adds almost nothing.

**Per case**

- **a) XGM2 loaded, nothing playing:** About 0.1%. Only the small frame-sync and VInt work remains.
- **b) XGM2, FM + PSG music:** About 0.3%. A few dozen bytes of music data per frame are read from ROM, plus the sync.
- **c) XGM2, music plus 3 PCM channels at 13.3 kHz:** About 2%. That is roughly 665 sample bytes per frame at ~3–4 stall cycles each, plus the music.
- **d) Legacy XGM loaded, idle:** About 0.3%. The 68000 signals a frame to the Z80 every VInt and checks its state, which costs slightly more than XGM2.
- **e) PCM4 driver, 3 samples playing:** About 2%. At 16 kHz that is roughly 800 ROM reads per frame.
- **f) Single-channel PCM at 13.4 kHz:** About 0.6%. That is roughly 223 ROM reads per frame.

**g) Tempo in case c:** Yes, the music keeps its normal tempo. XGM2 runs PCM mixing and music timing together on the Z80, and the format is designed to hold tempo with 3 PCM channels active.

**h) 6 KB of VRAM DMA per frame:** I believe the PCM playback rate does not change. During 68000-bus DMA the Z80 cannot read ROM. My understanding is that SGDK's DMA queue works with the XGM2 driver to protect against this, and that XGM2 buffers its samples so it can ride through the DMA. The likely effect is at most some jitter, not a lasting change in pitch or rate. I have not verified this, so an audible test or an emulator trace would confirm it. DMA does take 68000 time directly, but that is graphics cost, not sound cost.

```json
{"a": 0.1, "b": 0.3, "c": 2.0, "d": 0.3, "e": 2.0, "f": 0.6, "g": "yes", "h_changes": "no", "h_pct": 0.0}
```