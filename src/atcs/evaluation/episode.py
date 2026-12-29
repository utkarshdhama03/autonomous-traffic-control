"""Prepare and run one episode (scenario x seed x controller)."""

from __future__ import annotations

from pathlib import Path

import sumolib

from atcs.config import ScenarioSpec, SimSpec
from atcs.networks.build import build_network
from atcs.scenarios.demand import Demand, build_demand
from atcs.sim.runner import EpisodeResult, SimRunner, StepHook


def prepare(scenario: ScenarioSpec, seed: int, work_dir: Path) -> tuple[Path, Demand]:
    net_file = build_network(scenario.network)
    net = sumolib.net.readNet(str(net_file))
    work_dir.mkdir(parents=True, exist_ok=True)
    demand = build_demand(scenario, net, seed, work_dir / f"{scenario.name}_{seed}.rou.xml")
    return net_file, demand


def run_episode(
    scenario: ScenarioSpec,
    seed: int,
    sim: SimSpec,
    work_dir: Path,
    hook: StepHook | None = None,
    gui: bool = False,
) -> EpisodeResult:
    net_file, demand = prepare(scenario, seed, work_dir)
    runner = SimRunner(
        net_file, demand, sim, seed, work_dir, gui=gui, demand_duration=scenario.demand.duration
    )
    return runner.run(hook)
