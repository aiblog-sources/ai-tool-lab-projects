The stutter comes from `redraw_border()`, which runs once every 120 loops. It touches all 1,080 cells inside the frame with `if` tests and makes about 270 `VDP_setTileMapXY` calls. That adds about 160k cycles on top of a 74k loop, so that loop takes 182% of a frame.

I made three changes. The screen output stays exactly the same: the same tiles in the same cells, in the same order within the frame.

1. **The border no longer tests every cell.** Rows 1 and 27 are written as full rows. The rows in between get their two edge cells, then only the `.` cells. These sit every 8 columns, starting at the first column where `(x+y)&7 == 0`. As before, the edge cells take priority over the dots.
2. **The border writes go straight to the VDP ports.** Each cell is one write that sets the address and one write of the tile value. I turn interrupts off around this so nothing can get between those two writes. The tile values and the plane A address are the same ones `VDP_setTileMapXY` uses.
3. **The distance test is cheaper on every loop.** `dx` and `dy` are always small (less than 320), so `dx*dx + dy*dy` now uses the 68000's 16×16 multiply (`muls`) instead of calling `__mulsi3` 80 times. `d2` is never negative, so `d2 / 4096` becomes `d2 >> 12` with the same result. This makes the normal loop about 20k cycles shorter.

I haven't built or run this. You should rerun sgdkspikes to confirm the late loops are gone. My estimate is that the border loop now costs roughly 55–65k cycles, well under the 128k budget.

```c
#include <genesis.h>

#define NOBJ 40
#define W 40
#define H 28

#define CTRL_PORT_L ((vu32*)0xC00004)
#define DATA_PORT_W ((vu16*)0xC00000)
#define VRAM_WRITE_CMD(adr) ((((u32)0x4000 + ((adr) & 0x3FFF)) << 16) | (((adr) >> 14) & 3))

typedef struct { s16 x, y, vx, vy; u16 ch; } Obj;

static Obj obj[NOBJ];
static s16 px = 160, py = 112;
static u32 seed = 1;
static u32 score, hi = 50000;
static u16 tick, hits;

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

static void put(u16 x, u16 y, char c)
{
    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + c - 32), x, y);
}

static void init_objs(void)
{
    u16 i;
    for (i = 0; i < NOBJ; i++)
    {
        obj[i].x = (rnd() % (W * 8 - 16)) + 8;
        obj[i].y = (rnd() % (H * 8 - 32)) + 16;
        obj[i].vx = (rnd() & 7) - 4;
        obj[i].vy = (rnd() & 7) - 4;
        if (obj[i].vx == 0) obj[i].vx = 1;
        obj[i].ch = 'a' + (i % 26);
    }
}

static void move_player(void)
{
    u16 t = tick & 255;
    px = 40 + (t < 128 ? t : 255 - t) * 2;
    py = 40 + ((tick >> 1) & 127);
}

static void update_objs(void)
{
    u16 i;
    for (i = 0; i < NOBJ; i++)
    {
        Obj *o = &obj[i];
        s16 dx, dy;
        s32 d2;
        put(o->x >> 3, o->y >> 3, ' ');
        o->x += o->vx;
        o->y += o->vy;
        if (o->x < 8 || o->x > W * 8 - 16) o->vx = -o->vx;
        if (o->y < 16 || o->y > H * 8 - 16) o->vy = -o->vy;
        dx = o->x - px;
        dy = o->y - py;
        /* |dx|,|dy| < 32768: 16x16 -> 32 multiply (muls), same result */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;   /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static inline void fast_put(u16 base, u16 pitch, u16 x, u16 y, u16 tile)
{
    u16 adr = base + y * pitch + (x << 1);
    *CTRL_PORT_L = VRAM_WRITE_CMD(adr);
    *DATA_PORT_W = tile;
}

static void redraw_border(u16 phase)
{
    const u16 base = VDP_getBGAAddress();
    const u16 pitch = VDP_getPlaneWidth() << 1;
    const u16 tHash = TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + '#' - 32);
    const u16 tPlus = TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + '+' - 32);
    const u16 tDot  = TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + '.' - 32);
    u16 x, y;

    SYS_disableInts();

    /* top border row (y = 1), full width */
    for (x = 0; x < W; x++)
        fast_put(base, pitch, x, 1, ((x + 1 + phase) & 1) ? tHash : tPlus);

    /* middle rows: edges + dots */
    for (y = 2; y < H - 1; y++)
    {
        fast_put(base, pitch, 0, y, ((0 + y + phase) & 1) ? tHash : tPlus);
        for (x = (8 - (y & 7)) & 7; x < W; x += 8)
            if (x != 0 && x != W - 1)
                fast_put(base, pitch, x, y, tDot);
        fast_put(base, pitch, W - 1, y, ((W - 1 + y + phase) & 1) ? tHash : tPlus);
    }

    /* bottom border row (y = H - 1), full width */
    for (x = 0; x < W; x++)
        fast_put(base, pitch, x, H - 1, ((x + (H - 1) + phase) & 1) ? tHash : tPlus);

    SYS_enableInts();
}

int main(bool hard)
{
    init_objs();
    VDP_drawText("SCORE", 1, 0);
    while (TRUE)
    {
        put(px >> 3, py >> 3, ' ');
        move_player();
        update_objs();
        put(px >> 3, py >> 3, '@');
        if (tick % 120 == 20) redraw_border(tick >> 7);
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
```