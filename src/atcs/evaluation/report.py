"""Final tables and plots, rebuilt from run files with one command: ``uv run atcs report``.

``results/final/<run>/`` holds what ``atcs evaluate`` wrote for each test run (episodes.parquet,
config.yaml, meta.json); ``atcs report --runs <folder> ...`` copies finished runs there first.

A learned variant is reported over its training seeds: for every (scenario, test seed) the
difference to the reference is averaged over the training seeds, then bootstrapped over the test
seeds within each scenario. The range over training seeds is shown next to it. The reference is
the best tuned baseline of each scenario, picked on the same test episodes, which favours the
baselines.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

FINAL = Path("results/final")
KEEP = ("episodes.parquet", "config.yaml", "meta.json")
BASELINES = ("fixed_time", "actuated", "max_pressure", "max_pressure_space")
VARIANTS = ("ippo", "mappo", "gat")
NAMES = {
    "fixed_time": "Fixed-time",
    "actuated": "Actuated",
    "max_pressure": "Max-pressure",
    "max_pressure_space": "Max-pressure, space check",
    "ippo": "IPPO",
    "mappo": "MAPPO",
    "gat": "Graph attention",
}
COLOURS = {"ippo": "#2a78d6", "mappo": "#1baf7a", "gat": "#eda100"}
SECONDARY = {
    "mean_waiting": ("Waiting (s)", 1),
    "max_waiting": ("Worst waiting (s)", 0),
    "mean_queue": ("Queue (veh)", 1),
    "mean_stops": ("Stops", 2),
    "throughput": ("Arrived (veh)", 0),
    "co2_kg": ("CO2 (kg)", 0),
    "fuel_kg": ("Fuel (kg)", 0),
    "ev_mean_time_in_system": ("Emergency veh. (s)", 1),
    "decision_latency_ms_mean": ("Decision (ms)", 2),
}
N_BOOT = 10_000


def collect(runs: list[Path], final: Path = FINAL) -> None:
    for run in runs:
        meta = json.loads((run / "meta.json").read_text(encoding="utf-8"))
        if "wall_s" not in meta:
            raise ValueError(f"{run} is not finished")
        name = re.sub(r"^\d{8}T\d{6}Z_", "", run.name)
        (final / name).mkdir(parents=True, exist_ok=True)
        for f in KEEP:
            shutil.copyfile(run / f, final / name / f)


def load(run: Path) -> pd.DataFrame:
    """Episodes with ``family`` (variant or baseline) and ``train_seed`` (-1 for baselines)."""
    df = pd.read_parquet(run / "episodes.parquet")
    m = df.controller.str.extract(r"^(ippo|mappo|gat)_s(\d+)$")
    df["family"] = m[0].fillna(df.controller)
    df["train_seed"] = m[1].fillna("-1").astype(int)
    df["gridlock"] = df.gridlock.astype(float)
    seeds = df.groupby(["scenario", "controller"]).seed.agg(frozenset)
    if seeds.nunique() != 1 or df.duplicated(["scenario", "controller", "seed"]).any():
        raise ValueError(f"{run}: controllers did not run the same episodes")
    if (df.groupby(["scenario", "seed"]).n_scheduled.nunique() != 1).any():
        raise ValueError(f"{run}: controllers did not get the same vehicles")
    return df


def best_baselines(df: pd.DataFrame) -> dict[str, str]:
    b = df[df.family.isin(BASELINES)]
    means = b.groupby(["scenario", "family"]).mean_time_in_system.mean().unstack()
    return {str(k): str(v) for k, v in means.idxmin(axis=1).items()}


def differences(df: pd.DataFrame, family: str, ref: dict[str, str], metric: str) -> pd.DataFrame:
    """[scenario, seed] -> variant (mean over training seeds) minus the scenario's reference."""
    a = df[df.family == family].groupby(["scenario", "seed"])[metric].mean()
    r = pd.concat([df[(df.scenario == s) & (df.family == f)] for s, f in ref.items()])
    return (a - r.set_index(["scenario", "seed"])[metric]).rename("d").reset_index()


