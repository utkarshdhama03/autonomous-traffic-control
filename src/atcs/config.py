"""Pydantic configuration models and YAML loading."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --------------------------------------------------------------------------- networks
class NetworkSpec(_Model):
    """How to build (or where to find) a road network."""

    kind: Literal["grid", "irregular", "file"] = "grid"
    rows: int = Field(4, ge=1)
    cols: int = Field(4, ge=1)
    block_length: float = Field(200.0, gt=20)
    lanes: int = Field(2, ge=1, le=4)
    lefthand: bool = False
    speed: float = Field(13.89, gt=0)
    tls_layout: Literal["opposites", "incoming"] = "opposites"
    attach_roads: bool = True  # grid: dead-end approach roads so every node is a 4-way signal
    turn_lanes: int = Field(0, ge=0, le=2)  # exclusive turn lanes (netgenerate --turn-lanes)
    tls_join: bool = False  # join nearby signals into one controller (as on real maps)
    # irregular network (netgenerate --rand)
    rand_iterations: int = 40
    rand_seed: int = 0
    rand_min_distance: float | None = None  # default max(80, block_length / 2)
    # existing net file
    path: str | None = None

    @model_validator(mode="after")
    def _check(self) -> NetworkSpec:
        if self.kind == "file" and not self.path:
            raise ValueError("network kind 'file' needs 'path'")
        return self


# --------------------------------------------------------------------------- demand
Side = str  # one of "N", "S", "E", "W"


class ODWindow(_Model):
    """Origin/destination side weights active in [start, end) seconds of the demand period."""

    start: float = 0.0
    end: float = 3600.0
    origin: dict[Side, float] = Field(
        default_factory=lambda: {"N": 1.0, "S": 1.0, "E": 1.0, "W": 1.0}
    )
    destination: dict[Side, float] = Field(
        default_factory=lambda: {"N": 1.0, "S": 1.0, "E": 1.0, "W": 1.0}
    )
    # Share of trips in this window whose destination is the "event zone" (public event).
    zone_share: float = Field(0.0, ge=0, le=1)


class DemandSpec(_Model):
    rate_veh_per_hour: float = Field(3000.0, gt=0)
    duration: float = Field(3600.0, gt=0)
    # Piecewise-linear multiplier profile: list of (time_s, multiplier).
    profile: list[tuple[float, float]] = Field(default_factory=lambda: [(0.0, 1.0), (3600.0, 1.0)])
    od_windows: list[ODWindow] = Field(default_factory=lambda: [ODWindow()])
    vehicle_mix: dict[str, float] = Field(
        default_factory=lambda: {"car": 0.78, "motorcycle": 0.10, "bus": 0.04, "truck": 0.08}
    )
    # Public-event zone: destinations are fringe exits within this radius of the zone centre,
    # centre given as a fraction of the network bounding box.
    # Weight entry/exit roads equally ("uniform") or by lane count ("lanes", real maps where
    # short side-road stubs should not attract as much traffic as main roads).
    terminal_weight: Literal["uniform", "lanes"] = "uniform"
    # Extra weight per entry/exit road type (SUMO edge type, e.g. "highway.tertiary"); 1 if absent.
    terminal_type_weights: dict[str, float] = Field(default_factory=dict)
    zone_center: tuple[float, float] = (0.5, 1.0)
    zone_radius: float = 350.0


# --------------------------------------------------------------------------- events
class AccidentEvent(_Model):
    kind: Literal["accident"] = "accident"
    start: float = 900.0
    duration: float = 1200.0
    edge: str | None = None  # None: seeded choice among interior edges
    lane: int = 0
    position: float | None = None  # metres from edge start; None = middle


class ConstructionEvent(_Model):
    """Long lane closure (a stationary barrier occupying part of one lane) plus a lower speed
    limit on the whole edge."""

    kind: Literal["construction"] = "construction"
    start: float = 0.0
    end: float = 7200.0
    edge: str | None = None
    lane: int = 0
    closure_start: float = Field(0.2, ge=0, le=1)  # fraction of edge length
    closure_length: float = Field(0.35, gt=0, le=0.8)  # fraction of edge length
    speed_factor: float = Field(0.5, gt=0, le=1)


class EmergencySpec(_Model):
    kind: Literal["emergency"] = "emergency"
    per_hour: float = Field(12.0, gt=0)


class WeatherSpec(_Model):
    kind: Literal["weather"] = "weather"
    speed_factor: float = Field(0.8, gt=0, le=1)  # applied to speed limits
    decel_factor: float = Field(0.65, gt=0, le=1)  # lower friction -> weaker braking
    accel_factor: float = Field(0.8, gt=0, le=1)
    extra_tau: float = Field(0.4, ge=0)


Event = Annotated[
    AccidentEvent | ConstructionEvent | EmergencySpec | WeatherSpec, Field(discriminator="kind")
]


class ScenarioSpec(_Model):
    name: str
    network: NetworkSpec = NetworkSpec()
    demand: DemandSpec = DemandSpec()
    events: list[Event] = Field(default_factory=list)


# --------------------------------------------------------------------------- signals / sim
class ShieldSpec(_Model):
    yellow: float = Field(3.0, ge=1)  # a shield without yellow is not safe
    all_red: float = Field(2.0, ge=0)  # minimum all-red; see all_red_mode
    # geometric: per signal, max(all_red, longest crossing path clearance) (signals/clearance.py)
    all_red_mode: Literal["fixed", "geometric"] = "geometric"
    min_green: float = Field(10.0, ge=0)
    max_green: float = Field(60.0, gt=0)


class SimSpec(_Model):
    step_length: float = Field(1.0, gt=0)
    decision_interval: float = Field(5.0, gt=0)
    end_cap: float = Field(7200.0, gt=0)  # total simulated seconds (demand + drain)
    gridlock_window: float = Field(300.0, gt=0)
    # Greater Noida only: the no-arrival rule fires while the last cycles are still riding. When
    # set, a run ends early only after no vehicle has moved for a whole window; "not drained by
    # the cap" still counts as gridlock.
    gridlock_requires_standstill: bool = False
    detector_range: float = Field(100.0, gt=0)
    emissions: bool = False
    emergency_priority: bool = True
    lateral_resolution: float | None = Field(None, gt=0)  # SUMO sublane model when set (m)


# --------------------------------------------------------------------------- evaluation
SeedSplit = Literal["train", "validation", "test"]


class ControllerSpec(_Model):
    name: str
    label: str | None = None  # how it appears in results (default: name)
    params: dict[str, Any] = Field(default_factory=dict)

    @property
    def display(self) -> str:
        return self.label or self.name


class EvalSpec(_Model):
    name: str
    scenarios: list[str]  # paths to scenario YAMLs (relative to repo root)
    controllers: list[ControllerSpec]
    split: SeedSplit = "validation"
    n_seeds: int = Field(5, ge=1)
    seed_offset: int = Field(0, ge=0)
    reference: str = "fixed_time"
    sim: SimSpec = SimSpec()
    shield: ShieldSpec = ShieldSpec()
    workers: int = Field(4, ge=1)


def load_yaml(path: str | Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a mapping")
    return data


def load_scenario(path: str | Path) -> ScenarioSpec:
    return ScenarioSpec.model_validate(load_yaml(path))


def load_eval(path: str | Path) -> EvalSpec:
    return EvalSpec.model_validate(load_yaml(path))


# --------------------------------------------------------------------------- RL environment
class RewardSpec(_Model):
    blocked_penalty: float = Field(0.5, ge=0)
    blocked_threshold: float = Field(0.9, gt=0, le=1)
    neighbor_weight: float = Field(0.5, ge=0, le=1)
    gridlock_gamma: float = Field(0.99, gt=0, lt=1)


class EnvSpec(_Model):
    scenarios: list[str] = Field(default_factory=list)
    sim: SimSpec = SimSpec()
    shield: ShieldSpec = ShieldSpec()
    reward: RewardSpec = RewardSpec()
    horizon: float | None = None  # truncate episodes at this simulated time (s)
    forecast: str | None = None  # forecaster checkpoint: adds predicted road fill to each link


# --------------------------------------------------------------------------- PPO training
class PPOSpec(_Model):
    lr: float = Field(3e-4, gt=0)
    gamma: float = Field(0.99, gt=0, lt=1)
    lam: float = Field(0.95, ge=0, le=1)
    clip: float = Field(0.2, gt=0)
    epochs: int = Field(4, ge=1)
    minibatch: int = Field(2048, ge=1)
    ent_coef: float = Field(0.01, ge=0)
    vf_coef: float = Field(0.5, ge=0)
    max_grad_norm: float = Field(0.5, gt=0)
    hidden: int = Field(64, ge=8)
    value_norm: bool = False  # normalise value targets by running return mean/std


class ToySpec(_Model):
    n_agents: int = 4
    length: int = 20


class TrainSpec(_Model):
    name: str
    variant: Literal["ippo", "mappo", "gat"] = "ippo"
    env: EnvSpec | None = None
    toy: ToySpec | None = None
    ppo: PPOSpec = PPOSpec()
    iterations: int = Field(50, ge=1)
    episodes_per_iter: int = Field(8, ge=1)
    workers: int = Field(8, ge=1)
    seed: int = Field(0, ge=0, le=3)  # training seed: weights and its own block of train seeds
    device: Literal["auto", "cpu", "cuda"] = "auto"  # results/bench_ppo.json: GPU faster
    checkpoint_every: int = Field(10, ge=1)
    init_from: str | None = None  # start from this policy's weights (fine-tuning)

    @model_validator(mode="after")
    def _one_env(self) -> TrainSpec:
        if (self.env is None) == (self.toy is None):
            raise ValueError("set exactly one of 'env' or 'toy'")
        return self


class ContinualSpec(_Model):
    """Continuous learning: fine-tune a copy of the active policy, promote it only if better."""

    name: str
    start: str  # checkpoint of the first active policy
    recent: list[str]  # scenarios the active policy is running now
    recent_seeds: list[int]  # train split
    train: TrainSpec  # template: scenarios, name, init_from and seed offset are filled in
    check: list[str]  # fixed validation scenarios of the promotion check
    check_seeds: int = Field(5, ge=2)
    check_offset: int = Field(3_000, ge=0)
    rounds: int = Field(1, ge=1)
    workers: int = Field(8, ge=1)


def load_train(path: str | Path) -> TrainSpec:
    return TrainSpec.model_validate(load_yaml(path))
