/* Validation ROM for mdspikes/sgdkspikes: every count below is known by construction.
   Every game loop: 60 s32 divisions on LINE_STEADY.
   Every 8th loop (n % 8 == 3): 80 more on LINE_MID. 60 + 80 divisions still fit in one frame.
   Every 32nd loop (n % 32 == 17): 150 more on LINE_SPIKE, which does not fit: that loop takes two frames.
   VBlank callback: 10 divisions on LINE_VDIV (interrupt context, every video frame).
   On a whole-run average LINE_MID (80 / 8 = 10 per loop) costs twice as much as LINE_SPIKE (150 / 32 = 4.7),
   but only LINE_SPIKE ever makes a loop late. */
#include <genesis.h>

static volatile s32 num[8] = { 100000, -7777, 123456, 99, -100000, 31337, 65536, 4242 };
static volatile s32 den[8] = { 7, 13, -3, 1000, 17, -29, 255, 3 };
static volatile s32 acc, vacc;

static void vint_cb(void)
{
    u16 i;
    for (i = 0; i < 10; i++)
        vacc += num[i & 7] / den[(i + 1) & 7];   /* LINE_VDIV */
}

int main(bool hard)
{
    u16 i, n = 0;
    SYS_setVIntCallback(vint_cb);
    VDP_drawText("mdspikes validation", 2, 2);
    while (TRUE)
    {
        for (i = 0; i < 60; i++)
            acc += num[i & 7] / den[i & 7];      /* LINE_STEADY */
        if ((n & 7) == 3)
            for (i = 0; i < 80; i++)
                acc += num[i & 7] / den[(i + 3) & 7];   /* LINE_MID */
        if ((n & 31) == 17)
            for (i = 0; i < 150; i++)
                acc += num[i & 7] / den[(i + 5) & 7];   /* LINE_SPIKE */
        n++;
        SYS_doVBlankProcess();
    }
    return 0;
}
