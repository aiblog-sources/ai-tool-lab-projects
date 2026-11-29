The spike is the autosave on ticks where `tick % 100 == 50`. That one loop runs a 512-byte CRC (about 72k cycles) on top of a normal ~74.5k-cycle loop, so it overruns the 128k budget.

I didn't spread the CRC over several frames, because that would make the checksum digit appear later. Instead, this version makes that loop cheaper so the digit still updates on the same frame:

1. **Skip the zero tail of `save_buf`.** Only the first 404 bytes are ever written (the 400-byte object array plus the 4-byte score). The other 108 bytes are always zero. Running a CRC over a fixed run of zero bytes is a linear function of the CRC state. So two 256-entry tables, built at startup from 16 basis values, replace those 108 byte steps with two lookups.
2. **Process two bytes per CRC step.** The CRC table is linear, so two byte steps combine into `crc = U[(crc>>8)^b0] ^ T[(crc&0xFF)^b1]`. That halves the loop overhead for the 404 real bytes. The result is bit-identical to the byte-by-byte loop.
3. **Use the hardware 16×16 multiply for the distance check.** `dx` and `dy` always fit in `s16`. Casting them to `s16` lets GCC emit `muls.w` instead of calling `__mulsi3` 80 times. The 32-bit result is exactly the same. This saves about 20k cycles on every loop, which adds headroom everywhere.

Rough estimate for the autosave loop: about 148k becomes roughly 90–95k, well under 128k. Normal loops drop to about 55k. Game logic, the checksum value and the screen output are unchanged.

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

/* Bytes of save_buf actually written by autosave; the rest stay zero forever. */
#define SAVE_DATA_LEN (sizeof(obj) + 4)
#define SAVE_ZERO_LEN (sizeof(save_buf) - SAVE_DATA_LEN)

static u16 crc_tab[256];   /* one-byte step table (CRC-16/CCITT, poly 0x1021) */
static u16 crc_tab2[256];  /* combined two-byte step helper */
static u16 zero_hi[256];   /* effect of SAVE_ZERO_LEN zero bytes on crc high byte */
static u16 zero_lo[256];   /* effect of SAVE_ZERO_LEN zero bytes on crc low byte */

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

static void put(u16 x, u16 y, char c)
{
    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + c - 32), x, y);
}

/* Precompute CRC-16/CCITT (poly 0x1021, MSB-first) tables: same math as the bitwise loop. */
static void init_crc_tab(void)
{
    u16 i, b, n;
    u16 basis[16];

    for (i = 0; i < 256; i++)
    {
        u16 c = i << 8;
        for (b = 0; b < 8; b++)
            c = (c & 0x8000) ? (u16)((c << 1) ^ 0x1021) : (u16)(c << 1);
        crc_tab[i] = c;
    }

    /* Two byte steps at once (table is linear over XOR):
       crc2 = crc_tab2[(crc >> 8) ^ b0] ^ crc_tab[(crc & 0xFF) ^ b1] */
    for (i = 0; i < 256; i++)
    {
        u16 t = crc_tab[i];
        crc_tab2[i] = (u16)(t << 8) ^ crc_tab[t >> 8];
    }

    /* Running zero bytes through the CRC is linear in the crc state:
       compute the image of each of the 16 state bits, then build byte tables. */
    for (b = 0; b < 16; b++)
    {
        u16 c = (u16)(1u << b);
        for (n = 0; n < SAVE_ZERO_LEN; n++)
            c = (u16)(c << 8) ^ crc_tab[c >> 8];
        basis[b] = c;
    }
    for (i = 0; i < 256; i++)
    {
        u16 h = 0, l = 0;
        for (b = 0; b < 8; b++)
        {
            if (i & (1 << b))
            {
                l ^= basis[b];
                h ^= basis[b + 8];
            }
        }
        zero_hi[i] = h;
        zero_lo[i] = l;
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
        /* 16x16->32 hardware multiply (muls.w); exact same result as s32 math */
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += d2 / 4096;
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void autosave(void)
{
    u16 crc = 0xFFFF;
    const u8 *p = save_buf;
    const u8 *end;
    memcpy(save_buf, obj, sizeof(obj));
    memcpy(save_buf + sizeof(obj), &score, 4);

    /* Real data: two bytes per step. */
    end = save_buf + (SAVE_DATA_LEN & ~1u);
    while (p < end)
    {
        u16 h = (crc >> 8) ^ p[0];
        u16 l = (crc & 0xFF) ^ p[1];
        crc = crc_tab2[h] ^ crc_tab[l];
        p += 2;
    }
    if (SAVE_DATA_LEN & 1)
        crc = (u16)(crc << 8) ^ crc_tab[((crc >> 8) ^ *p) & 0xFF];

    /* Remaining always-zero tail of save_buf, folded into two lookups. */
    crc = zero_hi[crc >> 8] ^ zero_lo[crc & 0xFF];

    put(38, 0, "0123456789ABCDEF"[crc & 15]);
}

int main(bool hard)
{
    init_crc_tab();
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