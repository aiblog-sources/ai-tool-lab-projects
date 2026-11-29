The stutter comes from `redraw_border()`, which runs once every 120 ticks. Each time, it walks all 1,120 cells with `u16` tests (about 70k cycles). It then calls `VDP_setTileMapXY` for about 260 of them (about 110k cycles, roughly 420 cycles per call).

I rewrote it to visit only the cells it actually changes:

* **Border rows (y=1 and y=H−1):** one VRAM address write, then 40 data-port writes each, using auto-increment.
* **Border columns (x=0 and x=W−1, y=2..H−2):** one address write plus one data write per cell.
* **Interior dots:** the loop jumps straight from one `(x+y)&7==0` cell to the next, 8 columns apart.

The same cells get the same tiles, so the screen looks identical. Interrupts are masked during these raw port writes so a V-int can't land between an address write and its data write. Auto-increment is set to 2 explicitly.

I also removed the `__mulsi3` cost on line 61. `dx` and `dy` always fit in 16 bits, so `(s16)*(s16)` compiles to a single `muls` and gives the same result. `d2` is never negative, so `d2 / 4096` is the same as `d2 >> 12`.

I estimate the spike loop drops from about 233k cycles to about 60k. That is my own estimate, not a new sgdkspikes measurement. Re-run it on this build to confirm.

```c
#include <genesis.h>

#define NOBJ 40
#define W 40
#define H 28

typedef struct { s16 x, y, vx, vy; u16 ch; } Obj;

static Obj obj[NOBJ];
static s16 px = 160, py = 112;
static u32 seed = 1;
static u32 score, hi = 50000;
static u16 tick, hits;

#define FONT_TILE(c) TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + (c) - 32)

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

static void put(u16 x, u16 y, char c)
{
    VDP_setTileMapXY(BG_A, FONT_TILE(c), x, y);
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
        /* 16x16->32 multiply (muls) instead of __mulsi3 */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;   /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void redraw_border(u16 phase)
{
    vu32 *ctrl = (vu32 *) VDP_CTRL_PORT;
    vu16 *data = (vu16 *) VDP_DATA_PORT;
    const u16 base = VDP_getBGAAddress();
    const u16 rowBytes = VDP_getPlaneWidth() * 2;
    const u16 tHash = FONT_TILE('#');
    const u16 tPlus = FONT_TILE('+');
    const u16 tDot  = FONT_TILE('.');
    u16 x, y;

    SYS_disableInts();
    VDP_setAutoInc(2);

    /* top border row (y = 1) and bottom border row (y = H - 1): contiguous */
    {
        u16 ty = 1;
        u16 rep;
        for (rep = 0; rep < 2; rep++)
        {
            u16 even = ((ty + phase) & 1) ? tHash : tPlus;   /* x even */
            u16 odd  = ((ty + phase) & 1) ? tPlus : tHash;   /* x odd  */
            *ctrl = GFX_WRITE_VRAM_ADDR((u32)(base + ty * rowBytes));
            for (x = 0; x < W; x += 2)
            {
                *data = even;
                *data = odd;
            }
            ty = H - 1;
        }
    }

    /* side columns and interior dots */
    for (y = 2; y < H - 1; y++)
    {
        u16 rowAddr = base + y * rowBytes;
        u16 x0;

        /* x = 0 */
        *ctrl = GFX_WRITE_VRAM_ADDR((u32)rowAddr);
        *data = ((y + phase) & 1) ? tHash : tPlus;
        /* x = W - 1 */
        *ctrl = GFX_WRITE_VRAM_ADDR((u32)(rowAddr + (W - 1) * 2));
        *data = ((W - 1 + y + phase) & 1) ? tHash : tPlus;

        /* dots at interior x with ((x + y) & 7) == 0 */
        x0 = (8 - (y & 7)) & 7;
        if (x0 == 0) x0 = 8;
        for (x = x0; x < W - 1; x += 8)
        {
            *ctrl = GFX_WRITE_VRAM_ADDR((u32)(rowAddr + x * 2));
            *data = tDot;
        }
    }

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