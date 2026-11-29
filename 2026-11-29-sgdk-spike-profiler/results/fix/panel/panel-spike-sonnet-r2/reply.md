The stutter comes from `draw_panel()`, which runs once every 60 ticks. The game loop normally uses about 74k cycles, but that one loop costs about 340k more and stretches to 4 frames. Most of the cost is `sprintf` doing 32-bit math through library routines on a 68000 that has no 32-bit divide. The 13 `VDP_drawText` calls add another ~42k. I haven't built or run this version, so I have no new sgdkspikes report for it.

Changes:

1. **Panel text formatting.** The numbers are now built by hand instead of with `sprintf`:
   - Digits come from subtracting powers of ten, with no division.
   - `x * 1000 / 8` is computed as `x * 125`, which gives exactly the same integer.
   - The field widths, right-alignment and minus-sign handling of `%2u`, `%5ld` and `%8lu` are reproduced.
2. **Panel output.** The finished line goes straight to the VDP data port, with interrupts off for each line. It uses the same tile attribute as `VDP_drawText` and `put()` (PAL0, font tiles, low priority).
   - Lines are cut off at the plane edge.
   - The panel is still drawn whole in the same frame (`tick % 60 == 0`), so it shows the same values at the same moment as before.
3. **Distance check.** `dx` and `dy` always fit in 16 bits, so the products now use the hardware `muls.w` instead of `__mulsi3`. That was about 25k cycles per loop. The results are identical.
4. **Score.** `d2 / 4096` became `d2 >> 12`, which gives the same result because `d2` is never negative.

Expected result:
- **Normal loops:** about 50k cycles.
- **Panel loop:** about 75–80k cycles, well under the 128k budget.

I'm assuming SGDK 2.09 provides `VDP_getPlaneAddress()` and `VDP_getPlaneWidth()` as used below.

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

/* Unsigned decimal without division; returns number of digits written into buf. */
static u16 u32_digits(char *buf, u32 v)
{
    u16 n = 0;
    u16 k;
    for (k = 0; k < 10; k++)
    {
        u32 p = pow10tab[k];
        char d = '0';
        while (v >= p) { v -= p; d++; }
        if (d != '0' || n || k == 9) buf[n++] = d;
    }
    return n;
}

/* Equivalent of %<width>lu / %<width>ld / %<width>u: right aligned, space padded. */
static char *fmt_num(char *p, s32 v, bool isSigned, u16 width)
{
    char tmp[11];
    u16 n, total, i;
    bool neg = FALSE;
    u32 uv = (u32)v;

    if (isSigned && v < 0) { neg = TRUE; uv = (u32)(-v); }
    n = u32_digits(tmp, uv);
    total = n + (neg ? 1 : 0);
    while (total < width) { *p++ = ' '; width--; }
    if (neg) *p++ = '-';
    for (i = 0; i < n; i++) *p++ = tmp[i];
    return p;
}

static char *fmt_str(char *p, const char *s)
{
    while (*s) *p++ = *s++;
    return p;
}

/* Fast text output, same tiles/attributes as VDP_drawText on BG_A. */
static void draw_line(const char *s, u16 len, u16 x, u16 y)
{
    vu16 *data = (vu16 *) VDP_DATA_PORT;
    vu32 *ctrl = (vu32 *) VDP_CTRL_PORT;
    u16 pw = VDP_getPlaneWidth();

    if (x >= pw) return;
    if (len > pw - x) len = pw - x;

    SYS_disableInts();
    *ctrl = VDP_WRITE_VRAM_ADDR((u32) VDP_getPlaneAddress(BG_A, x, y));
    while (len--)
        *data = TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + (u8)(*s++) - 32);
    SYS_enableInts();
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
        /* 16x16->32 hardware multiply (muls.w) instead of __mulsi3 */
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
    p = line;
    p = fmt_str(p, "SCORE ");
    p = fmt_num(p, (s32)score, FALSE, 8);
    p = fmt_str(p, " HI ");
    p = fmt_num(p, (s32)hi, FALSE, 8);
    draw_line(line, p - line, 1, 0);

    for (i = 0; i < 12; i++)
    {
        /* "%2u X%5ld Y%5ld" with x*1000/8 == x*125 */
        p = line;
        p = fmt_num(p, i, FALSE, 2);
        p = fmt_str(p, " X");
        p = fmt_num(p, (s32)obj[i].x * 125, TRUE, 5);
        p = fmt_str(p, " Y");
        p = fmt_num(p, (s32)obj[i].y * 125, TRUE, 5);
        draw_line(line, p - line, 22, 2 + i);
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