The stutter comes from the frames that run `draw_panel()`. That happens once every 60 frames, which gives about 20 drops in 1,179 loops. Those frames cost about 52k cycles for normal work plus about 110k for the panel, which goes over the 128k budget.

**Fixes (same output, same frame, same draw order):**

1. **`put()` writes the tile straight to the VDP ports.** It no longer calls `VDP_setTileMapXY`, which was the top line at about 29k cycles per loop for 82 calls. Plane A's base address and row stride are worked out once at startup.
2. **Panel rows go straight to the VDP ports too, one address setup per row.** This replaces the 13 `VDP_drawText` calls. It uses the same tiles: PAL0, no priority, no flip, `TILE_FONT_INDEX + c - 32`.
3. **Faster number formatting.** Any value below 655,360 needs only one `divu.w` per digit instead of two. That covers every X/Y value and the small row numbers.

The normal-frame cost drops to well under half a frame, and the panel frame now fits comfortably within the budget. Nothing is deferred or spread across frames, so every character appears on the same frame as before.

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

/* plane A layout, cached once */
static u16 planeBase;
static u16 rowShift;

#define VDP_CTRL32 (*(vu32*)GFX_CTRL_PORT)
#define VDP_DATA16 (*(vu16*)GFX_DATA_PORT)
#define VRAM_WRITE_CMD(a) ((((u32)0x4000 | ((a) & 0x3FFF)) << 16) | ((u32)(a) >> 14))
#define FONT_TILE(c) TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + (c) - 32)

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

static void init_plane_info(void)
{
    u16 stride;
    planeBase = VDP_getPlaneAddress(BG_A, 0, 0);
    stride = VDP_getPlaneAddress(BG_A, 0, 1) - planeBase;   /* bytes per row */
    rowShift = 0;
    while ((1u << rowShift) < stride) rowShift++;
}

static inline u16 cell_addr(u16 x, u16 y)
{
    return planeBase + (y << rowShift) + (x << 1);
}

/* single tile write, same result as VDP_setTileMapXY with that attribute */
static inline void put(u16 x, u16 y, char c)
{
    VDP_CTRL32 = VRAM_WRITE_CMD(cell_addr(x, y));
    VDP_DATA16 = FONT_TILE((u8)c);
}

/* row of text, same result as VDP_drawText (PAL0, prio 0, plane A) */
static void text_row(const char *s, u16 x, u16 y)
{
    VDP_CTRL32 = VRAM_WRITE_CMD(cell_addr(x, y));
    while (*s) VDP_DATA16 = FONT_TILE((u8)*s++);
}

/* 32/16 hardware divide: returns (remainder << 16) | quotient */
static inline u32 divu16(u32 n, u16 d)
{
    __asm__ ("divu.w %1,%0" : "+d"(n) : "d"(d) : "cc");
    return n;
}

/* u32 / 10; single divu.w when the quotient fits in 16 bits */
static inline u32 div10(u32 v, u16 *rem)
{
    u32 t;
    if (v < 655360UL)
    {
        t = divu16(v, 10);
        *rem = (u16)(t >> 16);
        return t & 0xFFFF;
    }
    t = divu16(v >> 16, 10);
    {
        u32 qhi = t & 0xFFFF;
        t = divu16((t & 0xFFFF0000) | (v & 0xFFFF), 10);
        *rem = (u16)(t >> 16);
        return (qhi << 16) | (t & 0xFFFF);
    }
}

/* like "%*lu": right aligned, space padded */
static char *fmt_u32(char *p, u32 v, u16 width)
{
    char tmp[12];
    u16 n = 0;
    do { u16 r; v = div10(v, &r); tmp[n++] = '0' + r; } while (v);
    while (width > n) { *p++ = ' '; width--; }
    while (n) *p++ = tmp[--n];
    return p;
}

/* like "%*ld": right aligned, space padded, sign counted in width */
static char *fmt_s32(char *p, s32 v, u16 width)
{
    char tmp[12];
    u16 n = 0;
    u16 neg = (v < 0);
    u32 u = neg ? (u32)(-v) : (u32)v;
    do { u16 r; u = div10(u, &r); tmp[n++] = '0' + r; } while (u);
    if (neg) tmp[n++] = '-';
    while (width > n) { *p++ = ' '; width--; }
    while (n) *p++ = tmp[--n];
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
    Obj *o = obj;
    const s16 cpx = px, cpy = py;
    for (i = 0; i < NOBJ; i++, o++)
    {
        s16 dx, dy;
        s32 d2;
        put(o->x >> 3, o->y >> 3, ' ');
        o->x += o->vx;
        o->y += o->vy;
        if (o->x < 8 || o->x > W * 8 - 16) o->vx = -o->vx;
        if (o->y < 16 || o->y > H * 8 - 16) o->vy = -o->vy;
        dx = o->x - cpx;
        dy = o->y - cpy;
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;
        put(o->x >> 3, o->y >> 3, (char)o->ch);
    }
}

static void draw_panel(void)
{
    u16 i;
    char *p;

    VDP_setAutoInc(2);

    /* "SCORE %8lu HI %8lu" */
    p = line;
    p = fmt_str(p, "SCORE ");
    p = fmt_u32(p, score, 8);
    p = fmt_str(p, " HI ");
    p = fmt_u32(p, hi, 8);
    *p = 0;
    text_row(line, 1, 0);

    for (i = 0; i < 12; i++)
    {
        /* "%2u X%5ld Y%5ld" with x*1000/8 == x*125 */
        p = line;
        p = fmt_u32(p, i, 2);
        *p++ = ' ';
        *p++ = 'X';
        p = fmt_s32(p, (s32)obj[i].x * 125, 5);
        *p++ = ' ';
        *p++ = 'Y';
        p = fmt_s32(p, (s32)obj[i].y * 125, 5);
        *p = 0;
        text_row(line, 22, 2 + i);
    }
}

int main(bool hard)
{
    init_plane_info();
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