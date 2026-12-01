Here is a small Mega Drive game written with SGDK 2.09: main.c and its resource file resources.res. It stutters: about one game loop in four takes longer than one video frame, so the screen shows the same picture twice. Make it stop dropping frames on the real hardware (68000 at 7.67 MHz) without changing what the game does or how it looks. Reply with the full main.c in one ```c code block. If you change resources.res, also reply with the full resources.res in one ```res code block.

Below is a report of this code from sgdkspikes, measured in an emulator. It records every game loop on its own and compares the late loops (2+ video frames) with the on-time ones: which source lines cost more in the late loops, the same lines on a whole-run average, and the busiest loops (one NTSC frame is 128,005 cycles). Each line counts its own instructions and the library calls made from it.

== Game loops (sgdkspikes: mdspikes, one record per game loop) ==
951 loops; 248 late (took 2+ video frames), 248 dropped frames
busy cycles per loop: median 82,710 (65% of a frame), p90 147,791, p99 153,343, max 154,006 (120%); budget 128,005

== Lines that make loops late: mean cycles in the 248 late loops minus the 703 on-time ones ==
    extra  in spikes  elsewhere  ran in spikes / elsewhere  line
   71,002    135,078     64,077    100% / 100%        src/main.c:93  SPR_update();
      440      5,273      4,834    100% / 100%        src/main.c:94  SYS_doVBlankProcess();
      318        636        318    100% / 100%        [no game line]:0  
      275      1,294      1,019    100% /  99%        src/main.c:55  if (abs(ax) < 24 && abs(ay) < 24)
      172        869        697    100% / 100%        src/main.c:51  for (u16 j = i + 1; j < count; j++)
      119        839        720    100% / 100%        src/main.c:43  SPR_setPosition(b->spr, b->x, b->y);
      105        509        404    100% /  99%        src/main.c:53  const s16 ax = beetles[i].x - beetles[j].x;
       72        489        416    100% / 100%        src/main.c:44  SPR_setHFlip(b->spr, b->dx > 0);

== Same lines on a whole-run average (what a plain profile ranks first) ==
 1.   82,592 /loop  src/main.c:93  SPR_update();
 2.    4,948 /loop  src/main.c:94  SYS_doVBlankProcess();
 3.    1,091 /loop  src/main.c:55  if (abs(ax) < 24 && abs(ay) < 24)
 4.      751 /loop  src/main.c:43  SPR_setPosition(b->spr, b->x, b->y);
 5.      742 /loop  src/main.c:51  for (u16 j = i + 1; j < count; j++)
 6.      435 /loop  src/main.c:44  SPR_setHFlip(b->spr, b->dx > 0);
 7.      433 /loop  src/main.c:31  b->x += b->dx;
 8.      431 /loop  src/main.c:53  const s16 ax = beetles[i].x - beetles[j].x;

== Busiest loops ==
loop 737 (frame 928): 154,006 busy cycles (120% of a frame), 2 frame(s)
     136,538  src/main.c:93  SPR_update();, mostly SPR_update x1
       5,804  src/main.c:94  SYS_doVBlankProcess();, mostly SYS_doVBlankProcessEx.constprop.0.isra.0 x1
       2,052  src/main.c:72  VDP_drawText(buf, 7, 1);, mostly VDP_drawText x1
       1,948  src/main.c:71  VDP_drawText("SCORE", 1, 1);, mostly VDP_drawText x1
loop 305 (frame 352): 153,819 busy cycles (120% of a frame), 2 frame(s)
     136,529  src/main.c:93  SPR_update();, mostly SPR_update x1
       5,802  src/main.c:94  SYS_doVBlankProcess();, mostly SYS_doVBlankProcessEx.constprop.0.isra.0 x1
       2,056  src/main.c:72  VDP_drawText(buf, 7, 1);, mostly VDP_drawText x1
       1,948  src/main.c:71  VDP_drawText("SCORE", 1, 1);, mostly VDP_drawText x1
