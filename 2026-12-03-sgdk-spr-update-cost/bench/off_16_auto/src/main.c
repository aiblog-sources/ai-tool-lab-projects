#include <genesis.h>
#include "sprites.h"

#define MODE_still 0
#define MODE_move 0
#define MODE_off 1
#define MODE_edge_r 0
#define MODE_edge_l 0
#define MODE_edge_t 0
#define MODE_edge_b 0
#define MODE_edge_all 0
#define MODE_anim 0
#define MODE_depth 0
#define MODE_depth_same 0
#define MODE_hflip 0
#define VIS_default 0
#define VIS_auto 1
#define VIS_fast 0
#define VIS_hidden 0
#define VIS_manual 0
#define W 16
#define H 16
#define NPHASE 11
#define PHASE_LEN 60
#define MAXSPR 80
static const u16 phase_n[NPHASE] = { 0, 1, 2, 4, 8, 16, 24, 32, 48, 64, 80 };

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
    s16 x = 8 + (i % 10) * 30;
    s16 y = 8 + (i / 10) * 26;
#if MODE_off
    x = -120 - (i & 7);
#elif MODE_edge_r
    x = 320 - W / 2;
    y = 8 + (i % 5) * 40;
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
    SPR_initEx(1300);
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
