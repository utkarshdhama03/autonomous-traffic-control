"""Build the Greater Noida networks from the committed OpenStreetMap extract (ODbL).

Steps (all driven by ``configs/networks/greater_noida.yaml``):
1. Fix: ways listed in ``roundabout_fix_ways`` (closed one-way rings missing the tag) get
   ``junction=roundabout``.
2. Junctions: main-road junction clusters are found in the extract (``osm_junctions``); each
   configured junction is the cluster nearest its coordinates, so signals cover exactly that
   junction's OSM nodes and never a neighbour's.
3. Crop: keep main-road nodes within ``buffer_m`` of the corridor polylines; ways are split where
   they leave the corridor.
4. ``current``: convert as is (roundabouts stay roundabouts, no signals).
5. ``signalized``: each selected roundabout ring is collapsed into one node (modelled as a
   roundabout replaced by a signalised intersection); every SUMO junction made of the selected
   clusters' nodes gets a static signal, joined into one controller per junction.
Both use left-hand traffic.
"""

from __future__ import annotations

import itertools
import json
import math
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import sumolib
import yaml

from atcs import sumo_paths
from atcs.networks.osm_junctions import junction_candidates

ROAD_TYPES = (
    "highway.motorway,highway.motorway_link,highway.trunk,highway.trunk_link,"
    "highway.primary,highway.primary_link,highway.secondary,highway.secondary_link,"
    "highway.tertiary,highway.tertiary_link"
)
GN_CONFIG = Path("configs/networks/greater_noida.yaml")
GN_DIR = Path("data/networks/greater_noida")
GN_RESULTS = Path("results/greater_noida")
GN_ROUTECHECK = "configs/scenarios/greater_noida/routecheck_{v}.yaml"


def _xy(lat: float, lon: float, lat0: float) -> tuple[float, float]:
    return lon * 111_320 * math.cos(math.radians(lat0)), lat * 110_540


def _seg_dist(p: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    ax, ay = a
    bx, by = b
    px, py = p
    dx, dy = bx - ax, by - ay
    t = (
        0.0
        if dx == dy == 0
        else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    )
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def apply_fixes(raw: Path, out: Path, roundabout_ways: set[str]) -> None:
    tree = ET.parse(raw)
    for w in tree.getroot().findall("way"):
        if w.get("id") in roundabout_ways:
            tags = {t.get("k"): t for t in w.findall("tag")}
            if "junction" in tags:
                tags["junction"].set("v", "roundabout")
            else:
                ET.SubElement(w, "tag", k="junction", v="roundabout")
    out.parent.mkdir(parents=True, exist_ok=True)
    tree.write(out, encoding="utf-8", xml_declaration=True)


def crop(
    osm: Path,
    out: Path,
    corridors: list[list[tuple[float, float]]],
    buffer_m: float,
    collapse: list[set[str]] | None = None,
) -> dict[str, str]:
    """Write an OSM file with only the corridors. ``collapse``: node sets of roundabout rings to
    merge into one node each. Returns the node remapping (ring node -> representative)."""
    tree = ET.parse(osm)
    root = tree.getroot()
    lat0 = corridors[0][0][0]
    segs = [
        (_xy(*a, lat0), _xy(*b, lat0)) for line in corridors for a, b in itertools.pairwise(line)
    ]
    nodes = {n.get("id", ""): n for n in root.findall("node")}
    pos = {i: _xy(float(n.get("lat", 0)), float(n.get("lon", 0)), lat0) for i, n in nodes.items()}
    inside = {i for i, p in pos.items() if min(_seg_dist(p, a, b) for a, b in segs) <= buffer_m}
    remap: dict[str, str] = {}
    for members in collapse or []:
        rep = sorted(members)[0]
        lat = sum(float(nodes[n].get("lat", 0)) for n in members) / len(members)
        lon = sum(float(nodes[n].get("lon", 0)) for n in members) / len(members)
        nodes[rep].set("lat", f"{lat:.7f}")
        nodes[rep].set("lon", f"{lon:.7f}")
        for n in members:
            remap[n] = rep
    reps = set(remap.values())
    for w in list(root.findall("way")):
        nd_elems = w.findall("nd")
        refs = [remap.get(nd.get("ref", ""), nd.get("ref", "")) for nd in nd_elems]
        if remap and len(set(refs)) == 1:  # a ring way that collapsed to a point
            root.remove(w)
            continue
        runs: list[list[str]] = [[]]
        for ref in refs:
            if ref in inside or ref in reps:
                if not runs[-1] or runs[-1][-1] != ref:
                    runs[-1].append(ref)
            elif runs[-1]:
                runs.append([])
        runs = [r for r in runs if len(r) >= 2]
        if not runs:
            root.remove(w)
            continue
        tag_elems = w.findall("tag")
        for nd in nd_elems:
            w.remove(nd)
        for ref in runs[0]:
            ET.SubElement(w, "nd", ref=ref)
        for k, extra in enumerate(runs[1:], 1):  # split ways that leave and re-enter
            # negative ids are the OSM convention for new objects: no clash with real ids
            nw = ET.SubElement(root, "way", id=f"-{w.get('id')}{k:02d}")
            for ref in extra:
                ET.SubElement(nw, "nd", ref=ref)
            for t in tag_elems:
                ET.SubElement(nw, "tag", k=t.get("k", ""), v=t.get("v", ""))
    used = {nd.get("ref", "") for w in root.findall("way") for nd in w.findall("nd")}
    for nid, elem in list(nodes.items()):
        if nid not in used:
            root.remove(elem)
    out.parent.mkdir(parents=True, exist_ok=True)
    tree.write(out, encoding="utf-8", xml_declaration=True)
    return remap


def netconvert(
    osm: Path, out: Path, tls: list[str] | None = None, typemap: Path | None = None
) -> None:
    cmd = [
        str(sumo_paths.binary("netconvert")),
        "--osm-files", str(osm),
        "--lefthand", "true",
        "--keep-edges.by-type", ROAD_TYPES,
        "--geometry.remove", "true",
        "--ramps.guess", "true",
        "--roundabouts.guess", "true",
        "--junctions.join", "true",
        "--junctions.join-dist", "25",
        "--remove-edges.isolated", "true",
        "--keep-edges.components", "1",
        "--no-turnarounds.except-deadend", "true",
        "--output.street-names", "true",
        "--tls.guess", "false",
        "--tls.default-type", "static",
        "--tls.layout", "incoming",
        "--osm.turn-lanes", "true",
        "--seed", "0",
        "-o", str(out),
    ]  # fmt: skip
    if typemap is not None:
        default = sumo_paths.sumo_home() / "data" / "typemap" / "osmNetconvert.typ.xml"
        cmd += ["--type-files", f"{default},{typemap}"]
    if tls:
        cmd += ["--tls.set", ",".join(tls), "--tls.join", "true", "--tls.join-dist", "90"]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"netconvert failed:\n{proc.stderr[-3000:]}")


