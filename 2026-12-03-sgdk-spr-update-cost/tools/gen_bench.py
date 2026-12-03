#!/usr/bin/env python3
"""Writes one SGDK ROM project per condition in bench/<condition>/ (cost runs) and edges/<condition>/ (edge runs).

Cost runs: phases of PHASE_LEN game loops; at the start of phase p the ROM adds sprites with SPR_addSprite until
N[p] are active (never released). Each loop does the condition's per-sprite work, calls SPR_update() once and
SYS_doVBlankProcess(). The profiler (mdspikes) charges cycles to the C line of each call, so the SPR_update() line,
the setter lines and the whole loop are measured separately.

Modes (what the game loop does per sprite):
  still        nothing after SPR_addSprite
  move         SPR_setPosition every loop (x alternates +1/-1)
  off          move, but every sprite is off screen (x around -120)
  edge_r       move, every sprite straddles the right screen edge
  anim         move + SGDK auto animation (4 frames, a new frame every 8 loops, tiles streamed from ROM)
  depth        move + SPR_setDepth every loop with a depth that reorders the list
  depth_same   move + SPR_setDepth every loop with an unchanged depth (no reorder)
  hflip        move, sprite flipped horizontally
Visibility (how the sprite is set up after SPR_addSprite):
  default      nothing: in SGDK 2.09 SPR_addSprite has no auto visibility, the sprite is always in the sprite table
  auto         SPR_setVisibility(AUTO_SLOW): per hardware sprite, every time the position changes
  fast         SPR_setVisibility(AUTO_FAST): one test for the whole sprite
  hidden       SPR_setVisibility(HIDDEN)
  manual       the game decides: VISIBLE or HIDDEN from its own on-screen test, called only when it changes

Edge runs: 4 still sprites half outside one screen edge (left, right, top or bottom), to see which visibility modes
show them. Read with tools/edges.py.

The art is drawn as code (fully opaque blocks with a pattern), so rescomp cuts big frames into a fixed number of
32x32 hardware sprites. It is test data, not pixel art.
"""
import shutil
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent.parent
PHASE_LEN = 60
SCREEN_W, SCREEN_H = 320, 224

PHASES_1 = [0, 1, 2, 4, 8, 16, 24, 32, 48, 64, 80]   # objects; 1 VDP sprite each -> up to 80 (the SAT limit)
PHASES_2 = [0, 1, 2, 4, 8, 16, 24, 32, 40]
PHASES_4 = [0, 1, 2, 4, 8, 12, 16, 20]

# name: (sprite w, h in px, mode, visibility, phases)
CONDITIONS = {
    "still_16": (16, 16, "still", "default", PHASES_1),
    "move_16": (16, 16, "move", "default", PHASES_1),
    "move_16_auto": (16, 16, "move", "auto", PHASES_1),
    "move_16_fast": (16, 16, "move", "fast", PHASES_1),
    "move_16_manual": (16, 16, "move", "manual", PHASES_1),
    "move_16_hidden": (16, 16, "move", "hidden", PHASES_1),
    "off_16": (16, 16, "off", "default", PHASES_1),
    "off_16_auto": (16, 16, "off", "auto", PHASES_1),
    "off_16_manual": (16, 16, "off", "manual", PHASES_1),
    "anim_16": (16, 16, "anim", "default", PHASES_1),
    "depth_16": (16, 16, "depth", "default", PHASES_1),
    "depth_same_16": (16, 16, "depth_same", "default", PHASES_1),
    "move_32": (32, 32, "move", "default", PHASES_1),
    "move_32_auto": (32, 32, "move", "auto", PHASES_1),
    "still_64x32": (64, 32, "still", "default", PHASES_2),
    "move_64x32": (64, 32, "move", "default", PHASES_2),
    "move_64x32_auto": (64, 32, "move", "auto", PHASES_2),
    "move_64x32_fast": (64, 32, "move", "fast", PHASES_2),
    "edge_r_64x32_auto": (64, 32, "edge_r", "auto", PHASES_2),
    "edge_r_64x32_fast": (64, 32, "edge_r", "fast", PHASES_2),
    "move_64": (64, 64, "move", "default", PHASES_4),
    "move_64_auto": (64, 64, "move", "auto", PHASES_4),
    "move_64_manual": (64, 64, "move", "manual", PHASES_4),
    "edge_r_64_auto": (64, 64, "edge_r", "auto", PHASES_4),
    "hflip_64_auto": (64, 64, "hflip", "auto", PHASES_4),
}

