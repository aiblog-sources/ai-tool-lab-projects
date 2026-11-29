The stutter comes from one frame in every 120: when `tick % 120 == 20`, `redraw_border` runs. It loops over all 1,080 tile positions and calls `VDP_setTileMapXY` about 250 times, which pushes that loop to 182% of a frame. I made it cheaper instead of spreading it over several frames, so the screen changes exactly as before.

**Main fix: faster tilemap writes.**
- `put()` now writes the tile straight to the VDP: one address set and one data write, with no library call.
- `redraw_border` writes the top and bottom rows as one stream of 40 tiles each, using the VDP's auto-increment.
- The two side columns and the `.` dots are written directly. The dot positions are calculated rather than found by testing all 1,080 cells.
- The same cells get the same tiles, so the result in VRAM is identical.

**Two smaller savings that also lower the average:**
- `dx` and `dy` are now `s16`. Their squares then use the 68000's fast 16×16 multiply instead of a 32-bit multiply routine. The largest possible `d2` is about 205,000, which fits in an `s32`.
- `d2 / 4096` became `d2 >> 12`. `d2` is never negative, so the result is the same without a slow 32-bit division.

**Assumption:** the direct writes assume SGDK's normal setup, with the VDP auto-increment at 2. They also assume the vertical-blank work runs inside `SYS_doVBlankProcess()` and not in the interrupt itself, which is SGDK 2.x's default. Nothing else in the game was changed.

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

static u16 bgaBase;
static u16 planeSft;

#define VDP_DATA16  (*((vu16*) VDP_DATA_PORT))
#define VDP_CTRL32  (*((vu32*) VDP_CTRL_PORT))

#define CHAR_TILE(c) (TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + (c) - 32))

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

static inline void setAddr(u16 x, u16 y)
{
    u16 addr = bgaBase + (((y << planeSft) + x) << 1);
    VDP_CTRL32 = VDP_WRITE_VRAM_ADDR((u32) addr);
}

static inline void put(u16 x, u16 y, char c)
{
    setAddr(x, y);
    VDP_DATA16 = CHAR_TILE(c);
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
        d2 = (s32) dx * dx + (s32) dy * dy;   /* 16x16 muls, d2 >= 0 */
        if (d2 < 256) { hits++; score += 10; }
        score += (u32) (d2 >> 12);            /* == d2 / 4096 since d2 >= 0 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void redraw_border(u16 phase)
{
    u16 x, y;
    const u16 tHash = CHAR_TILE('#');
    const u16 tPlus = CHAR_TILE('+');
    const u16 tDot  = CHAR_TILE('.');

    /* top row (y = 1) and bottom row (y = H - 1): stream full rows */
    setAddr(0, 1);
    for (x = 0; x < W; x++)
        VDP_DATA16 = ((x + 1 + phase) & 1) ? tHash : tPlus;

    setAddr(0, H - 1);
    for (x = 0; x < W; x++)
        VDP_DATA16 = ((x + (H - 1) + phase) & 1) ? tHash : tPlus;

    /* inner rows: side columns plus dots where ((x + y) & 7) == 0 */
    for (y = 2; y < H - 1; y++)
    {
        setAddr(0, y);
        VDP_DATA16 = ((y + phase) & 1) ? tHash : tPlus;

        x = (8 - (y & 7)) & 7;
        if (x == 0) x = 8;
        for (; x < W - 1; x += 8)
        {
            setAddr(x, y);
            VDP_DATA16 = tDot;
        }

        setAddr(W - 1, y);
        VDP_DATA16 = ((W - 1 + y + phase) & 1) ? tHash : tPlus;
    }
}

int main(bool hard)
{
    u16 pw;

    bgaBase = VDP_getBGAAddress();
    pw = VDP_getPlaneWidth();
    planeSft = 0;
    while ((1 << planeSft) < pw) planeSft++;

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