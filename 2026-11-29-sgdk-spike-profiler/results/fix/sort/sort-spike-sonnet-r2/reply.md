The stutter comes from `sort_by_y()`, which runs every 30th frame. It's a bubble sort over 40 objects, so it does 780 comparisons. Each comparison computes two `(s32) y * W + x` keys, and each of those calls the slow 32-bit multiply routine (`__mulsi3`). That comes to about 260k cycles, two extra frames, every time it runs.

**Changes:**
1. **The sort:** each object's key (`y*40 + x`) is now computed once into an array, 40 multiplies in total. The largest possible key is about 9,300, so it fits in `s16`. The sort is now a stable insertion sort on those small keys. Bubble sort is also stable and both start from the same identity `order[]`, so the order is exactly the same. Objects sharing a tile are still drawn in the same order, so the screen looks identical.
2. **The distance check in `update_objs`:** `dx` and `dy` are always within ±320, so they are now `s16` and multiplied with a 16×16→32 multiply (one `muls` instruction) instead of `__mulsi3`. The result is the same, and it saves about 25k cycles on every frame. That gives the sort frame plenty of room under the 128k-cycle budget.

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
        /* 16x16->32 multiplies (single muls.w) instead of __mulsi3 */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += d2 / 4096;
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void sort_by_y(void)
{
    u16 i;
    /* compute each key once; max value ~9300 fits in s16 */
    for (i = 0; i < NOBJ; i++)
    {
        key[i] = obj[i].y * W + obj[i].x;
        order[i] = i;
    }
    /* stable insertion sort: same resulting order as the stable bubble sort */
    for (i = 1; i < NOBJ; i++)
    {
        u8 t = order[i];
        s16 k = key[t];
        u16 j = i;
        while (j > 0 && key[order[j - 1]] > k)
        {
            order[j] = order[j - 1];
            j--;
        }
        order[j] = t;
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