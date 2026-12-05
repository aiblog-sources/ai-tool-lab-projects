#!/usr/bin/env python3
"""Measures the fundamental of the bass loop (generated as an 82.4 Hz square wave) in the recorded audio of the
pitch-check ROMs, to see whether a lower XGM2 PCM rate really plays the sample slower (lower pitch).
FFT over seconds 5 to 24 of the run (mono mix), peak between 50 and 120 Hz, parabolic interpolation.
Adds the result under the library name to results/pitch.json (run it right after bench.py with the same --lib:
roms/*/out/ only holds the last build).
usage: pitch.py --lib stock|rebuilt|nohalt [condition ...]   (default: xgm2_bass xgm2_bass_dma6k)
"""
import json
import sys
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent.parent


def fundamental(path, lo=50.0, hi=120.0, start=5.0, end=24.0):
    with wave.open(str(path)) as w:
        rate = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(float)
    x = x.reshape(-1, 2).mean(axis=1)[int(start * rate):int(end * rate)]
    x = (x - x.mean()) * np.hanning(len(x))
    spec = np.abs(np.fft.rfft(x))
    freqs = np.fft.rfftfreq(len(x), 1 / rate)
    band = np.where((freqs >= lo) & (freqs <= hi))[0]
    k = band[np.argmax(spec[band])]
    a, b, c = np.log(spec[k - 1:k + 2])
    off = 0.5 * (a - c) / (a - 2 * b + c)
    return round(float(freqs[k] + off * (freqs[1] - freqs[0])), 2), rate


def main():
    args = sys.argv[1:]
    if len(args) < 2 or args[0] != "--lib":
        sys.exit(__doc__)
    lib, names = args[1], args[2:] or ["xgm2_bass", "xgm2_bass_dma6k"]
    path = HERE / "results" / "pitch.json"
    out = json.loads(path.read_text()) if path.exists() else {}
    out[lib] = {}
    for n in names:
        f, rate = fundamental(HERE / "roms" / n / "out" / "run.wav")
        out[lib][n] = dict(fundamental_hz=f, audio_rate=rate)
        print(lib, n, f, "Hz")
    path.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
