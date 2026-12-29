"""Baseline tuning on validation seeds (never test seeds).

Fixed-time: Webster plans from calibration flows, cycle multiplier tuned. Other baselines: a
small grid search. The objective is the mean over scenarios of the mean time in system (every
scheduled vehicle, unfinished ones charged to the cap), so gridlock is penalised directly.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from atcs.config import ControllerSpec, EvalSpec, ShieldSpec, SimSpec, load_scenario
from atcs.evaluation.runner import build_jobs, git_info, run_jobs
from atcs.evaluation.webster import MULTIPLIERS, calibrate
from atcs.networks.build import build_network
from atcs.seeds import seeds_for
from atcs.signals.network_signals import load_network_signals

TUNING_DIR = Path("results") / "tuning"


def grids(plans_dir: str) -> dict[str, list[dict[str, Any]]]:
    return {
        "fixed_time": [{"plans_dir": plans_dir, "cycle_multiplier": m} for m in MULTIPLIERS],
        "actuated": [
            {"max_out": mo, "gap_vehicles": g} for mo in (10, 15, 20, 30, 45, 60) for g in (0, 1, 2)
        ],
        "max_pressure": [{"margin": m} for m in (0, 1, 2, 4, 8)],
        "max_pressure_space": [
            {"space_threshold": th, "margin": m} for th in (0.3, 0.5, 0.7, 0.9) for m in (0, 2, 4)
        ],
    }


def tune(
    scenarios: list[str],
    n_seeds: int,
    seed_offset: int,
    workers: int,
    out_dir: Path = TUNING_DIR,
    families: list[str] | None = None,
    shield: ShieldSpec | None = None,
) -> Path:
    """Tune every controller family, or only ``families`` (merged into an existing tuned.yaml).
    ``shield`` must match the one the tuned controllers are evaluated with (default: geometric
    all-red). Webster plans are only (re)computed when fixed-time is tuned."""
    shield = shield or ShieldSpec()
    seeds = seeds_for("validation", n_seeds, seed_offset)
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    if families is None or "fixed_time" in families:
        for sc_path in scenarios:
            net = build_network(load_scenario(sc_path).network)
            calibrate(sc_path, seeds, load_network_signals(net), out_dir, workers, shield=shield)
        print(f"webster calibration done ({time.perf_counter() - t0:.0f} s)", flush=True)

    controllers: list[ControllerSpec] = []
    for name, grid in grids(out_dir.as_posix()).items():
        if families is not None and name not in families:
            continue
        for i, params in enumerate(grid):
            controllers.append(ControllerSpec(name=name, label=f"{name}#{i}", params=params))
    real_map = any(load_scenario(p).network.kind == "file" for p in scenarios)
    spec = EvalSpec(
        name="tuning",
        scenarios=scenarios,
        controllers=controllers,
        split="validation",
        n_seeds=n_seeds,
        seed_offset=seed_offset,
        sim=SimSpec(gridlock_requires_standstill=real_map),
        shield=shield,
        workers=workers,
    )
    jobs = build_jobs(spec, seeds, out_dir, Path("cache") / "scratch" / "tuning", False)
    print(f"tuning: {len(jobs)} episodes on {workers} workers", flush=True)
    # finished episodes are kept, so an interrupted tuning continues; any change starts afresh
    plans = [p.read_text(encoding="utf-8") for p in sorted(out_dir.glob("webster_*.json"))]
    specs = [load_scenario(p).model_dump_json() for p in scenarios]
    key = hashlib.sha256(
        json.dumps([jobs, plans, specs, git_info()["git_sha"]]).encode()
    ).hexdigest()
    log = Path("cache") / "tuning" / f"{key[:16]}.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    rows = run_jobs(jobs, workers, log)
    df = pd.DataFrame(rows)
    per_scen = (
        df.groupby(["controller", "scenario"])
        .agg(tis=("mean_time_in_system", "mean"), gridlock=("gridlock", "mean"))
        .reset_index()
    )
    agg = per_scen.groupby("controller").agg(
        objective=("tis", "mean"), gridlock_rate=("gridlock", "mean")
    )
    labels = {c.display: (c.name, c.params) for c in controllers}
    agg["family"] = [labels[c][0] for c in agg.index]
    agg["params"] = [json.dumps(labels[c][1]) for c in agg.index]
    agg = agg.sort_values(["family", "objective"])
    out = out_dir / "tuned.yaml"
    csv = out_dir / "tuning_results.csv"
    best = {
        str(fam): json.loads(g.sort_values("objective").iloc[0]["params"])
        for fam, g in agg.groupby("family")
    }
    if families is not None and out.exists() and csv.exists():
        old = yaml.safe_load(out.read_text(encoding="utf-8"))
        if old.get("seeds") != seeds:
            raise ValueError("partial re-tuning must use the same seeds as tuned.yaml")
        best = {**old["best"], **best}
        prev = pd.read_csv(csv, index_col=0)
        agg = pd.concat([prev[~prev.family.isin(families)], agg]).sort_values(
            ["family", "objective"]
        )
    agg.to_csv(csv)
    out.write_text(
        yaml.safe_dump(
            {
                "split": "validation",
                "seeds": seeds,
                "objective": "mean over scenarios of mean time in system (s)",
                "best": best,
                **git_info(),
                "wall_s": round(time.perf_counter() - t0, 1),
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    print(agg.to_string(), flush=True)
    return out
