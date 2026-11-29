The frame drops happen once a second, at `tick % 60 == 0`, when `draw_panel()` runs. It calls `sprintf` 13 times, and each call formats 32-bit numbers. On a 68000, newlib's `sprintf` divides by 10 for every digit using libgcc's software 32-bit division routine (`__udivsi3`), which is slow. On top of that, `sprintf` itself has a lot of overhead. Those 13 calls together cost more than the frame time left after the normal game loop.

Changes:

1. **Panel formatting:** I replaced `sprintf` with a small formatter that uses the 68000's own `divu.w` instruction. A 32-bit value is divided by 10 with at most two hardware divides. The output keeps the same widths, padding and sign handling as `%8lu`, `%2u` and `%5ld`, so the text on screen is identical.
2. **Panel X/Y values:** `x*1000/8` is exactly `x*125`, because 1000 is divisible by 8. It is now one 16×16→32 `muls` instead of a 32-bit multiply plus divide.
3. **Distance check in `update_objs`:** this runs 40 times every frame. `dx*dx` and `dy*dy` were 32×32 multiplies (`__mulsi3` calls). They are now `muls.w`, which is safe because |dx| and |dy| are at most about 320. `d2/4096` became `d2>>12`, which is exact since `d2 ≥ 0`.
4. **`tick % 60`:** this now uses `divu.w`. I kept it based on `tick` rather than a separate counter, so the panel still refreshes on the same frames, including when the 16-bit `tick` wraps around.

The game logic, the timing of panel updates, and the output on screen are unchanged.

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
        u32 rh = divu_w(h, 10);               /* quotient of high word fits */
        u32 lo = ((rh >> 16) << 16) | (u16)n; /* rem_hi:low_word, < 10*65536 */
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
        /* 16x16->32 multiplies (muls.w) instead of 32-bit __mulsi3 */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;   /* d2 >= 0, same as d2 / 4096 */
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
    p = fmt_u(p, score, 8);
    p = fmt_str(p, " HI ");
    p = fmt_u(p, hi, 8);
    *p = 0;
    VDP_drawText(line, 1, 0);

    for (i = 0; i < 12; i++)
    {
        /* "%2u X%5ld Y%5ld" with x*1000/8 == x*125 exactly */
        p = line;
        p = fmt_u(p, i, 2);
        p = fmt_str(p, " X");
        p = fmt_s(p, (s32)obj[i].x * (s16)125, 5);
        p = fmt_str(p, " Y");
        p = fmt_s(p, (s32)obj[i].y * (s16)125, 5);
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
        if ((divu_w(tick, 60) >> 16) == 0) draw_panel();   /* tick % 60 == 0 */
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
```