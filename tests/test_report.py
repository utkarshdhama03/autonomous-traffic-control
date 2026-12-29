from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from atcs.config import load_eval
from atcs.evaluation import report as rep


def _run(folder: Path) -> pd.DataFrame:
    """Actuated is best in A, fixed-time in B; ippo is 5 s faster than the best, gat 5 s slower."""
    level = {
        ("A", "actuated"): 100,
        ("A", "fixed_time"): 120,
        ("B", "actuated"): 220,
        ("B", "fixed_time"): 200,
    }
    best = {"A": 100, "B": 200}
    rng = np.random.default_rng(0)
    rows = []
    for scen in "AB":
        for seed in range(12):
            base = rng.normal(0, 10)  # traffic of this seed, shared by every controller
            for c in ("actuated", "fixed_time"):
                rows.append((scen, c, seed, level[scen, c] + base, False))
            for k in range(3):
                rows.append((scen, f"ippo_s{k}", seed, best[scen] - 5 + (k - 1) + base, False))
                rows.append((scen, f"gat_s{k}", seed, best[scen] + 5 + base, k == 0))
    df = pd.DataFrame(
        rows, columns=["scenario", "controller", "seed", "mean_time_in_system", "gridlock"]
    )
    df["n_scheduled"] = 100
    folder.mkdir(parents=True)
    df.to_parquet(folder / "episodes.parquet")
    meta = {"seeds": [0, 11], "split": "test", "git_sha": "0" * 40, "wall_s": 1}
    (folder / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    (folder / "config.yaml").write_text("{}", encoding="utf-8")
    return df


def test_report_compares_with_the_best_baseline_of_each_scenario(tmp_path: Path) -> None:
    _run(tmp_path / "20261228T000000Z_test_x")
    final = tmp_path / "final"
    rep.collect([tmp_path / "20261228T000000Z_test_x"], final)
    text = rep.report(final)
    t = pd.read_csv(final / "final.csv").set_index(["scenario", "controller"])
    assert t.loc[("A", "ippo"), "best_baseline"] == "actuated"
    assert t.loc[("B", "ippo"), "best_baseline"] == "fixed_time"
    assert t.loc[("ALL", "ippo"), "d_time"] == pytest.approx(-5)
    assert t.loc[("ALL", "gat"), "d_time"] == pytest.approx(5)
    assert t.loc[("ALL", "gat"), "gridlock_rate"] == pytest.approx(1 / 3)
    assert t.loc[("A", "ippo"), "worst_training_seed"] - t.loc[
        ("A", "ippo"), "best_training_seed"
    ] == pytest.approx(2)
    assert "| Graph attention |" in text and "worse" in text
    assert (final / "test_x.png").exists()
    first = (final / "final.csv").read_bytes()
    rep.report(final)
    assert (final / "final.csv").read_bytes() == first  # rebuilding gives the same numbers


def test_missing_episode_is_an_error(tmp_path: Path) -> None:
    df = _run(tmp_path / "test_x")
    df.iloc[1:].to_parquet(tmp_path / "test_x" / "episodes.parquet")
    with pytest.raises(ValueError):
        rep.load(tmp_path / "test_x")


def test_different_seeds_are_an_error(tmp_path: Path) -> None:
    df = _run(tmp_path / "test_x")
    df.loc[(df.controller == "gat_s0") & (df.seed == 11), "seed"] = 12  # same count, other seed
    df.to_parquet(tmp_path / "test_x" / "episodes.parquet")
    with pytest.raises(ValueError):
        rep.load(tmp_path / "test_x")


def test_different_traffic_is_an_error(tmp_path: Path) -> None:
    df = _run(tmp_path / "test_x")
    df.loc[(df.controller == "gat_s0") & (df.seed == 11), "n_scheduled"] = 99
    df.to_parquet(tmp_path / "test_x" / "episodes.parquet")
    with pytest.raises(ValueError, match="same vehicles"):
        rep.load(tmp_path / "test_x")


def test_interval_with_zero_is_no_clear_difference() -> None:
    assert rep.verdict(-3.0, 0.1) == rep.verdict(-3.0, 0.0) == "no clear difference"
    assert rep.verdict(0.0, 3.0) == "no clear difference"
    assert rep.verdict(-3.0, -0.1) == "better"
    assert rep.verdict(0.1, 3.0) == "worse"


def test_every_final_run_uses_the_same_ten_test_seeds() -> None:
    """Fixed on 2026-12-28, before any test result existed (docs/DECISIONS.md). The optional full
    training must use other seeds."""
    final = sorted(Path("configs/eval").glob("test_*.yaml"))
    full = sorted(Path("configs/eval/full_training").glob("full_*.yaml"))
    assert len(final) == 2 and len(full) == 4
    for f in final + full:
        c = load_eval(f)
        offset = 0 if f in final else 100
        assert (c.split, c.n_seeds, c.seed_offset) == ("test", 10, offset), f
