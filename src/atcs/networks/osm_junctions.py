"""List main-road junction candidates in an OSM extract (for choosing the real-map area).

A junction is where at least three main-road arms meet. Nodes of a dual carriageway crossing
(within ``cluster_m``) and all nodes of one roundabout ring are merged into one junction.
Output columns: id, lat, lon, type (roundabout / traffic_signals / unsignalised), arms, road names,
highway classes, OSM node ids, and distance to each named target point.
"""

from __future__ import annotations

import itertools
import math
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

import pandas as pd

MAIN = {"motorway", "trunk", "primary", "secondary"}
LINKS = {f"{c}_link" for c in MAIN}


def _dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat = math.radians((a[0] + b[0]) / 2)
    dx = (a[1] - b[1]) * 111_320 * math.cos(lat)
    dy = (a[0] - b[0]) * 110_540
    return math.hypot(dx, dy)


def junction_candidates(
    osm_file: Path,
    targets: dict[str, tuple[float, float]],
    cluster_m: float = 60.0,
    include_tertiary: bool = False,
    roundabout_ways: frozenset[str] = frozenset(),
) -> pd.DataFrame:
    """``roundabout_ways``: way ids to treat as roundabouts although OSM lacks the tag.
    Column ``members`` holds every OSM node id of the junction (space separated)."""
    main = MAIN | ({"tertiary"} if include_tertiary else set())
    links = {f"{c}_link" for c in main}
    root = ET.parse(osm_file).getroot()
    pos = {
        n.get("id", ""): (float(n.get("lat", 0)), float(n.get("lon", 0))) for n in root.iter("node")
    }
    node_tags = {
        n.get("id", ""): {t.get("k"): t.get("v") for t in n.iter("tag")} for n in root.iter("node")
    }
    neigh: dict[str, set[str]] = defaultdict(set)
    names: dict[str, set[str]] = defaultdict(set)
    classes: dict[str, set[str]] = defaultdict(set)
    ring_ways: list[list[str]] = []
    for w in root.iter("way"):
        tags = {t.get("k"): t.get("v") for t in w.iter("tag")}
        hw = tags.get("highway", "")
        if hw not in main and hw not in links:
            continue
        nds = [nd.get("ref", "") for nd in w.iter("nd")]
        if tags.get("junction") in ("roundabout", "circular") or w.get("id") in roundabout_ways:
            ring_ways.append(nds)
        for a, b in itertools.pairwise(nds):
            neigh[a].add(b)
            neigh[b].add(a)
        for n in nds:
            name = tags.get("name")
            if name:
                names[n].add(name)
            classes[n].add(hw)
    # roundabout rings: union nodes of connected ring ways
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        while parent.get(x, x) != x:
            parent[x] = parent.get(parent[x], parent[x])
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    ring_nodes: set[str] = set()
    for nds in ring_ways:
        for n in nds:
            ring_nodes.add(n)
            union(nds[0], n)
    # plain junction nodes: >= 3 neighbours
    cand = [n for n, nb in neigh.items() if len(nb) >= 3 and n not in ring_nodes]
    for i, a in enumerate(cand):
        for b in cand[i + 1 :]:
            if _dist(pos[a], pos[b]) <= cluster_m:
                union(a, b)
    groups: dict[str, list[str]] = defaultdict(list)
    for n in list(ring_nodes) + cand:
        groups[find(n)].append(n)
    rows = []
    for members in groups.values():
        mset = set(members)
        arms = {nb for n in members for nb in neigh[n] if nb not in mset}
        if len(arms) < 3:
            continue
        lat = sum(pos[n][0] for n in members) / len(members)
        lon = sum(pos[n][1] for n in members) / len(members)
        is_ring = bool(mset & ring_nodes)
        signals = any(node_tags.get(n, {}).get("highway") == "traffic_signals" for n in members)
        row = {
            "lat": round(lat, 5),
            "lon": round(lon, 5),
            "type": "roundabout" if is_ring else ("traffic_signals" if signals else "unsignalised"),
            "arms": len(arms),
            "roads": "; ".join(sorted({x for n in members for x in names[n]})),
            "classes": ",".join(sorted({x for n in members for x in classes[n]})),
            "osm_nodes": " ".join(sorted(members)[:12]),
            "members": " ".join(sorted(members)),
        }
        for name, p in targets.items():
            row[f"d_{name}"] = round(_dist((lat, lon), p))
        rows.append(row)
    df = pd.DataFrame(rows).sort_values(["lat", "lon"]).reset_index(drop=True)
    df.insert(0, "id", [f"J{i:02d}" for i in range(len(df))])
    return df
