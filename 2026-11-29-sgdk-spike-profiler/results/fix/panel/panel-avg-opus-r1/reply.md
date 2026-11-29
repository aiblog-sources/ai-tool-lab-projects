The stutter comes from `draw_panel()`, which runs every 60 ticks. That matches your profile: the median loop is 74k cycles, but p99/max jumps to around 410k. That single loop costs about 330k extra cycles, from two sources:

- **`sprintf` with `%lu`/`%ld`.** The 68000 has no 32-bit divide, so formatting each digit goes through slow software division routines (libgcc's `__udivsi3`/`__umodsi3`, or SGDK's equivalents).
- **`(s32)x * 1000L / 8`.** This does a 32-bit software multiply and a divide for every coordinate.

The fix keeps the same output, character for character:

1. **Hand-written number formatting.** Digits are extracted by repeatedly subtracting powers of ten, so there is no division at all. It keeps the same `%Nu` / `%Nld` behaviour: right-aligned, space-padded, a `-` sign for negatives, and widening if the number has more digits than the field.
2. **`x * 1000 / 8` becomes `x * 125`.** This is exactly equal, because 1000 is divisible by 8. With `x` as an `s16`, it compiles to a single hardware `muls.w`.
3. **The distance check uses 16×16→32 hardware multiplies.** `dx` and `dy` are only a few hundred, so `(s32)dx * dx` fits and compiles to `muls.w` instead of a `__mulsi3` call. `d2` is never negative, so `d2 / 4096` becomes `d2 >> 12` with the same result. This is a per-frame saving that adds headroom; it was not causing the spikes.

All game logic, ordering and screen output are unchanged. The panel still redraws in full on the same frames.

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
static char line[40];

static const u32 pow10tab[10] =
{
    1000000000UL, 100000000UL, 10000000UL, 1000000UL, 100000UL,
    10000UL, 1000UL, 100UL, 10UL, 1UL
};

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

static void put(u16 x, u16 y, char c)
{
    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + c - 32), x, y);
}

/* Division-free equivalent of printf "%*lu" / "%*ld":
   right-aligned, space padded to 'width', '-' prefix if neg.
   Returns pointer past the last written char (no terminator). */
static char *fmt_num(char *p, u32 v, u16 neg, u16 width)
{
    char digits[10];
    u16 nd = 0;
    u16 k;
    u16 len;

    for (k = 0; k < 10; k++)
    {
        const u32 pw = pow10tab[k];
        char d = '0';
        while (v >= pw) { v -= pw; d++; }
        if (nd || d != '0' || k == 9) digits[nd++] = d;
    }

    len = nd + (neg ? 1 : 0);
    while (len < width) { *p++ = ' '; len++; }
    if (neg) *p++ = '-';
    for (k = 0; k < nd; k++) *p++ = digits[k];
    return p;
}

static char *fmt_s32(char *p, s32 v, u16 width)
{
    if (v < 0) return fmt_num(p, (u32)(-v), 1, width);
    return fmt_num(p, (u32)v, 0, width);
}

static char *put_str(char *p, const char *s)
{
    while (*s) *p++ = *s++;
    return p;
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
    const s16 ppx = px;
    const s16 ppy = py;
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
        /* 16x16->32 hardware multiplies (muls.w) */
        d2 = (s32)dx * dx + (s32)dy * dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)(d2 >> 12);   /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void draw_panel(void)
{
    u16 i;
    char *p;

    /* "SCORE %8lu HI %8lu" */
    p = line;
    p = put_str(p, "SCORE ");
    p = fmt_num(p, score, 0, 8);
    p = put_str(p, " HI ");
    p = fmt_num(p, hi, 0, 8);
    *p = 0;
    VDP_drawText(line, 1, 0);

    for (i = 0; i < 12; i++)
    {
        /* "%2u X%5ld Y%5ld" with x*1000/8 == x*125 exactly */
        p = line;
        p = fmt_num(p, i, 0, 2);
        *p++ = ' ';
        *p++ = 'X';
        p = fmt_s32(p, (s32)obj[i].x * 125, 5);
        *p++ = ' ';
        *p++ = 'Y';
        p = fmt_s32(p, (s32)obj[i].y * 125, 5);
        *p = 0;
        VDP_drawText(line, 22, 2 + i);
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
        if (tick % 60 == 0) draw_panel();
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
```