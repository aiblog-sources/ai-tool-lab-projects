The spike is in `redraw_border()`. It runs on frames where `tick % 120 == 20`, which is 10 times in 1,200 frames, and that lines up with your 9 dropped frames.

The cost is the loop, not the DMA. It visits all 1,080 cells in rows 1–27 and runs the border/dot test on each one. Only about 250 of those cells are actually written:

- **Border:** rows 1 and 27 in full, plus columns 0 and 39 on rows 2–26. That's 130 cells.
- **Dots:** inside the border, where `(x + y) & 7 == 0`. Each interior row has at most 5, about 120 in total.

The rewrite below writes only those cells:

- It visits the border cells directly. Their `+`/`#` alternation becomes a running toggle, so there's no per-cell parity test.
- For dots, it computes the first column on each row where `(x + y) & 7 == 0` and steps by 8 from there.

Every other cell in `shadow` is left untouched, as before. That matters because objects can sit on or overlap those cells. The same values reach the same cells, and the queued DMA of rows 1–27 during VBlank is unchanged. So the screen output is identical, and the loop goes from 1,080 conditional iterations to about 250 plain stores.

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

/* Fill a full border row (all W cells) with the alternating '+'/'#' pattern.
   Cell x gets '#' when (x + y + phase) is odd, '+' otherwise. */
static void border_row(u16 *row, u16 odd, u16 hashT, u16 plusT)
{
    u16 a = odd ? hashT : plusT;   /* value for even x */
    u16 b = odd ? plusT : hashT;   /* value for odd x  */
    u16 *end = row + W;
    while (row < end)
    {
        *row++ = a;
        *row++ = b;
    }
}

static void redraw_border(u16 phase)
{
    u16 y;
    const u16 dot = CHAR_TILE('.');
    const u16 hashT = CHAR_TILE('#');
    const u16 plusT = CHAR_TILE('+');

    /* Only touch the cells the original loop wrote:
       - rows 1 and H-1 fully (border)
       - columns 0 and W-1 on rows 2..H-2 (border)
       - interior cells with ((x + y) & 7) == 0 (dots)
       All other cells keep their current contents, exactly as before. */

    border_row(shadow[1], (1 + phase) & 1, hashT, plusT);
    border_row(shadow[H - 1], ((H - 1) + phase) & 1, hashT, plusT);

    for (y = 2; y < H - 1; y++)
    {
        u16 *row = shadow[y];
        u16 x;

        row[0]     = ((y + phase) & 1) ? hashT : plusT;
        row[W - 1] = (((W - 1) + y + phase) & 1) ? hashT : plusT;

        /* first interior x (>= 1) with (x + y) % 8 == 0 */
        x = (8 - (y & 7)) & 7;
        if (x == 0) x = 8;
        for (; x < W - 1; x += 8)
            row[x] = dot;
    }

    /* Push rows 1..H-1 to VRAM by DMA during the coming VBlank.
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