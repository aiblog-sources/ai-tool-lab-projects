The drops come from `sort_by_y()`. It runs once every 30 frames (`tick % 30 == 7`). 1,190 / 30 ≈ 40 calls, which matches a p99 near 127k cycles while the median is 52k. On those frames the insertion sort plus 40 tilemap writes adds about 75k cycles to a loop that is already at 52k, so some of them run past the frame.

**What the sort affects on screen:** it only matters where several objects share the same 8×8 cell. In that case the one drawn last (largest `key`, with ties going to the higher index) ends up on screen. Objects in different cells don't overwrite each other, so their drawing order makes no difference to the final tilemap.

**The fix:** I replaced the sort with a single pass over a 40×28 "winner per cell" table. For each object it records which object would have been drawn last in that cell. It then draws only those winners and clears the entries it used. The resulting tilemap is the same as before, including the case where an object overwrites the `@` on the player's cell. The cost is a few small loops plus at most 40 tile writes, instead of a sort that can take tens of thousands of cycles.

```c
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

/* Per-cell "last drawn object" table: 0 = empty, else object index + 1. */
static u8 cellwin[W * H];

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
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

/* Same final tilemap as drawing all objects in stable sorted order of
   key = y*W + x: within each cell, the object drawn last is the one with
   the largest key (ties -> highest index). Objects in different cells
   don't overlap, so only those per-cell winners need to be drawn. */
static void sort_by_y(void)
{
    static s32 key[NOBJ];
    static u16 cell[NOBJ];
    u16 i;

    for (i = 0; i < NOBJ; i++)
    {
        const Obj *o = &obj[i];
        u16 c = (u16)(o->y >> 3) * W + (u16)(o->x >> 3);
        u8 w;
        s32 k = (s32)o->y * W + o->x;
        key[i] = k;
        cell[i] = c;
        w = cellwin[c];
        /* ascending i: equal key means later in stable order -> wins */
        if (w == 0 || k >= key[w - 1]) cellwin[c] = (u8)(i + 1);
    }

    for (i = 0; i < NOBJ; i++)
    {
        if (cellwin[cell[i]] == (u8)(i + 1))
        {
            const Obj *o = &obj[i];
            put(o->x >> 3, o->y >> 3, o->ch);
        }
    }

    for (i = 0; i < NOBJ; i++)
        cellwin[cell[i]] = 0;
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
```