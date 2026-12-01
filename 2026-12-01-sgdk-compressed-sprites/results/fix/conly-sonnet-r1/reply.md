The likely cause is compressed sprite tiles. With `SPR_addSprite()`'s default flags (`SPR_FLAG_AUTO_VRAM_ALLOC | SPR_FLAG_AUTO_TILE_UPLOAD`), the sprite engine reloads a sprite's tiles every time its animation frame changes. If `spr_beetle` is packed in `resources.res` (APLIB or LZ4W), each reload means decompressing it on the 68000. With up to 8 beetles changing frame on the same tick, that work periodically pushes the loop past one frame, which matches the "one frame in four" pattern.

The fix is to unpack every animation frame of the beetle into VRAM once at startup with `SPR_loadAllFrames()`. Then the sprites are created without auto VRAM allocation or auto tile upload. A frame-change callback just points each sprite at its preloaded tiles, so no decompression or tile DMA happens during the game loop. The movement, collisions, score, palette, flipping and animation stay exactly the same.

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

// VRAM tile index of every [animation][frame] of spr_beetle, unpacked once at startup
static u16** beetleFrames;

static void frameChanged(Sprite* sprite)
{
    // point the sprite at the already-unpacked tiles of its new frame (no decompression, no DMA)
    SPR_setVRAMTileIndex(sprite, beetleFrames[sprite->animInd][sprite->frameInd]);
}

static void spawn(u16 i)
{
    Beetle* b = &beetles[i];
    b->x = 16 + (i * 37) % 240;
    b->y = 32 + (i * 53) % 150;
    b->dx = (i & 1) ? 1 : -1;
    b->dy = (i & 2) ? 1 : -1;
    b->spr = SPR_addSpriteEx(&spr_beetle, b->x, b->y,
                             TILE_ATTR_FULL(PAL1, FALSE, FALSE, b->dx > 0, beetleFrames[0][0]),
                             SPR_FLAG_AUTO_VISIBILITY | SPR_FLAG_AUTO_SPRITE_ALLOC);
    SPR_setFrameChangeCallback(b->spr, &frameChanged);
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
    u16 numTile;

    SPR_init();
    PAL_setPalette(PAL1, spr_beetle.palette->data, DMA);

    // unpack all beetle frames into VRAM once (user tile area, not used by anything else here)
    beetleFrames = SPR_loadAllFrames(&spr_beetle, TILE_USER_INDEX, &numTile);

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

No change outside `main.c` is needed. The sprite can stay compressed in `resources.res`, because it is now decompressed only once, before the loop starts.

If you would rather keep the original sprite code, the alternative is a one-line change in `resources.res`. Set the compression field of the `SPRITE spr_beetle ...` line to `NONE`. That makes the per-frame uploads cheap, but it uses more ROM and still sends tile DMA traffic on every frame change. The preload approach above is the better fix.