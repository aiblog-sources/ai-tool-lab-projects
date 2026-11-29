I built your version and ran it in the same emulator for 1,200 frames. It still stutters: 10 of its 1,189 game loops took longer than one video frame (10 dropped frames; the busiest loop used 133,441 cycles, one NTSC frame is 128,005).

Line profile of your version (average cycles per game loop by source line over the whole run):

busy cycles per loop: median 52,782 (41% of a frame), p90 52,854, p99 127,362, max 133,441 (104%); budget 128,005
 1.   29,597 /loop  src/main.c:25  VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_
 2.    4,092 /loop  src/main.c:65  d2 = (s32)dx * dx + (s32)dy * dy;
 3.    3,463 /loop  src/main.c:117  SYS_doVBlankProcess();
 4.    2,560 /loop  src/main.c:67  score += (u32)d2 >> 12;   /* d2 >= 0, identical to d2 / 40
 5.    1,775 /loop  src/main.c:66  if (d2 < 256) { hits++; score += 10; }
 6.    1,760 /loop  src/main.c:57  put(o->x >> 3, o->y >> 3, ' ');
 7.    1,601 /loop  src/main.c:59  o->y += o->vy;
 8.    1,285 /loop  src/main.c:61  if (o->y < 16 || o->y > H * 8 - 16) o->vy = -o->vy;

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
static s32 key[NOBJ];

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
        /* 16x16->32 multiplies (muls.w), same result as the s32 version */
        d2 = (s32)dx * dx + (s32)dy * dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;   /* d2 >= 0, identical to d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void sort_by_y(void)
{
    u16 i;
    const Obj *o = obj;

    /* compute each sort key once */
    for (i = 0; i < NOBJ; i++, o++)
    {
        key[i] = (s32)o->y * (s16)W + o->x;
    }

    /* stable insertion sort: same resulting order as the original bubble sort */
    order[0] = 0;
    for (i = 1; i < NOBJ; i++)
    {
        const s32 k = key[i];
        s16 j = i - 1;
        while (j >= 0 && key[order[j]] > k)
        {
            order[j + 1] = order[j];
            j--;
        }
        order[j + 1] = i;
    }

    for (i = 0; i < NOBJ; i++)
    {
        const Obj *p = &obj[order[i]];
        put(p->x >> 3, p->y >> 3, p->ch);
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
