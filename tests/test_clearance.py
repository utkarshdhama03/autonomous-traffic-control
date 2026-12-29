"""Clearance: when a link turns green, no vehicle of a conflicting (now red) link is still inside
the junction. Uses the geometric all-red time per signal."""

from __future__ import annotations

from pathlib import Path

from atcs.config import DemandSpec, NetworkSpec, ScenarioSpec, ShieldSpec, SimSpec
from atcs.controllers.base import RandomController
from atcs.evaluation.episode import run_episode
from atcs.signals.clearance import all_red_times, crossing_paths
from atcs.signals.layer import SignalLayer
from atcs.signals.network_signals import load_network_signals
from atcs.sim.runner import SimRunner

GN = "data/networks/greater_noida/signalized.net.xml"


class ClearanceProbe(SignalLayer):
    """Counts conflicting vehicles still inside the junction when a green starts."""

    def on_start(self, runner: SimRunner) -> None:
        super().on_start(runner)
        self.paths = crossing_paths(runner.net_file, self.ns)
        self.violations = 0
        self.green_starts = 0

    def on_step(self, runner: SimRunner) -> None:
        before = dict(self.last_state)
        super().on_step(runner)
        conn = runner.conn
        for tid, new in self.last_state.items():
            old = before.get(tid)
            if old is None:
                continue
            info = self.ns.tls[tid]
            for i in range(info.n_links):
                if not (new[i] in "Gg" and old[i] not in "Gg"):
                    continue
                self.green_starts += 1
                for j in range(info.n_links):
                    if (
                        info.foes[i, j]
                        and new[j] not in "Gg"
                        and any(conn.lane.getLastStepVehicleNumber(p) for p in self.paths[tid][j])
                    ):
                        self.violations += 1


def _run(mode: str, tmp: Path, all_red: float = 2.0) -> ClearanceProbe:
    sc = ScenarioSpec(
        name=f"clear_{mode}",
        network=NetworkSpec(kind="file", path=GN),
        demand=DemandSpec(rate_veh_per_hour=3000, duration=900, profile=[(0.0, 1), (900.0, 1)]),
    )
    sim = SimSpec(end_cap=1800)
    spec = ShieldSpec(all_red_mode=mode, all_red=all_red)  # type: ignore[arg-type]
    layer = ClearanceProbe(RandomController(), sim, spec, seed=4)
    run_episode(sc, 10_040, sim, tmp, hook=layer)
    return layer


def test_geometric_all_red_is_at_least_minimum_and_grows_with_size() -> None:
    ns = load_network_signals(GN)
    t = all_red_times(Path(GN), ns, 2.0)
    assert set(t) == set(ns.tls) and min(t.values()) >= 2.0
    assert max(t.values()) > 2.0  # some junction needs more than the default


def test_no_conflicting_vehicle_inside_when_green_starts(tmp_path: Path) -> None:
    geo = _run("geometric", tmp_path / "geo")
    assert geo.green_starts > 100
    assert geo.violations == 0


def test_probe_detects_missing_clearance(tmp_path: Path) -> None:
    """Sensitivity: without any all-red the probe must find conflicting vehicles inside."""
    none = _run("fixed", tmp_path / "none", all_red=0.0)
    assert none.violations > 0
