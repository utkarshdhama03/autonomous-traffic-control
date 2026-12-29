"""Controller interface shared by every controller (conventional and learned)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from atcs.config import ShieldSpec, SimSpec
from atcs.signals.network_signals import NetworkSignals
from atcs.signals.observation import IntersectionObs


@dataclass(frozen=True)
class ControllerContext:
    sim: SimSpec
    shield: ShieldSpec
    seed: int
    net_file: Path


class Controller(ABC):
    """Receives detector observations every decision interval and requests a green phase per
    traffic light. Requesting the current phase means "keep". Controllers never touch SUMO."""

    name: str = "controller"
    forecast_checkpoint: str | None = None  # set: the signal layer adds forecasts to the obs

    def reset(self, ns: NetworkSignals, ctx: ControllerContext) -> None:
        self.ns = ns
        self.ctx = ctx

    @abstractmethod
    def act(self, obs: dict[str, IntersectionObs], t: float) -> dict[str, int]: ...


class RandomController(Controller):
    """Uniformly random phase requests (used for tests and as a sanity baseline)."""

    name = "random"

    def reset(self, ns: NetworkSignals, ctx: ControllerContext) -> None:
        super().reset(ns, ctx)
        self.rng = np.random.default_rng([ctx.seed, 0x5A5A])

    def act(self, obs: dict[str, IntersectionObs], t: float) -> dict[str, int]:
        return {tid: int(self.rng.integers(o.phase_links.shape[0])) for tid, o in obs.items()}