# edge runs: every size x side x visibility, 4 still sprites half outside the edge
EDGE_SIZES = [(16, 16), (64, 32)]
EDGE_SIDES = ["edge_l", "edge_r", "edge_t", "edge_b"]
EDGE_VIS = ["default", "auto", "fast", "manual"]
EDGES = {f"{side}_{w}x{h}_{vis}": (w, h, side, vis, [4])
         for (w, h) in EDGE_SIZES for side in EDGE_SIDES for vis in EDGE_VIS}
# screenshots for the write-up: one 64x32 sprite on each edge
DEMOS = {f"demo_{vis}": (64, 32, "edge_all", vis, [4]) for vis in ("default", "auto")}

ALL_MODES = ["still", "move", "off", "edge_r", "edge_l", "edge_t", "edge_b", "edge_all", "anim", "depth", "depth_same", "hflip"]
ALL_VIS = ["default", "auto", "fast", "hidden", "manual"]
SPRITE_VRAM = 1300   # tiles for the sprite engine (SPR_init() gives 420: not enough for 80 32x32 or 20 64x64)

PAL = [(0, 0, 0), (17, 17, 34), (34, 68, 102), (51, 102, 153), (102, 153, 204), (204, 221, 238),
       (136, 51, 34), (204, 102, 51), (238, 187, 85), (255, 238, 170), (34, 102, 51), (85, 170, 85),
       (170, 221, 119), (255, 255, 255), (0, 0, 0), (0, 0, 0)]
FRAMES = 4

MAIN = r"""#include <genesis.h>
#include "sprites.h"

%(DEFINES)s
#define W %(W)d
#define H %(H)d
#define NPHASE %(NPHASE)d
#define PHASE_LEN %(PHASE_LEN)d
#define MAXSPR %(MAXSPR)d
static const u16 phase_n[NPHASE] = { %(PHASES)s };

volatile u16 tick;      /* game loops so far (read by the profiler) */
volatile u16 phase;
volatile u16 active;    /* sprites active in this loop */
volatile s16 numsprite; /* frame->numSprite of sprite 0 (bit 7 set: single VDP sprite fast path) */
volatile u16 failed;    /* SPR_addSprite calls that returned NULL (must stay 0) */
volatile u16 vdpused;   /* entries in the sprite table SPR_update built (link chain from entry 0) */

static Sprite* spr[MAXSPR];
static s16 bx[MAXSPR];
static s16 by[MAXSPR];
static bool shown[MAXSPR];

static void add(u16 i)
{
    s16 x = 8 + (i %% 10) * 30;
    s16 y = 8 + (i / 10) * 26;
#if MODE_off
    x = -120 - (i & 7);
#elif MODE_edge_r
    x = 320 - W / 2;
    y = 8 + (i %% 5) * 40;
#elif MODE_edge_l
    x = -(W / 2);
    y = 8 + i * (H + 8);
#elif MODE_edge_t
    x = 8 + i * (W + 8);
    y = -(H / 2);
#elif MODE_edge_b
    x = 8 + i * (W + 8);
    y = 224 - H / 2;
#elif MODE_edge_all
    /* one sprite per edge: left, top, right, bottom */
    static const s16 ex[4] = { -(W / 2), 160 - W / 2, 320 - W / 2, 160 - W / 2 };
    static const s16 ey[4] = { 112 - H / 2, -(H / 2), 112 - H / 2, 224 - H / 2 };
    x = ex[i];
    y = ey[i];
#endif
    bx[i] = x;
    by[i] = y;
    spr[i] = SPR_addSprite(&spr_box, x, y, TILE_ATTR(PAL1, 0, 0, MODE_hflip ? 1 : 0));
    if (!spr[i]) { failed++; return; }
    shown[i] = TRUE;
#if VIS_auto
    SPR_setVisibility(spr[i], AUTO_SLOW);
#elif VIS_fast
    SPR_setVisibility(spr[i], AUTO_FAST);
#elif VIS_hidden
    SPR_setVisibility(spr[i], HIDDEN);
#endif
#if MODE_anim
    SPR_setAnim(spr[i], 0);
#else
    SPR_setAnimationLoop(spr[i], FALSE);
    SPR_setFrame(spr[i], 0);
#endif
}

int main(bool hard)
{
    (void) hard;
    SPR_initEx(%(VRAM)d);
    PAL_setPalette(PAL1, spr_box.palette->data, DMA);
    u16 n = 0;

    while (TRUE)
    {
        tick++;
        u16 p = (tick - 1) / PHASE_LEN;
        if (p >= NPHASE) p = NPHASE - 1;
        phase = p;
        while (n < phase_n[p] && !failed) add(n++);
        active = n;
        const s16 dx = (tick & 1) ? 1 : -1;
        for (u16 i = 0; i < n; i++)
        {
#if !(MODE_still || MODE_edge_l || MODE_edge_t || MODE_edge_b || MODE_edge_all)
            bx[i] += dx;
            SPR_setPosition(spr[i], bx[i], by[i]);
#endif
#if VIS_manual
            { const bool on = (bx[i] > -W) && (bx[i] < 320) && (by[i] > -H) && (by[i] < 224); if (on != shown[i]) { SPR_setVisibility(spr[i], on ? VISIBLE : HIDDEN); shown[i] = on; } }
#endif
#if MODE_depth
            SPR_setDepth(spr[i], (s16) (((tick + i * 5) & 31) - 16));
#elif MODE_depth_same
            SPR_setDepth(spr[i], (s16) i);
#endif
        }
        SPR_update();
        if (n)
        {
            /* outside the measured lines: what SPR_update built (frame pointer is only set by SPR_update) */
            numsprite = spr[0]->frame->numSprite;
            u16 k = 0, c = 0;
            if (vdpSpriteCache[0].y) { c = 1; while (vdpSpriteCache[k].link && c < 81) { k = vdpSpriteCache[k].link; c++; } }
            vdpused = c;
        }
        SYS_doVBlankProcess();
    }
    return 0;
}
"""


