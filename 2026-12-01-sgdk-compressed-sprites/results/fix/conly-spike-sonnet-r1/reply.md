The late loops are not caused by game logic. `SPR_update()` costs about 64k cycles in an on-time loop and about 135k in a late one. Everything else in the loop changes by less than 1k. The spikes come every fourth loop, which matches the beetle animation stepping to a new frame on a fixed timer.

When the frame changes, each beetle that uses the default flags (`SPR_FLAG_AUTO_TILE_UPLOAD`) makes `SPR_update()` unpack that frame's tiles from ROM and queue them for VRAM. This project's sprite tiles are compressed, so that unpacking is expensive, and it happens for up to 8 beetles in the same loop. That pushes the loop past 128,005 cycles.

**Fix:** unpack every animation frame into VRAM once at startup with `SPR_loadAllFrames()`. Then create the beetles without automatic tile upload or VRAM allocation. A frame-change callback points each sprite at the tiles that are already loaded. `SPR_update()` then only rebuilds the sprite table and never decompresses anything. The animation, positions, flipping, score and text are unchanged.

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

// VRAM tile index of every animation frame of spr_beetle, filled once at startup
static u16** beetleFrameIdx;

// Called by the sprite engine when a beetle's animation frame changes:
// just point the sprite at the tiles that are already in VRAM (no unpacking, no DMA)
static void beetleFrameChanged(Sprite* sprite)
{
    SPR_setVRAMTileIndex(sprite, beetleFrameIdx[sprite->animInd][sprite->frameInd]);
}

static void spawn(u16 i)
{
    Beetle* b = &beetles[i];
    b->x = 16 + (i * 37) % 240;
    b->y = 32 + (i * 53) % 150;
    b->dx = (i & 1) ? 1 : -1;
    b->dy = (i & 2) ? 1 : -1;
    // no SPR_FLAG_AUTO_VRAM_ALLOC / SPR_FLAG_AUTO_TILE_UPLOAD: tiles are preloaded
    b->spr = SPR_addSpriteEx(&spr_beetle, b->x, b->y,
                             TILE_ATTR(PAL1, FALSE, FALSE, b->dx > 0),
                             SPR_FLAG_AUTO_VISIBILITY);
    SPR_setVRAMTileIndex(b->spr, beetleFrameIdx[0][0]);
    SPR_setFrameChangeCallback(b->spr, beetleFrameChanged);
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

    // Unpack all beetle animation frames into VRAM once (shared by all 8 beetles)
    u16 numTiles;
    beetleFrameIdx = SPR_loadAllFrames(&spr_beetle, TILE_USER_INDEX, &numTiles);
    (void) numTiles;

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

Nothing outside main.c needs to change. All 8 beetles share one copy of the tiles, starting at `TILE_USER_INDEX`. That area is free because the game draws no background tiles, and it stays clear of the font and of the sprite engine's own VRAM area.

**Alternative:** if you'd rather keep main.c as it was, the change can go in `resources.res` instead. Set the compression field of the `spr_beetle` SPRITE line to `NONE`, for example `SPRITE spr_beetle "beetle.png" 4 4 NONE 4`, keeping your own size and timer values. That removes the unpacking cost, but each beetle still uploads its own tiles on every frame change. The preload approach above is cheaper.