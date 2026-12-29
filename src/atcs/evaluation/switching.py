"""Switching diagnostics: how often each controller changes phase and how much of the time the
signal shows no green (yellow + all-red), on one scenario with its tuned parameters.

``uv run python -m atcs.evaluation.switching`` writes ``results/switching_single4p.json``.
"""

from __future__ import annotations

import itertools
import json
import multiprocessing as mp
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from atcs.config import ScenarioSpec, ShieldSpec, SimSpec
from atcs.controllers.baselines import make_controller
from atcs.evaluation.episode import run_episode
from atcs.seeds import seeds_for
from atcs.signals.layer import SignalLayer

SCENARIO = "configs/scenarios/single/single4p_high.yaml"
TUNED = "results/tuning_single4p/tuned.yaml"
OUT = Path("results/switching_single4p.json")


def _one(args: tuple[str, str, str, dict[str, Any], int]) -> dict[str, Any]:
    sc_path, label, ctrl, params, seed = args
    sc = ScenarioSpec.model_validate(yaml.safe_load(Path(sc_path).read_text(encoding="utf-8")))
    sim = SimSpec()
    layer = SignalLayer(
        make_controller(ctrl, params, sc.name), sim, ShieldSpec(), seed, record=True
    )
    work = Path("cache") / "switching" / f"{sc.name}_{ctrl}_{seed}"
    res = run_episode(sc, seed, sim, work, hook=layer)
    states = [st for (_, _, st, *_rest) in layer.trace]
    info = layer.ns.tls[layer.trace[0][1]]
    shown = Counter(info.phases.index(st) for st in states if st in info.phases)
    n_green = sum(shown.values())
    no_green = np.array([("G" not in s and "g" not in s) for s in states])
    yellow_on = sum(1 for a, b in itertools.pairwise(states) if "y" in b and "y" not in a)
    greens = []  # lengths of uninterrupted green displays
    run = 0
    for ng in no_green:
        if ng:
            if run:
                greens.append(run)
            run = 0
        else:
            run += 1
    if run:
        greens.append(run)
    dt = sim.step_length
    return {
        "controller": label,
        "params": params,
        "seed": seed,
        "mean_time_in_system": res.summary["mean_time_in_system"],
        "gridlock": bool(res.summary["gridlock"]),
        "sim_s": len(states) * dt,
        "switches": yellow_on,
        "switches_per_hour": yellow_on / (len(states) * dt) * 3600,
        "mean_green_s": float(np.mean(greens)) * dt if greens else 0.0,
        "no_green_share": float(no_green.mean()),
        "phases": info.phases,
        "green_share_by_phase": {str(k): round(v / n_green, 3) for k, v in sorted(shown.items())},
    }


def main(n_seeds: int = 5, offset: int = 100) -> dict[str, Any]:
    tuned = yaml.safe_load(Path(TUNED).read_text(encoding="utf-8"))["best"]
    seeds = seeds_for("validation", n_seeds, offset)
    variants: dict[str, tuple[str, dict[str, Any]]] = {
        "fixed_time": ("fixed_time", {"tuned": TUNED}),
        "actuated": ("actuated", {"tuned": TUNED}),
        "max_pressure": ("max_pressure", {"tuned": TUNED}),
        # pre-fix downstream measure, at the margin tuned for it before the fix (0)
        "max_pressure_prefix": ("max_pressure", {"margin": 0, "downstream": "first_stretch"}),
    }
    jobs = [(SCENARIO, k, c, p, s) for k, (c, p) in variants.items() for s in seeds]
    with mp.get_context("spawn").Pool(2) as pool:
        rows = pool.map(_one, jobs)
    summary: dict[str, Any] = {}
    for c in variants:
        r = [x for x in rows if x["controller"] == c]
        summary[c] = {
            k: round(float(np.mean([x[k] for x in r])), 3)
            for k in (
                "mean_time_in_system",
                "switches_per_hour",
                "mean_green_s",
                "no_green_share",
            )
        }
        summary[c]["params"] = tuned.get(c) if "tuned" in variants[c][1] else variants[c][1]
        summary[c]["green_share_by_phase"] = {
            k: round(float(np.mean([x["green_share_by_phase"].get(k, 0.0) for x in r])), 3)
            for k in sorted({k for x in r for k in x["green_share_by_phase"]})
        }
        summary[c]["phases"] = r[0].get("phases")
    report = {"scenario": SCENARIO, "seeds": seeds, "summary": summary, "runs": rows}
    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    print(json.dumps(main(*(int(a) for a in sys.argv[1:]))["summary"], indent=2))
