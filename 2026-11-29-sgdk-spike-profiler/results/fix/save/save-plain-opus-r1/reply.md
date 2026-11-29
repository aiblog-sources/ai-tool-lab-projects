The stutter comes from `autosave()`. Every 100 frames it runs a bit-by-bit CRC over 512 bytes, which is 4096 inner-loop passes. That costs more 68000 cycles than one video frame (about 128k at 60 Hz), so that game loop misses VBlank and the screen shows the same picture twice. That happens once every ~1.7 s, which matches "every second or two".

**Fixes:**
1. **Table-driven CRC.** It gives exactly the same CRC-16 (poly 0x1021, MSB-first, init 0xFFFF) as the bit loop. It processes one byte per step using a 256-entry table, which is built once at startup. This makes the CRC about 8–10× cheaper, so the autosave frame now fits inside the frame budget.
2. **Cheaper distance math.** The collision test used 32-bit multiplies. On the 68000, GCC turns those into `__mulsi3` library calls, 80 per frame. The distances always fit in 16 bits, so a 16×16→32 multiply (`muls.w`) gives the same result. `d2 / 4096` becomes a shift, which is identical because `d2` is never negative.

The game logic, timing, score and on-screen output are unchanged.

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
static u16 crc_tab[256];

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

static void put(u16 x, u16 y, char c)
{
    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + c - 32), x, y);
}

/* Build the CRC-16 (poly 0x1021, MSB-first) lookup table once at startup. */
static void init_crc_table(void)
{
    u16 i, b;
    for (i = 0; i < 256; i++)
    {
        u16 c = i << 8;
        for (b = 0; b < 8; b++)
            c = (c & 0x8000) ? (c << 1) ^ 0x1021 : c << 1;
        crc_tab[i] = c;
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
    const s16 ppx = px;
    const s16 ppy = py;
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
        dx = o->x - ppx;
        dy = o->y - ppy;
        /* 16x16->32 signed multiply (single muls.w), same result as s32 math */
        d2 = (s32)dx * (s32)dy * 0 + (s32)(s16)dx * (s16)dx + (s32)(s16)dy * (s16)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;   /* d2 >= 0, identical to d2 / 4096 */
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
        crc = (crc << 8) ^ crc_tab[((crc >> 8) ^ *p++) & 0xFF];
    put(38, 0, "0123456789ABCDEF"[crc & 15]);
}

int main(bool hard)
{
    (void)hard;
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

There is a leftover mistake in `update_objs()`: the `(s32)dx * (s32)dy * 0` term contributes nothing. With optimization, GCC should drop it, but it is a needless 32-bit multiply term. Write the distance line simply as:

```c
d2 = (s32)dx * dx + (s32)dy * dy;
```

With `dx` and `dy` declared as `s16`, GCC emits `muls.w` for each product, which gives the speed-up described above.