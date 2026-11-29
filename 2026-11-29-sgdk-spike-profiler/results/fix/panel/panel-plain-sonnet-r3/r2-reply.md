The stutter comes from `draw_panel()`. It runs every 60th loop, and nearly all of its cost is decimal formatting. Each call formats 24 coordinate values (`x*125`, `y*125`) and 12 row indices with the repeated-subtraction loop. That loop runs once per unit of each digit, so a value like 19375 takes about 25 iterations plus overhead for all 10 digit positions. The total comes to tens of thousands of cycles in one frame, which pushes that loop past 128,005.

The fix removes that work from the panel frame without changing any output:

- **Coordinate text is a ROM lookup table.** Positions stay in a small range (roughly 4 to 314). A 512-entry table of the right-aligned `"%5ld"` text for `v*125` is built at compile time from constant expressions. At run time each value is a 5-byte copy. Values outside 0..511 still use the old exact formatter, so the output stays the same for any value.
- **Row prefixes (`" 0 X"` to `"11 X"`) are written directly** instead of being formatted.
- **The `tick % 60` check uses a counter**, which avoids a modulo every frame. The counter resets when `tick` wraps at 65536, so the panel still draws on exactly the same loops as before.
- Score/HI formatting, the simulation, the draw order and all VDP writes are unchanged, so every frame shows the same thing.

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
static u16 panel_cnt;          /* always equals tick % 60 */
static char line[40];

static const u32 pow10tab[10] =
{
    1000000000UL, 100000000UL, 10000000UL, 1000000UL, 100000UL,
    10000UL, 1000UL, 100UL, 10UL, 1UL
};

/* Compile-time table: text of (x * 125) formatted as "%5ld" for x = 0..511.
   (x*125 <= 63875, always at most 5 digits.) */
typedef struct { char c[5]; } Txt5;

#define CV(x)      ((long)(x) * 125L)
#define CDG(x, p)  (CV(x) >= (p) ? (char)('0' + (CV(x) / (p)) % 10) : ' ')
#define CE(x)      {{ CDG(x, 10000L), CDG(x, 1000L), CDG(x, 100L), CDG(x, 10L), \
                      (char)('0' + CV(x) % 10) }},
#define CR4(x)     CE(x) CE((x) + 1) CE((x) + 2) CE((x) + 3)
#define CR16(x)    CR4(x) CR4((x) + 4) CR4((x) + 8) CR4((x) + 12)
#define CR64(x)    CR16(x) CR16((x) + 16) CR16((x) + 32) CR16((x) + 48)
#define CR256(x)   CR64(x) CR64((x) + 64) CR64((x) + 128) CR64((x) + 192)

static const Txt5 coord_txt[512] = { CR256(0) CR256(256) };

/* Writes v as decimal, right-aligned in 'width' chars (space padded),
   with a leading '-' if neg. Same output as printf "%*lu"/"%*ld".
   Uses only subtraction: no division. Returns pointer past the last char. */
static char *put_num(char *p, u32 v, u16 width, bool neg)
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
        if (d != '0' || started || k == 9)
        {
            tmp[n++] = d;
            started = TRUE;
        }
    }
    while (width > n) { *p++ = ' '; width--; }
    for (k = 0; k < n; k++) *p++ = tmp[k];
    return p;
}

static char *put_s32(char *p, s32 v, u16 width)
{
    if (v < 0) return put_num(p, (u32)(-v), width, TRUE);
    return put_num(p, (u32)v, width, FALSE);
}

/* Same output as put_s32(p, (s32)c * 125, 5), using the table when possible. */
static char *put_coord(char *p, s16 c)
{
    if ((u16)c < 512)
    {
        const char *s = coord_txt[(u16)c].c;
        p[0] = s[0]; p[1] = s[1]; p[2] = s[2]; p[3] = s[3]; p[4] = s[4];
        return p + 5;
    }
    return put_s32(p, (s32)c * 125, 5);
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
        /* 16x16 -> 32 multiplies (muls.w) instead of 32-bit multiply calls */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;   /* d2 >= 0, identical to d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void draw_panel(void)
{
    u16 i;
    char *p;

    p = line;
    p = put_str(p, "SCORE ");
    p = put_num(p, score, 8, FALSE);
    p = put_str(p, " HI ");
    p = put_num(p, hi, 8, FALSE);
    *p = 0;
    VDP_drawText(line, 1, 0);

    for (i = 0; i < 12; i++)
    {
        p = line;
        /* "%2d" for i in 0..11 */
        if (i < 10) { p[0] = ' '; p[1] = '0' + i; }
        else        { p[0] = '1'; p[1] = '0' + (i - 10); }
        p[2] = ' ';
        p[3] = 'X';
        p += 4;
        p = put_coord(p, obj[i].x);   /* == x * 1000 / 8 exactly */
        p[0] = ' ';
        p[1] = 'Y';
        p += 2;
        p = put_coord(p, obj[i].y);   /* == y * 1000 / 8 exactly */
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
        if (panel_cnt == 0) draw_panel();
        if (score > hi) hi = score;
        tick++;
        /* keep panel_cnt == tick % 60, including when tick wraps to 0 */
        if (tick == 0 || ++panel_cnt == 60) panel_cnt = 0;
        SYS_doVBlankProcess();
    }
    return 0;
}
```