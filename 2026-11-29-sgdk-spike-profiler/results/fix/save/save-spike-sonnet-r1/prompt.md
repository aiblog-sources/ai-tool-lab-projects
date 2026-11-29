Here is a small Mega Drive game written with SGDK 2.09. It stutters every second or two: some game loops take longer than one video frame, so the screen shows the same picture twice. Make it stop dropping frames on the real hardware (68000 at 7.67 MHz) without changing what the game does or how it looks. Reply with the full main.c in one ```c code block.

Below is a report of this code from sgdkspikes, measured in an emulator. It records every game loop on its own and compares the late loops (2+ video frames) with the on-time ones: which source lines cost more in the late loops, the same lines on a whole-run average, and the busiest loops (one NTSC frame is 128,005 cycles). Each line counts its own instructions and the library calls made from it.

== Game loops (sgdkspikes: mdspikes, one record per game loop) ==
1,187 loops; 12 late (took 2+ video frames), 12 dropped frames
busy cycles per loop: median 74,658 (58% of a frame), p90 75,322, p99 230,490, max 233,138 (182%); budget 128,005

== Lines that make loops late: mean cycles in the 12 late loops minus the 1175 on-time ones ==
    extra  in spikes  elsewhere  ran in spikes / elsewhere  line
  126,235    126,235          0    100% /   0%        src/main.c:79  crc = (crc & 0x8000) ? (crc << 1) ^ 0x1021 : crc << 1;
   19,844     19,844          0    100% /   0%        src/main.c:77  crc ^= (u16)save_buf[i] << 8;
    8,299      8,299          0    100% /   0%        src/main.c:75  for (i = 0; i < sizeof(save_buf); i++)
    2,562      2,562          0    100% /   0%        src/main.c:73  memcpy(save_buf, obj, sizeof(obj));
      322        322          0    100% /   0%        src/main.c:74  memcpy(save_buf + sizeof(obj), &score, 4);
      318        636        318    100% / 100%        [no game line]:0  
      276     29,542     29,266    100% / 100%        src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_

== Same lines on a whole-run average (what a plain profile ranks first) ==
 1.   29,269 /loop  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
 2.   25,260 /loop  src/main.c:62  d2 = dx * dx + dy * dy;
 3.    3,462 /loop  src/main.c:97  SYS_doVBlankProcess();
 4.    2,605 /loop  src/main.c:64  score += d2 / 4096;
 5.    1,798 /loop  src/main.c:63  if (d2 < 256) { hits++; score += 10; }
 6.    1,761 /loop  src/main.c:55  put(o->x >> 3, o->y >> 3, ' ');
 7.    1,601 /loop  src/main.c:57  o->y += o->vy;
 8.    1,302 /loop  src/main.c:56  o->x += o->vx;

== Busiest loops ==
loop 354 (frame 383): 233,138 busy cycles (182% of a frame), 2 frame(s)
     126,802  src/main.c:79  crc = (crc & 0x8000) ? (crc << 1) ^ 0x1021 : crc << 1;
      29,546  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      25,516  src/main.c:62  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      19,834  src/main.c:77  crc ^= (u16)save_buf[i] << 8;
loop 154 (frame 181): 233,115 busy cycles (182% of a frame), 2 frame(s)
     126,419  src/main.c:79  crc = (crc & 0x8000) ? (crc << 1) ^ 0x1021 : crc << 1;
      29,550  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      25,914  src/main.c:62  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      19,844  src/main.c:77  crc ^= (u16)save_buf[i] << 8;
loop 1154 (frame 1191): 232,992 busy cycles (182% of a frame), 2 frame(s)
     126,248  src/main.c:79  crc = (crc & 0x8000) ? (crc << 1) ^ 0x1021 : crc << 1;
      29,568  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      25,976  src/main.c:62  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      19,814  src/main.c:77  crc ^= (u16)save_buf[i] << 8;
loop 554 (frame 585): 232,910 busy cycles (182% of a frame), 2 frame(s)
     127,922  src/main.c:79  crc = (crc & 0x8000) ? (crc << 1) ^ 0x1021 : crc << 1;
      29,528  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      24,286  src/main.c:62  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      19,816  src/main.c:77  crc ^= (u16)save_buf[i] << 8;
loop 654 (frame 686): 232,786 busy cycles (182% of a frame), 2 frame(s)
     125,794  src/main.c:79  crc = (crc & 0x8000) ? (crc << 1) ^ 0x1021 : crc << 1;
      29,568  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      26,166  src/main.c:62  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      19,894  src/main.c:77  crc ^= (u16)save_buf[i] << 8;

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
static u8 save_buf[512];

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

static void autosave(void)
{
    u16 i, b;
    u16 crc = 0xFFFF;
    memcpy(save_buf, obj, sizeof(obj));
    memcpy(save_buf + sizeof(obj), &score, 4);
    for (i = 0; i < sizeof(save_buf); i++)
    {
        crc ^= (u16)save_buf[i] << 8;
        for (b = 0; b < 8; b++)
            crc = (crc & 0x8000) ? (crc << 1) ^ 0x1021 : crc << 1;
    }
    put(38, 0, "0123456789ABCDEF"[crc & 15]);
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
        if (tick % 100 == 50) autosave();
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
