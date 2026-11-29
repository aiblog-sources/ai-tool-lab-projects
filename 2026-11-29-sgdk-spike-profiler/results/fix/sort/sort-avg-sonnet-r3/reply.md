The stutter comes from `sort_by_y()`, which runs every 30th loop. A normal loop costs about 74k cycles. Sort loops cost about 365k (p99/max), so the sort alone adds about 290k cycles:

- **The sort itself:** it is a bubble sort over 40 entries, which means 780 comparisons. Each comparison recomputes two `y * W + x` keys from scratch with 32-bit math and double indirection (`obj[order[j]]`). It also always starts from the identity order, so it does the maximum amount of reordering work each time.
- **The 40 redraws:** about 15k cycles, which fits within the budget.

**Fix (same output, much less work):**
1. **Compute each object's key once per sort.** The key is `y * W + x`, stored as an `s32` per object, so each object needs one multiply instead of dozens.
2. **Make the keys unique** by appending the object index: `(key << 6) | i`. The bubble sort is stable from the identity order, so its final order is exactly "by key, then by index." Sorting on the composite key gives the same final order no matter where the sort starts.
3. **Start from the previous order.** Because the final order no longer depends on the starting order, the sort can begin from last time's `order[]`. Objects move only a few pixels per frame, so that array is already nearly sorted. An insertion sort on nearly sorted data does about 40 comparisons plus a few shifts, roughly a few thousand cycles in total.

The draw order of the 40 `put` calls is identical, so overlapping characters look exactly the same. Sort frames should now cost about 74k + 15k + a few thousand cycles, well under the 128k budget. Everything else is unchanged.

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
static s32 skey[NOBJ];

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
    for (i = 0; i < NOBJ; i++) order[i] = i;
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

static void sort_by_y(void)
{
    u16 i;

    /* Unique composite key: (y*W + x, index). Sorting by it gives exactly the
       same order as a stable sort from identity, regardless of start order,
       so we can start from last time's (nearly sorted) order. */
    for (i = 0; i < NOBJ; i++)
    {
        const Obj *o = &obj[i];
        skey[i] = (((s32)o->y * W + o->x) << 6) | i;
    }

    for (i = 1; i < NOBJ; i++)
    {
        u8 cur = order[i];
        s32 k = skey[cur];
        s16 j = i - 1;
        while (j >= 0 && skey[order[j]] > k)
        {
            order[j + 1] = order[j];
            j--;
        }
        order[j + 1] = cur;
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