The stutter comes from `sort_by_y()`, which runs every 30 frames. It is a bubble sort over 40 objects, which means 780 comparisons. Each comparison recomputes two `y * W + x` keys as 32-bit multiplies. The 68000 has no 32×32 multiply instruction, so each one becomes a library call. That adds up to several hundred thousand cycles, but one NTSC frame only has about 128k. So that frame runs long and the previous picture is shown twice.

The fix keeps the behaviour and the picture exactly the same:

1. **The sort key is computed once per object, not inside the inner loop.** The key `y*W + x` stays below about 8,800 (y ≤ ~212, x ≤ ~308), so it fits in a `u16`. It is computed with a 16-bit multiply.
2. **The bubble sort is replaced by an insertion sort.** Both are stable with a strict `>` comparison, so they give the same `order[]`, including ties. The draw order is therefore unchanged. This matters because when two characters share a tile, the one drawn last is the one you see.
3. **The distance check in `update_objs` uses a 16-bit signed multiply (`muls.w`)** instead of 32-bit multiply calls. The values are small enough that the result is identical. `d2` is never negative, so `d2 >> 12` gives the same result as `d2 / 4096`.

Everything that writes to the screen still happens in the same order with the same values.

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
static u16 key[NOBJ];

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
        /* 16x16->32 signed multiplies (muls.w), same result as the s32 version */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;   /* d2 >= 0, identical to d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void sort_by_y(void)
{
    u16 i;

    /* precompute keys once: y*W + x fits easily in u16 for on-screen objects */
    for (i = 0; i < NOBJ; i++)
    {
        key[i] = (u16)((u16)obj[i].y * W + (u16)obj[i].x);
        order[i] = i;
    }

    /* stable insertion sort -> same permutation as the original stable bubble sort */
    for (i = 1; i < NOBJ; i++)
    {
        u8 cur = order[i];
        u16 k = key[cur];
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