The stutter has two causes.

1. **The border redraw.** Every 120 frames (2 s at 60 Hz) `redraw_border()` runs 1080 loop iterations. It tests four conditions on each cell and makes about 270 `VDP_setTileMapXY` calls. Added to a normal frame, this goes over the ~128k-cycle NTSC frame budget.
2. **A heavy base cost on every frame.** In `update_objs()`, `dx`/`dy` are `s32`. So `dx*dx + dy*dy` becomes two `__mulsi3` library calls per object, and `d2 / 4096` becomes a `__divsi3` call. That is about 80 software multiplies and 40 software divides every frame, which leaves little headroom.

The fixes keep the behaviour and the output exactly the same:

- **Narrower variables for the distance check.** `dx`/`dy` now fit in `s16` (coordinates stay within about ±330). This lets GCC use the 68000's hardware `muls.w` (16×16→32) instead of `__mulsi3`.
- **A shift instead of a divide.** `d2` is a sum of squares, so it is never negative. That makes `d2 / 4096` identical to `d2 >> 12`, which is a cheap shift instead of a library divide.
- **Direct loops in the border redraw.** It now visits only the cells it actually writes: the two border rows, the two border columns, and the dot cells (every 8th cell along each row). It writes exactly the same tiles with exactly the same characters, before the same `SYS_doVBlankProcess()`. Each cell is written once in both versions, so the different write order does not change the final screen.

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

static inline void put(u16 x, u16 y, char c)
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
        /* 16x16->32 hardware multiply (muls.w) instead of __mulsi3 */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        /* d2 >= 0 always, so >> 12 is identical to / 4096 */
        score += (u32)d2 >> 12;
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void redraw_border(u16 phase)
{
    u16 x, y;

    /* top (y = 1) and bottom (y = H - 1) rows */
    for (x = 0; x < W; x++)
    {
        put(x, 1,     ((x + 1 + phase) & 1)       ? '#' : '+');
        put(x, H - 1, ((x + (H - 1) + phase) & 1) ? '#' : '+');
    }

    /* left/right columns and interior dots for rows 2 .. H-2 */
    for (y = 2; y < H - 1; y++)
    {
        u16 x0;

        put(0,     y, ((y + phase) & 1)           ? '#' : '+');
        put(W - 1, y, ((W - 1 + y + phase) & 1)   ? '#' : '+');

        /* interior cells with ((x + y) & 7) == 0, x in 1 .. W-2 */
        x0 = (8 - (y & 7)) & 7;
        if (x0 == 0) x0 = 8;
        for (x = x0; x < W - 1; x += 8)
            put(x, y, '.');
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