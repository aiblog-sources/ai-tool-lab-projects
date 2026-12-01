The stutter most likely comes from the sprite resource, not the game logic.

`spr_beetle` is declared with `BEST` compression and a 6-frame animation delay. By default SGDK's sprite engine streams the current animation frame's tiles to VRAM whenever the frame changes. With a compressed sprite, every one of those uploads first unpacks the frame on the 68000. `BEST` is the slowest compression mode to unpack.

The beetles spawn 37 frames apart, so their animation timers are out of step. Every few frames, several beetles change animation frame together. On those frames, SGDK unpacks several 4×4-tile frames in `SPR_update()`, and the loop overruns the frame.

The rest of the loop costs little by comparison:
- `bump()` checks only 28 pairs.
- `drawScore()` only redraws when the score changes.
- `move()` only sets positions and flags.

The fix is to store the sprite tiles uncompressed (`NONE`). Each frame change then becomes a plain DMA copy of 16 tiles (512 bytes), queued and run during vblank with no CPU unpacking. The graphics, animation speed and behaviour stay the same; the only cost is a slightly larger ROM.

```res
SPRITE spr_beetle "beetle.png" 4 4 NONE 6
```

`main.c` needs no logic changes. Here is the full file, unchanged:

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

static void spawn(u16 i)
{
    Beetle* b = &beetles[i];
    b->x = 16 + (i * 37) % 240;
    b->y = 32 + (i * 53) % 150;
    b->dx = (i & 1) ? 1 : -1;
    b->dy = (i & 2) ? 1 : -1;
    b->spr = SPR_addSprite(&spr_beetle, b->x, b->y, TILE_ATTR(PAL1, FALSE, FALSE, b->dx > 0));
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

I haven't built this or run it on hardware. Rebuild so rescomp regenerates `resources.h`, then check the result on the console.

If ROM space ever matters, there is an alternative that keeps compression. Unpack all the animation frames once at startup with `SPR_loadAllFrames()`. Then add the sprites without `SPR_FLAG_AUTO_TILE_UPLOAD` and point each one at the preloaded tiles. That moves the unpacking out of the game loop entirely.