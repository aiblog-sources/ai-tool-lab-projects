Here is a small Mega Drive game written with SGDK 2.09. It stutters every second or two: some game loops take longer than one video frame, so the screen shows the same picture twice. Make it stop dropping frames on the real hardware (68000 at 7.67 MHz) without changing what the game does or how it looks. Reply with the full main.c in one ```c code block.

Below is a report of this code from sgdkspikes, measured in an emulator. It records every game loop on its own and compares the late loops (2+ video frames) with the on-time ones: which source lines cost more in the late loops, the same lines on a whole-run average, and the busiest loops (one NTSC frame is 128,005 cycles). Each line counts its own instructions and the library calls made from it.

== Game loops (sgdkspikes: mdspikes, one record per game loop) ==
1,190 loops; 9 late (took 2+ video frames), 9 dropped frames
busy cycles per loop: median 74,213 (58% of a frame), p90 74,852, p99 75,380, max 232,986 (182%); budget 128,005

== Lines that make loops late: mean cycles in the 9 late loops minus the 1181 on-time ones ==
    extra  in spikes  elsewhere  ran in spikes / elsewhere  line
   81,051    110,033     28,982    100% / 100%        src/main.c:23  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
   29,078     29,078          0    100% /   0%        src/main.c:72  for (x = 0; x < W; x++)
   23,116     23,116          0    100% /   0%        src/main.c:75  else if (((x + y) & 7) == 0)
   17,641     17,641          0    100% /   0%        src/main.c:73  if (x == 0 || y == 1 || x == W - 1 || y == H - 1)
    4,972      4,972          0    100% /   0%        src/main.c:74  put(x, y, (x + y + phase) & 1 ? '#' : '+');
    1,053      1,255        202    100% / 100%        src/main.c:89  if (tick % 120 == 20) redraw_border(tick >> 7);
      936        936          0    100% /   0%        src/main.c:71  for (y = 1; y < H; y++)
      319        637        318    100% / 100%        [no game line]:0  

== Same lines on a whole-run average (what a plain profile ranks first) ==
 1.   29,595 /loop  src/main.c:23  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
 2.   25,417 /loop  src/main.c:61  d2 = dx * dx + dy * dy;
 3.    3,462 /loop  src/main.c:92  SYS_doVBlankProcess();
 4.    2,635 /loop  src/main.c:63  score += d2 / 4096;
 5.    1,777 /loop  src/main.c:62  if (d2 < 256) { hits++; score += 10; }
 6.    1,762 /loop  src/main.c:54  put(o->x >> 3, o->y >> 3, ' ');
 7.    1,603 /loop  src/main.c:56  o->y += o->vy;
 8.    1,282 /loop  src/main.c:55  o->x += o->vx;

== Busiest loops ==
loop 624 (frame 655): 232,986 busy cycles (182% of a frame), 2 frame(s)
     110,070  src/main.c:23  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      29,086  src/main.c:72  for (x = 0; x < W; x++)
      26,270  src/main.c:61  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      23,090  src/main.c:75  else if (((x + y) & 7) == 0)
loop 144 (frame 171): 232,968 busy cycles (182% of a frame), 2 frame(s)
     110,050  src/main.c:23  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      29,068  src/main.c:72  for (x = 0; x < W; x++)
      26,188  src/main.c:61  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      23,090  src/main.c:75  else if (((x + y) & 7) == 0)
loop 384 (frame 413): 232,915 busy cycles (182% of a frame), 2 frame(s)
     110,010  src/main.c:23  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      29,084  src/main.c:72  for (x = 0; x < W; x++)
      26,136  src/main.c:61  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      23,148  src/main.c:75  else if (((x + y) & 7) == 0)
loop 1104 (frame 1139): 232,794 busy cycles (182% of a frame), 2 frame(s)
     110,006  src/main.c:23  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      29,084  src/main.c:72  for (x = 0; x < W; x++)
      26,078  src/main.c:61  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      23,152  src/main.c:75  else if (((x + y) & 7) == 0)
loop 504 (frame 534): 232,415 busy cycles (182% of a frame), 2 frame(s)
     110,043  src/main.c:23  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      29,054  src/main.c:72  for (x = 0; x < W; x++)
      25,670  src/main.c:61  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      23,116  src/main.c:75  else if (((x + y) & 7) == 0)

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

static void redraw_border(u16 phase)
{
    u16 x, y;
    for (y = 1; y < H; y++)
        for (x = 0; x < W; x++)
            if (x == 0 || y == 1 || x == W - 1 || y == H - 1)
                put(x, y, (x + y + phase) & 1 ? '#' : '+');
            else if (((x + y) & 7) == 0)
                put(x, y, '.');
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
        if (tick % 120 == 20) redraw_border(tick >> 7);
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
