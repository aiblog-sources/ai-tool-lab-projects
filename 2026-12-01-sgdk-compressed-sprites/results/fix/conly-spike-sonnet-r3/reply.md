The late loops are almost all in `SPR_update()`. It costs about 64k cycles in a normal loop and about 135k in a late one, and that happens exactly one loop in four.

**Cause.** With `SPR_addSprite()`, each beetle uses the default flags. One of them is `SPR_FLAG_AUTO_TILE_UPLOAD`, so every time the animation advances, `SPR_update()` reloads that frame's tiles into VRAM. The project's sprite appears to be stored compressed, so each reload also decompresses the frame. All 8 beetles run the same animation on the same timer, so all 8 do this in the same loop. That adds about 71k cycles every 4th loop and pushes it past 128k.

**Fix (main.c only).**
1. At start-up, decompress every animation frame once with `SPR_loadAllFrames()` and place them in VRAM at `TILE_USER_INDEX`.
2. Create each beetle without automatic VRAM allocation or tile upload.
3. Add a frame-change callback that points the sprite at the frame already in VRAM.

The animation, flipping, positions and palette stay the same. Only the per-frame decompression and tile upload are gone.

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

// VRAM tile index of every animation frame of spr_beetle, preloaded once.
static u16** beetleFrames;

static void beetleFrameChanged(Sprite* sprite)
{
    SPR_setVRAMTileIndex(sprite, beetleFrames[sprite->animInd][sprite->frameInd]);
}

static void spawn(u16 i)
{
    Beetle* b = &beetles[i];
    b->x = 16 + (i * 37) % 240;
    b->y = 32 + (i * 53) % 150;
    b->dx = (i & 1) ? 1 : -1;
    b->dy = (i & 2) ? 1 : -1;
    // No auto VRAM alloc / auto tile upload: frames are already in VRAM.
    b->spr = SPR_addSpriteEx(&spr_beetle, b->x, b->y,
                             TILE_ATTR_FULL(PAL1, FALSE, FALSE, b->dx > 0, beetleFrames[0][0]),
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
    (void) hard;
    SPR_init();
    PAL_setPalette(PAL1, spr_beetle.palette->data, DMA);

    // Decompress and upload every beetle frame once, at start-up.
    u16 numTiles;
    beetleFrames = SPR_loadAllFrames(&spr_beetle, TILE_USER_INDEX, &numTiles);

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
- No change outside main.c is needed.
- `TILE_USER_INDEX` is free because the game loads no other tiles. The font area is separate, and with auto allocation turned off the sprite engine doesn't place tiles there.
- If you'd rather not touch the code, a fallback is to remove compression from the `SPRITE spr_beetle` line in `resources.res` (set the compression field to `NONE`). That costs more ROM space, and all 8 sprites still upload tiles in the same loop. It is much cheaper than decompressing, but it still makes a smaller spike, so the preload approach above is better.
- I haven't built or measured this. Please re-run sgdkspikes to confirm the late loops are gone.