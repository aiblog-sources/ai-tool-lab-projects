The stutter comes from `spawn_wave()`, which runs every 90 frames. It also makes worse a cost that every loop already pays.

**What causes it**

- **32-bit multiplies through a library call.** `dx * dx + dy * dy` is done on `s32` values, so GCC calls the software routine `__mulsi3` for each multiply. That is 80 calls on line 61 in every loop (~25k cycles), plus 80 more in `spawn_wave` (line 87).
- **32-bit divides through a library call.** `(dx * 4) / len` uses `__divsi3`, 80 calls in `spawn_wave` (~53k cycles).

**Why the hardware instructions give the same results**

All the operands are small:

- `|dx|` and `|dy|` are at most about 320, so each one fits in 16 bits.
- `dx*dx + dy*dy` is at most about 153k. It needs 32 bits, which is exactly what the 68000's `muls.w` returns (16×16→32), in about 70 cycles.
- In the divide, `len` is at most about 390 and the quotient is at most 1280. Both fit the 68000's `divs.w` (32/16→16), which takes about 160 cycles.
- `divs.w` rounds toward zero, the same as C division, so the velocities do not change.

**Expected cost**

- Normal loops drop from about 74k cycles to about 52k.
- The spawn frame drops from about 190k to about 52k + 13k (divides) + about 30k (`isqrt`, which only uses native shifts and compares). That is about 95k, well under the 128k budget.

Nothing in the game's behaviour or graphics changes. I have not built this or measured it again with sgdkspikes. Re-running the profiler would confirm the new loop times.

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
   (instead of the __mulsi3 library call). */
static inline s32 muls16(s16 a, s16 b)
{
    s32 r = a;
    __asm__ ("muls.w %1,%0" : "+d" (r) : "dm" (b) : "cc");
    return r;
}

/* 32/16 -> 16 signed divide using DIVS.W (truncates toward zero, like C).
   Caller guarantees the quotient fits in s16. */
static inline s16 divs16(s32 n, s16 d)
{
    __asm__ ("divs.w %1,%0" : "+d" (n) : "dm" (d) : "cc");
    return (s16)n;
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