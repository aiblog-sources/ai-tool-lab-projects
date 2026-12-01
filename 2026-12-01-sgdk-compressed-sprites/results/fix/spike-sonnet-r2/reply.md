The spikes come from `SPR_update()`. In the late loops it costs 135k cycles, against 64k in the on-time ones. Everything else in the loop is small and barely changes.

**Cause:** the beetle sprite is declared with `BEST` compression and animates every 6 frames (`4 4 BEST 6`). Each beetle uses automatic VRAM tile upload. So whenever a beetle moves to its next animation frame, `SPR_update()` has to unpack that frame's 16 tiles on the 68000 before it can send them to VRAM by DMA.

The beetles spawn 37 ticks apart, so their animation timers are out of step. In most loops one beetle unpacks a frame, which explains the high 64k baseline. In about one loop in four, two or more beetles change frame together. Each unpack costs tens of thousands of cycles, so those loops go past the 128k budget.

**Fix:** store the sprite frames uncompressed (`NONE`). `SPR_update()` then only queues a DMA from ROM to VRAM, with no work on the CPU. The tiles are identical, so the game looks and behaves exactly the same. The only cost is a slightly larger ROM: 16 tiles per frame, 512 bytes per frame. `main.c` does not need any changes.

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

The worst case is now eight frame changes landing in the same loop, which queues 8 × 512 bytes = 4 KB of DMA. That fits within the NTSC vblank DMA budget of about 7 KB, so the transfers finish during vblank. The CPU-side `SPR_update()` cost should fall to a few thousand cycles per loop, leaving each loop well under one frame.