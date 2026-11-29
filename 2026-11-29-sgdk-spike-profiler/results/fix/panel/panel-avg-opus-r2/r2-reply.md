The dropped frames come from the panel redraw, not from the per-frame lines in the profile. 20 drops in 1,200 frames is exactly once every 60 frames, which matches `tick % 60 == 0`. On those frames `draw_panel()` formats and draws 13 text lines in one go. That adds about 105k cycles on top of the normal ~53k, giving the ~157k p99/max. The averaged line profile spreads that cost over 60 loops, so it doesn't show up near the top.

**Fix:** at `tick % 60 == 0`, copy the panel's values (score, hi and the first 12 objects' positions) at the same point in the loop as before. Then format and draw one panel row per frame over the next 13 frames: the score line first, then object rows 0 to 11. Each frame now carries about 1/13 of the panel cost, a few thousand cycles. That keeps every loop well under the 128,005-cycle budget.

**What stays the same:** the game logic, the values shown and the layout. **What changes:** the 13 rows no longer change in the same frame. The panel refreshes from top to bottom over about 0.2 s, still once a second. The numbers shown are the same ones the old version would have shown.

```c
#include <genesis.h>

#define NOBJ 40
#define W 40
#define H 28
#define PANEL_ROWS 12
#define PANEL_IDLE 0xFFFF

typedef struct { s16 x, y, vx, vy; u16 ch; } Obj;

static Obj obj[NOBJ];
static s16 px = 160, py = 112;
static u32 seed = 1;
static u32 score, hi = 50000;
static u16 tick, hits;
static char line[40];

/* Panel snapshot: values captured at the same point the original
   draw_panel() read them, then drawn one row per frame. */
static u32 snap_score, snap_hi;
static s16 snap_x[PANEL_ROWS], snap_y[PANEL_ROWS];
static u16 panel_row = PANEL_IDLE;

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

static void put(u16 x, u16 y, char c)
{
    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + c - 32), x, y);
}

/* Format unsigned value right-aligned, space padded to 'width' (like %*lu).
   Division-free: digits by repeated subtraction. Returns end pointer. */
static char *fmt_num(char *p, u32 v, bool neg, u16 width)
{
    char tmp[12];
    u16 n = 0;
    u16 k;
    bool started = FALSE;

    if (neg) tmp[n++] = '-';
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
    while (width > n) { *p++ = ' '; width--; }
    for (k = 0; k < n; k++) *p++ = tmp[k];
    return p;
}

static char *fmt_s32(char *p, s32 v, u16 width)
{
    if (v < 0) return fmt_num(p, (u32)(-v), TRUE, width);
    return fmt_num(p, (u32)v, FALSE, width);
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
        score += (u32)d2 >> 12;   /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

/* Capture everything the panel shows, at the exact point the original
   draw_panel() ran (before the hi-score update of this frame). */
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
    panel_row = 0;
}

/* Draw one panel row per call: row 0 = score line, rows 1..12 = objects. */
static void panel_step(void)
{
    char *p;

    if (panel_row == 0)
    {
        /* "SCORE %8lu HI %8lu" */
        p = fmt_str(line, "SCORE ");
        p = fmt_num(p, snap_score, FALSE, 8);
        p = fmt_str(p, " HI ");
        p = fmt_num(p, snap_hi, FALSE, 8);
        *p = 0;
        VDP_drawText(line, 1, 0);
    }
    else
    {
        const u16 i = panel_row - 1;
        /* "%2u X%5ld Y%5ld" with x*1000/8 == x*125 exactly */
        s32 vx = (s32)((s16)snap_x[i] * (s16)125);
        s32 vy = (s32)((s16)snap_y[i] * (s16)125);
        vx = (s32)snap_x[i] * 125;
        vy = (s32)snap_y[i] * 125;
        p = fmt_num(line, i, FALSE, 2);
        *p++ = ' ';
        *p++ = 'X';
        p = fmt_s32(p, vx, 5);
        *p++ = ' ';
        *p++ = 'Y';
        p = fmt_s32(p, vy, 5);
        *p = 0;
        VDP_drawText(line, 22, 2 + i);
    }

    panel_row++;
    if (panel_row > PANEL_ROWS) panel_row = PANEL_IDLE;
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
        if (tick % 60 == 0) panel_snapshot();
        if (panel_row != PANEL_IDLE) panel_step();
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
```

For the next profile, check the max/p99 per loop, not the averages, since that's where periodic spikes show up. With this change, the panel frames should be only a few thousand cycles above the ~53k median.