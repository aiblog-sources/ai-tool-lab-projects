The stutter has two causes. One is a steady per-frame cost. The other is a spike every 60 frames that runs to about 3 frames.

**1. The spike every 60 frames (p99 410k cycles) comes from `draw_panel`.**
It makes 13 `sprintf` calls per update. Each `%lu` or `%ld` field needs repeated 32-bit division by 10. The 68000 has no 32-bit divide, so each one is a slow libgcc call. The fields also compute `(s32)x * 1000L / 8`, which is a 32×32 multiply (another libgcc call) followed by a division.
- `x * 1000 / 8` equals `x * 125` exactly for every integer `x`, because 1000/8 is a whole number. Writing it as `(s32)(s16)x * (s16)125` lets GCC emit one `muls.w` instruction.
- A small formatter replaces `sprintf`. It gets each digit by subtracting powers of ten, so it never divides. It reproduces `%2u`, `%5ld` and `%8lu`: right-aligned, space-padded, minus sign included in the width, and wider output when a number doesn't fit.

**2. The steady cost of the distance check (25k cycles per loop) comes from `d2 = dx * dx + dy * dy`.**
Because `dx` and `dy` are `s32`, each multiply is a call to `__mulsi3`. Their values always fit in 16 bits, so declaring them `s16` and casting to `s32` makes GCC use the native 16×16→32 `muls.w`. The result is the same.
- `d2` is never negative, so `d2 / 4096` can be written as `(u32)d2 >> 12` with the same result. This avoids the sign-correction code GCC adds for signed division.

The game logic, the screen layout and every printed character are unchanged.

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

/* Format unsigned value right-aligned, space padded to 'width' (like %*lu).
   Division-free: digits by repeated subtraction. Returns end pointer. */
static char *fmt_num(char *p, u32 v, bool neg, u16 width)
{
    char tmp[12];
    u16 n = 0;
    u16 k;
    bool started = FALSE;

    if (neg) tmp[n++] = '-';
    for (k = 0; k < 10; k++)
    {
        const u32 pw = pow10tab[k];
        char d = '0';
        while (v >= pw) { v -= pw; d++; }
        if (started || d != '0' || k == 9)
        {
            tmp[n++] = d;
            started = TRUE;
        }
    }
    while (width > n) { *p++ = ' '; width--; }
    for (k = 0; k < n; k++) *p++ = tmp[k];
    return p;
}

static char *fmt_s32(char *p, s32 v, u16 width)
{
    if (v < 0) return fmt_num(p, (u32)(-v), TRUE, width);
    return fmt_num(p, (u32)v, FALSE, width);
}

static char *fmt_str(char *p, const char *s)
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
        /* 16x16->32 multiplies (muls.w) instead of __mulsi3 */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;   /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void draw_panel(void)
{
    u16 i;
    char *p;

    /* "SCORE %8lu HI %8lu" */
    p = fmt_str(line, "SCORE ");
    p = fmt_num(p, score, FALSE, 8);
    p = fmt_str(p, " HI ");
    p = fmt_num(p, hi, FALSE, 8);
    *p = 0;
    VDP_drawText(line, 1, 0);

    for (i = 0; i < 12; i++)
    {
        /* "%2u X%5ld Y%5ld" with x*1000/8 == x*125 exactly */
        s32 vx = (s32)obj[i].x * (s16)125;
        s32 vy = (s32)obj[i].y * (s16)125;
        p = fmt_num(line, i, FALSE, 2);
        *p++ = ' ';
        *p++ = 'X';
        p = fmt_s32(p, vx, 5);
        *p++ = ' ';
        *p++ = 'Y';
        p = fmt_s32(p, vy, 5);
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