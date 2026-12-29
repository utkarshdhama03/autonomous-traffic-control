from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from atcs.config import DemandSpec, ScenarioSpec, SimSpec
from atcs.evaluation.episode import run_episode
from atcs.sim.runner import TIMING_KEYS, SimRunner


def _strip(summary: dict[str, object]) -> str:
    """Deterministic fields only, serialized so that NaN compares equal to NaN."""
    return json.dumps({k: v for k, v in summary.items() if k not in TIMING_KEYS}, sort_keys=True)


def test_same_seed_identical_metrics(small_scenario: ScenarioSpec, work: Path) -> None:
    a = run_episode(small_scenario, 10_001, SimSpec(), work / "a")
    b = run_episode(small_scenario, 10_001, SimSpec(), work / "b")
    assert _strip(a.summary) == _strip(b.summary)
    assert a.vehicles.equals(b.vehicles)
    c = run_episode(small_scenario, 10_002, SimSpec(), work / "c")
    assert _strip(c.summary) != _strip(a.summary)


def _scheduled_in_route_file(path: Path) -> int:
    return len(re.findall(r"<trip ", path.read_text(encoding="utf-8")))


def test_every_scheduled_vehicle_counted_when_entry_blocked(
    small_scenario: ScenarioSpec, work: Path
) -> None:
    # Far more demand than the boundary can absorb: many vehicles never enter.
    sc = small_scenario.model_copy(
        update={
            "demand": DemandSpec(
                rate_veh_per_hour=12_000, duration=600, profile=[(0.0, 1.0), (600.0, 1.0)]
            )
        }
    )
    sim = SimSpec(end_cap=900)
    res = run_episode(sc, 10_003, sim, work)
    route = next(work.glob("*.rou.xml"))
    n_file = _scheduled_in_route_file(route)
    s = res.summary
    assert s["n_scheduled"] == n_file == len(res.vehicles)
    assert s["n_inserted"] < s["n_scheduled"], "test needs blocked entries"
    never = res.vehicles[~res.vehicles.inserted]
    # never-inserted vehicles are charged from their scheduled depart to the end/cap
    assert (never.time_in_system > 0).all()
    assert (never.end == never.end.iloc[0]).all()
    assert s["mean_time_in_system"] == res.vehicles.time_in_system.mean()


class _AllRed:
    def on_start(self, runner: SimRunner) -> None:
        self.tls = list(runner.conn.trafficlight.getIDList())

    def on_step(self, runner: SimRunner) -> None:
        for t in self.tls:
            n = len(runner.conn.trafficlight.getRedYellowGreenState(t))
            runner.conn.trafficlight.setRedYellowGreenState(t, "r" * n)


def test_gridlock_detected_and_charged_to_cap(small_scenario: ScenarioSpec, work: Path) -> None:
    sim = SimSpec(end_cap=3600, gridlock_window=300)
    res = run_episode(small_scenario, 10_004, sim, work, hook=_AllRed())
    s = res.summary
    assert s["gridlock"] is True
    assert s["sim_end"] < 3600  # stopped early by the no-arrival rule
    unfinished = res.vehicles[~res.vehicles.arrived]
    assert len(unfinished) > 0
    assert (unfinished.end == 3600).all()  # charged up to the cap


def test_standstill_option_keeps_the_cap_rule(
    small_scenario: ScenarioSpec, work: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sim = SimSpec(end_cap=1800, gridlock_window=300, gridlock_requires_standstill=True)
    still = run_episode(small_scenario, 10_004, sim, work / "still", hook=_AllRed()).summary
    assert still["gridlock"] and still["no_arrival_alarm"]
    assert still["sim_end"] < 1800  # nothing moves for a whole window
    # vehicles that keep moving without arriving are cut off by the cap, and still count
    monkeypatch.setattr(SimRunner, "_any_moving", lambda self: True)
    moving = run_episode(small_scenario, 10_004, sim, work / "moving", hook=_AllRed()).summary
    assert moving["gridlock"] and moving["gridlock_time"] == 1800
