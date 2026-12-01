The likely cause is in the sprite resource. This project is about compressed sprites, so `spr_beetle` is probably declared with compression in `resources.res`. `SPR_addSprite()` uses `SPR_FLAG_AUTO_TILE_UPLOAD`, which makes the sprite engine decompress each beetle's tiles on the 68000 every time its animation frame changes. With up to 8 beetles, that decompression pushes some loops past one frame. The rest of the loop is cheap: 28 collision pairs, a text redraw only when the score changes, and 8 position updates.

The fix below decompresses and uploads every animation frame to VRAM once at startup with `SPR_loadAllFrames()`. A frame-change callback then only changes each sprite's VRAM tile index. After that, no decompression or tile DMA happens in the game loop. All beetles share the same tiles, so VRAM use goes down too. Behaviour, animation, palette, flipping and score are unchanged.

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

// VRAM tile index of every [animation][frame] of spr_beetle, filled once at startup
static u16** beetleTiles;

// Called by the sprite engine whenever a beetle's animation frame changes:
// just point the sprite at the already-uploaded tiles (no decompression, no DMA)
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
    // No AUTO_VRAM_ALLOC / AUTO_TILE_UPLOAD: tiles are preloaded and shared by all beetles
    b->spr = SPR_addSpriteEx(&spr_beetle, b->x, b->y,
                             TILE_ATTR_FULL(PAL1, FALSE, FALSE, b->dx > 0, beetleTiles[0][0]),
                             SPR_FLAG_AUTO_VISIBILITY);
    SPR_setFrameChangeCallback(b->spr, beetleFrameChanged);
    SPR_setVRAMTileIndex(b->spr, beetleTiles[b->spr->animInd][b->spr->frameInd]);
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
    u16 numTiles;

    SPR_init();
    PAL_setPalette(PAL1, spr_beetle.palette->data, DMA);

    // Decompress + upload all beetle animation frames once, before the game loop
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

**Outside main.c:** nothing is required. The tiles are placed at `TILE_USER_INDEX`, which is safe because this game loads no other user tiles. If you later load a background there, move the beetle tiles past it.

There is an alternative that needs no code change. In `resources.res`, set the compression field of the `spr_beetle` line to `NONE`, for example `SPRITE spr_beetle "beetle.png" 4 4 NONE 5`, keeping your own size and timer values. That removes the decompression cost, but each frame change still DMAs tiles for every beetle. Preloading as above is the cheaper option at runtime.

I haven't seen your `resources.res` or timed this on hardware. If the stutter remains, check the compression field on the `spr_beetle` line to confirm the diagnosis.