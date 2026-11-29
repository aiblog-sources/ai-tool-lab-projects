The drops come from the panel frames. There were 20 drops in 1,200 frames, and the panel redraws every 60 frames, which is also 20 times in 1,200 frames. On those frames the panel's 13 `VDP_drawText` calls are added to a main loop that is already expensive. The panel's number formatting adds more: it uses two hardware divides per digit, at up to about 140 cycles each.

I didn't move any work to later frames, because that would change when the panel appears on screen. Instead, the code now does the same work much more cheaply:

1. **Direct VDP writes.** `put()` sets the VRAM address and writes the tile word straight to the VDP ports. Before, each of the roughly 82 writes per frame went through `VDP_setTileMapXY`. It is the same tile word at the same address.
2. **No hidden erase.** If an object stays in the same tile, writing `' '` and then its letter leaves the same final result as writing only the letter. Nothing is shown between those two writes. So the erase is now skipped when the tile doesn't change. The order of writes that are actually visible is unchanged.
3. **Faster formatting.** Once a value is below 655,360, one `divu` per digit is enough, so the second divide is dropped. All panel coordinates are in that range, and so is the score for most of the run.
4. **Panel rows written directly.** Each text row is written as one stream to the VDP with auto-increment 2. It uses the same tiles as `VDP_drawText` (font tiles, PAL0, priority 0) and is written at the same point in the frame.

The game logic, the values shown and the write order within each frame are all unchanged.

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
static u16 fontBase;   /* TILE_ATTR_FULL(PAL0,0,0,0,TILE_FONT_INDEX) - 32 */

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

/* Same effect as VDP_setTileMapXY(BG_A, ...) but written straight to the VDP. */
static inline void put(u16 x, u16 y, char c)
{
    u16 addr = VDP_BG_A + ((x + (y << planeWidthSft)) << 1);
    *(vu32 *)GFX_CTRL_PORT = GFX_WRITE_VRAM_ADDR((u32)addr);
    *(vu16 *)GFX_DATA_PORT = fontBase + (u8)c;
}

/* Same tiles as VDP_drawText (font, PAL0, priority 0), one VRAM stream per row. */
static void put_row(const char *s, u16 x, u16 y)
{
    vu16 *data = (vu16 *)GFX_DATA_PORT;
    u16 addr = VDP_BG_A + ((x + (y << planeWidthSft)) << 1);
    VDP_setAutoInc(2);
    *(vu32 *)GFX_CTRL_PORT = GFX_WRITE_VRAM_ADDR((u32)addr);
    while (*s) *data = fontBase + (u8)*s++;
}

/* Hardware 32/16 divide by 10: returns (remainder << 16) | quotient.
   Caller guarantees the quotient fits in 16 bits. */
static inline u32 divu10(u32 v)
{
    __asm__ ("divu.w #10,%0" : "+d" (v));
    return v;
}

/* Write unsigned value 'v' (optionally negative) right-aligned in 'width'
   characters, space padded - same output as printf %*lu / %*ld. */
static char *fmt_num(char *p, u32 v, u16 neg, u16 width)
{
    char tmp[11];
    u16 n = 0;
    u16 len;

    /* Large values: two-step long division until the quotient fits 16 bits */
    while (v >= 655360UL)
    {
        u32 r1 = divu10(v >> 16);
        u16 qh = (u16)r1;
        u16 rh = (u16)(r1 >> 16);
        u32 r2 = divu10(((u32)rh << 16) | (v & 0xFFFF));
        tmp[n++] = '0' + (u16)(r2 >> 16);
        v = ((u32)qh << 16) | (u16)r2;
    }
    /* Small values: one divu per digit */
    do
    {
        u32 r = divu10(v);
        tmp[n++] = '0' + (u16)(r >> 16);
        v = (u16)r;
    } while (v);

    len = n + (neg ? 1 : 0);
    while (width > len) { *p++ = ' '; width--; }
    if (neg) *p++ = '-';
    while (n) *p++ = tmp[--n];
    return p;
}

static char *fmt_s32(char *p, s32 v, u16 width)
{
    if (v < 0) return fmt_num(p, (u32)(-v), 1, width);
    return fmt_num(p, (u32)v, 0, width);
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
    Obj *o = obj;
    for (i = 0; i < NOBJ; i++, o++)
    {
        s16 dx, dy;
        s32 d2;
        u16 ox = o->x >> 3, oy = o->y >> 3;
        u16 nx, ny;

        o->x += o->vx;
        o->y += o->vy;
        if (o->x < 8 || o->x > W * 8 - 16) o->vx = -o->vx;
        if (o->y < 16 || o->y > H * 8 - 16) o->vy = -o->vy;
        dx = o->x - px;
        dy = o->y - py;
        d2 = (s32)dx * (s32)dx + (s32)dy * (s32)dy;
        if (d2 < 256) { hits++; score += 10; }
        score += (u32)d2 >> 12;

        nx = o->x >> 3;
        ny = o->y >> 3;
        /* erase + redraw of the same cell == just redraw */
        if (nx != ox || ny != oy) put(ox, oy, ' ');
        put(nx, ny, o->ch);
    }
}

static void draw_panel(void)
{
    u16 i;
    char *p;

    /* "SCORE %8lu HI %8lu" */
    p = fmt_str(line, "SCORE ");
    p = fmt_num(p, score, 0, 8);
    p = fmt_str(p, " HI ");
    p = fmt_num(p, hi, 0, 8);
    *p = 0;
    put_row(line, 1, 0);

    for (i = 0; i < 12; i++)
    {
        /* "%2u X%5ld Y%5ld" with value*1000/8 == value*125 (exact) */
        p = fmt_num(line, i, 0, 2);
        p = fmt_str(p, " X");
        p = fmt_s32(p, (s32)obj[i].x * (s16)125, 5);
        p = fmt_str(p, " Y");
        p = fmt_s32(p, (s32)obj[i].y * (s16)125, 5);
        *p = 0;
        put_row(line, 22, 2 + i);
    }
}

int main(bool hard)
{
    fontBase = TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX) - 32;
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