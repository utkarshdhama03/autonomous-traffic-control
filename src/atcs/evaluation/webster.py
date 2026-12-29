"""Fixed-time plans by Webster's method, from movement flows measured on tuning seeds.

Flows: vehicles are routed by SUMO at insertion on free-flow times, so their routes do not depend
on the controller. A calibration run (equal 30 s greens) records every departing vehicle's route
and counts movements (from edge -> to edge) at each signal.

Per signal: y_p = max over movements served in phase p of flow / saturation flow (1800 veh/h per
protected lane, 900 per permissive lane), Y = sum y_p, lost time L = phases x (yellow + all-red),
C0 = (1.5 L + 5) / (1 - Y), greens split in proportion to y_p, rounded to the 5 s decision grid
and clamped to [min green, max green]. Cycle multipliers are tuned on validation seeds.
"""

from __future__ import annotations

import itertools
import json
import math
from collections import Counter
from pathlib import Path
from typing import Any

from atcs.config import ShieldSpec, SimSpec, load_scenario
from atcs.controllers.baselines import FixedTimeController
from atcs.signals.layer import SignalLayer
from atcs.signals.network_signals import NetworkSignals, TLSInfo
from atcs.sim.runner import SimRunner

SAT_PROTECTED = 1800.0
SAT_PERMISSIVE = 900.0
MULTIPLIERS = (0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0)
C_MAX = 180.0


class RouteCounter(SignalLayer):
    def on_start(self, runner: SimRunner) -> None:
        super().on_start(runner)
        self.moves: dict[tuple[str, str], str] = {}
        for tid, info in self.ns.tls.items():
            for links in info.links:
                for ln in links:
                    self.moves[(ln.from_edge, ln.to_edge)] = tid
        self.counts: Counter[tuple[str, str, str]] = Counter()

    def on_step(self, runner: SimRunner) -> None:
        for vid in self.conn.simulation.getDepartedIDList():
            route = self.conn.vehicle.getRoute(vid)
            for a, b in itertools.pairwise(route):
                tid = self.moves.get((a, b))
                if tid is not None:
                    self.counts[(tid, a, b)] += 1
        super().on_step(runner)


def _calibrate_one(args: tuple[str, int, str]) -> dict[str, float]:
    from atcs.evaluation.episode import run_episode

    scenario_path, seed, work = args
    sc = load_scenario(scenario_path)
    sim = SimSpec()
    layer = RouteCounter(FixedTimeController(default_green=30.0), sim, ShieldSpec(), seed)
    run_episode(sc, seed, sim, Path(work), hook=layer)
    return {"|".join(k): float(v) for k, v in layer.counts.items()}


def webster_greens(
    info: TLSInfo, flows: dict[tuple[str, str], float], shield: ShieldSpec, multiplier: float
) -> tuple[list[float], dict[str, float]]:
    n = info.n_phases
    lost = n * (shield.yellow + shield.all_red)
    ys = []
    for p in range(n):
        best = 0.0
        state = info.phases[p]
        caps: dict[tuple[str, str], float] = {}
        for i, links in enumerate(info.links):
            if state[i] not in "Gg":
                continue
            ln = links[0]
            key = (ln.from_edge, ln.to_edge)
            caps[key] = caps.get(key, 0.0) + (SAT_PROTECTED if state[i] == "G" else SAT_PERMISSIVE)
        for key, cap in caps.items():
            best = max(best, flows.get(key, 0.0) / cap)
        ys.append(best)
    total_y = sum(ys)
    c0 = C_MAX if total_y >= 0.95 else (1.5 * lost + 5.0) / (1.0 - total_y)
    cycle = min(
        C_MAX, max(n * (shield.min_green + shield.yellow + shield.all_red), multiplier * c0)
    )
    eff = cycle - lost
    greens = []
    for y in ys:
        g = eff * (y / total_y) if total_y > 0 else eff / n
        g = 5.0 * math.ceil(g / 5.0 - 1e-9)
        greens.append(float(min(shield.max_green, max(shield.min_green, g))))
    return greens, {"Y": total_y, "C0": c0, "cycle": cycle, "lost": lost}


def calibrate(
    scenario_path: str,
    seeds: list[int],
    ns: NetworkSignals,
    out_dir: Path,
    workers: int,
    shield: ShieldSpec | None = None,
) -> Path:
    import multiprocessing as mp

    shield = shield or ShieldSpec()
    sc = load_scenario(scenario_path)
    jobs = [
        (scenario_path, s, str(Path("cache") / "scratch" / f"webster_{sc.name}_{s}")) for s in seeds
    ]
    if workers > 1:
        with mp.get_context("spawn").Pool(min(workers, len(jobs))) as pool:
            results = pool.map(_calibrate_one, jobs)
    else:
        results = [_calibrate_one(j) for j in jobs]
    hours = sc.demand.duration / 3600.0
    total: Counter[str] = Counter()
    for r in results:
        total.update(r)
    flows_by_tls: dict[str, dict[tuple[str, str], float]] = {}
    for key, v in total.items():
        tid, a, b = key.split("|")
        flows_by_tls.setdefault(tid, {})[(a, b)] = v / len(results) / hours
    plans: dict[str, dict[str, list[float]]] = {}
    diag: dict[str, dict[str, Any]] = {}
    specs = {tid: shield for tid in ns.tls}
    if shield.all_red_mode == "geometric":
        from atcs.networks.build import build_network
        from atcs.signals.clearance import all_red_times

        times = all_red_times(build_network(sc.network), ns, shield.all_red)
        specs = {tid: shield.model_copy(update={"all_red": times[tid]}) for tid in ns.tls}
    for m in MULTIPLIERS:
        plans[f"{m:g}"] = {}
        for tid, info in ns.tls.items():
            g, d = webster_greens(info, flows_by_tls.get(tid, {}), specs[tid], m)
            plans[f"{m:g}"][tid] = g
            if m == 1.0:
                diag[tid] = d
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"webster_{sc.name}.json"
    out.write_text(
        json.dumps(
            {
                "scenario": sc.name,
                "seeds": seeds,
                "saturation_veh_h": {"protected": SAT_PROTECTED, "permissive": SAT_PERMISSIVE},
                "diagnostics": diag,
                "plans": plans,
            },
            indent=1,
        ),
        encoding="utf-8",
    )
    return out
