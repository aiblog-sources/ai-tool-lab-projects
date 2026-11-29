The stutter comes from `find_path()`. It runs once every 45 frames and does a full breadth-first search over the 40×28 grid. That is a few hundred thousand cycles in one frame, which matches the p99 of 480k and the max of 820k. The per-line averages hide this because they spread it over 45 loops. On every other frame the loop takes about 74k cycles, which fits in the 128k budget.

**Why the search can be replaced with a formula:** the grid has no obstacles.
- Moving left, right and down is allowed everywhere inside the grid.
- Moving up is only allowed out of rows 3 and higher, so rows 0 and 1 can never be reached.
- The player's row is `py >> 3`, which is always between 5 and 20, so the search always starts in the open area.

So the search always gives one of these results:
- **Target at row 2 or below:** the Manhattan distance `|tx - sx| + |ty - sy|`. The largest possible value is 66, which fits in a `u8`. If the target is the start cell, the result is 0.
- **Target in row 0 or 1:** this can happen because objects can overshoot to y = 12 before bouncing. The search never reaches the target, so `dist[ty][tx]` stays at `0xFF`. The formula returns `0xFF` too.

This gives the same `path_len` in a few dozen cycles instead of hundreds of thousands. Nothing else changes, including the drawing order, so the screen looks the same. The `dist` and `queue` arrays were only scratch space for the search and nothing else reads them, so I removed them.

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

/* Equivalent to the former BFS on an obstacle-free grid where rows 0..1 are
   unreachable (upward moves only allowed from rows > 2): the result is the
   Manhattan distance, or 0xFF if the target lies in rows 0..1. */
static void find_path(void)
{
    s16 tx = obj[0].x >> 3, ty = obj[0].y >> 3;
    s16 sx = px >> 3, sy = py >> 3;
    s16 ax, ay;

    if (ty < 2 && !(tx == sx && ty == sy))
    {
        path_len = 0xFF;
        return;
    }
    ax = tx - sx; if (ax < 0) ax = -ax;
    ay = ty - sy; if (ay < 0) ay = -ay;
    path_len = (u16)(ax + ay);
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