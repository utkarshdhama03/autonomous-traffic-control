"""Integrated: random controller + manual override + emergency priority, through SUMO."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import pytest

from atcs.config import (
    DemandSpec,
    EmergencySpec,
    NetworkSpec,
    ScenarioSpec,
    ShieldSpec,
    SimSpec,
)
from atcs.controllers.base import RandomController
from atcs.evaluation.episode import run_episode
from atcs.networks.build import build_network
from atcs.signals.invariants import check_trace
from atcs.signals.layer import SignalLayer
from atcs.signals.network_signals import load_network_signals
from atcs.signals.override import ManualOverride
from atcs.sim.runner import SimRunner

NETS = {
    "right": NetworkSpec(rows=3, cols=3, block_length=150),
    "left": NetworkSpec(rows=3, cols=3, block_length=150, lefthand=True),
    "irregular": NetworkSpec(kind="irregular", rand_seed=5, tls_layout="incoming"),
    "greater_noida": NetworkSpec(
        kind="file", path="data/networks/greater_noida/signalized.net.xml"
    ),
}


class CheckedLayer(SignalLayer):
    """Also verifies that SUMO shows exactly the state the shield wrote, and scripts holds."""

    mismatches = 0

    def on_step(self, runner: SimRunner) -> None:
        for tid, st in self.last_state.items():
            if runner.conn.trafficlight.getRedYellowGreenState(tid) != st:
                self.mismatches += 1
        t = runner.time
        tids = self.ns.ids
        if t == 100:
            self.override.hold(tids[0], self.ns.tls[tids[0]].n_phases - 1, t)
        if t == 250:
            self.override.release(tids[0], t)
        super().on_step(runner)


@pytest.mark.parametrize("name", sorted(NETS))
def test_random_controller_trace_is_safe(name: str, tmp_path: Path) -> None:
    sc = ScenarioSpec(
        name=f"layer_{name}",
        network=NETS[name],
        demand=DemandSpec(rate_veh_per_hour=1800, duration=600, profile=[(0.0, 1), (600.0, 1)]),
        events=[EmergencySpec(per_hour=60)],
    )
    sim = SimSpec(end_cap=1200)
    shield = ShieldSpec()
    layer = CheckedLayer(RandomController(), sim, shield, seed=1, record=True)
    res = run_episode(sc, 10_010, sim, tmp_path, hook=layer)
    assert res.summary["n_scheduled"] > 0
    assert layer.mismatches == 0
    by_tls: dict[str, list[str]] = defaultdict(list)
    others: dict[str, list[bool]] = defaultdict(list)
    sources = defaultdict(set)
    for _t, tid, st, _req, src, ow in layer.trace:
        by_tls[tid].append(st)
        others[tid].append(ow)
        sources[tid].add(src)
    ns = layer.ns
    for tid, states in by_tls.items():
        assert check_trace(ns.tls[tid], layer.shield_specs[tid], states, others[tid]) == [], tid
    assert "override" in sources[ns.ids[0]]
    assert any("emergency" in s for s in sources.values()), "no emergency request happened"
    assert [e["action"] for e in layer.override.log] == ["hold", "auto"]


def test_override_beats_emergency_and_goes_through_yellow(tmp_path: Path) -> None:
    sc = ScenarioSpec(
        name="override",
        network=NETS["right"],
        demand=DemandSpec(rate_veh_per_hour=1200, duration=300, profile=[(0.0, 1), (300.0, 1)]),
        events=[EmergencySpec(per_hour=200)],
    )
    sim = SimSpec(end_cap=600)
    net = load_network_signals(build_network(sc.network))
    tid = net.ids[0]
    ov = ManualOverride()
    ov.hold(tid, 1, 0.0)
    layer = SignalLayer(RandomController(), sim, ShieldSpec(), seed=2, override=ov, record=True)
    run_episode(sc, 10_011, sim, tmp_path, hook=layer)
    rows = [r for r in layer.trace if r[1] == tid]
    assert all(r[4] == "override" for r in rows)
    states = [r[2] for r in rows]
    info = net.tls[tid]
    # starts in phase 0, must reach the held phase 1 via yellow and all-red, then stay unless
    # the shield's max green forces a switch
    first_hold = states.index(info.phases[1])
    spec = layer.shield_specs[tid]
    assert first_hold == spec.min_green + spec.yellow + spec.all_red
    assert any("y" in s for s in states[:first_hold])
    assert check_trace(info, spec, states, [r[5] for r in rows]) == []