def sumo_junctions_of(net_file: Path, osm_nodes: set[str]) -> list[str]:
    """SUMO junctions (>= 2 incoming roads) made of any of these OSM nodes. SUMO keeps OSM node
    ids; joined junctions embed their members' ids."""
    net = sumolib.net.readNet(str(net_file))
    out = []
    for node in net.getNodes():
        if node.getType() == "dead_end" or len(node.getIncoming()) < 2:
            continue
        parts = set(node.getID().replace("cluster_", "").replace("joinedS_", "").split("_"))
        if parts & osm_nodes:
            out.append(node.getID())
    return sorted(out)


def build_greater_noida(config: Path = GN_CONFIG, out_dir: Path | None = None) -> dict[str, Any]:
    cfg = yaml.safe_load(config.read_text(encoding="utf-8"))
    raw = (config.parent / cfg["raw_osm"]).resolve()
    out_dir = out_dir or Path(cfg["out_dir"])
    corridors = [[(float(a), float(b)) for a, b in line] for line in cfg["corridors"]]
    fix_ways = {str(w) for w in cfg.get("roundabout_fix_ways", [])}
    typemap = (config.parent / cfg["typemap"]) if cfg.get("typemap") else None
    fixed = out_dir / "_fixed.osm"
    apply_fixes(raw, fixed, fix_ways)
    cands = junction_candidates(
        fixed, {}, include_tertiary=True, roundabout_ways=frozenset(fix_ways)
    )
    lat0 = corridors[0][0][0]
    chosen: dict[str, dict[str, Any]] = {}
    for j in cfg["junctions"]:
        p = _xy(float(j["latlon"][0]), float(j["latlon"][1]), lat0)
        d = [
            math.dist(_xy(float(la), float(lo), lat0), p)
            for la, lo in zip(cands.lat, cands.lon, strict=True)
        ]
        k = min(range(len(d)), key=d.__getitem__)
        if d[k] > cfg.get("match_radius_m", 80):
            raise ValueError(f"{j['name']}: no junction cluster within range ({d[k]:.0f} m)")
        row = cands.iloc[k]
        chosen[j["name"]] = {
            "cluster": str(row.id),
            "osm_type": str(row.type),
            "arms": int(row.arms),
            "distance_m": round(float(d[k]), 1),
            "members": set(str(row.members).split()),
            "signalize": bool(j.get("signalize", False)),
        }
    # current
    crop(fixed, out_dir / "current.osm", corridors, cfg["buffer_m"])
    netconvert(out_dir / "current.osm", out_dir / "current.net.xml", typemap=typemap)
    # signalized
    rings = [
        c["members"] for c in chosen.values() if c["signalize"] and c["osm_type"] == "roundabout"
    ]
    remap = crop(fixed, out_dir / "signalized.osm", corridors, cfg["buffer_m"], collapse=rings)
    pre = out_dir / "_signalized_pre.net.xml"
    netconvert(out_dir / "signalized.osm", pre, typemap=typemap)
    tls_nodes: dict[str, list[str]] = {}
    for name, c in chosen.items():
        if not c["signalize"]:
            continue
        osm_ids = c["members"] | {remap[m] for m in c["members"] if m in remap}
        tls_nodes[name] = sumo_junctions_of(pre, osm_ids)
        if not tls_nodes[name]:
            raise ValueError(f"{name}: cluster {c['cluster']} has no junction in the network")
    all_ids = sorted({n for v in tls_nodes.values() for n in v})
    netconvert(
        out_dir / "signalized.osm", out_dir / "signalized.net.xml", tls=all_ids, typemap=typemap
    )
    pre.unlink()
    fixed.unlink()
    report = {
        name: {k: v for k, v in c.items() if k != "members"}
        | {"sumo_junctions": tls_nodes.get(name, [])}
        for name, c in chosen.items()
    }
    return {"junctions": report}


