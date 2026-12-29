"""What the dashboard may run: scenarios, controllers and the tuned parameters that fit them."""

from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from atcs.config import ScenarioSpec, load_scenario
from atcs.networks.build import build_network
from atcs.signals.network_signals import GREEN, load_network_signals

SCENARIO_ROOT = Path("configs/scenarios")
RESULTS = Path("results")
GN_CONFIG = Path("configs/networks/greater_noida.yaml")
NAME_RADIUS_M = 120.0  # roundabout centre to the collapsed junction node
GROUPS: dict[str, str] = {  # folder -> menu heading; probe and training scenarios are left out
    "greater_noida": "Greater Noida road",
    "grid4p": "City grid 4x4, four-phase signals",
    "grid4p_extra": "City grid 4x4, four-phase signals",
    "single": "Single junction",
    ".": "City grid 4x4, two-phase signals",
    "extra": "City grid 4x4, two-phase signals",
}
VERSIONS = {"signalized": "with signals (what-if)", "current": "as today, no signals"}
TRAFFIC = {  # file name -> menu name, in menu order
    "low": "Light traffic",
    "normal": "Normal traffic",
    "single_normal": "Normal traffic",
    "surge": "Sudden surge",
    "high": "Rush hour",
    "single4p_high": "Heavy traffic, four-phase signals",
    "morning_rush": "Morning rush hour",
    "evening_rush": "Evening rush hour",
    "accident": "Accident",
    "bad_weather": "Bad weather",
    "construction": "Road works",
    "public_event": "Public event",
    "emergency": "Emergency vehicles",
    "stress": "Overload",
}
CONTROLLERS: dict[str, str] = {
    "actuated": "Sensor-based (actuated)",
    "fixed_time": "Fixed timer",
    "max_pressure": "Queue balancing (max-pressure)",
    "max_pressure_space": "Queue balancing with space check",
}
MODELS = Path("configs/dashboard_policies.yaml")
DEFAULT_PARAMS: dict[str, dict[str, Any]] = {"fixed_time": {"default_green": 30.0}}


def policies() -> dict[str, dict[str, str]]:
    """Trained policies whose checkpoint exists: id -> label, checkpoint."""
    raw = yaml.safe_load(MODELS.read_text(encoding="utf-8"))["policies"]
    return {k: v for k, v in raw.items() if Path(v["checkpoint"]).exists()}


def controllers() -> dict[str, str]:
    return CONTROLLERS | {k: v["label"] for k, v in policies().items()}


def forecaster() -> str | None:
    path = yaml.safe_load(MODELS.read_text(encoding="utf-8"))["forecaster"]
    return path if Path(path).exists() else None


@lru_cache(maxsize=1)
def scenarios() -> dict[str, dict[str, str]]:
    """id (path below configs/scenarios, no suffix) -> label, group, path."""
    out: dict[str, dict[str, str]] = {}
    for folder, group in GROUPS.items():
        found = []
        for p in sorted((SCENARIO_ROOT / folder).glob("*.yaml")):
            if p.stem.startswith("routecheck"):
                continue
            level, _, version = p.stem.rpartition("_")
            if version not in VERSIONS:
                level, version = p.stem, ""
            found.append((list(VERSIONS).index(version) if version else 0, level, version, p))
        order = {level: i for i, level in enumerate(TRAFFIC)}
        found.sort(key=lambda f: (f[0], order.get(f[1], len(order)), f[1]))
        for _, level, version, p in found:
            sid = p.relative_to(SCENARIO_ROOT).with_suffix("").as_posix()
            out[sid] = {
                "id": sid,
                "label": TRAFFIC.get(level, level.replace("_", " ").capitalize()),
                "group": f"{group}, {VERSIONS[version]}" if version else group,
                "path": p.as_posix(),
            }
    return out


def scenario_spec(sid: str) -> ScenarioSpec:
    return load_scenario(scenarios()[sid]["path"])


