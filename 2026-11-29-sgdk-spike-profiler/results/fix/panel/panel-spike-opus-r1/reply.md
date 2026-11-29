The stutter comes from `draw_panel()`, which runs every 60th loop. The other loops use about 75k of the 128k-cycle budget. A panel loop costs about 340k more, so it lasts 3–4 frames.

- **`sprintf` (about 295k cycles):** each of the 12 rows formats two 32-bit numbers. On the 68000 every digit costs a full 32-bit division (`__udivsi3`), and newlib's `sprintf` adds its own overhead on top.
- **`VDP_drawText` (about 41k cycles):** the 13 calls each do string handling and per-character tile conversion.

The fix changes only how the panel is built. It writes exactly the same characters, with the same widths, alignment, positions and tiles.

1. **Number formatting** is done by hand with the 68000's hardware `divu.w` instruction. A 32-bit divide by 10 becomes two `divu.w` steps, and there is no library call. `%2u`, `%5ld` and `%8lu` are reproduced exactly, including right-alignment, sign handling and longer output when a number exceeds the width.
2. **`x * 1000 / 8`** is computed as `x * 125`. This gives the identical result because 1000/8 is exactly 125 and nothing is truncated.
3. **Text output** writes the font tile words straight into plane A through the VDP data port. They use the same tiles and attributes `VDP_drawText` uses (`PAL0`, no priority, no flip, `TILE_FONT_INDEX + c - 32`), so the text looks identical. Interrupts are briefly masked so nothing can change the VDP address in the middle of a row.

With these changes the panel loop should cost only a few thousand cycles more than a normal loop, well inside one frame. Everything else is untouched: game logic, randomness, update order and what appears on screen. I haven't built this or measured it; rerunning sgdkspikes should confirm that no loops are late.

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
        s32 dx, dy, d2;
        put(o->x >> 3, o->y >> 3, ' ');
        o->x += o->vx;
        o->y += o->vy;
        if (o->x < 8 || o->x > W * 8 - 16) o->vx = -o->vx;
        if (o->y < 16 || o->y > H * 8 - 16) o->vy = -o->vy;
        dx = o->x - px;
        dy = o->y - py;
        d2 = dx * dx + dy * dy;
        if (d2 < 256) { hits++; score += 10; }
        score += d2 / 4096;
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

/* ---- fast number formatting (replaces sprintf) ---- */

/* 32-bit unsigned divide by 10 using two hardware divu.w steps */
static inline u32 udiv10(u32 n, u16 *rem)
{
    u32 h = n >> 16;
    u32 l = n & 0xFFFF;
    __asm__ ("divu.w #10,%0" : "+d" (h) : : "cc");     /* h = rem:quot */
    l |= h & 0xFFFF0000;                               /* remainder into high word */
    __asm__ ("divu.w #10,%0" : "+d" (l) : : "cc");     /* quotient fits 16 bits */
    *rem = (u16)(l >> 16);
    return ((h & 0xFFFF) << 16) | (l & 0xFFFF);
}

/* Emulates "%<width>lu" / "%<width>ld": right-aligned, space padded.
   Returns pointer past the last written char. */
static char *fmt_num(char *p, u32 mag, bool neg, u16 width)
{
    char tmp[12];
    u16 n = 0, len, r;

    do
    {
        mag = udiv10(mag, &r);
        tmp[n++] = '0' + r;
    } while (mag);

    len = n + (neg ? 1 : 0);
    while (len < width) { *p++ = ' '; len++; }
    if (neg) *p++ = '-';
    while (n) *p++ = tmp[--n];
    return p;
}

static char *fmt_u(char *p, u32 v, u16 width)
{
    return fmt_num(p, v, FALSE, width);
}

static char *fmt_s(char *p, s32 v, u16 width)
{
    if (v < 0) return fmt_num(p, (u32)(-v), TRUE, width);
    return fmt_num(p, (u32)v, FALSE, width);
}

static char *put_str(char *p, const char *s)
{
    while (*s) *p++ = *s++;
    return p;
}

/* Same tiles/attributes as VDP_drawText (PAL0, low prio, font tiles),
   written straight to the VDP data port. */
static void out_text(const char *s, u16 x, u16 y)
{
    vu16 *data = (vu16 *) GFX_DATA_PORT;
    const u16 base = TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX) - 32;
    u32 addr = VDP_getPlaneAddress(BG_A, x, y);

    SYS_disableInts();
    *((vu32 *) GFX_CTRL_PORT) = GFX_WRITE_VRAM_ADDR(addr);
    while (*s) *data = base + (u8)(*s++);
    SYS_enableInts();
}

static void draw_panel(void)
{
    u16 i;
    char *p;

    /* "SCORE %8lu HI %8lu" */
    p = put_str(line, "SCORE ");
    p = fmt_u(p, score, 8);
    p = put_str(p, " HI ");
    p = fmt_u(p, hi, 8);
    *p = 0;
    out_text(line, 1, 0);

    for (i = 0; i < 12; i++)
    {
        /* "%2u X%5ld Y%5ld" with x*1000/8 == x*125 exactly */
        p = fmt_u(line, i, 2);
        *p++ = ' ';
        *p++ = 'X';
        p = fmt_s(p, (s32) obj[i].x * 125, 5);
        *p++ = ' ';
        *p++ = 'Y';
        p = fmt_s(p, (s32) obj[i].y * 125, 5);
        *p = 0;
        out_text(line, 22, 2 + i);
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