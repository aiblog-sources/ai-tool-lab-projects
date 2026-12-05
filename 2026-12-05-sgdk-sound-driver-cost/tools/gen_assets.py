#!/usr/bin/env python3
"""Writes the test sound assets into assets/:

  song.vgm   an original 16-second loop for the YM2612 (5 FM channels) and the SN76489 PSG (3 tones + noise),
             written note by note from code. It is test data, not a composition: it exists to keep the sound
             drivers as busy as a typical game tune (a register write burst every 8 frames on most channels).
  loop1.wav  three 8-bit mono PCM samples (13,300 Hz) generated from code: a drum loop (kick + noise snare),
  loop2.wav  a buzzy bass tone and a filtered noise "engine". Each lasts 2 s and is played with loop on, so a
  loop3.wav  PCM channel stays busy for the whole run.

Nothing here comes from an existing game or recording. MIT license like the rest of the repository.
usage: gen_assets.py
"""
import math
import random
import struct
import wave
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "assets"
FM_CLOCK = 7670453
PSG_CLOCK = 3579545
FRAME = 735            # VGM samples (44.1 kHz) per NTSC frame
STEP = 8               # frames per sixteenth note
STEPS = 128            # 8 bars of 16 sixteenths = 1,024 frames, about 17 s


def note_hz(n):
    """MIDI note number to Hz"""
    return 440.0 * 2 ** ((n - 69) / 12)


def fm_fnum(hz):
    """YM2612 block and F-number for a frequency"""
    for block in range(8):
        fnum = round(hz * (1 << 20) / (FM_CLOCK / 144) / 2 ** (block - 1))
        if fnum < 2048:
            return block, fnum
    raise ValueError(hz)


class Vgm:
    def __init__(self):
        self.data = bytearray()
        self.samples = 0

    def fm(self, ch, reg, val):
        """ch 0-5; registers 0x30+ are per channel (offset ch % 3), port 1 for ch 3-5"""
        port = 0x53 if ch >= 3 else 0x52
        self.data += bytes([port, reg + (ch % 3), val])

    def fm_global(self, reg, val):
        self.data += bytes([0x52, reg, val])

    def psg(self, val):
        self.data += bytes([0x50, val])

    def wait_frames(self, n):
        for _ in range(n):
            self.data += b"\x62"
        self.samples += n * FRAME

    def write(self, path, loop_at=0):
        body = bytes(self.data) + b"\x66"
        hdr = bytearray(0x100)
        hdr[0:4] = b"Vgm "
        struct.pack_into("<I", hdr, 0x04, 0x100 + len(body) - 4)
        struct.pack_into("<I", hdr, 0x08, 0x150)
        struct.pack_into("<I", hdr, 0x0C, PSG_CLOCK)
        struct.pack_into("<I", hdr, 0x18, self.samples)
        struct.pack_into("<I", hdr, 0x1C, 0x100 + loop_at - 0x1C)
        struct.pack_into("<I", hdr, 0x20, self.samples)
        struct.pack_into("<I", hdr, 0x24, 60)
        struct.pack_into("<H", hdr, 0x28, 0x0009)
        hdr[0x2A] = 16
        struct.pack_into("<I", hdr, 0x2C, FM_CLOCK)
        struct.pack_into("<I", hdr, 0x34, 0x100 - 0x34)
        path.write_bytes(bytes(hdr) + body)


# operator settings per instrument: (DT/MUL, TL, RS/AR, AM/D1R, D2R, D1L/RR) x 4 operators, FB/ALG
INSTR = {
    "bass": ([(0x01, 0x1C, 0x1F, 0x0A, 0x02, 0x47), (0x00, 0x22, 0x1F, 0x0C, 0x02, 0x47),
              (0x01, 0x18, 0x1F, 0x0A, 0x02, 0x47), (0x01, 0x04, 0x1F, 0x08, 0x02, 0x48)], 0x34),
    "pad": ([(0x02, 0x24, 0x10, 0x03, 0x01, 0x25), (0x04, 0x30, 0x10, 0x03, 0x01, 0x25),
             (0x01, 0x0C, 0x10, 0x03, 0x01, 0x25), (0x01, 0x0C, 0x10, 0x03, 0x01, 0x25)], 0x04),
    "lead": ([(0x03, 0x20, 0x1F, 0x05, 0x02, 0x26), (0x01, 0x28, 0x1F, 0x05, 0x02, 0x26),
              (0x02, 0x1E, 0x1F, 0x05, 0x02, 0x26), (0x01, 0x08, 0x1F, 0x06, 0x02, 0x27)], 0x3A),
}
OP_SLOTS = [0x0, 0x8, 0x4, 0xC]  # register offsets for operators 1, 2, 3, 4 (S1 S3 S2 S4 order in the chip)
KEY = [0, 1, 2, 4, 5, 6]


