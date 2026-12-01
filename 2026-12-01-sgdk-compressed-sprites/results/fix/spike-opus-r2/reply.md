The spikes come from **`SPR_update()`**. In the late loops it costs about 135k cycles, and about 64k in the others. That pattern points to **tile decompression**.

`spr_beetle` is packed with `BEST` compression and has animation timing 6. Each sprite uses the default flags, which include `SPR_FLAG_AUTO_TILE_UPLOAD`. So whenever a beetle's animation frame changes, `SPR_update()` unpacks that frame's 16 tiles on the 68000. That runs before the tiles are queued for DMA.

With up to 8 beetles on staggered animation timers, several frame changes often fall on the same loop. That pushes the loop past 128,005 cycles.

**The fix:** store the sprite tiles uncompressed. `SPR_update()` then only queues a DMA straight from ROM, with no decompression step.

The graphics stay exactly the same, because compression only affects how the data is stored in ROM. The worst case, all 8 beetles changing frame on the same loop, is 8 × 16 tiles × 32 bytes = 4 KB of DMA. That fits within NTSC VBlank DMA bandwidth. The ROM grows by the size of the unpacked frames, about 3 KB for 6 frames of a 32×32 sprite. `main.c` needs no changes.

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

**If more headroom is needed:** you could preload all animation frames into VRAM once with `SPR_loadAllFrames()`. Each sprite would then turn off auto tile upload, and a frame-change callback would call `SPR_setVRAMTileIndex()`. That removes the per-frame tile DMA as well. The `NONE` change above should be enough on its own to stop the dropped frames.