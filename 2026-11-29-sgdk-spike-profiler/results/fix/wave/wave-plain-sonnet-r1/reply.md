The stutter comes from `spawn_wave()`, which runs every 90 frames (1.5 s). For each of the 40 objects it does two 32-bit multiplies, an `isqrt`, and two **32-bit divisions**. The 68000 has no 32-bit multiply or divide instruction, so GCC calls the software routines `__mulsi3` and `__divsi3`. Those 80 divisions plus 80 multiplies, added to a normal frame, push past the ~128k cycles available per NTSC frame. `update_objs()` also makes 80 `__mulsi3` calls every frame, which keeps the normal frame cost high.

All the values involved are small, so the hardware 16-bit instructions give exactly the same results:
- Positions stay within about −8..330, so `dx` and `dy` fit in `s16`. That means `dx*dx` can use `muls.w` (16×16→32). The largest `d2` is about 162k, which fits in 32 bits.
- In `spawn_wave`, `dx*4` is at most about ±1320 and `len` at most about 400. `len` is never smaller than `|dx|` or `|dy|` (or it is forced to 1 when both are 0), so the quotient is between −4 and 4. That fits `divs.w`, which truncates toward zero just like C division.
- `isqrt` now starts its loop at bit 18 instead of 30, because `d2` is always below 2¹⁸. The result is the same; it just skips some pointless iterations.

Game logic, timing and output are unchanged.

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

/* 16x16 -> 32 signed multiply using the 68000 MULS.W instruction
   (avoids the slow libgcc __mulsi3 call). */
static inline s32 muls16(s16 a, s16 b)
{
    s32 r = a;
    __asm__ ("muls.w %1,%0" : "+d" (r) : "d" (b) : "cc");
    return r;
}

/* 32 / 16 -> 16 signed divide using the 68000 DIVS.W instruction
   (avoids the very slow libgcc __divsi3 call). Truncates toward zero,
   same as C. Caller guarantees the quotient fits in 16 bits. */
static inline s16 divs16(s32 a, s16 b)
{
    __asm__ ("divs.w %1,%0" : "+d" (a) : "d" (b) : "cc");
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
        d2 = muls16(dx, dx) + muls16(dy, dy);
        if (d2 < 256) { hits++; score += 10; }
        score += d2 / 4096;
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static u16 isqrt(u32 v)
{
    u32 r = 0, bit = 1UL << 18;   /* v is always < 2^18 here */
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
        s16 len = (s16)isqrt((u32)(muls16(dx, dx) + muls16(dy, dy)));
        if (len == 0) len = 1;
        obj[i].vx = divs16((s32)dx * 4, len);
        obj[i].vy = divs16((s32)dy * 4, len);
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