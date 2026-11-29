The stutter comes from `spawn_wave()`, which runs once every 90 ticks (about 1.5 s at 60 Hz). On that one frame it costs roughly 115,000 extra cycles. That pushes the loop to about 189,000 cycles, which is over the 128,005-cycle budget. The 68000 has no 32-bit multiply or divide instructions, so the generic 32-bit math goes through slow library helpers. The fix keeps the same results but uses the CPU's 16-bit instructions:

1. **`spawn_wave()`**
   - **Distance squared:** `dx` and `dy` always fit in 16 bits, so `dx*dx + dy*dy` now uses the hardware 16×16→32 multiply (`muls.w`) instead of the 32-bit multiply helper.
   - **Square root:** the distance squared is always below 2^18, so the root fits in 9 bits. The new `isqrt` finds it bit by bit in 9 steps, each using one `mulu.w`. It returns exactly the same rounded-down root as the old loop.
   - **Division:** `(dx*4)/len` fits in 16 bits, so it now uses a single `divs.w` instruction. That instruction rounds toward zero like C does, so the results are identical. It replaces two 32-bit division helper calls per object.
2. **`update_objs()`**
   - The same 16-bit multiply change applies to `d2`. That line was the second most expensive in the profile, at about 25,000 cycles per loop.
   - `d2 / 4096` becomes `d2 >> 12`. Since `d2` is never negative, the result is the same and the division is gone.

Game logic, random numbers, timing and drawing are all unchanged.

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

static void put(u16 x, u16 y, char c)
{
    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + c - 32), x, y);
}

/* 16x16 -> 32 signed multiply (single muls.w) */
static inline s32 smul16(s16 a, s16 b)
{
    return (s32)a * (s32)b;
}

/* signed 16-bit division using divs.w (truncates toward zero, like C) */
static inline s16 sdiv16(s16 n, s16 d)
{
    s32 r = n;
    __asm__ ("divs.w %1,%0" : "+d"(r) : "d"(d) : "cc");
    return (s16)r;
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
        d2 = smul16(dx, dx) + smul16(dy, dy);
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)(d2 >> 12);   /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

/* exact floor(sqrt(v)) for v < 2^18 (result < 512) */
static u16 isqrt(u32 v)
{
    u16 r = 0;
    u16 bit = 256;
    while (bit)
    {
        u16 t = r | bit;
        if ((u32)t * (u32)t <= v) r = t;   /* mulu.w */
        bit >>= 1;
    }
    return r;
}

static void spawn_wave(void)
{
    u16 i;
    for (i = 0; i < NOBJ; i++)
    {
        s16 dx = px - obj[i].x, dy = py - obj[i].y;
        s16 len = (s16)isqrt((u32)(smul16(dx, dx) + smul16(dy, dy)));
        if (len == 0) len = 1;
        obj[i].vx = sdiv16((s16)(dx * 4), len);
        obj[i].vy = sdiv16((s16)(dy * 4), len);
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

The value ranges these shortcuts rely on:
- Objects stay within about x 4–308 and y 12–212, and the player within x 40–294 and y 40–167.
- So |dx| < 300 and |dy| < 200, and the distance squared stays below 262,144 (2^18).
- That means `dx*4` fits in 16 bits and the square root is below 512.

I haven't built this or profiled it again. I expect the normal loop to drop by about the 25,000 cycles the `d2` line used to cost. I also expect the wave frame to stay well under the 128,005-cycle budget.