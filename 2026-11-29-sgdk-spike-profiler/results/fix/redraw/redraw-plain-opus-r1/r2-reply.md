The dropped frames line up with the border redraw. `tick % 120 == 20` is true 10 times in 1,200 frames, and you saw 9 drops.

**Cause:** `VDP_setTileMapDataRect(..., DMA)` starts the transfer immediately, not in the next vblank. My comment saying it "runs during the next vblank" was wrong. During active display the VDP only has small gaps for DMA, about 18 bytes per scanline. The 68000 is halted for the whole transfer. Rows 1 to 27 are 2,160 bytes, so the CPU stalls for roughly 120 scanlines. That pushes the loop past one frame.

**Fix:** Use `DMA_QUEUE`. The 27 row transfers are then queued and flushed inside `SYS_doVBlankProcess()`. Vblank bandwidth is around 7 KB per frame on NTSC, so 2,160 bytes fits easily.

The output is unchanged. The upload happens after all of the frame's `put()` calls, and `shadow` is not touched again before the flush. The queued data is therefore the same as what the immediate DMA wrote, and it lands in the same vblank the frame is shown in.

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

/* RAM copy of plane A rows 0..H-1, columns 0..W-1 (row 0 unused: SCORE text).
   Planes are cleared to tile 0 at boot, so zero-init matches VRAM. */
static u16 shadow[H][W];

#define TILE_OF(c) TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + (c) - 32)

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

static void put(u16 x, u16 y, char c)
{
    u16 t = TILE_OF(c);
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
        /* 16x16->32 multiplies (muls) instead of 32-bit multiply calls */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;   /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void redraw_border(u16 phase)
{
    u16 x, y;
    const u16 tHash = TILE_OF('#');
    const u16 tPlus = TILE_OF('+');
    const u16 tDot  = TILE_OF('.');

    /* top (y = 1) and bottom (y = H-1) rows */
    for (x = 0; x < W; x++)
    {
        shadow[1][x]     = ((x + 1 + phase) & 1) ? tHash : tPlus;
        shadow[H - 1][x] = ((x + (H - 1) + phase) & 1) ? tHash : tPlus;
    }
    /* left/right columns and interior dots */
    for (y = 2; y < H - 1; y++)
    {
        u16 *row = shadow[y];
        row[0]     = ((y + phase) & 1) ? tHash : tPlus;
        row[W - 1] = (((W - 1) + y + phase) & 1) ? tHash : tPlus;
        /* first x in 1..W-2 with ((x + y) & 7) == 0 */
        x = (8 - (y & 7)) & 7;
        if (x == 0) x = 8;
        for (; x < W - 1; x += 8)
            row[x] = tDot;
    }

    /* Queue the upload of rows 1..H-1: the DMA queue is flushed inside
       SYS_doVBlankProcess() during vblank, where DMA is fast and does not
       stall the CPU in the middle of the frame (plain DMA mode starts the
       transfer immediately, during active display). shadow is not modified
       again before the flush, so the transferred data is identical. */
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