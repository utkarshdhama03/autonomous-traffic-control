from __future__ import annotations

import glob
import json
from pathlib import Path

import pandas as pd
import pytest
import sumolib

from atcs.config import (
    ControllerSpec,
    EvalSpec,
    SimSpec,
    load_scenario,
)
from atcs.evaluation.runner import evaluate
from atcs.networks.build import build_network
from atcs.scenarios.demand import build_demand
from atcs.sim.runner import SimRunner

SCENARIOS = sorted(glob.glob("configs/scenarios/*.yaml"))


def test_nine_scenarios_generate(tmp_path: Path) -> None:
    names = set()
    for path in SCENARIOS:
        sc = load_scenario(path)
        names.add(sc.name)
        net = sumolib.net.readNet(str(build_network(sc.network)))
        d1 = build_demand(sc, net, 10_000, tmp_path / f"{sc.name}_1.rou.xml")
        d2 = build_demand(sc, net, 10_000, tmp_path / f"{sc.name}_2.rou.xml")
        assert d1.trips == d2.trips and d1.blockers == d2.blockers
        assert len(d1.trips) > 1000
    assert names == {
        "normal",
        "morning_rush",
        "evening_rush",
        "accident",
        "construction",
        "emergency",
        "bad_weather",
        "public_event",
        "surge",
    }


def test_rush_is_directional_and_time_varying(tmp_path: Path) -> None:
    sc = load_scenario("configs/scenarios/morning_rush.yaml")
    net = sumolib.net.readNet(str(build_network(sc.network)))
    d = build_demand(sc, net, 10_000, tmp_path / "r.rou.xml")
    early = sum(t.depart < 600 for t in d.trips)
    peak = sum(1200 <= t.depart < 1800 for t in d.trips)
    assert peak > 1.5 * early  # profile: mean 0.925 in the first 10 min vs 1.6 at peak
    west = sum(net.getEdge(t.origin).getFromNode().getCoord()[0] < 1 for t in d.trips)
    assert west > 0.35 * len(d.trips)


@pytest.mark.parametrize("name", ["accident", "construction"])
def test_lane_blocking_events_happen(name: str, tmp_path: Path) -> None:
    sc = load_scenario(f"configs/scenarios/{name}.yaml")
    net_file = build_network(sc.network)
    net = sumolib.net.readNet(str(net_file))
    demand = build_demand(sc, net, 10_000, tmp_path / "e.rou.xml")
    (blocker,) = demand.blockers
    runner = SimRunner(net_file, demand, SimSpec(), 10_000, tmp_path)
    runner.start()
    try:
        seen = False
        while runner.time < blocker.start + 30:
            runner.step()
            if blocker.id in runner.conn.vehicle.getIDList():
                seen = True
                assert runner.conn.vehicle.getLaneID(blocker.id) == f"{blocker.edge}_{blocker.lane}"
                assert runner.conn.vehicle.getSpeed(blocker.id) == 0
        assert seen
        if name == "construction":
            lim = runner.conn.lane.getMaxSpeed(f"{blocker.edge}_1")
            assert abs(lim - 13.89 * 0.5) < 0.01
    finally:
        runner.close()


def test_evaluate_writes_run_folder_and_guards_test_split(tmp_path: Path) -> None:
    spec = EvalSpec(
        name="smoke",
        scenarios=["configs/scenarios/normal.yaml"],
        controllers=[ControllerSpec(name="fixed_time"), ControllerSpec(name="max_pressure")],
        split="validation",
        n_seeds=2,
        seed_offset=900,
        sim=SimSpec(end_cap=1500),
        workers=2,
    )
    with pytest.raises(PermissionError):
        evaluate(spec.model_copy(update={"split": "test"}), runs_root=tmp_path)
    run = evaluate(spec, runs_root=tmp_path)
    for f in ("config.yaml", "meta.json", "episodes.parquet", "comparison.md", "summary.json"):
        assert (run / f).exists(), f
    meta = json.loads((run / "meta.json").read_text(encoding="utf-8"))
    assert meta["seeds"] == [10_900, 10_901] and meta["split"] == "validation"
    assert meta["packages"]["libsumo"] == "1.29.0"
    ep = pd.read_parquet(run / "episodes.parquet")
    assert len(ep) == 4 and set(ep.controller) == {"fixed_time", "max_pressure"}
    assert len(list((run / "vehicles").glob("*.parquet"))) == 4
    # cut the row log as a crash would: only the missing episodes are simulated again
    log = run / "rows.jsonl"
    lines = log.read_text(encoding="utf-8").splitlines()
    log.write_text("\n".join([*lines[:3], lines[3][:40]]), encoding="utf-8")
    before = {p: p.stat().st_mtime_ns for p in (run / "vehicles").glob("*.parquet")}
    evaluate(spec, run_dir=run)
    again = pd.read_parquet(run / "episodes.parquet")
    changed = [p for p, t in before.items() if p.stat().st_mtime_ns != t]
    assert len(changed) == 1
    keys = ["controller", "seed", "mean_time_in_system"]
    a, b = (d[keys].sort_values(keys[:2]).reset_index(drop=True) for d in (ep, again))
    pd.testing.assert_frame_equal(a, b)
    with pytest.raises(ValueError):
        evaluate(spec.model_copy(update={"n_seeds": 1}), run_dir=run)
