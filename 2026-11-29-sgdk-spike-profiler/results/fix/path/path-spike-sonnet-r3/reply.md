The spikes come entirely from `find_path()`. Every 45 ticks it runs a breadth-first search over the whole 40×26 playfield. Each cell it visits costs two divisions (`c / W`, `c % W`) and four neighbour checks. When the target is far away, that adds up to 500k–820k cycles, which is 4–6 frames.

The grid has no obstacles. The only limits are columns 0..39 and rows 2..27, since the BFS never steps above row 2. On an open 4-connected grid like that, the BFS distance is exactly the Manhattan distance |dx| + |dy|. So I replaced the flood fill with that closed-form calculation. It gives the same `path_len` in every case:

- If the target is reachable, `path_len` is |dx| + |dy|. This includes start == target, which gives 0.
- If the target is outside the reachable area, `path_len` is still 0xFF. This happens when `obj[0]` bounces into row 1 (y between 12 and 15). The BFS would have filled every reachable cell, never reached the target, and read back the memset value 0xFF.

The player's own cell is always in rows 5..20 and columns 5..36, so the start is always valid. The cost drops from up to ~800k cycles to a few hundred, and nothing else changes.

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

/* The former BFS flood-filled an obstacle-free 4-connected grid whose
   reachable area is columns 0..W-1, rows 2..H-1. On such a grid the BFS
   distance equals the Manhattan distance; a target outside that area is
   never reached and kept the memset value 0xFF. Same result, O(1) cost. */
static void find_path(void)
{
    u16 sx = px >> 3, sy = py >> 3;
    u16 tx = obj[0].x >> 3, ty = obj[0].y >> 3;

    if (sx == tx && sy == ty)
    {
        path_len = 0;
    }
    else if (tx >= W || ty < 2 || ty >= H)
    {
        path_len = 0xFF;
    }
    else
    {
        u16 ddx = (sx > tx) ? (sx - tx) : (tx - sx);
        u16 ddy = (sy > ty) ? (sy - ty) : (ty - sy);
        path_len = (u8)(ddx + ddy);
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
        if (tick % 45 == 30) find_path();
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
```