round 1: 90 runs, USD 6.47, Claude wall time 52.9 min; round 2: 25 runs, USD 2.99, 24.3 min

Baseline (original scenes): panel 19 late / 57 dropped, path 24 late / 75 dropped, redraw 9 late / 9 dropped, save 12 late / 12 dropped, sort 38 late / 76 dropped, wave 13 late / 13 dropped

| prompt | model | runs | builds | named the cause | 0 late loops | late loops left (sum) | same game state | same VRAM | 0 late after round 2 | cost USD (both rounds) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| plain | sonnet-5-5 | 18 | 18 | 18 | 11 | 136 | 18 | 18 | 18 | 1.51 |
| plain | opus-5-5 | 12 | 12 | 12 | 9 | 49 | 12 | 12 | 12 | 1.75 |
| avg | sonnet-5-5 | 18 | 18 | 18 | 13 | 118 | 18 | 18 | 17 | 1.36 |
| avg | opus-5-5 | 12 | 12 | 12 | 8 | 59 | 12 | 12 | 12 | 1.69 |
| spike | sonnet-5-5 | 18 | 18 | 18 | 15 | 60 | 18 | 17 | 17 | 1.13 |
| spike | opus-5-5 | 12 | 12 | 12 | 9 | 52 | 12 | 11 | 11 | 2.03 |

Round 2 (fixes that built but still had late loops after round 1; their own measured result as feedback):

| prompt | model | runs | builds | 0 late loops | same game state | VRAM same / priority bit only / other |
| --- | --- | --- | --- | --- | --- | --- |
| plain | sonnet-5-5 | 7 | 7 | 7 | 7 | 5 / 2 / 0 |
| plain | opus-5-5 | 3 | 3 | 3 | 3 | 1 / 1 / 1 |
| avg | sonnet-5-5 | 5 | 5 | 4 | 5 | 2 / 3 / 0 |
| avg | opus-5-5 | 4 | 4 | 4 | 4 | 2 / 1 / 1 |
| spike | sonnet-5-5 | 3 | 3 | 2 | 3 | 1 / 1 / 1 |
| spike | opus-5-5 | 3 | 3 | 2 | 3 | 2 / 1 / 0 |

Per scene: runs with 0 late loops / runs that built (both models)

| scene | baseline late | plain | avg | spike |
| --- | --- | --- | --- | --- |
| panel | 19 | 0/5 | 0/5 | 0/5 |
| path | 24 | 5/5 | 5/5 | 5/5 |
| redraw | 9 | 2/5 | 5/5 | 5/5 |
| save | 12 | 5/5 | 5/5 | 4/5 |
| sort | 38 | 3/5 | 1/5 | 5/5 |
| wave | 13 | 5/5 | 5/5 | 5/5 |

All runs:

