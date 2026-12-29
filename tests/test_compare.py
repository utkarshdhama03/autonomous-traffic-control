from __future__ import annotations

import numpy as np
import pandas as pd

from atcs.evaluation.compare import bootstrap_ci, compare, to_markdown


def _df() -> pd.DataFrame:
    rng = np.random.default_rng(0)
    rows = []
    for scen in ("a", "b"):
        for seed in range(30):
            base = 100 + rng.normal(0, 10)
            rows.append(
                {
                    "scenario": scen,
                    "controller": "ref",
                    "seed": seed,
                    "mean_time_in_system": base,
                    "gridlock": False,
                }
            )
            rows.append(
                {
                    "scenario": scen,
                    "controller": "x",
                    "seed": seed,
                    "mean_time_in_system": base - 5 + rng.normal(0, 1),
                    "gridlock": seed < 6,
                }
            )
    return pd.DataFrame(rows)


def test_paired_difference_ci_contains_truth_and_is_tight() -> None:
    cmp = compare(_df(), "ref")
    r = cmp[(cmp.scenario == "a") & (cmp.controller == "x")].iloc[0]
    assert r.d_mean_time_in_system_lo < -5 < r.d_mean_time_in_system_hi
    # pairing removes the large between-seed variance: CI width ~ 4 * 1/sqrt(30)
    assert r.d_mean_time_in_system_hi - r.d_mean_time_in_system_lo < 1.5
    assert abs(r.gridlock_rate - 0.2) < 1e-9
    assert abs(r.d_gridlock_rate - 0.2) < 1e-9
    allrow = cmp[(cmp.scenario == "ALL") & (cmp.controller == "x")].iloc[0]
    assert allrow.n == 60


def test_bootstrap_handles_nan_and_constant() -> None:
    rng = np.random.default_rng(1)
    m, lo, hi = bootstrap_ci(np.array([1.0, 1.0, np.nan]), rng)
    assert m == lo == hi == 1.0
    m, _, _ = bootstrap_ci(np.array([np.nan]), rng)
    assert np.isnan(m)


def test_markdown_renders() -> None:
    cmp = compare(_df(), "ref")
    md = to_markdown(cmp, "ref", {"split": "validation", "seeds": [1, 2], "git_sha": "abc"})
    assert "| a | x |" in md and "Gridlock" in md


def test_best_baseline_picks_per_scenario() -> None:
    from atcs.evaluation.compare import BEST, add_best_baseline, parse_reference

    rows = []
    for seed in range(4):
        for scen, tis in (("a", {"x": 10, "y": 20, "p": 15}), ("b", {"x": 30, "y": 5, "p": 8})):
            for c, v in tis.items():
                rows.append(
                    {
                        "scenario": scen,
                        "controller": c,
                        "seed": seed,
                        "gridlock": False,
                        "mean_time_in_system": float(v + seed),
                    }
                )
    df = pd.DataFrame(rows)
    ref, base = parse_reference("best:x,y")
    assert ref == BEST and base == ["x", "y"]
    df2, chosen = add_best_baseline(df, base)
    assert chosen == {"a": "x", "b": "y"}
    cmp = compare(df2, BEST).set_index(["scenario", "controller"])
    assert cmp.loc[("a", "p"), "d_mean_time_in_system"] == 5
    assert cmp.loc[("b", "p"), "d_mean_time_in_system"] == 3
    assert cmp.loc[("ALL", "p"), "d_mean_time_in_system"] == 4  # per-scenario best, pooled
