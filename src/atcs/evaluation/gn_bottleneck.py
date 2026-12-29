"""Where does the Pari Chowk - Alpha Circle road lose capacity? (Greater Noida, "current")

Stages, each cut out of ``current.net.xml`` with netconvert (edge ids kept):

1. ``road``        - the arterial between the two roundabouts, both directions, nothing else;
2. ``road_merges`` - plus the side roads that join or leave it between the roundabouts;
3. ``road_pari``   - plus the Pari Chowk ring and its arms;
4. ``road_both``   - plus the Alpha Circle ring and its arms;
5. ``full``        - the whole "current" network.

Each stage gets synthetic trips between its boundary edges (same generator, vehicle mix and
entry weights as the calibration), at increasing total demand, train seeds. Measured per
direction on the counted section: flow (vehicles first seen in 600-3600 s, per hour), demand
routed over the section (scheduled trips whose free-flow fastest path uses it), and how many
vehicles of the window could not enter the network. Optional sublane model
(``--lateral-resolution``) with its wall time. Static checks: lane connections and right of
way at every node of the road and at both rings.

``uv run python -m atcs.evaluation.gn_bottleneck`` writes ``results/greater_noida/bottleneck.json``.
"""

from __future__ import annotations

import json
import math
import multiprocessing as mp
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import sumolib
import yaml

from atcs import sumo_paths
from atcs.config import DemandSpec, NetworkSpec, ScenarioSpec, SimSpec
from atcs.evaluation.episode import run_episode
from atcs.evaluation.gn_demand import COUNTS, FlowCounter, location_edges
from atcs.networks.geo import lonlat_to_xy
from atcs.seeds import seeds_for

NET = Path("data/networks/greater_noida/current.net.xml")
NET_CFG = Path("configs/networks/greater_noida.yaml")
WORK = Path("cache") / "gn_bottleneck"
OUT = Path("results/greater_noida/bottleneck.json")
ROAD_TYPES = ("highway.secondary", "highway.primary")
ENDS = ("pari_chowk", "alpha_circle")
STAGES = ("road", "road_merges", "road_pari", "road_both", "full")


# ----------------------------------------------------------------------------- geometry
def _ring(net: sumolib.net.Net, name: str) -> Any:
    cfg = yaml.safe_load(NET_CFG.read_text(encoding="utf-8"))
    lat, lon = next(j["latlon"] for j in cfg["junctions"] if j["name"] == name)
    p = lonlat_to_xy(NET, lat, lon)

    def dist(rb: Any) -> float:
        xs = [net.getNode(n).getCoord() for n in rb.getNodes()]
        return math.dist(
            p, (float(np.mean([x for x, _ in xs])), float(np.mean([y for _, y in xs])))
        )

    return min(net.getRoundabouts(), key=dist)


def _road_path(net: sumolib.net.Net, a: Any, b: Any) -> list[Any]:
    """Fastest path (arterial edges only) from an exit of ring ``a`` to an entry of ring ``b``."""
    a_nodes, b_nodes = set(a.getNodes()), set(b.getNodes())
    ring_edges = set(a.getEdges()) | set(b.getEdges())
    exits = [
        e
        for n in a_nodes
        for e in net.getNode(n).getOutgoing()
        if e.getID() not in ring_edges and e.getType() in ROAD_TYPES
    ]
    best: tuple[float, list[Any]] | None = None
    for e in exits:
        for n in b_nodes:
            for f in net.getNode(n).getIncoming():
                if f.getID() in ring_edges or f.getType() not in ROAD_TYPES:
                    continue
                path, cost = net.getFastestPath(e, f)
                ok = (
                    path
                    and all(x.getType() in ROAD_TYPES for x in path)
                    and not any(x.getToNode().getID() in a_nodes for x in path[:-1])
                )
                if ok and (best is None or cost < best[0]):
                    best = (cost, list(path))
    if best is None:
        raise ValueError("no arterial path between the rings")
    return best[1]


