The spike comes from `sort_by_y()`, which runs once every 30 loops. It does a bubble sort with about 780 comparisons. Each comparison recomputes two `y*W + x` keys as 32-bit values (`s32`) and reads every field through `order[]` again. That costs about 260k cycles on its own, and adding it to the normal ~75k loop pushes that loop past three frames.

The fix:

1. **Sort keys are computed once per object (40 times instead of about 1,560 times).** Positions are always kept in range: x is about 4–307 and y about 12–211. So `y*40 + x` is at most about 8,750 and fits in an `s16`, and the compiler can use shifts or `muls.w` instead of a `__mulsi3` call.
2. **Insertion sort replaces the bubble sort.** It works on a small local array of keys. Both sorts are *stable*, so the final `order[]` is exactly the same as before. The draw order is unchanged, so the screen looks the same, including which letter wins when two share a cell.
3. **The distance check now uses 16-bit multiplies.** `dx` and `dy` stay within about ±320, so `dx*dx` and `dy*dy` each fit a 16×16→32 multiply. Before, they were `s32` multiplies done through `__mulsi3`, called 80 times per loop. The sum still fits in `s32`, so `d2`, `hits` and `score` come out identical. This also takes about 20k cycles off every loop, which leaves room for the sort loop.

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
        /* 16x16->32 multiplies (muls.w) instead of __mulsi3; same result */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += d2 / 4096;
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void sort_by_y(void)
{
    s16 key[NOBJ];
    u16 i;

    /* compute each key once: y*W + x (fits easily in s16 for on-screen objects) */
    for (i = 0; i < NOBJ; i++)
    {
        s16 y = obj[i].y;
        key[i] = (s16)((y << 5) + (y << 3) + obj[i].x);
        order[i] = i;
    }

    /* stable insertion sort -> identical order to the original stable bubble sort */
    for (i = 1; i < NOBJ; i++)
    {
        s16 k = key[i];
        u8 id = order[i];
        s16 j = i - 1;
        while (j >= 0 && key[j] > k)
        {
            key[j + 1] = key[j];
            order[j + 1] = order[j];
            j--;
        }
        key[j + 1] = k;
        order[j + 1] = id;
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