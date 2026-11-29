The stutter comes from `draw_panel()`, which runs once every 60 ticks. Those loops cost about 410k cycles, more than three frames. Almost all of that is `sprintf` doing `%ld` formatting plus the 32-bit `*1000L / 8` arithmetic.

The fix makes that work cheap and also trims the per-frame cost, so the panel frame fits in one 128k-cycle frame:

1. **Panel formatting.** A small hand-written formatter replaces `sprintf`. It writes decimals by subtracting powers of ten, with no division or multiply library calls. It reproduces `%2u`, `%5ld` and `%8lu` exactly: right-justified, space-padded, with a leading `-` for negatives, and longer values are not truncated. `x * 1000 / 8` is always exactly `x * 125`, because 1000 divides evenly by 8 and C division truncates toward zero. So it becomes a single 16×16→32 `muls`.
2. **Distance test (line 62).** `dx` and `dy` always fit in 16 bits, so `dx*dx + dy*dy` now uses two `muls.w` instructions. The 80 `__mulsi3` calls per frame, about 25k cycles, mostly go away.
3. **Score (line 64).** `d2` is never negative, so `d2 / 4096` becomes `d2 >> 12`, which gives the same result.

Expected cost: about 55k cycles on a normal frame, and about 100k on a panel frame, which is under the 128k budget. The panel still redraws all 13 lines on the same frame as before, so nothing changes on screen.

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

static const u32 pow10tab[10] =
{
    1000000000UL, 100000000UL, 10000000UL, 1000000UL, 100000UL,
    10000UL, 1000UL, 100UL, 10UL, 1UL
};

/* Writes v (with optional leading '-') right-justified in 'width' chars,
   space padded, like printf "%*lu" / "%*ld". Returns chars written. */
static u16 fmt_num(char *dst, u32 v, u16 width, u16 neg)
{
    char tmp[10];
    u16 n = 0, k, total, len = 0;
    u16 started = 0;

    for (k = 0; k < 10; k++)
    {
        const u32 p = pow10tab[k];
        char d = '0';
        while (v >= p) { v -= p; d++; }
        if (started || d != '0' || k == 9)
        {
            tmp[n++] = d;
            started = 1;
        }
    }

    total = n + (neg ? 1 : 0);
    while (total < width) { dst[len++] = ' '; width--; }
    if (neg) dst[len++] = '-';
    for (k = 0; k < n; k++) dst[len++] = tmp[k];
    return len;
}

static u16 fmt_s32(char *dst, s32 v, u16 width)
{
    if (v < 0) return fmt_num(dst, (u32)(-v), width, 1);
    return fmt_num(dst, (u32)v, width, 0);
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
    const s16 lpx = px, lpy = py;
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
        dx = o->x - lpx;
        dy = o->y - lpy;
        /* 16x16 -> 32 signed multiplies (muls.w), no __mulsi3 */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;   /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void draw_panel(void)
{
    u16 i, n;

    /* "SCORE %8lu HI %8lu" */
    line[0] = 'S'; line[1] = 'C'; line[2] = 'O'; line[3] = 'R'; line[4] = 'E'; line[5] = ' ';
    n = 6;
    n += fmt_num(line + n, score, 8, 0);
    line[n++] = ' '; line[n++] = 'H'; line[n++] = 'I'; line[n++] = ' ';
    n += fmt_num(line + n, hi, 8, 0);
    line[n] = 0;
    VDP_drawText(line, 1, 0);

    for (i = 0; i < 12; i++)
    {
        /* "%2u X%5ld Y%5ld" with x*1000/8 == x*125 exactly */
        n = fmt_num(line, i, 2, 0);
        line[n++] = ' ';
        line[n++] = 'X';
        n += fmt_s32(line + n, (s32)obj[i].x * (s32)(s16)125, 5);
        line[n++] = ' ';
        line[n++] = 'Y';
        n += fmt_s32(line + n, (s32)obj[i].y * (s32)(s16)125, 5);
        line[n] = 0;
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
        if (tick % 60 == 0) draw_panel();
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
```