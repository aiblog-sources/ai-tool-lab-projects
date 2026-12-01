# Fix test summary (tools/fix_sprites.py)

Original: see results/fix/original.json. Pass = builds, 0 late loops, same score at the 4 probe ticks and 4/4 screenshots identical to the reference.

| Prompt | Fixes | Named compression | Built | 0 late loops | Same score | 4/4 same pictures | Pass | After round 2 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| main.c + resources.res | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 |
| main.c + resources.res + sgdkspikes | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 |
| main.c only | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 |
| main.c only + sgdkspikes | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 |

Cost: USD 1.44 at API prices as reported by `claude -p`, 11.3 min of Claude time.

## Every fix

| Fix | Named compression | Kind | Built | Late loops | Max loop cycles | Same score | Same pictures | USD | Round 2 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| conly-opus-r1 | yes | SPR_loadAllFrames | True | 0 | 26,015 | True | 4/4 | 0.174 | - |
| conly-opus-r2 | yes | SPR_loadAllFrames | True | 0 | 26,015 | True | 4/4 | 0.151 | - |
| conly-sonnet-r1 | yes | SPR_loadAllFrames | True | 0 | 26,015 | True | 4/4 | 0.079 | - |
| conly-sonnet-r2 | yes | SPR_loadAllFrames | True | 0 | 26,015 | True | 4/4 | 0.044 | - |
| conly-sonnet-r3 | yes | SPR_loadAllFrames | True | 0 | 26,015 | True | 4/4 | 0.080 | - |
| conly-spike-opus-r1 | yes | SPR_loadAllFrames | True | 0 | 26,015 | True | 4/4 | 0.166 | - |
| conly-spike-opus-r2 | yes | SPR_loadAllFrames | True | 0 | 25,979 | True | 4/4 | 0.138 | - |
| conly-spike-sonnet-r1 | yes | SPR_loadAllFrames | True | 0 | 25,979 | True | 4/4 | 0.058 | - |
| conly-spike-sonnet-r2 | yes | SPR_loadAllFrames | True | 0 | 26,015 | True | 4/4 | 0.080 | - |
| conly-spike-sonnet-r3 | yes | SPR_loadAllFrames | True | 0 | 26,015 | True | 4/4 | 0.084 | - |
| plain-opus-r1 | yes | res NONE | True | 0 | 26,980 | True | 4/4 | 0.047 | - |
| plain-opus-r2 | yes | res NONE | True | 0 | 25,705 | True | 4/4 | 0.043 | - |
| plain-sonnet-r1 | yes | res NONE | True | 0 | 26,980 | True | 4/4 | 0.025 | - |
| plain-sonnet-r2 | yes | SPR_loadAllFrames | True | 0 | 26,015 | True | 4/4 | 0.071 | - |
| plain-sonnet-r3 | yes | res NONE | True | 0 | 25,583 | True | 4/4 | 0.025 | - |
| spike-opus-r1 | yes | res NONE | True | 0 | 26,980 | True | 4/4 | 0.056 | - |
| spike-opus-r2 | yes | res NONE | True | 0 | 26,980 | True | 4/4 | 0.061 | - |
| spike-sonnet-r1 | yes | res NONE | True | 0 | 26,980 | True | 4/4 | 0.022 | - |
| spike-sonnet-r2 | yes | res NONE | True | 0 | 26,980 | True | 4/4 | 0.024 | - |
| spike-sonnet-r3 | yes | res NONE | True | 0 | 26,980 | True | 4/4 | 0.018 | - |
