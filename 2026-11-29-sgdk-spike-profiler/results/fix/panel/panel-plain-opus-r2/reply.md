The stutter comes from `draw_panel()`, which runs once every 60 frames. That frame does a lot more work than the others:

- **13 `sprintf` calls.** Each formats 32‑bit values with `%lu` / `%ld`. The 68000 has no 32/32 divide instruction, so every digit calls libgcc's software `__udivsi3`.
- **Two 32×32 multiply/divide pairs per line** (`* 1000L / 8`), also done in software.

All of that lands in a single frame and pushes it past the vblank deadline. Every frame also pays for 40 `s32 × s32` multiplies (`__mulsi3`) in `update_objs()`.

The changes below keep the output identical and the timing the same, and make that frame cheap:

1. **Custom number formatter.** It replaces `sprintf` and builds the exact same strings: same widths, space padding, sign and position. To divide a `u32` by 10 it uses the hardware `divu.w` instruction twice (high word, then low word), about 300 cycles per digit instead of a software division.
2. **`x * 1000 / 8` becomes `x * 125`.** These are exactly equal, because 1000 = 8 × 125 and the result is always a whole number, even for negative values. It is computed as a single 16×16→32 `muls.w` instruction.
3. **Distance check.**
   - `dx` and `dy` are kept as `s16`, so `dx*dx + dy*dy` uses `muls.w` instead of `__mulsi3`.
   - Since `d2 >= 0`, `d2 / 4096` is replaced with `d2 >> 12`, which gives the same value.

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

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

static void put(u16 x, u16 y, char c)
{
    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + c - 32), x, y);
}

/* ---------- fast number formatting (no libgcc 32-bit division) ---------- */

/* divu.w: 32/16 -> low word = quotient, high word = remainder.
   Caller guarantees the quotient fits in 16 bits. */
static inline u32 hw_divu(u32 n, u16 d)
{
    __asm__ ("divu.w %1,%0" : "+d" (n) : "d" (d) : "cc");
    return n;
}

/* *v /= 10, returns remainder. Two hardware divides, exact for any u32. */
static inline u16 div10(u32 *v)
{
    u32 a = hw_divu((u16)(*v >> 16), 10);          /* high word / 10 */
    u16 qh = (u16)a;
    u16 r  = (u16)(a >> 16);
    u32 b = hw_divu(((u32)r << 16) | (u16)*v, 10); /* (r:low) / 10, fits 16 bits */
    *v = ((u32)qh << 16) | (u16)b;
    return (u16)(b >> 16);
}

/* Right-aligned, space padded to 'width', like printf "%*lu" / "%*ld". */
static char *put_num(char *p, s32 val, u16 width, u16 is_signed)
{
    char tmp[12];
    u16 n = 0;
    u16 neg = is_signed && (val < 0);
    u32 v = neg ? (u32)(-val) : (u32)val;

    do { tmp[n++] = '0' + div10(&v); } while (v);
    if (neg) tmp[n++] = '-';
    while (width > n) { *p++ = ' '; width--; }
    while (n) *p++ = tmp[--n];
    return p;
}

static char *put_str(char *p, const char *s)
{
    while (*s) *p++ = *s++;
    return p;
}

/* ----------------------------------------------------------------------- */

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
        /* 16x16 -> 32 muls.w instead of software 32x32 multiply */
        d2 = (s32)dx * dx + (s32)dy * dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;     /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void draw_panel(void)
{
    u16 i;
    char *p;

    /* "SCORE %8lu HI %8lu" */
    p = put_str(line, "SCORE ");
    p = put_num(p, (s32)score, 8, FALSE);
    p = put_str(p, " HI ");
    p = put_num(p, (s32)hi, 8, FALSE);
    *p = 0;
    VDP_drawText(line, 1, 0);

    for (i = 0; i < 12; i++)
    {
        /* "%2u X%5ld Y%5ld" with x*1000/8 == x*125 (exact) */
        s32 xv = (s32)obj[i].x * (s16)125;
        s32 yv = (s32)obj[i].y * (s16)125;
        p = put_num(line, i, 2, FALSE);
        p = put_str(p, " X");
        p = put_num(p, xv, 5, TRUE);
        p = put_str(p, " Y");
        p = put_num(p, yv, 5, TRUE);
        *p = 0;
        VDP_drawText(line, 22, 2 + i);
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

I haven't built this or run it on hardware or an emulator, so the frame timing still needs checking.

If it still drops a frame, the other option is to draw one panel line per frame from a snapshot. That would change when the panel lines update by a few frames, so I left it out.