The late loops all come from `find_path()`. It runs every 45 frames and does the whole breadth-first search in one go. That search costs 500k–800k cycles, which is 4 to 6 extra frames, on top of the normal ~74k-cycle loop.

**Fix 1: Split the search across frames.** The search now starts on the same tick as before, using the same player and `obj[0]` positions. After that it handles at most 160 cells per frame, so it finishes in about 7 frames, well before the next search starts 45 frames later. `path_len` is never drawn or used by the game logic, so updating it a few frames later changes nothing on screen.

**Fix 2: Make each cell cheaper to process.**
* The grid now has a wall border around it, so the four `x > 0` / `x < W-1` / `y > 2` / `y < H-1` checks are no longer needed.
* Each queue entry is a grid index, so the `/ 40` and `% 40` per cell are gone.
* The search stops as soon as the target cell gets its distance. That value never changes afterwards, so `path_len` comes out the same.
* The original rules are kept:
  * Rows 0 and 1 can never be reached, so they are marked as walls.
  * An unreachable target still gives `0xFF`.

**Fix 3: Extra margin in the normal loop.** `update_objs()` now uses a 16×16 multiply (`muls.w`) instead of the 32-bit `__mulsi3` library call. `dx` and `dy` are within ±320, so the result is the same. `d2 / 4096` becomes `d2 >> 12`, which is the same because `d2` is never negative. This takes about 25k cycles off every loop.

```c
#include <genesis.h>

#define NOBJ 40
#define W 40
#define H 28

/* Padded search grid: one wall column on each side, one wall row below.
   Rows 0 and 1 are walls too (the original search could never enter them). */
#define PW (W + 2)
#define PH (H + 1)
#define GRID_SIZE (PW * PH)
#define CELL(x, y) ((u16)((y) * PW + (x) + 1))
#define WALL 0xFE
#define FREE 0xFF

/* Cells expanded per frame by the incremental path search */
#define PATH_BUDGET 160

typedef struct { s16 x, y, vx, vy; u16 ch; } Obj;

static Obj obj[NOBJ];
static s16 px = 160, py = 112;
static u32 seed = 1;
static u32 score, hi = 50000;
static u16 tick, hits;
static u8 dist[GRID_SIZE];
static u8 grid_tmpl[GRID_SIZE];
static u16 queue[W * H];
static u16 path_len;

/* incremental search state */
static u16 ps_head, ps_tail, ps_target;
static bool ps_active;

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

static void init_grid_tmpl(void)
{
    u16 x, y;
    memset(grid_tmpl, WALL, sizeof(grid_tmpl));
    for (y = 2; y < H; y++)
        for (x = 0; x < W; x++)
            grid_tmpl[CELL(x, y)] = FREE;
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
        /* 16x16->32 multiplies (muls.w) instead of __mulsi3; same result */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;   /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

/* Start a new search (same inputs as the original find_path) */
static void find_path_start(void)
{
    u16 tx = obj[0].x >> 3, ty = obj[0].y >> 3;
    u16 s = CELL(px >> 3, py >> 3);

    ps_target = CELL(tx, ty);
    memcpy(dist, grid_tmpl, sizeof(dist));
    dist[s] = 0;
    ps_head = 0;
    ps_tail = 0;

    if (s == ps_target)
    {
        path_len = 0;
        ps_active = FALSE;
        return;
    }
    queue[ps_tail++] = s;
    ps_active = TRUE;
}

/* Expand up to PATH_BUDGET cells; finishes when the target gets its distance */
static void find_path_step(void)
{
    u16 head = ps_head, tail = ps_tail;
    const u16 t = ps_target;
    u16 n = PATH_BUDGET;
    u8 *const g = dist;

    while (head < tail)
    {
        u16 c, nc;
        u8 d;

        if (n-- == 0)
        {
            ps_head = head;
            ps_tail = tail;
            return;
        }

        c = queue[head++];
        d = g[c] + 1;

        nc = c - 1;
        if (g[nc] == FREE) { g[nc] = d; if (nc == t) goto found; queue[tail++] = nc; }
        nc = c + 1;
        if (g[nc] == FREE) { g[nc] = d; if (nc == t) goto found; queue[tail++] = nc; }
        nc = c - PW;
        if (g[nc] == FREE) { g[nc] = d; if (nc == t) goto found; queue[tail++] = nc; }
        nc = c + PW;
        if (g[nc] == FREE) { g[nc] = d; if (nc == t) goto found; queue[tail++] = nc; }
    }

    /* search exhausted: target unreachable */
    path_len = 0xFF;
    ps_active = FALSE;
    return;

found:
    path_len = g[t];
    ps_active = FALSE;
}

int main(bool hard)
{
    init_grid_tmpl();
    init_objs();
    VDP_drawText("SCORE", 1, 0);
    while (TRUE)
    {
        put(px >> 3, py >> 3, ' ');
        move_player();
        update_objs();
        put(px >> 3, py >> 3, '@');
        if (tick % 45 == 30) find_path_start();
        if (ps_active) find_path_step();
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
```

I have not built this or run it through sgdkspikes again, so the cycle numbers are estimates. I expect most loops to drop from about 74k to about 50k cycles. A loop that is running a search step should stay under about 80k cycles, well inside the 128k budget. If the new report still shows any late loops, lower `PATH_BUDGET`; the search still has 45 frames to finish.