"""Locate SUMO binaries and tools from the pip-installed ``eclipse-sumo`` package."""

from __future__ import annotations

import os
import sys
from functools import cache
from pathlib import Path


@cache
def sumo_home() -> Path:
    # Prefer the pip package: libsumo sets SUMO_HOME to its own data-only directory on import.
    try:
        import sumo  # eclipse-sumo

        home = Path(sumo.SUMO_HOME)
    except ImportError:
        env = os.environ.get("SUMO_HOME")
        if not env:
            raise
        home = Path(env)
    os.environ.setdefault("SUMO_HOME", str(home))
    return home


def binary(name: str) -> Path:
    """Path of a SUMO executable such as ``sumo``, ``sumo-gui``, ``netgenerate``."""
    exe = name + (".exe" if sys.platform == "win32" else "")
    path = sumo_home() / "bin" / exe
    if not path.exists():
        raise FileNotFoundError(f"SUMO binary not found: {path}")
    return path


def tool(rel: str) -> Path:
    path = sumo_home() / "tools" / rel
    if not path.exists():
        raise FileNotFoundError(f"SUMO tool not found: {path}")
    return path
