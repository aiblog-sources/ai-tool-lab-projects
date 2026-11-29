The stutter comes from `draw_panel()`. You saw 20 slow loops in 1,179, which matches one panel redraw every 60 ticks. On those frames the code converts 26 numbers using subtraction loops and makes 13 `VDP_drawText` calls. That pushes an otherwise-fitting frame about 39k cycles past the budget.

The fixes below keep the same output and the same timing. The panel still redraws fully on the same tick:

1. **X/Y fields come from a lookup table.** `obj.x` and `obj.y` are small screen coordinates. The right-aligned `%5ld` text for `coord*125` is built once at startup, before the game loop starts. Each panel row then just copies 5 characters per field. Out-of-range values still go through the general conversion.
2. **Score and hi-score conversion is faster.** It uses the 68000's hardware `divu.w` to split values into groups of 4 digits, plus a "00".."99" pair table. That costs a few divides per number instead of up to about 90 subtract-and-compare steps.
3. **Text is written straight to the VDP.** Each panel row and each `put()` sets the address once and writes tile words in a burst. The tile values are the same ones `VDP_drawText` / `VDP_setTileMapXY` produced: PAL0, priority 0, font tiles. `drawText`'s clipping at column 40 is kept. This also lowers the cost of the 82 `put()` calls on every frame.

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

/* ---- direct VDP access (same tiles/attributes SGDK's text/tilemap calls use) ---- */

#define VDP_DATA_PORT16   (*(volatile u16 *)0xC00000)
#define VDP_CTRL_PORT32   (*(volatile u32 *)0xC00004)
#define FONT_ATTR         TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX)

static u16 planeA_addr;
static u16 plane_w;

static inline void vdp_set_write(u16 x, u16 y)
{
    const u16 addr = planeA_addr + ((x + y * plane_w) << 1);
    VDP_CTRL_PORT32 = 0x40000000UL | ((u32)(addr & 0x3FFF) << 16) | (u32)(addr >> 14);
}

static void put(u16 x, u16 y, char c)
{
    vdp_set_write(x, y);
    VDP_DATA_PORT16 = FONT_ATTR + (u16)(c - 32);
}

/* Equivalent of VDP_drawText(buf, x, y) for a buffer of known length
   (clips at the 40-column screen width like VDP_drawText). */
static void draw_row(const char *s, u16 len, u16 x, u16 y)
{
    if (x >= W) return;
    if (len > W - x) len = W - x;
    vdp_set_write(x, y);
    while (len--) VDP_DATA_PORT16 = FONT_ATTR + (u16)(*s++ - 32);
}

/* ---- fast number formatting ---- */

/* 68000 divu.w: low word = quotient, high word = remainder.
   Caller guarantees the quotient fits in 16 bits. */
static inline u32 divu_w(u32 n, u16 d)
{
    __asm__ ("divu.w %1,%0" : "+d"(n) : "d"(d) : "cc");
    return n;
}

static char pairs[200];   /* "00".."99" */

static void init_pairs(void)
{
    u16 i;
    for (i = 0; i < 100; i++)
    {
        pairs[i * 2]     = '0' + (i / 10);
        pairs[i * 2 + 1] = '0' + (i % 10);
    }
}

/* Unsigned 32-bit to decimal. Writes digits to buf, returns number of digits. */
static u16 u32_digits(char *buf, u32 v)
{
    char t[10];
    u16 idx = 10, n;

    while (v >= 10000)
    {
        u32 a = divu_w(v >> 16, 10000);
        const u16 qh = (u16)a;
        const u16 rh = (u16)(a >> 16);
        u32 b = divu_w(((u32)rh << 16) | (u16)v, 10000);
        const u16 ql = (u16)b;
        const u16 r  = (u16)(b >> 16);
        u32 c = divu_w(r, 100);
        const u16 hi2 = (u16)c;
        const u16 lo2 = (u16)(c >> 16);

        v = ((u32)qh << 16) | ql;
        t[--idx] = pairs[lo2 * 2 + 1];
        t[--idx] = pairs[lo2 * 2];
        t[--idx] = pairs[hi2 * 2 + 1];
        t[--idx] = pairs[hi2 * 2];
    }
    do
    {
        u32 c = divu_w(v, 10);
        t[--idx] = '0' + (char)(c >> 16);
        v = (u16)c;
    } while (v);

    for (n = 0; idx < 10; n++) buf[n] = t[idx++];
    return n;
}

/* Append a signed value right-aligned in a field of 'width' (like %*ld). */
static char *put_num(char *p, s32 v, u16 width)
{
    char tmp[12];
    u16 n = 0, len;
    u32 u;
    if (v < 0) { tmp[n++] = '-'; u = (u32)(-v); }
    else u = (u32)v;
    n += u32_digits(tmp + n, u);
    for (len = n; len < width; len++) *p++ = ' ';
    for (len = 0; len < n; len++) *p++ = tmp[len];
    return p;
}

/* Append an unsigned value right-aligned in a field of 'width' (like %*lu). */
static char *put_unum(char *p, u32 v, u16 width)
{
    char tmp[12];
    u16 n, len;
    n = u32_digits(tmp, v);
    for (len = n; len < width; len++) *p++ = ' ';
    for (len = 0; len < n; len++) *p++ = tmp[len];
    return p;
}

static char *put_str(char *p, const char *s)
{
    while (*s) *p++ = *s++;
    return p;
}

/* Precomputed "%5ld" of coord*125 for coordinates in [CMIN, CMAX].
   Every value in this range formats to exactly 5 characters. */
#define CMIN (-79)
#define CMAX 399
static char coordtxt[CMAX - CMIN + 1][5];

static void init_coordtxt(void)
{
    s16 c;
    for (c = CMIN; c <= CMAX; c++)
    {
        char tmp[16];
        u16 k;
        put_num(tmp, (s32)c * 125, 5);
        for (k = 0; k < 5; k++) coordtxt[c - CMIN][k] = tmp[k];
    }
}

static inline char *put_coord(char *p, s16 c)
{
    if (c >= CMIN && c <= CMAX)
    {
        const char *s = coordtxt[c - CMIN];
        p[0] = s[0]; p[1] = s[1]; p[2] = s[2]; p[3] = s[3]; p[4] = s[4];
        return p + 5;
    }
    return put_num(p, (s32)c * 125, 5);
}

/* ---- game ---- */

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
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
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += d2 >> 12;   /* d2 >= 0, identical to d2 / 4096 */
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
    p = put_unum(p, score, 8);
    p = put_str(p, " HI ");
    p = put_unum(p, hi, 8);
    draw_row(line, (u16)(p - line), 1, 0);

    for (i = 0; i < 12; i++)
    {
        /* "%2u X%5ld Y%5ld" with x*1000/8 == x*125 (exact) */
        p = line;
        if (i < 10) { *p++ = ' '; *p++ = '0' + i; }
        else        { *p++ = '1'; *p++ = '0' + (i - 10); }
        *p++ = ' ';
        *p++ = 'X';
        p = put_coord(p, obj[i].x);
        *p++ = ' ';
        *p++ = 'Y';
        p = put_coord(p, obj[i].y);
        draw_row(line, (u16)(p - line), 22, 2 + i);
    }
}

int main(bool hard)
{
    planeA_addr = VDP_getBGAAddress();
    plane_w = VDP_getPlaneWidth();
    init_pairs();
    init_coordtxt();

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