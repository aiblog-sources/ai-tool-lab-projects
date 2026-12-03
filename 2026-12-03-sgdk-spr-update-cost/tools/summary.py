#!/usr/bin/env python3
"""Writes results/summary.md from results/bench_stock.json, bench_fixed.json and edges.json."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
R = HERE / "results"
FRAME = 128005


def f(n):
    return f"{n:,}"


def main():
    stock = json.loads((R / "bench_stock.json").read_text())
    fixed = json.loads((R / "bench_fixed.json").read_text())
    edges = json.loads((R / "edges.json").read_text())
    L = ["# Results", "",
         "Cycles are 68000 cycles counted by Genesis Plus GX (one NTSC frame = 128,005). `SPR_update` = everything",
         "charged to the `SPR_update();` line (the call and all it calls). Per sprite = least-squares slope over the",
         "phases with 1 or more sprites; base = the call with 0 sprites. Setter columns are per call, from the game",
         "loop lines.", ""]
    for lib, data in (("stock (ghcr.io/stephane-d/sgdk:latest, SGDK_VERSION 2.09)", stock),
                      ("fixed (same sources, v2.10/v2.11 casts restored in updateVisibility)", fixed)):
        L += [f"## SPR_update cost, {lib}", "",
              "| Condition | Size | Visibility | Base | Per sprite | At max N | % of a frame | SAT entries | "
              "SPR_setPosition per call | Other setter per call |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for name, c in data.items():
            ph = c["phases"]
            nmax = max(int(k) for k in ph)
            last = ph[str(nmax)]
            other = ""
            if last["setdepth_mean"]:
                other = f"SPR_setDepth {last['setdepth_mean'] / nmax:.0f}"
            if last["manual_mean"]:
                other = f"own on-screen test {last['manual_mean'] / nmax:.0f}"
            setpos = f"{last['setpos_mean'] / nmax:.0f}" if last["setpos_mean"] else "-"
            L.append(f"| {name} | {c['w']}x{c['h']} | {c['vis']} | {f(ph['0']['update_mean'])} | "
                     f"{c['fit_update']['per_sprite']} | {f(last['update_mean'])} (N={nmax}) | "
                     f"{100 * last['update_mean'] / FRAME:.1f}% | {last['vdp_sprites']} | {setpos} | {other} |")
        L.append("")
    L += ["## Sprites half outside a screen edge (4 still sprites, screenshot at frame 150)", "",
          "| Library | Size | Edge | default | auto (AUTO_SLOW) | fast (AUTO_FAST) | manual |",
          "| --- | --- | --- | --- | --- | --- | --- |"]
    rows = {}
    for k, e in edges.items():
        rows.setdefault((e["lib"], f"{e['w']}x{e['h']}", e["side"]), {})[e["vis"]] = e
    for (lib, size, side), v in rows.items():
        cells = []
        for vis in ("default", "auto", "fast", "manual"):
            e = v[vis]
            cells.append(f"{e['sat_entries']} entries, {100 * e['lit'] // e['full']}% shown")
        L.append(f"| {lib} | {size} | {side.replace('edge_', '')} | " + " | ".join(cells) + " |")
    (R / "summary.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
