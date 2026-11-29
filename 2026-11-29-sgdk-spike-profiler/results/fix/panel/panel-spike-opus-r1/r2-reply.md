The remaining spikes come from the frame where the panel redraws (`tick % 60 == 0`). That frame does the normal ~74k cycles of game work plus ~90k cycles of panel work. One NTSC frame has about 128k cycles. I cut cycles from both parts so the panel frame fits in one frame, and the game logic and output stay the same.

**Per-frame work (~74k down to an estimated ~40k):**
- **`d2 = dx*dx + dy*dy` (25k):** `dx` and `dy` always fit in 16 bits. Casting them to `s16` lets GCC use one hardware `muls.w` instead of 80 `__mulsi3` library calls.
- **`score += d2 / 4096`:** `d2` is never negative, so `>> 12` gives the same result without the signed-division fix-up code.
- **`put()` / `VDP_setTileMapXY` (29k for 162 calls):** each tile is now written straight to the VDP ports. The plane base and row stride are read once at startup with `VDP_getPlaneAddress`. Interrupts are turned off once around the whole object update instead of once per tile. That section runs just after vblank and ends well before the next one.

**Panel frame (~90k down to an estimated ~60k):**
- **Digit conversion (38k of `divu`):** the two-step 32-bit `divu` is still used for 32-bit values, but only until the value drops below 65536. Every 16-bit value, including all X/Y coordinates, now uses an exact multiply-by-reciprocal (`n * 0xCCCD >> 19`, one `mulu.w`). That costs about a third of a `divu`.
- **Text output:** all 13 panel lines are formatted into a buffer first. Then they are written in one burst, with interrupts turned off once instead of 13 times.

Adding up these estimates, the panel frame should land around 100–105k cycles, which leaves roughly 20% headroom under 128,005. Nothing in the game changes: same values, same tiles, same attributes, same positions, and same frame of update.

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

/* panel text buffer: 13 lines, formatted before being sent to VRAM */
#define PANEL_LINES 13
static char panel[PANEL_LINES][40];

/* plane A layout, read once from SGDK */
static u16 planeBase;
static u16 planeShift;

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

static void init_plane(void)
{
    u16 stride;
    planeBase = (u16) VDP_getPlaneAddress(BG_A, 0, 0);
    stride = (u16) VDP_getPlaneAddress(BG_A, 0, 1) - planeBase;
    planeShift = 0;
    while ((1 << planeShift) < stride) planeShift++;
}

/* Same tile/attributes as VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0,0,0,0,
   TILE_FONT_INDEX + c - 32), x, y). Caller must have interrupts disabled. */
static inline void put(u16 x, u16 y, char c)
{
    u32 addr = (u16)(planeBase + (y << planeShift) + (x << 1));
    *((vu32 *) VDP_CTRL_PORT) = VDP_WRITE_VRAM_ADDR(addr);
    *((vu16 *) VDP_DATA_PORT) =
        (u16)(TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX) - 32 + (u8)c);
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
        /* 16x16->32 hardware multiplies (muls.w) instead of __mulsi3 */
        d2 = (s32) dx * (s32) dx + (s32) dy * (s32) dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32) d2 >> 12;            /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

/* ---- fast number formatting ---- */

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

    /* 32-bit part: hardware divide until it fits in 16 bits */
    while (mag > 0xFFFF)
    {
        mag = udiv10(mag, &r);
        tmp[n++] = '0' + r;
    }

    /* 16-bit part: exact reciprocal multiply, n*0xCCCD>>19 == n/10 for n<65536 */
    {
        u16 m = (u16) mag;
        do
        {
            u16 q = (u16)(((u32) m * (u16) 0xCCCD) >> 19);
            tmp[n++] = '0' + (char)(m - ((q << 3) + (q << 1)));
            m = q;
        } while (m);
    }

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
   written straight to the VDP data port. Caller must disable interrupts. */
static void out_text(const char *s, u16 x, u16 y)
{
    vu16 *data = (vu16 *) VDP_DATA_PORT;
    const u16 base = TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX) - 32;
    u32 addr = (u16)(planeBase + (y << planeShift) + (x << 1));

    *((vu32 *) VDP_CTRL_PORT) = VDP_WRITE_VRAM_ADDR(addr);
    while (*s) *data = base + (u8)(*s++);
}

static void draw_panel(void)
{
    u16 i;
    char *p;

    /* "SCORE %8lu HI %8lu" */
    p = put_str(panel[0], "SCORE ");
    p = fmt_u(p, score, 8);
    p = put_str(p, " HI ");
    p = fmt_u(p, hi, 8);
    *p = 0;

    for (i = 0; i < 12; i++)
    {
        /* "%2u X%5ld Y%5ld" with x*1000/8 == x*125 exactly */
        p = fmt_u(panel[1 + i], i, 2);
        *p++ = ' ';
        *p++ = 'X';
        p = fmt_s(p, (s32) obj[i].x * 125, 5);
        *p++ = ' ';
        *p++ = 'Y';
        p = fmt_s(p, (s32) obj[i].y * 125, 5);
        *p = 0;
    }

    SYS_disableInts();
    out_text(panel[0], 1, 0);
    for (i = 0; i < 12; i++) out_text(panel[1 + i], 22, 2 + i);
    SYS_enableInts();
}

int main(bool hard)
{
    init_plane();
    init_objs();
    VDP_drawText("SCORE", 1, 0);
    while (TRUE)
    {
        SYS_disableInts();
        put(px >> 3, py >> 3, ' ');
        move_player();
        update_objs();
        put(px >> 3, py >> 3, '@');
        SYS_enableInts();
        if (tick % 60 == 0) draw_panel();
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
```

The cycle numbers above are estimates from the profile, not measurements. Please re-run the same 1,200-frame `sgdkspikes` pass to confirm that late loops are at 0 and that p99 is now close to the median.