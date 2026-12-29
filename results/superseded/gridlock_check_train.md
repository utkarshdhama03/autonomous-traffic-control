> **Superseded.** The max-pressure numbers here come from before the bug fix or from the first rerun
> with an uncommitted working tree. Do not use them; the current comparison is `results/final/final.md`. On 4-phase networks all controllers also had the detector bug (docs/DECISIONS.md).

# Baseline comparison

Split: **train**, seeds 0–4 (5 per scenario), git 47740ef6 (dirty).
Means with 95% bootstrap CIs (10000 resamples). Δ = controller − fixed_time_untuned30, paired by seed; negative Δ time = better.

## Primary metrics

| Scenario | Controller | Time in system (s) | Δ time vs ref (s) | Gridlock rate | Δ gridlock |
|---|---|---|---|---|---|
| grid2p_4500 | fixed_time_untuned30 | 143.4 [143.0, 143.9] | – | 0.00 [0.00, 0.00] | – |
| grid2p_4500 | max_pressure | 120.8 [120.4, 121.3] | -22.6 [-22.7, -22.5] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| grid2p_5000 | fixed_time_untuned30 | 147.0 [145.7, 148.3] | – | 0.00 [0.00, 0.00] | – |
| grid2p_5000 | max_pressure | 124.5 [123.9, 125.1] | -22.4 [-23.6, -21.3] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| grid2p_5500 | fixed_time_untuned30 | 150.8 [150.1, 151.7] | – | 0.00 [0.00, 0.00] | – |
| grid2p_5500 | max_pressure | 129.1 [128.3, 130.0] | -21.7 [-22.1, -21.1] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| grid2p_6000 | fixed_time_untuned30 | 156.5 [155.4, 157.5] | – | 0.00 [0.00, 0.00] | – |
| grid2p_6000 | max_pressure | 134.5 [133.7, 135.2] | -22.0 [-23.2, -20.6] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| grid4p_4500 | fixed_time_untuned30 | 260.5 [259.4, 261.6] | – | 0.00 [0.00, 0.00] | – |
| grid4p_4500 | max_pressure | 125.4 [125.1, 125.8] | -135.1 [-135.8, -134.2] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| grid4p_5000 | fixed_time_untuned30 | 272.5 [271.1, 274.5] | – | 0.00 [0.00, 0.00] | – |
| grid4p_5000 | max_pressure | 129.1 [128.8, 129.7] | -143.4 [-144.9, -142.2] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| grid4p_5500 | fixed_time_untuned30 | 288.9 [284.9, 292.9] | – | 0.00 [0.00, 0.00] | – |
| grid4p_5500 | max_pressure | 134.4 [133.2, 135.9] | -154.4 [-158.4, -150.7] | 0.00 [0.00, 0.00] | +0.00 [+0.00, +0.00] |
| grid4p_6000 | fixed_time_untuned30 | 323.1 [318.5, 327.7] | – | 0.00 [0.00, 0.00] | – |
| grid4p_6000 | max_pressure | 302.1 [139.8, 621.5] | -21.0 [-185.9, +301.4] | 0.20 [0.00, 0.60] | +0.20 [+0.00, +0.60] |
| ALL | fixed_time_untuned30 | 217.8 [196.0, 239.2] | – | 0.00 [0.00, 0.00] | – |
| ALL | max_pressure | 150.0 [128.3, 191.6] | -67.8 [-101.3, -23.2] | 0.03 [0.00, 0.07] | +0.03 [+0.00, +0.07] |

## Secondary metrics (means)

| Scenario | Controller | Waiting (s) | Worst waiting (s) | Queue (veh) | Stops/veh | Arrived (veh) | CO2 (kg) | Fuel (kg) | Emergency veh. time (s) | Decision latency (ms) |
|---|---|---|---|---|---|---|---|---|---|---|
| grid2p_4500 | fixed_time_untuned30 | 45.2 | 188 | 50.6 | 2.62 | 4488 | – | – | – | 0.014 |
| grid2p_4500 | max_pressure | 23.2 | 125 | 25.6 | 2.60 | 4488 | – | – | – | 0.208 |
| grid2p_5000 | fixed_time_untuned30 | 47.1 | 225 | 58.3 | 2.76 | 5006 | – | – | – | 0.014 |
| grid2p_5000 | max_pressure | 25.4 | 136 | 31.2 | 2.76 | 5006 | – | – | – | 0.207 |
| grid2p_5500 | fixed_time_untuned30 | 49.4 | 227 | 67.1 | 2.91 | 5505 | – | – | – | 0.014 |
| grid2p_5500 | max_pressure | 28.3 | 165 | 38.3 | 3.00 | 5505 | – | – | – | 0.201 |
| grid2p_6000 | fixed_time_untuned30 | 53.0 | 256 | 78.1 | 3.09 | 6004 | – | – | – | 0.015 |
| grid2p_6000 | max_pressure | 31.5 | 181 | 46.2 | 3.25 | 6004 | – | – | – | 0.221 |
| grid4p_4500 | fixed_time_untuned30 | 154.8 | 484 | 126.7 | 3.31 | 4488 | – | – | – | 0.016 |
| grid4p_4500 | max_pressure | 27.1 | 117 | 25.2 | 2.89 | 4488 | – | – | – | 0.227 |
| grid4p_5000 | fixed_time_untuned30 | 163.1 | 519 | 151.8 | 3.52 | 5006 | – | – | – | 0.017 |
| grid4p_5000 | max_pressure | 29.4 | 140 | 29.5 | 3.04 | 5006 | – | – | – | 0.244 |
| grid4p_5500 | fixed_time_untuned30 | 174.8 | 573 | 180.8 | 3.81 | 5505 | – | – | – | 0.018 |
| grid4p_5500 | max_pressure | 33.0 | 167 | 35.6 | 3.24 | 5505 | – | – | – | 0.250 |
| grid4p_6000 | fixed_time_untuned30 | 200.9 | 822 | 229.4 | 4.27 | 6004 | – | – | – | 0.019 |
| grid4p_6000 | max_pressure | 190.6 | 1080 | 142.2 | 4.40 | 5950 | – | – | – | 0.209 |
| ALL | fixed_time_untuned30 | 111.0 | 412 | 117.9 | 3.29 | 5251 | – | – | – | 0.016 |
| ALL | max_pressure | 48.6 | 264 | 46.7 | 3.15 | 5244 | – | – | – | 0.221 |
