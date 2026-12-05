#!/usr/bin/env python3
"""Writes results/summary.md from results/bench*.json, results/pitch.json and ai/*/answers.json.
usage: summary.py
"""
import json
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
R = HERE / "results"
CYC = 44
FRAME = 128005


def load(name):
    p = R / name
    return json.loads(p.read_text()) if p.exists() else {}


def last(r, k):
    return r["stats"][-1][k] if r["stats"] else 0


def music_speed(r):
    """music frames played per game frame between the first and last statistics reads (64 frames apart)"""
    s = r["stats"]
    if len(s) < 2 or not s[-1]["st_elapsed"]:
        return None
    return (s[-1]["st_elapsed"] - s[0]["st_elapsed"]) / (64 * (len(s) - 1))


def cost(r, base):
    lost = (base["spin_mean"] - r["spin_mean"]) * CYC
    return round(lost), 100 * lost / FRAME


def main():
    st, rb, nh = load("bench.json"), load("bench_rebuilt.json"), load("bench_nohalt.json")
    pitch = load("pitch.json")
    out = ["# Results", "", "Genesis Plus GX (libretro, 60bee4c) via mdspikes-wav, 1,500 frames per ROM, SGDK image "
           "`ghcr.io/stephane-d/sgdk:latest` (SGDK_VERSION 2.09). One spin iteration = 44 68000 cycles; "
           f"one NTSC frame = {FRAME:,} cycles as the core counts them.", ""]

    out += ["## 68000 time lost to the sound driver (no DMA)", "",
            "| Condition | Spin per frame (min-max) | Cycles lost per frame | % of frame | Driver stats at the end |",
            "| --- | --- | --- | --- | --- |"]
    base = st["none"]
    for k, r in st.items():
        if r["condition"]["dma_bytes"]:
            continue
        c, pct = cost(r, base)
        stats = ""
        if r["condition"]["driver"] == "xgm2":
            sp = music_speed(r)
            stats = (f"Z80 load {last(r, 'st_load')}%, PCM rate {last(r, 'st_rate'):,}, missed {last(r, 'st_missed')}"
                     + (f", music speed {sp:.3f}" if sp else ""))
        out.append(f"| `{k}` | {r['spin_mean']:,} ({r['spin_min']:,}-{r['spin_max']:,}) | {c:,} | {pct:.2f} | {stats} |")

    out += ["", "## With 6 KB of DMA per frame (SGDK DMA queue, flushed in VBlank)", "",
            "Sound cost here is against `none_dma6k` (the DMA itself costs the 68000 "
            f"{cost(st['none_dma6k'], base)[0]:,} cycles per frame).", "",
            "| Condition | Library | Sound cost per frame (cycles) | % of frame | XGM2 PCM rate | XGM2 DMA wait | Music speed |",
            "| --- | --- | --- | --- | --- | --- | --- |"]
    for lib, data in (("stock", st), ("nohalt", nh)):
        if "none_dma6k" not in data:
            continue
        b = data["none_dma6k"]
        for k, r in data.items():
            if not r["condition"]["dma_bytes"] or k == "none_dma6k":
                continue
            c, pct = cost(r, b)
            sp = music_speed(r)
            out.append(f"| `{k}` | {lib} | {c:,} | {pct:.2f} | {last(r, 'st_rate') or '-'} | "
                       f"{last(r, 'st_dmawait') if r['condition']['driver'] == 'xgm2' else '-'} | "
                       f"{f'{sp:.3f}' if sp else '-'} |")

    if pitch:
        out += ["", "## Pitch of the 82.4 Hz bass loop (XGM2, one PCM channel)", "",
                "| Library | No DMA | 6 KB DMA per frame |", "| --- | --- | --- |"]
        for lib, d in pitch.items():
            out.append(f"| {lib} | {d['xgm2_bass']['fundamental_hz']} Hz | {d['xgm2_bass_dma6k']['fundamental_hz']} Hz |")

    if rb:
        same = sum(1 for k in st if k in rb and st[k]["spin_mean"] == rb[k]["spin_mean"])
        out += ["", f"Control: the image's sources rebuilt (`sgdk/rebuilt`) gave the same mean spin count as the "
                    f"shipped library in {same} of {len(st)} conditions."]

    # AI answers
    meas = dict(a=cost(st["xgm2_idle"], base)[1], b=cost(st["xgm2_music"], base)[1],
                c=cost(st["xgm2_music_pcm3"], base)[1], d=cost(st["xgm_idle"], base)[1],
                e=cost(st["pcm4_pcm3"], base)[1], f=cost(st["pcm_pcm1"], base)[1])
    rows = []
    for p in sorted((HERE / "ai").glob("*/answers.json")):
        rows.append(json.loads(p.read_text()))
    if rows:
        out += ["", "## What Claude estimated (no tools, before seeing any measurement)", "",
                "% of an NTSC frame of 68000 time. Each cell: the replies of 3 runs.", "",
                "| Case | Measured | " + " | ".join(sorted({r['model'] for r in rows})) + " |",
                "| --- | --- |" + " --- |" * len({r['model'] for r in rows})]
        models = sorted({r['model'] for r in rows})
        labels = dict(a="a) XGM2 idle", b="b) XGM2 music", c="c) XGM2 music + 3 PCM", d="d) legacy XGM idle",
                      e="e) PCM4, 3 samples", f="f) single PCM")
        for key, label in labels.items():
            cells = []
            for m in models:
                v = [r["answers"][key] for r in rows if r["model"] == m and r["answers"]]
                cells.append(", ".join(f"{x:g}" for x in v))
            out.append(f"| {label} | {meas[key]:.2f} | " + " | ".join(cells) + " |")
        for key, label, truth in (("g", "g) music keeps tempo with 3 PCM", "no (93%)"),
                                  ("h_changes", "h) 6 KB DMA changes the PCM rate", "yes (-12%)")):
            cells = []
            for m in models:
                v = [str(r["answers"][key]) for r in rows if r["model"] == m and r["answers"]]
                cells.append(", ".join(v))
            out.append(f"| {label} | {truth} | " + " | ".join(cells) + " |")
        usd = sum(r["cost_usd"] or 0 for r in rows)
        out += ["", f"{len(rows)} replies, USD {usd:.3f} in total (as reported by `claude -p`)."]
    (R / "summary.md").write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
