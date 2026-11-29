The stutter comes from `find_path()`. Every 45 frames it runs a breadth-first search over the whole 40×28 grid. That is up to about 1,000 cells, each with a `/ W` and `% W` (68000 `DIVU`, about 140 cycles each) plus the queue and bounds work. In total that is several hundred thousand cycles, while a 60 Hz frame on a 7.67 MHz 68000 has only about 128,000.

**Fix 1: compute the path length directly.** The grid has no obstacles, so a breadth-first search just measures Manhattan distance. The only constraint is that it can never step upward into rows 0–1 (`y > 2` guard).
- The player's row is always 5–20.
- If `obj[0]` is at row 2 or lower, the answer is `|dx| + |dy|`.
- If `obj[0]` has bounced into row 0–1 (y can briefly reach 12–15), that cell is unreachable. The search then runs out without finding it and leaves `dist = 0xFF`, so `path_len = 255`.

The function below gives exactly the same `path_len` for every case and costs a few dozen cycles. The `dist` and `queue` arrays were never used for anything else.

**Fix 2: cheaper arithmetic in `update_objs()`.** This runs 40 times every frame.
- `dx*dx` on `s32` calls the slow software 32-bit multiply. The values fit in 16 bits (|dx|, |dy| < 400), so a 16×16→32 `MULS` gives the same result.
- `d2` is never negative, so `d2 / 4096` becomes `d2 >> 12` instead of a software 32-bit divide. The result is the same.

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
    Obj *o = obj;
    for (i = 0; i < NOBJ; i++, o++)
    {
        s16 dx, dy;
        s32 d2;
        put(o->x >> 3, o->y >> 3, ' ');
        o->x += o->vx;
        o->y += o->vy;
        if (o->x < 8 || o->x > W * 8 - 16) o->vx = -o->vx;
        if (o->y < 16 || o->y > H * 8 - 16) o->vy = -o->vy;
        dx = o->x - px;
        dy = o->y - py;
        /* |dx|,|dy| < 400: 16x16->32 MULS gives the exact same result */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;   /* d2 >= 0, identical to d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

/*
 * Equivalent to the original BFS on an obstacle-free grid:
 * moves are 4-directional over x in [0, W-1], y in [0, H-1], except
 * the BFS never steps up into rows 0..1 (the "y > 2" guard). The
 * player's row is always >= 5, so:
 *   - target row >= 2  -> distance is the Manhattan distance
 *   - target row <  2  -> unreachable, dist stays 0xFF -> 255
 */
static void find_path(void)
{
    s16 sx = px >> 3, sy = py >> 3;
    s16 tx = obj[0].x >> 3, ty = obj[0].y >> 3;
    s16 dx, dy;

    if (ty < 2)
    {
        path_len = 0xFF;
        return;
    }
    dx = tx - sx; if (dx < 0) dx = -dx;
    dy = ty - sy; if (dy < 0) dy = -dy;
    path_len = dx + dy;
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