# Estimated 68000 cost of SGDK sound drivers (NTSC, 60 fps)

These are best estimates, not measurements. They come from how the drivers work.

**Where the 68000 time goes:** The Z80 runs the drivers. The 68000 only pays in two places:
- **VBlank work:** frame sync, Z80 bus requests and command writes.
- **Bus contention:** each time the Z80 reads ROM through the bank window, the 68000 stalls for a few cycles. This grows with how many PCM bytes and music bytes the Z80 fetches per second.

**Estimates per case:**

- **a) XGM2 loaded, idle: ~0.1%.** The VBlank hook is tiny. The Z80 only polls its own RAM, so it causes no 68k bus traffic.
- **b) XGM2 FM+PSG music: ~0.5%.** This is the VBlank sync plus the Z80 streaming music data from ROM. Music is a small number of bytes per frame.
- **c) XGM2 music + 3×13.3 kHz PCM: ~2%.** That is about 40 KB/s of ROM sample reads plus the music data. At a few 68k cycles lost per Z80 ROM access, this comes to roughly 150–170k of the ~7.67M cycles per second.
- **d) Legacy XGM, idle: ~0.3%.** Its VBlank routine still does a Z80 bus request and release each frame to step the frame counter. This costs more per frame than XGM2.
- **e) PCM4, 3 samples: ~2.5%.** It has no VBlank work, but it streams 3 channels at about 16 kHz from ROM, which is about 48 KB/s.
- **f) Single-channel PCM at 13.4 kHz: ~0.7%.** This is about 13 KB/s of ROM reads.

**Yes/no questions:**

- **g) Normal tempo in case c? Yes.** XGM2 runs music timing and PCM mixing independently. Adding PCM does not slow the music down.
- **h) Does 6 KB/frame VRAM DMA change the XGM2 PCM rate? No.** SGDK's DMA queue tells the XGM2 driver when a DMA is in progress. The Z80 avoids ROM access during that window and plays from its internal buffer, so the output rate stays fixed. The legacy XGM and the PCM/PCM4 drivers can slow down or glitch during long DMAs. XGM2 is designed to avoid that.

```json
{"a": 0.1, "b": 0.5, "c": 2.0, "d": 0.3, "e": 2.5, "f": 0.7, "g": "yes", "h_changes": "no", "h_pct": 0.0}
```