The stutter comes from `sort_by_y()`, which runs every 30 frames. On those frames the loop goes over budget.

**What made it slow**

- **The sort itself:** a bubble sort of 40 items does 780 comparisons. Each comparison recomputes two keys with two multiplies and many indirect array lookups.
- **Base cost of every frame:** `dx * dx` and `dy * dy` are 32×32 multiplies, which GCC turns into calls to `__mulsi3`. There are 80 of those calls each frame. On top of that, `d2 / 4096` is a signed 32-bit divide that calls `__divsi3`, 40 times per frame. This leaves little spare time, so any extra work on a frame pushes it past one video frame.

**What I changed (same behaviour, same picture)**

1. **Cheaper distance maths.** `dx` and `dy` always fit in 16 bits, so I narrow them to `s16`. The compiler then uses the CPU's native `muls` instruction instead of the library call. `d2` is always zero or positive, so `d2 >> 12` gives exactly the same result as `d2 / 4096` without the divide.
2. **Faster sort with identical output.**
   - Each object's key (`y*40 + x`) is computed once per sort instead of in every comparison.
   - The key is combined with the object's index as a tie-breaker. The old bubble sort only swapped when one key was strictly greater, so objects with equal keys kept their index order. Adding the index makes every key unique, so any correct sort gives exactly the same order as before.
   - Because the result no longer depends on the starting order, I keep `order[]` from the previous sort and run an insertion sort on it. Objects only move a few pixels in 30 frames, so the list is already almost sorted and the sort takes very little work.
   - The 40 `put()` calls still run in the same order, so tiles that two objects share, and any overlap with `@`, end up showing the same character as before.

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
static u32 skey[NOBJ];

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
        order[i] = i;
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
        /* 16x16->32 multiplies (native muls), no __mulsi3 calls */
        d2 = (s32)dx * dx + (s32)dy * dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)(d2 >> 12);   /* d2 >= 0, identical to d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void sort_by_y(void)
{
    u16 i;
    s16 j;

    /* Same key as before (y * W + x), computed once per object, with the
       object index as tie-breaker: this reproduces the stable bubble sort's
       order exactly, independent of the starting permutation. */
    for (i = 0; i < NOBJ; i++)
    {
        s32 k = (s32)obj[i].y * W + obj[i].x;
        skey[i] = ((u32)(k + 0x8000) << 8) | i;
    }

    /* Insertion sort starting from last sort's order (nearly sorted). */
    for (i = 1; i < NOBJ; i++)
    {
        u8 v = order[i];
        u32 kv = skey[v];
        j = i - 1;
        while (j >= 0 && skey[order[j]] > kv)
        {
            order[j + 1] = order[j];
            j--;
        }
        order[j + 1] = v;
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