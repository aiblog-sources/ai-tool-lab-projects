The stutter comes from `draw_panel()`. Once every 60 frames it makes 13 `sprintf` calls with `%lu`/`%ld`, and it also does `(s32)x * 1000L`. On the 68000 every 32-bit divide and multiply goes through slow libgcc routines (`__udivsi3`, `__mulsi3`), so that one frame runs far past the frame budget.

The fixes below give the same output with much less work per frame:

1. **No `sprintf` in the panel.** A small decimal formatter gets each digit with two hardware `divu.w #10` instructions. It pads with spaces and right-aligns like `%8lu`, `%5ld` and `%2u`, so the text is identical.
2. **`x * 1000 / 8` becomes `x * 125`.** This is exact because 1000 is divisible by 8. It is done as a 16×16→32 `muls` instead of a call to `__mulsi3`.
3. **Cheaper collision math in the per-frame loop.** `dx*dx + dy*dy` now uses 16-bit operands, so it compiles to `muls.w` instead of 80 `__mulsi3` calls per frame. `d2 / 4096` becomes a shift, which gives the same result because `d2` is never negative.

The game logic, the update order, and the screen output are unchanged.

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

static void put(u16 x, u16 y, char c)
{
    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + c - 32), x, y);
}

/* Hardware 32/16 divide by 10: returns (remainder << 16) | quotient.
   Caller guarantees the quotient fits in 16 bits. */
static inline u32 divu10(u32 v)
{
    __asm__ ("divu.w #10,%0" : "+d" (v));
    return v;
}

/* Write unsigned value 'v' (optionally negative) right-aligned in 'width'
   characters, space padded - same output as printf %*lu / %*ld. */
static char *fmt_num(char *p, u32 v, u16 neg, u16 width)
{
    char tmp[11];
    u16 n = 0;
    u16 len;

    do
    {
        u32 r1 = divu10(v >> 16);                         /* high word / 10 */
        u16 qh = (u16)r1;
        u16 rh = (u16)(r1 >> 16);
        u32 r2 = divu10(((u32)rh << 16) | (v & 0xFFFF));  /* (rem:low) / 10 */
        tmp[n++] = '0' + (u16)(r2 >> 16);
        v = ((u32)qh << 16) | (u16)r2;
    } while (v);

    len = n + (neg ? 1 : 0);
    while (width > len) { *p++ = ' '; width--; }
    if (neg) *p++ = '-';
    while (n) *p++ = tmp[--n];
    return p;
}

static char *fmt_s32(char *p, s32 v, u16 width)
{
    if (v < 0) return fmt_num(p, (u32)(-v), 1, width);
    return fmt_num(p, (u32)v, 0, width);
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
        /* 16x16 -> 32 multiplies (muls.w) instead of __mulsi3 */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;          /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void draw_panel(void)
{
    u16 i;
    char *p;

    /* "SCORE %8lu HI %8lu" */
    p = fmt_str(line, "SCORE ");
    p = fmt_num(p, score, 0, 8);
    p = fmt_str(p, " HI ");
    p = fmt_num(p, hi, 0, 8);
    *p = 0;
    VDP_drawText(line, 1, 0);

    for (i = 0; i < 12; i++)
    {
        /* "%2u X%5ld Y%5ld" with value*1000/8 == value*125 (exact) */
        p = fmt_num(line, i, 0, 2);
        p = fmt_str(p, " X");
        p = fmt_s32(p, (s32)obj[i].x * (s16)125, 5);
        p = fmt_str(p, " Y");
        p = fmt_s32(p, (s32)obj[i].y * (s16)125, 5);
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