def greater_noida_check(seed: int = 0, write: bool = True) -> dict[str, Any]:
    """Generate route-check trips on both versions and route them with duarouter."""
    from atcs.config import load_scenario
    from atcs.networks.build import build_network
    from atcs.networks.route_check import route_check
    from atcs.scenarios.demand import build_demand

    out: dict[str, Any] = {}
    for v in ("current", "signalized"):
        sc = load_scenario(GN_ROUTECHECK.format(v=v))
        nf = build_network(sc.network)
        net = sumolib.net.readNet(str(nf))
        work = Path("cache") / "gn_check" / v
        work.mkdir(parents=True, exist_ok=True)
        d = build_demand(sc, net, seed, work / "trips.rou.xml")
        res = route_check(nf, d.route_file, work)
        junction_types: dict[str, int] = {}
        for n in net.getNodes():
            junction_types[n.getType()] = junction_types.get(n.getType(), 0) + 1
        out[v] = {
            **res,
            "seed": seed,
            "nodes": len(net.getNodes()),
            "edges": len(net.getEdges()),
            "roundabouts": len(net.getRoundabouts()),
            "junction_types": junction_types,
            "lefthand": 'lefthand="true"' in nf.read_text(encoding="utf-8")[:5000],
        }
    from atcs.signals.clearance import all_red_times
    from atcs.signals.network_signals import load_network_signals

    sig = GN_DIR / "signalized.net.xml"
    out["signalized"]["all_red_s"] = all_red_times(sig, load_network_signals(sig), 2.0)
    if write:
        GN_RESULTS.mkdir(parents=True, exist_ok=True)
        (GN_RESULTS / "route_check.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


def pari_chowk_signal() -> str:
    report = json.loads((GN_RESULTS / "build_report.json").read_text(encoding="utf-8"))
    ns = sumolib.net.readNet(str(GN_DIR / "signalized.net.xml"))
    nodes = report["junctions"]["pari_chowk"]["sumo_junctions"]
    return str(next(n for n in nodes if ns.hasNode(n)))


def greater_noida_screenshots(at_time: float = 300.0) -> list[Path]:
    from atcs.networks.screenshot import screenshot_checked

    sig = sumolib.net.readNet(str(GN_DIR / "signalized.net.xml"))
    pari = sig.getNode(pari_chowk_signal()).getCoord()
    shots = []
    for v in ("current", "signalized"):
        net = GN_DIR / f"{v}.net.xml"
        routes = Path("cache") / "gn_check" / v / "routed.rou.xml"
        if not routes.exists():
            raise FileNotFoundError(f"{routes}: run `atcs osm-check` first")
        shots.append(
            screenshot_checked(net, routes, GN_RESULTS / f"screenshot_{v}_overview.png", at_time)
        )
        shots.append(
            screenshot_checked(
                net,
                routes,
                GN_RESULTS / f"screenshot_{v}_pari_chowk.png",
                120.0,  # close-up: earlier time, few vehicles, signals readable
                center=pari,
                zoom=2500,
            )
        )
    return shots