def _arms(net: sumolib.net.Net, rb: Any, min_len: float = 150.0) -> set[str]:
    """Ring edges plus every edge entering/leaving the ring, extended until ``min_len``."""
    keep = set(rb.getEdges())
    for n in rb.getNodes():
        node = net.getNode(n)
        for e, fwd in [(x, False) for x in node.getIncoming()] + [
            (x, True) for x in node.getOutgoing()
        ]:
            total, cur = 0.0, e
            while cur is not None and cur.getID() not in keep:
                keep.add(cur.getID())
                total += cur.getLength()
                if total >= min_len:
                    break
                nxt = (
                    list(cur.getToNode().getOutgoing())
                    if fwd
                    else list(cur.getFromNode().getIncoming())
                )
                cur = nxt[0] if len(nxt) == 1 else None
    return keep


def stage_edges(net: sumolib.net.Net) -> dict[str, Any]:
    pari, alpha = _ring(net, ENDS[0]), _ring(net, ENDS[1])
    fwd = _road_path(net, pari, alpha)  # Pari Chowk -> Alpha Circle
    bwd = _road_path(net, alpha, pari)
    road = {e.getID() for e in fwd + bwd}
    inner_nodes = {e.getToNode().getID() for e in fwd[:-1] + bwd[:-1]}
    merges = set(road)
    side: list[str] = []
    for n in inner_nodes:
        node = net.getNode(n)
        for e in list(node.getIncoming()) + list(node.getOutgoing()):
            if e.getID() not in road and e.getFunction() != "internal":
                merges.add(e.getID())
                side.append(e.getID())
    with_pari = merges | _arms(net, pari)
    both = with_pari | _arms(net, alpha)
    return {
        "pari_to_alpha": [e.getID() for e in fwd],
        "alpha_to_pari": [e.getID() for e in bwd],
        "side_edges": sorted(side),
        "rings": {ENDS[0]: sorted(pari.getNodes()), ENDS[1]: sorted(alpha.getNodes())},
        "stages": {
            "road": sorted(road),
            "road_merges": sorted(merges),
            "road_pari": sorted(with_pari),
            "road_both": sorted(both),
        },
    }