def draw(w, h, path):
    """FRAMES frames side by side, every pixel opaque (index 1-13), a different stripe offset per frame."""
    img = Image.new("P", (w * FRAMES, h))
    flat = []
    for c in PAL:
        flat += list(c)
    img.putpalette(flat)
    px = img.load()
    for f in range(FRAMES):
        for y in range(h):
            for x in range(w):
                edge = x in (0, w - 1) or y in (0, h - 1)
                v = 1 if edge else 2 + ((x + y + 3 * f) // 3 + (x * y) % 5) % 12
                px[f * w + x, y] = v
    img.save(path)


def write(root, name, w, h, mode, vis, phases):
    proj = root / name
    if proj.exists():
        shutil.rmtree(proj)
    (proj / "src").mkdir(parents=True)
    (proj / "res").mkdir()
    draw(w, h, proj / "res" / "box.png")
    # SPRITE name img wTiles hTiles compression time collision opt_type
    time = 8 if mode == "anim" else 0
    (proj / "res" / "sprites.res").write_text(
        f'SPRITE spr_box "box.png" {w // 8} {h // 8} NONE {time} NONE SPRITE\n')
    defines = [f"#define MODE_{m} {int(m == mode)}" for m in ALL_MODES]
    defines += [f"#define VIS_{v} {int(v == vis)}" for v in ALL_VIS]
    (proj / "src" / "main.c").write_text(MAIN % dict(
        DEFINES="\n".join(defines), W=w, H=h, NPHASE=len(phases), PHASE_LEN=PHASE_LEN, MAXSPR=max(phases),
        PHASES=", ".join(map(str, phases)), VRAM=SPRITE_VRAM))


def main():
    only = set(sys.argv[1].split(",")) if len(sys.argv) > 1 else None
    for root, table in ((HERE / "bench", CONDITIONS), (HERE / "edges", EDGES), (HERE / "demo", DEMOS)):
        root.mkdir(exist_ok=True)
        for name, (w, h, mode, vis, phases) in table.items():
            if only and name not in only:
                continue
            write(root, name, w, h, mode, vis, phases)


if __name__ == "__main__":
    main()
