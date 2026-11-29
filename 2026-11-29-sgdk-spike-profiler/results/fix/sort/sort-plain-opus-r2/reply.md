The stutter comes from `sort_by_y()`, which runs every 30 frames.

**Why it drops frames**

- **Too many comparisons.** The bubble sort makes 40·39/2 = 780 comparisons.
- **Expensive comparisons.** Each comparison rebuilds two keys of the form `(s32)y * W + x`. That means two 32-bit multiplies, which GCC on the 68000 usually turns into calls to `__mulsi3`. It also re-reads values through `order[]` every time.
- **Total cost.** That adds up to a few hundred thousand cycles. One NTSC frame has only about 128k cycles (7.67 MHz / 60), so every 30th frame runs late.

**What I changed**

1. **Compute each key once per sort.** The sort now builds 40 keys up front with a 16×16→32 `muls`. The keys always fit in 16 bits: x is about 4 to 308 and y is about 12 to 212.
2. **Replace the bubble sort with an insertion sort on those keys.** Bubble sort is stable, and insertion sort with a strict `>` is stable too. So for equal keys, the resulting `order[]` is exactly the same as before. The redraw order is therefore unchanged, and so is the picture.
3. **Cheaper distance check in `update_objs()`.** This one is minor, but it runs every frame. `dx` and `dy` are now `s16`, so `dx*dx` becomes a single `muls` instead of a `__mulsi3` call. The results are identical: |dx| ≤ 320, so the squares fit easily in s32.

Game logic, the random sequence and the drawing order are all unchanged.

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
static u8 order[NOBJ];
static s16 sortkey[NOBJ];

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
        /* 16x16->32 multiplies (single muls instruction) */
        d2 = (s32)dx * dx + (s32)dy * dy;
        if (d2 < 256) { hits++; score += 10; }
        score += d2 / 4096;
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void sort_by_y(void)
{
    u16 i;
    s16 j;

    /* Precompute keys once (values fit easily in 16 bits). */
    for (i = 0; i < NOBJ; i++)
    {
        order[i] = i;
        sortkey[i] = (s16)(obj[i].y * W + obj[i].x);
    }

    /* Stable insertion sort: same resulting order as the original bubble sort. */
    for (i = 1; i < NOBJ; i++)
    {
        u8 idx = order[i];
        s16 k = sortkey[i];
        j = (s16)i - 1;
        while (j >= 0 && sortkey[j] > k)
        {
            sortkey[j + 1] = sortkey[j];
            order[j + 1] = order[j];
            j--;
        }
        sortkey[j + 1] = k;
        order[j + 1] = idx;
    }

    for (i = 0; i < NOBJ; i++)
    {
        Obj *o = &obj[order[i]];
        put(o->x >> 3, o->y >> 3, o->ch);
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
        if (tick % 30 == 7) sort_by_y();
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
```

The sort frame should now cost tens of thousands of cycles instead of hundreds of thousands, so it fits inside a single frame along with the normal update. I haven't built or run this here, on hardware or in an emulator. It's worth timing that frame there to confirm the stutter is gone.