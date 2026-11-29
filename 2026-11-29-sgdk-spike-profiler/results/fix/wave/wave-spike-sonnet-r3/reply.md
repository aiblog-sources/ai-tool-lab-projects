The stutter comes from `spawn_wave()`, which runs every 90 frames. It calls the slow 32-bit library helpers `__mulsi3` (80 calls) and `__divsi3` (80 calls) for every object. `update_objs()` also makes 80 `__mulsi3` calls every frame, so the spike lands on a loop that is already 58% full.

All the values involved are small enough for the 68000's own 16-bit `muls.w` / `divs.w` instructions, which give exactly the same results:
- `|dx|` and `|dy|` stay within about ±320, so they fit in 16 bits.
- `dx*dx + dy*dy` is at most about 205,000 (under 2^18).
- `len` is at most about 453 and always positive.
- `dx*4` is within about ±1,300, and each quotient is within ±4.

Changes:
1. **Hardware multiply.** Every `dx*dx + dy*dy` now uses `muls.w` instead of `__mulsi3`, in both `update_objs()` and `spawn_wave()`.
2. **Hardware divide.** `(dx*4)/len` uses `divs.w`. It truncates toward zero, the same as C division.
3. **Shorter square root.** `isqrt` starts from the smallest power of four above the largest possible input (2^18) instead of 2^30. It still checks larger inputs, and the result is the same.
4. **Shift instead of divide.** `d2 / 4096` becomes `d2 >> 12`. This is the same because `d2` is never negative.

The game's behaviour and visuals are unchanged. I haven't rebuilt it or re-run sgdkspikes. From the per-line costs in your report, the wave loop should drop from about 148% of a frame to well under 100%, and normal loops should also get cheaper.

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

/* 16x16 -> 32 signed multiply using the 68000 muls.w instruction */
static inline s32 mul16(s16 a, s16 b)
{
    s32 r = a;
    __asm__ ("muls.w %1,%0" : "+d"(r) : "dmi"(b) : "cc");
    return r;
}

/* 32/16 -> 16 signed divide (truncates toward zero, like C) using divs.w.
   Caller guarantees the quotient fits in 16 bits and b != 0. */
static inline s16 div32by16(s32 a, s16 b)
{
    __asm__ ("divs.w %1,%0" : "+d"(a) : "dmi"(b) : "cc");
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
        score += d2 >> 12;          /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static u16 isqrt(u32 v)
{
    u32 r = 0;
    /* inputs here are < 2^18; start lower to skip useless iterations,
       fall back to full range for safety (result is identical) */
    u32 bit = (v >= (1UL << 18)) ? (1UL << 30) : (1UL << 18);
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
        obj[i].vx = div32by16((s32)dx * 4, len);
        obj[i].vy = div32by16((s32)dy * 4, len);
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