The late loops are caused by `SPR_update()`. It costs about 64k cycles in a normal loop and about 135k in a late one; every other line differs by only a few hundred cycles. One loop in four is late, which matches the beetle animation's frame timer. On each animation step, the sprite engine unpacks the new frame's tiles and uploads them for all 8 beetles (`SPR_FLAG_AUTO_TILE_UPLOAD`). If `spr_beetle` is packed in `resources.res`, which the project name suggests, that unpacking runs on the 68000 inside the game loop.

The fix is to unpack and upload every animation frame to VRAM once at startup with `SPR_loadAllFrames()`. Each sprite then only switches its tile index when its frame changes, through a frame-change callback. `SPR_update()` still advances the animations, flips and positions exactly as before, but never decompresses or re-uploads tiles. Gameplay, animation timing and appearance stay the same.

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

// VRAM tile index of every animation frame of spr_beetle, preloaded once
static u16** beetleTiles;

static void beetleFrameChanged(Sprite* sprite)
{
    SPR_setVRAMTileIndex(sprite, beetleTiles[sprite->animInd][sprite->frameInd]);
}

static void spawn(u16 i)
{
    Beetle* b = &beetles[i];
    b->x = 16 + (i * 37) % 240;
    b->y = 32 + (i * 53) % 150;
    b->dx = (i & 1) ? 1 : -1;
    b->dy = (i & 2) ? 1 : -1;
    b->spr = SPR_addSpriteEx(&spr_beetle, b->x, b->y,
                             TILE_ATTR_FULL(PAL1, FALSE, FALSE, b->dx > 0, beetleTiles[0][0]),
                             SPR_FLAG_AUTO_VISIBILITY | SPR_FLAG_AUTO_SPRITE_ALLOC);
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
    u16 numTile;

    (void) hard;
    SPR_init();
    PAL_setPalette(PAL1, spr_beetle.palette->data, DMA);

    // Unpack + upload all beetle frames once; all beetles share these tiles
    beetleTiles = SPR_loadAllFrames(&spr_beetle, TILE_USER_INDEX, &numTile);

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

Notes:
- No change outside main.c is required. The game draws no background tiles, so placing the beetle frames at `TILE_USER_INDEX` doesn't collide with anything. If you add background tilesets later, load them after `TILE_USER_INDEX + numTile`.
- **Alternative fix in `resources.res`:** if you'd rather keep the original automatic tile upload, change the `spr_beetle` `SPRITE` entry's compression field to `NONE`. That removes the decompression, but it still re-uploads tiles by DMA on every animation step for every beetle. The preload in the code above is cheaper.