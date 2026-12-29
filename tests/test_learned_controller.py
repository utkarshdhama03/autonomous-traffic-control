from __future__ import annotations

from pathlib import Path

from atcs.config import (
    DemandSpec,
    NetworkSpec,
    ScenarioSpec,
    ShieldSpec,
    SimSpec,
    ToySpec,
    TrainSpec,
)
from atcs.controllers.baselines import make_controller
from atcs.evaluation.episode import run_episode
from atcs.rl.ppo import PPOTrainer
from atcs.signals.invariants import check_trace
from atcs.signals.layer import SignalLayer


def test_checkpoint_runs_as_controller_through_shield(tmp_path: Path) -> None:
    tr = PPOTrainer(TrainSpec(name="ck", toy=ToySpec(), device="cpu"), root=tmp_path)
    ckpt = tr.save()
    ctrl = make_controller("ppo", {"checkpoint": str(ckpt)}, "x")
    sc = ScenarioSpec(
        name="lc",
        network=NetworkSpec(kind="irregular", rand_seed=5, tls_layout="incoming"),
        demand=DemandSpec(rate_veh_per_hour=1500, duration=300, profile=[(0.0, 1), (300.0, 1)]),
    )
    sim = SimSpec(end_cap=900)
    layer = SignalLayer(ctrl, sim, ShieldSpec(), seed=3, record=True)
    res = run_episode(sc, 10_030, sim, tmp_path / "w", hook=layer)
    assert res.summary["n_scheduled"] > 0
    assert layer.latencies and max(layer.latencies) < 1000
    for tid in layer.ns.ids:
        rows = [r for r in layer.trace if r[1] == tid]
        info = layer.ns.tls[tid]
        assert all(r[3] is None or 0 <= r[3] < info.n_phases for r in rows)
        assert (
            check_trace(info, layer.shield_specs[tid], [r[2] for r in rows], [r[5] for r in rows])
            == []
        )
