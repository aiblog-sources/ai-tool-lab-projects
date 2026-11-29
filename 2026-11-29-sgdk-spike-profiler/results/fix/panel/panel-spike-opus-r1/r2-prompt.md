I built your version and ran it in the same emulator for 1,200 frames. It still stutters: 20 of its 1,179 game loops took longer than one video frame (20 dropped frames; the busiest loop used 164,433 cycles, one NTSC frame is 128,005).

sgdkspikes report of your version (late loops against on-time ones, by source line):

== Game loops (sgdkspikes: mdspikes, one record per game loop) ==
1,179 loops; 20 late (took 2+ video frames), 20 dropped frames
busy cycles per loop: median 74,190 (58% of a frame), p90 74,834, p99 161,778, max 164,433 (128%); budget 128,005

== Lines that make loops late: mean cycles in the 20 late loops minus the 1159 on-time ones ==
    extra  in spikes  elsewhere  ran in spikes / elsewhere  line
   19,332     19,332          0    100% /   0%        src/main.c:76  __asm__ ("divu.w #10,%0" : "+d" (h) : : "cc");     /* h = 
   18,712     18,712          0    100% /   0%        src/main.c:78  __asm__ ("divu.w #10,%0" : "+d" (l) : : "cc");     /* quot
   12,224     12,224          0    100% /   0%        src/main.c:130  while (*s) *data = base + (u8)(*s++);
    7,083      7,083          0    100% /   0%        src/main.c:99  while (n) *p++ = tmp[--n];
    4,734      4,734          0    100% /   0%        src/main.c:93  tmp[n++] = '0' + r;
    3,714      3,714          0    100% /   0%        src/main.c:128  SYS_disableInts();
    2,980      2,980          0    100% /   0%        src/main.c:131  SYS_enableInts();
    2,814      2,814          0    100% /   0%        src/main.c:80  return ((h & 0xFFFF) << 16) | (l & 0xFFFF);

== Same lines on a whole-run average (what a plain profile ranks first) ==
 1.   28,989 /loop  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
 2.   25,413 /loop  src/main.c:62  d2 = dx * dx + dy * dy;
 3.    3,465 /loop  src/main.c:175  SYS_doVBlankProcess();
 4.    2,636 /loop  src/main.c:64  score += d2 / 4096;
 5.    1,776 /loop  src/main.c:63  if (d2 < 256) { hits++; score += 10; }
 6.    1,761 /loop  src/main.c:55  put(o->x >> 3, o->y >> 3, ' ');
 7.    1,602 /loop  src/main.c:57  o->y += o->vy;
 8.    1,282 /loop  src/main.c:59  if (o->y < 16 || o->y > H * 8 - 16) o->vy = -o->vy;

== Busiest loops ==
loop 724 (frame 762): 164,433 busy cycles (128% of a frame), 2 frame(s)
      28,996  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      25,914  src/main.c:62  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      20,040  src/main.c:76  __asm__ ("divu.w #10,%0" : "+d" (h) : : "cc");     /* h = 
      19,400  src/main.c:78  __asm__ ("divu.w #10,%0" : "+d" (l) : : "cc");     /* quot
loop 664 (frame 701): 163,532 busy cycles (128% of a frame), 2 frame(s)
      28,996  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      25,848  src/main.c:62  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      19,760  src/main.c:76  __asm__ ("divu.w #10,%0" : "+d" (h) : : "cc");     /* h = 
      19,094  src/main.c:78  __asm__ ("divu.w #10,%0" : "+d" (l) : : "cc");     /* quot
loop 1204 (frame 1250): 163,350 busy cycles (128% of a frame), 2 frame(s)
      28,974  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      25,848  src/main.c:62  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      19,624  src/main.c:76  __asm__ ("divu.w #10,%0" : "+d" (h) : : "cc");     /* h = 
      19,012  src/main.c:78  __asm__ ("divu.w #10,%0" : "+d" (l) : : "cc");     /* quot
loop 1144 (frame 1189): 162,989 busy cycles (127% of a frame), 2 frame(s)
      28,994  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      25,974  src/main.c:62  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      19,470  src/main.c:76  __asm__ ("divu.w #10,%0" : "+d" (h) : : "cc");     /* h = 
      18,836  src/main.c:78  __asm__ ("divu.w #10,%0" : "+d" (l) : : "cc");     /* quot
loop 184 (frame 213): 162,562 busy cycles (127% of a frame), 2 frame(s)
      28,996  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      25,646  src/main.c:62  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      19,478  src/main.c:76  __asm__ ("divu.w #10,%0" : "+d" (h) : : "cc");     /* h = 
      18,852  src/main.c:78  __asm__ ("divu.w #10,%0" : "+d" (l) : : "cc");     /* quot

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
        s32 dx, dy, d2;
        put(o->x >> 3, o->y >> 3, ' ');
        o->x += o->vx;
        o->y += o->vy;
        if (o->x < 8 || o->x > W * 8 - 16) o->vx = -o->vx;
        if (o->y < 16 || o->y > H * 8 - 16) o->vy = -o->vy;
        dx = o->x - px;
        dy = o->y - py;
        d2 = dx * dx + dy * dy;
        if (d2 < 256) { hits++; score += 10; }
        score += d2 / 4096;
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

/* ---- fast number formatting (replaces sprintf) ---- */

