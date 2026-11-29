The stutter comes from `redraw_border`. Every 120 frames it calls `VDP_setTileMapXY` about 1,100 times in a single loop. Each call sets the VDP address and writes one word, so that one frame runs far past the ~128k-cycle budget.

The per-frame object update was also slower than it needed to be:
- `d2 / 4096` is a signed 32-bit division, which goes through a slow library call.
- `dx * dx` with `s32` operands goes through a 32-bit multiply library call (`__mulsi3`) instead of the 68000's 16×16 `muls`.

**The fix keeps behavior and visuals identical:**
1. **RAM copy of the screen.** `put()` now also records every tile it writes in a RAM array. `redraw_border` changes that array only, which is cheap. It then sends rows 1..27 to the VDP in one transfer that runs during VBlank. The redraw still lands in the same frame and in the same order, after the objects and player are drawn. So, as before, dots still overwrite anything on them for that one frame.
2. **Cheaper math.** `d2 / 4096` becomes `d2 >> 12`. This gives the same result because `d2` is never negative. The squares now use 16-bit operands, so they compile to `muls.w`. The values still fit, since |dx| and |dy| are at most 320.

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

/* RAM mirror of the BG_A tilemap cells we draw to (VRAM starts cleared = 0) */
static u16 shadow[H][W];

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

#define CHAR_TILE(c) TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + (c) - 32)

static void put(u16 x, u16 y, char c)
{
    const u16 t = CHAR_TILE(c);
    if (x < W && y < H) shadow[y][x] = t;
    VDP_setTileMapXY(BG_A, t, x, y);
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
        /* 16x16 -> 32 multiplies (muls.w), no library call */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)(d2 >> 12);   /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void redraw_border(u16 phase)
{
    u16 x, y;
    const u16 dot = CHAR_TILE('.');
    const u16 hashT = CHAR_TILE('#');
    const u16 plusT = CHAR_TILE('+');

    /* Update the RAM mirror only (cheap)... */
    for (y = 1; y < H; y++)
    {
        u16 *row = shadow[y];
        for (x = 0; x < W; x++)
            if (x == 0 || y == 1 || x == W - 1 || y == H - 1)
                row[x] = ((x + y + phase) & 1) ? hashT : plusT;
            else if (((x + y) & 7) == 0)
                row[x] = dot;
    }

    /* ...then push rows 1..H-1 to VRAM by DMA during the coming VBlank.
       The buffer is not touched again until after that VBlank. */
    VDP_setTileMapDataRect(BG_A, &shadow[1][0], 0, 1, W, H - 1, W, DMA_QUEUE);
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
        if (tick % 120 == 20) redraw_border(tick >> 7);
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
```