The stutter comes from `redraw_border()`, not from the lines at the top of the profile. The profile is averaged over all frames, so the border redraw looks small. It runs only once every 120 loops, when `tick % 120 == 20`, but that loop is the 233k-cycle (182%) spike. A normal loop takes about 74k cycles, roughly 58% of a frame.

`redraw_border` loops over all 40×27 = 1080 cells. For every border cell and every interior dot (about 240 cells) it calls `VDP_setTileMapXY`, which costs around 360 cycles per call according to the profile.

**Fix:** keep the same writes, in the same frame, in the same order relative to the object and player drawing, so the picture is identical. The changes are in how the writes are made:

1. **Faster border redraw:**
   - The top row (y=1) and bottom row (y=27) are each sent as one run of 40 sequential words to the VDP data port, using the normal auto-increment of 2.
   - The side columns and the `.` cells are written directly to the VDP ports.
   - The loop now visits only cells that get written. For the dots it steps by 8 along each row, instead of testing all 1080 cells.
   - Interior cells that are not dots are still left alone, so objects in them survive as before.
   - This cuts the spike from about 158k extra cycles to a few thousand.
2. **Cheaper per-object math:** `dx` and `dy` are always within ±320, so `dx*dx + dy*dy` can use 16×16 `muls` instead of the 32×32 `__mulsi3` library call. `d2` is never negative, so `d2 / 4096` becomes `d2 >> 12`, which gives the same result. This roughly halves the second-largest line in the profile and leaves more headroom.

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
        /* |dx|,|dy| <= ~320: 16x16->32 multiply (muls.w) is exact */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;          /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

/* Same cells, same tiles as the original per-cell loop, but written
   straight to the VDP ports and only visiting cells that change. */
static void redraw_border(u16 phase)
{
    vu32 *ctrl = (vu32 *) VDP_CTRL_PORT;
    vu16 *data = (vu16 *) VDP_DATA_PORT;
    const u16 base  = VDP_getPlaneAddress(BG_A, 0, 0);
    const u16 pitch = VDP_getPlaneAddress(BG_A, 0, 1) - base;
    const u16 fbase = TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX - 32);
    const u16 tHash = fbase + '#';
    const u16 tPlus = fbase + '+';
    const u16 tDot  = fbase + '.';
    u16 x, y, addr;

    SYS_disableInts();
    VDP_setAutoInc(2);

    /* top row y = 1 and bottom row y = H-1: full rows, sequential */
    y = 1;
    addr = base + y * pitch;
    *ctrl = GFX_WRITE_VRAM_ADDR((u32) addr);
    for (x = 0; x < W; x++)
        *data = ((x + y + phase) & 1) ? tHash : tPlus;

    y = H - 1;
    addr = base + y * pitch;
    *ctrl = GFX_WRITE_VRAM_ADDR((u32) addr);
    for (x = 0; x < W; x++)
        *data = ((x + y + phase) & 1) ? tHash : tPlus;

    /* middle rows: side columns and interior dots, in row order */
    for (y = 2; y < H - 1; y++)
    {
        u16 row = base + y * pitch;

        *ctrl = GFX_WRITE_VRAM_ADDR((u32) row);
        *data = ((0 + y + phase) & 1) ? tHash : tPlus;

        /* first x >= 1 with ((x + y) & 7) == 0 */
        x = (8 - (y & 7)) & 7;
        if (x == 0) x = 8;
        for (; x < W - 1; x += 8)
        {
            *ctrl = GFX_WRITE_VRAM_ADDR((u32) (row + x * 2));
            *data = tDot;
        }

        *ctrl = GFX_WRITE_VRAM_ADDR((u32) (row + (W - 1) * 2));
        *data = ((W - 1 + y + phase) & 1) ? tHash : tPlus;
    }

    SYS_enableInts();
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
- The order of writes within each frame is unchanged:
  - Objects and the player are drawn first.
  - The border and dots are drawn afterwards, so a dot can still overwrite an object for that frame, as in the original.
  - Interior cells that are not dots are never touched.
- Interrupts are disabled around the direct port writes. This stops the vertical-blank interrupt from changing the VDP address in the middle of a write sequence.
- `VDP_getPlaneAddress` is used to find the plane base and row pitch, so the code still works if the plane size or address is changed.

I haven't built or profiled this. Re-run the profiler and check that the max per-loop time stays below 128,005 cycles.