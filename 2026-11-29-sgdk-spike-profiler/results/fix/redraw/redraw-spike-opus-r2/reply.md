The stutter comes from `redraw_border()`. It runs once every 120 ticks. It loops over all 1,080 cells and calls `VDP_setTileMapXY` about 250 times. Each call works out the address again and writes a single word. That adds roughly 160k cycles to a loop that normally uses about 74k, which pushes it past one frame.

The fix writes exactly the same tiles to exactly the same cells, but much more cheaply:

- **Border rows** (y=1 and y=27): set the VRAM address once, then write 40 words in a row (auto-increment 2).
- **Border columns** (x=0 and x=39): set the address once, with the VDP auto-increment equal to one plane row. Each write then moves down one cell.
- **Dots**: inside a row, the cells where `(x+y)&7==0` are always 8 tiles apart. So each row takes one address setup and auto-increment 16.
- The 1,080-cell scan and the per-cell branching are gone. The tile values are worked out once.

The function only writes the cells the original wrote, so objects elsewhere on the plane are left alone. The final picture is the same.

I also made the per-frame distance math cheaper by using 16×16→32 multiplies (`muls.w`) instead of calls to `__mulsi3`. The values are the same, because the coordinates fit in 16 bits.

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
        /* 16x16 -> 32 multiplies (muls.w) instead of __mulsi3 */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += d2 / 4096;
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

/* Set VDP write address for plane A cell (x, y) */
static inline void vram_write_at(u16 x, u16 y)
{
    u16 addr = VDP_getPlaneAddress(BG_A, x, y);
    *(vu32*)VDP_CTRL_PORT = GFX_WRITE_VRAM_ADDR((u32)addr);
}

/* Writes exactly the same cells/tiles as the original per-cell loop,
   but with streamed VDP writes instead of ~250 VDP_setTileMapXY calls. */
static void redraw_border(u16 phase)
{
    vu16 *data = (vu16*)VDP_DATA_PORT;
    const u16 tHash = FONT_TILE('#');
    const u16 tPlus = FONT_TILE('+');
    const u16 tDot  = FONT_TILE('.');
    /* tile for border cell where (x + y + phase) is even / odd */
    u16 t[2];
    u16 x, y, rowInc;

    t[0] = tPlus;
    t[1] = tHash;
    rowInc = VDP_getPlaneWidth() * 2;

    SYS_disableInts();

    /* top border row y = 1 and bottom border row y = H-1 */
    VDP_setAutoInc(2);
    vram_write_at(0, 1);
    for (x = 0; x < W; x++) *data = t[(x + 1 + phase) & 1];
    vram_write_at(0, H - 1);
    for (x = 0; x < W; x++) *data = t[(x + (H - 1) + phase) & 1];

    /* interior dots: (x + y) & 7 == 0, spaced every 8 columns */
    VDP_setAutoInc(16);
    for (y = 2; y < H - 1; y++)
    {
        u16 x0 = (8 - (y & 7)) & 7;
        if (x0 == 0) x0 = 8;
        vram_write_at(x0, y);
        for (x = x0; x < W - 1; x += 8) *data = tDot;
    }

    /* left and right border columns, y = 2 .. H-2 */
    VDP_setAutoInc(rowInc);
    vram_write_at(0, 2);
    for (y = 2; y < H - 1; y++) *data = t[(y + phase) & 1];
    vram_write_at(W - 1, 2);
    for (y = 2; y < H - 1; y++) *data = t[((W - 1) + y + phase) & 1];

    VDP_setAutoInc(2);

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

The redraw now makes about 30 address setups and about 254 word writes, with no per-cell checks. That should take only a few thousand cycles, so the redraw frame stays near the normal ~70k and well under the 128,005-cycle budget. I haven't built this or measured it; running it through sgdkspikes again will confirm the result.