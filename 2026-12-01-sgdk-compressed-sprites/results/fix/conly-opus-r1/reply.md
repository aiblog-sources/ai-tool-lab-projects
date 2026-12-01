The likely cause is **compressed sprite tiles being unpacked at runtime**. The rest of the loop is cheap: 8 moves, 28 collision pairs, and text that only redraws when the score changes.

`SPR_addSprite()` turns on `SPR_FLAG_AUTO_TILE_UPLOAD`. With that flag, every time a beetle's animation frame changes, `SPR_update()` sends that frame's tiles to VRAM. If `spr_beetle` is compressed in `resources.res`, which is common, those tiles are unpacked on the 68000 first, once per beetle. The beetles spawn on frames 37 apart, so their animation timers run in step. Every few frames all 8 change frame together, and unpacking 8 frames' worth of tiles takes more than a frame. That gives the regular "one loop in N runs late" stutter.

**Fix, all in `main.c`:**
1. Unpack and load every frame of `spr_beetle` into VRAM once, at startup, with `SPR_loadAllFrames()`.
2. Create the sprites without automatic VRAM allocation or tile upload.
3. When a sprite's frame changes, a callback points it at the tiles that are already loaded.

After this, `SPR_update()` never unpacks or uploads tiles during the game. As a bonus, the 8 beetles share one copy of the tiles in VRAM.

Animation, h-flip, palette, positions and score logic are all unchanged.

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

/* VRAM tile index of every animation frame of spr_beetle, filled once at startup */
static u16** beetleFrameTiles;

/* Called by the sprite engine whenever a beetle changes animation frame:
   point it at the tiles that are already in VRAM instead of unpacking/uploading them. */
static void beetleFrameChange(Sprite* sprite)
{
    SPR_setVRAMTileIndex(sprite, beetleFrameTiles[sprite->animInd][sprite->frameInd]);
}

static void spawn(u16 i)
{
    Beetle* b = &beetles[i];
    Sprite* s;

    b->x = 16 + (i * 37) % 240;
    b->y = 32 + (i * 53) % 150;
    b->dx = (i & 1) ? 1 : -1;
    b->dy = (i & 2) ? 1 : -1;

    /* no SPR_FLAG_AUTO_VRAM_ALLOC / SPR_FLAG_AUTO_TILE_UPLOAD: tiles are preloaded */
    s = SPR_addSpriteEx(&spr_beetle, b->x, b->y,
                        TILE_ATTR_FULL(PAL1, FALSE, FALSE, b->dx > 0, beetleFrameTiles[0][0]),
                        SPR_FLAG_AUTO_VISIBILITY | SPR_FLAG_AUTO_SPRITE_ALLOC);
    SPR_setFrameChangeCallback(s, &beetleFrameChange);
    b->spr = s;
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

    /* unpack + load all beetle frames into VRAM once (outside the game loop) */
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

**Nothing outside `main.c` has to change.** The tiles now go to VRAM from `TILE_USER_INDEX` upward. Nothing else in this game uses that area: there are no background images, and the font and the sprite engine's own VRAM pool are elsewhere.

**Optional alternative:** you can keep the original `main.c` and instead change the compression field of the `spr_beetle` line in `resources.res` to `NONE`, for example `SPRITE spr_beetle "beetle.png" 4 4 NONE 5`, keeping your own size and timer values. That removes the unpacking, but each frame change still uploads tiles once per beetle. The preloading version above is the more robust fix.