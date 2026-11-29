The stutter comes from `redraw_border()`, which runs once every 120 frames.

**Why it was late.** The function scanned all 1,092 cells of the 40×27 area and tested each one. It then called `VDP_setTileMapXY()` about 250 times, and each call costs roughly 430 cycles. That came to about 160k extra cycles on top of the normal ~74k frame, against a budget of 128k.

**The fix** writes exactly the same cells with exactly the same tile values. All writes still happen within one game loop, so the picture is unchanged. Two things change:

1. **Visit only the cells that change.** The function no longer tests all 1,092 cells. It writes the border rows and columns and the `.` diagonal cells directly.
2. **Write to the VDP data port directly, using auto-increment.**
   - Each border row takes one address setup followed by 40 word writes, at increment 2.
   - Each border column takes one address setup followed by 25 writes, at increment = plane pitch.
   - The dots in each row are 8 tiles apart, so each row takes one address setup with increment 16.
   - Auto-increment is put back to 2 afterwards, and interrupts are masked during the writes. This stops the VBlank handler from touching the VDP control port in the middle of a sequence.

**A second, smaller fix.** `d2 = dx*dx + dy*dy` was calling `__mulsi3` (32×32 multiply) 80 times per frame, about 25k cycles. Both `dx` and `dy` are always within ±320, so they now use native 16×16→32 `muls`. The result is identical, and this frees up headroom in every frame.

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
        /* |dx|,|dy| stay well inside 16 bits: use native 16x16->32 muls */
        dx = o->x - px;
        dy = o->y - py;
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += d2 / 4096;
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

/* Same cells, same tiles as the original cell-by-cell scan, but written
   straight to the VDP with auto-increment, visiting only cells that change. */
static void redraw_border(u16 phase)
{
    vu16 *data = (vu16 *) VDP_DATA_PORT;
    vu32 *ctrl = (vu32 *) VDP_CTRL_PORT;
    const u16 base = VDP_getBGAAddress();
    const u16 pitch = VDP_getPlaneWidth() * 2;
    u16 t[2];
    u16 dot;
    u16 x, y, addr;

    t[0] = TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + '+' - 32);
    t[1] = TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + '#' - 32);
    dot  = TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + '.' - 32);

    SYS_disableInts();

    /* top border row (y = 1) */
    VDP_setAutoInc(2);
    addr = base + 1 * pitch;
    *ctrl = VDP_WRITE_VRAM_ADDR((u32) addr);
    for (x = 0; x < W; x++) *data = t[(x + 1 + phase) & 1];

    /* bottom border row (y = H - 1) */
    addr = base + (H - 1) * pitch;
    *ctrl = VDP_WRITE_VRAM_ADDR((u32) addr);
    for (x = 0; x < W; x++) *data = t[(x + (H - 1) + phase) & 1];

    /* left (x = 0) and right (x = W - 1) columns, y = 2 .. H - 2 */
    VDP_setAutoInc(pitch);
    addr = base + 2 * pitch;
    *ctrl = VDP_WRITE_VRAM_ADDR((u32) addr);
    for (y = 2; y < H - 1; y++) *data = t[(y + phase) & 1];

    addr = base + 2 * pitch + (W - 1) * 2;
    *ctrl = VDP_WRITE_VRAM_ADDR((u32) addr);
    for (y = 2; y < H - 1; y++) *data = t[(W - 1 + y + phase) & 1];

    /* interior dots where ((x + y) & 7) == 0, x = 1 .. W - 2, spaced 8 tiles */
    VDP_setAutoInc(16);
    for (y = 2; y < H - 1; y++)
    {
        u16 x0 = (8 - (y & 7)) & 7;
        if (x0 == 0) x0 = 8;
        addr = base + y * pitch + x0 * 2;
        *ctrl = VDP_WRITE_VRAM_ADDR((u32) addr);
        for (x = x0; x < W - 1; x += 8) *data = dot;
    }

    VDP_setAutoInc(2);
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