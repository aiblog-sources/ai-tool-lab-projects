The stutter comes from `sort_by_y()`, which runs every 30 frames (`tick % 30 == 7`). It has two costs:

- **Sorting work:** it is a bubble sort over 40 objects, so it makes about 780 comparisons.
- **Slow multiplies:** each comparison rebuilds two keys using 32-bit multiplies (`(s32)y * W`). The 68000 has no 32×32 multiply instruction, so each one becomes a slow `__mulsi3` library call.

Together that adds about 290k cycles to one loop, which is more than two frames.

Changes:

1. **Compute each key once.** `y * 40 + x` always fits in 16 bits: y stays roughly between 12 and 211 and x between 4 and 307, so the key is under 9,000. It is now computed once per object (40 times instead of about 1,560).
2. **Insertion sort instead of bubble sort.** Both are *stable*, meaning objects with equal keys keep their original order. So the final `order[]` is identical, and the tiles are drawn in the same order. That matters when two objects land on the same tile, because the last one drawn is the one you see.
3. **Cheaper distance math in `update_objs`.** This runs every frame. `dx` and `dy` are small, so `(s32)dx * dx` can use the 68000's native 16×16→32 `muls.w` instead of `__mulsi3`. `d2` is never negative, so `d2 / 4096` gives the same result as `d2 >> 12`. This makes every frame cheaper and leaves headroom for the sort frames.

The game logic and screen output are unchanged.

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
static s16 key[NOBJ];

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
        /* 16x16->32 multiplies (muls.w), no __mulsi3 */
        d2 = (s32)dx * dx + (s32)dy * dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;   /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void sort_by_y(void)
{
    u16 i;

    /* key = y * W + x fits in 16 bits (positions stay on screen) */
    for (i = 0; i < NOBJ; i++)
    {
        key[i] = (s16)(obj[i].y * W + obj[i].x);
        order[i] = i;
    }

    /* stable insertion sort: same result as the original bubble sort */
    for (i = 1; i < NOBJ; i++)
    {
        u8 cur = order[i];
        s16 k = key[cur];
        s16 j = i - 1;
        while (j >= 0 && key[order[j]] > k)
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