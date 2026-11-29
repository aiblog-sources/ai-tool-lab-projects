The stutter has a clear source. Every 90 frames, `spawn_wave()` runs on top of the normal frame's work, and that pushes the loop past one video frame. It does 40 `isqrt()` calls and 80 signed 32-bit divisions. The 68000 has no 32-bit divide, so GCC calls the slow software routine `__divsi3` for each one. Every frame also does 80 software 32-bit multiplies (`__mulsi3`) for the distance checks and 82 tilemap writes through the full SGDK call path. Together that adds up to more than one frame of CPU time.

I made each of these cheaper in a way that gives exactly the same results:

* **Multiplies:** `dx` and `dy` always fit in 16 bits, so `(s32)(s16)a * (s16)b` lets GCC use the 68000's hardware `muls.w` instruction instead of `__mulsi3`.
* **Divisions:**
  * `d2` is never negative, so `d2 / 4096` becomes an unsigned shift, `(u32)d2 >> 12`.
  * In `spawn_wave`, `len = floor(sqrt(dx²+dy²))` is always at least `|dx|` and `|dy|`. So `dx*4` fits in 16 bits and the quotient is between -4 and 4. A single hardware `divs.w` instruction gives the same truncated result as the C division.
* **Square root:** `isqrt` now starts its scan at `1<<20` instead of `1<<30`. It is still exact for any input below 2²², and the largest possible input here is about 1.1·10⁵.
* **Tilemap writes:** `put()` writes the VRAM address and tile word straight to the VDP ports. The address uses the plane address, a precomputed row shift and the same tile attribute. That is the same write `VDP_setTileMapXY` performs, without its per-call overhead.

The game logic, the order of the writes, the random sequence and what appears on screen are all unchanged. I have not built or timed this on hardware or an emulator.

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

static u16 planeA;      /* VRAM address of plane A */
static u16 rowShift;    /* log2(plane width) */

#define VDP_DATA16 (*((volatile u16*)0xC00000))
#define VDP_CTRL32 (*((volatile u32*)0xC00004))

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

/* Same effect as VDP_setTileMapXY(BG_A, ...), written directly to the VDP. */
static inline void put(u16 x, u16 y, char c)
{
    u16 addr = planeA + (((y << rowShift) + x) << 1);
    VDP_CTRL32 = GFX_WRITE_VRAM_ADDR((u32)addr);
    VDP_DATA16 = TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + c - 32);
}

/* 16x16 -> 32 signed multiply using muls.w */
static inline s32 mul16(s16 a, s16 b)
{
    return (s32)a * (s32)b;
}

/* 16/16 signed division using divs.w (quotient must fit in 16 bits) */
static inline s16 divs16(s16 n, s16 d)
{
    s32 r = n;
    __asm__ ("divs.w %1,%0" : "+d" (r) : "d" (d) : "cc");
    return (s16)r;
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
    u32 sc = score;
    u16 h = hits;

    for (i = 0; i < NOBJ; i++, o++)
    {
        s16 dx, dy;
        s32 d2;
        put(o->x >> 3, o->y >> 3, ' ');
        o->x += o->vx;
        o->y += o->vy;
        if (o->x < 8 || o->x > W * 8 - 16) o->vx = -o->vx;
        if (o->y < 16 || o->y > H * 8 - 16) o->vy = -o->vy;
        dx = o->x - lpx;
        dy = o->y - lpy;
        d2 = mul16(dx, dx) + mul16(dy, dy);
        if (d2 < 256) { h++; sc += 10; }
        sc += (u32)d2 >> 12;        /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }

    score = sc;
    hits = h;
}

/* Exact floor(sqrt(v)) for v < 2^22 (inputs here are < ~1.1e5). */
static u16 isqrt(u32 v)
{
    u32 r = 0, bit = 1UL << 20;
    while (bit > v) bit >>= 2;
    while (bit)
    {
        if (v >= r + bit) { v -= r + bit; r = (r >> 1) + bit; }
        else r >>= 1;
        bit >>= 2;
    }
    return (u16)r;
}

static void spawn_wave(void)
{
    u16 i;
    const s16 lpx = px, lpy = py;
    Obj *o = obj;

    for (i = 0; i < NOBJ; i++, o++)
    {
        s16 dx = lpx - o->x, dy = lpy - o->y;
        s16 len = (s16)isqrt((u32)(mul16(dx, dx) + mul16(dy, dy)));
        if (len == 0) len = 1;
        /* |dx|,|dy| <= len, so quotients are within [-4,4] */
        o->vx = divs16((s16)(dx * 4), len);
        o->vy = divs16((s16)(dy * 4), len);
        if (o->vx == 0) o->vx = 1;
    }
}

int main(bool hard)
{
    u16 w;

    planeA = VDP_getBGAAddress();
    w = VDP_getPlaneWidth();
    rowShift = 0;
    while ((1 << rowShift) < w) rowShift++;

    init_objs();
    VDP_drawText("SCORE", 1, 0);
    while (TRUE)
    {
        put(px >> 3, py >> 3, ' ');
        move_player();
        update_objs();
        put(px >> 3, py >> 3, '@');
        if (tick % 90 == 45) spawn_wave();
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
```