def stratified_ci(d: pd.DataFrame, rng: np.random.Generator) -> tuple[float, float, float]:
    """Mean of the scenario means; resamples test seeds within every scenario."""
    parts = [g.d.to_numpy(float) for _, g in d.groupby("scenario")]
    boot = np.mean([x[rng.integers(0, len(x), (N_BOOT, len(x)))].mean(1) for x in parts], axis=0)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return float(np.mean([x.mean() for x in parts])), float(lo), float(hi)


def verdict(lo: float, hi: float) -> str:
    return "better" if hi < 0 else "worse" if lo > 0 else "no clear difference"


def summarise(name: str, df: pd.DataFrame) -> list[dict[str, Any]]:
    """One row per scenario (and ALL) and controller family."""
    ref = best_baselines(df)
    rng = np.random.default_rng(12345)
    rows = []
    fams = [f for f in (*BASELINES, *VARIANTS) if f in set(df.family)]
    for scen in [*sorted(ref), "ALL"]:
        d = df if scen == "ALL" else df[df.scenario == scen]
        sub = ref if scen == "ALL" else {scen: ref[scen]}
        for f in fams:
            g = d[d.family == f]
            by_seed = g.groupby("train_seed").mean_time_in_system.mean()
            row: dict[str, Any] = {
                "run": name,
                "scenario": scen,
                "controller": f,
                "best_baseline": "per scenario" if scen == "ALL" else ref[scen],
                "episodes": len(g),
                "training_seeds": len(by_seed) if f in VARIANTS else 0,
                "time_in_system": g.mean_time_in_system.mean(),
                "worst_training_seed": by_seed.max(),
                "best_training_seed": by_seed.min(),
                "gridlock_rate": g.gridlock.mean(),
                **{k: g[k].mean() for k in SECONDARY if k in g},
            }
            for metric, key in (("mean_time_in_system", "d_time"), ("gridlock", "d_gridlock")):
                m, lo, hi = stratified_ci(differences(d, f, sub, metric), rng)
                row |= {key: m, f"{key}_lo": lo, f"{key}_hi": hi}
            rows.append(row)
    return rows


def _table(rows: pd.DataFrame, title: str, meta: dict[str, Any]) -> list[str]:
    out = [
        f"## {title}",
        "",
        f"Seeds {meta['seeds'][0]}-{meta['seeds'][-1]} ({meta['split']}), commit "
        f"{meta['git_sha'][:8]}{' (uncommitted changes)' if meta.get('git_dirty') else ''}.",
        "",
        "| Scenario | Controller | Time in system (s) | Training seeds, best to worst (s) "
        "| Minus best baseline (s) | Gridlock rate | Result |",
        "|---|---|---|---|---|---|---|",
    ]
    for scen, g in rows.groupby("scenario", sort=False):
        for r in g.to_dict("records"):
            name = str(r["controller"])
            ci = [float(r[k]) for k in ("d_time", "d_time_lo", "d_time_hi")]
            spread = result = ""
            if name in VARIANTS:
                spread = f"{r['best_training_seed']:.1f} to {r['worst_training_seed']:.1f}"
                if r["training_seeds"] == 1:
                    spread = "one seed"
                result = verdict(ci[1], ci[2])
            diff = f"{ci[0]:+.1f} [{ci[1]:+.1f}, {ci[2]:+.1f}]"
            if name == r["best_baseline"]:
                diff = "reference"
            out.append(
                f"| {scen} | {NAMES[name]} | {r['time_in_system']:.1f} | {spread} | {diff} "
                f"| {r['gridlock_rate']:.2f} | {result} |"
            )
    return [*out, ""]


def _secondary(rows: pd.DataFrame) -> list[str]:
    cols = [k for k in SECONDARY if k in rows and rows[k].notna().any()]
    out = [
        "Other measures, mean over all scenarios. A run that locks up is stopped early: waiting,",
        "queue, stops, CO2 and fuel only count until then, so they look too good for controllers",
        "with a high gridlock rate. Time in system does not have this problem: there, unfinished",
        "vehicles are charged up to the time limit.",
        "",
        "| Controller | " + " | ".join(SECONDARY[k][0] for k in cols) + " |",
        "|---" * (len(cols) + 1) + "|",
    ]
    for r in rows[rows.scenario == "ALL"].to_dict("records"):
        out.append(
            f"| {NAMES[str(r['controller'])]} | "
            + " | ".join(f"{r[k]:.{SECONDARY[k][1]}f}" for k in cols)
            + " |"
        )
    return [*out, ""]


