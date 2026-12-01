The likely cause is sprite tile decompression during the game loop. I'm assuming `spr_beetle` is compressed in `resources.res` (the project folder name points to this) and has an animated frame sequence; I haven't seen `resources.res` to confirm.

With plain `SPR_addSprite`, each sprite gets `SPR_FLAG_AUTO_TILE_UPLOAD`. On every animation frame change, `SPR_update()` unpacks that frame's tiles on the 68000 and queues them for DMA. All the beetles share one frame timer. If the animation advances every 4 frames, one loop in four unpacks up to 8 sprite frames and runs past vblank. The other work in the loop (moving, collision checks, drawing the score) is small.

The fix unpacks every animation frame into VRAM once at startup with `SPR_loadAllFrames`. Each frame change then only points the sprite at tiles already in VRAM, with no decompression and no tile DMA during the game. Movement, animation, flipping, palette, score and look all stay the same.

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

// VRAM tile index of every [animation][frame] of spr_beetle, filled once at init
static u16** beetleTiles;

// Called by the sprite engine when a sprite changes animation frame:
// point it at the already-unpacked tiles instead of unpacking and uploading them again.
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
    SPR_setFrameChangeCallback(b->spr, &beetleFrameChanged);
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
    u16 numTiles;

    (void) hard;
    SPR_init();
    PAL_setPalette(PAL1, spr_beetle.palette->data, DMA);

    // Unpack all beetle frames into VRAM once (the costly part, done before the game starts).
    beetleTiles = SPR_loadAllFrames(&spr_beetle, TILE_USER_INDEX, &numTiles);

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

**Notes:**
- **No changes outside `main.c` are needed.** Keep `spr_beetle` compressed in `resources.res`. The unpacking now happens once, before the loop starts.
- **VRAM use:** the frames sit at `TILE_USER_INDEX`, which nothing else in this program uses. If you later load background tiles there, start them at `TILE_USER_INDEX + numTiles`.
- **Alternative fix:** you could instead change the `SPRITE spr_beetle ...` line in `resources.res` to use compression `NONE`. That removes the decompression but keeps a tile DMA on each frame change. The `main.c` change above is the cheaper of the two at runtime.