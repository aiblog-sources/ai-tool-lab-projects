The stutter comes from `spawn_wave()`, not from the lines at the top of the profile. It runs once every 90 frames (`tick % 90 == 45`), so it barely shows in the per-loop average. On that one frame it adds about 115k cycles, which pushes the loop to about 189k (the p99/max) and makes it miss vblank.

The main costs, all from 32-bit arithmetic that the 68000 has no instruction for, so GCC calls library routines:

1. **`spawn_wave`**: 80 calls to the 32-bit signed divide routine (`__divsi3`), 80 calls to the 32-bit multiply routine (`__mulsi3`), and 40 calls to `isqrt`. The values never need 32 bits:
   - `|dx| ≤ ~300`, so a 16×16→32 multiply (`muls.w`) is exact.
   - The quotient `dx*4/len` is always within ±4, so the hardware 32/16 divide (`divs.w`) gives the same result as the C code. Both truncate toward zero.
2. **`update_objs`, line 61** (25k cycles per loop): `dx*dx + dy*dy` with `s32` operands calls `__mulsi3` 80 times every frame. Declaring `dx`/`dy` as `s16` and casting one operand to `s32` lets GCC emit a single `muls.w` for each.
3. **Line 63**: `d2` is never negative, so `d2 / 4096` equals `d2 >> 12`. The shift avoids the signed-division fix-up code.

None of this changes behaviour: every value is computed exactly as before, just with the native 16-bit instructions. This should bring the median frame down noticeably and keep the wave frame well under the 128k-cycle budget.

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

/* 32/16 signed hardware divide (divs.w). Truncates toward zero like C.
   Caller guarantees the quotient fits in s16. */
static inline s16 divs16(s32 n, s16 d)
{
    __asm__ ("divs.w %1,%0" : "+d"(n) : "d"(d) : "cc");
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
        d2 = (s32)dx * dx + (s32)dy * dy;   /* muls.w, 16x16->32 */
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)(d2 >> 12);           /* d2 >= 0, same as d2 / 4096 */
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
        s16 len = (s16)isqrt((u32)((s32)dx * dx + (s32)dy * dy));
        if (len == 0) len = 1;
        /* |dx*4/len| <= 4, so the quotient always fits divs.w */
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

To confirm the fix, profile it again and check the p99/max per loop. If you want more headroom, the next target is `put()`, which costs about 29k cycles per loop for 82 calls to `VDP_setTileMapXY`. Batching those writes, or writing to the VDP ports directly, would cut most of that.