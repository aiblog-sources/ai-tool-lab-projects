The stutter happens every 60th frame. That is the `draw_panel` frame, and 20 drops in 1,179 loops matches one panel redraw every 60 frames. On that frame the loop formats 13 lines of decimal numbers, at roughly two hardware divides per digit, and makes 13 `VDP_drawText` calls on top of the normal update.

The fix keeps the output exactly the same and moves or removes that work:

1. **The object rows are formatted ahead of time, one per frame.** The simulation has no input and nothing random after startup. An object's motion depends only on its own position and velocity. So the position an object will have on the next panel frame can be computed from its current state. Row *i* is formatted *i+1* frames before each panel frame. The game stays exactly the same; only the time the text is built moves. Rows for the first frame (tick 0) are built before the loop starts.
2. **Only the SCORE/HI line is formatted on the panel frame itself**, because the score is only known at that point.
3. **Text and single tiles are written straight to the VDP ports** instead of going through `VDP_drawText` and `VDP_setTileMapXY`. The tile values are the same (PAL0, priority 0, font tiles). The panel is still written last in the frame, after the objects and the player, so the same tiles end up on screen.

```c
#include <genesis.h>

#define NOBJ 40
#define W 40
#define H 28
#define NROWS 12

typedef struct { s16 x, y, vx, vy; u16 ch; } Obj;

static Obj obj[NOBJ];
static s16 px = 160, py = 112;
static u32 seed = 1;
static u32 score, hi = 50000;
static u16 tick, hits;
static char line[40];

/* Pre-formatted panel rows for the next panel frame */
static char rowbuf[NROWS][24];
static u16 rowlen[NROWS];

/* Cached plane A layout for direct VDP writes */
static u16 planeA;
static u16 planeW;

#define VDP_DATA (*(vu16*)0xC00000)
#define VDP_CTRL (*(vu32*)0xC00004)

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

/* 68000 divu.w: 32/16 -> remainder in high word, quotient in low word.
   Caller must guarantee the quotient fits in 16 bits. */
static inline u32 divu_w(u32 n, u16 d)
{
    __asm__ ("divu.w %1,%0" : "+d"(n) : "d"(d) : "cc");
    return n;
}

/* Divide *v by 10 using at most two hardware divides; returns remainder. */
static inline u16 div10(u32 *v)
{
    u32 n = *v;
    u16 h = (u16)(n >> 16);
    if (h == 0)
    {
        u32 r = divu_w(n, 10);
        *v = (u16)r;
        return (u16)(r >> 16);
    }
    else
    {
        u32 rh = divu_w(h, 10);
        u32 lo = ((rh >> 16) << 16) | (u16)n;
        u32 rl = divu_w(lo, 10);
        *v = ((u32)(u16)rh << 16) | (u16)rl;
        return (u16)(rl >> 16);
    }
}

/* Right-justified decimal, like printf "%*lu" / "%*ld". */
static char *fmt_num(char *p, u32 mag, u16 neg, u16 width)
{
    char tmp[10];
    u16 n = 0;
    u16 len;
    do { tmp[n++] = '0' + div10(&mag); } while (mag);
    len = n + neg;
    while (width > len) { *p++ = ' '; width--; }
    if (neg) *p++ = '-';
    while (n) *p++ = tmp[--n];
    return p;
}

static char *fmt_u(char *p, u32 v, u16 width)
{
    return fmt_num(p, v, 0, width);
}

static char *fmt_s(char *p, s32 v, u16 width)
{
    if (v < 0) return fmt_num(p, (u32)0 - (u32)v, 1, width);
    return fmt_num(p, (u32)v, 0, width);
}

static char *fmt_str(char *p, const char *s)
{
    while (*s) *p++ = *s++;
    return p;
}

static inline void vdp_set_addr(u16 x, u16 y)
{
    u16 addr = planeA + ((y * planeW + x) << 1);
    VDP_CTRL = 0x40000000 | ((u32)(addr & 0x3FFF) << 16) | (addr >> 14);
}

/* Same tile value as VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0,0,0,0,font+c-32), x, y) */
static inline void put(u16 x, u16 y, char c)
{
    vdp_set_addr(x, y);
    VDP_DATA = TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + c - 32);
}

/* Same tiles as VDP_drawText (PAL0, priority 0), written directly */
static void put_text(const char *s, u16 len, u16 x, u16 y)
{
    vdp_set_addr(x, y);
    while (len--)
        VDP_DATA = TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + (u8)*s++ - 32);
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
        score += (u32)d2 >> 12;
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

/* Format panel row i using obj[i]'s position 'steps' updates from now.
   Object motion depends only on the object's own state, so this is exact. */
static void prep_row(u16 i, u16 steps)
{
    s16 x = obj[i].x, y = obj[i].y, vx = obj[i].vx, vy = obj[i].vy;
    char *p;
    while (steps--)
    {
        x += vx;
        y += vy;
        if (x < 8 || x > W * 8 - 16) vx = -vx;
        if (y < 16 || y > H * 8 - 16) vy = -vy;
    }
    /* "%2u X%5ld Y%5ld" with x*1000/8 == x*125 exactly */
    p = rowbuf[i];
    p = fmt_u(p, i, 2);
    p = fmt_str(p, " X");
    p = fmt_s(p, (s32)x * (s16)125, 5);
    p = fmt_str(p, " Y");
    p = fmt_s(p, (s32)y * (s16)125, 5);
    rowlen[i] = p - rowbuf[i];
}

/* Called after this frame's update: if the panel frame is d (1..12) frames
   ahead, format row d-1 now. Spreads formatting over 12 frames. */
static void prep_rows(void)
{
    u16 d = 0;
    if (tick <= 65523)
    {
        u16 r = (u16)(divu_w((u16)(tick + 12), 60) >> 16);
        if (r < 12) d = 12 - r;
    }
    else
    {
        u16 k;
        for (k = 1; k <= 12; k++)
            if ((divu_w((u16)(tick + k), 60) >> 16) == 0) { d = k; break; }
    }
    if (d) prep_row(d - 1, d);
}

static void draw_panel(void)
{
    u16 i;
    char *p;

    /* "SCORE %8lu HI %8lu" */
    p = line;
    p = fmt_str(p, "SCORE ");
    p = fmt_u(p, score, 8);
    p = fmt_str(p, " HI ");
    p = fmt_u(p, hi, 8);
    put_text(line, p - line, 1, 0);

    for (i = 0; i < NROWS; i++)
        put_text(rowbuf[i], rowlen[i], 22, 2 + i);
}

int main(bool hard)
{
    u16 i;

    planeA = VDP_getBGAAddress();
    planeW = VDP_getPlaneWidth();

    init_objs();
    VDP_drawText("SCORE", 1, 0);

    /* Rows for the panel on frame 0 (state after one update). */
    for (i = 0; i < NROWS; i++) prep_row(i, 1);

    while (TRUE)
    {
        put(px >> 3, py >> 3, ' ');
        move_player();
        update_objs();
        put(px >> 3, py >> 3, '@');
        if ((divu_w(tick, 60) >> 16) == 0) draw_panel();   /* tick % 60 == 0 */
        if (score > hi) hi = score;
        prep_rows();
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
```