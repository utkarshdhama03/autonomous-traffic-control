"""Simulation throughput benchmark across worker processes (spawn context; libsumo is
one-simulation-per-process)."""

from __future__ import annotations

import json
import multiprocessing as mp
import time
from pathlib import Path
from typing import Any

from atcs.config import SimSpec, load_scenario


def _one(args: tuple[str, int, str]) -> dict[str, Any]:
    scenario_path, seed, work = args
    from atcs.evaluation.episode import run_episode

    sc = load_scenario(scenario_path)
    res = run_episode(sc, seed, SimSpec(), Path(work) / f"bench_{seed}")
    return {k: res.summary[k] for k in ("sim_steps", "wall_s", "sim_steps_per_s")}


def benchmark(
    scenario_path: str, workers: list[int], episodes_per_worker: int, work_dir: Path
) -> list[dict[str, Any]]:
    ctx = mp.get_context("spawn")
    out = []
    for w in workers:
        n = w * episodes_per_worker
        jobs = [(scenario_path, 10_000 + i, str(work_dir)) for i in range(n)]
        t0 = time.perf_counter()
        with ctx.Pool(w) as pool:
            res = pool.map(_one, jobs)
        wall = time.perf_counter() - t0
        steps = sum(r["sim_steps"] for r in res)
        row = {
            "workers": w,
            "episodes": n,
            "total_steps": steps,
            "wall_s": round(wall, 2),
            "aggregate_steps_per_s": round(steps / wall, 1),
            "per_worker_steps_per_s": round(steps / wall / w, 1),
            "mean_episode_wall_s": round(sum(r["wall_s"] for r in res) / n, 2),
        }
        print(json.dumps(row))
        out.append(row)
    return out
