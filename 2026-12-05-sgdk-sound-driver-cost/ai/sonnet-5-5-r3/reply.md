These are informed estimates, not measurements. The 68000 cost of SGDK's sound drivers comes from three things:

1. **Per-frame 68000 work.** This is the driver's VBlank callback, which sends a frame sync or commands to the Z80. Some drivers do a short `Z80_requestBus` for this.
2. **Z80 reads from 68000 ROM through the bank window.** Each byte the Z80 fetches from ROM takes the 68000 bus. The 68000 stalls for roughly 3–4 of its cycles each time, about 0.4–0.5 µs. This cost grows with the PCM byte rate. FM/PSG music data is a small stream, so it costs little.
3. **Bus requests from the 68000.** These are rare during steady playback.

**Estimates:**
- **a) XGM2 loaded, idle:** about 0.1%. Only a tiny VBlank handler runs, and the Z80 runs from its own RAM.
- **b) XGM2, FM + PSG music:** about 0.3%. The handler plus a few hundred bytes per second of music data read from ROM.
- **c) XGM2, music + 3 PCM at 13.3 kHz:** about 2.2%. That is roughly 40 kB/s of ROM fetches at about 0.5 µs each, around 2% of the time, plus the music.
- **d) Legacy XGM loaded, idle:** about 0.2%. Its per-frame sync uses a small bus handshake, so it costs a bit more than XGM2.
- **e) PCM4 playing 3 samples:** about 2.5%. That is roughly 48 kB/s of ROM reads, with somewhat less efficient fetching.
- **f) Single-channel PCM at 13.4 kHz:** about 0.7%. That is 13.4 kB/s of ROM reads.

**g) Does the music keep its normal tempo in case c?** Yes. XGM2 handles music timing on the Z80 side, so PCM load doesn't slow the tempo.

**h) Does a 6 KB VBlank DMA change the XGM2 PCM rate?** No, 0%. As far as I know, SGDK 2.x warns the XGM2 driver before DMA. The Z80 then avoids the 68000 bus and plays from its buffered PCM, so the playback rate stays the same. The main risk is DMA that overruns VBlank by a lot, which can drain the buffer. Even then, the rate is unaffected.

To measure your own build, toggle a background color around your game code. You can also count free cycles with and without the driver running.

```json
{"a": 0.1, "b": 0.3, "c": 2.2, "d": 0.2, "e": 2.5, "f": 0.7, "g": "yes", "h_changes": "no", "h_pct": 0.0}
```