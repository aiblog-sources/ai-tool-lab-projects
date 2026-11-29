The stutter comes from `spawn_wave()`, which runs once every 90 frames. That loop pays for 40 square roots, 80 calls to `__mulsi3` and 80 calls to `__divsi3`. Together they add about 115k cycles on top of a loop that already uses about 74k.

The changes below give the same results with much cheaper operations:

1. **Squares use the 68000's `muls.w` instruction.** All the deltas fit in 16 bits (|dx| ≤ about 310, |dy| ≤ about 200). Their squares and the sum still fit in 32 bits. So one hardware multiply per square replaces each `__mulsi3` call. This affects both `spawn_wave()` and `update_objs()`, which also lowers the normal per-loop cost by about 25k cycles.
2. **The divisions are gone.** `len = isqrt(dx²+dy²)` is always ≥ |dx| and ≥ |dy|. So `(dx*4)/len` can only be −4 to 4. The magnitude of the truncated quotient equals the number of k in 1..4 with `k*len ≤ 4*|dx|`. That needs only 4 compares and adds, and gives exactly what C's truncating division gives, sign included.
3. **`d2 / 4096` becomes `>> 12`.** This is safe because `d2` is never negative.

`isqrt` is unchanged. The spike loop should now drop from about 190k to about 70–80k cycles, which is under one frame, and normal loops fall to about 50k. The game's behaviour and graphics are bit-for-bit the same.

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

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

/* 16x16 -> 32 signed multiply using the 68000 muls.w instruction */
static inline s32 sq16(s16 a)
{
    s32 r = a;
    __asm__ ("muls.w %1,%0" : "+d"(r) : "d"(a));
    return r;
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
        d2 = sq16(dx) + sq16(dy);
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
        if (v >= r + bit) { v -= r + bit; r = (r >> 1) + bit; }
        else r >>= 1;
        bit >>= 2;
    }
    return (u16)r;
}

/* Exact (d * 4) / len with C truncation, given |d| <= len (result in -4..4). */
static inline s16 dir4(s16 d, u16 len)
{
    u16 a = (d < 0) ? (u16)(-d) : (u16)d;
    u16 n = a << 2;
    u16 acc = len;
    s16 q = 0;
    u16 k;
    for (k = 0; k < 4; k++)
    {
        if (acc > n) break;
        q++;
        acc += len;
    }
    return (d < 0) ? -q : q;
}

static void spawn_wave(void)
{
    u16 i;
    for (i = 0; i < NOBJ; i++)
    {
        s16 dx = px - obj[i].x, dy = py - obj[i].y;
        u16 len = isqrt((u32)(sq16(dx) + sq16(dy)));
        if (len == 0) len = 1;
        obj[i].vx = dir4(dx, len);
        obj[i].vy = dir4(dy, len);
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