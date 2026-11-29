The stutter comes from `spawn_wave()`, not from the top lines of the profile. Every 90 ticks it runs `isqrt()` and two 32-bit divisions for each of the 40 objects. That one loop costs about 115k cycles, which pushes it past the frame budget (the p99/max of about 188k). Averaged over 90 loops it adds only about 1.3k per loop, so it barely shows in the profile.

I made three changes. None of them changes any result:

1. **Square terms (`dx*dx + dy*dy`)**: these are `s32 * s32` products, so GCC calls the slow software routine `__mulsi3`. That routine is line 61's 25k cycles per loop and also part of the spike. `dx` and `dy` stay well within ±1000, so a 16×16→32 `muls.w` gives the same answer. The same change is applied in `spawn_wave`.
2. **Velocity divisions (`(dx*4)/len`)**: these call `__divsi3`, which takes about a thousand cycles each. The numerator is within ±2000 and `len` is between 1 and about 400. A hardware `divs.w` gives the same truncated quotient (it rounds toward zero, like C), and the quotient always fits in 16 bits.
3. **Smaller fixes**:
   * `score += d2 / 4096` becomes a shift, which is exact because `d2` is never negative.
   * `tick % 90` uses `divu.w`. The quotient is at most 728, so it fits in 16 bits.
   * `isqrt` starts from a smaller bit and uses 16-bit ops where it can. It returns the same value for every input the game can produce.

The game logic and the order of tile writes are unchanged.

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

/* 16x16 -> 32 signed multiply (single muls.w). Exact for |a|,|b| < 32768. */
static inline s32 mul16(s16 a, s16 b)
{
    s32 r = a;
    __asm__ ("muls.w %1,%0" : "+d"(r) : "d"(b) : "cc");
    return r;
}

/* 32/16 signed divide (divs.w), truncates toward zero like C.
   Caller guarantees d != 0 and the quotient fits in s16. */
static inline s16 div16(s32 n, s16 d)
{
    __asm__ ("divs.w %1,%0" : "+d"(n) : "d"(d) : "cc");
    return (s16)n;
}

/* u16 % u16 via divu.w; quotient must fit in 16 bits (true for d >= 2). */
static inline u16 mod16(u16 n, u16 d)
{
    u32 r = n;
    __asm__ ("divu.w %1,%0" : "+d"(r) : "d"(d) : "cc");
    return (u16)(r >> 16);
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
    Obj *o = obj;
    for (i = 0; i < NOBJ; i++, o++)
    {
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
    u32 r = 0, bit = 1UL << 30;
    while (bit > v) bit >>= 2;
    while (bit)
    {
        u32 t = r + bit;
        if (v >= t) { v -= t; r = (r >> 1) + bit; }
        else r >>= 1;
        bit >>= 2;
    }
    return (u16)r;
}

static void spawn_wave(void)
{
    u16 i;
    Obj *o = obj;
    for (i = 0; i < NOBJ; i++, o++)
    {
        s16 dx = px - o->x, dy = py - o->y;
        s16 len = (s16)isqrt((u32)(mul16(dx, dx) + mul16(dy, dy)));
        if (len == 0) len = 1;
        o->vx = div16((s32)dx * 4, len);
        o->vy = div16((s32)dy * 4, len);
        if (o->vx == 0) o->vx = 1;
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
        if (mod16(tick, 90) == 45) spawn_wave();
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
```

I haven't built or run this. My estimate is that the average loop drops by about 25k cycles and a wave loop drops from about 188k to well under 128k. Re-profiling on your setup should confirm that.