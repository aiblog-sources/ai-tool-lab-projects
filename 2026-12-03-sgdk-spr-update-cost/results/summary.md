# Results

Cycles are 68000 cycles counted by Genesis Plus GX (one NTSC frame = 128,005). `SPR_update` = everything
charged to the `SPR_update();` line (the call and all it calls). Per sprite = least-squares slope over the
phases with 1 or more sprites; base = the call with 0 sprites. Setter columns are per call, from the game
loop lines.

## SPR_update cost, stock (ghcr.io/stephane-d/sgdk:latest, SGDK_VERSION 2.09)

| Condition | Size | Visibility | Base | Per sprite | At max N | % of a frame | SAT entries | SPR_setPosition per call | Other setter per call |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| still_16 | 16x16 | default | 1,288 | 365.5 | 30,582 (N=80) | 23.9% | 80 | - |  |
| move_16 | 16x16 | default | 1,293 | 365.5 | 30,586 (N=80) | 23.9% | 80 | 114 |  |
| move_16_auto | 16x16 | auto | 1,293 | 702.5 | 57,548 (N=80) | 45.0% | 80 | 128 |  |
| move_16_fast | 16x16 | fast | 1,293 | 560.5 | 46,186 (N=80) | 36.1% | 80 | 128 |  |
| move_16_manual | 16x16 | manual | 1,293 | 365.5 | 30,586 (N=80) | 23.9% | 80 | 122 | own on-screen test 73 |
| move_16_hidden | 16x16 | hidden | 1,293 | 148.2 | 13,172 (N=80) | 10.3% | 0 | 114 |  |
| off_16 | 16x16 | default | 1,293 | 365.5 | 30,586 (N=80) | 23.9% | 80 | 114 |  |
| off_16_auto | 16x16 | auto | 1,293 | 402.0 | 33,491 (N=80) | 26.2% | 0 | 128 |  |
| off_16_manual | 16x16 | manual | 1,293 | 148.2 | 13,176 (N=80) | 10.3% | 0 | 122 | own on-screen test 59 |
| anim_16 | 16x16 | default | 1,293 | 607.0 | 49,903 (N=80) | 39.0% | 80 | 114 |  |
| depth_16 | 16x16 | default | 1,295 | 365.5 | 30,585 (N=80) | 23.9% | 80 | 113 | SPR_setDepth 382 |
| depth_same_16 | 16x16 | default | 1,295 | 365.5 | 30,584 (N=80) | 23.9% | 80 | 118 | SPR_setDepth 22 |
| move_32 | 32x32 | default | 1,293 | 365.5 | 30,586 (N=80) | 23.9% | 80 | 114 |  |
| move_32_auto | 32x32 | auto | 1,293 | 702.5 | 57,548 (N=80) | 45.0% | 80 | 128 |  |
| still_64x32 | 64x32 | default | 1,288 | 806.0 | 33,580 (N=40) | 26.2% | 80 | - |  |
| move_64x32 | 64x32 | default | 1,293 | 806.1 | 33,583 (N=40) | 26.2% | 80 | 114 |  |
| move_64x32_auto | 64x32 | auto | 1,293 | 1197.6 | 49,126 (N=40) | 38.4% | 80 | 128 |  |
| move_64x32_fast | 64x32 | fast | 1,293 | 1001.1 | 41,382 (N=40) | 32.3% | 80 | 128 |  |
| edge_r_64x32_auto | 64x32 | auto | 1,293 | 1408.7 | 57,690 (N=40) | 45.1% | 40 | 128 |  |
| edge_r_64x32_fast | 64x32 | fast | 1,293 | 1001.1 | 41,382 (N=40) | 32.3% | 80 | 128 |  |
| move_64 | 64x64 | default | 1,293 | 1224.5 | 25,830 (N=20) | 20.2% | 80 | 114 |  |
| move_64_auto | 64x64 | auto | 1,293 | 1635.2 | 34,040 (N=20) | 26.6% | 80 | 128 |  |
| move_64_manual | 64x64 | manual | 1,293 | 1224.3 | 25,834 (N=20) | 20.2% | 80 | 122 | own on-screen test 73 |
| edge_r_64_auto | 64x64 | auto | 1,293 | 1836.0 | 38,062 (N=20) | 29.7% | 40 | 128 |  |
| hflip_64_auto | 64x64 | auto | 1,293 | 1650.3 | 34,324 (N=20) | 26.8% | 80 | 128 |  |

## SPR_update cost, fixed (same sources, v2.10/v2.11 casts restored in updateVisibility)

