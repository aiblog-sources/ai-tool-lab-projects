The stutter comes from `find_path()`, which runs every 45 ticks. Each call does a full breadth-first search (BFS) over the 40×28 grid. That costs 500k to 800k cycles, against a frame budget of about 128k.

The grid has no walls, so the search result can be computed directly:

- **The only limits are the grid edges.** Movement must stay in columns 0–39 and rows 2–27, because `y > 2` blocks any step up into rows 0–1.
- **The player always starts inside that area.** `py` stays between 40 and 167, so `py >> 3` is between 5 and 20.
- **So the BFS distance is the Manhattan distance** `|tx - sx| + |ty - sy|` whenever the target is in rows 2–27. The early `break` at the target doesn't change the target's own value.
- **If the target is in row 0 or 1, it can never be reached.** The BFS fills every reachable cell and `dist[ty][tx]` stays `0xFF`. An object can get there: `y` can drop to about 12 before it bounces, which is row 1.
- **The value always fits in a `u8`.** The largest distance is 39 + 25 = 64.

`path_len` therefore gets exactly the same value on exactly the same frames. The replacement takes a few dozen cycles instead of hundreds of thousands. `dist` and `queue` were only scratch space for the search and nothing else reads them, so I removed them. Nothing else changed: the rest of each loop already fits in about 58% of a frame.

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

/* The grid has no obstacles: BFS moves are only bounded by columns 0..W-1
   and rows 2..H-1 (a cell can't step up into rows 0/1). The start cell is
   always inside that region, so the BFS distance equals the Manhattan
   distance when the target is in rows 2..H-1, and the target stays at its
   initial 0xFF (unreached) otherwise. Same result, no 800k-cycle search. */
static void find_path(void)
{
    s16 tx = obj[0].x >> 3, ty = obj[0].y >> 3;
    s16 sx = px >> 3, sy = py >> 3;
    s16 ddx, ddy;

    if (ty < 2 || ty >= H || tx < 0 || tx >= W)
    {
        path_len = 0xFF;
        return;
    }
    ddx = tx - sx; if (ddx < 0) ddx = -ddx;
    ddy = ty - sy; if (ddy < 0) ddy = -ddy;
    path_len = (u8)(ddx + ddy);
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