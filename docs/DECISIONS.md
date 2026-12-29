# Decisions

Choices the brief left open, deviations, and dependencies beyond the brief's stack.

## Left out on purpose

- **PostgreSQL, MLflow:** one user writing append-only run folders needs neither a database nor a
  tracking server. Run folders + Parquet + TensorBoard cover reproducibility and curves.
- **Stable-Baselines3:** no native multi-agent training and no shared centralized critic, which
  MAPPO needs.
- **sumo-rl:** we need our own safety shield, phase derivation and survivorship-safe metrics. Read
  for reference only.
- **Q-learning, DQN:** a table cannot hold this continuous, variable-size state space, and PPO
  extends directly to the IPPO/MAPPO/graph-attention variants compared here.

## Versions and platform

- **SUMO 1.29.0 for all four packages.** `eclipse-sumo`/`libsumo` 1.29.0.1 exist only as Linux
  wheels and `traci`/`sumolib` stop at 1.29.0, so 1.29.0 is the newest version available everywhere.
- **Python 3.13 only** (`requires-python = ">=3.13,<3.14"`), and uv resolves only for win32 and
  linux (`tool.uv.environments`): SUMO has no macOS wheels.
- **PyTorch 2.16.0:** Windows uses the `cu135` index (driver 621.01 reports CUDA 13.5); Linux/CI/Docker
  use the CPU index. Both indexes are `explicit` so nothing else is pulled from them.
- **pyarrow pinned to 23.x:** libsumo 1.29.0 bundles Arrow 23 and prints an incompatibility warning
  (and risks DLL clashes) when pyarrow 27 is loaded in the same process. With 23.0.1 the warning is gone.
- **pyarrow is imported before libsumo** (in `atcs/__init__.py`). On Windows libsumo ships its own
  `arrow.dll`/`parquet.dll`; if libsumo loads first, a later `pyarrow.parquet`/`pyarrow.dataset`
  import binds to SUMO's copies and fails with "procedure could not be found" (0xc0000139).
  Found by the test suite; regression test `tests/test_dll_order.py`.

## Extra dependencies (beyond section 4)

- **pyarrow, pandas:** writing/reading Parquet metrics required by the brief.
- **numpy:** array maths for observations and statistics.
- **pyyaml:** YAML parsing behind the Pydantic config models.
- **uvicorn:** ASGI server to run FastAPI.
- **tensorboard:** training curves (named in the brief).
- **hatchling:** build backend for the `src/` layout.
- **websockets:** uvicorn cannot serve WebSockets without it; the live page needs one.
- **@fontsource-variable/overpass (web):** the dashboard typeface, bundled so the page needs no
  internet access.
- **httpx (dev):** FastAPI's `TestClient` needs it for the API tests.

## Simulation and metrics (M1)

- **Step length 1 s; every controller decides every 5 s.** The same decision interval for all
  controllers keeps the comparison fair; the shield still runs every 1 s step.
- **Drain cap = 7200 s of total simulated time** (1 h demand + up to 1 h drain). The brief's
  "two simulated hours" is read as total time. Same for every controller.
- **Gridlock:** no demand-vehicle arrival for 300 s while demand vehicles are in the network or
  overdue for insertion, or not drained by the cap. The no-arrival clock is reset whenever the
  network is empty. On gridlock the run stops early and every unfinished vehicle is charged
  until the cap (7200 s), i.e. as if the jam had lasted, so stopping early cannot flatter a run.
- **Survivorship:** the vehicle table is built from the generated schedule, not from SUMO output.
  Never-inserted vehicles count with time in system = end − scheduled depart and that whole time
  as waiting. Mean time in system covers every scheduled vehicle.
- **Own trip generator instead of randomTrips.py:** non-homogeneous Poisson arrivals with
  time-varying OD side weights and an event zone. randomTrips cannot express time-varying
  directional demand; one seeded generator keeps every scenario reproducible.
- **Routing:** trips are routed by SUMO at insertion on free-flow travel times (no rerouting
  device), which is deterministic.
- **Boundary:** grids get dead-end approach roads (`--grid.attach-length`) so all 16 nodes of a
  4x4 grid are 4-way signals; trips go from one boundary dead-end to a different one. For networks
  without dead-ends, nodes on the convex hull are the boundary.
- **Event vehicles** (accident and construction barriers, id prefix `event_`) are excluded from
  demand metrics. The halting-vehicle queue metric includes a stopped barrier vehicle; this adds
  the same constant to every controller.
- **Construction** = a long stationary barrier occupying part of one lane (default 35 % of the
  edge) plus a lower speed limit on the edge. Closing a lane by permissions was rejected: vehicles
  whose turn needs that lane would deadlock without rerouting.
- **Bad weather** = lower accel/decel, longer reaction time (tau) and a lower speed factor in every
  vehicle type. SUMO's default car-following model ignores road friction, so no friction value is
  claimed.
- **Emergency vehicles** have no bluelight device: they obey our signals, so priority comes only
  from the deterministic emergency rule applied equally to every controller.
- **Emission classes:** HBEFA4 classes per vehicle type (validated by loading them in SUMO).
- **Benchmark output and small result files live in `results/` (committed); full run folders live
  in `runs/` (ignored by git).**

## Signals and shield (M2)

- **Foes come from the junction `<request foes response>` rows**, which include merging conflicts
  (two links entering the same edge). `lane.getInternalFoes` only reports geometric crossings,
  so it is not used as the reference. The mapping is tested against two independent SUMO
  numberings instead: `trafficlight.getControlledLinks` (signal index) and the junction's
  `intLanes` order (request index), on six network types including a joined signal whose two
  numberings differ for most links.
- **Phase derivation:** distinct states of the network's own programs with a green and no
  yellow, normalised to `G`/`g`/`r`. If two conflicting links were both `G`, the one that must
  yield would be demoted to `g`; this has not been needed on any network so far.
- **Links green in both the old and new phase keep their green through yellow and all-red.**
  Switching them to red would be green→red without yellow. All other links show yellow and
  then red, and no link gains green until `all_red` seconds after the last yellow.
