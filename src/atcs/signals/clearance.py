"""All-red (clearance) time per signal from junction geometry.

A vehicle that enters at the end of yellow must cross the junction before a conflicting green
starts. For every signal link, the crossing path is its internal lane chain (from the network
file); its clearance time is (path length + vehicle length) / internal-lane speed. The signal's
all-red time is the largest clearance over its links, rounded up to whole seconds and never below
the configured minimum.
"""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from pathlib import Path

from atcs.signals.network_signals import NetworkSignals

VEHICLE_LENGTH = 5.0  # metres: a passenger car plus a small margin
MIN_CROSSING_SPEED = 2.0  # m/s: guard against near-zero internal speeds


def internal_lanes(net_file: Path) -> tuple[dict[str, tuple[float, float]], dict[str, str]]:
    """Internal lane -> (length, speed) and internal lane -> next internal lane on its path."""
    root = ET.parse(net_file).getroot()
    lanes: dict[str, tuple[float, float]] = {}
    for e in root.iter("edge"):
        if e.get("function") != "internal":
            continue
        for ln in e.iter("lane"):
            lanes[ln.get("id", "")] = (
                float(ln.get("length", "0")),
                float(ln.get("speed", "13.89")),
            )
    cont: dict[str, str] = {}
    for c in root.iter("connection"):
        frm, via = c.get("from", ""), c.get("via")
        if frm.startswith(":") and via:
            cont[f"{frm}_{c.get('fromLane')}"] = via
    return lanes, cont


def crossing_paths(net_file: Path, ns: NetworkSignals) -> dict[str, dict[int, list[str]]]:
    """Per signal, per link index: the internal lanes a vehicle drives through."""
    _, cont = internal_lanes(net_file)
    out: dict[str, dict[int, list[str]]] = {}
    for tid, info in ns.tls.items():
        out[tid] = {}
        for i, links in enumerate(info.links):
            path: list[str] = []
            for ln in links:
                lane = ln.via
                while lane is not None and lane not in path and len(path) < 10:
                    path.append(lane)
                    lane = cont.get(lane)
            out[tid][i] = path
    return out


def all_red_times(net_file: Path, ns: NetworkSignals, minimum: float) -> dict[str, float]:
    lanes, _ = internal_lanes(net_file)
    paths = crossing_paths(net_file, ns)
    out: dict[str, float] = {}
    for tid, per_link in paths.items():
        worst = 0.0
        for path in per_link.values():
            if not path:
                continue
            length = sum(lanes[p][0] for p in path if p in lanes)
            speed = max(MIN_CROSSING_SPEED, min(lanes[p][1] for p in path if p in lanes))
            worst = max(worst, (length + VEHICLE_LENGTH) / speed)
        out[tid] = max(minimum, float(math.ceil(worst)))
    return out
