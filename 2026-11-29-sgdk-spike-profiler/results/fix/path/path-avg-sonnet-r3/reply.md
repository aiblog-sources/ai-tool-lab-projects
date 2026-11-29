The stutter comes from `find_path()`, which runs once every 45 frames (`tick % 45 == 30`). That matches the "every second or two" period and the p99/max spikes of 480k–820k cycles. The steady per-loop cost (about 74k cycles, 58% of a frame) already fits the budget.

`find_path()` runs a full breadth-first search over the 40×28 grid. Each cell does a `/ W` and a `% W` (slow `divu` on the 68000), an 1,120-byte `memset`, and four neighbour checks. That adds up to several frames of work in one loop.

The grid has no obstacles, so the search can be replaced with a direct formula that gives the same result:

- Every cell in rows 2..H-1 can be reached. The `y > 2` check stops the search from moving up into rows 0–1, and the player always starts at row 5 or lower.
- With no obstacles, the shortest-path distance between two reachable cells is the Manhattan distance, |dx| + |dy|. It is at most 39 + 25, so it never collides with the 0xFF marker.
- If the target sits in row 0 or 1 (an object can briefly reach y≈12 when it bounces), the search never reaches it, and the old code left `path_len = 0xFF`. The new code returns the same value.

So `path_len` gets exactly the same value as before, now in a few dozen cycles. `dist` and `queue` were only used inside the search, so they are removed (which also saves about 3.3 KB of RAM). Nothing else changes, so the game plays and looks identical.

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
 * Equivalent to the former breadth-first search over the open 40x28 grid.
 * There are no obstacles; the search could only move into rows 2..H-1 and
 * all columns 0..W-1, and the player's start cell is always in that region
 * (row >= 5). So the BFS distance to any reachable cell is the Manhattan
 * distance, and targets in rows 0..1 were never reached (dist stayed 0xFF).
 */
static void find_path(void)
{
    s16 tx = obj[0].x >> 3, ty = obj[0].y >> 3;
    s16 sx = px >> 3, sy = py >> 3;
    s16 dx, dy;

    if (ty < 2)
    {
        path_len = 0xFF;
        return;
    }
    dx = tx - sx; if (dx < 0) dx = -dx;
    dy = ty - sy; if (dy < 0) dy = -dy;
    path_len = (u16)(dx + dy);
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