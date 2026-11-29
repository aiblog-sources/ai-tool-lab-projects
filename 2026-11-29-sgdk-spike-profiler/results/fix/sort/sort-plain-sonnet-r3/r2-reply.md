The spike comes from the frame where `sort_by_y()` runs. That is every 30 ticks, which matches the 39 drops in 1,160 loops. Every frame was also paying for avoidable work. Changes:

1. **`put()` writes straight to the VDP ports** and is inlined. It uses a cached plane base and row stride instead of calling `VDP_setTileMapXY` about 82 times per frame (122 on sort frames). The VRAM writes are the same, in the same order. Like `VDP_setTileMapXY`, it writes the control port and then the data port, so it adds no new interrupt hazard.
2. **The distance uses 16-bit multiplies.** `dx` and `dy` always fit in `s16`, so each square compiles to one `muls.w` instead of a `__mulsi3` library call. That removes 80 library calls per frame. `d2` is never negative, so `d2 / 4096` becomes `d2 >> 12` with the same result.
3. **The sort is cheaper.** The keys (`y*40 + x`, always under about 9,300) fit in `s16`. The stable insertion sort now works on packed local key/index arrays. It is still strictly stable, so the draw order is the same.

The writes and their order are unchanged, so the tilemap and score match the original on every frame. This includes cells where objects overlap and the sort-frame redraw that can cover the `@`.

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

static u16 planeBase;
static u16 planeStride;

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

/* Same VRAM write as VDP_setTileMapXY(BG_A, ...), without the call/lookup overhead. */
static inline void put(u16 x, u16 y, char c)
{
    u32 addr = (u32)(u16)(planeBase + (u16)(y * planeStride) + (x << 1));
    *(vu32 *)GFX_CTRL_PORT = GFX_WRITE_VRAM_ADDR(addr);
    *(vu16 *)GFX_DATA_PORT = TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + c - 32);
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
    Obj *o = obj;
    const s16 lpx = px, lpy = py;

    for (i = 0; i < NOBJ; i++, o++)
    {
        s16 dx, dy;
        u32 d2;
        put(o->x >> 3, o->y >> 3, ' ');
        o->x += o->vx;
        o->y += o->vy;
        if (o->x < 8 || o->x > W * 8 - 16) o->vx = -o->vx;
        if (o->y < 16 || o->y > H * 8 - 16) o->vy = -o->vy;
        dx = o->x - lpx;
        dy = o->y - lpy;
        /* 16x16->32 multiplies (muls.w) instead of __mulsi3; result is identical */
        d2 = (u32)((s32)dx * (s32)dx) + (u32)((s32)dy * (s32)dy);
        if (d2 < 256) { hits++; score += 10; }
        score += d2 >> 12;          /* d2 >= 0, so same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void sort_by_y(void)
{
    s16 key[NOBJ];
    u8 idx[NOBJ];
    u16 i;

    /* key = y * W + x (W == 40), fits easily in s16 */
    for (i = 0; i < NOBJ; i++)
    {
        s16 y = obj[i].y;
        s16 k = (s16)((y << 5) + (y << 3) + obj[i].x);
        s16 j = (s16)i - 1;

        /* stable insertion: strict '>' keeps equal keys in index order */
        while (j >= 0 && key[j] > k)
        {
            key[j + 1] = key[j];
            idx[j + 1] = idx[j];
            j--;
        }
        key[j + 1] = k;
        idx[j + 1] = (u8)i;
    }

    for (i = 0; i < NOBJ; i++)
    {
        const Obj *o = &obj[idx[i]];
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

int main(bool hard)
{
    (void)hard;

    planeBase = VDP_getBGAAddress();
    planeStride = VDP_getPlaneWidth() * 2;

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