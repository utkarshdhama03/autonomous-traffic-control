"""Greater Noida demand: scale synthetic trips to published counts and report simulated vs
counted flow at each count location (``configs/demand/greater_noida_counts.yaml``).

1. Run "current" at an initial rate (train seeds) and measure the flow at the calibration
   location; flows scale linearly with demand while the network is not saturated, so
   base rate = initial rate x counted / simulated.
2. Run the base rate on both versions and report simulated vs counted at every location.
3. Write the scenario files for each demand level and version.
"""

from __future__ import annotations

import itertools
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import sumolib
import yaml

from atcs.config import DemandSpec, NetworkSpec, ScenarioSpec, ShieldSpec, SimSpec
from atcs.controllers.baselines import FixedTimeController
from atcs.evaluation.episode import run_episode
from atcs.networks.geo import lonlat_to_xy
from atcs.scenarios.demand import PCU
from atcs.seeds import seeds_for
from atcs.signals.layer import SignalLayer
from atcs.sim.runner import SimRunner, StepHook

COUNTS = Path("configs/demand/greater_noida_counts.yaml")
GN_NET = "data/networks/greater_noida/{v}.net.xml"
OUT = Path("results/greater_noida")
SURGE = [(0.0, 1.0), (1499.0, 1.0), (1500.0, 2.0), (2100.0, 2.0), (2101.0, 1.0), (3600.0, 1.0)]
SCEN_DIR = Path("configs/scenarios/greater_noida")


def location_edges(net_file: Path, loc: dict[str, Any]) -> list[str]:
    net = sumolib.net.readNet(str(net_file))
    cx, cy = lonlat_to_xy(net_file, *loc["point"])
    r = float(loc["radius_m"])
    out = []
    for e in net.getEdges():
        if e.getFunction() == "internal":
            continue
        if loc.get("types") and e.getType() not in loc["types"]:
            continue
        shape = e.getShape()
        if loc["kind"] == "section":
            if min(_seg_point(a, b, (cx, cy)) for a, b in itertools.pairwise(shape)) <= r:
                out.append(e.getID())
        else:  # junction: edges that end inside the radius and start outside it
            if math.dist(shape[-1], (cx, cy)) <= r and math.dist(shape[0], (cx, cy)) > r:
                out.append(e.getID())
    if not out:
        raise ValueError(f"no edges for count location {loc['name']}")
    return sorted(out)


def _seg_point(a: tuple[float, float], b: tuple[float, float], p: tuple[float, float]) -> float:
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    t = 0.0 if dx == dy == 0 else ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    return math.dist(p, (ax + t * dx, ay + t * dy))


class FlowCounter:
    """Records when each vehicle is first seen on each count location's edges."""

    def __init__(self, edges: dict[str, list[str]], inner: StepHook | None = None) -> None:
        self.edges = edges
        self.inner = inner
        self.first_seen: dict[str, dict[str, float]] = {k: {} for k in edges}

    def on_start(self, runner: SimRunner) -> None:
        if self.inner is not None:
            self.inner.on_start(runner)

    def on_step(self, runner: SimRunner) -> None:
        if self.inner is not None:
            self.inner.on_step(runner)
        t = runner.time
        for loc, edges in self.edges.items():
            seen = self.first_seen[loc]
            for e in edges:
                for v in runner.conn.edge.getLastStepVehicleIDs(e):
                    seen.setdefault(v, t)


def _measure_one(args: tuple[str, float, dict[str, Any], int]) -> dict[str, tuple[float, float]]:
    version, rate, counts, seed = args
    net = Path(GN_NET.format(v=version))
    edges = {loc["name"]: location_edges(net, loc) for loc in counts["locations"]}
    t0, t1 = counts["calibration"]["window_s"]
    sc = _scenario(version, rate, counts, "calib")
    sim = SimSpec(end_cap=7200)
    inner = None
    if version == "signalized":
        inner = SignalLayer(FixedTimeController(default_green=30.0), sim, ShieldSpec(), seed)
    counter = FlowCounter(edges, inner)
    work = Path("cache") / "gn_calib" / f"{version}_{seed}_{int(rate)}"
    res = run_episode(sc, seed, sim, work, counter)
    vtype = dict(zip(res.vehicles.id, res.vehicles.vtype, strict=True))
    out = {}
    scale = 3600.0 / (t1 - t0)
    for loc, seen in counter.first_seen.items():
        ids = [v for v, ts in seen.items() if t0 <= ts < t1 and v in vtype]
        out[loc] = (len(ids) * scale, sum(PCU[vtype[v]] for v in ids) * scale)
    return out


def _measure(
    version: str, rate: float, seeds: list[int], counts: dict[str, Any]
) -> dict[str, dict[str, Any]]:
    import multiprocessing as mp

    with mp.get_context("spawn").Pool(len(seeds)) as pool:
        per_seed = pool.map(_measure_one, [(version, rate, counts, s) for s in seeds])
    return {
        loc: {
            "veh_per_h": float(np.mean([r[loc][0] for r in per_seed])),
            "pcu_per_h": float(np.mean([r[loc][1] for r in per_seed])),
            "veh_per_h_by_seed": [round(r[loc][0], 1) for r in per_seed],
        }
        for loc in per_seed[0]
    }


