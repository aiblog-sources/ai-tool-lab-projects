#!/usr/bin/env python3
"""Draws the test sprite as code: a 32x32 beetle, 8 walk frames side by side (256x32), 16-colour indexed PNG.

Not pixel art by an artist: shapes, shading and a dither texture computed per pixel, so the tiles are not flat and
compress more like real art than a solid shape would. Index 0 is transparent (SGDK convention).

usage: art.py OUT.png
"""
import math
import sys

from PIL import Image

PAL = [
    (255, 0, 255),   # 0 transparent
    (17, 17, 34),    # 1 outline
    (34, 68, 34),    # 2 shell dark
    (51, 119, 51),   # 3 shell mid
    (102, 170, 68),  # 4 shell light
    (187, 221, 119), # 5 highlight
    (85, 51, 34),    # 6 leg dark
    (136, 85, 51),   # 7 leg light
    (238, 238, 221), # 8 eye white
    (204, 34, 34),   # 9 eye red
    (68, 85, 119),   # 10 belly dark
    (102, 119, 153), # 11 belly light
    (221, 170, 51),  # 12 spot
    (255, 255, 255), # 13 glint
    (0, 0, 0),       # 14 unused
    (0, 0, 0),       # 15 unused
]
W = H = 32
FRAMES = 8


def h(x, y, f):
    """small deterministic hash, 0..255"""
    v = (x * 374761393 + y * 668265263 + f * 2147483647) & 0xFFFFFFFF
    v = (v ^ (v >> 13)) * 1274126177 & 0xFFFFFFFF
    return (v ^ (v >> 16)) & 0xFF


def frame(f):
    px = [[0] * W for _ in range(H)]
    t = 2 * math.pi * f / FRAMES
    bob = round(math.sin(t * 2))            # body bobs twice per cycle
    cx, cy = 15.5, 14.5 + bob
    rx, ry = 11.5, 9.0
    # legs: three per side, alternating phase
    for k in range(3):
        for side in (-1, 1):
            ph = t + k * 2.1 + (0 if side < 0 else math.pi)
            lx0 = cx + side * (5 + k * 3) - side * 2
            ly0 = cy + 6
            lx1 = lx0 + side * (3 + 2 * math.cos(ph))
            ly1 = min(30.0, ly0 + 6 + 2 * math.sin(ph))
            for s in range(12):
                u = s / 11
                x = round(lx0 + (lx1 - lx0) * u)
                y = round(ly0 + (ly1 - ly0) * u)
                if 0 <= x < W and 0 <= y < H:
                    px[y][x] = 7 if (x + y + f) % 3 else 6
    # shell and belly
    for y in range(H):
        for x in range(W):
            dx, dy = (x - cx) / rx, (y - cy) / ry
            d = dx * dx + dy * dy
            if d <= 1.0:
                if dy > 0.45:
                    c = 11 if (h(x, y, f) & 3) else 10
                else:
                    light = -0.6 * dx - 0.8 * dy  # light from top left
                    n = (h(x, y, 0) - 128) / 512  # texture fixed to the shell, not the frame
                    v = light + n + 0.15 * math.sin(t + x * 0.7)
                    c = 5 if v > 0.55 else 4 if v > 0.15 else 3 if v > -0.35 else 2
                    # spots that slide a little as the shell breathes
                    for sx, sy in ((-4, -3), (3, -4), (6, 1), (-2, 2)):
                        if (x - cx - sx - 0.5 * math.cos(t)) ** 2 + (y - cy - sy) ** 2 < 3.2:
                            c = 12
                px[y][x] = c
            elif d <= 1.22 and px[y][x] == 0:
                px[y][x] = 1
    # eyes, blink on frame 5
    for ex in (-4, 4):
        x0, y0 = round(cx + ex), round(cy - ry + 3)
        for yy in range(y0 - 1, y0 + 2):
            for xx in range(x0 - 1, x0 + 2):
                px[yy][xx] = 1 if f == 5 else 8
        if f != 5:
            px[y0][x0 + (1 if math.sin(t) > 0 else 0)] = 9
            px[y0 - 1][x0 - 1] = 13
    return px


def main(out):
    img = Image.new("P", (W * FRAMES, H), 0)
    flat = []
    for c in PAL:
        flat += c
    img.putpalette(flat)
    for f in range(FRAMES):
        p = frame(f)
        for y in range(H):
            for x in range(W):
                img.putpixel((f * W + x, y), p[y][x])
    img.save(out, optimize=False)


if __name__ == "__main__":
    main(sys.argv[1])
