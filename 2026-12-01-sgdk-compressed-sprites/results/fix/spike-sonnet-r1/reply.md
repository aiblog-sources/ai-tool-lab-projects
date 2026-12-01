The spikes come from the sprite's compression setting, so the fix is in `resources.res`. `main.c` stays as it is.

**Cause.** In `resources.res`, `spr_beetle` uses `BEST` compression with an animation time of 6. Each time a beetle's animation moves to a new frame, `SPR_update()` must unpack that frame's tiles on the 68000 before it can send them to VRAM. In the late loops, `SPR_update()` costs about 135k cycles, against about 64k in the on-time loops. That extra ~71k pushes the loop past the 128,005-cycle frame budget. The other lines change very little between late and on-time loops.

**Fix.** Store the sprite frames uncompressed with `NONE`. `SPR_update()` then queues the tiles for DMA directly from ROM, with no unpacking on the CPU. A 4×4-tile frame is 512 bytes. Even if all 8 beetles change frame at once, that is 4 KB, which fits in one NTSC vblank's DMA budget.

What the game does and how it looks stay the same: same frames, same 6-frame animation timing, same palette and logic. The ROM gets somewhat larger. The late loops should drop to about the on-time cost, roughly 65% of a frame, leaving plenty of headroom.

If ROM size ever matters, there is another option: keep the compression, unpack every frame into VRAM once at startup with `SPR_loadAllFrames`, and use a frame-change callback that only sets the VRAM index. For this game, `NONE` is the simpler fix.

```res
SPRITE spr_beetle "beetle.png" 4 4 NONE 6
```

```c
#include <genesis.h>
#include "resources.h"

#define NB 8

typedef struct
{
    Sprite* spr;
    s16 x, y;
    s16 dx, dy;
} Beetle;

static Beetle beetles[NB];
static u16 count;
static u32 shown = 0xFFFFFFFF;
volatile u32 score;
volatile u16 tick;

static void spawn(u16 i)
{
    Beetle* b = &beetles[i];
    b->x = 16 + (i * 37) % 240;
    b->y = 32 + (i * 53) % 150;
    b->dx = (i & 1) ? 1 : -1;
    b->dy = (i & 2) ? 1 : -1;
    b->spr = SPR_addSprite(&spr_beetle, b->x, b->y, TILE_ATTR(PAL1, FALSE, FALSE, b->dx > 0));
}

static void move(Beetle* b)
{
    b->x += b->dx;
    b->y += b->dy;
    if (b->x <= 0 || b->x >= 320 - 32)
    {
        b->dx = -b->dx;
        score++;
    }
    if (b->y <= 16 || b->y >= 224 - 32)
    {
        b->dy = -b->dy;
        score++;
    }
    SPR_setPosition(b->spr, b->x, b->y);
    SPR_setHFlip(b->spr, b->dx > 0);
}

static void bump(void)
{
    for (u16 i = 0; i < count; i++)
    {
        for (u16 j = i + 1; j < count; j++)
        {
            const s16 ax = beetles[i].x - beetles[j].x;
            const s16 ay = beetles[i].y - beetles[j].y;
            if (abs(ax) < 24 && abs(ay) < 24)
            {
                beetles[i].dx = (ax > 0) ? 1 : -1;
                beetles[j].dx = -beetles[i].dx;
                score += 5;
            }
        }
    }
}

static void drawScore(void)
{
    char buf[12];
    if (score == shown) return;
    shown = score;
    intToStr(score, buf, 6);
    VDP_drawText("SCORE", 1, 1);
    VDP_drawText(buf, 7, 1);
}

int main(bool hard)
{
    (void) hard;
    SPR_init();
    PAL_setPalette(PAL1, spr_beetle.palette->data, DMA);

    while (TRUE)
    {
        tick++;
        if (count < NB && (tick % 37) == 1)
        {
            spawn(count);
            count++;
        }
        for (u16 i = 0; i < count; i++) move(&beetles[i]);
        bump();
        drawScore();

        SPR_update();
        SYS_doVBlankProcess();
    }
    return 0;
}
```