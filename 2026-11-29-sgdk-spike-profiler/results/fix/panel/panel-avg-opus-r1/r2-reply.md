The drops come from the panel redraw. `draw_panel()` runs once every 60 frames, so the line profile averages it away, but its cost shows in the spikes:

- **Normal loop:** about 51.5k cycles (median).
- **Panel frames:** about 154k cycles, against a 128k budget.
- **Count:** 1,179 / 60 ≈ 20, which matches the 20 dropped frames.

Two costs make those frames too expensive:

1. **The panel:** 13 `VDP_drawText` calls. Each one goes through the SGDK text path: clipping, building a tilemap buffer and setting up the VDP write.
2. **Single-tile writes:** `put()` costs about 350 cycles per tile through `VDP_setTileMapXY`. That is about 29k cycles per loop for 82 tiles.

**The fix:** both now write straight to the VDP ports. Each `put()` is one address command plus one data word. Each panel row sets the address once and then streams its characters, because auto-increment is 2.

**Why the look is unchanged:**
- The same plane (BG_A), palette, priority, flip bits and font tiles are used.
- The text is identical and lands at the same cells in the same frames, so nothing is deferred or spread over several frames.

**Interrupt safety:** each loop's VDP writes run with interrupts masked, so the vblank handler's DMA cannot change the VDP address between the address write and the data write. A vblank that arrives during that window stays pending until interrupts are re-enabled. Auto-increment is also set to 2 explicitly each loop.

```c
#include <genesis.h>

#define NOBJ 40
#define W 40
#define H 28
#define ROWS 32

typedef struct { s16 x, y, vx, vy; u16 ch; } Obj;

static Obj obj[NOBJ];
static s16 px = 160, py = 112;
static u32 seed = 1;
static u32 score, hi = 50000;
static u16 tick, hits;
static char line[40];

/* Direct VDP port access */
static volatile u16 *const vdp_data = (volatile u16 *) 0xC00000;
static volatile u32 *const vdp_ctrl = (volatile u32 *) 0xC00004;

/* VRAM address of column 0 of each plane A row */
static u16 rowAddr[ROWS];
/* Tile index of the space character (font base) */
static u16 fontBase;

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

static void init_vram_tables(void)
{
    u16 i;
    const u16 base = VDP_getBGAAddress();
    const u16 pw = VDP_getPlaneWidth();
    for (i = 0; i < ROWS; i++)
        rowAddr[i] = base + (u16)(i * pw * 2);
    /* Same attributes as TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + c - 32) */
    fontBase = TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX);
}

static inline void vram_set_write(u16 addr)
{
    *vdp_ctrl = 0x40000000UL | ((u32)(addr & 0x3FFF) << 16) | (u32)(addr >> 14);
}

/* Same result as VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0,0,0,0,TILE_FONT_INDEX + c - 32), x, y) */
static inline void put(u16 x, u16 y, char c)
{
    vram_set_write(rowAddr[y] + (x << 1));
    *vdp_data = fontBase + (u16)(c - 32);
}

/* Same result as VDP_drawText(s, x, y) on BG_A with default text attributes */
static void put_row(const char *s, u16 x, u16 y)
{
    vram_set_write(rowAddr[y] + (x << 1));
    while (*s)
        *vdp_data = fontBase + (u16)((u8)*s++ - 32);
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
    put_row(line, 1, 0);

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
        put_row(line, 22, 2 + i);
    }
}

int main(bool hard)
{
    init_vram_tables();
    init_objs();
    VDP_drawText("SCORE", 1, 0);
    while (TRUE)
    {
        /* Keep the vblank handler (DMA) from changing the VDP address
           between our address-set and data writes. */
        SYS_disableInts();
        VDP_setAutoInc(2);

        put(px >> 3, py >> 3, ' ');
        move_player();
        update_objs();
        put(px >> 3, py >> 3, '@');
        if (tick % 60 == 0) draw_panel();

        SYS_enableInts();

        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
```

**Expected result:** I haven't built or run this version. I'd expect the 82 tile writes per loop to fall from about 29k cycles to roughly 5k, and the panel's 13 rows of VDP writes to cost a few thousand cycles. Worst case, the number formatting adds tens of thousands on top. Panel frames should then land well under the 128,005-cycle budget, at about half a frame or less.

**Version risk:** the code assumes your SGDK version provides `VDP_getBGAAddress()` and `VDP_getPlaneWidth()`. Plane A position and width are read once at startup, so it is correct for any plane layout.