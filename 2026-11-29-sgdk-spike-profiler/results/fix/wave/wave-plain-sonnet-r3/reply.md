The stutter comes from `spawn_wave()`, which runs every 90 frames. On a 68000 without hardware 32-bit multiply/divide, three things in it are slow:

- **32-bit multiplies:** `dx*dx` and `dy*dy` use `s32` operands, so GCC calls the library routine `__mulsi3`.
- **32-bit divides:** `(dx*4)/len` is a 32/32 division, so GCC calls `__divsi3`. That happens twice per object.
- **Square root loop:** `isqrt()` always starts its loop from bit 30.

Across 40 objects, this work plus the normal frame's work goes over the ~128k cycles available per frame. `update_objs()` also does 80 library multiplies on every frame for the same reason.

The fix keeps every result the same and only makes the arithmetic cheaper:

- **Multiplies:** the deltas fit in 16 bits (|dx| ≤ ~320, |dy| ≤ ~224), so squaring uses one `muls.w` each.
- **Divides:** `len = isqrt(dx²+dy²)` is always at least |dx| and |dy|. So `(dx*4)/len` is always between −4 and 4, and a single `divs.w` can't overflow. `divs` rounds toward zero, the same as C division, so the results match.
- **Score update:** `d2` is never negative, so `d2/4096` can be a plain `>> 12`.
- **Square root:** `isqrt` starts from a smaller bit when the input is small. The result is the same; it just skips the useless steps.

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

/* 16x16 -> 32 signed square using a single muls.w */
static inline s32 sq16(s16 a)
{
    s32 r = a;
    __asm__ ("muls.w %0,%0" : "+d" (r) : : "cc");
    return r;
}

/* 32/16 signed divide using a single divs.w (caller guarantees no overflow) */
static inline s16 div16(s32 num, s16 den)
{
    __asm__ ("divs.w %1,%0" : "+d" (num) : "d" (den) : "cc");
    return (s16) num;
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
        u32 d2;
        put(o->x >> 3, o->y >> 3, ' ');
        o->x += o->vx;
        o->y += o->vy;
        if (o->x < 8 || o->x > W * 8 - 16) o->vx = -o->vx;
        if (o->y < 16 || o->y > H * 8 - 16) o->vy = -o->vy;
        dx = o->x - px;
        dy = o->y - py;
        d2 = (u32)(sq16(dx) + sq16(dy));   /* always >= 0 */
        if (d2 < 256) { hits++; score += 10; }
        score += d2 >> 12;                 /* == d2 / 4096 for d2 >= 0 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static u16 isqrt(u32 v)
{
    u32 r = 0, bit;
    /* same algorithm, just skip the obviously-too-large starting bits */
    if (v < (1UL << 20)) bit = 1UL << 18;
    else bit = 1UL << 30;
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
        s16 len = (s16) isqrt((u32)(sq16(dx) + sq16(dy)));
        if (len == 0) len = 1;
        /* |dx|,|dy| <= len, so quotients are in [-4,4]: no divs overflow,
           and divs truncates toward zero exactly like C division */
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

I haven't built or run this on hardware or an emulator. To confirm, check that a full run with `spawn_wave()` now fits in one frame.