The stutter has two causes. I fixed both without changing any game logic or what ends up on screen.

**1. The spike: `redraw_border()`.**
- It runs every 120 ticks.
- It loops over all 1,080 cells of the screen to find the ~250 cells it needs.
- It writes each of those cells with `VDP_setTileMapXY` (~360 cycles per call). That frame costs about 233k cycles, nearly two frames.

The fix:
- The dot cells never move, so I build a table of their VRAM addresses once at startup.
- The border is the outer rows and columns, so I loop over them directly.
- Each cell is written straight to the VDP ports (one control long and one data word).

The redraw now costs a few thousand cycles instead of ~160k. It writes exactly the same cells with the same tiles. The object and player cell writes also use this faster path, which lowers the average cost of every loop.

**2. The second hotspot: `dx*dx + dy*dy`.**
- `dx` and `dy` were `s32`, so each multiply became a call to the slow software routine `__mulsi3` (~25k cycles per loop).
- Their values always fit in 16 bits, so I made them `s16` and cast to `s32` for the multiply. GCC then emits a single `muls.w`, and the result is identical.
- `d2` is never negative, so `d2 / 4096` is the same as `d2 >> 12`, which avoids the signed-division fix-up code.

```c
#include <genesis.h>

#define NOBJ 40
#define W 40
#define H 28
#define MAXDOTS 200

typedef struct { s16 x, y, vx, vy; u16 ch; } Obj;

static Obj obj[NOBJ];
static s16 px = 160, py = 112;
static u32 seed = 1;
static u32 score, hi = 50000;
static u16 tick, hits;

/* cached plane A layout */
static u16 planeBase;
static u16 planeStride;   /* bytes per tilemap row */

/* precomputed VRAM addresses of the interior '.' cells */
static u16 dotAddr[MAXDOTS];
static u16 dotCount;

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

static inline u16 tileOf(char c)
{
    return TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + c - 32);
}

static inline u16 cellAddr(u16 x, u16 y)
{
    return planeBase + (y * planeStride) + (x << 1);
}

static inline void vput(u16 addr, u16 tile)
{
    *((vu32*) VDP_CTRL_PORT) = GFX_WRITE_VRAM_ADDR((u32) addr);
    *((vu16*) VDP_DATA_PORT) = tile;
}

static inline void put(u16 x, u16 y, char c)
{
    vput(cellAddr(x, y), tileOf(c));
}

static void init_plane_info(void)
{
    u16 x, y;

    planeBase = VDP_getBGAAddress();
    planeStride = VDP_getPlaneWidth() * 2;

    dotCount = 0;
    for (y = 2; y < H - 1; y++)
        for (x = 1; x < W - 1; x++)
            if (((x + y) & 7) == 0 && dotCount < MAXDOTS)
                dotAddr[dotCount++] = cellAddr(x, y);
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
        d2 = (s32) dx * dx + (s32) dy * dy;   /* muls.w, no __mulsi3 */
        if (d2 < 256) { hits++; score += 10; }
        score += d2 >> 12;                    /* d2 >= 0, same as / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void redraw_border(u16 phase)
{
    const u16 tHash = tileOf('#');
    const u16 tPlus = tileOf('+');
    const u16 tDot = tileOf('.');
    u16 x, y, i;

    /* top (y = 1) and bottom (y = H - 1) rows */
    for (x = 0; x < W; x++)
    {
        vput(cellAddr(x, 1), ((x + 1 + phase) & 1) ? tHash : tPlus);
        vput(cellAddr(x, H - 1), ((x + (H - 1) + phase) & 1) ? tHash : tPlus);
    }

    /* left (x = 0) and right (x = W - 1) columns */
    for (y = 2; y < H - 1; y++)
    {
        vput(cellAddr(0, y), ((y + phase) & 1) ? tHash : tPlus);
        vput(cellAddr(W - 1, y), (((W - 1) + y + phase) & 1) ? tHash : tPlus);
    }

    /* interior dots */
    for (i = 0; i < dotCount; i++)
        vput(dotAddr[i], tDot);
}

int main(bool hard)
{
    init_plane_info();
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