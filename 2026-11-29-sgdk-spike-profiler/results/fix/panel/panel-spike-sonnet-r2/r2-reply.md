The spike comes from `draw_panel()`, which runs on the frames where `tick % 60 == 0`. In those loops it adds about 107,000 cycles, which pushes them to about 160,000. A normal loop is about 52,000 and the frame budget is 128,005.

Most of that cost was the number-to-text conversion. It found each digit by subtracting a power of ten over and over, up to nine times per digit, across all ten digit positions of every number. That is 25 numbers per panel update.

What I changed:

- **Faster number formatting.** It now uses the 68000's hardware 32/16 divide (`divu.w`), which gives the quotient and remainder in one instruction.
  - It splits the number into 4-digit groups with a 32-bit long division by 10000 (two `divu.w`).
  - It splits each group into two 2-digit pairs with one `divu.w` by 100.
  - It turns each pair into characters with a 100-entry lookup table, built once at startup.
  - All the panel's coordinates are below 10000, so each one costs three divides instead of hundreds of subtract-and-compare steps.
- **Cheaper per-character VDP write.** The tile attribute base is worked out once, so each character is just `base + c`.

The game logic, the formatted text (same widths, padding and sign handling) and when the panel updates are all unchanged. I estimate the panel loop at roughly 85,000 cycles, about two-thirds of a frame. I haven't measured that, so it's worth re-running the 1,200-frame test.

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

/* "00".."99" as character pairs, filled once at startup */
static char dig2[200];

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

static void put(u16 x, u16 y, char c)
{
    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + c - 32), x, y);
}

static void init_digits(void)
{
    u16 i;
    for (i = 0; i < 100; i++)
    {
        dig2[i * 2] = '0' + (i / 10);
        dig2[i * 2 + 1] = '0' + (i % 10);
    }
}

/* Hardware 32/16 divide: returns (remainder << 16) | quotient.
   Caller guarantees the quotient fits in 16 bits. */
static inline u32 divu16(u32 n, u16 d)
{
    __asm__ ("divu.w %1,%0" : "+d" (n) : "d" (d) : "cc");
    return n;
}

/* Unsigned decimal; returns number of digits written into buf (no leading zeros, at least one digit). */
static u16 u32_digits(char *buf, u32 v)
{
    char t[12];
    char *e = t + 12;
    char *q = e;
    u16 n;

    do
    {
        u32 r1, r2, r3;
        u16 g, a, b;

        /* v = v / 10000, g = v % 10000, via two 32/16 divides */
        r1 = divu16(v >> 16, 10000);
        r2 = divu16((r1 & 0xFFFF0000UL) | (v & 0xFFFF), 10000);
        v = ((r1 & 0xFFFF) << 16) | (r2 & 0xFFFF);
        g = (u16)(r2 >> 16);

        /* g -> two 2-digit pairs */
        r3 = divu16(g, 100);
        a = (u16)(r3 & 0xFFFF) * 2;
        b = (u16)(r3 >> 16) * 2;

        q -= 4;
        q[0] = dig2[a];
        q[1] = dig2[a + 1];
        q[2] = dig2[b];
        q[3] = dig2[b + 1];
    } while (v);

    while ((q < e - 1) && (*q == '0')) q++;

    n = 0;
    while (q < e) buf[n++] = *q++;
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
    const u8 *us = (const u8 *) s;
    const u16 base = TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX) - 32;
    u16 pw = VDP_getPlaneWidth();

    if (x >= pw) return;
    if (len > pw - x) len = pw - x;

    SYS_disableInts();
    *ctrl = VDP_WRITE_VRAM_ADDR((u32) VDP_getPlaneAddress(BG_A, x, y));
    while (len--)
        *data = base + *us++;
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
    init_digits();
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