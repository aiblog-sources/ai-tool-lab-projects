The stutter comes from `draw_panel()`. 1,200 frames ÷ 60 = 20, which matches the 20 dropped frames exactly. Every 60th loop formats and draws 13 lines of text on top of the normal per-frame work, and that pushes the loop to about 168k cycles against a 128k budget.

The fix keeps the same text and values but spreads the panel work across frames:

1. **Snapshot, then draw in pieces.** On the frame where the panel used to be drawn (`tick % 60 == 0`), the code copies the values the panel shows: `score`, `hi` and the 12 objects' x/y. Copying them costs almost nothing. That frame draws the SCORE/HI line and row 0. Each of the next 11 frames draws one more row from the snapshot. Every line shows the same numbers the old code showed, and the whole panel is finished 11 frames (under 0.2 s) after it used to be. The next refresh is 60 frames away, so the batches never overlap.
2. **Cheaper number formatting.** Any value that fits in 16 bits uses a single `divu.w` per digit instead of two. All the X/Y numbers (at most about 308×125) take this path. Larger values such as the score still use the exact 32-bit routine.

The movement, scoring, collision logic, `hi` handling and screen layout are unchanged.

```c
#include <genesis.h>

#define NOBJ 40
#define W 40
#define H 28
#define PANEL_ROWS 12

typedef struct { s16 x, y, vx, vy; u16 ch; } Obj;

static Obj obj[NOBJ];
static s16 px = 160, py = 112;
static u32 seed = 1;
static u32 score, hi = 50000;
static u16 tick, hits;
static char line[40];

/* Panel snapshot: values captured on the frame the panel is due,
   then rendered a row at a time so no single frame does all the work. */
static u32 snap_score, snap_hi;
static s16 snap_x[PANEL_ROWS], snap_y[PANEL_ROWS];
static u16 panel_next = PANEL_ROWS;   /* == PANEL_ROWS -> idle */

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

static void put(u16 x, u16 y, char c)
{
    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + c - 32), x, y);
}

/* ---------- fast number formatting (no libgcc 32-bit division) ---------- */

/* divu.w: 32/16 -> low word = quotient, high word = remainder.
   Caller guarantees the quotient fits in 16 bits. */
static inline u32 hw_divu(u32 n, u16 d)
{
    __asm__ ("divu.w %1,%0" : "+d" (n) : "d" (d) : "cc");
    return n;
}

/* *v /= 10, returns remainder. Two hardware divides, exact for any u32. */
static inline u16 div10(u32 *v)
{
    u32 a = hw_divu((u16)(*v >> 16), 10);          /* high word / 10 */
    u16 qh = (u16)a;
    u16 r  = (u16)(a >> 16);
    u32 b = hw_divu(((u32)r << 16) | (u16)*v, 10); /* (r:low) / 10, fits 16 bits */
    *v = ((u32)qh << 16) | (u16)b;
    return (u16)(b >> 16);
}

/* Right-aligned, space padded to 'width', like printf "%*lu" / "%*ld". */
static char *put_num(char *p, s32 val, u16 width, u16 is_signed)
{
    char tmp[12];
    u16 n = 0;
    u16 neg = is_signed && (val < 0);
    u32 v = neg ? (u32)(-val) : (u32)val;

    if (v <= 0xFFFF)
    {
        /* 16-bit fast path: one divu per digit */
        u16 w = (u16)v;
        do {
            u32 qr = hw_divu(w, 10);
            tmp[n++] = '0' + (u16)(qr >> 16);
            w = (u16)qr;
        } while (w);
    }
    else
    {
        do { tmp[n++] = '0' + div10(&v); } while (v);
    }
    if (neg) tmp[n++] = '-';
    while (width > n) { *p++ = ' '; width--; }
    while (n) *p++ = tmp[--n];
    return p;
}

static char *put_str(char *p, const char *s)
{
    while (*s) *p++ = *s++;
    return p;
}

/* ----------------------------------------------------------------------- */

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
        /* 16x16 -> 32 muls.w instead of software 32x32 multiply */
        d2 = (s32)dx * dx + (s32)dy * dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;     /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void panel_snapshot(void)
{
    u16 i;
    snap_score = score;
    snap_hi = hi;
    for (i = 0; i < PANEL_ROWS; i++)
    {
        snap_x[i] = obj[i].x;
        snap_y[i] = obj[i].y;
    }
}

static void panel_header(void)
{
    char *p;
    /* "SCORE %8lu HI %8lu" */
    p = put_str(line, "SCORE ");
    p = put_num(p, (s32)snap_score, 8, FALSE);
    p = put_str(p, " HI ");
    p = put_num(p, (s32)snap_hi, 8, FALSE);
    *p = 0;
    VDP_drawText(line, 1, 0);
}

static void panel_row(u16 i)
{
    char *p;
    /* "%2u X%5ld Y%5ld" with x*1000/8 == x*125 (exact) */
    s32 xv = (s32)snap_x[i] * (s16)125;
    s32 yv = (s32)snap_y[i] * (s16)125;
    p = put_num(line, i, 2, FALSE);
    p = put_str(p, " X");
    p = put_num(p, xv, 5, TRUE);
    p = put_str(p, " Y");
    p = put_num(p, yv, 5, TRUE);
    *p = 0;
    VDP_drawText(line, 22, 2 + i);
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
        if (tick % 60 == 0)
        {
            /* same moment, same values as the old draw_panel() */
            panel_snapshot();
            panel_header();
            panel_row(0);
            panel_next = 1;
        }
        else if (panel_next < PANEL_ROWS)
        {
            panel_row(panel_next++);
        }
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
```