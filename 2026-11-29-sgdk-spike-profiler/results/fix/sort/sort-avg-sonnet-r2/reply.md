The stutter comes from `sort_by_y()`, which runs once every 30 frames.

**Why it is slow:** it is a bubble sort over 40 objects, so it does 780 comparisons. Each comparison recomputes two keys of the form `(s32)y * W + x`. On the 68000 a 32-bit multiply is a slow library call (`__mulsi3`), so each comparison costs hundreds of cycles. That makes the sort frame take about 290k extra cycles, which matches the p99 of 365k.

**Changes:**

1. **Faster sort.** The sort now works out each object's key once (40 keys instead of 1,560), using shifts instead of a multiply. It then uses an insertion sort, which only shifts values in memory. Both sorts are stable and both start from the identity order, so the result is identical, including how ties are ordered. The `put()` calls afterwards happen in the same order as before.
2. **Faster distance.** `dx*dx + dy*dy` is now done as 16×16→32 multiplies, which the 68000 does with a single `muls.w` instead of a library call. The values fit easily: |dx| ≤ 320 and |dy| ≤ 224.
3. **Shift instead of divide.** `d2 / 4096` becomes `d2 >> 12`. This gives the same result because `d2` is never negative, and it avoids a 32-bit divide call.

The game's behaviour and output are unchanged.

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
static s32 sortkey[NOBJ];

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
        /* 16x16->32 multiplies (muls.w), no __mulsi3 call */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)(d2 >> 12);   /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void sort_by_y(void)
{
    u16 i;
    s16 j;

    /* precompute keys once: y * 40 + x == (y << 5) + (y << 3) + x */
    for (i = 0; i < NOBJ; i++)
    {
        s32 y = obj[i].y;
        sortkey[i] = (y << 5) + (y << 3) + obj[i].x;
        order[i] = i;
    }

    /* stable insertion sort from identity: same result as the stable bubble sort */
    for (i = 1; i < NOBJ; i++)
    {
        u8 cur = order[i];
        s32 k = sortkey[cur];
        j = i - 1;
        while (j >= 0 && sortkey[order[j]] > k)
        {
            order[j + 1] = order[j];
            j--;
        }
        order[j + 1] = cur;
    }

    for (i = 0; i < NOBJ; i++)
    {
        Obj *o = &obj[order[i]];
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