The spikes all come from `find_path()`, which runs every 45 frames. In the worst loops it took 500k–820k cycles, while a frame allows about 128k. Splitting the BFS across several frames would remove the spike, but `path_len` would then update a few frames late, which changes the game's timing. Here is an approach that gives the same value on the same frame.

**Why the BFS can be replaced:** the grid has no obstacles. The only rule that limits movement is `y > 2` on upward steps, so the BFS can never enter rows 0–1 from below. Everything else is open, so the BFS distance from the player cell `(sx, sy)` to the target `(tx, ty)` is exactly:

- `|tx - sx| + |ty - sy|` if `ty >= 2`. The player row is always between 5 and 20, because `py` stays in 40..167.
- `0xFF` if `ty < 2`. `obj[0]` can briefly reach row 1, at `y` = 12..15, when it bounces off the top. In that case the BFS searches the whole grid, never reaches the target, and leaves `dist[ty][tx]` at 0xFF.

That gives the same `path_len` on the same frames for a few dozen cycles instead of up to 820k. The `dist` and `queue` arrays were only used by the BFS, so I removed them, which also frees about 3 KB of RAM.

**Second change, in `update_objs`:** `dx * dx + dy * dy` used `s32` operands, so GCC called a software 32-bit multiply about 80 times per frame (around 25k cycles per loop). `dx` and `dy` always fit in 16 bits, so I made them `s16` and wrote `(s32)dx * dx`. GCC then emits a single `muls.w`, and the result is the same. This lowers the normal frame cost and leaves more headroom.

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
        s16 dx, dy;
        s32 d2;
        put(o->x >> 3, o->y >> 3, ' ');
        o->x += o->vx;
        o->y += o->vy;
        if (o->x < 8 || o->x > W * 8 - 16) o->vx = -o->vx;
        if (o->y < 16 || o->y > H * 8 - 16) o->vy = -o->vy;
        dx = o->x - px;
        dy = o->y - py;
        /* 16x16->32 multiplies (muls.w) instead of a 32-bit libcall; same result */
        d2 = (s32)dx * dx + (s32)dy * dy;
        if (d2 < 256) { hits++; score += 10; }
        score += d2 / 4096;
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

/*
 * Exact replacement for the old breadth-first search over the 40x28 grid.
 * The grid has no obstacles; the only restriction was that upward moves
 * required y > 2, so rows 0..1 can never be entered. The player's row is
 * always 5..20 (py in 40..167), so:
 *   - target row >= 2 : BFS distance == Manhattan distance
 *   - target row <  2 : unreachable, BFS left dist at 0xFF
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
    path_len = ax + ay;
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

If you later add walls to the grid, the closed form stops being valid. You would then need to keep the BFS and run it incrementally, processing a fixed number of cells per frame from a saved start and target.