The once-a-second stutter comes from `sort_by_y()`. It runs every 30 frames, and on those frames the loop jumps from about 74k to about 365k cycles (p99/max), which is nearly three frames. The 74k average also has a slow line inside. These changes fix both without changing the game's behaviour.

1. **Sort keys are computed once.** The bubble sort did 780 comparisons. Each one recomputed `y*W + x` for two objects, using 32-bit multiplies (a library call on the 68000) and indexing into 10-byte structs. Now each object's key is computed once per sort, using a 16×16→32 multiply that the 68000 does in one instruction (`muls.w`).
2. **Bubble sort is replaced with insertion sort.** It works on the precomputed keys. Both sorts are stable, because both only move an element past a strictly greater key. So `order[]` comes out the same and the 40 tiles are drawn in the same order.
3. **The distance calculation is cheaper.** On line 62, `dx` and `dy` are always within ±320, so they fit in `s16`. That turns each square into one `muls.w` instead of a `__mulsi3` call, with the same result. `d2` is never negative, so `d2 / 4096` can become `d2 >> 12` with identical values. This removes roughly 25k cycles from every frame, which leaves room for the sort frames.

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
static s32 key[NOBJ];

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
        /* 16x16->32 multiplies (muls.w), same result as the s32 version */
        d2 = (s32)dx * dx + (s32)dy * dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;   /* d2 >= 0, identical to d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void sort_by_y(void)
{
    u16 i;
    const Obj *o = obj;

    /* compute each sort key once */
    for (i = 0; i < NOBJ; i++, o++)
    {
        key[i] = (s32)o->y * (s16)W + o->x;
    }

    /* stable insertion sort: same resulting order as the original bubble sort */
    order[0] = 0;
    for (i = 1; i < NOBJ; i++)
    {
        const s32 k = key[i];
        s16 j = i - 1;
        while (j >= 0 && key[order[j]] > k)
        {
            order[j + 1] = order[j];
            j--;
        }
        order[j + 1] = i;
    }

    for (i = 0; i < NOBJ; i++)
    {
        const Obj *p = &obj[order[i]];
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

I haven't built or profiled this. These are estimates from the line profile: normal frames should drop to roughly 50k cycles. A sort frame adds roughly 15k for the 40 tile writes plus a few tens of thousands for the sort itself in the worst case. That should keep even sort frames well under the 128k budget. Re-running the profiler would confirm the new p99 and max.