The stutter comes from `sort_by_y()`, which runs every 30 ticks. It is a bubble sort that recomputes `y * W + x` as a 32-bit multiply on both sides of each of its 780 comparisons. That costs about 260k cycles on its own, so those loops take 3 frames.

The fix keeps the output exactly the same:

1. **Sort key computed once per object.** Each key is computed once into a `s16` array, using shifts instead of a multiply (`y*40 = (y<<5) + (y<<3)`). The values fit easily: about 9,500 at most.
2. **Stable insertion sort from the identity order.** Like the old bubble sort, it is stable, so objects with equal keys keep their index order. The redraw sequence is identical, and when two objects sit on the same tile, the same one is drawn last.
3. **Distance check uses 16×16 multiplies.** `dx` and `dy` are within ±320, so each square fits in 32 bits. Using 16-bit operands lets GCC emit a single `muls.w` instead of calling `__mulsi3` 80 times a frame. This frees roughly 20k cycles every loop, which leaves headroom for the sort frames.
4. **Score division becomes a shift.** `d2` is never negative, so `d2 / 4096` is exactly `d2 >> 12`.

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
        /* 16x16 -> 32 signed multiplies (muls.w), no __mulsi3 */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;   /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void sort_by_y(void)
{
    u16 i;
    s16 j;

    /* precompute keys once: y * 40 + x using shifts */
    for (i = 0; i < NOBJ; i++)
    {
        s16 y = obj[i].y;
        key[i] = (s16)((y << 5) + (y << 3) + obj[i].x);
        order[i] = i;
    }

    /* stable insertion sort (same result as the stable bubble sort) */
    for (i = 1; i < NOBJ; i++)
    {
        u8 v = order[i];
        s16 k = key[v];
        j = i - 1;
        while (j >= 0 && key[order[j]] > k)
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