The report points at `SPR_update()` (line 93). It costs about 64k cycles in on-time loops and about 135k in late ones, while the game logic costs almost nothing. That pattern matches `spr_beetle` being stored compressed in `resources.res`. Each `SPR_addSprite` sprite uses automatic VRAM allocation and automatic tile upload, so whenever a beetle's animation frame changes, `SPR_update()` unpacks that frame's tiles on the 68000 and queues them for upload. When several beetles change frame in the same loop, the loop runs past one video frame.

The fix keeps the same sprite, animation, timing and positions, but moves the tile work out of the loop:

- **Load once:** `SPR_loadAllFrames()` unpacks and uploads every animation frame to VRAM a single time at startup.
- **Stop per-frame uploads:** the sprites are created without `SPR_FLAG_AUTO_VRAM_ALLOC` and `SPR_FLAG_AUTO_TILE_UPLOAD`, so the engine never unpacks or uploads tiles during the game.
- **Swap by index:** a frame-change callback points each sprite at the tiles already in VRAM for its new frame. This is the same pattern the SGDK `sprite` sample uses.

Nothing outside `main.c` needs to change. As a separate option, setting the beetle sprite's compression to `NONE` in `resources.res` also removes the unpacking cost. You don't need that change with this version.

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

static void frameChanged(Sprite* sprite)
{
    // point the sprite at its already-uploaded tiles (no unpack / no upload)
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
    SPR_setVRAMTileIndex(b->spr, beetleTiles[0][0]);
    SPR_setFrameChangeCallback(b->spr, frameChanged);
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

    // unpack + upload all beetle animation frames once, at startup
    beetleTiles = SPR_loadAllFrames(&spr_beetle, TILE_USER_INDEX, &numTiles);
    SYS_doVBlankProcess();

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

The extra `SYS_doVBlankProcess()` call before the loop sends the queued tile uploads to VRAM before the first beetle appears. That startup step takes one frame and happens once.