The stutter comes from the sprite resource. `spr_beetle` is packed with `BEST` compression, and `SPR_addSprite()` turns on automatic tile upload. Each beetle has its own animation (timer 6), so whenever one changes frame, SPR_update() decompresses 16 tiles on the 68000 and sends them to VRAM. With up to eight beetles changing frames at staggered times, those decompressions often push the loop past one frame.

The fix is to decompress and upload every animation frame once at startup with `SPR_loadAllFrames()`. All beetles then share those tiles. The sprites are created without automatic VRAM allocation or tile upload, and a frame-change callback points each sprite at the tiles that are already in VRAM. After that, a frame change only updates a tile index, with no decompression or DMA during the game. The animation, movement, flipping, score and palette all behave exactly as before, so `resources.res` stays the same.

The rest of the loop (8 sprites, 28 collision pairs, and redrawing the score only when it changes) is cheap and needs no changes.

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

// VRAM tile index of every animation frame of spr_beetle (preloaded once)
static u16** beetleFrameTiles;

static void beetleFrameChanged(Sprite* sprite)
{
    // just point the sprite to the already uploaded tiles: no unpack, no DMA
    SPR_setVRAMTileIndex(sprite, beetleFrameTiles[sprite->animInd][sprite->frameInd]);
}

static void spawn(u16 i)
{
    Beetle* b = &beetles[i];
    b->x = 16 + (i * 37) % 240;
    b->y = 32 + (i * 53) % 150;
    b->dx = (i & 1) ? 1 : -1;
    b->dy = (i & 2) ? 1 : -1;
    b->spr = SPR_addSpriteEx(&spr_beetle, b->x, b->y,
                             TILE_ATTR(PAL1, FALSE, FALSE, b->dx > 0),
                             SPR_FLAG_AUTO_VISIBILITY | SPR_FLAG_AUTO_SPRITE_ALLOC);
    SPR_setFrameChangeCallback(b->spr, beetleFrameChanged);
    // set tile index for the initial frame
    beetleFrameChanged(b->spr);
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

    // unpack + upload all beetle animation frames once, shared by all beetles
    u16 numTiles;
    beetleFrameTiles = SPR_loadAllFrames(&spr_beetle, TILE_USER_INDEX, &numTiles);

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