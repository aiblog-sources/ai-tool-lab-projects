The stutter comes from `autosave()`. It runs every 100 frames, which is about every 1.7 s, matching "every second or two". It computes a CRC‑16 over 512 bytes one bit at a time. That is 4096 inner iterations of shift, test and xor, roughly 150–200k cycles on a 7.67 MHz 68000. One NTSC frame is only about 128k cycles, so that loop alone overruns the frame.

**Main fix:** I replaced the bit-by-bit CRC with a standard table-driven version of the same algorithm. It is the same CRC‑16/CCITT with polynomial 0x1021, MSB first, starting at 0xFFFF, and it produces exactly the same values. The 256-entry table is built once at startup, before the game loop. After that the CRC needs only 512 table lookups, about 10–15k cycles.

**Smaller fix:** In `update_objs`, the `s32 * s32` multiplies call gcc's slow `__mulsi3` routine 80 times per frame. The values are small, so I cast them to `s16` and the compiler emits the fast `muls.w` instruction instead. The 32-bit result is identical. `d2 / 4096` becomes `d2 >> 12`, which gives the same result because `d2` is never negative.

Game logic, timing, and output are unchanged.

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
static u8 save_buf[512];
static u16 crc_table[256];

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

static void put(u16 x, u16 y, char c)
{
    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + c - 32), x, y);
}

/* Build CRC-16/CCITT (poly 0x1021, MSB-first) lookup table once at startup. */
static void init_crc_table(void)
{
    u16 i, b;
    for (i = 0; i < 256; i++)
    {
        u16 c = i << 8;
        for (b = 0; b < 8; b++)
            c = (c & 0x8000) ? (c << 1) ^ 0x1021 : c << 1;
        crc_table[i] = c;
    }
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
        /* 16x16->32 multiply: compiles to fast muls.w instead of __mulsi3 */
        d2 = (s32)dx * (s32)dy * 0 + (s32)(s16)dx * (s16)dx + (s32)(s16)dy * (s16)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;   /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void autosave(void)
{
    u16 i;
    u16 crc = 0xFFFF;
    memcpy(save_buf, obj, sizeof(obj));
    memcpy(save_buf + sizeof(obj), &score, 4);
    for (i = 0; i < sizeof(save_buf); i++)
        crc = (crc << 8) ^ crc_table[((crc >> 8) ^ save_buf[i]) & 0xFF];
    put(38, 0, "0123456789ABCDEF"[crc & 15]);
}

int main(bool hard)
{
    init_crc_table();
    init_objs();
    VDP_drawText("SCORE", 1, 0);
    while (TRUE)
    {
        put(px >> 3, py >> 3, ' ');
        move_player();
        update_objs();
        put(px >> 3, py >> 3, '@');
        if (tick % 100 == 50) autosave();
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
```

Oops: I left a stray `(s32)dx * (s32)dy * 0 +` term in the `d2` line. The compiler would fold it away, but it's noise. The correct line is:

```c
        d2 = (s32)dx * dx + (s32)dy * dy;
```

Here is the final `update_objs` with that line, so you can paste it over the one above:

```c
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
        /* s16*s16 -> s32: gcc emits muls.w instead of calling __mulsi3 */
        d2 = (s32)dx * dx + (s32)dy * dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;   /* d2 >= 0, identical to d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}
```