- **The shield ranks above manual override and emergency priority** (brief's order), so a manual
  hold or an emergency request is still ended by max green when another phase has waiting
  vehicles, and every switch passes yellow, all-red and minimum green.
- **Max green rule:** after `max_green` the shield switches if any other phase has halting
  vehicles that the current phase does not serve, to the requested phase if one is requested,
  else to the phase with most such vehicles.
- **Yellow must be at least 1 s** (`ShieldSpec` validation). A property test found that
  `yellow = 0` lets green go straight to red; that configuration is now rejected rather than
  tolerated.
- **Emergency priority range is 200 m** to the stop line (SUMO `getNextTLS` distance), the same
  for every controller. Detector range for controllers remains 100 m.
- **Observations** come from one context subscription per junction (vehicles within 100 m of the
  stop line on incoming lanes and within the first 100 m of outgoing lanes). Lane capacity =
  observed length / 7.5 m. First-vehicle waiting time is divided by a fixed 120 s.
- **Network XML is parsed with the standard library.** Inputs are files we generate with
  netgenerate/netconvert; no untrusted XML is parsed.

## Controllers, scenarios and evaluation (M3)

- **Same path for every controller:** each runs inside `SignalLayer` with the same detector
  observations (100 m), 5 s decision interval, shield, emergency rule and metrics. No controller
  can call SUMO.
- **Fixed-time = Webster per scenario.** Movement flows come from calibration runs on the tuning
  seeds (vehicle routes do not depend on the controller). Saturation flow 1800 veh/h per protected
  lane, 900 per permissive lane; lost time = phases × (yellow + all-red); greens rounded up to the
  5 s decision grid and clamped to [min green, max green]; cycle capped at 180 s; no offsets
  (no coordination). The cycle multiplier (0.75–1.5) is tuned. Webster uses planning data (flows
  of the whole hour), which is how fixed-time plans are made in practice; it makes the reference
  stronger, not weaker.
- **Actuated** = gap-out/max-out in fixed phase order with phase skipping; "gap" = at most
  `gap_vehicles` moving vehicles within detector range on the green lanes at a 5 s decision.
- **Max-pressure** = Σ over a phase's links of (vehicles on the incoming lane within detector
  range − halting vehicles on the whole outgoing lane), per link (links sharing a lane count the
  lane once each per link, as in common per-movement implementations). Until review 3 the
  downstream term was "all vehicles on the first 100 m of the outgoing lane" — a bug, see
  "Baselines and claims". The downstream-space variant drops links
  whose outgoing lane is at least `space_threshold` full. Optional switching margin.
- **Tuning effort:** fixed-time 4 cycle multipliers (1.0, 1.5, 2.0, 3.0), actuated 12, max-pressure
  3, max-pressure-space 9, each on all 9 scenarios. Objective: mean over scenarios of mean time in
  system. One parameter set per controller for all scenarios. The first fixed-time grid
  (0.75–1.5) had its optimum at the edge (1.5), so it was extended; the optimum (2.0) is now
  interior. Webster's C0 is short here (Y ≈ 0.15–0.2 at 4500 veh/h) and the multiplier corrects it.
- **Reduced runs (30-minute rule):** the committed tuning used 1 validation seed (10000) and the
  committed M3 table uses 5 validation seeds (10100–10104). The full-size
  commands: `uv run atcs tune --seeds 3` and `uv run atcs evaluate configs/eval/baselines_validation.yaml`.
- **Seed separation:** tuning uses validation seeds from 10000 up; the M3 comparison uses
  validation seeds from 10100 up; test seeds (20000+) are refused unless `--allow-test`.
- **Scenario intensity:** base demand 4500 veh/h on the 4x4 grid; rushes peak at 1.6× with a
  3:1 directional bias; surge doubles demand for 10 min. Evidence for where congestion starts:
  `results/superseded/demand_sweep_train.md` (`uv run atcs evaluate configs/eval/demand_sweep_train.yaml`,
  train seeds 0–2, probe scenarios in `configs/scenarios/probe/`). In that sweep no controller
  gridlocked at uniform 4500–8000 veh/h, nor at 4500–6000 veh/h on a grid without approach roads;
  at 10000 veh/h all three controllers gridlocked in most runs.
- **Outside pilot figure dropped (review 3):** the brief's "max-pressure jammed 9 of 20 runs" did
  not reproduce with our shield (0/20 on the 2-phase grid, 1/20 on the 4-phase grid,
  `results/superseded/gridlock_check_train.md`) and is not used as motivation; only our own rates are.
- **Bootstrap:** 10 000 resamples, percentile intervals, fixed RNG seed, paired by
  (scenario, seed). The `ALL` row pools every scenario × seed pair.

## RL environment and PPO (M4)

- **The env drives the same `SignalLayer`** through an `ExternalController`; the learned policy
  passes override, emergency priority and the shield exactly like the baselines.
- **Invalid (masked) actions mean "keep the current phase"** so random sampling from the
  action space (PettingZoo API test) is safe. `action_mask` is int8 as Gymnasium requires.
- **Gridlock in training** terminates the episode with a terminal penalty = current reward
  continued until the cap, discounted with γ = 0.99. Drained = terminated; cap/horizon =
  truncated with value bootstrap.
- **Workers compute GAE** with a CPU copy of the policy; the learner updates on the pooled batch.
  Sampling uses a generator seeded by the episode seed, so a resumed run continues exactly
  (tested: 3 + 3 iterations = 6 iterations, identical weights).
- **Update device:** `results/bench_ppo.json` (50k samples, 4 epochs): CUDA 1.12 s vs CPU 2.55 s
  (hidden 64), 1.15 s vs 5.07 s (hidden 128), so training defaults to `device: auto` (CUDA).
- **Context features for M5** are already in the observation: neighbour summaries (max 8
  neighbours) and a network summary, computed from raw features; IPPO ignores them.
- **Checkpoints** are loaded with `torch.load(weights_only=True)`.
- **Trained policies used in results are copied to `results/policies/`** (run folders under
  `runs/` are not committed).
- **Single intersection Webster plan** (`results/tuning_single/`): the best multiplier (1.0) is at
  the grid's lower edge, but the cycle is already at its 30 s floor (C0 = 27 s), so lower values
  give the same plan.
