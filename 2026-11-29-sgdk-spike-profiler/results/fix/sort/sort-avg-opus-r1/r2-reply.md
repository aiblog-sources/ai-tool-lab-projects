The remaining spikes come from `sort_by_y()`, which runs on every frame where `tick % 30 == 7`. The rest of the loop costs about 52k cycles, but on those frames it reaches 127k to 133k. The insertion sort rebuilt `order[]` from the identity permutation every time. That means up to about 780 inner-loop steps, and each step did a double-indexed lookup (`key[order[j]]`) and a 32-bit compare. That cost, plus the 40 redraws, pushed those frames over budget.

What I changed:

1. **Unique composite keys.** Each object's sort key becomes `(y*W + x) * 64 + index`. No two keys can be equal, and they compare the same way the old "key, then index" stable order did, so any correct sort gives exactly the same order as before. The object index sits in the low 6 bits, so the sort moves plain `s32` values, using pointer-walking with no indirection.
2. **Persistent sorted array.** The array keeps last call's order, and the sort refreshes the keys in place. Insertion sort is fast on input that is already partly sorted. Even in the worst case, it is a simple loop of roughly 40 cycles per step instead of over 100.

The 40 `put()` calls happen in exactly the same order as before, so the tilemap looks identical. That includes which character wins when objects overlap and when an object covers `@`. Everything else is unchanged.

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

/* Sorted composite keys: ((y*W + x) << 6) | index.
 * Keys are unique, so the sorted order is exactly the old stable order
 * (by y*W+x, ties broken by lower index first). Kept between calls so the
 * insertion sort starts from an almost-sorted array. */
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
        skey[i] = i;            /* low 6 bits carry the object index */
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
        /* 16x16->32 multiplies (muls.w), same result as the s32 version */
        d2 = (s32)dx * dx + (s32)dy * dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;   /* d2 >= 0, identical to d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void sort_by_y(void)
{
    s32 *a = skey;
    u16 i;

    /* refresh keys in place, keeping last call's order as the starting point */
    for (i = 0; i < NOBJ; i++)
    {
        const u16 idx = (u16)(a[i] & 63);
        const Obj *o = &obj[idx];
        const s32 k = (s32)o->y * (s16)W + o->x;
        a[i] = (k << 6) | idx;
    }

    /* insertion sort on unique values: result == original stable order */
    for (i = 1; i < NOBJ; i++)
    {
        const s32 v = a[i];
        s32 *p = &a[i];
        while (p > a && p[-1] > v)
        {
            *p = p[-1];
            p--;
        }
        *p = v;
    }

    for (i = 0; i < NOBJ; i++)
    {
        const Obj *p = &obj[a[i] & 63];
        put(p->x >> 3, p->y >> 3, p->ch);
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

The keys are never negative: with the bounce rules, `y` stays at or above 12 and `x` at or above 4. So the `k << 6` packing and the `& 63` extraction are always exact.

My rough estimate for a sort frame is now about 52k for the normal loop, plus about 31k for a worst-case sort, plus about 15k for the 40 redraws. That is around 100k cycles, under the 128,005 budget. I haven't measured that, though. Please rerun the 1,200-frame profile, and in particular compare the p99 and max against the budget.