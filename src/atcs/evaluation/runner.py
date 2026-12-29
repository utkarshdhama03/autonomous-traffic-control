"""Parallel evaluation: controllers x scenarios x seeds, one run folder per invocation.

Run folder: config.yaml (resolved), meta.json (git SHA, dirty flag, package versions, seeds),
episodes.parquet, vehicles/<scenario>__<controller>__<seed>.parquet, summary.json.
Finished episodes are appended to rows.jsonl, so an interrupted run can be continued with
``run_dir=``: only the missing episodes are simulated. The config must be the same.
"""

from __future__ import annotations

import importlib.metadata as md
import json
import multiprocessing as mp
import platform
import shutil
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from atcs.config import EvalSpec, ShieldSpec, SimSpec, load_scenario
from atcs.seeds import seeds_for

PACKAGES = (
    "eclipse-sumo",
    "libsumo",
    "traci",
    "sumolib",
    "torch",
    "numpy",
    "pandas",
    "pyarrow",
    "pydantic",
    "pettingzoo",
    "gymnasium",
)


def git_info() -> dict[str, Any]:
    def run(*args: str) -> str:
        try:
            return subprocess.run(
                ["git", *args], capture_output=True, text=True, check=True
            ).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            return ""

    sha = run("rev-parse", "HEAD")
    dirty = bool(run("status", "--porcelain", "--untracked-files=no"))
    return {"git_sha": sha or None, "git_dirty": dirty}


def package_versions() -> dict[str, str]:
    out = {}
    for p in PACKAGES:
        try:
            out[p] = md.version(p)
        except md.PackageNotFoundError:
            out[p] = "missing"
    return out


def run_job(job: dict[str, Any]) -> dict[str, Any]:
    """One episode. Top-level so the spawn pool can pickle it."""
    from atcs.controllers.baselines import make_controller
    from atcs.evaluation.episode import run_episode
    from atcs.signals.layer import SignalLayer

    sc = load_scenario(job["scenario_path"])
    sim = SimSpec.model_validate(job["sim"])
    shield = ShieldSpec.model_validate(job["shield"])
    ctrl = make_controller(job["controller"], job["params"], sc.name)
    layer = SignalLayer(ctrl, sim, shield, job["seed"])
    work = Path(job["work_dir"])
    res = run_episode(sc, job["seed"], sim, work, hook=layer)
    summary = {
        "scenario": sc.name,
        "controller": job["label"],
        "seed": job["seed"],
        **res.summary,
        **layer.stats(),
    }
    veh = res.vehicles.assign(scenario=sc.name, controller=job["label"], seed=job["seed"])
    if job.get("vehicles_dir"):
        vdir = Path(job["vehicles_dir"])
        vdir.mkdir(parents=True, exist_ok=True)
        veh.to_parquet(vdir / f"{sc.name}__{job['label']}__{job['seed']}.parquet", index=False)
    shutil.rmtree(work, ignore_errors=True)
    return summary


def build_jobs(
    spec: EvalSpec, seeds: list[int], run_dir: Path, scratch: Path, keep_vehicles: bool = True
) -> list[dict[str, Any]]:
    jobs = []
    for sc_path in spec.scenarios:
        sc_name = load_scenario(sc_path).name
        for c in spec.controllers:
            label = c.display
            params = dict(c.params)
            for seed in seeds:
                jobs.append(
                    {
                        "scenario_path": sc_path,
                        "controller": c.name,
                        "label": label,
                        "params": params,
                        "seed": seed,
                        "sim": spec.sim.model_dump(),
                        "shield": spec.shield.model_dump(),
                        "work_dir": str(scratch / f"{sc_name}__{label}__{seed}"),
                        "vehicles_dir": str(run_dir / "vehicles") if keep_vehicles else None,
                    }
                )
    return jobs


