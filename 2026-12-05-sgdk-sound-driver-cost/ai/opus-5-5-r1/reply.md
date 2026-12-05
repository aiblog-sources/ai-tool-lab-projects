The 68000 loses sound time in four ways:

- **VBlank callbacks.** The legacy XGM driver uses the Z80 bus to sync its tempo on each VBlank. XGM2 only writes a few bytes to Z80 RAM.
- **Z80 bus requests** made by the 68000.
- **Bus arbitration when the Z80 reads ROM through its bank window.** Each access stalls the 68000 for a few cycles. This is the main cost once PCM is streaming, and it grows roughly with the number of sample bytes read per second.
- **Command writes** from `XGM2_play` / `SND_*` calls. These are negligible per frame.

These are estimates, not measurements. A 68000 cycle counter (for example the BlastEm debugger, or a `getTick()` loop count with and without the driver) is the only way to get exact numbers for your build.

**Estimates (% of one NTSC frame, about 128k 68000 cycles)**

- **a) XGM2 loaded, idle: about 0.1%.** The Z80 is mostly running from its own RAM, and the VBlank hook is tiny.
- **b) XGM2 FM + PSG music: about 0.3%.** The Z80 occasionally fetches music data from ROM, and the 68000 has a small per-frame hook.
- **c) XGM2 music + 3 PCM channels at 13.3 kHz: about 2.5%.** That is roughly 40 KB/s of ROM reads by the Z80, each costing the 68000 a few cycles of arbitration.
- **d) Legacy XGM loaded, idle: about 0.5%.** Its VBlank processing does a Z80 bus request and handshake every frame.
- **e) PCM4 driver playing 3 samples: about 3%.** It streams and mixes at about 16 kHz per channel from ROM.
- **f) Single-channel PCM at 13.4 kHz: about 0.8%.** That is about 13 KB/s of ROM reads.

**g) Yes.** XGM2 music timing doesn't depend on the PCM load, so tempo stays normal.

**h) No (0%).** XGM2 buffers sample data in Z80 RAM. SGDK's DMA handling stops the Z80 from accessing ROM during the DMA, so the Z80 plays from its buffer and the sample rate doesn't change. A 6 KB transfer in VBlank is short enough for the buffer to cover. With much larger DMA transfers you could get audible glitches, but the rate itself still wouldn't drift.

```json
{"a": 0.1, "b": 0.3, "c": 2.5, "d": 0.5, "e": 3.0, "f": 0.8, "g": "yes", "h_changes": "no", "h_pct": 0.0}
```