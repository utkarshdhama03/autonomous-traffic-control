# Baseline comparison

Split: **train**, seeds 4500–4500 (1 per scenario), git 3e7326d9 (dirty).
Means with 95% bootstrap CIs (10000 resamples). Δ = controller − actuated, paired by seed; negative Δ time = better.

## Primary metrics

| Scenario | Controller | Time in system (s) | Δ time vs ref (s) | Gridlock rate | Δ gridlock |
|---|---|---|---|---|---|
| heldout_grid6x6_normal | actuated | 172.3 [172.3, 172.3] | – | 0.00 [0.00, 0.00] | – |
| heldout_grid6x6_rush | actuated | 253.9 [253.9, 253.9] | – | 0.00 [0.00, 0.00] | – |
| heldout_grid6x6_surge | actuated | 191.6 [191.6, 191.6] | – | 0.00 [0.00, 0.00] | – |
| heldout_irr46_normal | actuated | 2003.3 [2003.3, 2003.3] | – | 1.00 [1.00, 1.00] | – |
| heldout_irr46_rush | actuated | 2465.3 [2465.3, 2465.3] | – | 1.00 [1.00, 1.00] | – |
| heldout_irr46_surge | actuated | 2563.1 [2563.1, 2563.1] | – | 1.00 [1.00, 1.00] | – |
| ALL | actuated | 1274.9 [497.5, 2118.9] | – | 0.50 [0.17, 0.83] | – |

## Secondary metrics (means)

| Scenario | Controller | Waiting (s) | Worst waiting (s) | Queue (veh) | Stops/veh | Arrived (veh) | CO2 (kg) | Fuel (kg) | Emergency veh. time (s) | Decision latency (ms) |
|---|---|---|---|---|---|---|---|---|---|---|
| heldout_grid6x6_normal | actuated | 42.3 | 186 | 54.8 | 3.06 | 6568 | 2896 | 936 | – | 0.320 |
| heldout_grid6x6_rush | actuated | 89.8 | 572 | 165.7 | 4.66 | 8901 | 5309 | 1717 | – | 0.391 |
| heldout_grid6x6_surge | actuated | 56.0 | 376 | 83.3 | 3.54 | 7750 | 3683 | 1191 | – | 0.355 |
| heldout_irr46_normal | actuated | 1883.3 | 6865 | 385.6 | 6.95 | 2235 | 5533 | 1791 | – | 0.212 |
| heldout_irr46_rush | actuated | 2362.2 | 7013 | 349.3 | 5.99 | 2615 | 5323 | 1722 | – | 0.206 |
| heldout_irr46_surge | actuated | 2467.9 | 6998 | 543.2 | 5.88 | 2150 | 7317 | 2368 | – | 0.150 |
| ALL | actuated | 1150.3 | 3668 | 263.6 | 5.01 | 5036 | 5010 | 1621 | – | 0.272 |
