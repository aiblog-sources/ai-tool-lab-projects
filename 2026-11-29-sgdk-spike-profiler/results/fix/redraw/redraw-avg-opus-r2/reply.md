The stutter comes from `redraw_border()`, not from the per-frame work.

Every 120 ticks it loops over all 1,080 cells. It makes about 250 `VDP_setTileMapXY` calls, each one recomputing the plane address and going through the library. That one loop takes about 160k cycles. Added to the normal ~74k cycles of a loop, the frame reaches about 233k cycles, which is the 182% maximum in your profile. The per-line averages hide this because it happens only once every two seconds.

The fix makes `redraw_border` write the same tiles to the same cells, but much faster:

- **Top and bottom rows:** each row gets one VRAM address set-up, then 40 back-to-back data writes using the VDP's auto-increment.
- **Left and right columns, and the interior `.` cells:** the row's plane address is computed once. Each cell then costs one control-port write and one data-port write.
- **No more full-grid scan:** the dot positions (`(x+y)&7 == 0`) are stepped directly, eight columns at a time.
- **Interrupts:** they are disabled during the short burst of raw VDP writes, so the vblank handler cannot use the control port between an address write and its data write.

The redraw should now take roughly 10–15k cycles, so the worst-case loop stays well under one frame. The game logic and the picture are unchanged.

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

static inline u16 tile_of(char c)
{
    return TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + c - 32);
}

static void put(u16 x, u16 y, char c)
{
    VDP_setTileMapXY(BG_A, tile_of(c), x, y);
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

/* Same cells and tiles as the original full-grid scan, written directly
   to the VDP ports instead of through ~250 VDP_setTileMapXY calls. */
static void redraw_border(u16 phase)
{
    vu32 *ctrl = (vu32 *) VDP_CTRL_PORT;
    vu16 *data = (vu16 *) VDP_DATA_PORT;
    const u16 tHash = tile_of('#');
    const u16 tPlus = tile_of('+');
    const u16 tDot  = tile_of('.');
    u16 x, y;

    SYS_disableInts();

    for (y = 1; y < H; y++)
    {
        const u16 rowAddr = VDP_getPlaneAddress(BG_A, 0, y);

        if (y == 1 || y == H - 1)
        {
            /* full row: one address set-up, 40 sequential writes (autoinc 2) */
            *ctrl = GFX_WRITE_VRAM_ADDR((u32) rowAddr);
            for (x = 0; x < W; x++)
                *data = ((x + y + phase) & 1) ? tHash : tPlus;
        }
        else
        {
            /* left / right border cells */
            *ctrl = GFX_WRITE_VRAM_ADDR((u32) rowAddr);
            *data = ((0 + y + phase) & 1) ? tHash : tPlus;
            *ctrl = GFX_WRITE_VRAM_ADDR((u32) (rowAddr + (W - 1) * 2));
            *data = ((W - 1 + y + phase) & 1) ? tHash : tPlus;

            /* interior dots where ((x + y) & 7) == 0, 1 <= x <= W-2 */
            x = (8 - (y & 7)) & 7;
            if (x == 0) x = 8;
            for (; x < W - 1; x += 8)
            {
                *ctrl = GFX_WRITE_VRAM_ADDR((u32) (rowAddr + x * 2));
                *data = tDot;
            }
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