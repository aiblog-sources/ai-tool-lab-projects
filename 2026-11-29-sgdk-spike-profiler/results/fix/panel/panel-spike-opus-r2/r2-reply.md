The spike happens on every 60th frame, when `draw_panel()` runs. That pass costs about 120k cycles on top of the normal 51.6k frame, which pushes it past the 128k budget.

About half of that panel cost (≈59k) is `fmt_num`, which builds each digit by repeated subtraction across 10 powers of ten. The fix replaces it with conversion by repeated division by 10, using the 68000's `divu.w` instruction:

- **Coordinates (≤ 40,000) and the line index** fit in 16 bits, so each digit costs one `divu.w`.
- **`score` and `hi`** use a 32÷16 split of two `divu.w` per digit, only while the value is above 65,535.

This should cut formatting to roughly 5k cycles per panel, so a panel frame lands around 51.6k + 41k (`VDP_drawText`) + 5k ≈ 98k. That is about 75% of a frame, under budget with margin. I estimated this and have not measured it in the emulator; your profiler will confirm it. The strings are byte-for-byte identical: same right-justification, padding, and `-` placement. Drawing, timing and game logic are unchanged.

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

/* 68000 divu.w: 32-bit dividend / 16-bit divisor.
   Result: low word = quotient, high word = remainder.
   Caller guarantees the quotient fits in 16 bits. */
static inline u32 divu16(u32 n, u16 d)
{
    __asm__ ("divu.w %1,%0" : "+d" (n) : "d" (d) : "cc");
    return n;
}

/* Writes v (with optional leading '-') right-justified in 'width' chars,
   space padded, like printf "%*lu" / "%*ld". Returns chars written. */
static u16 fmt_num(char *dst, u32 v, u16 width, u16 neg)
{
    char tmp[10];
    u16 n = 0, k, total, len = 0;
    u16 w;

    /* 32-bit part: two divu.w per digit while v doesn't fit in 16 bits */
    while (v > 0xFFFF)
    {
        const u32 a = divu16((u32)(u16)(v >> 16), 10);   /* high word / 10 */
        const u16 qh = (u16)a;
        const u16 rh = (u16)(a >> 16);
        const u32 b = divu16(((u32)rh << 16) | (u16)v, 10); /* < 10*65536, fits */
        tmp[n++] = '0' + (char)(b >> 16);
        v = ((u32)qh << 16) | (u16)b;
    }

    /* 16-bit part: one divu.w per digit */
    w = (u16)v;
    do
    {
        const u32 a = divu16(w, 10);
        tmp[n++] = '0' + (char)(a >> 16);
        w = (u16)a;
    } while (w);

    total = n + (neg ? 1 : 0);
    while (total < width) { dst[len++] = ' '; width--; }
    if (neg) dst[len++] = '-';
    for (k = n; k > 0; k--) dst[len++] = tmp[k - 1];
    return len;
}

static u16 fmt_s32(char *dst, s32 v, u16 width)
{
    if (v < 0) return fmt_num(dst, (u32)(-v), width, 1);
    return fmt_num(dst, (u32)v, width, 0);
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
        dx = o->x - lpx;
        dy = o->y - lpy;
        /* 16x16 -> 32 signed multiplies (muls.w), no __mulsi3 */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;   /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void draw_panel(void)
{
    u16 i, n;

    /* "SCORE %8lu HI %8lu" */
    line[0] = 'S'; line[1] = 'C'; line[2] = 'O'; line[3] = 'R'; line[4] = 'E'; line[5] = ' ';
    n = 6;
    n += fmt_num(line + n, score, 8, 0);
    line[n++] = ' '; line[n++] = 'H'; line[n++] = 'I'; line[n++] = ' ';
    n += fmt_num(line + n, hi, 8, 0);
    line[n] = 0;
    VDP_drawText(line, 1, 0);

    for (i = 0; i < 12; i++)
    {
        /* "%2u X%5ld Y%5ld" with x*1000/8 == x*125 exactly */
        n = fmt_num(line, i, 2, 0);
        line[n++] = ' ';
        line[n++] = 'X';
        n += fmt_s32(line + n, (s32)obj[i].x * (s32)(s16)125, 5);
        line[n++] = ' ';
        line[n++] = 'Y';
        n += fmt_s32(line + n, (s32)obj[i].y * (s32)(s16)125, 5);
        line[n] = 0;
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

If any loop is still late, the next step is to cut the 80 `VDP_setTileMapXY` calls per frame in `update_objs()`. That line is the top cost in every frame (≈29k), so trimming it lowers the baseline for all loops.