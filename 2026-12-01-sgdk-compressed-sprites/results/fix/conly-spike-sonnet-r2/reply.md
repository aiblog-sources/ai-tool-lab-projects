The spikes come from `SPR_update()`, and the pattern points to animated sprites with compressed tiles. On the late loops, `SPR_update()` jumps from about 64k to about 135k cycles. That happens every fourth loop, which is the animation frame step. On those loops all 8 beetles change animation frame together. Because the sprite was added with automatic tile upload, the engine unpacks and DMAs each beetle's new frame tiles that same loop. That pushes the loop to 120% of a frame.

The fix is to unpack every animation frame of `spr_beetle` into VRAM once at startup, using `SPR_loadAllFrames`. After that, a frame change only points the sprite at a different tile index, so there is no per-frame unpacking or tile upload. The animation, positions, flips, score and timing all stay the same.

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
static u16** beetleTiles;

static void frameChanged(Sprite* sprite)
{
    // just point the sprite at the already-uploaded tiles of its new frame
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
    SPR_setFrameChangeCallback(b->spr, frameChanged);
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
    SPR_init();
    PAL_setPalette(PAL1, spr_beetle.palette->data, DMA);

    // unpack and upload all beetle animation frames once, at startup
    u16 numTile;
    beetleTiles = SPR_loadAllFrames(&spr_beetle, TILE_USER_INDEX, &numTile);
    SYS_doVBlankProcess();  // flush the queued tile DMA before the game starts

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

No change is needed outside main.c. The preloaded tiles start at `TILE_USER_INDEX`, and nothing else in this game uses that range because it loads no background tiles. The `SYS_doVBlankProcess()` call right after preloading costs one frame at boot, before gameplay starts.

An alternative fix outside main.c is to set the beetle sprite's compression to `NONE` in `resources.res`. That only removes the unpacking cost. The per-frame tile uploads would remain, so the preload approach above is the more complete fix.