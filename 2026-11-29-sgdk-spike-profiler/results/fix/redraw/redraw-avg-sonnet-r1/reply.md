The occasional spike comes from `redraw_border()`, which runs once every 120 ticks. It loops over all 40×27 cells and calls `VDP_setTileMapXY` for about 256 of them. Each call costs roughly 360 cycles, so that one frame takes about 233k cycles. The budget is 128k.

The fix keeps exactly the same tiles and writes them in the same frame, so the picture is identical. Instead of calling the library function for each cell, it writes straight to the VDP:

- **Top and bottom border rows** are written as one continuous run of 40 tiles. The address is set once and the VDP's auto-increment does the rest.
- **Left and right border cells** need one address setup each.
- **Dots** are visited directly (every 8th cell, starting at the first matching x in each row). The old code tested all 1080 cells to find them.

This should cut the redraw from about 160k cycles to under 15k. The worst frame should end up around 90k, well inside the budget. Nothing else changes.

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

#define TILE_OF(c) TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + (c) - 32)

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

static void put(u16 x, u16 y, char c)
{
    VDP_setTileMapXY(BG_A, TILE_OF(c), x, y);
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
        s32 dx, dy, d2;
        put(o->x >> 3, o->y >> 3, ' ');
        o->x += o->vx;
        o->y += o->vy;
        if (o->x < 8 || o->x > W * 8 - 16) o->vx = -o->vx;
        if (o->y < 16 || o->y > H * 8 - 16) o->vy = -o->vy;
        dx = o->x - px;
        dy = o->y - py;
        d2 = dx * dx + dy * dy;
        if (d2 < 256) { hits++; score += 10; }
        score += d2 / 4096;
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

/* Point the VDP write address at plane A cell (x, y). */
static inline void vdp_seek(u16 base, u16 pw, u16 x, u16 y)
{
    const u16 addr = base + ((y * pw + x) << 1);
    *(vu32*) GFX_CTRL_PORT = GFX_WRITE_VRAM_ADDR((u32) addr);
}

/* Same tiles as the original cell-by-cell loop, written directly to the VDP. */
static void redraw_border(u16 phase)
{
    vu16 *data = (vu16*) GFX_DATA_PORT;
    const u16 base = VDP_BG_A;
    const u16 pw = planeWidth;
    const u16 tHash = TILE_OF('#');
    const u16 tPlus = TILE_OF('+');
    const u16 tDot = TILE_OF('.');
    u16 x, y;

    SYS_disableInts();

    /* top row (y = 1) and bottom row (y = H-1): contiguous runs */
    vdp_seek(base, pw, 0, 1);
    for (x = 0; x < W; x++)
        *data = ((x + 1 + phase) & 1) ? tHash : tPlus;

    vdp_seek(base, pw, 0, H - 1);
    for (x = 0; x < W; x++)
        *data = ((x + (H - 1) + phase) & 1) ? tHash : tPlus;

    /* inner rows: side borders + dots where (x + y) % 8 == 0 */
    for (y = 2; y < H - 1; y++)
    {
        vdp_seek(base, pw, 0, y);
        *data = ((y + phase) & 1) ? tHash : tPlus;

        vdp_seek(base, pw, W - 1, y);
        *data = ((W - 1 + y + phase) & 1) ? tHash : tPlus;

        x = (8 - (y & 7)) & 7;
        if (x == 0) x = 8;
        for (; x < W - 1; x += 8)
        {
            vdp_seek(base, pw, x, y);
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

Two assumptions about SGDK 2.09 that you may need to check:

- **Globals:** the code uses `VDP_BG_A` (plane A's VRAM address) and `planeWidth`, which SGDK 2.09 exposes. It also relies on the default VDP auto-increment of 2.
- **Interrupts:** the direct writes are wrapped in `SYS_disableInts()`/`SYS_enableInts()`. This keeps an interrupt from changing the VDP address halfway through.