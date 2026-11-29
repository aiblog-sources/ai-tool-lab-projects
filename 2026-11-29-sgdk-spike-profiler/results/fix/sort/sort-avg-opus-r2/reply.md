The stutter comes from `sort_by_y()`, which runs every 30 frames. It is a bubble sort over 40 objects: about 780 comparisons, each re-indexing `order[]` four times and doing two 32-bit multiplies. That one frame costs about 290,000 extra cycles, which is the p99 spike to 365k.

The fix is to compute each object's sort key once and use an insertion sort. The result is identical to the old sort, not just similar:

- **Same order:** Bubble sort is stable, and insertion sort with a strict `>` comparison is also stable. For the same keys and the same starting identity order, both produce exactly the same `order[]`.
- **Same picture:** The draw order, and so which character wins when two objects share a tile, is unchanged.
- **Cost:** About 40 key computations plus a few hundred cheap 16-bit shifts and compares, roughly 15–20k cycles instead of about 290k.

I also made one small change to the per-frame work, with the same arithmetic results:

- **Distance check:** `dx*dx + dy*dy` now uses the 68000's native 16×16→32 multiply (`muls`) instead of a 32×32 library multiply. `dx` and `dy` always fit in 16 bits, so the products are exact.
- **Score update:** `d2` is never negative, so `d2 / 4096` equals `d2 >> 12`.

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
static u8 order[NOBJ];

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
        /* 16x16->32 multiplies (muls), exact since |dx|,|dy| fit in s16 */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;   /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void sort_by_y(void)
{
    static s32 key[NOBJ];
    u16 i;

    for (i = 0; i < NOBJ; i++)
    {
        key[i] = (s32)obj[i].y * W + obj[i].x;
        order[i] = i;
    }

    /* Stable insertion sort: yields exactly the same order as the
       original stable bubble sort starting from the identity order. */
    for (i = 1; i < NOBJ; i++)
    {
        u8 v = order[i];
        s32 kv = key[v];
        u16 k = i;
        while (k > 0 && key[order[k - 1]] > kv)
        {
            order[k] = order[k - 1];
            k--;
        }
        order[k] = v;
    }

    for (i = 0; i < NOBJ; i++)
    {
        const Obj *o = &obj[order[i]];
        put(o->x >> 3, o->y >> 3, o->ch);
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
        if (tick % 30 == 7) sort_by_y();
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
```

The sort frame should now cost about the same as a normal frame (around 75–95k cycles), well under the 128,005-cycle budget. I haven't built or profiled this version, so re-running the line profile is the way to confirm the p99 spike is gone.