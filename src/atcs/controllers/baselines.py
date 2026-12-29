"""Conventional controllers. All see the same detector observations and go through the shield."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from atcs.controllers.base import Controller, ControllerContext
from atcs.signals.network_signals import NetworkSignals
from atcs.signals.observation import IntersectionObs

# --------------------------------------------------------------------------- fixed time


class FixedTimeController(Controller):
    """Cycles through the green phases with a fixed green time per phase (no detectors).

    ``plans`` maps TLS id -> list of green seconds per phase (Webster plan, see
    ``atcs.evaluation.webster``). Without a plan every phase gets ``default_green``."""

    name = "fixed_time"

    def __init__(self, plans: dict[str, list[float]] | None = None, default_green: float = 30.0):
        self.plans = plans or {}
        self.default_green = default_green

    def reset(self, ns: NetworkSignals, ctx: ControllerContext) -> None:
        super().reset(ns, ctx)
        self.greens = {
            tid: list(self.plans.get(tid, [self.default_green] * info.n_phases))
            for tid, info in ns.tls.items()
        }
        for tid, g in self.greens.items():
            if len(g) != ns.tls[tid].n_phases:
                raise ValueError(
                    f"plan for {tid} has {len(g)} greens, expected {ns.tls[tid].n_phases}"
                )

    def act(self, obs: dict[str, IntersectionObs], t: float) -> dict[str, int]:
        out = {}
        for tid, o in obs.items():
            n = o.phase_links.shape[0]
            if o.in_transition:
                out[tid] = o.phase
            elif o.time_in_phase + 1e-6 >= self.greens[tid][o.phase]:
                out[tid] = (o.phase + 1) % n
            else:
                out[tid] = o.phase
        return out


# --------------------------------------------------------------------------- actuated


class ActuatedController(Controller):
    """Gap-out / max-out actuation in a fixed phase order, skipping phases without demand.

    At each decision after the shield's minimum green: the phase gaps out when at most
    ``gap_vehicles`` vehicles are still approaching (moving within detector range) on the lanes
    it serves, and maxes out after ``max_out`` seconds. The next phase is the next one in order
    whose exclusively served links have vehicles."""

    name = "actuated"

    def __init__(self, max_out: float = 40.0, gap_vehicles: int = 0, min_green: float = 10.0):
        self.max_out = max_out
        self.gap_vehicles = gap_vehicles
        self.min_green = min_green

    def act(self, obs: dict[str, IntersectionObs], t: float) -> dict[str, int]:
        out = {}
        for tid, o in obs.items():
            out[tid] = self._decide(o)
        return out

    def _decide(self, o: IntersectionObs) -> int:
        if o.in_transition or o.time_in_phase + 1e-6 < self.min_green:
            return o.phase
        pl = o.phase_links
        cur = pl[o.phase]
        approaching = _lane_sum(o, cur, o.approach)
        if approaching > self.gap_vehicles and o.time_in_phase + 1e-6 < self.max_out:
            return o.phase  # extend
        n = pl.shape[0]
        demand = o.queue + o.approach
        for k in range(1, n):
            q = (o.phase + k) % n
            if demand[pl[q] & ~cur].sum() > 0:
                return q
        return o.phase


def _lane_sum(o: IntersectionObs, mask: np.ndarray, values: np.ndarray) -> float:
    """Sum a per-lane quantity over the distinct incoming lanes of the masked links (links that
    share a lane report the same lane value, so each lane counts once)."""
    per_lane = {int(o.in_lane_idx[i]): float(values[i]) for i in np.flatnonzero(mask)}
    return float(sum(per_lane.values()))


# --------------------------------------------------------------------------- max pressure


class MaxPressureController(Controller):
    """Max-pressure: pick the phase with the largest sum over its links of
    (vehicles on the incoming lane within detector range - halting vehicles on the outgoing
    lane). The downstream term is the queue waiting on the outgoing lane, not every vehicle on
    its first stretch: just-discharged vehicles driving away are not a downstream queue
    (counting them made the controller leave a phase right after it started to discharge).

    ``space_threshold`` (variant with downstream-space check): links whose outgoing lane is at
    least this full (occupancy = vehicles / capacity) contribute nothing, so green is not given
    to movements that cannot discharge. ``margin``: switch only if the best phase beats the
    current one by more than this many vehicles."""

    name = "max_pressure"

    def __init__(
        self, space_threshold: float | None = None, margin: float = 0.0, downstream: str = "queue"
    ):
        if downstream not in ("queue", "first_stretch"):
            raise ValueError(f"unknown downstream measure {downstream}")
        self.space_threshold = space_threshold
        self.margin = margin
        # "first_stretch" (all vehicles near the start of the outgoing lane) is the pre-fix
        # measure, kept only to reproduce the diagnosis in results/switching_single4p.json
        self.downstream = downstream
        if space_threshold is not None:
            self.name = "max_pressure_space"

    def act(self, obs: dict[str, IntersectionObs], t: float) -> dict[str, int]:
        return {tid: self._decide(o) for tid, o in obs.items()}

    def pressures(self, o: IntersectionObs) -> np.ndarray:
        down = o.out_queue if self.downstream == "queue" else o.out_count
        link_p = (o.queue + o.approach) - down
        if self.space_threshold is not None:
            full = (o.out_count / o.out_cap) >= self.space_threshold
            link_p = np.where(full, 0.0, link_p)
        return np.asarray(o.phase_links.astype(float) @ link_p)

    def _decide(self, o: IntersectionObs) -> int:
        if o.in_transition:
            return o.phase
        p = self.pressures(o)
        best = int(np.argmax(p))
        if p[best] > p[o.phase] + self.margin:
            return best
        return o.phase


# --------------------------------------------------------------------------- registry


def make_controller(name: str, params: dict[str, Any], scenario: str) -> Controller:
    """Build a controller. ``params["tuned"]`` = path of a tuned.yaml whose best parameters for
    this controller are used (explicit params override them)."""
    params = dict(params)
    tuned = params.pop("tuned", None)
    if tuned is not None:
        import yaml

        best = yaml.safe_load(Path(tuned).read_text(encoding="utf-8"))["best"]
        if name not in best:
            raise KeyError(f"{tuned} has no tuned parameters for {name}")
        params = {**best[name], **params}
        if name == "fixed_time" and "plans_dir" in best[name]:
            # Webster plans live next to tuned.yaml; the stored path may be OS-specific.
            params["plans_dir"] = str(Path(tuned).parent)
    if name == "fixed_time":
        plans_dir = params.pop("plans_dir", None)
        plans = None
        if plans_dir is not None:
            path = Path(plans_dir) / f"webster_{scenario}.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            mult = float(params.pop("cycle_multiplier", data.get("cycle_multiplier", 1.0)))
            plans = data["plans"][f"{mult:g}"]
        else:
            params.pop("cycle_multiplier", None)
        return FixedTimeController(plans=plans, **params)
    if name == "actuated":
        return ActuatedController(**params)
    if name == "max_pressure":
        return MaxPressureController(space_threshold=None, **params)
    if name == "max_pressure_space":
        params.setdefault("space_threshold", 0.8)
        return MaxPressureController(**params)
    if name == "ppo":
        from atcs.controllers.learned import LearnedController

        return LearnedController(params["checkpoint"])
    if name == "random":
        from atcs.controllers.base import RandomController

        return RandomController()
    raise ValueError(f"unknown controller {name}")
