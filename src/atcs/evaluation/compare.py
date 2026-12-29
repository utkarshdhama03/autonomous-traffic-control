"""Paired comparison against a reference controller with 95% bootstrap confidence intervals.

Every controller runs on the same seeds, so differences are paired by (scenario, seed).
Writes comparison.csv, comparison.md and summary.json into the run folder.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

N_BOOT = 10_000
BOOT_SEED = 12345

# metric -> (label, format, lower is better)
METRICS: dict[str, tuple[str, str, bool]] = {
    "mean_time_in_system": ("Time in system (s)", "{:.1f}", True),
    "mean_waiting": ("Waiting (s)", "{:.1f}", True),
    "max_waiting": ("Worst waiting (s)", "{:.0f}", True),
    "mean_queue": ("Queue (veh)", "{:.1f}", True),
    "mean_stops": ("Stops/veh", "{:.2f}", True),
    "throughput": ("Arrived (veh)", "{:.0f}", False),
    "co2_kg": ("CO2 (kg)", "{:.0f}", True),
    "fuel_kg": ("Fuel (kg)", "{:.0f}", True),
    "ev_mean_time_in_system": ("Emergency veh. time (s)", "{:.1f}", True),
    "decision_latency_ms_mean": ("Decision latency (ms)", "{:.3f}", True),
}


def bootstrap_ci(x: np.ndarray, rng: np.random.Generator) -> tuple[float, float, float]:
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    if x.size == 0:
        return float("nan"), float("nan"), float("nan")
    idx = rng.integers(0, x.size, size=(N_BOOT, x.size))
    means = x[idx].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(x.mean()), float(lo), float(hi)


BEST = "best_baseline"


def add_best_baseline(
    df: pd.DataFrame, baselines: list[str]
) -> tuple[pd.DataFrame, dict[str, str]]:
    """Add rows labelled ``best_baseline``: for each scenario, the episodes of the baseline with
    the lowest mean time in system there (chosen on these same seeds, which favours the
    baseline, so a learned policy is never compared with a weaker reference than exists)."""
    missing = [b for b in baselines if b not in set(df.controller)]
    if missing:
        raise ValueError(f"baselines not in the run: {missing}")
    chosen: dict[str, str] = {}
    parts = [df]
    for scen, g in df[df.controller.isin(baselines)].groupby("scenario", sort=True):
        means = g.groupby("controller").mean_time_in_system.mean()
        best = str(means.idxmin())
        chosen[str(scen)] = best
        parts.append(g[g.controller == best].assign(controller=BEST))
    return pd.concat(parts, ignore_index=True), chosen


def parse_reference(reference: str) -> tuple[str, list[str] | None]:
    """``name`` or ``best:a,b,c`` (best of these baselines per scenario)."""
    if reference.startswith("best:"):
        return BEST, [b for b in reference[5:].split(",") if b]
    return reference, None


def compare(df: pd.DataFrame, reference: str) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    rng = np.random.default_rng(BOOT_SEED)
    groups: list[tuple[str, pd.DataFrame]] = [
        (str(s), g) for s, g in df.groupby("scenario", sort=True)
    ]
    groups.append(("ALL", df))
    for scen, g in groups:
        ref = g[g.controller == reference].set_index(["scenario", "seed"])
        for ctrl, gc in g.groupby("controller", sort=True):
            c = gc.set_index(["scenario", "seed"])
            row: dict[str, Any] = {"scenario": scen, "controller": ctrl, "n": len(c)}
            m, lo, hi = bootstrap_ci(c["gridlock"].astype(float).to_numpy(), rng)
            row |= {"gridlock_rate": m, "gridlock_rate_lo": lo, "gridlock_rate_hi": hi}
            for metric in METRICS:
                if metric not in c:
                    continue
                m, lo, hi = bootstrap_ci(c[metric].to_numpy(), rng)
                row |= {metric: m, f"{metric}_lo": lo, f"{metric}_hi": hi}
                if ctrl != reference and len(ref):
                    common = c.index.intersection(ref.index)
                    d = (c.loc[common, metric] - ref.loc[common, metric]).to_numpy()
                    m, lo, hi = bootstrap_ci(d, rng)
                    row |= {f"d_{metric}": m, f"d_{metric}_lo": lo, f"d_{metric}_hi": hi}
            if ctrl != reference and len(ref):
                common = c.index.intersection(ref.index)
                d = (
                    c.loc[common, "gridlock"].astype(float)
                    - ref.loc[common, "gridlock"].astype(float)
                ).to_numpy()
                m, lo, hi = bootstrap_ci(d, rng)
                row |= {"d_gridlock_rate": m, "d_gridlock_rate_lo": lo, "d_gridlock_rate_hi": hi}
            rows.append(row)
    return pd.DataFrame(rows)


def _ci(row: pd.Series, key: str, fmt: str) -> str:
    v = row.get(key)
    if v is None or pd.isna(v):
        return "–"
    return f"{fmt.format(v)} [{fmt.format(row[key + '_lo'])}, {fmt.format(row[key + '_hi'])}]"


def to_markdown(
    cmp: pd.DataFrame, reference: str, meta: dict[str, Any], chosen: dict[str, str] | None = None
) -> str:
    best_note = []
    if chosen:
        best_note = [
            "",
            f"`{BEST}` = per scenario, the tuned baseline with the lowest mean time in system on "
            "these seeds: " + ", ".join(f"{k}: {v}" for k, v in chosen.items()) + ".",
        ]
    lines = [
        "# Baseline comparison",
        "",
        f"Split: **{meta.get('split')}**, seeds {meta.get('seeds', [None])[0]}–"
        f"{meta.get('seeds', [None])[-1]} ({len(meta.get('seeds', []))} per scenario), "
        f"git {str(meta.get('git_sha'))[:8]}{' (dirty)' if meta.get('git_dirty') else ''}.",
        f"Means with 95% bootstrap CIs ({N_BOOT} resamples). Δ = controller − {reference}, "
        "paired by seed; negative Δ time = better.",
        *best_note,
        "",
        "## Primary metrics",
        "",
        "| Scenario | Controller | Time in system (s) | Δ time vs ref (s) | Gridlock rate |"
        " Δ gridlock |",
        "|---|---|---|---|---|---|",
    ]
    for _, r in cmp.iterrows():
        lines.append(
            f"| {r.scenario} | {r.controller} | {_ci(r, 'mean_time_in_system', '{:.1f}')} | "
            f"{_ci(r, 'd_mean_time_in_system', '{:+.1f}')} | "
            f"{_ci(r, 'gridlock_rate', '{:.2f}')} | {_ci(r, 'd_gridlock_rate', '{:+.2f}')} |"
        )
    lines += [
        "",
        "## Secondary metrics (means)",
        "",
        "| Scenario | Controller | "
        + " | ".join(METRICS[m][0] for m in METRICS if m != "mean_time_in_system")
        + " |",
        "|---|---|" + "---|" * (len(METRICS) - 1),
    ]
    for _, r in cmp.iterrows():
        cells = []
        for m, (_, fmt, _) in METRICS.items():
            if m == "mean_time_in_system":
                continue
            v = r.get(m)
            cells.append("–" if v is None or pd.isna(v) else fmt.format(v))
        lines.append(f"| {r.scenario} | {r.controller} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def compare_run(run_dir: Path, reference: str) -> pd.DataFrame:
    df = pd.read_parquet(run_dir / "episodes.parquet")
    meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    ref, baselines = parse_reference(reference)
    chosen = None
    if baselines is not None:
        df, chosen = add_best_baseline(df, baselines)
    cmp = compare(df, ref)
    cmp.to_csv(run_dir / "comparison.csv", index=False)
    (run_dir / "comparison.md").write_text(to_markdown(cmp, ref, meta, chosen), encoding="utf-8")
    summary = {
        "reference": reference,
        "best_baseline": chosen,
        "episodes": len(df),
        "by_scenario_controller": cmp[
            ["scenario", "controller", "n", "mean_time_in_system", "gridlock_rate"]
        ].to_dict(orient="records"),
    }
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return cmp
