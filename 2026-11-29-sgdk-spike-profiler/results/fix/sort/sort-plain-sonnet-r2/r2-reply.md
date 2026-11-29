The extra cost on spike frames came from `sort_by_y()`, which runs on every 30th frame. Its insertion sort does up to about 780 inner steps, and it then makes 40 more VDP tilemap writes on top of the roughly 81 writes every frame already makes. Two changes remove that cost without changing what ends up on screen:

1. **The sort is replaced by a linear pass.** The sort was only used to draw objects in key order, so when several objects share a cell, the one drawn last wins. That winner is the object with the largest `(key, index)`, because the stable sort puts higher indices later on equal keys. A cell-owner table finds the same winner for every cell in one pass. The tilemap ends up exactly as it did after the sort.
2. **Tilemap writes go through a shadow buffer.** `put()` remembers what each cell currently holds and skips the VDP write when nothing would change. The tilemap at vblank is the same, with fewer writes on every frame, including the redraws in the sort frames.

Game logic, timing, score and hit counting, and drawing order are all unchanged.

```c
#include <genesis.h>

#define NOBJ 40
#define W 40
#define H 28
#define NONE 0xFF

typedef struct { s16 x, y, vx, vy; u16 ch; } Obj;

static Obj obj[NOBJ];
static s16 px = 160, py = 112;
static u32 seed = 1;
static u32 score, hi = 50000;
static u16 tick, hits;

/* Shadow of the BG_A tilemap cells we write (NONE = unknown/untouched) */
static u8 shadow[H][W];
/* Per-cell "winning" object for the y-order redraw (NONE = empty) */
static u8 owner[H][W];

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

static void put(u16 x, u16 y, char c)
{
    u8 *s = &shadow[y][x];
    if (*s == (u8)c) return;            /* cell already shows this char */
    *s = (u8)c;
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
        d2 = (s32)dx * dx + (s32)dy * dy;
        if (d2 < 256) { hits++; score += 10; }
        score += d2 / 4096;
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

/*
 * Equivalent to: stable-sort objects by key = y*40 + x and redraw them in
 * that order. The final tilemap only depends on which object is drawn last
 * in each cell, i.e. the one with the largest (key, index). Find that per
 * cell in O(n) instead of sorting.
 */
static void sort_by_y(void)
{
    static s16 key[NOBJ];
    u16 i;

    for (i = 0; i < NOBJ; i++)
    {
        const Obj *o = &obj[i];
        s16 y = o->y;
        u8 *ow = &owner[o->y >> 3][o->x >> 3];
        s16 k = (y << 5) + (y << 3) + o->x;
        key[i] = k;
        /* i increases, so ties go to the later index (stable-sort order) */
        if (*ow == NONE || k >= key[*ow]) *ow = (u8)i;
    }

    for (i = 0; i < NOBJ; i++)
    {
        const Obj *o = &obj[i];
        u16 cx = o->x >> 3, cy = o->y >> 3;
        u8 w = owner[cy][cx];
        if (w != NONE)
        {
            put(cx, cy, obj[w].ch);
            owner[cy][cx] = NONE;
        }
    }
}

int main(bool hard)
{
    memset(shadow, NONE, sizeof(shadow));
    memset(owner, NONE, sizeof(owner));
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