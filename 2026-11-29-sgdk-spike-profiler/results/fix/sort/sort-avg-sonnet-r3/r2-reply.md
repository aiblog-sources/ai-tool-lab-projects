The spikes come from the frames where `sort_by_y()` runs. That happens on `tick % 30 == 7`, once every 30 loops, which matches 39 drops in 1,160 loops. Those loops cost about 73k cycles more than a normal loop. The median loop is also expensive for two reasons:

1. **`d2 = dx*dx + dy*dy` (line 64, 25k cycles per loop).** `dx` and `dy` are `s32`, so GCC calls the library routine `__mulsi3` for each square, 80 times per loop. Both values fit in 16 bits, so making them `s16` lets the 68000 use a single `muls.w` per square. The result is the same.
2. **`score += d2 / 4096` (line 66).** A signed 32-bit divide adds a rounding fix-up. `d2` is never negative, so it can be unsigned and `>> 12` gives the same result.
3. **The sort.** It sorted an index array and read keys through it (`skey[order[j]]`), comparing 32-bit values on every step. Now the keys themselves are kept in sorted order, with the object index in their low 6 bits. The inner loop just shifts adjacent values in one array.
   - Each key is still `(y*W + x) << 6 | i`. The keys are unique, so the sorted order is exactly the same as before.
   - Each sort starts from the previous sorted order, as your version did.
   - `y*W + x` is worked out in 16 bits because it fits, which avoids another 32-bit multiply.

The objects are still drawn in the same order every frame, so the tilemap shows the same thing frame for frame.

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
/* Sorted keys: ((y*W + x) << 6) | index. Kept in last frame's sorted order. */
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
    }
    for (i = 0; i < NOBJ; i++) skey[i] = i;   /* identity order */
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
    const s16 cpx = px, cpy = py;
    for (i = 0; i < NOBJ; i++)
    {
        Obj *o = &obj[i];
        s16 dx, dy;
        u32 d2;
        put(o->x >> 3, o->y >> 3, ' ');
        o->x += o->vx;
        o->y += o->vy;
        if (o->x < 8 || o->x > W * 8 - 16) o->vx = -o->vx;
        if (o->y < 16 || o->y > H * 8 - 16) o->vy = -o->vy;
        dx = o->x - cpx;
        dy = o->y - cpy;
        /* 16x16->32 multiplies (muls.w) instead of __mulsi3 */
        d2 = (u32)((s32)dx * (s32)dx) + (u32)((s32)dy * (s32)dy);
        if (d2 < 256) { hits++; score += 10; }
        score += d2 >> 12;          /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void sort_by_y(void)
{
    u16 i;

    /* Rebuild keys in last sorted order (nearly sorted now).
       Key = ((y*W + x) << 6) | index : unique, so the result equals a
       stable sort by (y*W + x) from identity order. */
    for (i = 0; i < NOBJ; i++)
    {
        u16 idx = (u16)(skey[i] & 63);
        const Obj *o = &obj[idx];
        u16 k = (u16)((u16)o->y * W + (u16)o->x);   /* fits in 16 bits */
        skey[i] = ((u32)k << 6) | idx;
    }

    /* Insertion sort directly on the key array */
    for (i = 1; i < NOBJ; i++)
    {
        u32 k = skey[i];
        u32 *p = &skey[i];
        if (p[-1] <= k) continue;
        do
        {
            *p = p[-1];
            p--;
        } while (p > skey && p[-1] > k);
        *p = k;
    }

    for (i = 0; i < NOBJ; i++)
    {
        const Obj *o = &obj[skey[i] & 63];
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