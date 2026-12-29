# Autonomous traffic signal control

Traffic lights in a simulation (SUMO), controlled by trained neural networks and by conventional
controllers, compared under the same conditions. One safety layer sits between every controller and
the lights. A dashboard shows a run live on a real map of Greater Noida, India.

**This is a simulation.** Traffic amounts are provisional, not measured delays. Nothing here has
been tested on a street.

**Result in short: the neural networks do not reliably beat a well-tuned conventional controller.**

- On the 6x6 grid, a larger version of the training grids, they are about as good. MAPPO is slightly
  faster than the best conventional controller at rush hour and surge (3 to 6 seconds per vehicle),
  graph attention at surge only. At rush hour IPPO and graph attention are slower.
- On Greater Noida, the only truly different road layout, they lose under heavy traffic. At rush hour
  they need 90 to 273 seconds more per vehicle than actuated control. Only MAPPO in normal traffic is
  faster, by 3.5 seconds.
- Plain actuated control is the strongest choice overall on Greater Noida.

![Live page: the Greater Noida road with signals, vehicles and one selected junction](docs/screenshots/live.png)

## Start the dashboard

Windows, with [uv](https://docs.astral.sh/uv/) and [Node.js](https://nodejs.org/) installed. In
PowerShell, in this folder:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

The first start installs everything and takes several minutes. The page opens at
<http://127.0.0.1:8000> and is reachable only from this computer. With Docker instead:

```powershell
docker build -t atcs .
docker run --rm -p 127.0.0.1:8000:8000 atcs
```

A 15-minute guided test is in [docs/TESTING.md](docs/TESTING.md).

The dashboard uses plain names; this README and the result files use the technical ones:

| Dashboard | Technical name |
|---|---|
| Fixed timer | fixed-time |
| Sensor-based | actuated |
| Queue balancing | max-pressure |
| AI: independent | IPPO |
| AI: team-trained | MAPPO |
| AI: neighbour-aware | graph attention (`gat`) |
| Average trip time | time in system |
| Traffic pattern | seed |

## Results

Each controller ran the same ten test runs per scenario, once, after all settings were fixed. The table
shows the time in system per vehicle compared with the **best conventional controller of that scenario**, in
seconds, with 95 % intervals. Negative is faster. If the interval includes zero, there is no clear
difference.

| Scenario | Best conventional controller | IPPO | MAPPO | Graph attention |
|---|---|---|---|---|
| 6x6 grid, normal | max-pressure, 156.7 s | -0.3 [-1.0, +0.6] no clear difference | -0.5 [-1.1, +0.1] no clear difference | +0.1 [-0.5, +0.8] no clear difference |
| 6x6 grid, rush hour | actuated, 223.8 s | +46.4 [+38.8, +55.0] worse | -6.0 [-8.8, -3.3] **better** | +12.7 [+9.3, +16.3] worse |
| 6x6 grid, surge | max-pressure, 171.3 s | -1.4 [-3.1, +0.3] no clear difference | -2.7 [-3.9, -1.5] **better** | -2.3 [-3.7, -1.0] **better** |
| Greater Noida, normal | actuated, 476.4 s | +30.8 [+18.1, +46.1] worse | -3.5 [-6.0, -0.6] **better** | +9.3 [+3.4, +16.4] worse |
| Greater Noida, rush hour | actuated, 543.4 s | +273.0 [+261.1, +284.2] worse | +90.3 [+78.1, +102.8] worse | +191.1 [+178.4, +207.3] worse |
| Greater Noida, surge | actuated, 508.0 s | +129.3 [+117.8, +142.6] worse | +27.8 [+19.2, +36.8] worse | +81.7 [+73.4, +89.8] worse |

![Results page: AI compared with the best conventional controller on Greater Noida](docs/screenshots/results.png)

Average time in system per vehicle, in seconds, for every controller:

| Scenario | Fixed-time | Actuated | Max-pressure | Max-pressure, space check | IPPO | MAPPO | Graph attention |
|---|---|---|---|---|---|---|---|
| 6x6 grid, normal | 340.6 | 166.0 | 156.7 | 158.3 | 156.4 | 156.2 | 156.8 |
| 6x6 grid, rush hour | 757.9 | 223.8 | 280.9 (1 of 10 not cleared) | 246.9 | 270.2 (1 of 10 not cleared) | 217.8 | 236.5 |
| 6x6 grid, surge | 382.3 | 178.7 | 171.3 | 172.0 | 169.9 | 168.5 | 169.0 |
| Greater Noida, normal | 666.5 | 476.4 | 502.2 | 481.5 | 507.2 | 472.9 | 485.8 |
| Greater Noida, rush hour | 949.6 (10 of 10 not cleared) | 543.4 | 722.9 (2 of 10 not cleared) | 811.6 | 816.4 | 633.7 | 734.5 |
| Greater Noida, surge | 769.6 | 508.0 | 584.0 | 597.4 | 637.3 | 535.8 | 589.7 |

"Not cleared" means that vehicles were still on the road when the run ended: after two hours, or on the grid
also when no vehicle had arrived for five minutes. For fixed-time on Greater Noida at rush hour these are 2 to
34 late vehicles, so it is very slow rather than frozen.

One training seed per type: **this table does not show which type of network is best.** It shows how
these three trained networks did. All numbers and plots:
[results/final/final.md](results/final/final.md).

![Greater Noida: learned minus best conventional](results/final/test_greater_noida.png)

### Other checks (validation traffic)

- **Did training work?** Yes. On the 4x4 training grid all three networks are clearly faster than their own
  untrained start and than tuned fixed-time, with 131 to 144 seconds per vehicle against 355
  ([results/policy_check.md](results/policy_check.md)). Actuated needs 160 there, but it was
  tuned before the detector fix, so that gap is not a fair comparison. IPPO failed to clear one of its 50
  runs, actuated none. Untrained IPPO and MAPPO have identical rows because their decision part starts
  with the same weights; they differ only in the part used during training.
- **Emergency priority** shortens the trips of emergency vehicles by 31 seconds with actuated control and
  22 seconds with IPPO, and costs all vehicles about one second on average
  ([results/ablation_emergency.md](results/ablation_emergency.md)). One scenario, ten runs.
- **Continuous learning:** a deliberately worse network was rejected and the active one stayed in control
  ([results/continual_check.json](results/continual_check.json)). No network was improved this way.
- **Forecast:** a small network predicts how full each road will be in 5, 10 and 15 minutes. On the training
  networks it is more accurate than both simple methods (nothing changes; average of earlier runs). On
  Greater Noida its average error is slightly **larger** than assuming that nothing changes, clearly so at
  10 and 15 minutes; on roads at least 30 % full it is smaller, without an interval to back that up
  ([results/forecast/forecast.md](results/forecast/forecast.md)). The dashboard shows it for information only.

## How it works

```
controller (fixed-time, actuated, max-pressure or neural network)
        |  asks for a green phase every 5 s
manual hold > emergency vehicle > controller
        |
safety layer: minimum green 10 s, yellow 3 s, all red, maximum green 60 s, no conflicting greens
        |
SUMO simulation
```

- **What a controller sees:** for every movement, the queue, the approaching vehicles, the wait of the
  first vehicle and how full the next road is, up to 100 m before the stop line. The same for all
  controllers. A vehicle's next turn is assumed to be known.
- **Conventional controllers:** fixed-time (Webster plans), actuated (extends green while vehicles
  arrive), max-pressure, and max-pressure that checks for space on the next road. Each is tuned on
  validation traffic for every network.
- **Neural networks:** one shared network for all junctions, whatever their number of phases, trained
  with PPO. IPPO uses local information only. MAPPO adds a training-time critic that sees the whole
  network. The graph attention type also looks at neighbouring junctions.
- **Reward:** shorter queues and fewer full roads ahead, at the junction and, in part, at its neighbours.
- **Main measure:** time in system, averaged over every scheduled vehicle, including those that could
  not enter or did not arrive. Vehicles that never arrive are charged up to the two-hour limit.
- **Traffic seeds:** training 0-9999, validation 10000-19999 (tuning), test 20000 and above. The final
  test used 20000-20009 once. The dashboard uses training seeds only.

Details: [docs/DESIGN.md](docs/DESIGN.md). Every choice and its reason:
[docs/DECISIONS.md](docs/DECISIONS.md).

## Greater Noida

About 11 km of main roads from OpenStreetMap, from Surajpur through Pari Chowk to the Honda factory
area, in two versions: **as today** (roundabouts, no signals) and **with signals**, a what-if version
in which nine junctions become signalled crossroads. The networks were never trained on this map.
Differences between the two versions come from the changed junctions, not from the AI.

The demand is limited by what the simulated roads carry: 2000 vehicles per hour in total, the highest
tested level at which every run of today's version cleared (`results/greater_noida/base_scan.md`).
That is **below the published count** for the Pari Chowk to Alpha road (3598-3732 vehicles per hour,
which we read as the total of both directions). The simulated limit is the entry to the Pari Chowk
roundabout. Driver behaviour was not changed to reach the count.

## Limitations

- **One training seed per type.** The types cannot be ranked against each other.
- **Ten test seeds.** Small differences stay undecided.
- **18 comparisons without a correction for their number.** The wins are 2 to 6 seconds, so a single
  "better" is weak evidence.
- **The 6x6 grid is a larger version of the training grids**, so it only tests scaling. Greater Noida
  is the only test on a truly different road layout.
- A random irregular network was planned as the held-out network. It was dropped before testing
  because it locked up by itself, without any learned controller (`results/heldout_check.md`).
- The best baseline of each scenario is picked on the same test runs, which favours the baselines.
- Rush hour differs: on the 6x6 grid a peak in one main direction, on Greater Noida steady traffic at
  1.5 times the normal level.
- Greater Noida demand, turning shares and roundabout speeds are assumptions.
- The knowledge of each vehicle's next turn is better than what most real detectors give.

### Not tested

- Several training seeds per type (the full training below).
- Whether the neighbour part of the reward helps.
- Forecasts as input to a controller. No controller uses forecasts.
- Irregular synthetic networks, the 4x4 grid scenarios and Greater Noida at low and double demand, on
  test traffic. Greater Noida as today, on test traffic.
- A complete continuous-learning round. Only the check that rejects a worse network was tested.

### Bugs found on the way

Two bugs that changed results were found before the final test. Results from before the fixes are
superseded and not shown here; the old files are in `results/superseded/`.

- **Max-pressure** counted vehicles that had just been released as a queue downstream.
- **Detectors** saw only the last few metres where a turn lane begins just before the signal. All
  neural networks were trained again after this fix, and the baselines tuned again for both test networks.

One bug was found after the final test and does not affect it, so nothing was run again:

- **Dashboard:** the first time a generated network was opened, two threads built the same file at once and
  the map could stay empty. Evaluation runs build every network once, before the parallel runs start.

## Reproduce

```powershell
uv sync --frozen
uv run atcs doctor                 # checks SUMO and the GPU
uv run pytest -q                   # tests, several minutes
uv run atcs report                 # rebuilds results/final/final.md from the stored episodes
```

The runs behind the results, about 5 hours 40 minutes on a laptop (Intel i5-13420H, RTX 3050):

```powershell
uv run atcs train configs/train/pilot_ippo.yaml --name final_ippo      # same for gat, mappo
uv run atcs tune --seeds 2 --out results/tuning_grid6x6 --scenarios configs/scenarios/heldout/grid6x6_normal.yaml configs/scenarios/heldout/grid6x6_rush.yaml configs/scenarios/heldout/grid6x6_surge.yaml
uv run atcs tune --seeds 2 --out results/tuning_greater_noida --scenarios configs/scenarios/greater_noida/normal_signalized.yaml configs/scenarios/greater_noida/high_signalized.yaml configs/scenarios/greater_noida/surge_signalized.yaml
uv run atcs evaluate configs/eval/test_grid6x6.yaml --allow-test
uv run atcs evaluate configs/eval/test_greater_noida.yaml --allow-test
```

### Optional: full training

Not run. Three training seeds for each type, then a test on **new** test seeds (20100-20109), because
20000-20009 are used up. It takes far longer than one night on a laptop. Both scripts run in the
background and continue where they stopped when started again:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\tune_all.ps1 -Dir .     # 1. tune the baselines; wait for runs\tune.log.end
powershell -ExecutionPolicy Bypass -File scripts\full_training.ps1       # 2. nine trainings, validation, test, report
```

## Commit ids and tags in the results

The result files and [docs/DECISIONS.md](docs/DECISIONS.md) name commits and tags of the development history. That
history is not part of this repository, which starts with the finished version.

## Data

Map data © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright). The networks
in `data/networks/greater_noida/` are derived from it and under the same licence. The code is under the [MIT licence](LICENSE).
