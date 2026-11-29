The stutter comes from `draw_panel()`, which runs once every 60 ticks. In that loop, 13 `sprintf` calls cost about 300k cycles, more than two whole frames. I replaced them with a small formatter that builds the same strings without any 32-bit division. I also made the per-object distance multiply cheaper so the panel frame has more room. I haven't built this or run it through sgdkspikes; the cycle counts below are estimates from your report.

**Changes:**

1. **Number formatting (lines 72 and 76).** SGDK's `sprintf` is slow for `%ld`/`%lu`, and `(s32)x * 1000L / 8` also calls the library's 32-bit divide. `fmt_num` turns a number into digits by subtracting powers of ten, which costs a few hundred cycles. It right-aligns and pads with spaces just like `%2u`, `%5ld` and `%8lu`, and handles negative numbers. Since 1000 divides evenly by 8, `x * 1000 / 8` is always exactly `x * 125`, so the same numbers come out.
2. **Distance check (line 62).** `dx` and `dy` are small, so I keep them as 16-bit values. The 68000's own 16×16 multiply then replaces about 80 library `__mulsi3` calls per loop, saving roughly 23k cycles in every loop. `d2` is never negative, so `d2 / 4096` becomes `d2 >> 12`, which gives the same result.

Estimated cost: the panel loop drops from about 415k cycles to roughly 100k, under the 128k budget. Normal loops drop from about 74k to about 50k. The screen output and game behavior should be unchanged.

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

/* Right-aligned decimal formatting, space padded to 'width' (like %Nu / %Nld).
   Uses repeated subtraction instead of 32-bit division. Returns end pointer. */
static char *fmt_num(char *p, u32 v, bool neg, u16 width)
{
    char tmp[11];
    u16 n = 0;
    u16 k;
    u16 total;
    bool started = FALSE;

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

    total = n + (neg ? 1 : 0);
    while (total < width) { *p++ = ' '; total++; }
    if (neg) *p++ = '-';
    for (k = 0; k < n; k++) *p++ = tmp[k];
    return p;
}

static char *fmt_s32(char *p, s32 v, u16 width)
{
    if (v < 0) return fmt_num(p, (u32)0 - (u32)v, TRUE, width);
    return fmt_num(p, (u32)v, FALSE, width);
}

static char *put_str(char *p, const char *s)
{
    while (*s) *p++ = *s++;
    return p;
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
        /* 16x16->32 multiplies (muls.w) instead of __mulsi3 */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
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
    p = fmt_num(p, score, FALSE, 8);
    p = put_str(p, " HI ");
    p = fmt_num(p, hi, FALSE, 8);
    *p = 0;
    VDP_drawText(line, 1, 0);

    for (i = 0; i < 12; i++)
    {
        /* "%2u X%5ld Y%5ld" with x*1000/8 == x*125 exactly */
        p = line;
        p = fmt_num(p, i, FALSE, 2);
        p = put_str(p, " X");
        p = fmt_s32(p, (s32)obj[i].x * 125, 5);
        p = put_str(p, " Y");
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