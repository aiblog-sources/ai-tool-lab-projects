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

static u16 bgaBase;
static u16 planeSft;

#define VDP_DATA16  (*((vu16*) VDP_DATA_PORT))
#define VDP_CTRL32  (*((vu32*) VDP_CTRL_PORT))

#define CHAR_TILE(c) (TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + (c) - 32))

static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

static inline void setAddr(u16 x, u16 y)
{
    u16 addr = bgaBase + (((y << planeSft) + x) << 1);
    VDP_CTRL32 = VDP_WRITE_VRAM_ADDR((u32) addr);
}

static inline void put(u16 x, u16 y, char c)
{
    setAddr(x, y);
    VDP_DATA16 = CHAR_TILE(c);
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
        d2 = (s32) dx * dx + (s32) dy * dy;   /* 16x16 muls, d2 >= 0 */
        if (d2 < 256) { hits++; score += 10; }
        score += (u32) (d2 >> 12);            /* == d2 / 4096 since d2 >= 0 */
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

static void redraw_border(u16 phase)
{
    u16 x, y;
    const u16 tHash = CHAR_TILE('#');
    const u16 tPlus = CHAR_TILE('+');
    const u16 tDot  = CHAR_TILE('.');

    /* top row (y = 1) and bottom row (y = H - 1): stream full rows */
    setAddr(0, 1);
    for (x = 0; x < W; x++)
        VDP_DATA16 = ((x + 1 + phase) & 1) ? tHash : tPlus;

    setAddr(0, H - 1);
    for (x = 0; x < W; x++)
        VDP_DATA16 = ((x + (H - 1) + phase) & 1) ? tHash : tPlus;

    /* inner rows: side columns plus dots where ((x + y) & 7) == 0 */
    for (y = 2; y < H - 1; y++)
    {
        setAddr(0, y);
        VDP_DATA16 = ((y + phase) & 1) ? tHash : tPlus;

        x = (8 - (y & 7)) & 7;
        if (x == 0) x = 8;
        for (; x < W - 1; x += 8)
        {
            setAddr(x, y);
            VDP_DATA16 = tDot;
        }

        setAddr(W - 1, y);
        VDP_DATA16 = ((W - 1 + y + phase) & 1) ? tHash : tPlus;
    }
}

int main(bool hard)
{
    u16 pw;

    bgaBase = VDP_getBGAAddress();
    pw = VDP_getPlaneWidth();
    planeSft = 0;
    while ((1 << planeSft) < pw) planeSft++;

    init_objs();
    VDP_drawText("SCORE", 1, 0);
    while (TRUE)
    {
        put(px >> 3, py >> 3, ' ');
        move_player();
        update_objs();
        put(px >> 3, py >> 3, '@');
        if (tick % 120 == 20) redraw_border(tick >> 7);
        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
