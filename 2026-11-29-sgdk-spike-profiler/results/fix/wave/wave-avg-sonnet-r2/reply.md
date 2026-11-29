The stutter comes from `spawn_wave()`. It runs once every 90 frames, and on those frames the loop jumps from about 74k to about 189k cycles. Three things make it slow on a 68000:

- **Squares:** each `dx*dx + dy*dy` is a 32×32 multiply, which compiles to a slow library call (`__mulsi3`).
- **Divisions:** each object does two 32-bit divisions, which compile to the slow `__divsi3` call.
- **Square root:** `isqrt` starts its search at bit 30 and does about 15 extra loop passes per call before it reaches real work.

Fixes, all giving exactly the same results:

1. **16-bit multiplies.** `dx` and `dy` are always within ±400, so I store them as `s16` and square with `(s32)dx * dx`. That compiles to a single `muls.w`. This also fixes line 61, the second most expensive line in the profile.
2. **16-bit division.** `(dx*4)/len` fits in 16 bits: the numerator is at most ±1600, the divisor is at least 1, and the result is at most ±1280. A `divs.w` instruction gives the same truncate-toward-zero quotient as the C code, so I use it through a small inline asm helper.
3. **`d2 / 4096` becomes `d2 >> 12`.** `d2` is never negative, so the result is identical.
4. **Cheaper `isqrt` start.** `isqrt` starts its search at bit 20, since `v` is always below 2^20. The bit-by-bit algorithm is unchanged, so the result is identical.
5. **Faster `put()`.** It now writes the tile straight to the VDP ports, using the BG_A address and plane width read once at startup. It writes the same VRAM word as `VDP_setTileMapXY`, without the per-call overhead. That call is line 23, the most expensive line in the profile.

These timing fixes are reasoned from the profile; I haven't measured them in an emulator or on hardware.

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

static u16 planeBase;
static u16 planeRowShift;   /* log2(plane width in bytes) */

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

static void init_plane(void)
{
    u16 pw = VDP_getPlaneWidth();
    planeBase = VDP_getPlaneAddress(BG_A, 0, 0);
    planeRowShift = 1;
    while (pw > 1) { pw >>= 1; planeRowShift++; }
}

static inline void put(u16 x, u16 y, char c)
{
    u16 addr = planeBase + (y << planeRowShift) + (x << 1);
    *(vu32*)VDP_CTRL_PORT = ((u32)(0x4000 | (addr & 0x3FFF)) << 16) | (addr >> 14);
    *(vu16*)VDP_DATA_PORT = TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + c - 32);
}

/* signed 32/16 -> 16 division, truncates toward zero like C (no overflow here) */
static inline s16 div16(s32 n, s16 d)
{
    __asm__ ("divs.w %2,%0" : "=d"(n) : "0"(n), "d"(d) : "cc");
    return (s16)n;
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
    s16 ppx = px, ppy = py;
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
        dx = o->x - ppx;
        dy = o->y - ppy;
        d2 = (s32)dx * dx + (s32)dy * dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static u16 isqrt(u32 v)
{
    u32 r = 0, bit = 1UL << 20;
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
        s16 len = isqrt((u32)((s32)dx * dx + (s32)dy * dy));
        if (len == 0) len = 1;
        obj[i].vx = div16((s32)dx * 4, len);
        obj[i].vy = div16((s32)dy * 4, len);
        if (obj[i].vx == 0) obj[i].vx = 1;
    }
}

int main(bool hard)
{
    init_plane();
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