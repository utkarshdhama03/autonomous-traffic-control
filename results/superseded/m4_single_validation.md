> **Superseded.** The max-pressure numbers here come from before the bug fix or from the first rerun
> with an uncommitted working tree. Do not use them; the current comparison is `results/final/final.md`.

# Baseline comparison

Split: **validation**, seeds 10100–10119 (20 per scenario), git 0777bc32.
Means with 95% bootstrap CIs (10000 resamples). Δ = controller − fixed_time, paired by seed; negative Δ time = better.

## Primary metrics

| Scenario | Controller | Time in system (s) | Δ time vs ref (s) | Gridlock rate | Δ gridlock |
|---|---|---|---|---|---|
| single_normal | fixed_time | 44.4 [44.1, 44.6] | – | 0.00 [0.00, 0.00] | – |
| single_normal | fixed_time_untuned30 | 48.0 [47.7, 48.3] | +3.7 [+3.4, +4.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| single_normal | ippo | 43.2 [43.0, 43.4] | -1.1 [-1.3, -0.9] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| single_normal | max_pressure_untuned | 41.7 [41.6, 41.9] | -2.6 [-2.9, -2.3] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| single_normal | random | 45.4 [45.1, 45.7] | +1.1 [+0.7, +1.4] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | fixed_time | 44.4 [44.1, 44.6] | – | 0.00 [0.00, 0.00] | – |
| ALL | fixed_time_untuned30 | 48.0 [47.8, 48.3] | +3.7 [+3.4, +4.0] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | ippo | 43.2 [43.0, 43.4] | -1.1 [-1.3, -0.9] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | max_pressure_untuned | 41.7 [41.6, 41.9] | -2.6 [-2.9, -2.3] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| ALL | random | 45.4 [45.1, 45.7] | +1.1 [+0.7, +1.4] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |

## Secondary metrics (means)

| Scenario | Controller | Waiting (s) | Worst waiting (s) | Queue (veh) | Stops/veh | Arrived (veh) | CO2 (kg) | Fuel (kg) | Emergency veh. time (s) | Decision latency (ms) |
|---|---|---|---|---|---|---|---|---|---|---|
| single_normal | fixed_time | 8.0 | 71 | 2.7 | 0.78 | 1396 | 156 | 51 | – | 0.007 |
| single_normal | fixed_time_untuned30 | 11.6 | 60 | 4.1 | 0.73 | 1396 | 163 | 53 | – | 0.009 |
| single_normal | ippo | 6.9 | 52 | 2.3 | 0.78 | 1396 | 154 | 50 | – | 2.260 |
| single_normal | max_pressure_untuned | 5.9 | 45 | 2.0 | 0.67 | 1396 | 150 | 48 | – | 0.063 |
| single_normal | random | 9.0 | 80 | 3.1 | 0.77 | 1396 | 158 | 51 | – | 0.043 |
| ALL | fixed_time | 8.0 | 71 | 2.7 | 0.78 | 1396 | 156 | 51 | – | 0.007 |
| ALL | fixed_time_untuned30 | 11.6 | 60 | 4.1 | 0.73 | 1396 | 163 | 53 | – | 0.009 |
| ALL | ippo | 6.9 | 52 | 2.3 | 0.78 | 1396 | 154 | 50 | – | 2.260 |
| ALL | max_pressure_untuned | 5.9 | 45 | 2.0 | 0.67 | 1396 | 150 | 48 | – | 0.063 |
| ALL | random | 9.0 | 80 | 3.1 | 0.77 | 1396 | 158 | 51 | – | 0.043 |