- **Stress scenario** (`configs/scenarios/extra/stress.yaml`, added after M3): base 6000 veh/h with
  a 20-minute peak at 9600 veh/h. Webster plan calibrated on the same tuning seed (10000); the
  tuned fixed-time multiplier is reused. Kept out of `configs/scenarios/*.yaml` so the M3 tuning
  objective is unchanged.

## Greater Noida real map (M3b, requested change: replaces the Delhi/Noida/Bengaluru option)

- **Area:** one connected corridor of main roads, about 11 km, from Surajpur through LG Chowk and
  Pari Chowk to the Honda factory area: all main-road nodes within 300 m of a polyline through
  the chosen junctions (`configs/networks/greater_noida.yaml`). Side roads are cut at 300 m and
  become entry/exit roads. Built by `uv run atcs build-osm`.
- **OSM data:** `data/osm/greater_noida/raw_main_roads.osm` (Overpass, osm_base
  2026-12-27T21:34:50Z), downloaded without contributor metadata. OSM tags **no traffic signals**
  on main roads in this area and has 53 roundabout ways. Junction candidates:
  `uv run atcs osm-junctions ...` -> `results/greater_noida/junction_candidates.csv`.
- **Names:** only Pari Chowk, Amritpuram Chowk, P 3 Circle (roundabouts) and the road "L G Chowk"
  are named in OSM. Honda Chowk, Authority Chowk, Yamaha Cut and Surajpur T-junction are not;
  their positions in the config are marked `confidence: guess` with the reasoning, pending the
  project author's confirmation.
- **Two versions:** `current` = OSM as is (9 roundabouts, all other junctions priority, no
  signals). `signalized` = the 9 selected junctions get static signals. A selected roundabout is
  collapsed into one node (modelled as a roundabout replaced by a signalised intersection); a
  dual-carriageway crossing (several SUMO nodes within 70 m) becomes one joined controller.
  Signal controllers are compared on `signalized`; `current` is a reference only.
- **Conversion:** netconvert with `--lefthand`, roundabout/ramp guessing, junction joining (25 m),
  largest component only, `--tls.layout incoming` (the phase programs that our phase derivation
  reads). Target junctions are matched to SUMO nodes through OSM node ids (SUMO keeps them), so
  no geo-projection library (pyproj) is needed.
- **Reachability:** the corridor is connected but not strongly connected (a one-way entry led
  nowhere: 74 of 1959 test trips failed to route). The demand generator now samples only exits
  each entry can reach; on grids every entry reaches every exit, so grid demand is unchanged
  (test `test_grid_entries_reach_every_exit`).
- **Demand calibration is blocked:** the brief's source
  (https://mohua.gov.in/upload/uploadfiles/files/noida.pdf, Integrated Comprehensive Mobility
  Plan – Noida and Greater Noida, Aug 2015) returns 404 to scripts (403 to the fetch tool). No
  counts or vehicle mix were invented; the route check uses generic 2000 veh/h only to test
  routing. Low/normal/high demand will be set from sections 3.4/3.5 once the PDF is available
  locally (save it to `data/sources/noida_cmp_2015.pdf`).
- **Screenshots:** `uv run atcs osm-screenshots` runs headless to t-2 s, saves the state, and
  opens sumo-gui from it (stepping the GUI for minutes stalls when the display is off); images
  smaller than 100 px (a sumo-gui glitch seen with the display off) are rejected and retaken.
  The screenshots use SUMO's own static programs; they are a visual check, not an evaluation.
- **Downloaded XML** is parsed with the standard library (Python 3.13's expat does not resolve
  external entities and limits entity expansion).

### Greater Noida corrections after review (part 1)

- **LG Chowk is a roundabout** (project author, Wikimapia, near 28.4864, 77.4942). OSM draws it as a closed
  one-way ring (way 63540337, named "L G Chowk") without `junction=roundabout`; the import adds
  that tag (`roundabout_fix_ways` in the config).
- **Alpha Circle** = the former J19. Road order checked in OSM: LG Chowk -> Amritpuram Chowk ->
  Alpha Circle -> Pari Chowk. OSM node 7041732180 names this roundabout "Maharshi Dayanand Chowk";
  both names are recorded.
- **Authority Chowk** = the 4-arm tertiary rotary at about 28.4861, 77.5068 (OSM ways 63217218,
  753900890, 753900891, 753900898), next to the water tower (way 351806020), matching the project author's
  description (ijarset.com, May 2018). It joins the corridor by one direct road to Amritpuram
  Chowk (way 63217197, about 1 km), so it is included as a branch. The former guess (a 7-arm
  junction on the corridor) is no longer called Authority Chowk and is not signalised.
- **Yamaha Cut** = the median opening / crossing on Dadri Road at about 28.5206, 77.4674 (project author:
  business listing near 28.5204, 77.4672); the corridor was extended to it.
- **Surajpur T-junction** = where the corridor road (Surajpur-Kasna road) meets "Dadri Road" at
  about 28.5164, 77.4706. The earlier choice (the Lakhnawali Road junction 0.8 km south) and the
  70 m radius merged neighbouring junctions. Signals now cover exactly the OSM nodes of each
  junction's own cluster (found by `osm_junctions`, nearest cluster within 80 m).
- **gn_j04** (unconfirmed; candidate for Honda Chowk): position kept, neutral id.
- Kept: Amritpuram Chowk, P3 Circle, Alpha Circle.

### Signals (part 2)

- **"current" has no working signals.** Source: a news report of October 2025 (reported by the
  project author; outlet not given) said the signals at Yamaha Cut, Surajpur T-junction, Pari Chowk and
  Honda Chowk had been out of order for months. OSM tags none either.
- **All-red per signal from geometry** (`ShieldSpec.all_red_mode: geometric`, now the default):
  max(configured minimum 2 s, ceil((longest crossing path + 5 m) / internal-lane speed)).
  Greater Noida "signalized": 3–7 s after the lane defaults below (`route_check.json`, `all_red_s`); the
  4x4 grid: 3 s. Committed M3/M4 configs pin `all_red_mode: fixed` so their results reproduce.
  Webster lost time uses the same per-signal all-red.
