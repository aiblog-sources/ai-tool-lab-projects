The stutter comes from `draw_panel()`. Every 60 frames it makes 13 `sprintf` calls with `%ld` and `%lu`. On the 68000, each of those numbers is turned into text using slow 32-bit division routines. The value `obj[i].x * 1000L / 8` adds another 32-bit multiply and divide. All of this happens in one frame, and the loop runs past the vblank.

**Panel fixes (the cause of the dropped frames):**
- `x * 1000 / 8` always equals `x * 125` exactly, because 1000 = 8 × 125. So the divide is not needed.
- A small number formatter replaces `sprintf`. It finds each digit by subtracting powers of ten, so it never divides. It produces exactly the same text as the original formats: `%2u`, `%5ld` and `%8lu`, padded with spaces, with a `-` sign for negative numbers.

**Per-frame savings in `update_objs` (not the cause, but cheap headroom):**
- `dx` and `dy` always fit in 16 bits, so the squares can use the 68000's native `muls.w` instruction. Before, they called a 32-bit multiply routine.
- `d2` is never negative, so `d2 / 4096` can be a plain shift (`>> 12`) with the same result.

The game logic, the numbers shown and the screen layout are unchanged.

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
        p = put_num(p, i, 2, FALSE);
        p = put_str(p, " X");
        p = put_s32(p, (s32)obj[i].x * 125, 5);   /* == x * 1000 / 8 exactly */
        p = put_str(p, " Y");
        p = put_s32(p, (s32)obj[i].y * 125, 5);   /* == y * 1000 / 8 exactly */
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
        if (tick % 60 == 0) draw_panel();
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
```