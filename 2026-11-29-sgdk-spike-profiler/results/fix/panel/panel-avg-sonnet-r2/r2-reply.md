The spike happens once every 60 frames, in `draw_panel()`. Most of the cost is tilemap writes, not the number formatting.

**Where the time goes:**
- Each `VDP_setTileMapXY` (and each character of `VDP_drawText`) costs about 350 cycles. That is roughly 28.9k cycles spread over 82 calls per loop.
- The panel draws about 260 characters, which adds about 90–100k cycles on that frame. That is what pushes the loop past 128k.

**What I changed:**
1. **Direct VRAM writes.** The code now writes the plane A tilemap through the VDP ports itself. `put()` does one control-port write plus one data write. Each panel row sets the VRAM address once, then streams its characters to the data port, which auto-increments by 2. A character now costs about 10–20 cycles instead of about 350. The tile values are the same ones `VDP_setTileMapXY` and `VDP_drawText` would write: PAL0, priority 0, font tiles. So the screen looks exactly the same.
2. **Faster divide-by-10.** `divmod10` uses a single `divu.w` when the value fits in 16 bits. This covers every coordinate (at most 320×125 = 40000) and small scores. The results are identical.

The game logic, the update timing (the panel still refreshes when `tick % 60 == 0`) and the output are unchanged.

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
static char line[40];

/* tile word for character c is FONT_BASE + c (same as TILE_FONT_INDEX + c - 32) */
#define FONT_BASE ((u16)(TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX) - 32))

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

static inline u32 bga_cmd(u16 x, u16 y)
{
    u32 addr = (u32)VDP_BG_A + ((u32)(x + (y << planeWidthSft)) << 1);
    return GFX_WRITE_VRAM_ADDR(addr);
}

/* same result as VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0,0,0,0,TILE_FONT_INDEX+c-32), x, y)
   but a single control-port write + data-port write */
static inline void put(u16 x, u16 y, char c)
{
    *(vu32 *)GFX_CTRL_PORT = bga_cmd(x, y);
    *(vu16 *)GFX_DATA_PORT = FONT_BASE + (u8)c;
}

/* same result as VDP_drawText(s, x, y) on BG_A with PAL0/priority 0:
   one address setup, then sequential writes (autoinc 2) */
static void draw_row(const char *s, u16 x, u16 y)
{
    vu16 *data = (vu16 *)GFX_DATA_PORT;
    VDP_setAutoInc(2);
    *(vu32 *)GFX_CTRL_PORT = bga_cmd(x, y);
    while (*s) *data = FONT_BASE + (u8)*s++;
}

/* hardware divu.w: low word = quotient, high word = remainder
   (caller guarantees the quotient fits in 16 bits) */
static inline u32 hw_divu(u32 dividend, u16 divisor)
{
    u32 r = dividend;
    __asm__ ("divu.w %1,%0" : "+d"(r) : "d"(divisor) : "cc");
    return r;
}

/* *n /= 10, returns remainder */
static inline u16 divmod10(u32 *n)
{
    u32 v = *n;
    if (v < 0x10000)
    {
        u32 b = hw_divu(v, 10);              /* single divide suffices */
        *n = (u16)b;
        return (u16)(b >> 16);
    }
    else
    {
        u32 a = hw_divu(v >> 16, 10);        /* high half */
        u16 qh = (u16)a;
        u32 b = hw_divu((a & 0xFFFF0000) | (v & 0xFFFF), 10); /* rem:low */
        *n = ((u32)qh << 16) | (u16)b;
        return (u16)(b >> 16);
    }
}

/* right-aligned decimal like printf "%*lu" / "%*ld" */
static char *fmt_num(char *p, u32 v, u16 width, u16 neg)
{
    char tmp[12];
    u16 n = 0;
    do { tmp[n++] = '0' + divmod10(&v); } while (v);
    if (neg) tmp[n++] = '-';
    while (width > n) { *p++ = ' '; width--; }
    while (n) *p++ = tmp[--n];
    return p;
}

static char *fmt_s32(char *p, s32 v, u16 width)
{
    if (v < 0) return fmt_num(p, (u32)(-v), width, 1);
    return fmt_num(p, (u32)v, width, 0);
}

static char *fmt_str(char *p, const char *s)
{
    while (*s) *p++ = *s++;
    return p;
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
        d2 = (s32)dx * dx + (s32)dy * dy;   /* muls.w x2 */
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;             /* d2 >= 0, == d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void draw_panel(void)
{
    u16 i;
    char *p;

    /* "SCORE %8lu HI %8lu" */
    p = fmt_str(line, "SCORE ");
    p = fmt_num(p, score, 8, 0);
    p = fmt_str(p, " HI ");
    p = fmt_num(p, hi, 8, 0);
    *p = 0;
    draw_row(line, 1, 0);

    for (i = 0; i < 12; i++)
    {
        /* "%2u X%5ld Y%5ld" with x*1000/8 == x*125 exactly */
        p = fmt_num(line, i, 2, 0);
        *p++ = ' ';
        *p++ = 'X';
        p = fmt_s32(p, (s32)obj[i].x * (s16)125, 5);
        *p++ = ' ';
        *p++ = 'Y';
        p = fmt_s32(p, (s32)obj[i].y * (s16)125, 5);
        *p = 0;
        draw_row(line, 22, 2 + i);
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
        if (tick % 60 == 0) draw_panel();
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
```