from __future__ import annotations

from pathlib import Path

import pytest

from atcs.config import DemandSpec, NetworkSpec, ScenarioSpec


@pytest.fixture
def small_scenario() -> ScenarioSpec:
    """3x3 grid, 10 minutes of demand: fast enough for unit tests."""
    return ScenarioSpec(
        name="small",
        network=NetworkSpec(rows=3, cols=3, block_length=150),
        demand=DemandSpec(rate_veh_per_hour=1500, duration=600, profile=[(0.0, 1.0), (600.0, 1.0)]),
    )


@pytest.fixture
def work(tmp_path: Path) -> Path:
    return tmp_path
