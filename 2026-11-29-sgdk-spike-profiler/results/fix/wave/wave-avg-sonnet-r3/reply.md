The stutter comes from `spawn_wave()`, which runs once every 90 frames. The 68000 has no 32-bit multiply or divide instructions, so every `s32 * s32` and `s32 / s32` becomes a slow library call (`__mulsi3`, `__divsi3`). `spawn_wave()` makes 40 × (2 multiplies + 2 divides + a 32-bit `isqrt`) of them in one frame. That pushes that frame from about 74k to about 189k cycles, past the 128k budget. The same 32-bit multiply problem is also why line 61 costs about 25k cycles every frame.

The values are small enough for the 68000's native 16-bit instructions:
- **Coordinates:** `dx` and `dy` stay within ±320, so they fit in `s16`. Writing `(s32)dx * dx` lets GCC emit a single `muls.w` instead of calling `__mulsi3`.
- **Divisions in `spawn_wave`:** `dx*4` fits in 16 bits. `len` is at least `|dx|` and at least `|dy|`, so each quotient is between -4 and 4. One `divs.w` (which truncates toward zero, like C) gives exactly the same result.
- **Score:** `d2 / 4096` with `d2 >= 0` is the same as `d2 >> 12`.
- **`isqrt`:** It now uses a 16-bit result and shifts the 32-bit remainder instead of the bit mask. It computes the same floor square root for every possible `d2`, which here is always below 2^18.

The game logic and its output are unchanged.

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

/* signed 32/16 -> 16 division using the native divs.w (truncates toward zero, like C) */
static inline s16 divs16(s32 num, s16 den)
{
    __asm__ ("divs.w %2,%0" : "=d"(num) : "0"(num), "d"(den) : "cc");
    return (s16)num;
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
        d2 = (s32)dx * dx + (s32)dy * dy;   /* two muls.w instead of __mulsi3 */
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;             /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

/* floor(sqrt(v)) for v < 2^18 (d2 here is always well below that) */
static u16 isqrt(u32 v)
{
    u16 r = 0;
    u32 rem = 0;
    u16 i;
    /* classic digit-by-digit: process 2 bits per step, 9 steps cover 18 bits */
    for (i = 0; i < 9; i++)
    {
        u32 trial;
        rem = (rem << 2) | ((v >> 16) & 3);
        v <<= 2;
        r <<= 1;
        trial = ((u32)r << 1) | 1;
        if (rem >= trial) { rem -= trial; r |= 1; }
    }
    return r;
}

static void spawn_wave(void)
{
    u16 i;
    Obj *o = obj;
    for (i = 0; i < NOBJ; i++, o++)
    {
        s16 dx = px - o->x, dy = py - o->y;
        s16 len = isqrt((s32)dx * dx + (s32)dy * dy);
        if (len == 0) len = 1;
        o->vx = divs16((s32)dx * 4, len);
        o->vy = divs16((s32)dy * 4, len);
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
        if (tick % 90 == 45) spawn_wave();
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
```

**Checking the `isqrt` rewrite:** With 9 steps it handles any input below 2^18 = 262144. The largest possible `d2` is about 290² + 172² ≈ 113,700, so every input is covered. The result matches the original floor square root.

**Expected cost:** The wave frame should drop from about 189k cycles to roughly the normal ~50–75k. Ordinary frames should also lose most of the ~25k cycles spent on line 61. I haven't built this or measured it; re-running the line profile will confirm the actual numbers.