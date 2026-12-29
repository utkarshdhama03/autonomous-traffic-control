"""Check that generated trips route on a network (duarouter), and report failures."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from atcs import sumo_paths


def route_check(net_file: Path, trips_file: Path, out_dir: Path) -> dict[str, int]:
    out_dir.mkdir(parents=True, exist_ok=True)
    routes = out_dir / "routed.rou.xml"
    proc = subprocess.run(
        [
            str(sumo_paths.binary("duarouter")),
            "-n",
            str(net_file),
            "--route-files",
            str(trips_file),
            "-o",
            str(routes),
            "--ignore-errors",
            "true",
            "--no-step-log",
            "true",
        ],
        capture_output=True,
        text=True,
    )
    text = trips_file.read_text(encoding="utf-8")
    n_trips = len(re.findall(r"<trip ", text))
    routed = (
        len(re.findall(r"<vehicle ", routes.read_text(encoding="utf-8"))) if routes.exists() else 0
    )
    n_blockers = len(re.findall(r"<vehicle ", text))
    return {
        "trips": n_trips,
        "routed": routed - n_blockers,
        "failed": n_trips - (routed - n_blockers),
        "duarouter_exit": proc.returncode,
    }
