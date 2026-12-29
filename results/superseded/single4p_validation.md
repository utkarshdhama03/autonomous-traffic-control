> **Superseded.** The max-pressure numbers here come from before the bug fix or from the first rerun
> with an uncommitted working tree. Do not use them; the current comparison is `results/final/final.md`. On 4-phase networks all controllers also had the detector bug (docs/DECISIONS.md).

# Baseline comparison

Split: **validation**, seeds 10100–10119 (20 per scenario), git 4949e7b9 (dirty).
Means with 95% bootstrap CIs (10000 resamples). Δ = controller − actuated, paired by seed; negative Δ time = better.

## Primary metrics

| Scenario | Controller | Time in system (s) | Δ time vs ref (s) | Gridlock rate | Δ gridlock |
|---|---|---|---|---|---|
| single4p_high | actuated | 48.4 [47.9, 48.9] | – | 0.00 [0.00, 0.00] | – |
| single4p_high | fixed_time | 68.7 [68.0, 69.5] | +20.3 [+19.5, +21.2] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| single4p_high | ippo | 48.8 [48.3, 49.4] | +0.5 [+0.0, +0.9] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| single4p_high | max_pressure | 48.8 [48.2, 49.3] | +0.4 [-0.0, +0.8] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| single4p_high | random | 179.4 [159.6, 201.0] | +131.0 [+111.0, +153.5] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | actuated | 48.4 [47.9, 48.9] | – | 0.00 [0.00, 0.00] | – |
| ALL | fixed_time | 68.7 [68.0, 69.5] | +20.3 [+19.5, +21.2] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | ippo | 48.8 [48.3, 49.4] | +0.5 [+0.0, +0.9] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | max_pressure | 48.8 [48.2, 49.3] | +0.4 [-0.0, +0.8] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | random | 179.4 [159.4, 200.9] | +131.0 [+110.8, +153.1] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |

## Secondary metrics (means)

| Scenario | Controller | Waiting (s) | Worst waiting (s) | Queue (veh) | Stops/veh | Arrived (veh) | CO2 (kg) | Fuel (kg) | Emergency veh. time (s) | Decision latency (ms) |
|---|---|---|---|---|---|---|---|---|---|---|
| single4p_high | actuated | 10.8 | 87 | 4.0 | 0.88 | 1998 | 237 | 77 | – | 0.016 |
| single4p_high | fixed_time | 29.1 | 118 | 11.7 | 1.04 | 1998 | 301 | 97 | – | 0.003 |
| single4p_high | ippo | 10.7 | 94 | 4.0 | 0.98 | 1998 | 239 | 77 | – | 0.892 |
| single4p_high | max_pressure | 10.6 | 94 | 4.0 | 0.97 | 1998 | 239 | 77 | – | 0.028 |
| single4p_high | random | 118.8 | 476 | 48.3 | 2.98 | 1998 | 605 | 196 | – | 0.022 |
| ALL | actuated | 10.8 | 87 | 4.0 | 0.88 | 1998 | 237 | 77 | – | 0.016 |
| ALL | fixed_time | 29.1 | 118 | 11.7 | 1.04 | 1998 | 301 | 97 | – | 0.003 |
| ALL | ippo | 10.7 | 94 | 4.0 | 0.98 | 1998 | 239 | 77 | – | 0.892 |
| ALL | max_pressure | 10.6 | 94 | 4.0 | 0.97 | 1998 | 239 | 77 | – | 0.028 |
| ALL | random | 118.8 | 476 | 48.3 | 2.98 | 1998 | 605 | 196 | – | 0.022 |