| run | builds | named | late | dropped | max loop | median loop | same state | VRAM | round 2 late | r2 max loop | r2 same state | r2 VRAM | USD |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| panel-avg-opus-r1 | True | True | 20 | 20 | 156511 | 51520 | True | same | 0 | 122922 | True | priority bit only | 0.2804 |
| panel-avg-opus-r2 | True | True | 20 | 20 | 158507 | 52860 | True | same | 0 | 62455 | True | other | 0.1992 |
| panel-avg-sonnet-r1 | True | True | 20 | 20 | 137847 | 52024 | True | same | 0 | 84036 | True | priority bit only | 0.1677 |
| panel-avg-sonnet-r2 | True | True | 20 | 20 | 160297 | 52532 | True | same | 20 | 133151 | True | priority bit only | 0.1758 |
| panel-avg-sonnet-r3 | True | True | 20 | 20 | 166140 | 52538 | True | same | 0 | 124486 | True | priority bit only | 0.1909 |
| panel-plain-opus-r1 | True | True | 20 | 20 | 163353 | 52538 | True | same | 0 | 115760 | True | priority bit only | 0.4124 |
| panel-plain-opus-r2 | True | True | 20 | 20 | 167956 | 52528 | True | same | 0 | 71956 | True | other | 0.2537 |
| panel-plain-sonnet-r1 | True | True | 20 | 20 | 167333 | 53540 | True | same | 0 | 82214 | True | priority bit only | 0.1639 |
| panel-plain-sonnet-r2 | True | True | 20 | 20 | 155728 | 52528 | True | same | 0 | 75116 | True | priority bit only | 0.1877 |
| panel-plain-sonnet-r3 | True | True | 20 | 20 | 159231 | 52866 | True | same | 0 | 107162 | True | same | 0.1813 |
| panel-spike-opus-r1 | True | True | 20 | 20 | 164433 | 74190 | True | priority bit only | 0 | 113556 | True | priority bit only | 0.4791 |
| panel-spike-opus-r2 | True | True | 20 | 20 | 175806 | 51636 | True | same | 20 | 157813 | True | same | 0.2345 |
| panel-spike-sonnet-r1 | True | True | 20 | 20 | 160182 | 53542 | True | same | 0 | 106854 | True | same | 0.1585 |
| panel-spike-sonnet-r2 | True | True | 20 | 20 | 160153 | 52442 | True | priority bit only | 20 | 156117 | True | priority bit only | 0.1543 |
| panel-spike-sonnet-r3 | True | True | 20 | 20 | 160067 | 52855 | True | same | 0 | 62520 | True | other | 0.1229 |
| path-avg-opus-r1 | True | True | 0 | 0 | 94560 | 52824 | True | same |  |  |  |  | 0.1101 |
| path-avg-opus-r2 | True | True | 0 | 0 | 52806 | 52468 | True | same |  |  |  |  | 0.0668 |
| path-avg-sonnet-r1 | True | True | 0 | 0 | 75386 | 74158 | True | same |  |  |  |  | 0.0469 |
| path-avg-sonnet-r2 | True | True | 0 | 0 | 75573 | 74296 | True | same |  |  |  |  | 0.0311 |
| path-avg-sonnet-r3 | True | True | 0 | 0 | 75573 | 74296 | True | same |  |  |  |  | 0.0352 |
| path-plain-opus-r1 | True | True | 0 | 0 | 52806 | 52468 | True | same |  |  |  |  | 0.0860 |
| path-plain-opus-r2 | True | True | 0 | 0 | 52114 | 51888 | True | same |  |  |  |  | 0.0688 |
| path-plain-sonnet-r1 | True | True | 0 | 0 | 52806 | 52468 | True | same |  |  |  |  | 0.0461 |
| path-plain-sonnet-r2 | True | True | 0 | 0 | 123046 | 74608 | True | same |  |  |  |  | 0.0421 |
| path-plain-sonnet-r3 | True | True | 0 | 0 | 53102 | 52922 | True | same |  |  |  |  | 0.0372 |
| path-spike-opus-r1 | True | True | 0 | 0 | 119732 | 52473 | True | same |  |  |  |  | 0.1463 |
| path-spike-opus-r2 | True | True | 0 | 0 | 53416 | 53230 | True | same |  |  |  |  | 0.0938 |
| path-spike-sonnet-r1 | True | True | 0 | 0 | 75573 | 74296 | True | same |  |  |  |  | 0.0466 |
| path-spike-sonnet-r2 | True | True | 0 | 0 | 75573 | 74296 | True | same |  |  |  |  | 0.0344 |
| path-spike-sonnet-r3 | True | True | 0 | 0 | 75573 | 74296 | True | same |  |  |  |  | 0.0373 |
| redraw-avg-opus-r1 | True | True | 0 | 0 | 88722 | 52720 | True | same |  |  |  |  | 0.1905 |
| redraw-avg-opus-r2 | True | True | 0 | 0 | 115566 | 74176 | True | same |  |  |  |  | 0.1592 |
| redraw-avg-sonnet-r1 | True | True | 0 | 0 | 108616 | 74158 | True | same |  |  |  |  | 0.0902 |
| redraw-avg-sonnet-r2 | True | True | 0 | 0 | 87566 | 44714 | True | same |  |  |  |  | 0.0505 |
| redraw-avg-sonnet-r3 | True | True | 0 | 0 | 95302 | 45098 | True | same |  |  |  |  | 0.1066 |
| redraw-plain-opus-r1 | True | True | 9 | 9 | 140795 | 62258 | True | same | 0 | 104266 | True | same | 0.1900 |
| redraw-plain-opus-r2 | True | True | 0 | 0 | 69604 | 56402 | True | same |  |  |  |  | 0.1219 |
| redraw-plain-sonnet-r1 | True | True | 0 | 0 | 105280 | 51020 | True | same |  |  |  |  | 0.0968 |
| redraw-plain-sonnet-r2 | True | True | 9 | 9 | 174016 | 62696 | True | same | 0 | 103226 | True | same | 0.1000 |
| redraw-plain-sonnet-r3 | True | True | 9 | 9 | 139960 | 52452 | True | same | 0 | 104370 | True | same | 0.1446 |
| redraw-spike-opus-r1 | True | True | 0 | 0 | 105928 | 74324 | True | same |  |  |  |  | 0.2263 |
| redraw-spike-opus-r2 | True | True | 0 | 0 | 74249 | 53062 | True | same |  |  |  |  | 0.1723 |
| redraw-spike-sonnet-r1 | True | True | 0 | 0 | 93567 | 52715 | True | same |  |  |  |  | 0.0674 |
| redraw-spike-sonnet-r2 | True | True | 0 | 0 | 70775 | 53062 | True | same |  |  |  |  | 0.0607 |
| redraw-spike-sonnet-r3 | True | True | 0 | 0 | 88291 | 52716 | True | same |  |  |  |  | 0.0903 |
| save-avg-opus-r1 | True | True | 0 | 0 | 124982 | 52094 | True | same |  |  |  |  | 0.0718 |
| save-avg-opus-r2 | True | True | 0 | 0 | 125334 | 52428 | True | same |  |  |  |  | 0.0612 |
| save-avg-sonnet-r1 | True | True | 0 | 0 | 124930 | 52084 | True | same |  |  |  |  | 0.0367 |
| save-avg-sonnet-r2 | True | True | 0 | 0 | 124400 | 51560 | True | same |  |  |  |  | 0.0288 |
| save-avg-sonnet-r3 | True | True | 0 | 0 | 124982 | 52094 | True | same |  |  |  |  | 0.0271 |
| save-plain-opus-r1 | True | True | 0 | 0 | 124982 | 52094 | True | same |  |  |  |  | 0.0775 |
| save-plain-opus-r2 | True | True | 0 | 0 | 125336 | 52428 | True | same |  |  |  |  | 0.0614 |
| save-plain-sonnet-r1 | True | True | 0 | 0 | 125792 | 52854 | True | same |  |  |  |  | 0.0361 |
| save-plain-sonnet-r2 | True | True | 0 | 0 | 124982 | 52094 | True | same |  |  |  |  | 0.0291 |
| save-plain-sonnet-r3 | True | True | 0 | 0 | 121238 | 52428 | True | same |  |  |  |  | 0.0343 |
| save-spike-opus-r1 | True | True | 12 | 12 | 148306 | 74496 | True | same | 0 | 90530 | True | same | 0.2471 |
| save-spike-opus-r2 | True | True | 0 | 0 | 121240 | 52428 | True | same |  |  |  |  | 0.0706 |
| save-spike-sonnet-r1 | True | True | 0 | 0 | 121240 | 52428 | True | same |  |  |  |  | 0.0434 |
| save-spike-sonnet-r2 | True | True | 0 | 0 | 125912 | 53048 | True | same |  |  |  |  | 0.0295 |
| save-spike-sonnet-r3 | True | True | 0 | 0 | 121814 | 53048 | True | same |  |  |  |  | 0.0274 |
| sort-avg-opus-r1 | True | True | 10 | 10 | 133441 | 52782 | True | same | 0 | 111704 | True | same | 0.1981 |
| sort-avg-opus-r2 | True | True | 9 | 9 | 132917 | 52442 | True | same | 0 | 85459 | True | same | 0.1521 |
| sort-avg-sonnet-r1 | True | True | 0 | 0 | 125748 | 51562 | True | same |  |  |  |  | 0.0415 |
| sort-avg-sonnet-r2 | True | True | 19 | 19 | 135088 | 52442 | True | same | 0 | 84009 | True | same | 0.0796 |
| sort-avg-sonnet-r3 | True | True | 39 | 39 | 147908 | 74666 | True | same | 0 | 113028 | True | same | 0.1047 |
| sort-plain-opus-r1 | True | True | 0 | 0 | 125062 | 52766 | True | same |  |  |  |  | 0.0919 |
| sort-plain-opus-r2 | True | True | 0 | 0 | 126248 | 53062 | True | same |  |  |  |  | 0.0663 |
| sort-plain-sonnet-r1 | True | True | 0 | 0 | 126594 | 52442 | True | same |  |  |  |  | 0.0313 |
| sort-plain-sonnet-r2 | True | True | 19 | 19 | 135604 | 53060 | True | same | 0 | 89944 | True | same | 0.0964 |
| sort-plain-sonnet-r3 | True | True | 39 | 39 | 155364 | 74170 | True | same | 0 | 112370 | True | same | 0.1382 |
| sort-spike-opus-r1 | True | True | 0 | 0 | 126594 | 52442 | True | same |  |  |  |  | 0.0936 |
| sort-spike-opus-r2 | True | True | 0 | 0 | 122632 | 51404 | True | same |  |  |  |  | 0.0782 |
| sort-spike-sonnet-r1 | True | True | 0 | 0 | 126594 | 52442 | True | same |  |  |  |  | 0.0480 |
| sort-spike-sonnet-r2 | True | True | 0 | 0 | 124984 | 53036 | True | same |  |  |  |  | 0.0310 |
| sort-spike-sonnet-r3 | True | True | 0 | 0 | 126616 | 53060 | True | same |  |  |  |  | 0.0351 |
| wave-avg-opus-r1 | True | True | 0 | 0 | 109398 | 53718 | True | same |  |  |  |  | 0.1072 |
| wave-avg-opus-r2 | True | True | 0 | 0 | 107566 | 52424 | True | same |  |  |  |  | 0.0898 |
| wave-avg-sonnet-r1 | True | True | 0 | 0 | 101362 | 52424 | True | same |  |  |  |  | 0.0512 |
| wave-avg-sonnet-r2 | True | True | 0 | 0 | 94618 | 45274 | True | same |  |  |  |  | 0.0499 |
| wave-avg-sonnet-r3 | True | True | 0 | 0 | 116430 | 52708 | True | same |  |  |  |  | 0.0418 |
| wave-plain-opus-r1 | True | True | 0 | 0 | 91370 | 42352 | True | same |  |  |  |  | 0.2015 |
| wave-plain-opus-r2 | True | True | 0 | 0 | 116658 | 56968 | True | same |  |  |  |  | 0.1221 |
| wave-plain-sonnet-r1 | True | True | 0 | 0 | 102502 | 54016 | True | same |  |  |  |  | 0.0446 |
| wave-plain-sonnet-r2 | True | True | 0 | 0 | 108800 | 53350 | True | same |  |  |  |  | 0.0471 |
| wave-plain-sonnet-r3 | True | True | 0 | 0 | 102756 | 53054 | True | same |  |  |  |  | 0.0499 |
| wave-spike-opus-r1 | True | True | 0 | 0 | 108800 | 53350 | True | same |  |  |  |  | 0.1072 |
| wave-spike-opus-r2 | True | True | 0 | 0 | 105824 | 53604 | True | same |  |  |  |  | 0.0791 |
| wave-spike-sonnet-r1 | True | True | 0 | 0 | 101486 | 52424 | True | same |  |  |  |  | 0.0549 |
| wave-spike-sonnet-r2 | True | True | 0 | 0 | 101580 | 53350 | True | same |  |  |  |  | 0.0456 |
| wave-spike-sonnet-r3 | True | True | 0 | 0 | 101736 | 53350 | True | same |  |  |  |  | 0.0392 |
