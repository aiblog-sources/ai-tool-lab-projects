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
static s16 skey[NOBJ];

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
    const s16 lpx = px, lpy = py;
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
        dx = o->x - lpx;
        dy = o->y - lpy;
        /* 16x16->32 multiplies (muls.w), exact for these ranges */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;   /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void sort_by_y(void)
{
    u16 i;

    /* key = y * W + x, computed once per object with shifts (W == 40) */
    for (i = 0; i < NOBJ; i++)
    {
        s16 y = obj[i].y;
        skey[i] = (s16)((y << 5) + (y << 3) + obj[i].x);
        order[i] = (u8)i;
    }

    /* stable insertion sort: same result as the original stable bubble sort */
    for (i = 1; i < NOBJ; i++)
    {
        s16 kv = skey[i];
        u8 ov = order[i];
        s16 *kp = &skey[i];
        u8 *op = &order[i];
        while (kp != skey && kp[-1] > kv)
        {
            kp[0] = kp[-1];
            op[0] = op[-1];
            kp--;
            op--;
        }
        *kp = kv;
        *op = ov;
    }

    for (i = 0; i < NOBJ; i++)
    {
        const Obj *o = &obj[order[i]];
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