def set_instr(v, ch, name):
    ops, fbalg = INSTR[name]
    for slot, (dtmul, tl, ar, d1r, d2r, rr) in zip(OP_SLOTS, ops):
        for base, val in ((0x30, dtmul), (0x40, tl), (0x50, ar), (0x60, d1r), (0x70, d2r), (0x80, rr), (0x90, 0)):
            v.fm(ch, base + slot, val)
    v.fm(ch, 0xB0, fbalg)
    v.fm(ch, 0xB4, 0xC0)


def key(v, ch, on):
    v.fm_global(0x28, (0xF0 if on else 0x00) | KEY[ch])


def play_note(v, ch, n):
    block, fnum = fm_fnum(note_hz(n))
    key(v, ch, False)
    v.fm(ch, 0xA4, (block << 3) | (fnum >> 8))
    v.fm(ch, 0xA0, fnum & 0xFF)
    key(v, ch, True)


def psg_tone(v, chan, hz, vol):
    """chan 0-2; vol 0 (loud) to 15 (off)"""
    n = max(1, min(1023, round(PSG_CLOCK / (32 * hz))))
    v.psg(0x80 | (chan << 5) | (n & 0x0F))
    v.psg((n >> 4) & 0x3F)
    v.psg(0x90 | (chan << 5) | vol)


def song():
    v = Vgm()
    v.fm_global(0x22, 0x00)
    v.fm_global(0x27, 0x00)
    v.fm_global(0x2B, 0x00)  # DAC off: channel 6 stays free for the drivers' PCM
    for ch, name in ((0, "bass"), (1, "pad"), (2, "pad"), (3, "pad"), (4, "lead")):
        set_instr(v, ch, name)
    for c in range(4):
        v.psg(0x90 | (c << 5) | 0x0F)
    roots = [45, 41, 43, 40]                          # A2 F2 G2 E2, two bars each
    chords = {45: (57, 60, 64), 41: (57, 60, 65), 43: (59, 62, 67), 40: (56, 59, 64)}
    lead = [69, 72, 76, 74, 72, 71, 69, 67, 69, 71, 72, 74, 76, 74, 72, 71]
    loop_at = len(v.data)
    for s in range(STEPS):
        root = roots[(s // 32) % 4]
        if s % 2 == 0:                                # bass every eighth note, octave jumps
            play_note(v, 0, root + (12 if s % 4 == 2 else 0))
        if s % 16 == 0:                               # pad chord every bar
            for ch, n in zip((1, 2, 3), chords[root]):
                play_note(v, ch, n)
        if s % 4 == 0:                                # lead on quarter notes
            play_note(v, 4, lead[(s // 4) % 16])
        psg_tone(v, 0, note_hz(root + 24), 6 if s % 4 == 0 else 10)   # arpeggio-ish PSG square
        psg_tone(v, 1, note_hz(chords[root][s % 3] + 12), 9)
        v.psg(0xE0 | 0x04 | (1 if s % 4 == 2 else 0))   # white noise hi-hat
        v.psg(0xF0 | (3 if s % 2 == 0 else 8))
        v.wait_frames(STEP)
    v.write(OUT / "song.vgm", loop_at)
    return v.samples / 44100


def write_wav(path, samples, rate=13300):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(1)
        w.setframerate(rate)
        w.writeframes(bytes(max(0, min(255, int(128 + 120 * s))) for s in samples))


def pcm_assets(rate=13300, secs=2.0):
    rnd = random.Random(5)
    n = int(rate * secs)
    beat = rate // 4                                   # 4 hits per second
    drums = []
    for i in range(n):
        t = (i % beat) / rate
        hit = (i // beat) % 4
        if hit in (0, 2):                              # kick: falling sine
            s = math.sin(2 * math.pi * (55 + 120 * math.exp(-t * 30)) * t) * math.exp(-t * 9)
        else:                                          # snare: noise burst
            s = (rnd.random() * 2 - 1) * math.exp(-t * 14)
        drums.append(s * 0.9)
    bass = [0.7 * (1 if math.sin(2 * math.pi * 82.4 * i / rate) > 0 else -1) * (0.6 + 0.4 * math.sin(i / rate * 6))
            for i in range(n)]
    eng, lp = [], 0.0
    for i in range(n):
        lp += 0.08 * ((rnd.random() * 2 - 1) - lp)
        eng.append(max(-1, min(1, lp * 4 * (0.7 + 0.3 * math.sin(2 * math.pi * 3 * i / rate)))))
    for name, data in (("loop1.wav", drums), ("loop2.wav", bass), ("loop3.wav", eng)):
        write_wav(OUT / name, data, rate)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    secs = song()
    pcm_assets()
    print(f"song.vgm {secs:.1f} s, {(OUT / 'song.vgm').stat().st_size} bytes; 3 PCM loops")
