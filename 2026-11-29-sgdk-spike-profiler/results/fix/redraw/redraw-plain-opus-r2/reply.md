The stutter comes from the frame where `tick % 120 == 20`. On that frame `redraw_border()` runs on top of the normal work:

* It walks all 1080 cells (27×40), testing conditions for each one.
* It makes about 250 separate `VDP_setTileMapXY` calls. Each call sets a VRAM address and writes one word, mostly during active display, where VRAM access is slow.

On a 7.67 MHz 68000 this does not fit in one frame. The normal per-frame work in `update_objs()` is also more expensive than it needs to be:

* `dx*dx + dy*dy` uses 32×32 multiplies, which compile to `__mulsi3` calls.
* `d2 / 4096` compiles to a `__divsi3` call.

That leaves less headroom.

The changes below keep every write in the same order with the same values, so the picture is identical:

1. **Shadow copy of plane A rows.** `put()` still writes the tile to VRAM immediately, as before. It also stores the tile in a RAM copy of the plane (64 tiles wide, the same layout as VRAM).
2. **The border redraw only touches cells it actually changes.** It writes the two full rows, the two side columns, and the dots, using a step of 8 instead of testing every cell. These writes go only to the shadow copy. One DMA transfer is then queued, and SGDK runs it at the start of vblank, when VRAM access is fastest. It is about 3.4 KB, well within the vblank DMA budget. The DMA copies the shadow, which also holds every write made earlier that frame. So VRAM ends up exactly as the old code left it, and nothing writes to that area again until the next frame.
3. **Faster distance math with the same results.** The coordinates fit in 16 bits, so `(s16)*(s16)` compiles to a single `muls` instruction. `d2` can never be negative, so `d2 >> 12` gives the same result as `d2 / 4096`.

```c
#include <genesis.h>

#define NOBJ 40
#define W 40
#define H 28
#define PLANE_W 64   /* BG_A tilemap width in tiles (64x32 plane) */

typedef struct { s16 x, y, vx, vy; u16 ch; } Obj;

static Obj obj[NOBJ];
static s16 px = 160, py = 112;
static u32 seed = 1;
static u32 score, hi = 50000;
static u16 tick, hits;

/* RAM mirror of BG_A rows 0..H-1, same layout as VRAM (64 tiles per row). */
static u16 shadow[H][PLANE_W];

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

#define TILE_OF(c) TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + (c) - 32)

/* Immediate write, exactly like before, plus keep the mirror in sync. */
static inline void put(u16 x, u16 y, char c)
{
    u16 t = TILE_OF(c);
    shadow[y][x] = t;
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
        /* 16x16->32 multiplies (single muls), same values as before */
        d2 = (s32)dx * dx + (s32)dy * dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)(d2 >> 12);   /* d2 >= 0, identical to d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

/* Same cells, same values as the original loop, but written to the RAM
   mirror only; the whole area is then pushed to VRAM by one DMA in vblank. */
static void redraw_border(u16 phase)
{
    u16 x, y;
    const u16 tHash = TILE_OF('#');
    const u16 tPlus = TILE_OF('+');
    const u16 tDot  = TILE_OF('.');

    /* top (y=1) and bottom (y=H-1) rows */
    for (x = 0; x < W; x++)
    {
        shadow[1][x]     = ((x + 1 + phase) & 1)     ? tHash : tPlus;
        shadow[H - 1][x] = ((x + H - 1 + phase) & 1) ? tHash : tPlus;
    }

    for (y = 2; y < H - 1; y++)
    {
        u16 *row = shadow[y];
        /* left and right columns */
        row[0]     = ((y + phase) & 1)         ? tHash : tPlus;
        row[W - 1] = ((W - 1 + y + phase) & 1) ? tHash : tPlus;

        /* interior dots: x in 1..W-2 with ((x + y) & 7) == 0 */
        x = (8 - (y & 7)) & 7;
        if (x == 0) x = 8;
        for (; x < W - 1; x += 8)
            row[x] = tDot;
    }

    /* rows 1..H-1, contiguous in VRAM; transferred at vblank start */
    DMA_queueDma(DMA_VRAM, (void *)shadow[1],
                 VDP_BG_A + (1 * PLANE_W * 2),
                 (H - 1) * PLANE_W, 2);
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

Notes:
* The shadow buffer starts as all zeros, which matches the plane SGDK clears at startup. Columns 40–63 and any cells never written stay 0 in both the buffer and VRAM, so the DMA cannot change anything you would see.
* Row 0, where "SCORE" is drawn, is outside the DMA range, so it is not touched.
* The cost is 3.5 KB of RAM for the shadow buffer.