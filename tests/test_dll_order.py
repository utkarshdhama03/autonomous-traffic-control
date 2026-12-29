"""Regression: importing atcs before libsumo keeps Parquet I/O working (Windows DLL clash)."""

from __future__ import annotations

import subprocess
import sys


def test_parquet_after_libsumo_in_fresh_process(tmp_path) -> None:  # type: ignore[no-untyped-def]
    code = (
        "import atcs, libsumo, pandas as pd, pyarrow.dataset;"
        f"p=r'{tmp_path / 'x.parquet'}';"
        "pd.DataFrame({'a':[1,2]}).to_parquet(p); print(pd.read_parquet(p).a.sum())"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "3"
