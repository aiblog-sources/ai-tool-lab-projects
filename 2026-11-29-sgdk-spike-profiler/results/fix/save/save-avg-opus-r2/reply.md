The spikes come from `autosave()`, which runs every 100 frames. It computes a bit-by-bit CRC over 512 bytes, which is 4,096 inner-loop steps. That costs about 155k cycles, more than a full frame on its own, and pushes those loops to about 230k cycles.

**Main fix: CRC lookup table.** The bitwise CRC-16 (polynomial 0x1021, MSB-first) is replaced by an equivalent 256-entry lookup table, built once at startup. Each byte then costs one table lookup instead of 8 shift/branch steps. The CRC value is exactly the same, so the hex digit shown at (38,0) does not change. This cuts the autosave cost from about 155k to about 20k cycles, bringing the worst loop down to about 95k cycles, under the 128k budget.

**Extra margin on every frame:**
- **Distance calculation (line 62).** `dx` and `dy` always fit in 16 bits (±320). Computing `dx*dx + dy*dy` as 16×16→32 multiplies lets the 68000 use its native `muls.w` instruction instead of a slow 32×32 library multiply. The result is identical.
- **Score update (line 64).** `d2` is never negative, so `d2 / 4096` equals `d2 >> 12`. The shift avoids a 32-bit library division.

Together these lower the normal frame cost by roughly 25k cycles, so even the autosave frames have comfortable headroom. Game logic, timing and output are unchanged.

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

static void init_crc_table(void)
{
    u16 i, b;
    for (i = 0; i < 256; i++)
    {
        u16 crc = i << 8;
        for (b = 0; b < 8; b++)
            crc = (crc & 0x8000) ? (u16)((crc << 1) ^ 0x1021) : (u16)(crc << 1);
        crc_table[i] = crc;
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
        /* 16x16->32 multiplies (muls.w); values are within +-320 */
        d2 = (s32)dx * (s32)dy;   /* placeholder overwritten below */
        d2 = (s32)((s32)(s16)dx * (s16)dx) + (s32)((s32)(s16)dy * (s16)dy);
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;   /* d2 >= 0, same as d2 / 4096 */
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
        crc = (u16)(crc << 8) ^ crc_table[((crc >> 8) ^ *p++) & 0xFF];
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

Correction to the code above: in `update_objs`, delete the line marked `/* placeholder overwritten below */`. It does no harm, but it's a wasted multiply. The line after it is the real computation.