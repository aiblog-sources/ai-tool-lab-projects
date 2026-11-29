I built your version and ran it in the same emulator for 1,200 frames. It still stutters: 20 of its 1,179 game loops took longer than one video frame (20 dropped frames; the busiest loop used 166,140 cycles, one NTSC frame is 128,005).

Line profile of your version (average cycles per game loop by source line over the whole run):

busy cycles per loop: median 52,538 (41% of a frame), p90 52,608, p99 163,691, max 166,140 (130%); budget 128,005
 1.   28,910 /loop  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
 2.    4,087 /loop  src/main.c:112  d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
 3.    3,463 /loop  src/main.c:162  SYS_doVBlankProcess();
 4.    2,561 /loop  src/main.c:114  score += (u32)d2 >> 12;   /* d2 >= 0, same as d2 / 4096 */
 5.    1,780 /loop  src/main.c:113  if (d2 < 256) { hits++; score += 10; }
 6.    1,763 /loop  src/main.c:104  put(o->x >> 3, o->y >> 3, ' ');
 7.    1,603 /loop  src/main.c:106  o->y += o->vy;
 8.    1,352 /loop  src/main.c:105  o->x += o->vx;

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

/* 32/16 hardware divide: returns (remainder << 16) | quotient */
static inline u32 divu16(u32 n, u16 d)
{
    __asm__ ("divu.w %1,%0" : "+d"(n) : "d"(d) : "cc");
    return n;
}

/* u32 / 10 using two native divu.w (quotients always fit in 16 bits) */
static u32 div10(u32 v, u16 *rem)
{
    u32 t = divu16(v >> 16, 10);
    u32 qhi = t & 0xFFFF;
    t = divu16((t & 0xFFFF0000) | (v & 0xFFFF), 10);
    *rem = (u16)(t >> 16);
    return (qhi << 16) | (t & 0xFFFF);
}

/* like "%*lu": right aligned, space padded */
static char *fmt_u32(char *p, u32 v, u16 width)
{
    char tmp[12];
    u16 n = 0;
    do { u16 r; v = div10(v, &r); tmp[n++] = '0' + r; } while (v);
    while (width > n) { *p++ = ' '; width--; }
    while (n) *p++ = tmp[--n];
    return p;
}

/* like "%*ld": right aligned, space padded, sign counted in width */
static char *fmt_s32(char *p, s32 v, u16 width)
{
    char tmp[12];
    u16 n = 0;
    u16 neg = (v < 0);
    u32 u = neg ? (u32)(-v) : (u32)v;
    do { u16 r; u = div10(u, &r); tmp[n++] = '0' + r; } while (u);
    if (neg) tmp[n++] = '-';
    while (width > n) { *p++ = ' '; width--; }
    while (n) *p++ = tmp[--n];
    return p;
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
        /* 16x16->32 multiplies (muls.w) instead of 32-bit library multiply */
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
    p = fmt_u32(p, score, 8);
    p = fmt_str(p, " HI ");
    p = fmt_u32(p, hi, 8);
    *p = 0;
    VDP_drawText(line, 1, 0);

    for (i = 0; i < 12; i++)
    {
        /* "%2u X%5ld Y%5ld" with x*1000/8 == x*125 */
        p = line;
        p = fmt_u32(p, i, 2);
        *p++ = ' ';
        *p++ = 'X';
        p = fmt_s32(p, (s32)obj[i].x * 125, 5);
        *p++ = ' ';
        *p++ = 'Y';
        p = fmt_s32(p, (s32)obj[i].y * 125, 5);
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
