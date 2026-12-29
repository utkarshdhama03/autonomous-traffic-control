> **Superseded.** The max-pressure numbers here come from before the bug fix or from the first rerun
> with an uncommitted working tree. Do not use them; the current comparison is `results/final/final.md`.

# Baseline comparison

Split: **validation**, seeds 10100–10104 (5 per scenario), git 47740ef6 (dirty).
Means with 95% bootstrap CIs (10000 resamples). Δ = controller − fixed_time, paired by seed; negative Δ time = better.

## Primary metrics

| Scenario | Controller | Time in system (s) | Δ time vs ref (s) | Gridlock rate | Δ gridlock |
|---|---|---|---|---|---|
| accident | actuated | 117.4 [116.8, 117.9] | -18.9 [-19.5, -18.3] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| accident | fixed_time | 136.3 [135.3, 137.4] | – | 0.00 [0.00, 0.00] | – |
| accident | max_pressure | 114.7 [114.2, 115.2] | -21.6 [-22.4, -20.9] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| accident | max_pressure_space | 114.7 [114.1, 115.2] | -21.6 [-22.4, -20.9] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| bad_weather | actuated | 140.1 [139.5, 140.7] | -23.4 [-23.9, -22.9] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| bad_weather | fixed_time | 163.5 [162.7, 164.5] | – | 0.00 [0.00, 0.00] | – |
| bad_weather | max_pressure | 137.6 [136.6, 138.6] | -25.9 [-26.6, -25.1] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| bad_weather | max_pressure_space | 137.6 [136.6, 138.6] | -25.9 [-26.6, -25.1] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| construction | actuated | 118.5 [117.7, 119.2] | -20.3 [-20.8, -19.7] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| construction | fixed_time | 138.8 [137.7, 139.8] | – | 0.00 [0.00, 0.00] | – |
| construction | max_pressure | 115.6 [115.1, 116.3] | -23.2 [-23.8, -22.5] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| construction | max_pressure_space | 115.6 [115.1, 116.3] | -23.2 [-23.9, -22.5] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| emergency | actuated | 117.6 [116.9, 118.4] | -19.0 [-19.4, -18.6] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| emergency | fixed_time | 136.7 [135.7, 137.9] | – | 0.00 [0.00, 0.00] | – |
| emergency | max_pressure | 115.1 [114.5, 115.6] | -21.6 [-22.3, -21.1] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| emergency | max_pressure_space | 115.1 [114.5, 115.6] | -21.6 [-22.3, -21.1] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| evening_rush | actuated | 153.3 [150.9, 156.1] | -124.2 [-138.3, -108.4] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| evening_rush | fixed_time | 277.5 [260.2, 293.1] | – | 0.00 [0.00, 0.00] | – |
| evening_rush | max_pressure | 177.2 [166.5, 188.0] | -100.4 [-115.7, -85.1] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| evening_rush | max_pressure_space | 175.0 [165.7, 184.2] | -102.5 [-116.7, -86.8] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| morning_rush | actuated | 152.5 [149.2, 154.7] | -112.6 [-132.8, -90.4] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| morning_rush | fixed_time | 265.0 [241.9, 287.4] | – | 0.00 [0.00, 0.00] | – |
| morning_rush | max_pressure | 181.6 [168.4, 194.7] | -83.5 [-97.0, -70.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| morning_rush | max_pressure_space | 178.1 [166.6, 189.6] | -86.9 [-101.9, -72.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| normal | actuated | 117.5 [116.7, 118.3] | -18.3 [-18.9, -17.6] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| normal | fixed_time | 135.8 [135.2, 136.7] | – | 0.00 [0.00, 0.00] | – |
| normal | max_pressure | 115.0 [114.4, 115.6] | -20.8 [-21.2, -20.3] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| normal | max_pressure_space | 115.0 [114.4, 115.6] | -20.8 [-21.2, -20.3] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| public_event | actuated | 123.0 [121.7, 124.4] | -25.7 [-27.4, -24.4] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| public_event | fixed_time | 148.7 [146.0, 151.7] | – | 0.00 [0.00, 0.00] | – |
| public_event | max_pressure | 120.7 [119.0, 122.4] | -28.0 [-29.3, -27.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| public_event | max_pressure_space | 120.7 [119.0, 122.4] | -28.0 [-29.3, -27.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| surge | actuated | 131.6 [128.6, 134.4] | -23.7 [-25.3, -22.2] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| surge | fixed_time | 155.3 [151.6, 158.9] | – | 0.00 [0.00, 0.00] | – |
| surge | max_pressure | 131.0 [127.2, 134.7] | -24.3 [-27.0, -21.7] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| surge | max_pressure_space | 131.0 [127.2, 134.7] | -24.3 [-27.0, -21.7] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | actuated | 130.2 [126.2, 134.5] | -42.9 [-55.9, -31.4] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | fixed_time | 173.1 [158.1, 189.8] | – | 0.00 [0.00, 0.00] | – |
| ALL | max_pressure | 134.3 [127.0, 142.0] | -38.8 [-48.1, -30.7] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | max_pressure_space | 133.6 [126.7, 141.2] | -39.4 [-48.9, -30.8] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |

## Secondary metrics (means)

| Scenario | Controller | Waiting (s) | Worst waiting (s) | Queue (veh) | Stops/veh | Arrived (veh) | CO2 (kg) | Fuel (kg) | Emergency veh. time (s) | Decision latency (ms) |
|---|---|---|---|---|---|---|---|---|---|---|
| accident | actuated | 20.9 | 118 | 23.3 | 2.44 | 4492 | 1435 | 464 | – | 0.231 |
| accident | fixed_time | 37.5 | 167 | 42.1 | 2.80 | 4492 | 1568 | 507 | – | 0.017 |
| accident | max_pressure | 19.6 | 122 | 21.5 | 2.16 | 4492 | 1401 | 453 | – | 0.244 |
| accident | max_pressure_space | 19.6 | 122 | 21.5 | 2.16 | 4492 | 1401 | 453 | – | 0.339 |
| bad_weather | actuated | 21.5 | 125 | 23.2 | 2.20 | 4492 | 1331 | 430 | – | 0.202 |
| bad_weather | fixed_time | 38.7 | 197 | 42.2 | 2.73 | 4492 | 1490 | 482 | – | 0.016 |
| bad_weather | max_pressure | 20.3 | 132 | 21.5 | 2.00 | 4492 | 1308 | 423 | – | 0.210 |
| bad_weather | max_pressure_space | 20.3 | 132 | 21.5 | 2.00 | 4492 | 1308 | 423 | – | 0.313 |
| construction | actuated | 21.2 | 109 | 24.4 | 2.47 | 4492 | 1441 | 466 | – | 0.196 |
| construction | fixed_time | 38.9 | 203 | 44.4 | 2.86 | 4492 | 1585 | 512 | – | 0.015 |
| construction | max_pressure | 19.9 | 127 | 22.5 | 2.17 | 4492 | 1406 | 454 | – | 0.205 |
| construction | max_pressure_space | 19.9 | 127 | 22.5 | 2.17 | 4492 | 1406 | 454 | – | 0.300 |
| emergency | actuated | 21.2 | 110 | 23.3 | 2.45 | 4516 | 1441 | 466 | 83.2 | 0.211 |
| emergency | fixed_time | 37.5 | 200 | 42.0 | 2.84 | 4516 | 1578 | 510 | 83.3 | 0.015 |
| emergency | max_pressure | 19.9 | 130 | 21.6 | 2.17 | 4516 | 1410 | 456 | 83.3 | 0.224 |
| emergency | max_pressure_space | 19.9 | 130 | 21.6 | 2.17 | 4516 | 1410 | 456 | 83.3 | 0.325 |
| evening_rush | actuated | 40.9 | 346 | 62.6 | 3.07 | 6103 | 2324 | 751 | – | 0.246 |
| evening_rush | fixed_time | 133.2 | 963 | 167.3 | 5.96 | 6103 | 3430 | 1109 | – | 0.018 |
| evening_rush | max_pressure | 52.1 | 551 | 78.4 | 4.52 | 6103 | 2578 | 834 | – | 0.228 |
| evening_rush | max_pressure_space | 50.7 | 528 | 76.7 | 4.46 | 6103 | 2557 | 827 | – | 0.319 |
| morning_rush | actuated | 40.7 | 318 | 61.6 | 3.02 | 5999 | 2297 | 743 | – | 0.227 |
| morning_rush | fixed_time | 124.5 | 985 | 160.0 | 5.56 | 5999 | 3256 | 1053 | – | 0.016 |
| morning_rush | max_pressure | 54.7 | 583 | 82.2 | 4.71 | 5999 | 2601 | 841 | – | 0.221 |
| morning_rush | max_pressure_space | 52.3 | 500 | 78.9 | 4.56 | 5999 | 2567 | 830 | – | 0.350 |
| normal | actuated | 21.0 | 113 | 23.1 | 2.46 | 4492 | 1435 | 464 | – | 0.225 |
| normal | fixed_time | 36.9 | 179 | 40.9 | 2.78 | 4492 | 1563 | 505 | – | 0.014 |
| normal | max_pressure | 19.8 | 143 | 21.5 | 2.17 | 4492 | 1402 | 453 | – | 0.255 |
| normal | max_pressure_space | 19.8 | 143 | 21.5 | 2.17 | 4492 | 1402 | 453 | – | 0.374 |
| public_event | actuated | 24.7 | 153 | 31.4 | 2.62 | 5173 | 1691 | 547 | – | 0.215 |
| public_event | fixed_time | 45.3 | 247 | 57.2 | 3.18 | 5173 | 1903 | 615 | – | 0.016 |
| public_event | max_pressure | 23.1 | 151 | 28.8 | 2.50 | 5173 | 1665 | 538 | – | 0.216 |
| public_event | max_pressure_space | 23.1 | 151 | 28.8 | 2.50 | 5173 | 1665 | 538 | – | 0.309 |
| surge | actuated | 30.6 | 261 | 39.7 | 2.82 | 5241 | 1795 | 580 | – | 0.204 |
| surge | fixed_time | 49.0 | 348 | 63.9 | 3.47 | 5241 | 1995 | 645 | – | 0.013 |
| surge | max_pressure | 29.1 | 255 | 37.3 | 2.97 | 5241 | 1789 | 578 | – | 0.221 |
| surge | max_pressure_space | 29.1 | 255 | 37.3 | 2.97 | 5241 | 1789 | 578 | – | 0.249 |
| ALL | actuated | 27.0 | 184 | 34.7 | 2.62 | 5000 | 1688 | 546 | 83.2 | 0.217 |
| ALL | fixed_time | 60.2 | 388 | 73.3 | 3.58 | 5000 | 2041 | 660 | 83.3 | 0.016 |
| ALL | max_pressure | 28.7 | 244 | 37.3 | 2.82 | 5000 | 1729 | 559 | 83.3 | 0.225 |
| ALL | max_pressure_space | 28.3 | 232 | 36.7 | 2.80 | 5000 | 1723 | 557 | 83.3 | 0.320 |
