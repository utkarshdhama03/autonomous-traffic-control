"""Deterministic emergency-vehicle priority, identical for every controller.

When an emergency vehicle is within ``range_m`` of its next traffic light, request the green phase
that serves its link. If several are approaching one light, the earliest estimated arrival wins.
"""

from __future__ import annotations

from typing import Any

from atcs.signals.network_signals import NetworkSignals


class EmergencyPriority:
    def __init__(self, ns: NetworkSignals, range_m: float = 200.0, enabled: bool = True) -> None:
        self.ns = ns
        self.range = range_m
        self.enabled = enabled
        self.vehicles: set[str] = set()
        self.activations = 0

    def track(self, departed: list[str], arrived: list[str], is_emergency: Any) -> None:
        for v in departed:
            if is_emergency(v):
                self.vehicles.add(v)
        for v in arrived:
            self.vehicles.discard(v)

    def phase_for(self, tls: str, link: int, current: int) -> int:
        info = self.ns.tls[tls]
        serving = [q for q in range(info.n_phases) if info.phase_links[q, link]]
        if not serving:
            return current
        if current in serving:
            return current
        protected = [q for q in serving if info.phases[q][link] == "G"]
        return (protected or serving)[0]

    def requests(self, conn: Any, current: dict[str, int]) -> dict[str, int]:
        if not self.enabled or not self.vehicles:
            return {}
        best: dict[str, tuple[float, str, int]] = {}
        for vid in sorted(self.vehicles):
            nxt = conn.vehicle.getNextTLS(vid)
            if not nxt:
                continue
            tls, link, dist, _state = nxt[0]
            if tls not in self.ns.tls or dist > self.range:
                continue
            eta = dist / max(conn.vehicle.getSpeed(vid), 1.0)
            cand = (eta, vid, int(link))
            if tls not in best or cand < best[tls]:
                best[tls] = cand
        out = {}
        for tls, (_eta, _vid, link) in best.items():
            out[tls] = self.phase_for(tls, link, current[tls])
        self.activations += len(out)
        return out
