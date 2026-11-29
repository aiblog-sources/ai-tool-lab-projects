The remaining drops come from the panel frame, once every 60 loops. On that frame `draw_panel` adds about 84k cycles to a loop that already costs about 52k. Most of that is formatting 24 numbers with repeated 32-bit subtraction and making 13 `VDP_drawText` calls. I haven't built or profiled this version, so the cycle figures below are estimates.

Changes:

1. **Coordinate formatting no longer loops.** The panel shows `x*125`, which equals `(x>>3)*1000 + (x&7)*125`. So the text is the digits of `x>>3` (at most two digits for on-screen values) followed by a fixed suffix: "000", "125", "250", "375", "500", "625", "750" or "875". This produces the same string as the old code. Very large values still go through the generic formatter.
2. **Text rows are written straight to the VDP.** Each row sets the VRAM address once and then writes its tiles in sequence. The tiles, palette, priority and positions are the same as `VDP_drawText` used.
3. **`put()` is inlined.** It writes the VRAM address and the tile directly, with the plane address, size masks and font base worked out once at startup. It still wraps x and y to the plane size the way `VDP_setTileMapXY` does. This should cut the 29k cycles per loop on that line by a large amount and adds headroom for every frame.

The game logic, the order of drawing and the output on screen are unchanged.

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

/* cached VDP plane info for direct tilemap writes */
static u16 bgaAddr;
static u16 pwShift;
static u16 pwMask, phMask;
static u16 fontBase;   /* tile attr for char 0 (so fontBase + c == tile for c) */

static const u32 pow10tab[10] =
{
    1000000000UL, 100000000UL, 10000000UL, 1000000UL, 100000UL,
    10000UL, 1000UL, 100UL, 10UL, 1UL
};

/* (x & 7) * 125 as 3 chars */
static const char frac125[8][3] =
{
    {'0','0','0'}, {'1','2','5'}, {'2','5','0'}, {'3','7','5'},
    {'5','0','0'}, {'6','2','5'}, {'7','5','0'}, {'8','7','5'}
};

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

static void init_vdp_cache(void)
{
    u16 w = VDP_getPlaneWidth();
    u16 h = VDP_getPlaneHeight();
    bgaAddr = VDP_getBGAAddress();
    pwShift = 0;
    while ((1 << pwShift) < w) pwShift++;
    pwMask = w - 1;
    phMask = h - 1;
    fontBase = TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX) - 32;
}

static inline void vram_seek(u16 x, u16 y)
{
    const u16 addr = bgaAddr + ((((y & phMask) << pwShift) + (x & pwMask)) << 1);
    *(vu32 *)VDP_CTRL_PORT = VDP_WRITE_VRAM_ADDR((u32)addr);
}

static inline void put(u16 x, u16 y, char c)
{
    vram_seek(x, y);
    *(vu16 *)VDP_DATA_PORT = fontBase + (u8)c;
}

/* same result as VDP_drawText(str, x, y) for short in-plane strings */
static void write_text(const char *s, u16 x, u16 y)
{
    vu16 *data = (vu16 *)VDP_DATA_PORT;
    const u16 base = fontBase;
    vram_seek(x, y);
    while (*s) *data = base + (u8)(*s++);
}

/* decimal digits of v into buf (no leading zeros, "0" for 0), returns count; no division */
static u16 to_digits(char *buf, u32 v)
{
    u16 k = 0, n = 0;
    while (k < 9 && v < pow10tab[k]) k++;
    for (; k < 10; k++)
    {
        const u32 pw = pow10tab[k];
        char d = '0';
        while (v >= pw) { v -= pw; d++; }
        buf[n++] = d;
    }
    return n;
}

/* like "%*lu" */
static char *fmt_u(char *p, u32 v, u16 width)
{
    char buf[10];
    u16 n = to_digits(buf, v), i;
    for (i = n; i < width; i++) *p++ = ' ';
    for (i = 0; i < n; i++) *p++ = buf[i];
    return p;
}

/* like "%*ld" */
static char *fmt_s(char *p, s32 v, u16 width)
{
    char buf[10];
    u16 neg = (v < 0);
    u32 u = neg ? (u32)(-v) : (u32)v;
    u16 n = to_digits(buf, u), i;
    for (i = n + neg; i < width; i++) *p++ = ' ';
    if (neg) *p++ = '-';
    for (i = 0; i < n; i++) *p++ = buf[i];
    return p;
}

/* like "%5ld" of (s32)v * 125, fast path: v*125 = (v>>3)*1000 + (v&7)*125 */
static char *fmt_pos(char *p, s16 v)
{
    char buf[6];
    u16 n = 0, i;
    u16 neg = (v < 0);
    u16 a = neg ? (u16)(-(s32)v) : (u16)v;
    u16 q, r;

    if (a >= 800) return fmt_s(p, (s32)v * 125, 5);

    q = a >> 3;
    r = a & 7;
    if (q == 0)
    {
        if (r == 0) buf[n++] = '0';
        else { buf[n++] = frac125[r][0]; buf[n++] = frac125[r][1]; buf[n++] = frac125[r][2]; }
    }
    else
    {
        if (q >= 10)
        {
            char t = '0';
            while (q >= 10) { q -= 10; t++; }
            buf[n++] = t;
        }
        buf[n++] = '0' + q;
        buf[n++] = frac125[r][0]; buf[n++] = frac125[r][1]; buf[n++] = frac125[r][2];
    }

    for (i = n + neg; i < 5; i++) *p++ = ' ';
    if (neg) *p++ = '-';
    for (i = 0; i < n; i++) *p++ = buf[i];
    return p;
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
    const s16 ppx = px, ppy = py;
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
        dx = o->x - ppx;
        dy = o->y - ppy;
        /* 16x16->32 hardware multiplies (|dx|,|dy| <= ~330) */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;     /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void draw_panel(void)
{
    u16 i;
    char *p;

    VDP_setAutoInc(2);

    p = fmt_str(line, "SCORE ");
    p = fmt_u(p, score, 8);
    p = fmt_str(p, " HI ");
    p = fmt_u(p, hi, 8);
    *p = 0;
    write_text(line, 1, 0);

    for (i = 0; i < 12; i++)
    {
        p = line;
        /* "%2d" for 0..11 */
        if (i < 10) { *p++ = ' '; *p++ = '0' + i; }
        else        { *p++ = '1'; *p++ = '0' + (i - 10); }
        *p++ = ' ';
        *p++ = 'X';
        p = fmt_pos(p, obj[i].x);   /* == x * 1000 / 8 exactly */
        *p++ = ' ';
        *p++ = 'Y';
        p = fmt_pos(p, obj[i].y);
        *p = 0;
        write_text(line, 22, 2 + i);
    }
}

int main(bool hard)
{
    init_vdp_cache();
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