Here is a small Mega Drive game written with SGDK 2.09. It stutters every second or two: some game loops take longer than one video frame, so the screen shows the same picture twice. Make it stop dropping frames on the real hardware (68000 at 7.67 MHz) without changing what the game does or how it looks. Reply with the full main.c in one ```c code block.

Below is a report of this code from sgdkspikes, measured in an emulator. It records every game loop on its own and compares the late loops (2+ video frames) with the on-time ones: which source lines cost more in the late loops, the same lines on a whole-run average, and the busiest loops (one NTSC frame is 128,005 cycles). Each line counts its own instructions and the library calls made from it.

== Game loops (sgdkspikes: mdspikes, one record per game loop) ==
1,142 loops; 19 late (took 2+ video frames), 57 dropped frames
busy cycles per loop: median 74,472 (58% of a frame), p90 75,170, p99 410,796, max 420,981 (329%); budget 128,005

== Lines that make loops late: mean cycles in the 19 late loops minus the 1123 on-time ones ==
    extra  in spikes  elsewhere  ran in spikes / elsewhere  line
  275,227    275,227          0    100% /   0%        src/main.c:76  sprintf(line, "%2u X%5ld Y%5ld", i, (s32)obj[i].x * 1000L 
   37,343     37,343          0    100% /   0%        src/main.c:77  VDP_drawText(line, 22, 2 + i);
   20,011     20,051         41    100% / 100%        src/main.c:72  sprintf(line, "SCORE %8lu HI %8lu", score, hi);
    4,325      4,325          0    100% /   0%        src/main.c:73  VDP_drawText(line, 1, 0);
      954      1,272        318    100% / 100%        [no game line]:0  
      564        564          0    100% /   0%        src/main.c:74  for (i = 0; i < 12; i++)
       70     25,312     25,241    100% / 100%        src/main.c:62  d2 = dx * dx + dy * dy;

== Same lines on a whole-run average (what a plain profile ranks first) ==
 1.   29,273 /loop  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
 2.   25,243 /loop  src/main.c:62  d2 = dx * dx + dy * dy;
 3.    4,579 /loop  src/main.c:76  sprintf(line, "%2u X%5ld Y%5ld", i, (s32)obj[i].x * 1000L 
 4.    3,461 /loop  src/main.c:94  SYS_doVBlankProcess();
 5.    2,599 /loop  src/main.c:64  score += d2 / 4096;
 6.    1,802 /loop  src/main.c:63  if (d2 < 256) { hits++; score += 10; }
 7.    1,761 /loop  src/main.c:55  put(o->x >> 3, o->y >> 3, ' ');
 8.    1,623 /loop  src/main.c:57  o->y += o->vy;

== Busiest loops ==
loop 724 (frame 786): 420,981 busy cycles (329% of a frame), 4 frame(s)
     281,555  src/main.c:76  sprintf(line, "%2u X%5ld Y%5ld", i, (s32)obj[i].x * 1000L , mostly sprintf.constprop.0 x12
      37,217  src/main.c:77  VDP_drawText(line, 22, 2 + i);, mostly VDP_drawTextEx.constprop.0 x12
      29,276  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      25,776  src/main.c:62  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
loop 664 (frame 723): 417,963 busy cycles (327% of a frame), 4 frame(s)
     278,412  src/main.c:76  sprintf(line, "%2u X%5ld Y%5ld", i, (s32)obj[i].x * 1000L , mostly sprintf.constprop.0 x12
      37,409  src/main.c:77  VDP_drawText(line, 22, 2 + i);, mostly VDP_drawTextEx.constprop.0 x12
      29,290  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      25,700  src/main.c:62  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
loop 784 (frame 849): 416,825 busy cycles (326% of a frame), 4 frame(s)
     279,856  src/main.c:76  sprintf(line, "%2u X%5ld Y%5ld", i, (s32)obj[i].x * 1000L , mostly sprintf.constprop.0 x12
      37,248  src/main.c:77  VDP_drawText(line, 22, 2 + i);, mostly VDP_drawTextEx.constprop.0 x12
      29,244  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      23,296  src/main.c:62  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
loop 1144 (frame 1227): 414,812 busy cycles (324% of a frame), 4 frame(s)
     275,328  src/main.c:76  sprintf(line, "%2u X%5ld Y%5ld", i, (s32)obj[i].x * 1000L , mostly sprintf.constprop.0 x12
      37,227  src/main.c:77  VDP_drawText(line, 22, 2 + i);, mostly VDP_drawTextEx.constprop.0 x12
      29,280  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      25,834  src/main.c:62  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
loop 184 (frame 219): 414,678 busy cycles (324% of a frame), 4 frame(s)
     278,399  src/main.c:76  sprintf(line, "%2u X%5ld Y%5ld", i, (s32)obj[i].x * 1000L , mostly sprintf.constprop.0 x12
      37,293  src/main.c:77  VDP_drawText(line, 22, 2 + i);, mostly VDP_drawTextEx.constprop.0 x12
      29,278  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      25,498  src/main.c:62  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80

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

static void draw_panel(void)
{
    u16 i;
    sprintf(line, "SCORE %8lu HI %8lu", score, hi);
    VDP_drawText(line, 1, 0);
    for (i = 0; i < 12; i++)
    {
        sprintf(line, "%2u X%5ld Y%5ld", i, (s32)obj[i].x * 1000L / 8, (s32)obj[i].y * 1000L / 8);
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