- **Clearance test** (`tests/test_clearance.py`): on Greater Noida "signalized" with random
  requests, no vehicle of a conflicting, now-red link is still on its crossing path when a green
  starts (2975 green starts, 0 cases). Sensitivity: with all-red = 0 the same probe finds cases
  (25 with 3 s yellow; 355 with 1 s yellow), so the zero is not an artefact. A fixed 2 s also gave
  0 cases on this demand; the geometric value is kept as the safer rule.
- **Never credit the current-vs-signalized difference to the AI:** the geometry also changes
  (collapsed roundabouts). In M6 a sensitivity test with signals at each roundabout entry of Pari
  Chowk only will be added.

### Demand (part 3)

- **Counts used** (`configs/demand/greater_noida_counts.yaml`):
  - Pari Chowk–Alpha Circle road: 3598 veh/h morning peak (3241 PCU), 3732 veh/h evening peak
    (3482 PCU); NMRC counts, Table 1.3 row 6 of the traffic assessment
    (https://environmentclearance.nic.in/writereaddata/form-2fb/infra/161120199d5hu7fytrafficassessment.pdf),
    checked against the PDF (verbatim excerpt and SHA-256 in
    `data/sources/ec_traffic_assessment_excerpt.txt`). Survey year and direction split not stated;
    treated as both directions. Calibration target: mean of the two peaks, 3665 veh/h.
  - LG Chowk: 70573 PCU over 16 hours (2015 plan) -> 6352 PCU/h **derived** with a 9 % peak share.
    The 2015 plan figures came from a stored copy provided by the project author; the original PDF returns
    404 and could not be checked.
  - Authority Chowk: 5230 PCU/h, 5–6 pm, March 2018 (ijarset.com, May 2018; as reported by the project author).
  - Vehicle mix (same traffic assessment): 2-wheelers 31 %, cars/jeeps/vans 43.3 %, goods 12.3 %,
    3-wheelers 8.1 %, buses 3.1 %, cycles 2.2 %. PCU factors: car 1, 2-wheeler 0.8, auto 2,
    bus 2.2 (stated in the same document for its Noida table); truck 2.2 and cycle 0.5 assumed.
- **Vehicle types:** auto-rickshaws get their own type (HBEFA has no 3-wheeler class; a small
  motorcycle class is the proxy); cycles are slow passenger-class vehicles (max 5 m/s) so they
  route like cars (bicycles are barred from 5 motorway edges).
- **Lane and speed defaults (assumption, to be confirmed):** OSM has lane tags on 1 of 56 secondary
  ways; netconvert would default to 1 lane at 100 km/h. `configs/networks/greater_noida.typ.xml`
  sets divided arterials to 3 lanes per direction at 60 km/h, tertiary roads 1 lane per direction
  at 40 km/h, slip roads 1 lane at 40 km/h.
- **Entry/exit weights (assumption):** lane count x road-type factor, side roads 0.2. With equal
  weights per lane the many one-lane side roads saturated first (diagnosed: priority junctions
  where side roads yield).
- **Calibration** (`uv run atcs gn-calibrate`, train seeds 0–2, "current", flows measured
  600–3600 s): total demand scanned 1500–7000 veh/h. The Pari–Alpha flow never reaches the count:
  it rises to 1556 veh/h at 3500 veh/h, then becomes unstable (1356 at 4500, 1866 at 5500, 1200
  at 7000). Diagnosed bottlenecks: merges near Pari Chowk (expressway slip road and the arterial
  merge into one 3-lane road at priority junctions) and the Dadri Road entry. **Provisional base
  rate = 3500 veh/h (first local maximum of the flow curve)**; levels low 0.6x, normal 1.0x,
  high 1.5x, stress 2.0x are written to `configs/scenarios/greater_noida/*.yaml` by the same
  command. Simulated vs counted: `results/greater_noida/demand_calibration.json`.

### 4-phase grid and learning check (parts 4–5)

- **4-phase training grid:** `turn_lanes: 1` (netgenerate `--turn-lanes 1`) gives 4 green phases
  per junction (two protected left-turn phases). Lane-blocking events now use long (>= 100 m)
  inner edges touching a signal, because turn lanes split each approach; on the 2-phase grid this
  selects exactly the same edges as before (test).
- **Gridlock with our shield** (superseded by "Baselines and claims": max-pressure had a bug):
  uniform demand 4500–6000 veh/h, 5 train seeds: 0/20 gridlocks for
  max-pressure and for fixed-time on both grids (`results/superseded/gridlock_check_train.md`). With
  directional and surge demand on the 4-phase grid, tuned max-pressure gridlocked in 5/5 runs of
  each rush scenario, 5/5 stress, 2/5 public event, 1/5 surge (validation seeds 10100–10104,
  `results/superseded/baselines_grid4p_validation_5seeds.md`); actuated 1/5 (stress only).
- **Fixed-time tuning grid** extended to multipliers 0.5–5.0 because the optimum was at the edge
  twice (4-phase grid: 3.0, now interior; single 4-phase intersection: 0.5, where the cycle sits
  at its 64 s floor, so smaller values cannot change the plan).
- **Training mix** (`configs/scenarios/train/`, 15 scenarios): 2-phase grid, 4-phase grid,
  irregular seeds 40 (right-hand, turn lanes, 3–8 phases), 45 (left-hand, turn lanes, 3–8),
  43 (left-hand, 3–6); normal, rush and surge demand each. Synthetic only; nothing copies Greater
  Noida. Seed 46 is reserved for the held-out irregular network (M6). Mixed-network batches are
  zero-padded to common link/phase counts (`pad_batch`).
- **Variants:** MAPPO critic adds an encoding of the network summary; GAT actor adds one
  attention layer over neighbour summaries (max 8 neighbours). Each solves the toy problem.
- **Single 4-phase intersection** (`results/superseded/single4p_validation.md`, 20 validation seeds, all
  baselines tuned): IPPO 48.8 s, actuated 48.4 s, fixed-time 68.7 s, max-pressure 90.9 s, random
  179.4 s. IPPO − actuated = +0.46 s [0.03, 0.91] (`results/superseded/single4p_validation_vs_actuated.csv`).
- **Slow start in training:** for ~25 iterations the policy did not change (entropy at ln 4) while
  the critic's value loss fell from 61 to ~28; returns are large (about −400 per episode) and,
  until the critic is fitted, advantages are mostly noise. Value-target normalisation is the
  usual fix; not applied yet (to be decided before the pilot).
- **Pilot episodes are truncated at 3600 s** (`horizon`, value bootstrapped): with full episodes
  an early, near-random policy jams the 4-phase and irregular networks and an iteration took
  ~170 s; with the horizon 85–110 s.
- **Linux:** libsumo needs X11/GL/atomic/expat runtime libraries even headless
  (`ci/linux_test.sh`, CI workflow updated); 88 tests passed in python:3.13-slim.

## M5 pilot (review 2 follow-up)

- **Value-target normalisation** (`ppo.value_norm`): the critic predicts returns normalised by a
  running mean/variance of all value targets seen so far (exact pooled moments, stored as model
  buffers, so rollout workers and checkpoint resume get them). The value loss is measured in
  normalised units. Off by default so earlier runs reproduce; kept for the pilot only if the
  check in `results/value_norm_check.md` is not worse (toy and single 4-phase intersection, same
  seed 0 and train seeds as before).
- **Untrained reference:** a fresh training run saves `checkpoints/iter_0000.pt` before the first
  update.
- **Pilot pass criteria (fixed before training).** Per variant (ippo, mappo, gat; 1 training seed
  each), evaluated by `configs/eval/pilot_validation.yaml` (4-phase grid, 10 scenarios,
  validation seeds 10100–10104, tuned baselines from `results/tuning_grid4p`):
  1. **No NaNs:** no NaN or inf in `history.csv` (returns, losses, KL) and none in the evaluation
     metrics.
  2. **Clear improvement over the untrained policy:** overall mean time in system (gridlocked
     and unfinished vehicles charged to the cap) lower than the untrained policy's, with the
     paired 95% bootstrap CI of the difference entirely below 0.
  3. **Better than tuned fixed-time on validation:** same metric and test against tuned
     fixed-time.
  4. **Gridlock:** gridlock rate reported next to tuned actuated (overall and per scenario). No
     threshold for the pilot, but it is part of the report.
  One seed per variant cannot rank the variants; the pilot report names no winner.
- **Value-norm check result (kept):** `results/value_norm_check.md`, `results/superseded/single4p_vn_validation.md`.
  Toy: return ≥ 19 reached at iteration 10–12 instead of 16, for all three variants. Single
  4-phase intersection (same seed and train seeds): training time in system first ≤ 60 s at
  iteration 24 instead of 48 (mean over iterations 11–25: 65.7 s vs 174.2 s); final validation
  result unchanged, IPPO with value_norm 48.8 s vs actuated 48.4 s (Δ +0.38 s [+0.05, +0.73];
  without value_norm +0.46 s [+0.04, +0.92]). Not worse, so the pilot configs use it.

### Greater Noida demand, review 3 (part 2)

- **Lanes:** 3 per direction on divided arterials. Source: "Pedestrian Safety on the Urban Streets
  of Greater Noida" (academia.edu 110990135), Table 1: carriageway 10.5 m, median 9 m; three
  3.5 m lanes per direction is our inference. 60 km/h is an assumption.
- **What 1556 veh/h was:** the sum of both carriageways of the counted section (edges
  1392918733#1 Pari->Alpha and 63223331 Alpha->Pari), on "current", at 3500 veh/h total demand
  (train seeds 0-2). The count's direction is not stated; we treat 3598-3732 veh/h as a two-way
  total, about 1800-1870 per direction if evenly split (assumption).
- **Bottleneck search** (`results/greater_noida/bottleneck.md`, train seeds 0-1, on "current"):
  1. Road alone (336 m / 356 m, 3 lanes each way): about 4650 veh/h per direction before the
     entries back up. Not the limit.
  2. Plus the side roads joining it: about 4300-4700 per direction. Not the limit.
  3. Plus the Pari Chowk ring: at most about 810 (P->A) and 880 (A->P) per direction, falling as
     demand rises. The queue forms on the 3-lane arterial entry 63223279. The ring is not full:
     lead vehicles wait up to 250 s for a gap at the yield line while the ring segment before the
     entry carries only about 1150-1350 veh/h on 3 lanes. The limit is entry yielding (SUMO gap
     acceptance), not missing connections: all entry lanes connect and the ring has priority, as
     on a real roundabout.
  4. Plus Alpha Circle: no higher.
  5. Full network: at 3500 veh/h the section carries all demand routed over it (772/823 measured
     vs 784/835 routed per direction); at 5500 the routed demand (1217/1342) is not carried
     (776/1080) and trips start failing to enter.
  So two things keep the count out of reach: few trips are routed over this road, and vehicles
  enter the Pari Chowk ring far too slowly. Largest flow observed on the full network: about
  1860 veh/h two-way (5500 veh/h total demand), about half the count. Nothing was changed to reach
  the count; the base stays 3500 veh/h (provisional), for the project author to decide.
- **Ring speed is an open assumption** (`results/greater_noida/ring_speed.md`, diagnostic only):
  the rings inherit 60 km/h from the arterials. With 30 km/h on the Pari Chowk and Alpha Circle
  rings the flows barely change on the full network (822 + 1070 instead of 776 + 1080 at
  5500 veh/h), so it does not explain the missing flow.
- **Lock-ups on "current"** (`results/greater_noida/base_scan.md`, train seeds 0-2, run to the
  7200 s cap): vehicles are left in 0 of 3 runs at 1500, 2000 and 3000 veh/h, 1 of 3 at 2500, 2 of 3
  at 3500 (29 and 62 vehicles, seed 1 inside the P3 Circle ring) and 3 of 3 at 4500 (600-2000
  vehicles). Not fixed; "current" is only a reference. The gridlock flags in `bottleneck.md`
  (4500 s cap) and `ring_speed.md` also contain false alarms of the kind described next.
- **The 300 s gridlock rule gives false alarms on Greater Noida.** Even at 1500 veh/h it fires in 3 of
  3 runs in which every vehicle arrives: the last cycles need so long for their trips that more
  than 300 s pass between arrivals. The rule is unchanged for now; a fix (for example, also
  requiring that the remaining vehicles stand still) needs a decision before M6. The grid
  scenarios have no cycles.
- **Sublane model** (`--lateral-resolution 0.8`): no capacity gain on the road alone (about 1 %
  lower), 2-3x slower there and up to about 10x slower on the roundabout stages. On those stages
  it gave more flow in some overloaded runs and less in others, never above about 890 per
  direction; on the full network the same flow at 3500 veh/h and lower at 5500, 2.5-5x slower. It
  does not remove the limit, so it is not used (`sim.lateral_resolution`, off by default).

## Baselines and claims (review 3, part 3)

- **Max-pressure bug (fixed).** The downstream term of the pressure was "all vehicles on the first
  100 m of the outgoing lane". Right after a phase starts discharging, those are the vehicles it
  has just released, driving away; they made the serving phase look as if it had no room
  downstream, so the controller left it. On the single 4-phase intersection it then gave about
  half of all green time to the two protected-left phases (one lane each), while tuned actuated
  never used them (`results/superseded/switching_single4p.json`, `max_pressure_prefix` vs `max_pressure`:
  green share of phases 1+3 = 0.48 vs 0.00, time in system 96.9 s vs 50.1 s on validation
  seeds 10100–10104; switches per hour about equal, 203 vs 201, so the loss was the wrong phase,
  not extra yellow/all-red). Fix: the downstream term is the number of halting vehicles on the
  whole outgoing lane (the queue waiting at its far end, as in the max-pressure definition).
  The space-check variant still uses first-stretch occupancy for "is there room to discharge".
  The pre-fix measure is kept only as `downstream: first_stretch` to reproduce the diagnosis.
  RL observations are unchanged (the pilot policies do not see the new field).
- **Single 4-phase intersection after the fix** (max-pressure re-tuned, margin 2;
  `results/superseded/single4p_validation.md`, reference actuated): max-pressure 48.8 s (Δ +0.4 s
  [−0.0, +0.8]), IPPO 48.8 s (Δ +0.5 s [+0.0, +0.9]), fixed-time 68.7 s. IPPO's +0.46 s is a loss
  of about 1 % against actuated, not a tie.
- **Every max-pressure result re-run after the fix** (old files replaced; pre-fix versions are in
  git before this change):
  - 4-phase grid, 10 scenarios x 5 validation seeds, re-tuned (margin 2; space check 0.5):
    max-pressure 562 s and gridlock 0.20 (was 764 s, 0.36); space check 513 s and 0.16 (was
    611 s, 0.30); actuated 180 s and 0.02; fixed-time 360 s and 0.08. Max-pressure is best, by
    about 1 s, in normal, accident, bad weather, construction and emergency; actuated is best in
    both rushes, public event, surge and stress. Max-pressure still gridlocks in 5/5 stress, 4/5
    surge and 1/5 public-event runs, and no longer in the rushes.
  - 2-phase grid: unchanged. There both phases of every signal feed the same outgoing lanes
    (16 of 16 signals), so the downstream term cancels when phases are compared.
  - Uniform-demand check (`results/superseded/gridlock_check_train.md`): max-pressure 0/20 on the 2-phase and
    1/20 on the 4-phase grid (at 6000 veh/h); fixed-time 0/20 on both.
- **Reference for learned policies:** `reference: best:<baselines>` compares every controller with
  the best tuned baseline of each scenario (chosen on the same seeds, which favours the
  baseline).

- **Superseded: no max-pressure number in this section is used any more** (project author's decision). They are
  not rerun; the final comparison tunes and tests max-pressure again on its own networks. The first rerun used the fixed formula but an uncommitted working tree
  (`git_dirty: true` in the meta files), tuning on 1 seed and narrower grids.
  `results/superseded/single4p_vn_validation.md` (90.9 s) and `results/superseded/m4_single_validation.md` (41.7 s,
  untuned) still hold pre-fix values. Claims that depended on them ("IPPO beats max-pressure", 36 %
  gridlock, actuated as the main baseline) are withdrawn: the reference is the best tuned
  baseline of each scenario, whichever it is.
- **The pilot is not affected** (checked against tag `pilot-v1`): the tag contains the old formula in
  `controllers/baselines.py`, which `env/`, `rl/`, the shield and the priority rule never import.
  The environment uses the same vehicle count (`out_count`) for "downstream occupancy" and for the
  penalty on lanes at least 90 % full. That is the brief's definition, not the bug.

## Finishing run (2026-12-28)

- **Long runs** start through `scripts/run_queue.ps1 -Detach` (created by WMI, so closing the
  terminal or editor does not end them), from a worktree at a tagged commit, with a log and an
  `.end` marker. Training resumes from its checkpoint; `atcs evaluate --run-dir <folder>` continues
  an interrupted evaluation and refuses another config or commit.
- **Windows efficiency cores:** Windows 11 kept the hidden pilot processes on the four slow cores
  (82 % busy, the others nearly idle; first iteration 361 s). `scripts/full_speed.ps1` asks for
  normal scheduling. It changes where a process runs, not its results.
- **Training seeds** now each have their own block of 2500 traffic seeds inside the train split.
  Before, every training seed would have seen the same episodes and the spread between seeds would
  have been too small. Seed 0 is unchanged, so the pilot is comparable. A checkpoint may be resumed
  with more iterations or another name, nothing else.
- **Gridlock on Greater Noida:** the 300 s rule also fires when the last slow cycles are still
  riding. For that map only, `gridlock_requires_standstill` lets a run stop early only when no
  vehicle has moved for 300 s; vehicles left at the cap still count as gridlock. The plain rule's
  result is kept as `no_arrival_alarm`. All other networks keep the brief's rule.
- **Published count (3598-3732 veh/h)** is treated as a two-way total. This is an assumption.
- **gn_j04** keeps its neutral ID; no name is claimed for it.

- **Baseline tuning repeated** with 2 validation seeds and wider grids: the best actuated maximum
  green (20 s) and the best space threshold (0.5) were at the edge of the old grids. Every
  evaluated network gets its own tuning (43 settings), so no baseline runs with foreign settings.
- **Forecast target:** how full a road is (vehicles / vehicles that fit), one-minute means. Easy to
  explain and directly related to blocking. The GRU predicts the change, so "no change" is its
  starting point. Data: train seeds 8000-8007, which no policy uses.
- **The emergency-priority ablation uses validation seeds and one IPPO training seed**, chosen before
  any result, so the test seeds stay untouched. It is weaker evidence than M6.
- **matplotlib** added for the plots of the final report.

### Two cuts to save time (2026-12-28, decided by the project author before any test result existed)

Reason: about 29 h of computing were left. No test seed had been run when this was written.

- **10 test seeds instead of 20** (20000-20009, `configs/eval/test_*.yaml`), the same ten for every
  controller and scenario. Differences are paired by seed with 95 % confidence intervals. An
  interval that includes zero is reported as "no clear difference", never as a win. **No test seeds
  are added later**, however close a result looks. Cost: wider intervals; small differences may stay
  undecided. The README states this as a limitation. A test pins the number of seeds.
- **Two ablations are skipped:** training without the neighbour reward, and forecasts as policy
  input. Both needed extra training and would have used one training seed each. Their configs are
  removed. They are listed as "not tested" in the README. So nothing here shows that the neighbour
  reward helps, and no policy receives forecasts (`env.forecast` stays off); the forecaster is
  evaluated on its own and shown on the dashboard only. This deviates from the brief, which asks for
  both. The emergency-priority ablation stays (no training needed).
- All three variants keep 3 training seeds each.
- **Reuse of runs:** an episode is reused only if commit, config, network, scenario and seed all
  match. In practice: `baselines_grid4p_validation` and `single4p_validation` are not run
  separately, because `pilot_validation` and `single4p_vn_validation` contain the same episodes from
  the same commit. `m5_validation` runs at a later commit, so nothing is reused there.

### Short finish (2026-12-28, 22:36, decided by the project author before any test seed had run)

Reason: no time for the long training. This replaces the plan above where they differ. It was changed
again by the project author at about 23:10, after the detector bug below was found and still before any test
seed had run:

- **The pilot was stopped** (IPPO and MAPPO had finished, graph attention was at iteration 15 of 60)
  because it trained on the detector bug. Its weights are not used. All three types are **trained
  again from scratch** with the pilot settings and one seed each, in the order IPPO, graph
  attention, MAPPO, from the tag `final-train`. New deadline for everything: 07:30 on 2026-12-29.
- A type that has not finished training by 04:30 is dropped and reported as not tested; IPPO must
  finish. If time runs short: drop forecasting, then MAPPO, then surge.
- The 9-run training is skipped. A policy that fails the pass criteria ("M5 pilot") is reported as
  failed and still goes through the final test; there are no fixes. With one training seed per
  type, **the types cannot be ranked**.
- **Final test, run once:** test seeds 20000-20009 for every controller, on the held-out 6x6 grid
  (36 signals) and on Greater Noida "signalized", three traffic levels each. The irregular network
  `irr46` was the first choice and was dropped before any test: with untuned actuated control and a
  train seed it locks up at all three levels (`results/heldout_check.md`), because vehicles block
  the 13 m roads inside its joined junctions. The 6x6 grid is the same kind of layout as the 4-phase
  training grid, only larger, so it tests size, not a new kind of network; Greater Noida does that.
  Greater Noida levels: normal = base, rush hour = the existing "high" level (1.5 x base), surge =
  base with demand doubled for ten minutes (the same profile as on the other networks). Rush hour
  is therefore a steady higher level there and a directional peak on the 6x6 grid. Each network is tuned
  on exactly its three tested levels.
- **Baselines:** all four families tuned again for these two networks on validation seeds 10000 and
  10001, max-pressure with the fixed formula, from a clean commit.
- **Policy check and emergency ablation** use the 4-phase grid with the existing tuning of
  fixed-time and actuated (1 validation seed, 10000; the max-pressure bug does not touch them).
  Max-pressure is not part of either. The ablation covers one scenario, 10 validation seeds, IPPO.
- **Greater Noida base: 2000 veh/h** (`results/greater_noida/base_scan.md`), from one scan of 1000,
  1500, 2000 and 2500 veh/h with 10 train seeds; the rule is
  unchanged (highest level where it and every lower level leave no vehicle in any run). Higher
  levels are not repeated because the 3-seed scan already left vehicles at 2500 veh/h.
- **Forecasting:** half the planned episodes (train 4, validation 1, test 2 seeds per scenario),
  kept only if it takes under 30 minutes. **Continuous learning:** only a check that a deliberately
  worse policy (the untrained one) is rejected; no fine-tuning round.
- Never dropped: the 10 seeds and the baselines.
- **Skipped, to be listed as "not tested":** 3 training seeds per type, irregular synthetic networks,
  the 4-phase grid scenarios on test seeds, Greater Noida "current", low and stress on test seeds, the
  neighbour-reward and forecast-input ablations, a fine-tuning round, and reruns of the older
  max-pressure tables (marked as superseded instead).
- **Optional full training** stays available (`scripts/full_training.ps1`,
  `configs/eval/full_training/`). It uses test seeds 20100-20109, because 20000-20009 are used up.

### Detector bug (found 2026-12-28, 22:51, before any test seed had run; fixed)

- **What was wrong:** netgenerate cuts a road shortly before the signal to add a turn lane. The last
  piece is only 4 m long on the 4-phase grids and 0.2-5 m on the irregular networks with turn
  lanes. Our detectors looked only at that piece instead of 100 m, so on those networks every
  controller, the reward and the max-green rule saw about one vehicle per lane. On some approaches
  the waiting vehicle did not even reach that piece, was never seen and never got green.
- **Affected:** the 4-phase grid, the single 4-phase intersection, irr40, irr45, irr46, 6x6 (all
  approaches) and 2 approaches of one Greater Noida signal. Not affected: 2-phase grid, single
  2-phase intersection, irr43, the other Greater Noida approaches.
- **Fix:** the detector range continues through nodes where the road is only split; a vehicle there
  counts for the lane that leads to its next road. Where two parts of a joined junction are less
  than a vehicle length apart (one Greater Noida signal, 0.2 m), vehicles wait inside the junction,
  so the junction lanes leading to that stop line are included. Same observation for every
  controller.
- **Check on every network** (`tests/test_detectors.py`): each approach is covered for 100 m or its
  full length, and the detected vehicles match SUMO's own distance to the next stop line.
- The Greater Noida demand scan did not need a rerun: it uses "current", which has no signals.
- **Consequences:** all earlier results on affected networks are superseded (baselines, max-pressure,
  IPPO on the single 4-phase intersection, the first pilot, where 9 of 15 training scenarios were
  affected). Policies are trained again and baselines tuned again after the fix.
- The policy check and the emergency ablation use fixed-time (no detectors, tuning still valid) and
  actuated with settings that were tuned before the fix.

### Load check on Greater Noida (requested by the project author 2026-12-29, 00:27; rule written before any of these runs)

Rush hour and surge on "signalized" have not been run with working detectors. If every controller
locks up there, the final test cannot tell them apart. So before any test seed runs:

- **Check:** the four tuned baselines on rush hour (1.5 x base) and surge (ten-minute peak of 2 x
  base), validation seeds 10200-10204 (not used for tuning), with the signals, shield and lock-up
  rule of the final test (`src/atcs/evaluation/gn_load_check.py`). No learned policy is run on
  Greater Noida before the final test, so its results cannot influence the choice.
- **Too heavy** = every one of the four baselines locks up in more than half of its runs (3 or more
  of 5). Otherwise the scenario stays as planned, even if some baselines lock up often.
- **Scaling, once, each scenario by itself:** rush hour is tried at 1.4, 1.3, 1.2 and 1.1 x base; for
  surge only the peak is lowered, to 1.8, 1.6, 1.4 and 1.2 x base. The first (highest) step at which at least
  one baseline finishes all 5 runs is used. If no step does, the lowest is used and reported as
  such. There is no second change after that.
- If a scenario changes, all four baselines are tuned again on the new Greater Noida levels before
  the final test, so they are not tuned for traffic that is not tested. The time for it comes from
  forecasting first (the agreed order of cuts).
- **Outcome (03:11): nothing is scaled, both scenarios stay as planned** (`results/greater_noida/load_check.md`).
  Rush hour: actuated clears all 5 runs, max-pressure fails to clear in 1, max-pressure with space check in
  2, fixed-time in all 5. Surge: all four clear every run. "Locks up" here includes runs that still have a few vehicles
  after two hours: fixed-time left 7-30 vehicles, so it is very slow rather than frozen.
- **Edges of the search ranges** (checked per scenario on the tuning episodes). Greater Noida: actuated is
  best at rush hour and surge; its 60 s maximum green is the limit of the safety layer. In normal traffic
  max-pressure is best at margin 2, inside its range. 6x6 grid: actuated and both max-pressure versions are
  inside their ranges. Fixed-time prefers the longest cycles on both networks (multiplier 3 and 4; higher
  values give the same plans or worse results) and is far behind the others. So no baseline that can be the
  reference is held back, and the ranges are not extended.

### Checks after the final test (2026-12-29)

- **irr46 check repeated:** the first run was made after the first detector fix but before the one for
  short roads inside joined junctions, which irr46 has. Repeated with the final code (same train seed): identical
  numbers, it still locks up at all three levels with 664-1361 vehicles left. Dropping it was right.
  `results/heldout_check.*` holds the new run (marked dirty because the README was being edited).
- **Network build race (dashboard only):** two threads could build the same generated network at once. Fixed, with
  a test. The final test is not affected: evaluation builds all networks before its worker processes start.

### Review of the evaluation before the test seeds (2026-12-29)

The final test runs from the tag `final-test`.

Checked: seed splits, equal traffic for all controllers, tuning on exactly the tested scenarios, lock-up
rule the same in tuning and test, vehicles that never entered or never finished, choice of the reference.

- **Secondary measures favour controllers that lock up.** A locked-up run stops early. Time in system
  charges every unfinished vehicle up to the two-hour cap, but waiting, queue, stops, CO2 and fuel count
  only until the stop. The final report says so next to those columns; conclusions use time in system and
  the lock-up rate only.
- **Equal traffic is now enforced:** the report refuses a run in which controllers got a different number
  of vehicles for the same scenario and seed.
- **Limits that stay:** ten seeds give bootstrap intervals that are somewhat too narrow, and there are
  several comparisons per network without a correction, so a single "better" or "worse" close to zero is
  weak evidence.
- The policy check compares each type with its own untrained start (`results/policies/final_untrained_*.pt`).

## Dashboard (M8, started before M5-M7)

- **One worker process, two queues.** The worker owns SUMO; commands go in, snapshots come out. Every
  snapshot is complete, so the worker drops one when the API is behind and never waits. If SUMO
  crashes the worker, the server stays up, says so, and the next start opens a new process.
- **Same code path as the evaluation** (`SignalLayer`, then a SUMO step).
  `test_live_run_matches_the_evaluation_path` checks that a finished live run gives the same
  summary as `run_episode` for the same seed.
- **Training seeds only (0-9999).** Validation and test seeds are refused, so watching the dashboard
  cannot leak into tuning or the final results.
- **Added accidents and emergency vehicles are not counted** in the metrics (event prefix), like
  scenario events. The delay they cause to other vehicles is counted.
- **Tuned parameters** come from the tuning folder that holds the scenario's own plan. Where there
  is none (Greater Noida) the controller runs on its defaults and the page says "not tuned".
- **Default shield (geometric all-red).** The older 2-phase baseline tables used a fixed 2 s
  all-red, so a live run on that grid need not equal those tables.
- **Localhost only:** bound to 127.0.0.1, other Host headers and foreign WebSocket origins refused.
- **Real surroundings from OpenStreetMap, stored in the repository** (`basemap.json.gz`, 0.8 MB,
  ODbL, credited on the map) instead of online map tiles: works offline and sends nothing to a map
  server. Display only. The page opens on Greater Noida "signalized"; training stays on the grid.
- **Vehicles glide between the last two received positions**, so the picture lags the numbers by one
  update.
- **Learned policies and the forecast panel** appear only when their files exist. No placeholders.
