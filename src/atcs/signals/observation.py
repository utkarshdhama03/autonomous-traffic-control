"""Detector-range observations, built from one bulk context subscription per junction.

Every controller receives exactly these observations: vehicles within ``detector_range`` metres
upstream of the stop line on incoming lanes, and within the first ``detector_range`` metres of
outgoing lanes. Where a road is cut shortly before the signal (turn lanes), the range continues on
the road before the cut; a vehicle there counts for the lane that leads to its next road.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from typing import Any

import numpy as np
import traci.constants as tc

from atcs.signals.network_signals import NetworkSignals, TLSInfo

VEHICLE_SPACING = 7.5  # metres per queued vehicle (length + gap), for lane capacity
HALT_SPEED = 0.1  # m/s, SUMO's halting threshold
WAIT_NORM = 120.0  # seconds; first-vehicle waiting time is divided by this


@dataclass
class IntersectionObs:
    tls: str
    queue: np.ndarray  # [L] halting vehicles on the link's incoming lane (within range)
    approach: np.ndarray  # [L] moving vehicles on the incoming lane (within range)
    in_cap: np.ndarray  # [L] vehicle capacity of the observed incoming lane stretch
    first_wait: np.ndarray  # [L] waiting time (s) of the vehicle nearest the stop line
    out_count: np.ndarray  # [L] vehicles on the first stretch of the outgoing lane
    out_cap: np.ndarray  # [L] capacity of that stretch
    green: np.ndarray  # [L] bool, link green now
    phase: int  # current (or, during a transition, target) green phase
    in_transition: bool
    time_in_phase: float
    phase_links: np.ndarray  # [P, L] bool
    in_lane_idx: np.ndarray  # [L] int: links with the same incoming lane share an index
    out_queue: np.ndarray  # [L] halting vehicles on the whole outgoing lane (downstream queue)
    # [L, 2] predicted fill in 5 min of the incoming and outgoing road; None without a forecaster
    forecast: np.ndarray | None = None

    def link_features(self) -> np.ndarray:
        """[L, 5]: queue, approaching, first-vehicle wait, downstream occupancy, green now
        (and two forecast columns when a forecaster runs).
        Counts are normalised by lane capacity; waiting time by a fixed constant."""
        f = np.stack(
            [
                self.queue / self.in_cap,
                self.approach / self.in_cap,
                self.first_wait / WAIT_NORM,
                self.out_count / self.out_cap,
                self.green.astype(float),
            ],
            axis=1,
        )
        return f if self.forecast is None else np.concatenate([f, self.forecast], axis=1)


class ObservationBuilder:
    def __init__(self, conn: Any, ns: NetworkSignals, detector_range: float) -> None:
        self.conn = conn
        self.ns = ns
        self.range = detector_range
        self.in_lanes = sorted({ln for i in ns.tls.values() for ln in i.in_lanes()})
        self.out_lanes = sorted({ln for i in ns.tls.values() for ln in i.out_lanes()})
        self.lane_length = ns.lane_length
        junctions = sorted({j for i in ns.tls.values() for j in i.junctions})
        for j in junctions:
            # junction centre to stop line is well under 60 m for real intersections
            conn.junction.subscribeContext(
                j,
                tc.CMD_GET_VEHICLE_VARIABLE,
                detector_range + 60.0,
                [tc.VAR_LANE_ID, tc.VAR_LANEPOSITION, tc.VAR_SPEED, tc.VAR_WAITING_TIME],
            )
        self._junctions = junctions
        self._lane_idx_cache: dict[str, np.ndarray] = {}
        self.in_set = set(self.in_lanes)
        # lanes before a cut: lane -> {signal in-lane: metres from the end of the lane to the line}
        self.before: dict[str, dict[str, float]] = {}
        self.in_length = {ln: self.lane_length[ln] for ln in self.in_lanes}
        for ln in self.in_lanes:
            for lane, dist, length in ns.upstream.get(ln, []):
                if dist < detector_range:
                    self.before.setdefault(lane, {})[ln] = dist
                    self.in_length[ln] = max(self.in_length[ln], dist + length)
        self.before_length = {
            lane: length for segs in ns.upstream.values() for lane, _, length in segs
        }
        self.leads_to: dict[str, set[str]] = {}  # signal in-lane -> next roads
        for info in ns.tls.values():
            for links in info.links:
                for link in links:
                    self.leads_to.setdefault(link.in_lane, set()).add(link.to_edge)
        self._target: dict[tuple[str, str], str | None] = {}
        self.out_set = set(self.out_lanes)
        # per-lane results, refreshed each step
        self.halting: dict[str, int] = {}
        self.moving: dict[str, int] = {}
        self.first_wait: dict[str, float] = {}
        self.out_count: dict[str, int] = {}
        self.out_queue: dict[str, int] = {}
        for lane in self.out_lanes:  # downstream queues sit at the far end of the outgoing lane
            conn.lane.subscribe(lane, [tc.LAST_STEP_VEHICLE_HALTING_NUMBER])

    def refresh(self) -> None:
        halting: dict[str, int] = {}
        moving: dict[str, int] = {}
        nearest: dict[str, tuple[float, float]] = {}
        out_count: dict[str, int] = {}
        seen: set[str] = set()
        rng = self.range
        for j in self._junctions:
            res = self.conn.junction.getContextSubscriptionResults(j)
            if not res:
                continue
            for vid, v in res.items():
                if vid in seen:
                    continue
                seen.add(vid)
                lane = v[tc.VAR_LANE_ID]
                pos = v[tc.VAR_LANEPOSITION]
                to = lane if lane in self.in_set else None
                dist = self.lane_length[lane] - pos if to else 0.0
                if to is None and lane in self.before:
                    to = self._heading(vid, lane)
                    if to is not None:
                        dist = self.before[lane][to] + self.before_length[lane] - pos
                if to is not None and dist <= rng:
                    if v[tc.VAR_SPEED] < HALT_SPEED:
                        halting[to] = halting.get(to, 0) + 1
                    else:
                        moving[to] = moving.get(to, 0) + 1
                    best = nearest.get(to)
                    if best is None or dist < best[0]:
                        nearest[to] = (dist, float(v[tc.VAR_WAITING_TIME]))
                if lane in self.out_set and pos <= rng:
                    out_count[lane] = out_count.get(lane, 0) + 1
        self.halting = halting
        self.moving = moving
        self.first_wait = {ln: w for ln, (_, w) in nearest.items()}
        self.out_count = out_count
        self.out_queue = {
            ln: int(self.conn.lane.getSubscriptionResults(ln)[tc.LAST_STEP_VEHICLE_HALTING_NUMBER])
            for ln in self.out_lanes
        }

    def _heading(self, vid: str, lane: str) -> str | None:
        """The signal in-lane a vehicle before a cut is heading for (None: another way)."""
        key = (vid, lane)
        if key not in self._target:
            route = list(self.conn.vehicle.getRoute(vid))
            found = None
            for i in range(max(0, self.conn.vehicle.getRouteIndex(vid)), len(route) - 1):
                fits = [
                    ln
                    for ln in self.before[lane]
                    if ln.rsplit("_", 1)[0] == route[i] and route[i + 1] in self.leads_to[ln]
                ]
                if fits:
                    found = min(fits)
                    break
            if found is None:  # in the wrong lane for its turn: count it on the right one
                found = self._other_lane(lane, route)
            self._target[key] = found
        return self._target[key]

    def _other_lane(self, lane: str, route: list[str]) -> str | None:
        roads = {ln.rsplit("_", 1)[0] for ln in self.before[lane]}
        for a, b in itertools.pairwise(route):
            if a in roads:
                for ln in self.in_lanes:
                    if ln.rsplit("_", 1)[0] == a and b in self.leads_to[ln]:
                        self.before[lane].setdefault(ln, min(self.before[lane].values()))
                        return ln
        return None

    def _cap(self, lane: str) -> float:
        length = self.in_length.get(lane, self.lane_length[lane])
        return max(1.0, min(self.range, length) / VEHICLE_SPACING)

    def link_waiting(self, info: TLSInfo) -> np.ndarray:
        """Halting vehicles per link (from the most recent refresh)."""
        return np.array([float(self.halting.get(ls[0].in_lane, 0)) for ls in info.links])

    def build(
        self, info: TLSInfo, phase: int, in_transition: bool, time_in_phase: float, state: str
    ) -> IntersectionObs:
        first = [ls[0] for ls in info.links]
        return IntersectionObs(
            tls=info.id,
            queue=np.array([float(self.halting.get(ln.in_lane, 0)) for ln in first]),
            approach=np.array([float(self.moving.get(ln.in_lane, 0)) for ln in first]),
            in_cap=np.array([self._cap(ln.in_lane) for ln in first]),
            first_wait=np.array([self.first_wait.get(ln.in_lane, 0.0) for ln in first]),
            out_count=np.array([float(self.out_count.get(ln.out_lane, 0)) for ln in first]),
            out_cap=np.array([self._cap(ln.out_lane) for ln in first]),
            green=np.array([ch in "Gg" for ch in state]),
            phase=phase,
            in_transition=in_transition,
            time_in_phase=time_in_phase,
            phase_links=info.phase_links,
            in_lane_idx=self._lane_index(info),
            out_queue=np.array([float(self.out_queue.get(ln.out_lane, 0)) for ln in first]),
        )

    def _lane_index(self, info: TLSInfo) -> np.ndarray:
        if info.id not in self._lane_idx_cache:
            lanes: dict[str, int] = {}
            idx = [lanes.setdefault(ls[0].in_lane, len(lanes)) for ls in info.links]
            self._lane_idx_cache[info.id] = np.array(idx, dtype=int)
        return self._lane_idx_cache[info.id]
