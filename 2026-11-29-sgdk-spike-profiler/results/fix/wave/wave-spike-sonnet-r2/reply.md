The late loops are the frames where `spawn_wave()` runs (`tick % 90 == 45`, about every 1.5 s). On those frames it adds about 115k cycles on top of a 74k-cycle baseline, which goes over the 128k budget. That extra cost comes from:

- **`__mulsi3` x80** for `dx*dx + dy*dy` (line 87). The 68000 has no 32×32 multiply, so GCC calls a slow library routine because the operands are `s32`.
- **`__divsi3` x80** for `(dx*4)/len` (lines 89–90). This is the same problem for division.
- The **`isqrt` loop** itself, about 32k cycles.

The same `__mulsi3` x80 also runs on every frame in `update_objs` (line 61), at about 25k cycles per loop.

**Fixes (results stay bit-identical):**

1. **Multiplies:** `dx` and `dy` always fit in 16 bits, because positions stay roughly in 0..330. So each square can use the native `muls.w` (16×16→32). This replaces about 600 cycles per call with about 70, in both `update_objs` and `spawn_wave`.
2. **Divides:** `|dx*4| < 32768` and `len >= 1`. Also, `len = floor(sqrt(dx²+dy²)) >= |dx|`, so the quotient is at most ±4 and `divs.w` cannot overflow. `divs.w` truncates toward zero, the same as C. This replaces about 330 cycles per call with about 160.
3. **`d2 / 4096` becomes `d2 >> 12`:** `d2` is a sum of squares, so it is never negative and the two give the same result.
4. **`isqrt` start value:** `v` is always below 2^18. So the search can start at `1 << 16` when `v < (1 << 18)`, which skips the empty iterations from `1 << 30`. A fallback keeps it exact for any input.

Estimated cost: a normal loop drops to about 47k cycles, and a spawn loop to about 95k. Both are under the 128k budget, with margin.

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

/* 16x16 -> 32 signed multiply using the native muls.w (avoids __mulsi3). */
static inline s32 mul16(s16 a, s16 b)
{
    s32 r = a;
    __asm__ ("muls.w %1,%0" : "+d"(r) : "d"(b) : "cc");
    return r;
}

/* 32/16 -> 16 signed divide using the native divs.w (avoids __divsi3).
   Caller guarantees the quotient fits in 16 bits and b != 0. Truncates toward zero like C. */
static inline s16 div16(s32 a, s16 b)
{
    __asm__ ("divs.w %1,%0" : "+d"(a) : "d"(b) : "cc");
    return (s16)a;
}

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
        d2 = mul16(dx, dx) + mul16(dy, dy);
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;          /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static u16 isqrt(u32 v)
{
    u32 r = 0, bit;
    /* Skip the empty high iterations: distances here are always < 2^18. */
    bit = (v < (1UL << 18)) ? (1UL << 16) : (1UL << 30);
    while (bit > v) bit >>= 2;
    while (bit)
    {
        if (v >= r + bit) { v -= r + bit; r = (r >> 1) + bit; }
        else r >>= 1;
        bit >>= 2;
    }
    return (u16)r;
}

static void spawn_wave(void)
{
    u16 i;
    for (i = 0; i < NOBJ; i++)
    {
        s16 dx = px - obj[i].x, dy = py - obj[i].y;
        s16 len = isqrt((u32)(mul16(dx, dx) + mul16(dy, dy)));
        if (len == 0) len = 1;
        /* len >= |dx|,|dy| so quotients are within [-4,4]: safe for divs.w */
        obj[i].vx = div16((s32)dx * 4, len);
        obj[i].vy = div16((s32)dy * 4, len);
        if (obj[i].vx == 0) obj[i].vx = 1;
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
        if (tick % 90 == 45) spawn_wave();
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
```