loop 863 (frame 1096): 153,512 busy cycles (120% of a frame), 2 frame(s)
     136,034  src/main.c:93  SPR_update();, mostly SPR_update x1
       5,802  src/main.c:94  SYS_doVBlankProcess();, mostly SYS_doVBlankProcessEx.constprop.0.isra.0 x1
       2,052  src/main.c:72  VDP_drawText(buf, 7, 1);, mostly VDP_drawText x1
       1,948  src/main.c:71  VDP_drawText("SCORE", 1, 1);, mostly VDP_drawText x1
loop 599 (frame 744): 153,473 busy cycles (120% of a frame), 2 frame(s)
     135,999  src/main.c:93  SPR_update();, mostly SPR_update x1
       5,856  src/main.c:94  SYS_doVBlankProcess();, mostly SYS_doVBlankProcessEx.constprop.0.isra.0 x1
       2,056  src/main.c:72  VDP_drawText(buf, 7, 1);, mostly VDP_drawText x1
       1,948  src/main.c:71  VDP_drawText("SCORE", 1, 1);, mostly VDP_drawText x1
loop 959 (frame 1224): 153,429 busy cycles (120% of a frame), 2 frame(s)
     136,039  src/main.c:93  SPR_update();, mostly SPR_update x1
       5,802  src/main.c:94  SYS_doVBlankProcess();, mostly SYS_doVBlankProcessEx.constprop.0.isra.0 x1
       2,056  src/main.c:72  VDP_drawText(buf, 7, 1);, mostly VDP_drawText x1
       1,948  src/main.c:71  VDP_drawText("SCORE", 1, 1);, mostly VDP_drawText x1

resources.res:
```res
SPRITE spr_beetle "beetle.png" 4 4 BEST 6
```

main.c:
```c
#include <genesis.h>
#include "resources.h"

#define NB 8

typedef struct
{
    Sprite* spr;
    s16 x, y;
    s16 dx, dy;
} Beetle;

static Beetle beetles[NB];
static u16 count;
static u32 shown = 0xFFFFFFFF;
volatile u32 score;
volatile u16 tick;

static void spawn(u16 i)
{
    Beetle* b = &beetles[i];
    b->x = 16 + (i * 37) % 240;
    b->y = 32 + (i * 53) % 150;
    b->dx = (i & 1) ? 1 : -1;
    b->dy = (i & 2) ? 1 : -1;
    b->spr = SPR_addSprite(&spr_beetle, b->x, b->y, TILE_ATTR(PAL1, FALSE, FALSE, b->dx > 0));
}

static void move(Beetle* b)
{
    b->x += b->dx;
    b->y += b->dy;
    if (b->x <= 0 || b->x >= 320 - 32)
    {
        b->dx = -b->dx;
        score++;
    }
    if (b->y <= 16 || b->y >= 224 - 32)
    {
        b->dy = -b->dy;
        score++;
    }
    SPR_setPosition(b->spr, b->x, b->y);
    SPR_setHFlip(b->spr, b->dx > 0);
}

static void bump(void)
{
    for (u16 i = 0; i < count; i++)
    {
        for (u16 j = i + 1; j < count; j++)
        {
            const s16 ax = beetles[i].x - beetles[j].x;
            const s16 ay = beetles[i].y - beetles[j].y;
            if (abs(ax) < 24 && abs(ay) < 24)
            {
                beetles[i].dx = (ax > 0) ? 1 : -1;
                beetles[j].dx = -beetles[i].dx;
                score += 5;
            }
        }
    }
}

static void drawScore(void)
{
    char buf[12];
    if (score == shown) return;
    shown = score;
    intToStr(score, buf, 6);
    VDP_drawText("SCORE", 1, 1);
    VDP_drawText(buf, 7, 1);
}

int main(bool hard)
{
    (void) hard;
    SPR_init();
    PAL_setPalette(PAL1, spr_beetle.palette->data, DMA);

    while (TRUE)
    {
        tick++;
        if (count < NB && (tick % 37) == 1)
        {
            spawn(count);
            count++;
        }
        for (u16 i = 0; i < count; i++) move(&beetles[i]);
        bump();
        drawScore();

        SPR_update();
        SYS_doVBlankProcess();
    }
    return 0;
}
```