The stutter comes from `autosave()`. Every 100 frames it computes the CRC one bit at a time: 512 bytes × 8 bits is 4096 shift-and-xor steps. On a 7.67 MHz 68000 that takes about as long as a whole NTSC frame (~128k cycles). Added to the normal frame work, it pushes that loop past VBlank, so a frame is dropped. That fits the "every second or two" pattern: at 60 Hz, 100 frames is about 1.7 s.

Changes:

1. **CRC lookup table.** The bitwise CRC‑16/CCITT is replaced with the standard byte-at-a-time version. It uses a 256-entry table built once at startup, before the main loop. The result is identical, and the per-save cost drops from ~4096 inner steps to 512 table lookups, a small fraction of a frame.
2. **16×16 multiplies in `update_objs()`.** `dx` and `dy` are `s32`, so `dx*dx` called libgcc's software 32×32 multiply 80 times per frame. The values are well within 16 bits, so casting to `s16` lets GCC use the 68000's native `muls.w` instruction. This produces the same 32-bit result.
3. **`d2 / 4096` becomes `d2 >> 12`.** `d2` is a sum of squares, so it is never negative and the result is the same. This just avoids the extra fix-up the compiler adds for signed division.

Everything else is untouched: same update order, same `tick % 100 == 50` save frame, same bytes in `save_buf`, same character drawn at (38,0).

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

/* Build the CRC-16/CCITT (poly 0x1021, MSB-first) table once at startup.
   Byte-wise lookup gives exactly the same result as the bit-wise loop. */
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
        /* s16 * s16 -> s32 compiles to native muls.w instead of a libgcc call */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)(d2 >> 12);   /* d2 >= 0, same as d2 / 4096 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void autosave(void)
{
    u16 i;
    u16 crc = 0xFFFF;
    const u8 *p = save_buf;
    memcpy(save_buf, obj, sizeof(obj));
    memcpy(save_buf + sizeof(obj), &score, 4);
    for (i = 0; i < sizeof(save_buf); i++)
        crc = (crc << 8) ^ crc_table[((crc >> 8) ^ *p++) & 0xFF];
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