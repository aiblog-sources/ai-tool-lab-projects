The spike happens every 60th loop, when `draw_panel()` formats and draws 13 lines on top of the normal ~53.5k-cycle loop.

**Why I didn't spread the panel across several frames:** the panel shares `BG_A` with the moving objects. If its lines were drawn over later frames, the overlap between panel text and objects would change on screen. So all drawing still happens in the same frame, in the same order. Instead, the panel frame itself is made cheaper.

**Number formatting (~57k cycles → a few k):**
- **Coordinate fields (36 per panel):** these print `x*125` and `y*125`, and the positions stay in a small range. Their 5-character right-aligned strings are now in a 512-entry table built once at startup. Each field is then a 5-byte copy.
- **Table build:** it adds 125 to a 5-digit counter in decimal, so it costs almost nothing. Values outside 0..511 fall back to the exact old formatting code.
- **Index field (`%2u`, 0..11):** written directly as two characters.
- **Score and hi:** `fmt_num` now starts at the first significant power of ten. It no longer loops over all ten, and its output is unchanged.

**What stays the same:** `VDP_drawText` is still called with identical strings at identical positions, so the panel's look and its write order are unchanged.

**Expected cost:** the panel loop should drop from ~160k to roughly 100k cycles, under the 128,005-cycle budget. I haven't run it, so the profiler will confirm.

```c
#include <genesis.h>

#define NOBJ 40
#define W 40
#define H 28

#define XTAB_N 512

typedef struct { s16 x, y, vx, vy; u16 ch; } Obj;

static Obj obj[NOBJ];
static s16 px = 160, py = 112;
static u32 seed = 1;
static u32 score, hi = 50000;
static u16 tick, hits;
static char line[40];

/* xtab[v] = v*125 printed right-aligned in 5 chars (same as "%5ld") */
static char xtab[XTAB_N][5];

static const u32 pow10tab[10] =
{
    1000000000UL, 100000000UL, 10000000UL, 1000000UL, 100000UL,
    10000UL, 1000UL, 100UL, 10UL, 1UL
};

/* Writes v right-aligned in 'width' chars (like %*lu / %*ld), returns end pointer. */
static char *fmt_num(char *p, u32 v, u16 width, u16 neg)
{
    char tmp[10];
    u16 n = 0;
    u16 k = 0;
    u16 total;

    /* skip leading powers that are larger than v (they would be leading zeros) */
    while (k < 9 && v < pow10tab[k]) k++;

    for (; k < 10; k++)
    {
        const u32 pw = pow10tab[k];
        char d = '0';
        while (v >= pw) { v -= pw; d++; }
        tmp[n++] = d;
    }

    total = n + (neg ? 1 : 0);
    while (total < width) { *p++ = ' '; total++; }
    if (neg) *p++ = '-';
    for (k = 0; k < n; k++) *p++ = tmp[k];
    return p;
}

static char *fmt_u32(char *p, u32 v, u16 width)
{
    return fmt_num(p, v, width, 0);
}

static char *fmt_s32(char *p, s32 v, u16 width)
{
    if (v < 0) return fmt_num(p, (u32)(-v), width, 1);
    return fmt_num(p, (u32)v, width, 0);
}

static char *fmt_str(char *p, const char *s)
{
    while (*s) *p++ = *s++;
    return p;
}

/* "%5ld" of v*125, table-driven for the normal coordinate range */
static char *fmt_x125(char *p, s16 v)
{
    if ((u16)v < XTAB_N)
    {
        const char *t = xtab[v];
        p[0] = t[0]; p[1] = t[1]; p[2] = t[2]; p[3] = t[3]; p[4] = t[4];
        return p + 5;
    }
    return fmt_s32(p, (s32)v * 125, 5);
}

static void init_xtab(void)
{
    /* decimal counter of v*125, most significant digit first */
    u16 d[5] = { 0, 0, 0, 0, 0 };
    u16 v, k;

    for (v = 0; v < XTAB_N; v++)
    {
        u16 lead = 1;
        for (k = 0; k < 5; k++)
        {
            if (lead && d[k] == 0 && k < 4) xtab[v][k] = ' ';
            else { lead = 0; xtab[v][k] = '0' + d[k]; }
        }

        /* add 125 */
        d[4] += 5; d[3] += 2; d[2] += 1;
        for (k = 4; k > 0; k--)
        {
            if (d[k] >= 10) { d[k] -= 10; d[k - 1]++; }
        }
    }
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
        /* positions stay well inside s16 range, so the deltas fit in s16
           and 16x16->32 multiplies (muls.w) give the exact same result */
        dx = o->x - px;
        dy = o->y - py;
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += d2 / 4096;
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
    p = fmt_u32(p, score, 8);
    p = fmt_str(p, " HI ");
    p = fmt_u32(p, hi, 8);
    *p = 0;
    VDP_drawText(line, 1, 0);

    for (i = 0; i < 12; i++)
    {
        /* "%2u X%5ld Y%5ld" with x*1000/8 == x*125 exactly */
        p = line;
        if (i < 10) { *p++ = ' '; *p++ = '0' + i; }
        else        { *p++ = '1'; *p++ = '0' + (i - 10); }
        *p++ = ' '; *p++ = 'X';
        p = fmt_x125(p, obj[i].x);
        *p++ = ' '; *p++ = 'Y';
        p = fmt_x125(p, obj[i].y);
        *p = 0;
        VDP_drawText(line, 22, 2 + i);
    }
}

int main(bool hard)
{
    init_xtab();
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