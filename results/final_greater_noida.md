# Baseline comparison

Split: **test**, seeds 20000–20009 (10 per scenario), git 5565d9d0.
Means with 95% bootstrap CIs (10000 resamples). Δ = controller − best_baseline, paired by seed; negative Δ time = better.

`best_baseline` = per scenario, the tuned baseline with the lowest mean time in system on these seeds: gn_high_signalized: actuated, gn_normal_signalized: actuated, gn_surge_signalized: actuated.

## Primary metrics

| Scenario | Controller | Time in system (s) | Δ time vs ref (s) | Gridlock rate | Δ gridlock |
|---|---|---|---|---|---|
| gn_high_signalized | actuated | 543.4 [533.8, 553.2] | +0.0 [+0.0, +0.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| gn_high_signalized | best_baseline | 543.4 [533.8, 553.4] | – | 0.00 [0.00, 0.00] | – |
| gn_high_signalized | fixed_time | 949.6 [929.4, 967.2] | +406.2 [+387.8, +424.7] | 1.00 [1.00, 1.00] | +1.00 [+1.00, +1.00] |
| gn_high_signalized | gat_s0 | 734.5 [723.8, 746.7] | +191.1 [+178.1, +207.2] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| gn_high_signalized | ippo_s0 | 816.4 [803.0, 828.5] | +273.0 [+261.0, +284.2] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| gn_high_signalized | mappo_s0 | 633.7 [622.3, 646.1] | +90.3 [+77.8, +102.8] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| gn_high_signalized | max_pressure | 722.9 [667.5, 787.1] | +179.5 [+122.9, +243.3] | 0.20 [0.00, 0.50] | +0.20 [+0.00, +0.50] |
| gn_high_signalized | max_pressure_space | 811.6 [759.8, 867.2] | +268.2 [+218.4, +328.3] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| gn_normal_signalized | actuated | 476.4 [469.3, 484.0] | +0.0 [+0.0, +0.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| gn_normal_signalized | best_baseline | 476.4 [469.4, 484.0] | – | 0.00 [0.00, 0.00] | – |
| gn_normal_signalized | fixed_time | 666.5 [654.2, 679.8] | +190.1 [+180.8, +200.6] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| gn_normal_signalized | gat_s0 | 485.8 [479.1, 493.2] | +9.3 [+3.4, +16.2] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| gn_normal_signalized | ippo_s0 | 507.2 [496.2, 519.0] | +30.8 [+18.0, +45.8] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| gn_normal_signalized | mappo_s0 | 472.9 [467.7, 478.9] | -3.5 [-5.9, -0.5] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| gn_normal_signalized | max_pressure | 502.2 [487.1, 520.7] | +25.8 [+16.9, +38.9] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| gn_normal_signalized | max_pressure_space | 481.5 [468.1, 497.3] | +5.0 [-4.2, +17.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| gn_surge_signalized | actuated | 508.0 [496.9, 518.8] | +0.0 [+0.0, +0.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| gn_surge_signalized | best_baseline | 508.0 [497.0, 518.5] | – | 0.00 [0.00, 0.00] | – |
| gn_surge_signalized | fixed_time | 769.6 [743.2, 794.4] | +261.6 [+243.4, +279.2] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| gn_surge_signalized | gat_s0 | 589.7 [574.7, 606.1] | +81.7 [+73.6, +89.8] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| gn_surge_signalized | ippo_s0 | 637.3 [619.2, 655.9] | +129.3 [+117.8, +142.6] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| gn_surge_signalized | mappo_s0 | 535.8 [522.8, 550.2] | +27.8 [+19.4, +36.7] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| gn_surge_signalized | max_pressure | 584.0 [549.0, 632.4] | +76.0 [+38.1, +127.9] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| gn_surge_signalized | max_pressure_space | 597.4 [568.7, 637.8] | +89.4 [+65.4, +123.3] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | actuated | 509.3 [498.1, 520.6] | +0.0 [+0.0, +0.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | best_baseline | 509.3 [498.2, 520.4] | – | 0.00 [0.00, 0.00] | – |
| ALL | fixed_time | 795.2 [752.3, 838.4] | +286.0 [+252.9, +319.0] | 0.33 [0.17, 0.50] | +0.33 [+0.17, +0.50] |
| ALL | gat_s0 | 603.3 [566.2, 640.6] | +94.0 [+67.0, +121.2] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | ippo_s0 | 653.6 [607.8, 699.6] | +144.4 [+108.4, +180.7] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | mappo_s0 | 547.5 [523.0, 571.8] | +38.2 [+24.0, +53.6] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | max_pressure | 603.0 [564.1, 646.2] | +93.7 [+61.7, +131.3] | 0.07 [0.00, 0.17] | +0.07 [+0.00, +0.17] |
| ALL | max_pressure_space | 630.2 [576.5, 687.7] | +120.9 [+77.8, +167.2] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |

## Secondary metrics (means)

| Scenario | Controller | Waiting (s) | Worst waiting (s) | Queue (veh) | Stops/veh | Arrived (veh) | CO2 (kg) | Fuel (kg) | Emergency veh. time (s) | Decision latency (ms) |
|---|---|---|---|---|---|---|---|---|---|---|
| gn_high_signalized | actuated | 93.5 | 573 | 48.7 | 2.91 | 2981 | 3622 | 1170 | – | 0.337 |
| gn_high_signalized | best_baseline | 93.5 | 573 | 48.7 | 2.91 | 2981 | 3622 | 1170 | – | 0.337 |
| gn_high_signalized | fixed_time | 438.8 | 4768 | 159.0 | 6.54 | 2964 | 5044 | 1630 | – | 0.015 |
| gn_high_signalized | gat_s0 | 232.7 | 2477 | 105.2 | 13.96 | 2981 | 4445 | 1436 | – | 4.074 |
| gn_high_signalized | ippo_s0 | 298.9 | 2879 | 132.1 | 16.98 | 2981 | 4784 | 1546 | – | 3.344 |
| gn_high_signalized | mappo_s0 | 148.0 | 1608 | 72.1 | 8.79 | 2981 | 4021 | 1299 | – | 3.475 |
| gn_high_signalized | max_pressure | 241.0 | 4012 | 90.5 | 7.08 | 2968 | 4216 | 1362 | – | 0.243 |
| gn_high_signalized | max_pressure_space | 302.5 | 3588 | 113.9 | 11.39 | 2981 | 4537 | 1466 | – | 0.342 |
| gn_normal_signalized | actuated | 54.6 | 262 | 19.1 | 2.36 | 1990 | 2245 | 725 | – | 0.341 |
| gn_normal_signalized | best_baseline | 54.6 | 262 | 19.1 | 2.36 | 1990 | 2245 | 725 | – | 0.341 |
| gn_normal_signalized | fixed_time | 226.3 | 2455 | 71.7 | 3.46 | 1990 | 2754 | 890 | – | 0.015 |
| gn_normal_signalized | gat_s0 | 59.1 | 319 | 20.6 | 2.99 | 1990 | 2278 | 736 | – | 3.958 |
| gn_normal_signalized | ippo_s0 | 71.1 | 452 | 24.8 | 3.94 | 1990 | 2342 | 756 | – | 3.501 |
| gn_normal_signalized | mappo_s0 | 50.2 | 276 | 17.7 | 2.59 | 1990 | 2241 | 724 | – | 3.449 |
| gn_normal_signalized | max_pressure | 78.2 | 3457 | 27.3 | 2.49 | 1990 | 2314 | 747 | – | 0.253 |
| gn_normal_signalized | max_pressure_space | 58.2 | 2368 | 20.3 | 2.62 | 1990 | 2265 | 732 | – | 0.308 |
| gn_surge_signalized | actuated | 73.2 | 471 | 29.4 | 2.65 | 2309 | 2693 | 870 | – | 0.342 |
| gn_surge_signalized | best_baseline | 73.2 | 471 | 29.4 | 2.65 | 2309 | 2693 | 870 | – | 0.342 |
| gn_surge_signalized | fixed_time | 301.2 | 3000 | 105.1 | 4.67 | 2309 | 3484 | 1126 | – | 0.015 |
| gn_surge_signalized | gat_s0 | 121.9 | 1359 | 47.9 | 7.82 | 2309 | 2968 | 959 | – | 3.596 |
| gn_surge_signalized | ippo_s0 | 160.9 | 1734 | 61.8 | 9.91 | 2309 | 3129 | 1011 | – | 3.702 |
| gn_surge_signalized | mappo_s0 | 85.8 | 763 | 34.1 | 4.47 | 2309 | 2788 | 900 | – | 3.925 |
| gn_surge_signalized | max_pressure | 138.0 | 3061 | 44.6 | 3.61 | 2309 | 2868 | 927 | – | 0.248 |
| gn_surge_signalized | max_pressure_space | 135.4 | 2878 | 51.8 | 5.57 | 2309 | 2983 | 964 | – | 0.347 |
| ALL | actuated | 73.8 | 435 | 32.4 | 2.64 | 2427 | 2853 | 922 | – | 0.340 |
| ALL | best_baseline | 73.8 | 435 | 32.4 | 2.64 | 2427 | 2853 | 922 | – | 0.340 |
| ALL | fixed_time | 322.1 | 3408 | 111.9 | 4.89 | 2421 | 3761 | 1215 | – | 0.015 |
| ALL | gat_s0 | 137.9 | 1385 | 57.9 | 8.26 | 2427 | 3231 | 1044 | – | 3.876 |
| ALL | ippo_s0 | 177.0 | 1688 | 72.9 | 10.28 | 2427 | 3418 | 1104 | – | 3.515 |
| ALL | mappo_s0 | 94.7 | 883 | 41.3 | 5.28 | 2427 | 3017 | 974 | – | 3.616 |
| ALL | max_pressure | 152.4 | 3510 | 54.1 | 4.39 | 2422 | 3133 | 1012 | – | 0.248 |
| ALL | max_pressure_space | 165.4 | 2945 | 62.0 | 6.53 | 2427 | 3262 | 1054 | – | 0.332 |
