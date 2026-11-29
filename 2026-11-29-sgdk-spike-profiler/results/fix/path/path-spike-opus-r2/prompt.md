Here is a small Mega Drive game written with SGDK 2.09. It stutters every second or two: some game loops take longer than one video frame, so the screen shows the same picture twice. Make it stop dropping frames on the real hardware (68000 at 7.67 MHz) without changing what the game does or how it looks. Reply with the full main.c in one ```c code block.

Below is a report of this code from sgdkspikes, measured in an emulator. It records every game loop on its own and compares the late loops (2+ video frames) with the on-time ones: which source lines cost more in the late loops, the same lines on a whole-run average, and the busiest loops (one NTSC frame is 128,005 cycles). Each line counts its own instructions and the library calls made from it.

== Game loops (sgdkspikes: mdspikes, one record per game loop) ==
1,124 loops; 24 late (took 2+ video frames), 75 dropped frames
busy cycles per loop: median 74,132 (58% of a frame), p90 74,846, p99 480,477, max 820,627 (641%); budget 128,005

== Lines that make loops late: mean cycles in the 24 late loops minus the 1100 on-time ones ==
    extra  in spikes  elsewhere  ran in spikes / elsewhere  line
   92,597     92,601          4    100% /   0%        src/main.c:87  if (y < H - 1 && dist[y + 1][x] == 0xFF) { dist[y + 1][x] 
   83,155     83,159          4    100% /   0%        src/main.c:86  if (y > 2 && dist[y - 1][x] == 0xFF) { dist[y - 1][x] = di
   64,259     64,262          3    100% /   0%        src/main.c:84  if (x > 0 && dist[y][x - 1] == 0xFF) { dist[y][x - 1] = di
   52,524     52,526          2    100% /   0%        src/main.c:85  if (x < W - 1 && dist[y][x + 1] == 0xFF) { dist[y][x + 1] 
   42,543     42,545          2    100% /   0%        src/main.c:81  y = c / W;
   29,548     29,549          1    100% /   0%        src/main.c:82  x = c % W;
    7,872      7,873          0    100% /   0%        src/main.c:83  if (x == tx && y == ty) break;
    6,635      6,635          0    100% /   0%        src/main.c:78  while (head < tail)

== Same lines on a whole-run average (what a plain profile ranks first) ==
 1.   29,160 /loop  src/main.c:26  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
 2.   25,205 /loop  src/main.c:64  d2 = dx * dx + dy * dy;
 3.    3,464 /loop  src/main.c:105  SYS_doVBlankProcess();
 4.    2,636 /loop  src/main.c:66  score += d2 / 4096;
 5.    1,981 /loop  src/main.c:87  if (y < H - 1 && dist[y + 1][x] == 0xFF) { dist[y + 1][x] 
 6.    1,780 /loop  src/main.c:86  if (y > 2 && dist[y - 1][x] == 0xFF) { dist[y - 1][x] = di
 7.    1,775 /loop  src/main.c:65  if (d2 < 256) { hits++; score += 10; }
 8.    1,761 /loop  src/main.c:57  put(o->x >> 3, o->y >> 3, ' ');

== Busiest loops ==
loop 439 (frame 486): 820,627 busy cycles (641% of a frame), 7 frame(s)
     174,490  src/main.c:86  if (y > 2 && dist[y - 1][x] == 0xFF) { dist[y - 1][x] = di
     163,383  src/main.c:87  if (y < H - 1 && dist[y + 1][x] == 0xFF) { dist[y + 1][x] 
     124,070  src/main.c:84  if (x > 0 && dist[y][x - 1] == 0xFF) { dist[y][x - 1] = di
      99,900  src/main.c:85  if (x < W - 1 && dist[y][x + 1] == 0xFF) { dist[y][x + 1] 
loop 664 (frame 729): 730,979 busy cycles (571% of a frame), 6 frame(s)
     149,928  src/main.c:87  if (y < H - 1 && dist[y + 1][x] == 0xFF) { dist[y + 1][x] 
     146,444  src/main.c:86  if (y > 2 && dist[y - 1][x] == 0xFF) { dist[y - 1][x] = di
     110,497  src/main.c:84  if (x > 0 && dist[y][x - 1] == 0xFF) { dist[y][x - 1] = di
      86,984  src/main.c:85  if (x < W - 1 && dist[y][x + 1] == 0xFF) { dist[y][x + 1] 
loop 754 (frame 826): 666,630 busy cycles (521% of a frame), 6 frame(s)
     148,111  src/main.c:86  if (y > 2 && dist[y - 1][x] == 0xFF) { dist[y - 1][x] = di
     121,200  src/main.c:87  if (y < H - 1 && dist[y + 1][x] == 0xFF) { dist[y + 1][x] 
      95,208  src/main.c:84  if (x > 0 && dist[y][x - 1] == 0xFF) { dist[y][x - 1] = di
      81,682  src/main.c:85  if (x < W - 1 && dist[y][x + 1] == 0xFF) { dist[y][x + 1] 
loop 304 (frame 339): 658,938 busy cycles (515% of a frame), 6 frame(s)
     153,970  src/main.c:87  if (y < H - 1 && dist[y + 1][x] == 0xFF) { dist[y + 1][x] 
     107,882  src/main.c:86  if (y > 2 && dist[y - 1][x] == 0xFF) { dist[y - 1][x] = di
      96,539  src/main.c:84  if (x > 0 && dist[y][x - 1] == 0xFF) { dist[y][x - 1] = di
      81,068  src/main.c:85  if (x < W - 1 && dist[y][x + 1] == 0xFF) { dist[y][x + 1] 
loop 844 (frame 923): 642,076 busy cycles (502% of a frame), 6 frame(s)
     142,355  src/main.c:87  if (y < H - 1 && dist[y + 1][x] == 0xFF) { dist[y + 1][x] 
     113,324  src/main.c:86  if (y > 2 && dist[y - 1][x] == 0xFF) { dist[y - 1][x] = di
      94,932  src/main.c:84  if (x > 0 && dist[y][x - 1] == 0xFF) { dist[y][x - 1] = di
      77,016  src/main.c:85  if (x < W - 1 && dist[y][x + 1] == 0xFF) { dist[y][x + 1]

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
static u8 dist[H][W];
static u16 queue[W * H];
static u16 path_len;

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

static void find_path(void)
{
    u16 head = 0, tail = 0, x, y;
    u16 tx = obj[0].x >> 3, ty = obj[0].y >> 3;
    memset(dist, 0xFF, sizeof(dist));
    dist[py >> 3][px >> 3] = 0;
    queue[tail++] = (py >> 3) * W + (px >> 3);
    while (head < tail)
    {
        u16 c = queue[head++];
        y = c / W;
        x = c % W;
        if (x == tx && y == ty) break;
        if (x > 0 && dist[y][x - 1] == 0xFF) { dist[y][x - 1] = dist[y][x] + 1; queue[tail++] = c - 1; }
        if (x < W - 1 && dist[y][x + 1] == 0xFF) { dist[y][x + 1] = dist[y][x] + 1; queue[tail++] = c + 1; }
        if (y > 2 && dist[y - 1][x] == 0xFF) { dist[y - 1][x] = dist[y][x] + 1; queue[tail++] = c - W; }
        if (y < H - 1 && dist[y + 1][x] == 0xFF) { dist[y + 1][x] = dist[y][x] + 1; queue[tail++] = c + W; }
    }
    path_len = dist[ty][tx];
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
        if (tick % 45 == 30) find_path();
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
