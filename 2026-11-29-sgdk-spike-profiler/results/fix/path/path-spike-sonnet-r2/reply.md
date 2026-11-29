The stutter comes from `find_path()`. Every 45 frames it runs a breadth-first search (BFS) over the 40×28 grid, and that one call costs 500k–820k cycles, which is 4–6 frames of 68000 time. The worst case is when obj[0] bounces into rows 0–1. The search can never reach those rows, so it floods the whole grid before it gives up.

The grid has no walls. Its only limit is that cells in rows 0–1 can never be reached, because moving up is only allowed from `y > 2`. Every other cell, rows 2..27 and columns 0..39, forms one open rectangle. In an open rectangle, the BFS distance from the player to the target is always the Manhattan distance |dx| + |dy|. So `path_len` can be computed directly with the same result:

- **Target in rows 0–1:** these cells are never filled, so `path_len` stays at its memset value of `0xFF`. The new code returns `0xFF` here too.
- **Start cell:** the player always starts in rows 5..20 (`py` is 40..167), which is inside the reachable rectangle.
- **Target cell:** obj[0] always stays within the map (x ≈ 5..307, y ≈ 12..211), so its cell is inside the grid as before.
- **Fit in a u8:** the largest possible distance is 39 + 25 = 64, so it fits the same `u8` the BFS produced.
- **Start equals target:** the result is 0, as the BFS gave.

`dist[]` and `queue[]` were only scratch space for the search and nothing else reads them, so I removed them. The new `find_path()` costs a few dozen cycles. Every loop should now take about the ~74k-cycle median, well under the 128,005-cycle frame budget. Gameplay, `score`, `hits`, `path_len` and the screen output are all unchanged.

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
static u16 path_len;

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

/*
 * Same result as the original 4-neighbour BFS over the W x H grid.
 * The grid has no obstacles; the only restriction is that moves into
 * rows 0..1 are never made (upward moves need y > 2), so the reachable
 * area is the full rectangle rows 2..H-1, cols 0..W-1. In an open
 * rectangle the BFS distance is the Manhattan distance. A target in
 * rows 0..1 is never reached, and the BFS left it at 0xFF.
 * The player's cell is always in rows 5..20, inside the rectangle.
 */
static void find_path(void)
{
    s16 sx = px >> 3, sy = py >> 3;
    s16 tx = obj[0].x >> 3, ty = obj[0].y >> 3;
    s16 ax, ay;

    if (ty < 2)
    {
        path_len = 0xFF;
        return;
    }
    ax = tx - sx; if (ax < 0) ax = -ax;
    ay = ty - sy; if (ay < 0) ay = -ay;
    path_len = (u8)(ax + ay);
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
        if (tick % 45 == 30) find_path();
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
```