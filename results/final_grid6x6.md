# Baseline comparison

Split: **test**, seeds 20000–20009 (10 per scenario), git 5565d9d0.
Means with 95% bootstrap CIs (10000 resamples). Δ = controller − best_baseline, paired by seed; negative Δ time = better.

`best_baseline` = per scenario, the tuned baseline with the lowest mean time in system on these seeds: heldout_grid6x6_normal: max_pressure, heldout_grid6x6_rush: actuated, heldout_grid6x6_surge: max_pressure.

## Primary metrics

| Scenario | Controller | Time in system (s) | Δ time vs ref (s) | Gridlock rate | Δ gridlock |
|---|---|---|---|---|---|
| heldout_grid6x6_normal | actuated | 166.0 [165.6, 166.4] | +9.3 [+8.9, +9.7] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| heldout_grid6x6_normal | best_baseline | 156.7 [156.3, 157.1] | – | 0.00 [0.00, 0.00] | – |
| heldout_grid6x6_normal | fixed_time | 340.6 [338.8, 342.4] | +183.9 [+182.3, +185.4] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| heldout_grid6x6_normal | gat_s0 | 156.8 [156.1, 157.5] | +0.1 [-0.5, +0.8] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| heldout_grid6x6_normal | ippo_s0 | 156.4 [155.7, 157.3] | -0.3 [-1.0, +0.6] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| heldout_grid6x6_normal | mappo_s0 | 156.2 [155.5, 157.0] | -0.5 [-1.1, +0.1] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| heldout_grid6x6_normal | max_pressure | 156.7 [156.3, 157.1] | +0.0 [+0.0, +0.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| heldout_grid6x6_normal | max_pressure_space | 158.3 [157.6, 159.0] | +1.6 [+1.1, +2.1] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| heldout_grid6x6_rush | actuated | 223.8 [221.8, 226.1] | +0.0 [+0.0, +0.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| heldout_grid6x6_rush | best_baseline | 223.8 [221.8, 226.1] | – | 0.00 [0.00, 0.00] | – |
| heldout_grid6x6_rush | fixed_time | 757.9 [727.0, 797.1] | +534.1 [+503.3, +572.1] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| heldout_grid6x6_rush | gat_s0 | 236.5 [233.0, 239.9] | +12.7 [+9.3, +16.4] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| heldout_grid6x6_rush | ippo_s0 | 270.2 [262.6, 279.0] | +46.4 [+38.8, +55.0] | 0.10 [0.00, 0.30] | +0.10 [+0.00, +0.30] |
| heldout_grid6x6_rush | mappo_s0 | 217.8 [215.1, 220.4] | -6.0 [-8.9, -3.4] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| heldout_grid6x6_rush | max_pressure | 280.9 [264.0, 304.6] | +57.1 [+41.1, +80.6] | 0.10 [0.00, 0.30] | +0.10 [+0.00, +0.30] |
| heldout_grid6x6_rush | max_pressure_space | 246.9 [239.8, 254.8] | +23.1 [+16.6, +31.4] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| heldout_grid6x6_surge | actuated | 178.7 [177.4, 180.3] | +7.5 [+6.3, +8.4] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| heldout_grid6x6_surge | best_baseline | 171.3 [169.6, 172.9] | – | 0.00 [0.00, 0.00] | – |
| heldout_grid6x6_surge | fixed_time | 382.3 [378.5, 386.1] | +211.0 [+208.2, +214.1] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| heldout_grid6x6_surge | gat_s0 | 169.0 [168.1, 170.0] | -2.3 [-3.7, -1.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| heldout_grid6x6_surge | ippo_s0 | 169.9 [168.7, 171.2] | -1.4 [-3.1, +0.3] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| heldout_grid6x6_surge | mappo_s0 | 168.5 [167.3, 169.8] | -2.7 [-4.0, -1.5] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| heldout_grid6x6_surge | max_pressure | 171.3 [169.6, 173.0] | +0.0 [+0.0, +0.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| heldout_grid6x6_surge | max_pressure_space | 172.0 [170.6, 173.5] | +0.7 [-0.5, +1.9] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | actuated | 189.5 [181.0, 198.6] | +5.6 [+4.0, +7.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | best_baseline | 183.9 [173.9, 194.3] | – | 0.00 [0.00, 0.00] | – |
| ALL | fixed_time | 493.6 [427.9, 562.4] | +309.7 [+253.6, +370.4] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | gat_s0 | 187.4 [175.2, 200.5] | +3.5 [+1.0, +6.3] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | ippo_s0 | 198.8 [181.1, 217.5] | +14.9 [+6.7, +23.7] | 0.03 [0.00, 0.10] | +0.03 [+0.00, +0.10] |
| ALL | mappo_s0 | 180.9 [171.6, 190.7] | -3.1 [-4.5, -1.8] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | max_pressure | 203.0 [183.0, 225.3] | +19.0 [+8.6, +32.0] | 0.03 [0.00, 0.10] | +0.03 [+0.00, +0.10] |
| ALL | max_pressure_space | 192.4 [178.7, 207.5] | +8.5 [+4.4, +13.3] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |

## Secondary metrics (means)

| Scenario | Controller | Waiting (s) | Worst waiting (s) | Queue (veh) | Stops/veh | Arrived (veh) | CO2 (kg) | Fuel (kg) | Emergency veh. time (s) | Decision latency (ms) |
|---|---|---|---|---|---|---|---|---|---|---|
| heldout_grid6x6_normal | actuated | 33.8 | 142 | 46.9 | 3.37 | 6779 | 2992 | 967 | – | 0.628 |
| heldout_grid6x6_normal | best_baseline | 26.3 | 125 | 37.9 | 3.01 | 6779 | 2877 | 930 | – | 0.557 |
| heldout_grid6x6_normal | fixed_time | 193.5 | 718 | 227.6 | 4.71 | 6779 | 4810 | 1556 | – | 0.053 |
| heldout_grid6x6_normal | gat_s0 | 26.6 | 122 | 38.0 | 2.96 | 6779 | 2872 | 928 | – | 8.362 |
| heldout_grid6x6_normal | ippo_s0 | 26.0 | 122 | 37.2 | 3.03 | 6779 | 2875 | 929 | – | 6.875 |
| heldout_grid6x6_normal | mappo_s0 | 26.1 | 128 | 37.5 | 2.94 | 6779 | 2865 | 926 | – | 6.837 |
| heldout_grid6x6_normal | max_pressure | 26.3 | 125 | 37.9 | 3.01 | 6779 | 2877 | 930 | – | 0.557 |
| heldout_grid6x6_normal | max_pressure_space | 27.9 | 162 | 39.2 | 3.01 | 6779 | 2889 | 934 | – | 0.859 |
| heldout_grid6x6_rush | actuated | 65.9 | 495 | 120.0 | 4.34 | 9026 | 4934 | 1595 | – | 0.643 |
| heldout_grid6x6_rush | best_baseline | 65.9 | 495 | 120.0 | 4.34 | 9026 | 4934 | 1595 | – | 0.643 |
| heldout_grid6x6_rush | fixed_time | 552.7 | 2630 | 611.4 | 8.23 | 9026 | 10639 | 3442 | – | 0.040 |
| heldout_grid6x6_rush | gat_s0 | 69.8 | 723 | 129.3 | 5.42 | 9026 | 5169 | 1671 | – | 7.803 |
| heldout_grid6x6_rush | ippo_s0 | 88.1 | 989 | 161.2 | 6.95 | 9021 | 5672 | 1834 | – | 6.771 |
| heldout_grid6x6_rush | mappo_s0 | 59.6 | 546 | 108.4 | 4.46 | 9026 | 4878 | 1577 | – | 6.969 |
| heldout_grid6x6_rush | max_pressure | 96.8 | 1096 | 171.4 | 6.76 | 9008 | 5762 | 1863 | – | 0.579 |
| heldout_grid6x6_rush | max_pressure_space | 76.0 | 678 | 137.7 | 5.91 | 9026 | 5340 | 1726 | – | 0.890 |
| heldout_grid6x6_surge | actuated | 42.9 | 293 | 66.8 | 3.68 | 7919 | 3657 | 1182 | – | 0.617 |
| heldout_grid6x6_surge | best_baseline | 35.3 | 272 | 56.1 | 3.65 | 7919 | 3576 | 1156 | – | 0.571 |
| heldout_grid6x6_surge | fixed_time | 223.7 | 991 | 322.7 | 5.48 | 7919 | 6155 | 1991 | – | 0.041 |
| heldout_grid6x6_surge | gat_s0 | 34.0 | 260 | 54.1 | 3.49 | 7919 | 3541 | 1145 | – | 7.084 |
| heldout_grid6x6_surge | ippo_s0 | 34.3 | 271 | 54.4 | 3.63 | 7919 | 3557 | 1150 | – | 6.755 |
| heldout_grid6x6_surge | mappo_s0 | 34.0 | 274 | 54.0 | 3.43 | 7919 | 3529 | 1141 | – | 6.676 |
| heldout_grid6x6_surge | max_pressure | 35.3 | 272 | 56.1 | 3.65 | 7919 | 3576 | 1156 | – | 0.571 |
| heldout_grid6x6_surge | max_pressure_space | 36.3 | 269 | 56.5 | 3.61 | 7919 | 3580 | 1157 | – | 0.860 |
| ALL | actuated | 47.5 | 310 | 77.9 | 3.80 | 7908 | 3861 | 1248 | – | 0.629 |
| ALL | best_baseline | 42.5 | 297 | 71.4 | 3.67 | 7908 | 3795 | 1227 | – | 0.590 |
| ALL | fixed_time | 323.3 | 1446 | 387.2 | 6.14 | 7908 | 7201 | 2329 | – | 0.045 |
| ALL | gat_s0 | 43.5 | 368 | 73.8 | 3.96 | 7908 | 3860 | 1248 | – | 7.750 |
| ALL | ippo_s0 | 49.5 | 461 | 84.2 | 4.54 | 7906 | 4035 | 1304 | – | 6.800 |
| ALL | mappo_s0 | 39.9 | 316 | 66.7 | 3.61 | 7908 | 3757 | 1215 | – | 6.827 |
| ALL | max_pressure | 52.8 | 498 | 88.5 | 4.47 | 7902 | 4072 | 1316 | – | 0.569 |
| ALL | max_pressure_space | 46.7 | 370 | 77.8 | 4.17 | 7908 | 3936 | 1273 | – | 0.870 |
