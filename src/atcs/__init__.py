"""Autonomous Traffic Control System."""

# Windows DLL order: libsumo ships its own arrow.dll / parquet.dll. If libsumo is imported first,
# a later `import pyarrow.parquet` binds to SUMO's copies and fails ("procedure could not be
# found", 0xc0000139). Loading pyarrow first makes libsumo reuse pyarrow's (same 23.x line).
try:
    import pyarrow.dataset
    import pyarrow.parquet  # noqa: F401
except ImportError:  # pragma: no cover - pyarrow is a hard dependency
    pass

__version__ = "0.1.0"
