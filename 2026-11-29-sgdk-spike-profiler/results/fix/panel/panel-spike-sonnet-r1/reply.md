The stutter comes from `draw_panel()`. Every 60 ticks it runs 13 `sprintf` calls, and 12 of them do 32-bit `*1000L / 8` math through libgcc. That costs about 275k cycles, more than two whole frames. I changed three things, and the screen output stays byte-for-byte the same:

1. **Replaced `sprintf` with small integer formatters.** They convert by subtracting powers of ten, so there are no 32-bit multiply or divide calls. They reproduce `%2u`, `%5ld` and `%8lu` exactly, including right-aligned padding and a minus sign for negative numbers.
2. **`x * 1000 / 8` is computed as `x * 125`.** These are always equal, because 1000/8 = 125 with no remainder, so truncation never applies. With `x` as `s16`, the compiler can use a single `muls.w` instruction.
3. **`dx*dx + dy*dy` uses 16×16→32 multiplies.** `dx` and `dy` always stay within ±330, so the products are identical. This removes 80 `__mulsi3` calls per frame, saving about 20k cycles on every frame, not just the panel frames.

A panel frame should now take about 100k cycles, under the 128k budget, and normal frames get cheaper too.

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

/* Writes v right-aligned in 'width' chars (like %*lu / %*ld), returns end pointer. */
static char *fmt_num(char *p, u32 v, u16 width, u16 neg)
{
    char tmp[10];
    u16 n = 0;
    u16 k;
    u16 total;

    for (k = 0; k < 10; k++)
    {
        const u32 pw = pow10tab[k];
        char d = '0';
        while (v >= pw) { v -= pw; d++; }
        if (n || d != '0' || k == 9) tmp[n++] = d;
    }

    total = n + (neg ? 1 : 0);
    while (total < width) { *p++ = ' '; total++; }
    if (neg) *p++ = '-';
    for (k = 0; k < n; k++) *p++ = tmp[k];
    return p;
}

static char *fmt_u32(char *p, u32 v, u16 width)
{
    return fmt_num(p, v, width, 0);
}

static char *fmt_s32(char *p, s32 v, u16 width)
{
    if (v < 0) return fmt_num(p, (u32)(-v), width, 1);
    return fmt_num(p, (u32)v, width, 0);
}

static char *fmt_str(char *p, const char *s)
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
        /* positions stay well inside s16 range, so the deltas fit in s16
           and 16x16->32 multiplies (muls.w) give the exact same result */
        dx = o->x - px;
        dy = o->y - py;
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += d2 / 4096;
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void draw_panel(void)
{
    u16 i;
    char *p;

    /* "SCORE %8lu HI %8lu" */
    p = line;
    p = fmt_str(p, "SCORE ");
    p = fmt_u32(p, score, 8);
    p = fmt_str(p, " HI ");
    p = fmt_u32(p, hi, 8);
    *p = 0;
    VDP_drawText(line, 1, 0);

    for (i = 0; i < 12; i++)
    {
        /* "%2u X%5ld Y%5ld" with x*1000/8 == x*125 exactly */
        p = line;
        p = fmt_u32(p, i, 2);
        p = fmt_str(p, " X");
        p = fmt_s32(p, (s32)obj[i].x * 125, 5);
        p = fmt_str(p, " Y");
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