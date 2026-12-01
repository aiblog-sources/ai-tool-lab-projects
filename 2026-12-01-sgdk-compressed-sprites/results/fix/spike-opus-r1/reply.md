The stutter comes from `SPR_update()`, not from the game logic. It costs about 83k cycles in an average loop and about 135k in the late ones, which is more than a whole frame (128k).

**Why:** `spr_beetle` uses `BEST` compression and changes animation frame every 6 frames. With the default sprite flags, SGDK uploads each new animation frame's tiles to VRAM automatically. Because the tiles are compressed, it first has to unpack them on the 68000 inside `SPR_update()`. Up to 8 beetles change frame on different ticks, so many loops unpack at least one frame. The loops where several beetles change frame together go over budget. That explains roughly one late loop in four. Your own code (movement, `bump()`, score) costs only a few thousand cycles.

**Fix:** store the sprite tiles uncompressed (`NONE`). `SPR_update()` then only queues a DMA straight from ROM to VRAM, with no unpacking. A 32×32 frame is 16 tiles, or 512 bytes. Even if all 8 beetles change frame at once, that is about 4 KB, which fits in the vblank DMA window. The pixels, animation timing and game logic stay exactly the same; the only cost is a slightly larger ROM.

```res
SPRITE spr_beetle "beetle.png" 4 4 NONE 6
```

`main.c` stays as it is:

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

**If you need more headroom:** you can avoid per-frame uploads entirely. Load all 6 frames into VRAM once with `SPR_loadAllFrames()`, add the sprites without `SPR_FLAG_AUTO_VRAM_ALLOC`/`SPR_FLAG_AUTO_TILE_UPLOAD`, and switch each sprite's VRAM tile index in a `SPR_setFrameChangeCallback` callback. The `NONE` change alone should be enough to fix the dropped frames. Re-run sgdkspikes after rebuilding to confirm.