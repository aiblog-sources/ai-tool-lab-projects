Here is a small Mega Drive game written with SGDK 2.09. It stutters every second or two: some game loops take longer than one video frame, so the screen shows the same picture twice. Make it stop dropping frames on the real hardware (68000 at 7.67 MHz) without changing what the game does or how it looks. Reply with the full main.c in one ```c code block.

Below is a report of this code from sgdkspikes, measured in an emulator. It records every game loop on its own and compares the late loops (2+ video frames) with the on-time ones: which source lines cost more in the late loops, the same lines on a whole-run average, and the busiest loops (one NTSC frame is 128,005 cycles). Each line counts its own instructions and the library calls made from it.

== Game loops (sgdkspikes: mdspikes, one record per game loop) ==
1,123 loops; 38 late (took 2+ video frames), 76 dropped frames
busy cycles per loop: median 74,477 (58% of a frame), p90 75,224, p99 364,701, max 365,844 (286%); budget 128,005

== Lines that make loops late: mean cycles in the 38 late loops minus the 1085 on-time ones ==
    extra  in spikes  elsewhere  ran in spikes / elsewhere  line
  236,672    236,672          0    100% /   0%        src/main.c:75  if ((s32)obj[order[j]].y * W + obj[order[j]].x > (s32)obj[
   23,590     23,590          0    100% /   0%        src/main.c:74  for (j = 0; j + 1 < NOBJ - i; j++)
   14,519     43,973     29,454    100% / 100%        src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
    5,314      5,314          0    100% /   0%        src/main.c:81  for (i = 0; i < NOBJ; i++) put(obj[order[i]].x >> 3, obj[o
    4,663      4,663          0    100% /   0%        src/main.c:78  order[j] = order[j + 1];
    3,108      3,108          0    100% /   0%        src/main.c:79  order[j + 1] = t;
    1,221      1,221          0    100% /   0%        src/main.c:72  for (i = 0; i < NOBJ; i++) order[i] = i;
      636        954        318    100% / 100%        [no game line]:0  

== Same lines on a whole-run average (what a plain profile ranks first) ==
 1.   29,945 /loop  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
 2.   25,231 /loop  src/main.c:62  d2 = dx * dx + dy * dy;
 3.    8,008 /loop  src/main.c:75  if ((s32)obj[order[j]].y * W + obj[order[j]].x > (s32)obj[
 4.    3,465 /loop  src/main.c:97  SYS_doVBlankProcess();
 5.    2,599 /loop  src/main.c:64  score += d2 / 4096;
 6.    1,801 /loop  src/main.c:63  if (d2 < 256) { hits++; score += 10; }
 7.    1,760 /loop  src/main.c:55  put(o->x >> 3, o->y >> 3, ' ');
 8.    1,623 /loop  src/main.c:57  o->y += o->vy;

== Busiest loops ==
loop 1121 (frame 1221): 365,844 busy cycles (286% of a frame), 3 frame(s)
     236,454  src/main.c:75  if ((s32)obj[order[j]].y * W + obj[order[j]].x > (s32)obj[
      43,970  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      25,698  src/main.c:62  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      23,648  src/main.c:74  for (j = 0; j + 1 < NOBJ - i; j++)
loop 701 (frame 773): 365,618 busy cycles (286% of a frame), 3 frame(s)
     236,566  src/main.c:75  if ((s32)obj[order[j]].y * W + obj[order[j]].x > (s32)obj[
      43,980  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      26,076  src/main.c:62  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      23,600  src/main.c:74  for (j = 0; j + 1 < NOBJ - i; j++)
loop 671 (frame 741): 365,395 busy cycles (285% of a frame), 3 frame(s)
     236,577  src/main.c:75  if ((s32)obj[order[j]].y * W + obj[order[j]].x > (s32)obj[
      43,974  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      25,982  src/main.c:62  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      23,610  src/main.c:74  for (j = 0; j + 1 < NOBJ - i; j++)
loop 731 (frame 805): 365,386 busy cycles (285% of a frame), 3 frame(s)
     236,452  src/main.c:75  if ((s32)obj[order[j]].y * W + obj[order[j]].x > (s32)obj[
      43,976  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      25,564  src/main.c:62  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      23,634  src/main.c:74  for (j = 0; j + 1 < NOBJ - i; j++)
loop 971 (frame 1061): 365,274 busy cycles (285% of a frame), 3 frame(s)
     236,578  src/main.c:75  if ((s32)obj[order[j]].y * W + obj[order[j]].x > (s32)obj[
      43,980  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      25,742  src/main.c:62  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      23,618  src/main.c:74  for (j = 0; j + 1 < NOBJ - i; j++)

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
static u8 order[NOBJ];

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

static void sort_by_y(void)
{
    u16 i, j;
    for (i = 0; i < NOBJ; i++) order[i] = i;
    for (i = 0; i < NOBJ; i++)
        for (j = 0; j + 1 < NOBJ - i; j++)
            if ((s32)obj[order[j]].y * W + obj[order[j]].x > (s32)obj[order[j + 1]].y * W + obj[order[j + 1]].x)
            {
                u8 t = order[j];
                order[j] = order[j + 1];
                order[j + 1] = t;
            }
    for (i = 0; i < NOBJ; i++) put(obj[order[i]].x >> 3, obj[order[i]].y >> 3, obj[order[i]].ch);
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
        if (tick % 30 == 7) sort_by_y();
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
