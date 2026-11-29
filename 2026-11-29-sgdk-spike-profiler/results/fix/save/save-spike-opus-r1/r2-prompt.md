I built your version and ran it in the same emulator for 1,200 frames. It still stutters: 12 of its 1,187 game loops took longer than one video frame (12 dropped frames; the busiest loop used 148,306 cycles, one NTSC frame is 128,005).

sgdkspikes report of your version (late loops against on-time ones, by source line):

== Game loops (sgdkspikes: mdspikes, one record per game loop) ==
1,187 loops; 12 late (took 2+ video frames), 12 dropped frames
busy cycles per loop: median 74,496 (58% of a frame), p90 75,136, p99 145,961, max 148,306 (116%); budget 128,005

== Lines that make loops late: mean cycles in the 12 late loops minus the 1175 on-time ones ==
    extra  in spikes  elsewhere  ran in spikes / elsewhere  line
   56,952     56,952          0    100% /   0%        src/main.c:91  crc = (u16)(crc << 8) ^ crc_tab[((crc >> 8) ^ *p++) & 0xFF
   12,732     12,732          0    100% /   0%        src/main.c:90  for (i = 0; i < sizeof(save_buf); i++)
    2,562      2,562          0    100% /   0%        src/main.c:88  memcpy(save_buf, obj, sizeof(obj));
      318        636        318    100% / 100%        [no game line]:0  
      310        310          0    100% /   0%        src/main.c:89  memcpy(save_buf + sizeof(obj), &score, 4);
      275     29,547     29,272    100% / 100%        src/main.c:25  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_

== Same lines on a whole-run average (what a plain profile ranks first) ==
 1.   29,275 /loop  src/main.c:25  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
 2.   25,268 /loop  src/main.c:76  d2 = dx * dx + dy * dy;
 3.    3,464 /loop  src/main.c:109  SYS_doVBlankProcess();
 4.    2,599 /loop  src/main.c:78  score += d2 / 4096;
 5.    1,802 /loop  src/main.c:77  if (d2 < 256) { hits++; score += 10; }
 6.    1,761 /loop  src/main.c:69  put(o->x >> 3, o->y >> 3, ' ');
 7.    1,623 /loop  src/main.c:71  o->y += o->vy;
 8.    1,286 /loop  src/main.c:70  o->x += o->vx;

== Busiest loops ==
loop 654 (frame 687): 148,306 busy cycles (116% of a frame), 2 frame(s)
      56,664  src/main.c:91  crc = (u16)(crc << 8) ^ crc_tab[((crc >> 8) ^ *p++) & 0xFF
      29,564  src/main.c:25  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      26,166  src/main.c:76  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      13,022  src/main.c:90  for (i = 0; i < sizeof(save_buf); i++)
loop 1154 (frame 1192): 148,139 busy cycles (116% of a frame), 2 frame(s)
      56,659  src/main.c:91  crc = (u16)(crc << 8) ^ crc_tab[((crc >> 8) ^ *p++) & 0xFF
      29,562  src/main.c:25  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      25,978  src/main.c:76  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      13,024  src/main.c:90  for (i = 0; i < sizeof(save_buf); i++)
loop 154 (frame 182): 148,078 busy cycles (116% of a frame), 2 frame(s)
      57,400  src/main.c:91  crc = (u16)(crc << 8) ^ crc_tab[((crc >> 8) ^ *p++) & 0xFF
      29,552  src/main.c:25  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      25,922  src/main.c:76  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      12,286  src/main.c:90  for (i = 0; i < sizeof(save_buf); i++)
loop 954 (frame 990): 147,767 busy cycles (115% of a frame), 2 frame(s)
      56,598  src/main.c:91  crc = (u16)(crc << 8) ^ crc_tab[((crc >> 8) ^ *p++) & 0xFF
      29,552  src/main.c:25  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      25,570  src/main.c:76  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      13,086  src/main.c:90  for (i = 0; i < sizeof(save_buf); i++)
loop 354 (frame 384): 147,661 busy cycles (115% of a frame), 2 frame(s)
      57,399  src/main.c:91  crc = (u16)(crc << 8) ^ crc_tab[((crc >> 8) ^ *p++) & 0xFF
      29,548  src/main.c:25  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
      25,526  src/main.c:76  d2 = dx * dx + dy * dy;, mostly __mulsi3 x80
      12,286  src/main.c:90  for (i = 0; i < sizeof(save_buf); i++)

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
static u8 save_buf[512];
static u16 crc_tab[256];

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

static void put(u16 x, u16 y, char c)
{
    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + c - 32), x, y);
}

/* Precompute CRC-16/CCITT (poly 0x1021, MSB-first) table: same math as the bitwise loop. */
static void init_crc_tab(void)
{
    u16 i, b;
    for (i = 0; i < 256; i++)
    {
        u16 c = i << 8;
        for (b = 0; b < 8; b++)
            c = (c & 0x8000) ? (u16)((c << 1) ^ 0x1021) : (u16)(c << 1);
        crc_tab[i] = c;
    }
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
    u16 i;
    u16 crc = 0xFFFF;
    const u8 *p = save_buf;
    memcpy(save_buf, obj, sizeof(obj));
    memcpy(save_buf + sizeof(obj), &score, 4);
    for (i = 0; i < sizeof(save_buf); i++)
        crc = (u16)(crc << 8) ^ crc_tab[((crc >> 8) ^ *p++) & 0xFF];
    put(38, 0, "0123456789ABCDEF"[crc & 15]);
}

int main(bool hard)
{
    init_crc_tab();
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
