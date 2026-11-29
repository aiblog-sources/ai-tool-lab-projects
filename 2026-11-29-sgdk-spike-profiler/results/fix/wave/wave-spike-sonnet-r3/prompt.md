Here is a small Mega Drive game written with SGDK 2.09. It stutters every second or two: some game loops take longer than one video frame, so the screen shows the same picture twice. Make it stop dropping frames on the real hardware (68000 at 7.67 MHz) without changing what the game does or how it looks. Reply with the full main.c in one ```c code block.

Below is a report of this code from sgdkspikes, measured in an emulator. It records every game loop on its own and compares the late loops (2+ video frames) with the on-time ones: which source lines cost more in the late loops, the same lines on a whole-run average, and the busiest loops (one NTSC frame is 128,005 cycles). Each line counts its own instructions and the library calls made from it.

== Game loops (sgdkspikes: mdspikes, one record per game loop) ==
1,185 loops; 13 late (took 2+ video frames), 13 dropped frames
busy cycles per loop: median 74,018 (58% of a frame), p90 75,936, p99 188,540, max 189,834 (148%); budget 128,005

== Lines that make loops late: mean cycles in the 13 late loops minus the 1172 on-time ones ==
    extra  in spikes  elsewhere  ran in spikes / elsewhere  line
   26,610     26,610          0    100% /   0%        src/main.c:89  obj[i].vx = (s16)((dx * 4) / len);
   26,434     26,434          0    100% /   0%        src/main.c:90  obj[i].vy = (s16)((dy * 4) / len);
   25,235     25,235          0    100% /   0%        src/main.c:87  s32 len = isqrt(dx * dx + dy * dy);
   13,307     13,307          0    100% /   0%        src/main.c:74  if (v >= r + bit) { v -= r + bit; r = (r >> 1) + bit; }
   10,984     10,984          0    100% /   0%        src/main.c:71  while (bit > v) bit >>= 2;
    4,251      4,251          0    100% /   0%        src/main.c:72  while (bit)
    3,454      3,454          0    100% /   0%        src/main.c:76  bit >>= 2;
    1,678      1,678          0    100% /   0%        src/main.c:86  s32 dx = px - obj[i].x, dy = py - obj[i].y;

== Same lines on a whole-run average (what a plain profile ranks first) ==
 1.   28,989 /loop  src/main.c:23  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
 2.   25,444 /loop  src/main.c:61  d2 = dx * dx + dy * dy;
 3.    3,463 /loop  src/main.c:108  SYS_doVBlankProcess();
 4.    2,637 /loop  src/main.c:63  score += d2 / 4096;
 5.    1,777 /loop  src/main.c:62  if (d2 < 256) { hits++; score += 10; }
 6.    1,761 /loop  src/main.c:54  put(o->x >> 3, o->y >> 3, ' ');
 7.    1,602 /loop  src/main.c:56  o->y += o->vy;
 8.    1,282 /loop  src/main.c:55  o->x += o->vx;

== Busiest loops ==
loop 319 (frame 348): 189,834 busy cycles (148% of a frame), 2 frame(s)
      28,990  src/main.c:23  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      26,636  src/main.c:90  obj[i].vy = (s16)((dy * 4) / len);, mostly __divsi3 x40
      26,410  src/main.c:89  obj[i].vx = (s16)((dx * 4) / len);, mostly __divsi3 x40
      25,320  src/main.c:61  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
loop 1129 (frame 1167): 189,686 busy cycles (148% of a frame), 2 frame(s)
      28,994  src/main.c:23  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      26,480  src/main.c:90  obj[i].vy = (s16)((dy * 4) / len);, mostly __divsi3 x40
      26,410  src/main.c:89  obj[i].vx = (s16)((dx * 4) / len);, mostly __divsi3 x40
      26,248  src/main.c:61  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
loop 1039 (frame 1076): 189,668 busy cycles (148% of a frame), 2 frame(s)
      28,994  src/main.c:23  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      26,980  src/main.c:87  s32 len = isqrt(dx * dx + dy * dy);, mostly __mulsi3 x80
      26,702  src/main.c:89  obj[i].vx = (s16)((dx * 4) / len);, mostly __divsi3 x40
      26,630  src/main.c:90  obj[i].vy = (s16)((dy * 4) / len);, mostly __divsi3 x40
loop 229 (frame 257): 189,642 busy cycles (148% of a frame), 2 frame(s)
      28,986  src/main.c:23  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      26,818  src/main.c:89  obj[i].vx = (s16)((dx * 4) / len);, mostly __divsi3 x40
      26,326  src/main.c:90  obj[i].vy = (s16)((dy * 4) / len);, mostly __divsi3 x40
      25,524  src/main.c:87  s32 len = isqrt(dx * dx + dy * dy);, mostly __mulsi3 x80
loop 589 (frame 621): 189,612 busy cycles (148% of a frame), 2 frame(s)
      28,994  src/main.c:23  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      26,606  src/main.c:90  obj[i].vy = (s16)((dy * 4) / len);, mostly __divsi3 x40
      26,396  src/main.c:89  obj[i].vx = (s16)((dx * 4) / len);, mostly __divsi3 x40
      25,596  src/main.c:61  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80

main.c:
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

static u16 isqrt(u32 v)
{
    u32 r = 0, bit = 1UL << 30;
    while (bit > v) bit >>= 2;
    while (bit)
    {
        if (v >= r + bit) { v -= r + bit; r = (r >> 1) + bit; }
        else r >>= 1;
        bit >>= 2;
    }
    return (u16)r;
}

static void spawn_wave(void)
{
    u16 i;
    for (i = 0; i < NOBJ; i++)
    {
        s32 dx = px - obj[i].x, dy = py - obj[i].y;
        s32 len = isqrt(dx * dx + dy * dy);
        if (len == 0) len = 1;
        obj[i].vx = (s16)((dx * 4) / len);
        obj[i].vy = (s16)((dy * 4) / len);
        if (obj[i].vx == 0) obj[i].vx = 1;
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
        if (tick % 90 == 45) spawn_wave();
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
