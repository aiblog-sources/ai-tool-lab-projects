#define PRELOAD 0
#define VERIFY 0
#include <genesis.h>
#include "sprites.h"

#define NSPR 24
#define PHASE_LEN 240
#define NPHASE 9
static const u16 phase_n[NPHASE] = { 1, 2, 4, 8, 12, 16, 20, 24, 24 };   /* last phase: staggered */

volatile u16 tick;      /* game loops so far (read by the profiler) */
volatile u16 phase;
volatile u16 changed;   /* frame changes requested in this loop */
volatile u16 vtick;     /* VERIFY: tick the checksum belongs to */
volatile u16 vsum;      /* VERIFY: checksum of the tiles every beetle shows */

static Sprite* spr[NSPR];
static u16 frm[NSPR];
#if PRELOAD
static u16** frameIdx;

static void onFrame(Sprite* s)
{
    SPR_setVRAMTileIndex(s, frameIdx[s->animInd][s->frameInd]);
}
#endif

#if VERIFY
static u16 checksum(void)
{
    vu32* ctrl = (vu32*) VDP_CTRL_PORT;
    vu16* data = (vu16*) VDP_DATA_PORT;
    u16 sum = 0;
    for (u16 i = 0; i < NSPR; i++)
    {
        const u16 tile = spr[i]->attribut & TILE_INDEX_MASK;
        const u16 words = spr[i]->frame->tileset->numTile * 16;
        const u32 addr = (u32) tile * 32;
        *ctrl = ((addr & 0x3FFF) << 16) | (addr >> 14);   /* VRAM read */
        for (u16 w = 0; w < words; w++) sum = (u16) (sum * 31 + *data);
        sum = (u16) (sum * 31 + spr[i]->frameInd);
    }
    return sum;
}
#endif

int main(bool hard)
{
    (void) hard;
    SPR_init();
    PAL_setPalette(PAL1, spr_beetle.palette->data, DMA);
#if PRELOAD
    u16 numTile;
    frameIdx = SPR_loadAllFrames(&spr_beetle, TILE_USER_INDEX, &numTile);
#endif
    for (u16 i = 0; i < NSPR; i++)
    {
        const s16 x = 40 + (i % 6) * 40;
        const s16 y = 24 + (i / 6) * 44;
#if PRELOAD
        spr[i] = SPR_addSpriteEx(&spr_beetle, x, y, TILE_ATTR_FULL(PAL1, 0, 0, 0, frameIdx[0][0]),
                                 SPR_FLAG_AUTO_VISIBILITY);
        SPR_setFrameChangeCallback(spr[i], onFrame);
#else
        spr[i] = SPR_addSprite(&spr_beetle, x, y, TILE_ATTR(PAL1, 0, 0, 0));
#endif
        frm[i] = 0;
    }
    SPR_update();
    SYS_doVBlankProcess();

    while (TRUE)
    {
        tick++;
        u16 p = (tick - 1) / PHASE_LEN;
        if (p >= NPHASE) p = NPHASE - 1;
        phase = p;
        const u16 n = phase_n[p];
        const bool stagger = (p == NPHASE - 1);
        u16 c = 0;
        for (u16 i = 0; i < n; i++)
        {
            if (stagger ? (((tick + i) & 7) == 0) : ((tick & 7) == 0))
            {
                frm[i] = (frm[i] + 1) & 7;
                SPR_setFrame(spr[i], frm[i]);
                c++;
            }
        }
        changed = c;
        SPR_update();
        SYS_doVBlankProcess();
#if VERIFY
        vsum = checksum();
        vtick = tick;
#endif
    }
    return 0;
}
