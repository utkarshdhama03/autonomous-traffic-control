> **Superseded.** The max-pressure numbers here come from before the bug fix or from the first rerun
> with an uncommitted working tree. Do not use them; the current comparison is `results/final/final.md`. On 4-phase networks all controllers also had the detector bug (docs/DECISIONS.md).

# Baseline comparison

Split: **validation**, seeds 10100–10104 (5 per scenario), git 47740ef6 (dirty).
Means with 95% bootstrap CIs (10000 resamples). Δ = controller − best_baseline, paired by seed; negative Δ time = better.

`best_baseline` = per scenario, the tuned baseline with the lowest mean time in system on these seeds: g4_accident: max_pressure, g4_bad_weather: max_pressure, g4_construction: max_pressure, g4_emergency: max_pressure, g4_evening_rush: actuated, g4_morning_rush: actuated, g4_normal: max_pressure, g4_public_event: actuated, g4_stress: actuated, g4_surge: actuated.

## Primary metrics

| Scenario | Controller | Time in system (s) | Δ time vs ref (s) | Gridlock rate | Δ gridlock |
|---|---|---|---|---|---|
| g4_accident | actuated | 126.3 [125.2, 127.5] | +0.9 [+0.3, +1.3] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_accident | best_baseline | 125.5 [124.4, 126.5] | – | 0.00 [0.00, 0.00] | – |
| g4_accident | fixed_time | 250.0 [248.0, 251.8] | +124.6 [+123.5, +125.7] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_accident | max_pressure | 125.5 [124.4, 126.5] | +0.0 [+0.0, +0.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_accident | max_pressure_space | 125.5 [124.4, 126.5] | +0.0 [+0.0, +0.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_bad_weather | actuated | 148.4 [147.4, 149.4] | +1.4 [+0.4, +2.6] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_bad_weather | best_baseline | 146.9 [145.8, 148.2] | – | 0.00 [0.00, 0.00] | – |
| g4_bad_weather | fixed_time | 259.5 [258.2, 260.9] | +112.6 [+110.9, +114.6] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_bad_weather | max_pressure | 146.9 [145.8, 148.2] | +0.0 [+0.0, +0.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_bad_weather | max_pressure_space | 146.9 [145.8, 148.2] | +0.0 [+0.0, +0.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_construction | actuated | 127.2 [126.4, 128.0] | +0.6 [-0.1, +1.4] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_construction | best_baseline | 126.6 [125.5, 127.8] | – | 0.00 [0.00, 0.00] | – |
| g4_construction | fixed_time | 254.2 [253.2, 255.3] | +127.6 [+126.6, +128.7] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_construction | max_pressure | 126.6 [125.5, 127.8] | +0.0 [+0.0, +0.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_construction | max_pressure_space | 126.6 [125.5, 127.8] | +0.0 [+0.0, +0.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_emergency | actuated | 127.0 [125.7, 128.4] | +0.8 [-1.2, +2.1] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_emergency | best_baseline | 126.2 [125.0, 127.4] | – | 0.00 [0.00, 0.00] | – |
| g4_emergency | fixed_time | 323.6 [287.6, 359.6] | +197.4 [+160.9, +233.9] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_emergency | max_pressure | 126.2 [124.9, 127.4] | +0.0 [+0.0, +0.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_emergency | max_pressure_space | 126.2 [124.9, 127.4] | +0.0 [+0.0, +0.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_evening_rush | actuated | 263.0 [239.3, 286.6] | +0.0 [+0.0, +0.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_evening_rush | best_baseline | 263.0 [239.3, 286.6] | – | 0.00 [0.00, 0.00] | – |
| g4_evening_rush | fixed_time | 486.7 [450.8, 522.5] | +223.7 [+195.6, +249.9] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_evening_rush | max_pressure | 599.9 [524.9, 679.9] | +336.9 [+265.3, +397.4] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_evening_rush | max_pressure_space | 574.6 [536.2, 617.1] | +311.6 [+277.2, +339.3] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_morning_rush | actuated | 257.4 [240.7, 274.0] | +0.0 [+0.0, +0.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_morning_rush | best_baseline | 257.4 [240.7, 274.0] | – | 0.00 [0.00, 0.00] | – |
| g4_morning_rush | fixed_time | 454.0 [406.1, 502.0] | +196.7 [+163.0, +230.7] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_morning_rush | max_pressure | 712.7 [611.4, 851.6] | +455.4 [+365.3, +576.7] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_morning_rush | max_pressure_space | 659.6 [594.6, 732.3] | +402.2 [+338.7, +488.5] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_normal | actuated | 126.2 [125.6, 126.8] | +0.8 [+0.5, +1.2] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_normal | best_baseline | 125.4 [124.5, 126.3] | – | 0.00 [0.00, 0.00] | – |
| g4_normal | fixed_time | 241.0 [238.4, 243.4] | +115.7 [+113.3, +118.1] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_normal | max_pressure | 125.4 [124.5, 126.3] | +0.0 [+0.0, +0.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_normal | max_pressure_space | 125.4 [124.5, 126.3] | +0.0 [+0.0, +0.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_public_event | actuated | 137.2 [134.5, 140.3] | +0.0 [+0.0, +0.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_public_event | best_baseline | 137.2 [134.3, 140.3] | – | 0.00 [0.00, 0.00] | – |
| g4_public_event | fixed_time | 248.4 [245.8, 251.1] | +111.1 [+109.8, +112.5] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_public_event | max_pressure | 463.9 [152.2, 881.6] | +326.7 [+14.7, +741.9] | 0.20 [0.00, 0.60] | +0.20 [+0.00, +0.60] |
| g4_public_event | max_pressure_space | 409.9 [149.3, 771.0] | +272.7 [+11.8, +631.4] | 0.20 [0.00, 0.60] | +0.20 [+0.00, +0.60] |
| g4_stress | actuated | 349.3 [231.5, 566.6] | +0.0 [+0.0, +0.0] | 0.20 [0.00, 0.60] | +0.00 [+0.00, +0.00] |
| g4_stress | best_baseline | 349.3 [231.5, 566.6] | – | 0.20 [0.00, 0.60] | – |
| g4_stress | fixed_time | 803.4 [686.2, 909.7] | +454.1 [+191.1, +661.0] | 0.80 [0.40, 1.00] | +0.60 [+0.20, +1.00] |
| g4_stress | max_pressure | 2253.3 [2093.9, 2514.3] | +1904.0 [+1846.9, +1959.6] | 1.00 [1.00, 1.00] | +0.80 [+0.40, +1.00] |
| g4_stress | max_pressure_space | 2036.6 [1891.2, 2262.2] | +1687.3 [+1643.1, +1742.4] | 1.00 [1.00, 1.00] | +0.80 [+0.40, +1.00] |
| g4_surge | actuated | 140.1 [137.3, 142.4] | +0.0 [+0.0, +0.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_surge | best_baseline | 140.1 [137.1, 142.4] | – | 0.00 [0.00, 0.00] | – |
| g4_surge | fixed_time | 282.6 [275.0, 289.6] | +142.5 [+136.3, +147.4] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| g4_surge | max_pressure | 938.1 [723.8, 1134.7] | +798.0 [+587.0, +992.5] | 0.80 [0.40, 1.00] | +0.80 [+0.40, +1.00] |
| g4_surge | max_pressure_space | 794.0 [621.7, 966.4] | +654.0 [+483.7, +824.2] | 0.40 [0.00, 0.80] | +0.40 [+0.00, +0.80] |
| ALL | actuated | 180.2 [156.3, 212.9] | +0.5 [+0.2, +0.7] | 0.02 [0.00, 0.06] | +0.00 [+0.00, +0.00] |
| ALL | best_baseline | 179.8 [156.0, 212.5] | – | 0.02 [0.00, 0.06] | – |
| ALL | fixed_time | 360.3 [314.3, 413.4] | +180.6 [+147.6, +220.8] | 0.08 [0.02, 0.16] | +0.06 [+0.00, +0.14] |
| ALL | max_pressure | 561.8 [391.8, 756.6] | +382.1 [+227.3, +554.1] | 0.20 [0.10, 0.32] | +0.18 [+0.08, +0.30] |
| ALL | max_pressure_space | 512.5 [361.9, 686.7] | +332.8 [+198.3, +485.6] | 0.16 [0.06, 0.26] | +0.14 [+0.06, +0.24] |

## Secondary metrics (means)

| Scenario | Controller | Waiting (s) | Worst waiting (s) | Queue (veh) | Stops/veh | Arrived (veh) | CO2 (kg) | Fuel (kg) | Emergency veh. time (s) | Decision latency (ms) |
|---|---|---|---|---|---|---|---|---|---|---|
| g4_accident | actuated | 28.7 | 119 | 26.6 | 2.74 | 4492 | 1506 | 487 | – | 0.232 |
| g4_accident | best_baseline | 27.9 | 147 | 25.7 | 2.77 | 4492 | 1498 | 484 | – | 0.253 |
| g4_accident | fixed_time | 143.3 | 524 | 120.1 | 3.42 | 4492 | 2345 | 758 | – | 0.014 |
| g4_accident | max_pressure | 27.9 | 147 | 25.7 | 2.77 | 4492 | 1498 | 484 | – | 0.253 |
| g4_accident | max_pressure_space | 27.9 | 147 | 25.7 | 2.77 | 4492 | 1498 | 484 | – | 0.373 |
| g4_bad_weather | actuated | 28.3 | 121 | 26.4 | 2.59 | 4492 | 1398 | 452 | – | 0.246 |
| g4_bad_weather | best_baseline | 26.8 | 150 | 25.0 | 2.64 | 4492 | 1390 | 449 | – | 0.245 |
| g4_bad_weather | fixed_time | 124.4 | 496 | 100.5 | 3.23 | 4492 | 2119 | 685 | – | 0.016 |
| g4_bad_weather | max_pressure | 26.8 | 150 | 25.0 | 2.64 | 4492 | 1390 | 449 | – | 0.245 |
| g4_bad_weather | max_pressure_space | 26.8 | 150 | 25.0 | 2.64 | 4492 | 1390 | 449 | – | 0.363 |
| g4_construction | actuated | 28.9 | 122 | 27.3 | 2.75 | 4492 | 1508 | 487 | – | 0.251 |
| g4_construction | best_baseline | 28.4 | 150 | 26.6 | 2.79 | 4492 | 1505 | 487 | – | 0.237 |
| g4_construction | fixed_time | 146.3 | 525 | 121.2 | 3.46 | 4492 | 2370 | 766 | – | 0.018 |
| g4_construction | max_pressure | 28.4 | 150 | 26.6 | 2.79 | 4492 | 1505 | 487 | – | 0.237 |
| g4_construction | max_pressure_space | 28.4 | 150 | 26.6 | 2.79 | 4492 | 1505 | 487 | – | 0.298 |
| g4_emergency | actuated | 29.4 | 152 | 26.7 | 2.73 | 4516 | 1515 | 490 | 85.4 | 0.248 |
| g4_emergency | best_baseline | 28.7 | 174 | 26.0 | 2.76 | 4516 | 1511 | 488 | 87.0 | 0.253 |
| g4_emergency | fixed_time | 209.9 | 1761 | 170.0 | 3.92 | 4516 | 2827 | 914 | 236.6 | 0.016 |
| g4_emergency | max_pressure | 28.7 | 174 | 26.0 | 2.76 | 4516 | 1511 | 488 | 87.0 | 0.253 |
| g4_emergency | max_pressure_space | 28.7 | 174 | 26.0 | 2.76 | 4516 | 1511 | 488 | 87.0 | 0.356 |
| g4_evening_rush | actuated | 116.5 | 913 | 128.3 | 6.59 | 6103 | 3301 | 1067 | – | 0.259 |
| g4_evening_rush | best_baseline | 116.5 | 913 | 128.3 | 6.59 | 6103 | 3301 | 1067 | – | 0.259 |
| g4_evening_rush | fixed_time | 341.4 | 1649 | 283.2 | 5.58 | 6103 | 4783 | 1547 | – | 0.018 |
| g4_evening_rush | max_pressure | 466.6 | 2273 | 149.3 | 5.37 | 6103 | 3629 | 1174 | – | 0.236 |
| g4_evening_rush | max_pressure_space | 440.4 | 2239 | 152.9 | 5.46 | 6103 | 3651 | 1181 | – | 0.346 |
| g4_morning_rush | actuated | 108.8 | 808 | 126.3 | 6.70 | 5999 | 3246 | 1050 | – | 0.250 |
| g4_morning_rush | best_baseline | 108.8 | 808 | 126.3 | 6.70 | 5999 | 3246 | 1050 | – | 0.250 |
| g4_morning_rush | fixed_time | 306.9 | 1598 | 296.3 | 5.79 | 5999 | 4716 | 1526 | – | 0.017 |
| g4_morning_rush | max_pressure | 577.8 | 2513 | 164.5 | 5.50 | 5999 | 3796 | 1228 | – | 0.221 |
| g4_morning_rush | max_pressure_space | 524.1 | 2412 | 159.6 | 5.51 | 5999 | 3711 | 1200 | – | 0.308 |
| g4_normal | actuated | 28.7 | 120 | 26.2 | 2.73 | 4492 | 1501 | 485 | – | 0.214 |
| g4_normal | best_baseline | 27.8 | 146 | 25.3 | 2.77 | 4492 | 1499 | 484 | – | 0.211 |
| g4_normal | fixed_time | 135.2 | 504 | 111.9 | 3.33 | 4492 | 2280 | 737 | – | 0.015 |
| g4_normal | max_pressure | 27.8 | 146 | 25.3 | 2.77 | 4492 | 1499 | 484 | – | 0.211 |
| g4_normal | max_pressure_space | 27.8 | 146 | 25.3 | 2.77 | 4492 | 1499 | 484 | – | 0.298 |
| g4_public_event | actuated | 35.5 | 242 | 36.4 | 3.13 | 5173 | 1823 | 589 | – | 0.226 |
| g4_public_event | best_baseline | 35.5 | 242 | 36.4 | 3.13 | 5173 | 1823 | 589 | – | 0.226 |
| g4_public_event | fixed_time | 137.3 | 492 | 134.7 | 3.67 | 5173 | 2683 | 868 | – | 0.014 |
| g4_public_event | max_pressure | 350.0 | 2065 | 228.8 | 4.77 | 4998 | 4159 | 1345 | – | 0.262 |
| g4_public_event | max_pressure_space | 286.1 | 1862 | 197.4 | 4.45 | 5008 | 3675 | 1189 | – | 0.386 |
| g4_stress | actuated | 150.7 | 1694 | 200.7 | 6.40 | 7555 | 4240 | 1371 | – | 0.282 |
| g4_stress | best_baseline | 150.7 | 1694 | 200.7 | 6.40 | 7555 | 4240 | 1371 | – | 0.282 |
| g4_stress | fixed_time | 483.7 | 3888 | 570.8 | 6.27 | 7062 | 7607 | 2461 | – | 0.018 |
| g4_stress | max_pressure | 2132.1 | 5488 | 1119.7 | 7.89 | 4870 | 14943 | 4836 | – | 0.281 |
| g4_stress | max_pressure_space | 1870.6 | 5350 | 1059.2 | 8.67 | 5411 | 14302 | 4629 | – | 0.354 |
| g4_surge | actuated | 37.3 | 269 | 38.9 | 3.22 | 5241 | 1878 | 607 | – | 0.289 |
| g4_surge | best_baseline | 37.3 | 269 | 38.9 | 3.22 | 5241 | 1878 | 607 | – | 0.289 |
| g4_surge | fixed_time | 167.7 | 739 | 169.8 | 3.90 | 5241 | 3013 | 975 | – | 0.019 |
| g4_surge | max_pressure | 800.0 | 4640 | 501.9 | 7.51 | 4894 | 7729 | 2501 | – | 0.281 |
| g4_surge | max_pressure_space | 653.8 | 3983 | 437.3 | 7.44 | 5091 | 6786 | 2195 | – | 0.402 |
| ALL | actuated | 59.3 | 456 | 66.4 | 3.96 | 5256 | 2192 | 709 | 85.4 | 0.250 |
| ALL | best_baseline | 58.8 | 469 | 65.9 | 3.98 | 5256 | 2189 | 708 | 87.0 | 0.251 |
| ALL | fixed_time | 219.6 | 1218 | 207.8 | 4.26 | 5206 | 3474 | 1124 | 236.6 | 0.017 |
| ALL | max_pressure | 446.6 | 1775 | 229.3 | 4.48 | 4935 | 4166 | 1348 | 87.0 | 0.248 |
| ALL | max_pressure_space | 391.5 | 1661 | 213.5 | 4.53 | 5010 | 3953 | 1279 | 87.0 | 0.348 |
