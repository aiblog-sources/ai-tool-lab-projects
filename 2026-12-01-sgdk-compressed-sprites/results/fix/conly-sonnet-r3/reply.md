The stutter almost certainly comes from the sprite resource. The project name points to it (`compressed-sprites`), and nothing else in the loop is heavy enough to overrun a frame. Eight beetles and 28 collision pairs are trivial on a 68000.

**What causes it**

- `spr_beetle` is packed in `resources.res`, using FAST or BEST compression.
- With the default `SPR_addSprite` flags (auto VRAM alloc plus auto tile upload), the sprite engine unpacks a frame's tiles on the CPU every time that sprite's animation frame changes.
- It does this separately for every beetle, so all 8 unpack the same frames over and over.
- When the animation steps, every beetle changes frame in the same loop. That loop overruns the frame, and you see the periodic double frame.

**The fix, entirely in `main.c`**

1. Unpack every animation frame once at startup with `SPR_loadAllFrames`, so the tiles stay resident in VRAM.
2. Create the sprites without `SPR_FLAG_AUTO_VRAM_ALLOC` and `SPR_FLAG_AUTO_TILE_UPLOAD`.
3. Use a frame-change callback that only points each sprite at the tile index that is already loaded.

The animation, flipping, palette, positions and score logic all stay the same, so the game looks and plays identically.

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

/* VRAM tile index of every animation frame of spr_beetle,
   unpacked once at startup: frameTiles[anim][frame] */
static u16** frameTiles;

/* Called by the sprite engine when a beetle's animation frame changes:
   just point the sprite at the already-loaded tiles (no unpacking, no upload). */
static void beetleFrameChanged(Sprite* sprite)
{
    SPR_setVRAMTileIndex(sprite, frameTiles[sprite->animInd][sprite->frameInd]);
}

static void spawn(u16 i)
{
    Beetle* b = &beetles[i];
    b->x = 16 + (i * 37) % 240;
    b->y = 32 + (i * 53) % 150;
    b->dx = (i & 1) ? 1 : -1;
    b->dy = (i & 2) ? 1 : -1;
    b->spr = SPR_addSpriteEx(&spr_beetle, b->x, b->y,
                             TILE_ATTR_FULL(PAL1, FALSE, FALSE, b->dx > 0, frameTiles[0][0]),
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

    /* Unpack all beetle frames into VRAM once; shared by all beetles. */
    frameTiles = SPR_loadAllFrames(&spr_beetle, TILE_USER_INDEX, &numTiles);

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

**Nothing outside `main.c` has to change.** The unpacking now happens once at boot, so the compressed resource can stay as it is.

**Alternative fix outside `main.c`:** in `resources.res`, set the compression field of the `spr_beetle` line to `NONE`. For example, change `SPRITE spr_beetle "beetle.png" 4 4 BEST 5` to `SPRITE spr_beetle "beetle.png" 4 4 NONE 5`, keeping your own size and timer values. That also removes the per-frame unpacking, but it costs ROM space. The `main.c` fix above is enough by itself.