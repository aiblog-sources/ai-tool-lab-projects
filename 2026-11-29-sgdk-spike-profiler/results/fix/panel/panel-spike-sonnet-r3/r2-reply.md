The spike comes from `draw_panel()`. Every 60th frame it formats 25 numbers and calls `VDP_drawText` 13 times, all in one loop. That adds about 107k cycles to a frame that already uses about 53k, so that loop overruns the 128k budget.

The fix spreads that work over the next 13 frames:

- **Values:** at `tick % 60 == 0`, the code copies the values the panel shows: score, hi, and the positions of the first 12 objects. It copies them at the same point in the loop as before, so the panel shows exactly the same numbers.
- **Drawing:** the panel then draws one line per frame. The SCORE/HI line goes on the snapshot frame itself, and rows 0–11 go on the following 12 frames.
- **Cost:** each frame now does at most one line, about 3k cycles for `VDP_drawText` plus about 5k for formatting. The worst loop should be around 61k cycles, under half a frame.

Game logic, text layout, characters and positions are unchanged. The only visible difference is that the 12 coordinate rows appear one per frame over 12 frames (about 0.2 s) instead of all at once. The numbers they show are the ones from the snapshot frame.

```c
#include <genesis.h>

#define NOBJ 40
#define W 40
#define H 28

#define PANEL_ROWS 12
#define PANEL_LINES (PANEL_ROWS + 1)   /* header + 12 object rows */

typedef struct { s16 x, y, vx, vy; u16 ch; } Obj;

static Obj obj[NOBJ];
static s16 px = 160, py = 112;
static u32 seed = 1;
static u32 score, hi = 50000;
static u16 tick, hits;
static char line[40];

/* Panel snapshot: values captured on the refresh frame, drawn over
   the following frames (one text line per frame). */
static u32 snap_score, snap_hi;
static s16 snap_x[PANEL_ROWS], snap_y[PANEL_ROWS];
static u16 panel_line = PANEL_LINES;   /* PANEL_LINES = nothing pending */

static const u32 pow10tab[10] =
{
    1000000000UL, 100000000UL, 10000000UL, 1000000UL, 100000UL,
    10000UL, 1000UL, 100UL, 10UL, 1UL
};

/* Right-aligned decimal formatting, space padded to 'width' (like %Nu / %Nld).
   Uses repeated subtraction instead of 32-bit division. Returns end pointer. */
static char *fmt_num(char *p, u32 v, bool neg, u16 width)
{
    char tmp[11];
    u16 n = 0;
    u16 k;
    u16 total;
    bool started = FALSE;

    for (k = 0; k < 10; k++)
    {
        const u32 pw = pow10tab[k];
        char d = '0';
        while (v >= pw) { v -= pw; d++; }
        if (started || d != '0' || k == 9)
        {
            tmp[n++] = d;
            started = TRUE;
        }
    }

    total = n + (neg ? 1 : 0);
    while (total < width) { *p++ = ' '; total++; }
    if (neg) *p++ = '-';
    for (k = 0; k < n; k++) *p++ = tmp[k];
    return p;
}

static char *fmt_s32(char *p, s32 v, u16 width)
{
    if (v < 0) return fmt_num(p, (u32)0 - (u32)v, TRUE, width);
    return fmt_num(p, (u32)v, FALSE, width);
}

static char *put_str(char *p, const char *s)
{
    while (*s) *p++ = *s++;
    return p;
}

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
        s16 dx, dy;
        s32 d2;
        put(o->x >> 3, o->y >> 3, ' ');
        o->x += o->vx;
        o->y += o->vy;
        if (o->x < 8 || o->x > W * 8 - 16) o->vx = -o->vx;
        if (o->y < 16 || o->y > H * 8 - 16) o->vy = -o->vy;
        dx = o->x - px;
        dy = o->y - py;
        /* 16x16->32 multiplies (muls.w) instead of __mulsi3 */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)(d2 >> 12);   /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

/* Capture exactly the values the panel would have shown this frame. */
static void snapshot_panel(void)
{
    u16 i;
    snap_score = score;
    snap_hi = hi;
    for (i = 0; i < PANEL_ROWS; i++)
    {
        snap_x[i] = obj[i].x;
        snap_y[i] = obj[i].y;
    }
    panel_line = 0;
}

/* Format and draw one panel line from the snapshot. */
static void draw_panel_line(u16 n)
{
    char *p = line;

    if (n == 0)
    {
        /* "SCORE %8lu HI %8lu" */
        p = put_str(p, "SCORE ");
        p = fmt_num(p, snap_score, FALSE, 8);
        p = put_str(p, " HI ");
        p = fmt_num(p, snap_hi, FALSE, 8);
        *p = 0;
        VDP_drawText(line, 1, 0);
    }
    else
    {
        const u16 i = n - 1;
        /* "%2u X%5ld Y%5ld" with x*1000/8 == x*125 exactly */
        p = fmt_num(p, i, FALSE, 2);
        p = put_str(p, " X");
        p = fmt_s32(p, (s32)snap_x[i] * 125, 5);
        p = put_str(p, " Y");
        p = fmt_s32(p, (s32)snap_y[i] * 125, 5);
        *p = 0;
        VDP_drawText(line, 22, 2 + i);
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
        if (tick % 60 == 0) snapshot_panel();
        if (panel_line < PANEL_LINES)
        {
            draw_panel_line(panel_line);
            panel_line++;
        }
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
```