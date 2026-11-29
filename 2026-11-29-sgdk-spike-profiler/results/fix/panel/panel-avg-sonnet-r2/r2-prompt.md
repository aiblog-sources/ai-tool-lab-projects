I built your version and ran it in the same emulator for 1,200 frames. It still stutters: 20 of its 1,179 game loops took longer than one video frame (20 dropped frames; the busiest loop used 160,297 cycles, one NTSC frame is 128,005).

Line profile of your version (average cycles per game loop by source line over the whole run):

busy cycles per loop: median 52,532 (41% of a frame), p90 52,602, p99 157,852, max 160,297 (125%); budget 128,005
 1.   28,906 /loop  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
 2.    4,087 /loop  src/main.c:107  d2 = (s32)dx * dx + (s32)dy * dy;   /* muls.w x2 */
 3.    3,462 /loop  src/main.c:155  SYS_doVBlankProcess();
 4.    2,561 /loop  src/main.c:109  score += (u32)d2 >> 12;             /* d2 >= 0, == d2 / 40
 5.    1,780 /loop  src/main.c:108  if (d2 < 256) { hits++; score += 10; }
 6.    1,763 /loop  src/main.c:100  put(o->x >> 3, o->y >> 3, ' ');
 7.    1,603 /loop  src/main.c:102  o->y += o->vy;
 8.    1,352 /loop  src/main.c:101  o->x += o->vx;

Make it stop dropping frames without changing what the game does or how it looks. Reply with the full main.c in one ```c code block.

Your main.c:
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
