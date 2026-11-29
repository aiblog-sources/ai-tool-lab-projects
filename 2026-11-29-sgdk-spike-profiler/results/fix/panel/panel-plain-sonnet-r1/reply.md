The stutter comes from `draw_panel()`, which runs once every 60 frames.

- **What makes it slow:** it calls `sprintf` 13 times, which formats 26 32-bit numbers. The 68000 has no 32-bit divide instruction, so `%lu`/`%ld` turn each digit into a slow software division (`__udivsi3`). `(s32)x * 1000L / 8` also goes through a software 32-bit multiply. On that one frame, the loop runs longer than a video frame.
- **Main fix:** I replaced `sprintf` in the panel with a small formatter. It gets each digit by subtracting powers of ten, so it never divides. It writes exactly the same text with the same widths and padding. `x * 1000 / 8` is always a whole number equal to `x * 125`, so I use that directly.
- **Small extra fix:** the collision test squared `dx` and `dy` as 32-bit values, which also used the slow software multiply. Both values always fit in 16 bits, so I now use the 68000's native 16×16 multiply (`muls`). The result is identical, and every frame gets a bit cheaper, which leaves more room before the frame limit.

What the game does and how it looks are unchanged. The panel still updates on the same frames with the same text. I haven't run this on hardware or an emulator.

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

static const u32 pow10tab[10] =
{
    1000000000UL, 100000000UL, 10000000UL, 1000000UL, 100000UL,
    10000UL, 1000UL, 100UL, 10UL, 1UL
};

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

static void put(u16 x, u16 y, char c)
{
    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + c - 32), x, y);
}

/* Unsigned 32-bit to decimal without any division (subtraction only).
   Writes digits to buf, returns number of digits. */
static u16 u32_digits(char *buf, u32 v)
{
    u16 k, n = 0;
    bool started = FALSE;
    for (k = 0; k < 10; k++)
    {
        const u32 p = pow10tab[k];
        char d = '0';
        while (v >= p) { v -= p; d++; }
        if (started || d != '0' || k == 9)
        {
            buf[n++] = d;
            started = TRUE;
        }
    }
    return n;
}

/* Append a signed value right-aligned in a field of 'width' (like %*ld). */
static char *put_num(char *p, s32 v, u16 width)
{
    char tmp[12];
    u16 n = 0, len;
    u32 u;
    if (v < 0) { tmp[n++] = '-'; u = (u32)(-v); }
    else u = (u32)v;
    n += u32_digits(tmp + n, u);
    for (len = n; len < width; len++) *p++ = ' ';
    for (len = 0; len < n; len++) *p++ = tmp[len];
    return p;
}

/* Append an unsigned value right-aligned in a field of 'width' (like %*lu). */
static char *put_unum(char *p, u32 v, u16 width)
{
    char tmp[12];
    u16 n, len;
    n = u32_digits(tmp, v);
    for (len = n; len < width; len++) *p++ = ' ';
    for (len = 0; len < n; len++) *p++ = tmp[len];
    return p;
}

static char *put_str(char *p, const char *s)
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
        /* 16x16->32 hardware multiply (muls) instead of 32-bit software multiply */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += d2 / 4096;   /* d2 >= 0: compiles to a shift */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void draw_panel(void)
{
    u16 i;
    char *p;

    /* "SCORE %8lu HI %8lu" */
    p = line;
    p = put_str(p, "SCORE ");
    p = put_unum(p, score, 8);
    p = put_str(p, " HI ");
    p = put_unum(p, hi, 8);
    *p = 0;
    VDP_drawText(line, 1, 0);

    for (i = 0; i < 12; i++)
    {
        /* "%2u X%5ld Y%5ld" with x*1000/8 == x*125 (exact) */
        p = line;
        p = put_unum(p, i, 2);
        *p++ = ' ';
        *p++ = 'X';
        p = put_num(p, (s32)obj[i].x * 125, 5);
        *p++ = ' ';
        *p++ = 'Y';
        p = put_num(p, (s32)obj[i].y * 125, 5);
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