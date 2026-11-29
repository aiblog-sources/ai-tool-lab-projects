I built your version and ran it in the same emulator for 1,200 frames. It still stutters: 19 of its 1,180 game loops took longer than one video frame (19 dropped frames; the busiest loop used 135,088 cycles, one NTSC frame is 128,005).

Line profile of your version (average cycles per game loop by source line over the whole run):

busy cycles per loop: median 52,442 (41% of a frame), p90 52,514, p99 129,397, max 135,088 (106%); budget 128,005
 1.   20,540 /loop  src/main.c:25  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
 2.    9,994 /loop  src/main.c:68  put(o->x >> 3, o->y >> 3, o->ch);
 3.    4,086 /loop  src/main.c:65  d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
 4.    3,461 /loop  src/main.c:119  SYS_doVBlankProcess();
 5.    2,561 /loop  src/main.c:67  score += (u32)(d2 >> 12);   /* d2 >= 0, same as d2 / 4096 
 6.    1,781 /loop  src/main.c:66  if (d2 < 256) { hits++; score += 10; }
 7.    1,764 /loop  src/main.c:57  put(o->x >> 3, o->y >> 3, ' ');
 8.    1,604 /loop  src/main.c:59  o->y += o->vy;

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
static u8 order[NOBJ];
static s32 sortkey[NOBJ];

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
        s16 dx, dy;
        s32 d2;
        put(o->x >> 3, o->y >> 3, ' ');
        o->x += o->vx;
        o->y += o->vy;
        if (o->x < 8 || o->x > W * 8 - 16) o->vx = -o->vx;
        if (o->y < 16 || o->y > H * 8 - 16) o->vy = -o->vy;
        dx = o->x - px;
        dy = o->y - py;
        /* 16x16->32 multiplies (muls.w), no __mulsi3 call */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)(d2 >> 12);   /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void sort_by_y(void)
{
    u16 i;
    s16 j;

    /* precompute keys once: y * 40 + x == (y << 5) + (y << 3) + x */
    for (i = 0; i < NOBJ; i++)
    {
        s32 y = obj[i].y;
        sortkey[i] = (y << 5) + (y << 3) + obj[i].x;
        order[i] = i;
    }

    /* stable insertion sort from identity: same result as the stable bubble sort */
    for (i = 1; i < NOBJ; i++)
    {
        u8 cur = order[i];
        s32 k = sortkey[cur];
        j = i - 1;
        while (j >= 0 && sortkey[order[j]] > k)
        {
            order[j + 1] = order[j];
            j--;
        }
        order[j + 1] = cur;
    }

    for (i = 0; i < NOBJ; i++)
    {
        Obj *o = &obj[order[i]];
        put(o->x >> 3, o->y >> 3, o->ch);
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
        if (tick % 30 == 7) sort_by_y();
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
