These are estimates, not measurements. SGDK doesn't publish exact 68000-cost figures for its drivers, so profile on hardware or an accurate emulator if the numbers matter.

**Where the 68000 time goes**
1. **VInt work:** the 68000 updates the driver each frame. Usually that means a brief Z80 bus request plus writing the frame/tempo counter and command bytes. This costs a few hundred cycles at most, out of about 127,800 per NTSC frame.
2. **Z80 reads from ROM:** every byte the Z80 reads from 68000 space through the bank window makes the 68000 wait. For PCM this is the dominant cost. It scales with sample rate × channel count.
3. **Your own calls:** `XGM2_play`, `startPlayPCM`, etc. These are one-off and negligible.

**a) XGM2, idle:** only the VInt hook runs, so about 0.1%.

**b) XGM2, FM + PSG:** the Z80 reads only a few to a few dozen bytes of music data per frame from ROM, so about 0.3%.

**c) XGM2 + 3 PCM at 13.3 kHz:** that's about 40,000 ROM reads per second, or about 665 per frame. At roughly 4–5 lost 68000 cycles each, plus music, that comes to about 2.5–3%.

**d) Legacy XGM, idle:** its VInt handler (`XGM_doVBlankProcess`) does a bit more bus-request handshaking than XGM2, so about 0.5%.

**e) 4PCM, 3 samples:** the mixer fetches each channel's bytes from ROM at its fixed rate (about 16 kHz) with no buffering scheme, so about 3%.

**f) 1-channel PCM at 13.4 kHz:** about 13,400 ROM reads per second, so about 1%.

**g) Tempo in case c:** yes. XGM2's music timing is driven by the frame signal from the 68000's VInt, not by Z80 cycle counting. PCM load doesn't slow the music.

**h) 6 KB VBlank DMA:** 6 KB is near the VBlank DMA limit (about 7 KB in H40), so it holds the bus for most of VBlank. On legacy XGM this caused PCM stalls or pitch issues, which is why `XGM_setForceDelayDMA` exists. XGM2 buffers PCM in Z80 RAM and paces output so DMA contention is absorbed. The playback rate therefore shouldn't change, though extreme DMA could still cause small glitches rather than a pitch shift. I'm not fully certain of this one.

```json
{"a": 0.1, "b": 0.3, "c": 2.5, "d": 0.5, "e": 3.0, "f": 1.0, "g": "yes", "h_changes": "no", "h_pct": 0.0}
```