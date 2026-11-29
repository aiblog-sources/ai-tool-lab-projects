The stutter comes from `draw_panel()`, which runs once every 60 frames. That matches the profile: p99 and max are about 410k cycles, while the median is 74k.

Its 13 `sprintf` calls format 32-bit numbers with `%lu` and `%ld`. The 68000 has no 32-bit divide instruction, so each digit costs a slow software division. The `* 1000L / 8` arguments also use a software 32-bit multiply and divide. Together this puts about 335k extra cycles into one frame.

**Changes (same behavior, same output on screen):**

1. **Panel formatting:** a small formatter replaces `sprintf` and gives the same output, including field widths and `-` signs.
   - It turns 32-bit values into decimal digits with two hardware `divu.w` instructions per digit, splitting the number into 16-bit halves.
   - `x * 1000 / 8` is exactly `x * 125` because `x*1000` is always divisible by 8. That is a single 16×16 hardware multiply (`muls.w`).
2. **Distance math (line 62):** `dx` and `dy` always fit in 16 bits, so `dx*dx + dy*dy` now uses `muls.w` instead of the `__mulsi3` library call.
3. **Score update (line 64):** `d2` is never negative, so `d2 / 4096` is exactly `d2 >> 12`.

The panel frame should now be well under the 128k-cycle budget, and normal frames also get faster.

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

/* hardware divu.w: low word = quotient, high word = remainder
   (caller guarantees the quotient fits in 16 bits) */
static inline u32 hw_divu(u32 dividend, u16 divisor)
{
    u32 r = dividend;
    __asm__ ("divu.w %1,%0" : "+d"(r) : "d"(divisor) : "cc");
    return r;
}

/* *n /= 10, returns remainder; uses two 16-bit hardware divides */
static inline u16 divmod10(u32 *n)
{
    u32 v = *n;
    u32 a = hw_divu(v >> 16, 10);            /* high half */
    u16 qh = (u16)a;
    u32 b = hw_divu((a & 0xFFFF0000) | (v & 0xFFFF), 10); /* rem:low */
    *n = ((u32)qh << 16) | (u16)b;
    return (u16)(b >> 16);
}

/* right-aligned decimal like printf "%*lu" / "%*ld" */
static char *fmt_num(char *p, u32 v, u16 width, u16 neg)
{
    char tmp[12];
    u16 n = 0;
    do { tmp[n++] = '0' + divmod10(&v); } while (v);
    if (neg) tmp[n++] = '-';
    while (width > n) { *p++ = ' '; width--; }
    while (n) *p++ = tmp[--n];
    return p;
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
        d2 = (s32)dx * dx + (s32)dy * dy;   /* muls.w x2 */
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;             /* d2 >= 0, == d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void draw_panel(void)
{
    u16 i;
    char *p;

    /* "SCORE %8lu HI %8lu" */
    p = fmt_str(line, "SCORE ");
    p = fmt_num(p, score, 8, 0);
    p = fmt_str(p, " HI ");
    p = fmt_num(p, hi, 8, 0);
    *p = 0;
    VDP_drawText(line, 1, 0);

    for (i = 0; i < 12; i++)
    {
        /* "%2u X%5ld Y%5ld" with x*1000/8 == x*125 exactly */
        p = fmt_num(line, i, 2, 0);
        *p++ = ' ';
        *p++ = 'X';
        p = fmt_s32(p, (s32)obj[i].x * (s16)125, 5);
        *p++ = ' ';
        *p++ = 'Y';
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