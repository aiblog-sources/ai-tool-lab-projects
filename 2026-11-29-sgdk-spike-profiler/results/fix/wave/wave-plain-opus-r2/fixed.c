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

/* Range in which the fast 16-bit hardware paths are exact:
   |a| <= 16383  ->  a*a + b*b < 2^29, sqrt < 23171 (fits s16 divisor). */
#define FAST_MIN (-16384)
#define FAST_MAX 16383

/* 16x16 -> 32 signed multiply using the native MULS.W instruction. */
static inline s32 sq16(s16 a)
{
    s32 r = a;
    __asm__ ("muls.w %0,%0" : "+d" (r) : : "cc");
    return r;
}

/* 32/16 signed divide using the native DIVS.W instruction.
   Caller guarantees the quotient fits in s16 (no overflow). */
static inline s16 divs16(s32 n, s16 d)
{
    __asm__ ("divs.w %1,%0" : "+d" (n) : "dm" (d) : "cc");
    return (s16) n;
}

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
    const s16 lpx = px, lpy = py;
    Obj *o = obj;

    for (i = 0; i < NOBJ; i++, o++)
    {
        s32 dx, dy, d2;
        put(o->x >> 3, o->y >> 3, ' ');
        o->x += o->vx;
        o->y += o->vy;
        if (o->x < 8 || o->x > W * 8 - 16) o->vx = -o->vx;
        if (o->y < 16 || o->y > H * 8 - 16) o->vy = -o->vy;
        dx = (s32) o->x - lpx;
        dy = (s32) o->y - lpy;
        if (dx >= FAST_MIN && dx <= FAST_MAX && dy >= FAST_MIN && dy <= FAST_MAX)
            d2 = sq16((s16) dx) + sq16((s16) dy);
        else
            d2 = dx * dx + dy * dy;
        if (d2 < 256) { hits++; score += 10; }
        score += d2 / 4096;
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static u16 isqrt(u32 v)
{
    u32 r = 0, bit = 1UL << 30;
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
        s32 dx = (s32) lpx - o->x, dy = (s32) lpy - o->y;

        if (dx >= FAST_MIN && dx <= FAST_MAX && dy >= FAST_MIN && dy <= FAST_MAX)
        {
            /* d2 < 2^29, so len < 23171: fits a signed 16-bit divisor.
               |dx|,|dy| <= len, so |dx*4/len| <= 4: DIVS.W cannot overflow.
               DIVS.W truncates toward zero, exactly like C division. */
            u32 d2 = (u32)(sq16((s16) dx) + sq16((s16) dy));
            s16 len = (s16) isqrt(d2);
            if (len == 0) len = 1;
            o->vx = divs16(dx * 4, len);
            o->vy = divs16(dy * 4, len);
        }
        else
        {
            s32 len = isqrt(dx * dx + dy * dy);
            if (len == 0) len = 1;
            o->vx = (s16)((dx * 4) / len);
            o->vy = (s16)((dy * 4) / len);
        }
        if (o->vx == 0) o->vx = 1;
    }
}

int main(bool hard)
{
    (void) hard;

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
