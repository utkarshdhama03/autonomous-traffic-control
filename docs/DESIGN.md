# Design

Simulation-only traffic signal control. A learned policy (later milestones) and conventional
controllers run through one simulation loop, one safety shield, one emergency-priority rule and one
metrics recorder. Decisions that the brief left open are recorded in `DECISIONS.md`.

**Research question:** can a learned policy match or beat well-tuned conventional control across
normal, rush-hour and surge traffic, without more gridlock, and does that hold on networks it
never saw? Every learned policy is compared with the best
tuned baseline of each scenario, whichever it is (`reference: best:...` in an evaluation config, see
`evaluation/compare.py`). Measured motivation: `DECISIONS.md`, "Baselines and claims".

## Data flow

```
scenario YAML ──► Scenario (pydantic) ──► network (.net.xml) + demand (.rou.xml) + event schedule
                                                     │
                                         SimRunner (libsumo | traci)
                                                     │  bulk subscriptions every step
                                                     ▼
                                     ObservationBuilder ─► IntersectionObs per TLS
                                                     │
                  Controller.act(obs) every decision interval (5 s)  → requested green phase
                                                     │
               Arbiter: manual override ▸ emergency priority ▸ controller  (highest wins)
                                                     │
                       Shield (per TLS, every 1 s step) ─► setRedYellowGreenState
                                                     │
                       MetricsRecorder (online gridlock, queues) + tripinfo parsing at the end
```

## Packages (`src/atcs/`)

| Package | Responsibility |
|---|---|
| `sumo_paths.py` | Locate SUMO binaries/tools from the pip `eclipse-sumo` package (no `SUMO_HOME` needed). |
| `config.py` | Pydantic models for network, demand, scenario, run and evaluation configs; YAML loading. |
| `networks/` | Build networks: `netgenerate` grids (right/left-hand), irregular random networks, later OSM. Cached by content hash. |
| `scenarios/` | Seeded demand generation (non-homogeneous Poisson trips, OD zone weights, vehicle mix) and event schedules (accident, construction, weather, surge, emergency vehicles, public event). |
| `sim/` | `SimRunner`: starts SUMO via libsumo (default) or traci (GUI), applies events, steps, owns subscriptions, records metrics, detects gridlock. One simulation per process. |
| `signals/` | `network_signals.py`: link table, link-index↔request-index mapping, foe matrix, green phases derived from the net's own programs. `shield.py`: per-TLS safety state machine. `priority.py`: emergency rule. `override.py`: manual holds. |
| `controllers/` | `Controller` interface + fixed-time (Webster), actuated (gap-out/max-out), max-pressure, max-pressure with downstream-space check. Learned policy later. |
| `env/`, `rl/` | PettingZoo env and PPO (M4+). |
| `forecast/` | GRU congestion forecaster (M7). |
| `evaluation/` | Episode runner, parallel evaluation (spawn pool), run folders, paired bootstrap comparison. |
| `api/` | Dashboard server. `worker.py`: process that owns SUMO; `session.py`: queues and newest snapshot; `app.py`: REST commands, WebSocket, static pages; `catalog.py`: scenarios, controllers, tuning files, map geometry; `results.py`: comparison tables from files. |
| `web/` (top level) | React + TypeScript + Vite dashboard: live page (2D canvas) and results page. |
| `cli.py` | `atcs doctor | build-net | bench | evaluate | compare | gui | serve`. |

## Key interfaces

```python
class Controller(Protocol):
    name: str

    def reset(self, signals: NetworkSignals, ctx: ControllerContext) -> None: ...
    def act(self, obs: dict[str, IntersectionObs], t: float) -> dict[str, int]:
        """Return requested green-phase index per TLS. Returning the current phase = keep."""


class Shield:  # one per TLS, pure logic, no SUMO access
    def step(self, t: float, request: int | None, demand_per_phase: Sequence[float]) -> str:
        """Advance one simulation step; return the signal state string to write."""
```

`IntersectionObs` holds per-link (movement) arrays — queue, approaching, first-vehicle waiting
time, downstream occupancy, green-now — plus current phase, time in phase and the phase→link
mask. All controllers receive exactly this object; none can query SUMO themselves.

## Signals

- Links: from `<connection tl=... linkIndex=...>` in the net file. Request index: SUMO's junction
  numbering, i.e. connections enumerated in `incLanes` order, then file order of each lane's
  connections. The mapping is explicit (`link_to_request`) and tested against SUMO's own runtime
  foe data (`lane.getInternalFoes` on the via lanes).
- Foes: `<request index foes response>` of the junction, translated into a link×link boolean matrix.
- Green phases: the distinct phases of the net's own tlLogic that contain `G`/`g` and no `y`.
  Any number of phases, left-hand networks included. If a derived phase contains two conflicting
  `G` links, the link that must yield (response bit) is demoted to `g`.
- Shield state machine per TLS: `GREEN(p)` → `YELLOW` (links losing green get `y`, 3 s) →
  `ALL_RED` (links losing green and links gaining green are `r`, 2 s; links green in both phases
  keep their green) → `GREEN(q)`. Min green 10 s; max green 60 s if another phase has demand
  (then forced to the phase with the highest demand). Each written state is checked for
  conflicting `G`/`G` pairs; a violation raises.
- Arbitration: shield constraints > manual override > emergency priority > controller.

## Metrics

Per scheduled vehicle (from the generated route file, so vehicles that never enter are counted):
time in system = (arrival or end time) − scheduled depart. Waiting, stops, fuel, CO2 come from
SUMO tripinfo (+ emissions device in evaluation). Gridlock = no arrivals for 300 s while vehicles
remain (in network or waiting to enter), or not drained by the cap. On gridlock the run stops and
all unfinished vehicles are charged up to the cap, so stopping early never flatters a controller.

## Runs

`runs/<utc-time>_<name>/`: `config.yaml` (resolved), `meta.json` (git SHA + dirty flag, package
versions, platform, seeds), `episodes.parquet` (one row per controller×scenario×seed),
`vehicles.parquet`, `summary.json`, `comparison.md`/`comparison.csv`.

## Seeds

Named splits: train `0–9999`, validation `10000–19999`, test `20000–29999`. Evaluation configs name
a split, not raw seeds; the `test` split requires `--allow-test` and writes `test_split_used` into
`meta.json`.