def controller_params(scenario_name: str, controller: str) -> tuple[dict[str, Any], str | None]:
    """Parameters for a controller and the tuning file they come from (None = untuned defaults).

    A tuning folder fits a scenario if it holds that scenario's Webster plan. A trained policy
    has no tuning: its file is the checkpoint."""
    if controller not in CONTROLLERS:
        ckpt = policies()[controller]["checkpoint"]
        return {"checkpoint": ckpt}, ckpt
    for plan in sorted(RESULTS.glob(f"tuning*/webster_{scenario_name}.json")):
        tuned = plan.parent / "tuned.yaml"
        if tuned.exists():
            best = yaml.safe_load(tuned.read_text(encoding="utf-8"))["best"]
            if controller in best:
                return {"tuned": tuned.as_posix()}, tuned.as_posix()
    return dict(DEFAULT_PARAMS.get(controller, {})), None


def _junction_names(net_file: Path) -> list[tuple[str, float, float]]:
    """Real junction names (label, x, y) for the Greater Noida map; none for generated grids."""
    if "greater_noida" not in net_file.as_posix():
        return []
    from atcs.networks.geo import lonlat_to_xy

    raw = yaml.safe_load(GN_CONFIG.read_text(encoding="utf-8"))
    return [(j["label"], *lonlat_to_xy(net_file, *j["latlon"])) for j in raw["junctions"]]


def _shape(pts: Any) -> list[list[float]]:
    return [[round(float(x), 1), round(float(y), 1)] for x, y, *_ in pts]


@lru_cache(maxsize=2)
def background(net_file: Path) -> dict[str, Any]:
    from atcs.networks.basemap import load

    return load(net_file)


def basemap(sid: str) -> dict[str, Any] | None:
    """Real buildings, streets and names around a real network; None for generated grids."""
    net_file = build_network(scenario_spec(sid).network)
    return background(net_file) if "greater_noida" in net_file.as_posix() else None


@lru_cache(maxsize=8)
def network(sid: str) -> dict[str, Any]:
    """Drawable geometry of a scenario's network plus phases and links of every signal."""
    import sumolib

    net_file = build_network(scenario_spec(sid).network)
    net = sumolib.net.readNet(str(net_file))
    ns = load_network_signals(net_file)
    edges = [
        {
            "id": e.getID(),
            "lanes": [
                {"shape": _shape(ln.getShape()), "width": round(ln.getWidth(), 1)}
                for ln in e.getLanes()
            ],
        }
        for e in net.getEdges(withInternal=False)
    ]
    junctions = [
        _shape(n.getShape())
        for n in net.getNodes()
        if n.getType() not in ("internal", "dead_end") and len(n.getShape()) > 2
    ]
    names = _junction_names(net_file)
    signals: list[dict[str, Any]] = []
    for tid, info in sorted(ns.tls.items()):
        pts = [net.getNode(j).getCoord() for j in info.junctions if net.hasNode(j)]
        x, y = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
        near = min(
            ((math.dist((x, y), (nx, ny)), n) for n, nx, ny in names), default=(math.inf, "")
        )
        signals.append(
            {
                "id": tid,
                "name": near[1] if near[0] <= NAME_RADIUS_M else tid,
                "x": round(x, 1),
                "y": round(y, 1),
                "links": [
                    {
                        "from": _shape(net.getLane(ls[0].in_lane).getShape())[-2:],
                        "to": _shape(net.getLane(ls[0].out_lane).getShape())[:2],
                    }
                    for ls in info.links
                ],
                "phases": [[i for i, c in enumerate(p) if c in GREEN] for p in info.phases],
            }
        )
    at = {j: s["name"] for s in signals for j in ns.tls[s["id"]].junctions}
    for d in edges:
        e = net.getEdge(d["id"])
        a, b = at.get(e.getFromNode().getID()), at.get(e.getToNode().getID())
        d["name"] = (
            f"{a} to {b}"
            if a and b and a != b
            else f"into {b}"
            if b
            else f"out of {a}"
            if a
            else e.getName() or f"road {d['id']}"
        )
    xmin, ymin, xmax, ymax = net.getBoundary()
    return {
        "scenario": sid,
        "places": [{"name": n, "x": round(x, 1), "y": round(y, 1)} for n, x, y in names],
        "bbox": [xmin, ymin, xmax, ymax],
        "edges": edges,
        "junctions": junctions,
        "signals": signals,
    }