def _scenario(version: str, rate: float, counts: dict[str, Any], name: str) -> ScenarioSpec:
    return ScenarioSpec(
        name=f"gn_{name}_{version}",
        network=NetworkSpec(kind="file", path=GN_NET.format(v=version)),
        demand=DemandSpec(
            rate_veh_per_hour=rate,
            vehicle_mix={k: float(v) for k, v in counts["vehicle_mix"].items()},
            terminal_weight="lanes",
            terminal_type_weights={
                k: float(v) for k, v in counts.get("terminal_type_weights", {}).items()
            },
        ),
    )


def _target(loc: dict[str, Any]) -> float:
    vals = list(loc["counts"]["veh_per_h"].values())
    return float(np.mean(vals))


def calibrate_greater_noida() -> dict[str, Any]:
    """Scan total demand, measure the flow at the calibration location on "current", and pick
    the base rate whose flow is closest to the count (linear interpolation between scan points).
    If the count is above the largest flow the network carries, the base rate is the one with the
    largest flow and ``reached_within_tolerance`` is false."""
    counts = yaml.safe_load(COUNTS.read_text(encoding="utf-8"))
    cal = counts["calibration"]
    seeds = seeds_for(cal["seeds_split"], cal["n_seeds"])
    loc = next(x for x in counts["locations"] if x.get("calibrate"))
    target = _target(loc)
    history: list[dict[str, float]] = []
    for rate in cal["scan_rates_veh_per_hour"]:
        sim = _measure("current", float(rate), seeds, counts)[loc["name"]]["veh_per_h"]
        history.append({"rate_veh_per_hour": float(rate), "simulated_veh_per_h": round(sim, 1)})
    flows = [h["simulated_veh_per_h"] for h in history]
    # first local maximum: the highest demand before the flow first drops (beyond it at least
    # one bottleneck is active and the flow-demand curve becomes unstable)
    peak = next((i for i in range(len(flows) - 1) if flows[i + 1] < flows[i]), len(flows) - 1)
    reached = max(flows[: peak + 1]) >= target * (1 - cal["tolerance"])
    base = history[peak]["rate_veh_per_hour"]
    rule = "interpolated to the count" if reached else "first local maximum of the flow curve"
    if reached:  # first crossing of the target on the rising part of the curve
        for a, b in itertools.pairwise(history[: peak + 1]):
            fa, fb = a["simulated_veh_per_h"], b["simulated_veh_per_h"]
            if fa <= target <= fb and fb > fa:
                ra, rb = a["rate_veh_per_hour"], b["rate_veh_per_hour"]
                base = round(ra + (target - fa) * (rb - ra) / (fb - fa), -1)
                break
    check = {v: _measure(v, base, seeds, counts) for v in ("current", "signalized")}
    rows = []
    for x in counts["locations"]:
        c = x["counts"]
        for v in ("current", "signalized"):
            s = check[v][x["name"]]
            rows.append(
                {
                    "location": x["name"],
                    "version": v,
                    "counted_veh_per_h": c.get("veh_per_h"),
                    "counted_pcu_per_h": c.get("pcu_per_h"),
                    "simulated_veh_per_h": round(s["veh_per_h"], 1),
                    "simulated_pcu_per_h": round(s["pcu_per_h"], 1),
                    "simulated_veh_per_h_by_seed": s["veh_per_h_by_seed"],
                }
            )
    report = {
        "calibration_location": loc["name"],
        "target_veh_per_h": target,
        "reached_within_tolerance": reached,
        "search": history,
        "base_rate_veh_per_hour": base,
        "base_rate_rule": rule,
        "seeds": seeds,
        "signalized_controller": "fixed_time, 30 s greens (untuned), geometric all-red",
        "levels": counts["levels"],
        "comparison": rows,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "demand_calibration.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def write_scenarios() -> dict[str, Any]:
    """Scenario files from the base chosen by ``gn_base_scan`` (not from the calibration, whose
    flow never reaches the count)."""
    from atcs.evaluation.gn_base_scan import OUT as SCAN
    from atcs.evaluation.gn_base_scan import choose_base

    base = choose_base(json.loads(SCAN.read_text(encoding="utf-8")))
    if base is None:
        raise ValueError(f"{SCAN}: no demand level clears in every run")
    counts = yaml.safe_load(COUNTS.read_text(encoding="utf-8"))
    _write_scenarios(base, counts)
    return {"base_rate_veh_per_hour": base, "levels": counts["levels"]}


def _write_scenarios(base: float, counts: dict[str, Any]) -> None:
    SCEN_DIR.mkdir(parents=True, exist_ok=True)
    for level, factor in {**counts["levels"], "surge": 1.0}.items():
        for v in ("current", "signalized"):
            sc = _scenario(v, round(base * factor, 1), counts, level)
            if level == "surge":  # demand doubles for ten minutes, as on the other networks
                demand = sc.demand.model_copy(update={"profile": SURGE})
                sc = sc.model_copy(update={"demand": demand})
            header = "\n".join(
                [
                    "# Generated by `uv run atcs gn-scenarios` (do not edit by hand).",
                    f"# Base rate {base} veh/h from results/greater_noida/base_scan.json:",
                    "# capacity-limited, below the published count.",
                    f"# Level '{level}' = {factor} x base.",
                    "# Trips are synthetic: what-if simulation, not a real-world prediction.",
                    "",
                ]
            )
            body = yaml.safe_dump(sc.model_dump(mode="json"), sort_keys=False)
            (SCEN_DIR / f"{level}_{v}.yaml").write_text(header + body, encoding="utf-8")
