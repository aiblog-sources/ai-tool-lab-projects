The stutter comes from `spawn_wave()`, which runs every 90 frames (about 1.5 s). It does 80 `s32 / s32` divisions, and each one calls libgcc's slow `__divsi3` routine because the 68000 has no 32-bit divide. The squared distances in `spawn_wave()` and `update_objs()` also call `__mulsi3`, because the differences are computed as 32-bit values. On that one frame the work runs past the frame budget, so a frame is dropped.

The values always fit in 16 bits:
- `|dx|, |dy|` stay under about 320.
- `|dx*4|` stays under about 1300.
- `len` stays under about 400.
- The quotient is at most 4, because `len >= |dx|`.

So the native `muls.w` and `divs.w` instructions give exactly the same results. Both truncate toward zero like C does. `d2` is never negative, so `d2 / 4096` becomes an equivalent right shift. The game behaves and looks exactly as before. I haven't timed this on hardware or in an emulator, so it's worth confirming the wave frame now fits.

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

/* 16x16 -> 32 signed multiply using the native muls.w (no __mulsi3 call) */
static inline s32 mul16(s16 a, s16 b)
{
    s32 r = a;
    __asm__ ("muls.w %1,%0" : "+d"(r) : "d"(b) : "cc");
    return r;
}

/* 32/16 -> 16 signed divide using native divs.w (no __divsi3 call).
   Truncates toward zero, same as C. Caller guarantees no overflow. */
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
        u32 d2;
        put(o->x >> 3, o->y >> 3, ' ');
        o->x += o->vx;
        o->y += o->vy;
        if (o->x < 8 || o->x > W * 8 - 16) o->vx = -o->vx;
        if (o->y < 16 || o->y > H * 8 - 16) o->vy = -o->vy;
        dx = o->x - px;
        dy = o->y - py;
        d2 = (u32)mul16(dx, dx) + (u32)mul16(dy, dy);
        if (d2 < 256) { hits++; score += 10; }
        score += d2 >> 12;          /* d2 >= 0, so identical to d2 / 4096 */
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
        s16 len = (s16)isqrt((u32)mul16(dx, dx) + (u32)mul16(dy, dy));
        if (len == 0) len = 1;
        /* |dx*4| < 32768 and len >= |dx|, so quotient fits easily in 16 bits */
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