def run_jobs(
    jobs: list[dict[str, Any]], workers: int, log: Path | None = None
) -> list[dict[str, Any]]:
    """Run all jobs; with ``log`` every finished row is kept on disk and skipped next time."""
    done: list[dict[str, Any]] = []
    if log is not None and log.exists():
        for line in log.read_text(encoding="utf-8").splitlines():
            if line.endswith("}"):  # a line cut off by a crash is simulated again
                done.append(json.loads(line))
        keys = {(r["scenario"], r["controller"], r["seed"]) for r in done}
        names = {p: load_scenario(p).name for p in {j["scenario_path"] for j in jobs}}
        jobs = [j for j in jobs if (names[j["scenario_path"]], j["label"], j["seed"]) not in keys]
        print(f"  {len(done)} episodes already done, {len(jobs)} to go", flush=True)
        text = "".join(json.dumps(r) + "\n" for r in done)
        log.write_text(text, encoding="utf-8")
    if not jobs:
        return done
    # Build every network once in the parent so workers only read the cache.
    from atcs.networks.build import build_network

    for p in sorted({j["scenario_path"] for j in jobs}):
        build_network(load_scenario(p).network)
    if workers <= 1:
        return done + [run_job(j) for j in jobs]
    ctx = mp.get_context("spawn")
    with ctx.Pool(workers, maxtasksperchild=20) as pool:
        out = done
        for i, r in enumerate(pool.imap_unordered(run_job, jobs, chunksize=1), 1):
            out.append(r)
            if log is not None:
                with log.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(r) + "\n")
            if i % max(1, len(jobs) // 20) == 0 or i == len(jobs):
                print(f"  {i}/{len(jobs)} episodes", flush=True)
        return out


def evaluate(
    spec: EvalSpec,
    runs_root: Path = Path("runs"),
    allow_test: bool = False,
    run_dir: Path | None = None,
) -> Path:
    if spec.split == "test" and not allow_test:
        raise PermissionError("test seeds are for final results only; pass --allow-test")
    seeds = seeds_for(spec.split, spec.n_seeds, spec.seed_offset)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    run_dir = run_dir or runs_root / f"{stamp}_{spec.name}"
    resumed = (run_dir / "rows.jsonl").exists()
    run_dir.mkdir(parents=True, exist_ok=resumed)
    scratch = Path("cache") / "scratch" / run_dir.name
    scenarios = {p: load_scenario(p).model_dump(mode="json") for p in spec.scenarios}
    resolved = yaml.safe_dump(
        {"eval": spec.model_dump(mode="json"), "scenarios": scenarios}, sort_keys=False
    )
    if resumed and (run_dir / "config.yaml").read_text(encoding="utf-8") != resolved:
        raise ValueError(f"{run_dir} was started with a different config")
    (run_dir / "config.yaml").write_text(resolved, encoding="utf-8")
    meta = {
        **git_info(),
        "created_utc": stamp,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "packages": package_versions(),
        "split": spec.split,
        "seeds": seeds,
        "test_split_used": spec.split == "test",
    }
    if resumed:
        first = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
        if first["git_sha"] != meta["git_sha"]:
            raise ValueError(f"{run_dir} was started at commit {first['git_sha']}")
        meta = {**first, "resumed_utc": [*first.get("resumed_utc", []), stamp]}
    (run_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    jobs = build_jobs(spec, seeds, run_dir, scratch)
    print(f"{run_dir}: {len(jobs)} episodes on {spec.workers} workers", flush=True)
    t0 = time.perf_counter()
    (run_dir / "rows.jsonl").touch()
    rows = run_jobs(jobs, spec.workers, run_dir / "rows.jsonl")
    wall = time.perf_counter() - t0
    shutil.rmtree(scratch, ignore_errors=True)
    df = pd.DataFrame(rows).sort_values(["scenario", "controller", "seed"]).reset_index(drop=True)
    df.to_parquet(run_dir / "episodes.parquet", index=False)

    from atcs.evaluation.compare import compare_run

    compare_run(run_dir, spec.reference)
    meta["wall_s"] = round(wall, 1)
    (run_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return run_dir
