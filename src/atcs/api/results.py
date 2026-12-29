"""Comparison tables for the results page, read from files that ``atcs evaluate`` wrote."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pandas as pd

RESULTS, RUNS = Path("results"), Path("runs")
METRICS = [
    ("mean_time_in_system", "Average trip time", "s"),
    ("gridlock_rate", "Runs that did not clear", "%"),
    ("mean_waiting", "Average waiting time", "s"),
    ("max_waiting", "Longest waiting time", "s"),
    ("mean_queue", "Vehicles standing still", "vehicles"),
    ("mean_stops", "Stops per vehicle", ""),
    ("throughput", "Vehicles that arrived", "vehicles"),
    ("co2_kg", "CO2", "kg"),
    ("fuel_kg", "Fuel", "kg"),
    ("ev_mean_time_in_system", "Emergency vehicle trip time", "s"),
    ("decision_latency_ms_mean", "Computing time per decision", "ms"),
]
NEEDED = {"scenario", "controller", "n", "mean_time_in_system", "gridlock_rate"}


def discover(results: Path = RESULTS, runs: Path = RUNS) -> dict[str, dict[str, Any]]:
    """id -> csv and meta path. Committed tables first, then local run folders, newest first."""
    out: dict[str, dict[str, Any]] = {}
    for p in sorted(results.glob("*.csv")):
        with p.open(encoding="utf-8") as f:
            header = set(f.readline().strip().split(","))
        if header >= NEEDED:
            meta = p.with_name(p.stem + ".meta.json")
            out[f"results:{p.stem}"] = {"csv": p, "meta": meta, "source": "results"}
    for p in sorted(runs.glob("2*/comparison.csv"), reverse=True):
        out[f"runs:{p.parent.name}"] = {
            "csv": p,
            "meta": p.parent / "meta.json",
            "source": "runs",
        }
    return out


def comparisons(stem: str, final: Path | None = None) -> list[dict[str, Any]]:
    """Paired difference of each controller to the best conventional one, as `atcs report` wrote it.

    Only the final test has it: results/final_x.csv belongs to run test_x in results/final."""
    path = final or RESULTS / "final" / "final.csv"
    if not stem.startswith("final_") or not path.exists():
        return []
    df = pd.read_csv(path)
    df = df[(df["run"] == "test_" + stem.removeprefix("final_")) & (df["scenario"] != "ALL")]
    return [
        {
            "scenario": str(r.scenario),
            "controller": str(r.controller),
            "best": str(r.best_baseline),
            "diff": [_num(r.d_time), _num(r.d_time_lo), _num(r.d_time_hi)],
        }
        for r in df.itertuples()
    ]


def _num(v: Any) -> float | None:
    f = float(v)
    return f if math.isfinite(f) else None


def table(entry: dict[str, Any]) -> dict[str, Any]:
    df = pd.read_csv(entry["csv"])
    meta: dict[str, Any] = {}
    if entry["meta"].exists():
        raw = json.loads(entry["meta"].read_text(encoding="utf-8"))
        keep = ("split", "seeds", "git_sha", "git_dirty", "created_utc")
        meta = {k: raw.get(k) for k in keep}
    metrics = [
        {"key": k, "label": label, "unit": unit}
        for k, label, unit in METRICS
        if k in df and df[k].notna().any()
    ]
    for c in ("gridlock_rate", "gridlock_rate_lo", "gridlock_rate_hi"):
        if c in df:
            df[c] = df[c] * 100  # share of runs -> percent
    rows = []
    for _, r in df.iterrows():
        vals = {
            m["key"]: [_num(r[m["key"]]), _num(r[f"{m['key']}_lo"]), _num(r[f"{m['key']}_hi"])]
            if f"{m['key']}_lo" in df
            else [_num(r[m["key"]]), None, None]
            for m in metrics
        }
        rows.append(
            {
                "scenario": str(r.scenario),
                "controller": str(r.controller),
                "n": int(r.n),
                "values": vals,
            }
        )
    return {
        "file": entry["csv"].as_posix(),
        "meta": meta,
        "metrics": metrics,
        "rows": rows,
        "comparisons": comparisons(entry["csv"].stem) if entry["source"] == "results" else [],
    }