| Condition | Size | Visibility | Base | Per sprite | At max N | % of a frame | SAT entries | SPR_setPosition per call | Other setter per call |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| still_16 | 16x16 | default | 1,272 | 365.5 | 30,566 (N=80) | 23.9% | 80 | - |  |
| move_16 | 16x16 | default | 1,276 | 365.5 | 30,566 (N=80) | 23.9% | 80 | 114 |  |
| move_16_auto | 16x16 | auto | 1,276 | 593.0 | 48,770 (N=80) | 38.1% | 80 | 128 |  |
| move_16_fast | 16x16 | fast | 1,276 | 605.2 | 49,744 (N=80) | 38.9% | 80 | 128 |  |
| move_16_manual | 16x16 | manual | 1,276 | 365.5 | 30,566 (N=80) | 23.9% | 80 | 122 | own on-screen test 73 |
| move_16_hidden | 16x16 | hidden | 1,276 | 148.2 | 13,157 (N=80) | 10.3% | 0 | 114 |  |
| off_16 | 16x16 | default | 1,276 | 365.5 | 30,566 (N=80) | 23.9% | 80 | 114 |  |
| off_16_auto | 16x16 | auto | 1,276 | 367.6 | 30,722 (N=80) | 24.0% | 0 | 128 |  |
| off_16_manual | 16x16 | manual | 1,276 | 148.3 | 13,160 (N=80) | 10.3% | 0 | 122 | own on-screen test 59 |
| anim_16 | 16x16 | default | 1,276 | 606.6 | 49,849 (N=80) | 38.9% | 80 | 114 |  |
| depth_16 | 16x16 | default | 1,278 | 365.5 | 30,570 (N=80) | 23.9% | 80 | 113 | SPR_setDepth 382 |
| depth_same_16 | 16x16 | default | 1,278 | 365.5 | 30,568 (N=80) | 23.9% | 80 | 118 | SPR_setDepth 22 |
| move_32 | 32x32 | default | 1,276 | 365.5 | 30,566 (N=80) | 23.9% | 80 | 114 |  |
| move_32_auto | 32x32 | auto | 1,276 | 593.0 | 48,770 (N=80) | 38.1% | 80 | 128 |  |
| still_64x32 | 64x32 | default | 1,272 | 806.0 | 33,564 (N=40) | 26.2% | 80 | - |  |
| move_64x32 | 64x32 | default | 1,276 | 806.0 | 33,566 (N=40) | 26.2% | 80 | 114 |  |
| move_64x32_auto | 64x32 | auto | 1,276 | 1089.6 | 44,790 (N=40) | 35.0% | 80 | 128 |  |
| move_64x32_fast | 64x32 | fast | 1,276 | 1046.0 | 43,168 (N=40) | 33.7% | 80 | 128 |  |
| edge_r_64x32_auto | 64x32 | auto | 1,276 | 1320.1 | 54,126 (N=40) | 42.3% | 40 | 128 |  |
| edge_r_64x32_fast | 64x32 | fast | 1,276 | 1046.0 | 43,168 (N=40) | 33.7% | 80 | 128 |  |
| move_64 | 64x64 | default | 1,276 | 1224.5 | 25,814 (N=20) | 20.2% | 80 | 114 |  |
| move_64_auto | 64x64 | auto | 1,276 | 1524.6 | 31,810 (N=20) | 24.9% | 80 | 128 |  |
| move_64_manual | 64x64 | manual | 1,276 | 1224.2 | 25,814 (N=20) | 20.2% | 80 | 122 | own on-screen test 73 |
| edge_r_64_auto | 64x64 | auto | 1,276 | 1728.2 | 35,888 (N=20) | 28.0% | 40 | 128 |  |
| hflip_64_auto | 64x64 | auto | 1,276 | 1537.7 | 32,058 (N=20) | 25.0% | 80 | 128 |  |

## Sprites half outside a screen edge (4 still sprites, screenshot at frame 150)

| Library | Size | Edge | default | auto (AUTO_SLOW) | fast (AUTO_FAST) | manual |
| --- | --- | --- | --- | --- | --- | --- |
| stock | 16x16 | l | 4 entries, 100% shown | 0 entries, 0% shown | 0 entries, 0% shown | 4 entries, 100% shown |
| stock | 16x16 | r | 4 entries, 100% shown | 4 entries, 100% shown | 4 entries, 100% shown | 4 entries, 100% shown |
| stock | 16x16 | t | 4 entries, 100% shown | 0 entries, 0% shown | 0 entries, 0% shown | 4 entries, 100% shown |
| stock | 16x16 | b | 4 entries, 100% shown | 4 entries, 100% shown | 4 entries, 100% shown | 4 entries, 100% shown |
| stock | 64x32 | l | 8 entries, 100% shown | 0 entries, 0% shown | 0 entries, 0% shown | 8 entries, 100% shown |
| stock | 64x32 | r | 8 entries, 100% shown | 4 entries, 100% shown | 8 entries, 100% shown | 8 entries, 100% shown |
| stock | 64x32 | t | 8 entries, 100% shown | 0 entries, 0% shown | 0 entries, 0% shown | 8 entries, 100% shown |
| stock | 64x32 | b | 8 entries, 100% shown | 8 entries, 100% shown | 8 entries, 100% shown | 8 entries, 100% shown |
| fixed | 16x16 | l | 4 entries, 100% shown | 4 entries, 100% shown | 4 entries, 100% shown | 4 entries, 100% shown |
| fixed | 16x16 | r | 4 entries, 100% shown | 4 entries, 100% shown | 4 entries, 100% shown | 4 entries, 100% shown |
| fixed | 16x16 | t | 4 entries, 100% shown | 4 entries, 100% shown | 4 entries, 100% shown | 4 entries, 100% shown |
| fixed | 16x16 | b | 4 entries, 100% shown | 4 entries, 100% shown | 4 entries, 100% shown | 4 entries, 100% shown |
| fixed | 64x32 | l | 8 entries, 100% shown | 4 entries, 100% shown | 8 entries, 100% shown | 8 entries, 100% shown |
| fixed | 64x32 | r | 8 entries, 100% shown | 4 entries, 100% shown | 8 entries, 100% shown | 8 entries, 100% shown |
| fixed | 64x32 | t | 8 entries, 100% shown | 8 entries, 100% shown | 8 entries, 100% shown | 8 entries, 100% shown |
| fixed | 64x32 | b | 8 entries, 100% shown | 8 entries, 100% shown | 8 entries, 100% shown | 8 entries, 100% shown |