/* 32-bit unsigned divide by 10 using two hardware divu.w steps */
static inline u32 udiv10(u32 n, u16 *rem)
{
    u32 h = n >> 16;
    u32 l = n & 0xFFFF;
    __asm__ ("divu.w #10,%0" : "+d" (h) : : "cc");     /* h = rem:quot */
    l |= h & 0xFFFF0000;                               /* remainder into high word */
    __asm__ ("divu.w #10,%0" : "+d" (l) : : "cc");     /* quotient fits 16 bits */
    *rem = (u16)(l >> 16);
    return ((h & 0xFFFF) << 16) | (l & 0xFFFF);
}

/* Emulates "%<width>lu" / "%<width>ld": right-aligned, space padded.
   Returns pointer past the last written char. */
static char *fmt_num(char *p, u32 mag, bool neg, u16 width)
{
    char tmp[12];
    u16 n = 0, len, r;

    do
    {
        mag = udiv10(mag, &r);
        tmp[n++] = '0' + r;
    } while (mag);

    len = n + (neg ? 1 : 0);
    while (len < width) { *p++ = ' '; len++; }
    if (neg) *p++ = '-';
    while (n) *p++ = tmp[--n];
    return p;
}

static char *fmt_u(char *p, u32 v, u16 width)
{
    return fmt_num(p, v, FALSE, width);
}

static char *fmt_s(char *p, s32 v, u16 width)
{
    if (v < 0) return fmt_num(p, (u32)(-v), TRUE, width);
    return fmt_num(p, (u32)v, FALSE, width);
}

static char *put_str(char *p, const char *s)
{
    while (*s) *p++ = *s++;
    return p;
}

/* Same tiles/attributes as VDP_drawText (PAL0, low prio, font tiles),
   written straight to the VDP data port. */
static void out_text(const char *s, u16 x, u16 y)
{
    vu16 *data = (vu16 *) VDP_DATA_PORT;
    const u16 base = TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX) - 32;
    u32 addr = VDP_getPlaneAddress(BG_A, x, y);

    SYS_disableInts();
    *((vu32 *) VDP_CTRL_PORT) = VDP_WRITE_VRAM_ADDR(addr);
    while (*s) *data = base + (u8)(*s++);
    SYS_enableInts();
}

static void draw_panel(void)
{
    u16 i;
    char *p;

    /* "SCORE %8lu HI %8lu" */
    p = put_str(line, "SCORE ");
    p = fmt_u(p, score, 8);
    p = put_str(p, " HI ");
    p = fmt_u(p, hi, 8);
    *p = 0;
    out_text(line, 1, 0);

    for (i = 0; i < 12; i++)
    {
        /* "%2u X%5ld Y%5ld" with x*1000/8 == x*125 exactly */
        p = fmt_u(line, i, 2);
        *p++ = ' ';
        *p++ = 'X';
        p = fmt_s(p, (s32) obj[i].x * 125, 5);
        *p++ = ' ';
        *p++ = 'Y';
        p = fmt_s(p, (s32) obj[i].y * 125, 5);
        *p = 0;
        out_text(line, 22, 2 + i);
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
