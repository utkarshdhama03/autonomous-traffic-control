> **Superseded.** The max-pressure numbers here come from before the bug fix or from the first rerun
> with an uncommitted working tree. Do not use them; the current comparison is `results/final/final.md`. On 4-phase networks all controllers also had the detector bug (docs/DECISIONS.md).

# Baseline comparison

Split: **validation**, seeds 10100–10119 (20 per scenario), git 032b3c6e (dirty).
Means with 95% bootstrap CIs (10000 resamples). Δ = controller − actuated, paired by seed; negative Δ time = better.

## Primary metrics

| Scenario | Controller | Time in system (s) | Δ time vs ref (s) | Gridlock rate | Δ gridlock |
|---|---|---|---|---|---|
| single4p_high | actuated | 48.4 [47.9, 48.9] | – | 0.00 [0.00, 0.00] | – |
| single4p_high | fixed_time | 68.7 [68.0, 69.5] | +20.3 [+19.5, +21.2] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| single4p_high | ippo | 48.8 [48.3, 49.4] | +0.5 [+0.0, +0.9] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| single4p_high | ippo_vn | 48.8 [48.3, 49.3] | +0.4 [+0.0, +0.7] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| single4p_high | max_pressure | 90.9 [85.4, 97.2] | +42.5 [+37.1, +48.6] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| single4p_high | random | 179.4 [159.3, 201.2] | +131.0 [+111.2, +152.9] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | actuated | 48.4 [47.9, 48.9] | – | 0.00 [0.00, 0.00] | – |
| ALL | fixed_time | 68.7 [68.0, 69.5] | +20.3 [+19.5, +21.2] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | ippo | 48.8 [48.3, 49.4] | +0.5 [+0.0, +0.9] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | ippo_vn | 48.8 [48.2, 49.3] | +0.4 [+0.0, +0.7] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | max_pressure | 90.9 [85.4, 97.2] | +42.5 [+37.1, +48.6] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | random | 179.4 [159.7, 201.4] | +131.0 [+110.9, +153.4] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |

## Secondary metrics (means)

| Scenario | Controller | Waiting (s) | Worst waiting (s) | Queue (veh) | Stops/veh | Arrived (veh) | CO2 (kg) | Fuel (kg) | Emergency veh. time (s) | Decision latency (ms) |
|---|---|---|---|---|---|---|---|---|---|---|
| single4p_high | actuated | 10.8 | 87 | 4.0 | 0.88 | 1998 | 237 | 77 | – | 0.026 |
| single4p_high | fixed_time | 29.1 | 118 | 11.7 | 1.04 | 1998 | 301 | 97 | – | 0.005 |
| single4p_high | ippo | 10.7 | 94 | 4.0 | 0.98 | 1998 | 239 | 77 | – | 1.521 |
| single4p_high | ippo_vn | 10.8 | 98 | 4.0 | 0.96 | 1998 | 239 | 77 | – | 1.579 |
| single4p_high | max_pressure | 45.7 | 233 | 19.8 | 1.68 | 1998 | 370 | 120 | – | 0.042 |
| single4p_high | random | 118.8 | 476 | 48.3 | 2.98 | 1998 | 605 | 196 | – | 0.033 |
| ALL | actuated | 10.8 | 87 | 4.0 | 0.88 | 1998 | 237 | 77 | – | 0.026 |
| ALL | fixed_time | 29.1 | 118 | 11.7 | 1.04 | 1998 | 301 | 97 | – | 0.005 |
| ALL | ippo | 10.7 | 94 | 4.0 | 0.98 | 1998 | 239 | 77 | – | 1.521 |
| ALL | ippo_vn | 10.8 | 98 | 4.0 | 0.96 | 1998 | 239 | 77 | – | 1.579 |
| ALL | max_pressure | 45.7 | 233 | 19.8 | 1.68 | 1998 | 370 | 120 | – | 0.042 |
| ALL | random | 118.8 | 476 | 48.3 | 2.98 | 1998 | 605 | 196 | – | 0.033 |