def cut(edges: list[str], out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    lst = out.with_suffix(".edges.txt")
    lst.write_text("\n".join(edges), encoding="utf-8")
    cmd = [
        str(sumo_paths.binary("netconvert")),
        "-s",
        str(NET),
        "--keep-edges.input-file",
        str(lst),
        "--lefthand",
        "true",
        "-o",
        str(out),
        "--no-warnings",
        "true",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[-2000:])
    return out


# ----------------------------------------------------------------------------- static checks
def static_checks(net: sumolib.net.Net, geo: dict[str, Any]) -> dict[str, Any]:
    """Lane counts, connected lanes and right of way along the road and at the ring entries."""
    road = geo["pari_to_alpha"] + geo["alpha_to_pari"]
    rows = []
    for eid in road:
        e = net.getEdge(eid)
        node = e.getToNode()
        conns = [c for c in e.getOutgoing().values() for c in c]
        rows.append(
            {
                "edge": eid,
                "lanes": e.getLaneNumber(),
                "length_m": round(e.getLength(), 1),
                "to_node": node.getID(),
                "node_type": node.getType(),
                "lanes_with_connection": len({c.getFromLane().getIndex() for c in conns}),
                "to": sorted(
                    {
                        f"{c.getTo().getID()} (lanes {c.getTo().getLaneNumber()}, {c.getState()})"
                        for c in conns
                    }
                ),
            }
        )
    entries = {}
    for name, nodes in geo["rings"].items():
        ring = set()
        for n in nodes:
            for e in net.getNode(n).getOutgoing():
                if e.getToNode().getID() in nodes:
                    ring.add(e.getID())
        ent = []
        for n in nodes:
            for e in net.getNode(n).getIncoming():
                if e.getID() in ring:
                    continue
                conns = [c for cs in e.getOutgoing().values() for c in cs]
                ent.append(
                    {
                        "edge": e.getID(),
                        "type": e.getType(),
                        "lanes": e.getLaneNumber(),
                        "lanes_into_ring": len(
                            {c.getFromLane().getIndex() for c in conns if c.getTo().getID() in ring}
                        ),
                        "right_of_way": sorted({c.getState() for c in conns}),
                    }
                )
        entries[name] = {
            "ring_lanes": sorted({net.getEdge(e).getLaneNumber() for e in ring}),
            "ring_length_m": round(sum(net.getEdge(e).getLength() for e in ring), 1),
            "entries": ent,
        }
    return {"road": rows, "rings": entries}


# ----------------------------------------------------------------------------- runs
def _scenario(stage: str, net_file: Path, rate: float, counts: dict[str, Any]) -> ScenarioSpec:
    return ScenarioSpec(
        name=f"gnb_{stage}",
        network=NetworkSpec(kind="file", path=net_file.as_posix()),
        demand=DemandSpec(
            rate_veh_per_hour=rate,
            vehicle_mix={k: float(v) for k, v in counts["vehicle_mix"].items()},
            terminal_weight="lanes",
            terminal_type_weights={
                k: float(v) for k, v in counts.get("terminal_type_weights", {}).items()
            },
        ),
    )


def _run(args: tuple[str, str, float, int, float | None, dict[str, list[str]]]) -> dict[str, Any]:
    stage, net_path, rate, seed, lat, dirs = args
    counts = yaml.safe_load(COUNTS.read_text(encoding="utf-8"))
    t0, t1 = counts["calibration"]["window_s"]
    net_file = Path(net_path)
    sc = _scenario(stage, net_file, rate, counts)
    sim = SimSpec(end_cap=4500, lateral_resolution=lat)
    section = {
        d: [e for e in dirs[d] if e in dirs["section"]] for d in ("pari_to_alpha", "alpha_to_pari")
    }
    counter = FlowCounter(section)
    work = WORK / "runs" / f"{stage}_{int(rate)}_{seed}_{lat}"
    w0 = time.perf_counter()
    res = run_episode(sc, seed, sim, work, counter)
    wall = time.perf_counter() - w0
    net = sumolib.net.readNet(str(net_file))
    v = res.vehicles
    win = v[(v.scheduled_depart >= t0) & (v.scheduled_depart < t1)]
    scale = 3600.0 / (t1 - t0)
    # demand routed over the section: free-flow fastest path of each scheduled trip
    trips = {t.id: t for t in _trips(sc, seed, work)}
    routed = dict.fromkeys(section, 0)
    for vid in win.id:
        t = trips.get(vid)
        if t is None:
            continue
        path, _ = net.getFastestPath(net.getEdge(t.origin), net.getEdge(t.destination))
        ids = {e.getID() for e in path or []}
        for d, eds in section.items():
            if ids & set(eds):
                routed[d] += 1
    out: dict[str, Any] = {
        "stage": stage,
        "rate_veh_per_hour": rate,
        "seed": seed,
        "lateral_resolution": lat,
        "wall_s": round(wall, 1),
        "not_inserted_in_window": int((~win.inserted.astype(bool)).sum()),
        "scheduled_in_window": len(win),
        "mean_depart_delay_s": round(float(win.depart_delay.mean()), 1),
        "gridlock": bool(res.summary["gridlock"]),
    }
    for d in section:
        seen = counter.first_seen[d]
        out[f"flow_{d}"] = round(sum(1 for ts in seen.values() if t0 <= ts < t1) * scale, 1)
        out[f"routed_{d}"] = round(routed[d] * scale, 1)
    return out


def _trips(sc: ScenarioSpec, seed: int, work: Path) -> list[Any]:
    from atcs.evaluation.episode import prepare

    _, demand = prepare(sc, seed, work)
    return demand.trips


def main(workers: int = 2) -> dict[str, Any]:
    counts = yaml.safe_load(COUNTS.read_text(encoding="utf-8"))
    net = sumolib.net.readNet(str(NET))
    geo = stage_edges(net)
    loc = next(x for x in counts["locations"] if x["name"] == "pari_alpha")
    section = location_edges(NET, loc)
    for d in ("pari_to_alpha", "alpha_to_pari"):
        assert set(section) & set(geo[d]), f"count section not on the {d} path"
    nets = {s: cut(geo["stages"][s], WORK / f"{s}.net.xml") for s in STAGES[:-1]}
    nets["full"] = NET
    dirs = {
        "pari_to_alpha": geo["pari_to_alpha"],
        "alpha_to_pari": geo["alpha_to_pari"],
        "section": section,
    }
    seeds = seeds_for("train", 2)
    rates = {
        "road": [6000, 9000, 12000, 16000],
        "road_merges": [6000, 9000, 12000, 16000],
        "road_pari": [3000, 6000, 9000, 12000],
        "road_both": [3000, 6000, 9000, 12000],
        "full": [2500, 3500, 5500],
    }
    jobs = [
        (s, str(nets[s]), float(r), seed, lat, dirs)
        for s in STAGES
        for r in rates[s]
        for seed in seeds
        for lat in (None, 0.8)
    ]
    with mp.get_context("spawn").Pool(workers) as pool:
        rows = pool.map(_run, jobs, chunksize=1)
    report = {
        "network": NET.as_posix(),
        "version": "current",
        "count_section_edges": section,
        "direction_note": (
            "pari_to_alpha and alpha_to_pari are the two carriageways of the counted section"
        ),
        "geometry": geo,
        "static": static_checks(net, geo),
        "seeds": seeds,
        "runs": rows,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


# ----------------------------------------------------------------------------- report
class _HaltSnapshot:
    """Edges with the most halting vehicles at a few times (where the queue forms)."""

    def __init__(self, net: sumolib.net.Net, times: tuple[int, ...]) -> None:
        self.net = net
        self.times = set(times)
        self.rows: dict[int, list[dict[str, Any]]] = {}

    def on_start(self, runner: Any) -> None:
        pass

    def on_step(self, runner: Any) -> None:
        t = int(runner.time)
        if t not in self.times:
            return
        rows = []
        for e in self.net.getEdges():
            h = runner.conn.edge.getLastStepHaltingNumber(e.getID())
            if h:
                rows.append(
                    {
                        "edge": e.getID(),
                        "halting": int(h),
                        "lanes": e.getLaneNumber(),
                        "to_node": e.getToNode().getID(),
                    }
                )
        self.rows[t] = sorted(rows, key=lambda r: -r["halting"])[:5]


def queue_snapshot(stage: str = "road_pari", rate: float = 3000.0, seed: int = 0) -> dict[str, Any]:
    counts = yaml.safe_load(COUNTS.read_text(encoding="utf-8"))
    net_file = WORK / f"{stage}.net.xml"
    net = sumolib.net.readNet(str(net_file))
    hook = _HaltSnapshot(net, (600, 1200, 1800, 2400))
    sc = _scenario(stage, net_file, rate, counts)
    run_episode(sc, seed, SimSpec(end_cap=2500), WORK / "snapshot", hook)
    merges = {}
    for rb in net.getRoundabouts():
        for nid in rb.getNodes():
            node = net.getNode(nid)
            ins = [(e.getID(), e.getLaneNumber()) for e in node.getIncoming()]
            outs = [(e.getID(), e.getLaneNumber()) for e in node.getOutgoing()]
            if len(ins) > 1:
                merges[nid] = {"in": ins, "out": outs}
    return {
        "stage": stage,
        "rate_veh_per_hour": rate,
        "seed": seed,
        "top_halting_edges": hook.rows,
        "ring_merge_nodes": merges,
    }


def write_report() -> str:
    import pandas as pd

    d = json.loads(OUT.read_text(encoding="utf-8"))
    snap = queue_snapshot()
    d["queue_snapshot"] = snap
    OUT.write_text(json.dumps(d, indent=2), encoding="utf-8")
    df = pd.DataFrame(d["runs"])
    df["sublane"] = df.lateral_resolution.notna()
    g = (
        df.groupby(["stage", "rate_veh_per_hour", "sublane"])
        .agg(
            flow_pa=("flow_pari_to_alpha", "mean"),
            routed_pa=("routed_pari_to_alpha", "mean"),
            flow_ap=("flow_alpha_to_pari", "mean"),
            routed_ap=("routed_alpha_to_pari", "mean"),
            not_in=("not_inserted_in_window", "mean"),
            sched=("scheduled_in_window", "mean"),
            wall=("wall_s", "mean"),
        )
        .reset_index()
    )
    g["order"] = g.stage.map({s: i for i, s in enumerate(STAGES)})
    g = g.sort_values(["order", "rate_veh_per_hour", "sublane"])
    lines = [
        '# Pari Chowk - Alpha Circle road: where the flow is lost ("current")',
        "",
        "Generated by `uv run python -m atcs.evaluation.gn_bottleneck` (runs) and",
        "`... gn_bottleneck report` (this file). Train seeds "
        f"{d['seeds']}, measured 600-3600 s, per hour. Flow = vehicles first seen on the counted",
        "section; routed = scheduled trips whose free-flow fastest path uses it; not inserted =",
        "trips of the window still waiting to enter at the end. Both directions are reported",
        "separately (P->A = Pari Chowk to Alpha Circle). Sublane = `--lateral-resolution 0.8`.",
        "",
        "| Stage | Total demand (veh/h) | Sublane | Flow P->A | Routed P->A | Flow A->P "
        "| Routed A->P | Not inserted / scheduled | Wall (s) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for _, r in g.iterrows():
        lines.append(
            f"| {r.stage} | {r.rate_veh_per_hour:.0f} | {'yes' if r.sublane else 'no'} "
            f"| {r.flow_pa:.0f} | {r.routed_pa:.0f} | {r.flow_ap:.0f} | {r.routed_ap:.0f} "
            f"| {r.not_in:.0f} / {r.sched:.0f} | {r.wall:.1f} |"
        )
    lines += [
        "",
        f"Queue snapshot ({snap['stage']}, {snap['rate_veh_per_hour']:.0f} veh/h, seed "
        f"{snap['seed']}): edges with the most halting vehicles",
        "",
    ]
    for t, rows in snap["top_halting_edges"].items():
        cells = ", ".join(f"{r['edge']} ({r['lanes']} lanes) {r['halting']}" for r in rows)
        lines.append(f"- t = {t} s: {cells}")
    lines += ["", "Ring nodes where two roads merge (incoming -> outgoing, lanes):", ""]
    for nid, m in snap["ring_merge_nodes"].items():
        ins = " + ".join(f"{e} ({n})" for e, n in m["in"])
        outs = ", ".join(f"{e} ({n})" for e, n in m["out"])
        lines.append(f"- {nid}: {ins} -> {outs}")
    st = d["static"]
    lines += ["", "Ring entries (all lanes connected; right of way m = entry yields):", ""]
    for name, ring in st["rings"].items():
        ents = "; ".join(
            f"{e['edge']} {e['type'].split('.')[-1]} {e['lanes_into_ring']}/{e['lanes']} lanes "
            f"{','.join(e['right_of_way'])}"
            for e in ring["entries"]
        )
        lines.append(
            f"- {name}: ring {ring['ring_lanes']} lanes, {ring['ring_length_m']} m around; {ents}"
        )
    text = "\n".join(lines) + "\n"
    OUT.with_suffix(".md").write_text(text, encoding="utf-8")
    return text


if __name__ == "__main__":
    if sys.argv[1:2] == ["report"]:
        print(write_report())
    else:
        main(*(int(a) for a in sys.argv[1:]))