def plot(rows: pd.DataFrame, title: str, out: Path) -> None:
    """Learned minus best baseline per scenario, with 95 % intervals."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    r = rows[rows.controller.isin(VARIANTS)]
    if r.empty:
        return
    scen = list(dict.fromkeys(r.scenario))
    fams = [v for v in VARIANTS if v in set(r.controller)]
    fig, ax = plt.subplots(figsize=(8, 1.2 + 0.5 * len(scen)), layout="constrained")
    ax.axvline(0, color="#52514e", lw=1)
    for i, f in enumerate(fams):
        g = r[r.controller == f].set_index("scenario").loc[scen]
        y = np.arange(len(scen)) + (i - (len(fams) - 1) / 2) * 0.22
        err = [g.d_time - g.d_time_lo, g.d_time_hi - g.d_time]
        ax.errorbar(g.d_time, y, xerr=err, fmt="o", ms=6, lw=2, color=COLOURS[f], label=NAMES[f])
    ax.set_yticks(range(len(scen)), ["All scenarios" if s == "ALL" else s for s in scen])
    ax.invert_yaxis()
    ax.set_xlabel("Time in system minus best tuned baseline (s); left of 0 is better")
    ax.set_title(title, loc="left", fontsize=11)
    ax.grid(axis="x", color="#e4e3df", lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(axis="y", length=0)
    fig.legend(loc="outside lower left", ncols=len(fams), frameon=False)
    fig.savefig(out, dpi=150)
    plt.close(fig)


def plot_training(final: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    files = sorted((final / "training").glob("*_*.csv"))
    if not files:
        return
    fig, ax = plt.subplots(figsize=(8, 4), layout="constrained")
    seen: set[str] = set()
    for p in files:
        v = p.stem.split("_")[1]
        h = pd.read_csv(p)
        y = h.return_per_agent.rolling(10, min_periods=1).mean()
        ax.plot(h.iteration, y, lw=2, color=COLOURS[v], label=None if v in seen else NAMES[v])
        seen.add(v)
    ax.set_xlabel("Iteration (8 episodes each)")
    ax.set_ylabel("Return per signal, mean of 10 iterations")
    ax.set_title("Training, one line per training seed", loc="left", fontsize=11)
    ax.grid(axis="y", color="#e4e3df", lw=0.8)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False)
    fig.savefig(final / "training.png", dpi=150)
    plt.close(fig)


def report(final: Path = FINAL) -> str:
    runs = sorted(p.parent for p in final.glob("*/episodes.parquet"))
    if not runs:
        raise SystemExit(f"no runs in {final}; add them with: atcs report --runs <run folder> ...")
    lines = [
        "# Final results",
        "",
        "Generated by `uv run atcs report` from the episode files in `results/final/`. Time in",
        "system = mean over every scheduled vehicle, including vehicles that never got in or never",
        "finished. Intervals are 95 % paired bootstrap intervals. Learned rows average the",
        "training seeds. The reference is the best tuned baseline of each scenario, chosen on",
        "the same episodes.",
        "",
    ]
    everything = []
    for run in runs:
        meta = json.loads((run / "meta.json").read_text(encoding="utf-8"))
        title = run.name.removeprefix("test_").replace("_", " ").capitalize()
        df = load(run)
        rows = pd.DataFrame(summarise(run.name, df))
        everything.append(rows)
        lines += _table(rows, title, meta) + _secondary(rows)
        plot(rows, title, final / f"{run.name}.png")
    plot_training(final)
    pd.concat(everything).to_csv(final / "final.csv", index=False)
    text = "\n".join(lines)
    (final / "final.md").write_text(text, encoding="utf-8")
    return text
