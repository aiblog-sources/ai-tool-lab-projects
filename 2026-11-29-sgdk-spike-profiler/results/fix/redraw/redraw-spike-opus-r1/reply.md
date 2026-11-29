The stutter comes from `redraw_border()`, which runs every 120 ticks. It scans all 1,080 cells of the 40×27 area and tests each one. It then makes about 260 separate `VDP_setTileMapXY` calls. Together that costs about 160k cycles on top of a normal ~74k loop.

The fix rewrites only that function. It writes exactly the same tiles to exactly the same cells in the same loop, so the result looks the same.

- **No full scan.** It goes straight to the border cells: the top and bottom rows and the two side columns. For the dots, it steps through each inner row in jumps of 8.
- **Direct VDP writes.** The tilemap address is calculated once. The top and bottom rows each use one address setup followed by 40 data writes with auto-increment. The other cells each get a single address write and a single data write, with no library call.

This should bring a redraw loop down to roughly 90–100k cycles, inside the 128k budget. I haven't measured that; re-running sgdkspikes would confirm it.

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

/* Same cells and same tiles as the original full-screen scan:
   border (x==0, y==1, x==W-1, y==H-1) gets '#'/'+' by parity of x+y+phase,
   interior cells with ((x+y)&7)==0 get '.'.
   Written directly to the VDP instead of scanning every cell. */
static void redraw_border(u16 phase)
{
    vu32 *ctrl = (vu32 *) VDP_CTRL_PORT;
    vu16 *data = (vu16 *) VDP_DATA_PORT;
    const u16 base = VDP_getBGAAddress();
    const u16 stride = VDP_getPlaneWidth() * 2;
    const u16 tHash = TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + '#' - 32);
    const u16 tPlus = TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + '+' - 32);
    const u16 tDot  = TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + '.' - 32);
    const u16 p = phase & 1;
    u16 x, y, row, addr;

    VDP_setAutoInc(2);

    /* top row (y = 1), full width */
    addr = base + stride * 1;
    *ctrl = GFX_WRITE_VRAM_ADDR((u32) addr);
    for (x = 0; x < W; x++)
        *data = ((x + 1 + p) & 1) ? tHash : tPlus;

    /* bottom row (y = H-1), full width */
    addr = base + stride * (H - 1);
    *ctrl = GFX_WRITE_VRAM_ADDR((u32) addr);
    for (x = 0; x < W; x++)
        *data = ((x + (H - 1) + p) & 1) ? tHash : tPlus;

    /* inner rows: side columns and dots */
    row = base + stride * 2;
    for (y = 2; y < H - 1; y++, row += stride)
    {
        /* left column x = 0 */
        *ctrl = GFX_WRITE_VRAM_ADDR((u32) row);
        *data = ((y + p) & 1) ? tHash : tPlus;

        /* right column x = W-1 */
        addr = row + (W - 1) * 2;
        *ctrl = GFX_WRITE_VRAM_ADDR((u32) addr);
        *data = (((W - 1) + y + p) & 1) ? tHash : tPlus;

        /* dots at interior x (1..W-2) where ((x+y)&7)==0 */
        x = (8 - (y & 7)) & 7;
        if (x == 0) x = 8;
        for (; x < W - 1; x += 8)
        {
            addr = row + x * 2;
            *ctrl = GFX_WRITE_VRAM_ADDR((u32) addr);
            *data = tDot;
        }
    }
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