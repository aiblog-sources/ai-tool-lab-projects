Here is a small Mega Drive game written with SGDK 2.09. It stutters every second or two: some game loops take longer than one video frame, so the screen shows the same picture twice. Make it stop dropping frames on the real hardware (68000 at 7.67 MHz) without changing what the game does or how it looks. Reply with the full main.c in one ```c code block.

Below is a line profile of this code, measured in an emulator: the average cycles per game loop by source line over the whole run (one NTSC frame is 128,005 cycles). Each line counts its own instructions and the library calls made from it.

busy cycles per loop: median 74,477 (58% of a frame), p90 75,224, p99 364,701, max 365,844 (286%); budget 128,005
 1.   29,945 /loop  src/main.c:24  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
 2.   25,231 /loop  src/main.c:62  d2 = dx * dx + dy * dy;
 3.    8,008 /loop  src/main.c:75  if ((s32)obj[order[j]].y * W + obj[order[j]].x > (s32)obj[
 4.    3,465 /loop  src/main.c:97  SYS_doVBlankProcess();
 5.    2,599 /loop  src/main.c:64  score += d2 / 4096;
 6.    1,801 /loop  src/main.c:63  if (d2 < 256) { hits++; score += 10; }
 7.    1,760 /loop  src/main.c:55  put(o->x >> 3, o->y >> 3, ' ');
 8.    1,623 /loop  src/main.c:57  o->y += o->vy;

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
