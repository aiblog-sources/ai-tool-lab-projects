The spike comes from `redraw_border`, which runs when `tick % 120 == 20`. In 1,200 frames that happens 10 times, and you saw 9 drops. Each of those frames draws about 230 tiles through `VDP_setTileMapXY`, and every call sets up a full VDP address. Normal frames already draw about 80 object tiles the same way, so the border work pushes those frames over budget.

This version keeps the same game logic, drawing order and tiles, and makes the drawing cheaper:

1. **Direct VDP writes.** `put()` now writes the tile address and value straight to the VDP ports. It uses the same address formula as SGDK, so the slow library call is gone.
2. **Bulk border rows.** The top and bottom border rows are each written as one run of 40 tiles. The VDP auto-increment handles the next address, so only one address setup is needed per row instead of 40.
3. **Cheaper tile values.** The border tile values are worked out from simple bit tests, and the attribute base is a constant.

I haven't built or run this version. It relies on SGDK 1.6+ globals (`VDP_BG_A`, `planeWidthSft`) and on the VDP auto-increment still being 2, which is SGDK's default. Please run it through the same 1,200-frame test to confirm the drops are gone.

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

/* TILE_ATTR_FULL(PAL0, 0, 0, 0, idx) == idx */
#define TILE_BASE   (TILE_FONT_INDEX - 32)
#define T_HASH      (TILE_BASE + '#')
#define T_PLUS      (TILE_BASE + '+')
#define T_DOT       (TILE_BASE + '.')

#define CTRL32  (*((vu32*) GFX_CTRL_PORT))
#define DATA16  (*((vu16*) GFX_DATA_PORT))

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

/* Same address computation as VDP_setTileMapXY, written straight to the ports */
static inline void put_tile(u16 x, u16 y, u16 tile)
{
    const u32 addr = VDP_BG_A + ((x + (y << planeWidthSft)) << 1);
    CTRL32 = GFX_WRITE_VRAM_ADDR(addr);
    DATA16 = tile;
}

static inline void put(u16 x, u16 y, char c)
{
    put_tile(x, y, TILE_BASE + (u16)c);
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
    const s16 ppx = px;
    const s16 ppy = py;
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
        dx = o->x - ppx;
        dy = o->y - ppy;
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

/* Write a full border row (x = 0 .. W-1) using VDP auto-increment (2) */
static void border_row(u16 y, u16 phase)
{
    u16 x;
    u16 a = (y + phase) & 1;      /* parity of (x + y + phase) at x = 0 */
    const u32 addr = VDP_BG_A + ((y << planeWidthSft) << 1);

    SYS_disableInts();
    CTRL32 = GFX_WRITE_VRAM_ADDR(addr);
    for (x = 0; x < W; x++)
    {
        DATA16 = a ? T_HASH : T_PLUS;
        a ^= 1;
    }
    SYS_enableInts();
}

static void redraw_border(u16 phase)
{
    u16 y;

    /* top (y = 1) and bottom (y = H - 1) rows */
    border_row(1, phase);
    border_row(H - 1, phase);

    /* left/right columns and interior dots for rows 2 .. H-2 */
    for (y = 2; y < H - 1; y++)
    {
        u16 x;
        const u16 p = (y + phase) & 1;

        put_tile(0,     y, p ? T_HASH : T_PLUS);
        put_tile(W - 1, y, (((W - 1) & 1) ^ p) ? T_HASH : T_PLUS);

        /* interior cells with ((x + y) & 7) == 0, x in 1 .. W-2 */
        x = (8 - (y & 7)) & 7;
        if (x == 0) x = 8;
        for (; x < W - 1; x += 8)
            put_tile(x, y, T_DOT);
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