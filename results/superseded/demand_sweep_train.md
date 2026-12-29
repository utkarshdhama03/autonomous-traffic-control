> **Superseded.** The max-pressure numbers here come from before the bug fix or from the first rerun
> with an uncommitted working tree. Do not use them; the current comparison is `results/final/final.md`.

# Baseline comparison

Split: **train**, seeds 0–2 (3 per scenario), git 47740ef6 (dirty).
Means with 95% bootstrap CIs (10000 resamples). Δ = controller − fixed_time_untuned30, paired by seed; negative Δ time = better.

## Primary metrics

| Scenario | Controller | Time in system (s) | Δ time vs ref (s) | Gridlock rate | Δ gridlock |
|---|---|---|---|---|---|
| uniform_10000 | actuated | 592.9 [300.8, 753.1] | -925.4 [-2629.4, +28.1] | 0.67 [0.00, 1.00] | +0.00 [+0.00, +0.00] |
| uniform_10000 | fixed_time_untuned30 | 1518.3 [475.5, 3382.5] | – | 0.67 [0.00, 1.00] | – |
| uniform_10000 | max_pressure | 1382.1 [810.6, 2176.5] | -136.1 [-2223.2, +1701.0] | 1.00 [1.00, 1.00] | +0.33 [+0.00, +1.00] |
| uniform_4500 | actuated | 117.3 [117.0, 117.7] | -20.7 [-21.1, -20.2] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| uniform_4500 | fixed_time_untuned30 | 137.9 [137.3, 138.4] | – | 0.00 [0.00, 0.00] | – |
| uniform_4500 | max_pressure | 114.8 [114.2, 115.1] | -23.2 [-23.3, -23.1] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| uniform_6000 | actuated | 126.9 [126.3, 127.5] | -23.6 [-25.8, -22.4] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| uniform_6000 | fixed_time_untuned30 | 150.5 [148.7, 152.5] | – | 0.00 [0.00, 0.00] | – |
| uniform_6000 | max_pressure | 126.2 [125.4, 127.2] | -24.2 [-25.3, -23.4] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| uniform_8000 | actuated | 160.5 [159.9, 161.5] | -41.6 [-50.4, -36.8] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| uniform_8000 | fixed_time_untuned30 | 202.1 [196.7, 211.9] | – | 0.00 [0.00, 0.00] | – |
| uniform_8000 | max_pressure | 166.8 [162.9, 169.6] | -35.4 [-42.4, -30.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| uniform_noattach_4500 | actuated | 128.6 [127.3, 129.8] | -133.6 [-162.7, -110.1] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| uniform_noattach_4500 | fixed_time_untuned30 | 262.2 [237.5, 292.5] | – | 0.00 [0.00, 0.00] | – |
| uniform_noattach_4500 | max_pressure | 119.6 [117.7, 121.0] | -142.5 [-172.2, -119.7] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| uniform_noattach_6000 | actuated | 240.3 [233.6, 247.3] | -331.8 [-350.5, -306.2] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| uniform_noattach_6000 | fixed_time_untuned30 | 572.2 [539.8, 590.7] | – | 0.00 [0.00, 0.00] | – |
| uniform_noattach_6000 | max_pressure | 246.0 [229.8, 265.2] | -326.1 [-342.9, -310.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | actuated | 227.7 [152.3, 324.6] | -246.1 [-551.1, -66.3] | 0.11 [0.00, 0.28] | +0.00 [+0.00, +0.00] |
| ALL | fixed_time_untuned30 | 473.9 [238.6, 854.9] | – | 0.11 [0.00, 0.28] | – |
| ALL | max_pressure | 359.3 [158.3, 637.8] | -114.6 [-440.8, +193.7] | 0.17 [0.00, 0.33] | +0.06 [+0.00, +0.17] |

## Secondary metrics (means)

| Scenario | Controller | Waiting (s) | Worst waiting (s) | Queue (veh) | Stops/veh | Arrived (veh) | CO2 (kg) | Fuel (kg) | Emergency veh. time (s) | Decision latency (ms) |
|---|---|---|---|---|---|---|---|---|---|---|
| uniform_10000 | actuated | 331.3 | 3283 | 524.7 | 7.05 | 9406 | – | – | – | 0.350 |
| uniform_10000 | fixed_time_untuned30 | 1112.4 | 4422 | 755.5 | 6.89 | 7514 | – | – | – | 0.030 |
| uniform_10000 | max_pressure | 1046.8 | 5056 | 923.3 | 9.60 | 7534 | – | – | – | 0.295 |
| uniform_4500 | actuated | 20.6 | 107 | 22.6 | 2.42 | 4465 | – | – | – | 0.212 |
| uniform_4500 | fixed_time_untuned30 | 40.2 | 187 | 44.8 | 2.57 | 4465 | – | – | – | 0.016 |
| uniform_4500 | max_pressure | 19.4 | 131 | 20.8 | 2.14 | 4465 | – | – | – | 0.233 |
| uniform_6000 | actuated | 27.0 | 182 | 39.5 | 2.72 | 5996 | – | – | – | 0.230 |
| uniform_6000 | fixed_time_untuned30 | 47.5 | 240 | 70.2 | 3.06 | 5996 | – | – | – | 0.016 |
| uniform_6000 | max_pressure | 25.9 | 155 | 37.3 | 2.80 | 5996 | – | – | – | 0.255 |
| uniform_8000 | actuated | 50.6 | 377 | 100.1 | 3.58 | 8020 | – | – | – | 0.273 |
| uniform_8000 | fixed_time_untuned30 | 80.6 | 583 | 146.6 | 4.63 | 8020 | – | – | – | 0.020 |
| uniform_8000 | max_pressure | 49.8 | 400 | 96.7 | 4.70 | 8020 | – | – | – | 0.349 |
| uniform_noattach_4500 | actuated | 28.3 | 185 | 31.2 | 2.65 | 4465 | – | – | – | 0.211 |
| uniform_noattach_4500 | fixed_time_untuned30 | 139.1 | 746 | 78.1 | 4.52 | 4465 | – | – | – | 0.017 |
| uniform_noattach_4500 | max_pressure | 22.7 | 159 | 24.3 | 2.27 | 4465 | – | – | – | 0.185 |
| uniform_noattach_6000 | actuated | 115.8 | 664 | 81.0 | 4.35 | 5996 | – | – | – | 0.232 |
| uniform_noattach_6000 | fixed_time_untuned30 | 444.8 | 1720 | 93.6 | 4.88 | 5996 | – | – | – | 0.014 |
| uniform_noattach_6000 | max_pressure | 113.7 | 692 | 80.3 | 5.18 | 5996 | – | – | – | 0.162 |
| ALL | actuated | 95.6 | 800 | 133.2 | 3.79 | 6391 | – | – | – | 0.251 |
| ALL | fixed_time_untuned30 | 310.8 | 1316 | 198.1 | 4.43 | 6076 | – | – | – | 0.019 |
| ALL | max_pressure | 213.0 | 1099 | 197.1 | 4.45 | 6079 | – | – | – | 0.246 |
