"""Seeded demand generation: boundary-to-boundary trips with a time-varying rate.

Trips are written as ``<trip from to>``; SUMO routes each trip on insertion with free-flow
travel times, so routing is deterministic for a given network.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import quoteattr

import numpy as np
import sumolib

from atcs.config import (
    AccidentEvent,
    ConstructionEvent,
    DemandSpec,
    EmergencySpec,
    ScenarioSpec,
    WeatherSpec,
)


@dataclass(frozen=True)
class VType:
    id: str
    vclass: str
    emission: str
    length: float
    accel: float
    decel: float
    max_speed: float
    color: str
    gui_shape: str
    speed_dev: float = 0.1
    tau: float = 1.0
    min_gap: float = 2.5


VTYPES: dict[str, VType] = {
    "car": VType(
        "car", "passenger", "HBEFA4/PC_petrol_Euro-6ab", 4.5, 2.6, 4.5, 50, "1,1,0", "passenger"
    ),
    "motorcycle": VType(
        "motorcycle",
        "motorcycle",
        "HBEFA4/MC_4S_gt250cc_Euro-4",
        2.2,
        3.5,
        6.0,
        40,
        "0,1,1",
        "motorcycle",
        min_gap=1.5,
    ),
    "bus": VType(
        "bus", "bus", "HBEFA4/UBus_Std_gt15-18t_Euro-VI_A-C", 12.0, 1.2, 4.0, 25, "0,0,1", "bus"
    ),
    "truck": VType(
        "truck", "truck", "HBEFA4/RT_le7.5t_Euro-VI_A-C", 7.5, 1.3, 4.0, 25, "0.6,0.3,0", "truck"
    ),
    "emergency": VType(
        "emergency",
        "emergency",
        "HBEFA4/PC_diesel_Euro-6ab",
        6.5,
        3.0,
        6.0,
        50,
        "1,0,0",
        "emergency",
        speed_dev=0.05,
    ),
    # Indian mix (Greater Noida): auto-rickshaws (3-wheelers) and cycles/cycle-rickshaws.
    # No HBEFA class exists for 3-wheelers; a small petrol motorcycle class is the nearest proxy.
    # Cycles are modelled as slow passenger-class vehicles (max 5 m/s) so they route like cars.
    "auto_rickshaw": VType(
        "auto_rickshaw",
        "passenger",
        "HBEFA4/MC_4S_gt250cc_Euro-4",
        3.2,
        1.5,
        4.0,
        13.9,
        "0.1,0.6,0.1",
        "passenger/van",
    ),
    "cycle": VType(
        "cycle", "passenger", "Zero", 1.9, 0.8, 3.0, 5.0, "0.4,0.8,0.4", "bicycle", min_gap=1.0
    ),
}

# Passenger-car units per vehicle type, used to compare simulated flows with PCU counts.
# Car 1, two-wheeler 0.8, auto 2, bus 2.2 as stated in the traffic assessment (see
# data/sources/ec_traffic_assessment_excerpt.txt); truck 2.2 (as bus) and cycle 0.5 assumed.
PCU = {
    "car": 1.0,
    "motorcycle": 0.8,
    "auto_rickshaw": 2.0,
    "bus": 2.2,
    "truck": 2.2,
    "cycle": 0.5,
    "emergency": 1.0,
}

EMERGENCY_TYPE = "emergency"
EVENT_PREFIX = "event_"  # vehicles that belong to an event (not counted as demand)


@dataclass(frozen=True)
class Trip:
    id: str
    depart: float
    origin: str
    destination: str
    vtype: str


@dataclass(frozen=True)
class Terminals:
    """Entry and exit edges at the network boundary, with compass side."""

    origins: list[tuple[str, str, str]]  # (edge id, side, boundary node)
    destinations: list[tuple[str, str, float, float, str]]  # (edge id, side, x, y, node)
    bbox: tuple[float, float, float, float]
    interior_edges: list[
        str
    ]  # long (>= 100 m) inner edges touching a signal (lane-blocking events)
    reach: dict[str, frozenset[str]] = field(default_factory=dict)  # origin -> reachable exits
    lanes: dict[str, int] = field(default_factory=dict)  # terminal edge -> lane count
    types: dict[str, str] = field(default_factory=dict)  # terminal edge -> SUMO edge type


def _side(x: float, y: float, bbox: tuple[float, float, float, float]) -> str:
    xmin, ymin, xmax, ymax = bbox
    cx, cy = (xmin + xmax) / 2, (ymin + ymax) / 2
    dx = (x - cx) / max(xmax - xmin, 1.0)
    dy = (y - cy) / max(ymax - ymin, 1.0)
    if abs(dx) >= abs(dy):
        return "E" if dx > 0 else "W"
    return "N" if dy > 0 else "S"


def _hull(points: list[tuple[float, float]]) -> set[int]:
    """Indices of points on the convex hull (monotone chain)."""
    idx = sorted(range(len(points)), key=lambda i: points[i])

    def cross(o: int, a: int, b: int) -> float:
        (ox, oy), (ax, ay), (bx, by) = points[o], points[a], points[b]
        return (ax - ox) * (by - oy) - (ay - oy) * (bx - ox)

    lower: list[int] = []
    for i in idx:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], i) <= 0:
            lower.pop()
        lower.append(i)
    upper: list[int] = []
    for i in reversed(idx):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], i) <= 0:
            upper.pop()
        upper.append(i)
    return set(lower[:-1] + upper[:-1])


def find_terminals(net: sumolib.net.Net) -> Terminals:
    nodes = [n for n in net.getNodes() if n.getType() != "internal"]
    xs = [n.getCoord()[0] for n in nodes]
    ys = [n.getCoord()[1] for n in nodes]
    bbox = (min(xs), min(ys), max(xs), max(ys))
    dead_ends = {n.getID() for n in nodes if n.getType() == "dead_end"}
    if dead_ends:
        boundary = dead_ends
    else:
        pts = [n.getCoord() for n in nodes]
        boundary = {nodes[i].getID() for i in _hull(pts)}
    origins: list[tuple[str, str, str]] = []
    dests: list[tuple[str, str, float, float, str]] = []
    interior: list[str] = []
    for e in net.getEdges():
        if e.getFunction() == "internal" or not e.allows("passenger"):
            continue
        fn, tn = e.getFromNode(), e.getToNode()
        if fn.getID() in boundary:
            x, y = fn.getCoord()
            origins.append((e.getID(), _side(x, y, bbox), fn.getID()))
        if tn.getID() in boundary:
            x, y = tn.getCoord()
            dests.append((e.getID(), _side(x, y, bbox), x, y, tn.getID()))
        signal_end = "traffic_light" in (fn.getType(), tn.getType())
        no_dead_end = "dead_end" not in (fn.getType(), tn.getType())
        if signal_end and no_dead_end and e.getLength() >= 100.0:
            interior.append(e.getID())
    origins.sort()
    dests.sort()
    interior.sort()
    dest_ids = {d[0] for d in dests}
    reach: dict[str, frozenset[str]] = {}
    for o, _, _ in origins:
        # breadth-first search over passenger connections: which exits can this entry reach?
        seen = {o}
        frontier = [net.getEdge(o)]
        while frontier:
            nxt = []
            for e in frontier:
                for e2, conns in e.getOutgoing().items():
                    if e2.getID() in seen or not e2.allows("passenger"):
                        continue
                    if not any(c.getFromLane().allows("passenger") for c in conns):
                        continue
                    seen.add(e2.getID())
                    nxt.append(e2)
            frontier = nxt
        reach[o] = frozenset(seen & dest_ids)
    lanes = {
        e: net.getEdge(e).getLaneNumber() for e in {o[0] for o in origins} | {d[0] for d in dests}
    }
    types = {e: net.getEdge(e).getType() for e in lanes}
    return Terminals(origins, dests, bbox, interior, reach, lanes, types)


def _rate(profile: list[tuple[float, float]], t: float) -> float:
    ts = [p[0] for p in profile]
    vs = [p[1] for p in profile]
    return float(np.interp(t, ts, vs))


def generate_trips(
    spec: DemandSpec, terms: Terminals, rng: np.random.Generator, emergency_per_hour: float = 0.0
) -> list[Trip]:
    """Non-homogeneous Poisson arrivals (thinning) with OD side weights per time window."""
    peak = max(v for _, v in spec.profile)
    lam_max = spec.rate_veh_per_hour / 3600.0 * peak
    if not terms.origins or not terms.destinations:
        raise ValueError("network has no boundary origins/destinations")
    types = sorted(spec.vehicle_mix)
    type_p = np.array([spec.vehicle_mix[t] for t in types], dtype=float)
    type_p /= type_p.sum()
    xmin, ymin, xmax, ymax = terms.bbox
    zx = xmin + spec.zone_center[0] * (xmax - xmin)
    zy = ymin + spec.zone_center[1] * (ymax - ymin)
    zone_dests = [
        d for d in terms.destinations if math.hypot(d[2] - zx, d[3] - zy) <= spec.zone_radius
    ]

    trips: list[Trip] = []
    t = 0.0
    n = 0
    while True:
        t += rng.exponential(1.0 / lam_max)
        if t >= spec.duration:
            break
        if rng.random() * peak > _rate(spec.profile, t):
            continue
        win = next((w for w in spec.od_windows if w.start <= t < w.end), None)
        o_w = np.array([(win.origin.get(o[1], 0.0) if win else 1.0) for o in terms.origins])
        if o_w.sum() <= 0:
            o_w = np.ones(len(terms.origins))
        if terms.reach:
            o_w = o_w * np.array([bool(terms.reach.get(o[0])) for o in terms.origins])
        if spec.terminal_weight == "lanes":
            o_w = o_w * np.array([terms.lanes.get(o[0], 1) for o in terms.origins])
        if spec.terminal_type_weights:
            tw = spec.terminal_type_weights
            o_w = o_w * np.array([tw.get(terms.types.get(o[0], ""), 1.0) for o in terms.origins])
        o_idx = int(rng.choice(len(terms.origins), p=o_w / o_w.sum()))
        origin, _, o_node = terms.origins[o_idx]
        use_zone = win is not None and zone_dests and rng.random() < win.zone_share
        pool = zone_dests if use_zone else terms.destinations
        if use_zone:
            d_w = np.ones(len(pool))
        else:
            d_w = np.array([(win.destination.get(d[1], 0.0) if win else 1.0) for d in pool])
            if d_w.sum() <= 0:
                d_w = np.ones(len(pool))
        if spec.terminal_weight == "lanes":
            d_w = d_w * np.array([terms.lanes.get(d[0], 1) for d in pool], dtype=float)
        if spec.terminal_type_weights:
            tw = spec.terminal_type_weights
            d_w = d_w * np.array([tw.get(terms.types.get(d[0], ""), 1.0) for d in pool])
        # never exit at the boundary node we entered from; only exits this entry can reach
        reachable = terms.reach.get(origin)
        for i, d in enumerate(pool):
            if d[4] == o_node or (reachable is not None and d[0] not in reachable):
                d_w[i] = 0.0
        if d_w.sum() <= 0:
            continue
        dest = pool[int(rng.choice(len(pool), p=d_w / d_w.sum()))][0]
        vtype = types[int(rng.choice(len(types), p=type_p))]
        trips.append(Trip(f"v{n}", round(t, 2), origin, dest, vtype))
        n += 1

    if emergency_per_hour > 0:
        te = 0.0
        k = 0
        lam = emergency_per_hour / 3600.0
        while True:
            te += rng.exponential(1.0 / lam)
            if te >= spec.duration:
                break
            o, _, node = terms.origins[int(rng.integers(len(terms.origins)))]
            ok = terms.reach.get(o)
            cands = [
                dd[0] for dd in terms.destinations if dd[4] != node and (ok is None or dd[0] in ok)
            ]
            if not cands:
                continue
            dest_e = cands[int(rng.integers(len(cands)))]
            trips.append(Trip(f"ev{k}", round(te, 2), o, dest_e, EMERGENCY_TYPE))
            k += 1
        trips.sort(key=lambda tr: (tr.depart, tr.id))
    return trips


@dataclass(frozen=True)
class Blocker:
    """A stationary vehicle that blocks part of one lane (accident or construction barrier)."""

    id: str
    start: float
    duration: float
    edge: str
    lane: int
    end_pos: float  # front of the blocker, metres from the edge start
    length: float


@dataclass(frozen=True)
class SpeedChange:
    """Edge speed limit multiplied by ``factor`` during [start, end)."""

    edge: str
    start: float
    end: float
    factor: float


@dataclass(frozen=True)
class Demand:
    trips: list[Trip]
    blockers: list[Blocker]
    speed_changes: list[SpeedChange]
    route_file: Path


def write_routes(
    path: Path, trips: list[Trip], weather: WeatherSpec | None, blockers: list[Blocker]
) -> None:
    """Write vTypes, trips and blocker vehicles to a SUMO route file."""
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', "<routes>"]
    for vt in VTYPES.values():
        accel, decel, tau = vt.accel, vt.decel, vt.tau
        speed_factor = 1.0
        emergency_decel = 7.0
        if weather is not None:
            accel *= weather.accel_factor
            decel *= weather.decel_factor
            emergency_decel *= weather.decel_factor
            tau += weather.extra_tau
            speed_factor = weather.speed_factor
        lines.append(
            f'    <vType id="{vt.id}" vClass="{vt.vclass}" emissionClass="{vt.emission}" '
            f'length="{vt.length}" accel="{accel:.3f}" decel="{decel:.3f}" '
            f'emergencyDecel="{max(decel, emergency_decel):.3f}" '
            f'maxSpeed="{vt.max_speed}" speedFactor="{speed_factor:.3f}" '
            f'speedDev="{vt.speed_dev}" tau="{tau:.3f}" minGap="{vt.min_gap}" '
            f'color="{vt.color}" guiShape="{vt.gui_shape}"/>'
        )
    items: list[tuple[float, str]] = []
    for b in blockers:
        lines.append(
            f'    <vType id="{b.id}_type" vClass="passenger" length="{b.length:.1f}" '
            'minGap="0.5" color="0.5,0.5,0.5" emissionClass="Zero"/>'
        )
        items.append(
            (
                b.start,
                f'    <vehicle id="{b.id}" type="{b.id}_type" depart="{b.start:.2f}" '
                f'departLane="{b.lane}" departPos="{b.end_pos:.1f}" departSpeed="0" '
                f'arrivalPos="max">\n'
                f"        <route edges={quoteattr(b.edge)}/>\n"
                f'        <stop lane="{b.edge}_{b.lane}" endPos="{b.end_pos:.1f}" '
                f'duration="{b.duration:.1f}"/>\n'
                "    </vehicle>",
            )
        )
    items += [
        (
            tr.depart,
            f'    <trip id="{tr.id}" type="{tr.vtype}" depart="{tr.depart:.2f}" '
            f'from="{tr.origin}" to="{tr.destination}" departLane="best" departSpeed="max"/>',
        )
        for tr in trips
    ]
    items.sort(key=lambda it: it[0])
    lines += [s for _, s in items]
    lines.append("</routes>")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_demand(scenario: ScenarioSpec, net: sumolib.net.Net, seed: int, out_path: Path) -> Demand:
    """Generate trips and events for ``seed`` and write the route file."""
    rng = np.random.default_rng([seed, 0xD3A4])
    terms = find_terminals(net)
    emerg = sum(e.per_hour for e in scenario.events if isinstance(e, EmergencySpec))
    trips = generate_trips(scenario.demand, terms, rng, emergency_per_hour=emerg)
    weather = next((e for e in scenario.events if isinstance(e, WeatherSpec)), None)
    ev_rng = np.random.default_rng([seed, 0xACC1])
    blockers: list[Blocker] = []
    speed_changes: list[SpeedChange] = []

    def pick_edge(explicit: str | None, lane: int) -> str:
        if explicit:
            return explicit
        cands = [e for e in terms.interior_edges if net.getEdge(e).getLaneNumber() > max(lane, 1)]
        if not cands:
            raise ValueError("no interior multi-lane edge for a lane-blocking event")
        return cands[int(ev_rng.integers(len(cands)))]

    for i, e in enumerate(scenario.events):
        if isinstance(e, AccidentEvent):
            edge_id = pick_edge(e.edge, e.lane)
            length = net.getEdge(edge_id).getLength()
            pos = e.position if e.position is not None else length * 0.5
            blockers.append(
                Blocker(
                    f"{EVENT_PREFIX}accident{i}", e.start, e.duration, edge_id, e.lane, pos, 4.5
                )
            )
        elif isinstance(e, ConstructionEvent):
            edge_id = pick_edge(e.edge, e.lane)
            length = net.getEdge(edge_id).getLength()
            blen = e.closure_length * length
            end_pos = min(length - 1.0, e.closure_start * length + blen)
            blockers.append(
                Blocker(
                    f"{EVENT_PREFIX}construction{i}",
                    e.start,
                    e.end - e.start,
                    edge_id,
                    e.lane,
                    end_pos,
                    blen,
                )
            )
            speed_changes.append(SpeedChange(edge_id, e.start, e.end, e.speed_factor))
    write_routes(out_path, trips, weather, blockers)
    return Demand(trips, blockers, speed_changes, out_path)
