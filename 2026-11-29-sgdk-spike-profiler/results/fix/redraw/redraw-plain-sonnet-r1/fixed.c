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

/* Direct VDP write of one tilemap cell: same result as VDP_setTileMapXY on BG_A. */
static inline void put_tile(u16 x, u16 y, u16 tile)
{
    vu32 *pl = (vu32 *) VDP_CTRL_PORT;
    vu16 *pw = (vu16 *) VDP_DATA_PORT;
    *pl = VDP_WRITE_VRAM_ADDR((u32) VDP_getPlaneAddress(BG_A, x, y));
    *pw = tile;
}

static inline void put(u16 x, u16 y, char c)
{
    put_tile(x, y, TILE_OF(c));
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
    const u16 blank = TILE_OF(' ');
    u16 i;
    Obj *o = obj;
    for (i = 0; i < NOBJ; i++, o++)
    {
        s16 dx, dy;
        s32 d2;
        put_tile(o->x >> 3, o->y >> 3, blank);
        o->x += o->vx;
        o->y += o->vy;
        if (o->x < 8 || o->x > W * 8 - 16) o->vx = -o->vx;
        if (o->y < 16 || o->y > H * 8 - 16) o->vy = -o->vy;
        dx = o->x - px;
        dy = o->y - py;
        /* 16x16->32 multiplies (muls), no libgcc call */
        d2 = (s32) dx * dx + (s32) dy * dy;
        if (d2 < 256) { hits++; score += 10; }
        /* d2 >= 0, so >> 12 is identical to / 4096 */
        score += (u32) (d2 >> 12);
        put_tile(o->x >> 3, o->y >> 3, TILE_OF(o->ch));
    }
}

/* Writes exactly the same cells with exactly the same tiles as the original
   full-grid scan, but only visits those cells. */
static void redraw_border(u16 phase)
{
    vu32 *pl = (vu32 *) VDP_CTRL_PORT;
    vu16 *pw = (vu16 *) VDP_DATA_PORT;
    const u16 tHash = TILE_OF('#');
    const u16 tPlus = TILE_OF('+');
    const u16 tDot  = TILE_OF('.');
    u16 x, y;

    VDP_setAutoInc(2);

    /* top row (y = 1): 40 consecutive cells */
    *pl = VDP_WRITE_VRAM_ADDR((u32) VDP_getPlaneAddress(BG_A, 0, 1));
    for (x = 0; x < W; x++)
        *pw = ((x + 1 + phase) & 1) ? tHash : tPlus;

    /* bottom row (y = H - 1): 40 consecutive cells */
    *pl = VDP_WRITE_VRAM_ADDR((u32) VDP_getPlaneAddress(BG_A, 0, H - 1));
    for (x = 0; x < W; x++)
        *pw = ((x + (H - 1) + phase) & 1) ? tHash : tPlus;

    /* side columns and interior dots, rows 2 .. H-2 */
    for (y = 2; y < H - 1; y++)
    {
        put_tile(0, y, ((y + phase) & 1) ? tHash : tPlus);
        put_tile(W - 1, y, ((W - 1 + y + phase) & 1) ? tHash : tPlus);

        /* interior cells x in [1, W-2] with ((x + y) & 7) == 0 */
        x = (8 - (y & 7)) & 7;
        if (x == 0) x = 8;
        for (; x < W - 1; x += 8)
            put_tile(x, y, tDot);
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
